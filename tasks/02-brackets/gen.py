import random

FILLER = "abcxyz 0123,.;:=+-*/<>!?'\\"


def balanced(r: random.Random, n: int) -> str:
    out, stack = [], []
    while len(out) < n:
        x = r.random()
        if x < 0.25:
            o = r.choice("([{")
            stack.append({"(": ")", "[": "]", "{": "}"}[o])
            out.append(o)
        elif x < 0.45 and stack:
            out.append(stack.pop())
        elif x < 0.5:
            body = "".join(r.choice('ab ()[]{}\\"') if r.random() < 0.3 else r.choice("xyz ") for _ in range(r.randint(0, 8)))
            # keep the string well-formed: escape quotes and dangling backslashes
            body = body.replace("\\", "\\\\").replace('"', '\\"')
            out.append('"' + body + '"')
        else:
            out.append(r.choice(FILLER))
    return "".join(out) + "".join(reversed(stack))


def mutate(r: random.Random, s: str) -> str:
    if not s:
        return r.choice(")]}\"([{")
    i = r.randrange(len(s))
    op = r.random()
    if op < 0.4:
        return s[:i] + r.choice("()[]{}\"") + s[i:]
    if op < 0.7:
        return s[:i] + s[i + 1:]
    return s[:i] + r.choice("()[]{}\"") + s[i + 1:]


def cases() -> list[str]:
    r = random.Random(202)
    cs = [
        "",
        "\n\n\n",
        ")\n]\n}\n",
        "([{}])\n([)]\n{[}\n",
        '"\\"("\n"\\\\"(\n"\\\\\\"\n',
        "a\\(b)\n\\\"(\n",
        '((("x)"\n',
        "(" * 5000 + ")" * 5000 + "\n" + "(" * 5000 + ")" * 4999 + "\n",
        'say "hi (there"]\n',
        "{\"a\": [1, 2, {\"b\": \"}\"}]}\n",
    ]
    for count, length in [(50, 20), (300, 80), (2000, 200)]:
        lines = []
        for _ in range(count):
            s = balanced(r, r.randint(0, length))
            for _ in range(r.choice([0, 0, 1, 1, 2])):
                s = mutate(r, s)
            lines.append(s)
        cs.append("".join(ln + "\n" for ln in lines))
    lines = [mutate(r, balanced(r, 9000)) if r.random() < 0.5 else balanced(r, 9000) for _ in range(20)]
    cs.append("".join(ln[:10000] + "\n" for ln in lines))
    return cs
