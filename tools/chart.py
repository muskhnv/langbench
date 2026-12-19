"""Draw the first-try success chart from the samples.jsonl of two runs as an SVG.

    python3 tools/chart.py results/<run> results/<zig 0.15 run> assets/first-try.svg
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

LANGS = [("python", "Python"), ("go", "Go"), ("cpp", "C++"),
         ("rust", "Rust"), ("c", "C"), ("zig", "Zig 0.17")]
MODELS = [("claude-haiku-5-5", "Haiku 5.5", "#257de0"),
          ("claude-opus-5-5", "Opus 5.5", "#f47230")]
INK, MUTED, GRID = "#191919", "#666666", "#d9d9d9"

W, H = 1200, 900
X0, X1 = 220, 1040          # 0% and 100%
TOP, BAND, BAR, GAP = 260, 82, 31, 3


def rates(run):
    total, first = defaultdict(int), defaultdict(int)
    for line in (Path(run) / "samples.jsonl").open():
        s = json.loads(line)
        key = (s["model"].split("@")[0], s["lang"])
        total[key] += 1
        first[key] += bool(s["first_try"])
    if len(set(total.values())) != 1:
        sys.exit(f"uneven samples in {run}: {dict(total)}")
    return {k: first[k] / total[k] for k in total}, max(total.values())


def text(x, y, s, size, fill=INK, weight=400, anchor="start"):
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" '
            f'font-weight="{weight}" text-anchor="{anchor}">{s}</text>')


def bar(x, y, w, h, fill, r=6):
    return (f'<path fill="{fill}" d="M{x} {y}h{w - r:.1f}a{r} {r} 0 0 1 {r} {r}'
            f'v{h - 2 * r}a{r} {r} 0 0 1 -{r} {r}h-{w - r:.1f}z"/>')


def draw(run, old_zig_run):
    rate, n = rates(run)
    old, n_old = rates(old_zig_run)
    if n != n_old:
        sys.exit("the two runs have different sample counts")
    for (model, lang), v in old.items():
        rate[model, lang + "-old"] = v
    rows = [*LANGS, ("zig-old", "Zig 0.15")]
    zig, zig_old = (round(100 * rate["claude-haiku-5-5", l]) for l in ("zig", "zig-old"))
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" '
        f'font-family="-apple-system, Helvetica Neue, Arial, sans-serif">',
        f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
        text(60, 78, f"Haiku 5.5 got {zig}% of Zig programs right on the first try.", 42, weight=700),
        text(60, 130, f"On last year's Zig, {zig_old}%.", 42, weight=700),
        text(60, 180, "Share of programs that passed every test on the first attempt", 28, MUTED),
    ]
    x = 60
    for _, name, color in MODELS:
        out += [f'<rect x="{x}" y="208" width="24" height="24" rx="4" fill="{color}"/>',
                text(x + 34, 230, name, 28)]
        x += 210
    for i, (lang, label) in enumerate(rows):
        y = TOP + i * BAND
        out.append(text(X0 - 22, y + BAR + GAP / 2 + 11, label, 32, weight=600, anchor="end"))
        for j, (model, _, color) in enumerate(MODELS):
            by = y + j * (BAR + GAP)
            if (model, lang) not in rate:
                out.append(text(X0 + 12, by + 25, "Opus not run", 24, MUTED))
                continue
            v = rate[model, lang]
            w = v * (X1 - X0)
            out += [bar(X0, by, w, BAR, color),
                    text(round(X0 + w + 12, 1), by + 25, f"{100 * v:.0f}%", 28)]
    out += [
        f'<path d="M{X0} {TOP - 6}V{TOP + len(rows) * BAND - 10}" stroke="{GRID}" stroke-width="2"/>',
        text(60, 868, f"{n} programs per bar, so gaps of a few points are noise. "
                      "Replies over 64k tokens count as failures.", 24, MUTED),
        "</svg>",
    ]
    return "\n".join(out)


if __name__ == "__main__":
    run, old_zig_run, dest = sys.argv[1:]
    Path(dest).write_text(draw(run, old_zig_run) + "\n")
