import random
import string


def cases() -> list[str]:
    r = random.Random(101)
    cs = [
        "5\n",
        "5\n\n\n",
        "2\nDon't stop-believing; DON'T!\n",
        "10\nabc123def ghi_jkl\tMNO\nmno",
        "1\nb a\n",
        "100\nzeta",
        "4\nA a A a b B c\n",
        "3\n1234 5678 !!! ...\n",
    ]
    vocab = sorted({"".join(r.choice(string.ascii_lowercase) for _ in range(r.randint(1, 9))) for _ in range(800)})
    weights = [1 / (i + 1) for i in range(len(vocab))]
    seps = [" ", " ", " ", "  ", "\n", ", ", ". ", "-", "'", "7", "\t", "!? ", "_", "\n\n"]
    for n, k in [(30, 5), (300, 10), (5000, 25), (40000, 60), (120000, 1000)]:
        words = r.choices(vocab, weights, k=n)
        text = "".join(
            "".join(ch.upper() if r.random() < 0.08 else ch for ch in w) + r.choice(seps) for w in words
        )
        cs.append(f"{k}\n{text}\n")
    # ~4 MB with ~200 000 distinct words: counting with a linear search over seen words is too slow
    big_vocab = sorted({"".join(r.choice(string.ascii_lowercase) for _ in range(r.randint(3, 8))) for _ in range(250000)})
    words = [r.choice(big_vocab) for _ in range(600000)]
    cs.append("1000\n" + " ".join(words) + "\n")
    return cs
