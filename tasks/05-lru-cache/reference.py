import sys
from collections import OrderedDict


def solve(data: str) -> str:
    lines = data.split("\n")
    cap, q = map(int, lines[0].split())
    cache: OrderedDict[int, int] = OrderedDict()  # last = most recent
    out = []
    for line in lines[1:1 + q]:
        parts = line.split()
        if parts[0] == "PUT":
            k, v = int(parts[1]), int(parts[2])
            if k in cache:
                cache[k] = v
                cache.move_to_end(k)
            else:
                if len(cache) >= cap:
                    old, _ = cache.popitem(last=False)
                    out.append(f"EVICT {old}")
                cache[k] = v
        else:
            k = int(parts[1])
            if k in cache:
                cache.move_to_end(k)
                out.append(str(cache[k]))
            else:
                out.append("NONE")
    out.append(" ".join(["STATE", *map(str, reversed(cache))]))
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    sys.stdout.write(solve(sys.stdin.read()))
