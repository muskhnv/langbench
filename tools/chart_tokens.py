"""Draw output tokens per program relative to Go, compiled languages only, as an SVG.

    python3 tools/chart_tokens.py results/<run> assets/tokens-vs-go.svg
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

from chart import GRID, H, INK, LANGS, MODELS, MUTED, W, bar, text

X0, X1, X_MAX = 300, 1060, 3.0      # 0x and X_MAX
TOP, BAND, BAR, GAP = 262, 106, 36, 3
BIG_INT_TASK = "15-rational-calc"


def load(run):
    tokens, other, first, total, capped = (defaultdict(int) for _ in range(5))
    for line in (Path(run) / "samples.jsonl").open():
        s = json.loads(line)
        key = (s["model"].split("@")[0], s["lang"])
        tokens[key] += s["output_tokens"]
        other[key] += s["output_tokens"] * (s["task"] != BIG_INT_TASK)
        first[s["lang"]] += bool(s["first_try"])
        total[s["lang"]] += 1
    for line in (Path(run) / "attempts.jsonl").open():
        a = json.loads(line)
        capped[a["lang"]] += a["attempt"] == 1 and a["stop_reason"] == "max_tokens"
    return tokens, other, first, total, capped


def draw(run):
    tokens, other, first, total, capped = load(run)
    ratio = lambda t, model, lang: t[model, lang] / t[model, "go"]
    rows = [(l, name) for l, name in LANGS if l != "python"]
    if any(ratio(tokens, m, l) < 1 for m, _, _ in MODELS for l, _ in rows):
        sys.exit("Go is not the cheapest here, so the headline would be wrong")
    cpp = {f"{ratio(other, m, 'cpp'):.1f}x" for m, _, _ in MODELS}
    if len(cpp) != 1:
        sys.exit(f"the footnote needs one C++ ratio, got {cpp}")
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
        f'font-family="-apple-system, Helvetica Neue, Arial, sans-serif">',
        f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
        text(60, 78, "Of five compiled languages,", 42, weight=700),
        text(60, 130, "Claude spent the fewest tokens on Go", 42, weight=700),
        text(60, 180, "Output tokens for the same 16 programs, retries included (Go = 1x)", 28, MUTED),
    ]
    x = 60
    for _, name, color in MODELS:
        out += [f'<rect x="{x}" y="208" width="24" height="24" rx="4" fill="{color}"/>',
                text(x + 34, 230, name, 28)]
        x += 210
    for i, (lang, label) in enumerate(rows):
        y = TOP + i * BAND
        out += [text(X0 - 22, y + 34, label, 32, weight=600, anchor="end"),
                text(X0 - 22, y + 65, f"{first[lang]}/{total[lang]} first try", 24, MUTED, anchor="end")]
        for j, (model, _, color) in enumerate(MODELS):
            v = ratio(tokens, model, lang)
            w, by = v / X_MAX * (X1 - X0), y + j * (BAR + GAP)
            out += [bar(X0, by, w, BAR, color), text(round(X0 + w + 12, 1), by + 28, f"{v:.1f}x", 28)]
    out += [
        f'<path d="M{X0} {TOP - 6}V{TOP + len(rows) * BAND - 22}" stroke="{GRID}" stroke-width="2"/>',
        text(60, 824, f"Without the one big-integer task, C++ is at {cpp.pop()}: a tie with Go.", 24, INK),
        text(60, 862, f"First try: both models together. Replies over 64k tokens count as misses: "
                      f"{capped['c']} of C's {total['c'] - first['c']}.", 24, MUTED),
        "</svg>",
    ]
    return "\n".join(out)


if __name__ == "__main__":
    run, dest = sys.argv[1:]
    Path(dest).write_text(draw(run) + "\n")
