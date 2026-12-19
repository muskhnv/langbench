"""Model adapters.

Every adapter implements `generate(system, messages, task=..., lang=...) -> Reply`.
`messages` is an Anthropic-style list of {"role", "content"} dicts; the runner
appends `reply.assistant_content` verbatim so provider-specific blocks (e.g.
thinking blocks) are passed back unchanged.

To add another provider, write a class with the same `generate` signature and
register it in `make_model`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from langbench.languages import Language
from langbench.tasks import Task


MAX_TOKENS = 64000  # per reply, including thinking; a longer reply is cut off and counts as a failed attempt


class RetryableModelError(Exception):
    """Transient provider failure (rate limit, overload, 5xx, network): retry later."""


class FatalModelError(Exception):
    """Request can never succeed (bad request, auth, unknown model): stop the run."""


@dataclass
class Reply:
    text: str
    assistant_content: Any
    stop_reason: str = "end_turn"
    input_tokens: int = 0
    output_tokens: int = 0
    detail: str = ""  # e.g. refusal category


class ClaudeModel:
    """Claude via the official Anthropic SDK.

    Refusal fallbacks are deliberately NOT enabled: a fallback would silently
    swap the model mid-benchmark. A refusal is recorded as its own outcome.
    """

    def __init__(self, model_id: str, effort: str | None):
        try:
            import anthropic
        except ImportError as e:
            raise SystemExit("pip install 'langbench[claude]' (needs Python >= 3.10)") from e
        self.name = model_id if not effort else f"{model_id}@{effort}"
        self.model_id = model_id
        self.effort = effort
        self.client = anthropic.Anthropic(max_retries=2)  # quick SDK retries; the runner adds long backoff

    def generate(self, system: str, messages: list[dict], *, task: Task, lang: Language) -> Reply:
        kwargs: dict[str, Any] = {}
        if self.effort:
            kwargs["output_config"] = {"effort": self.effort}
        import anthropic

        try:
            # Thinking is left at the model default (adaptive on current Claude models); effort is fixed per run.
            with self.client.messages.stream(
                model=self.model_id,
                max_tokens=MAX_TOKENS,
                system=system,
                messages=messages,
                **kwargs,
            ) as stream:
                msg = stream.get_final_message()
        except anthropic.APIConnectionError as e:  # includes timeouts
            raise RetryableModelError(repr(e)) from e
        except anthropic.APIStatusError as e:
            if e.status_code == 429 or e.status_code >= 500:  # rate limit, overloaded (529), server errors
                raise RetryableModelError(f"{e.status_code}: {e}") from e
            raise FatalModelError(f"{e.status_code}: {e}") from e
        text = "".join(b.text for b in msg.content if b.type == "text")
        detail = ""
        if msg.stop_reason == "refusal" and getattr(msg, "stop_details", None):
            detail = str(getattr(msg.stop_details, "category", "") or "")
        return Reply(
            text=text,
            assistant_content=msg.content,
            stop_reason=msg.stop_reason or "",
            input_tokens=msg.usage.input_tokens,
            output_tokens=msg.usage.output_tokens,
            detail=detail,
        )


class MockModel:
    """Offline model for testing the harness itself.

    Answers with the task's known-good solution for the language (Python uses
    reference.py). `mock-flaky` first sends broken code to exercise the repair loop.
    """

    def __init__(self, flaky: bool = False):
        self.flaky = flaky
        self.name = "mock-flaky" if flaky else "mock"

    def generate(self, system: str, messages: list[dict], *, task: Task, lang: Language) -> Reply:
        turn = sum(1 for m in messages if m["role"] == "assistant")
        path = task.dir / "reference.py" if lang.name == "python" else task.solution(lang.ext)
        if path is None:
            text = f"I don't have a {lang.display} solution for this task."
        else:
            code = path.read_text(encoding="utf-8")
            if self.flaky and turn == 0:
                code = "this line is not valid code in any language\n" + code
            text = f"```{lang.fences[0]}\n{code}```"
        return Reply(text=text, assistant_content=text)


def make_model(spec: str, effort: str | None) -> ClaudeModel | MockModel:
    if spec == "mock":
        return MockModel()
    if spec == "mock-flaky":
        return MockModel(flaky=True)
    if spec.startswith("claude-"):
        return ClaudeModel(spec, effort)
    raise SystemExit(f"unknown model {spec!r}: add an adapter in langbench/models.py")
