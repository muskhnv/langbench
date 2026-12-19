import sys


def solve(data: str) -> str:
    nums = list(map(int, data.split()))
    n = nums[0]
    ivs = sorted(zip(nums[1:1 + 2 * n:2], nums[2:2 + 2 * n:2]))
    merged: list[list[int]] = []
    for l, r in ivs:
        if merged and l <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], r)
        else:
            merged.append([l, r])
    out = [str(len(merged))]
    out += [f"{l} {r}" for l, r in merged]
    out.append(str(sum(r - l for l, r in merged)))
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    sys.stdout.write(solve(sys.stdin.read()))
