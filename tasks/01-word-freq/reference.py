import re
import sys
from collections import Counter


def solve(data: str) -> str:
    first, _, rest = data.partition("\n")
    k = int(first.strip())
    counts = Counter(w.lower() for w in re.findall(r"[A-Za-z]+", rest))
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:k]
    return "".join(f"{w} {n}\n" for w, n in ranked)


if __name__ == "__main__":
    sys.stdout.write(solve(sys.stdin.read()))
