import random

PRINTABLE = "".join(chr(c) for c in range(32, 127))
META = set("\\.[]()|*+?{}")  # must be escaped outside classes


def group(pattern: str, subjects: list[str]) -> str:
    return pattern + "\n" + str(len(subjects)) + "\n" + "".join(s + "\n" for s in subjects)


def test(*groups: str) -> str:
    return "".join(groups)


# ---- random pattern trees -------------------------------------------------
# alt    = [branch, ...]          branch = [piece, ...]        piece = (atom, [quant, ...])
# atom   = ("lit", c) | ("dot",) | ("cls", negated, [(lo, hi), ...]) | ("grp", alt)
# quant  = (lo, hi)  with hi None for "no upper bound"; spelled "*", "+", "?" or "{...}"


class Gen:
    def __init__(self, r: random.Random, alphabet: str = "abc", maxcount: int = 3):
        self.r = r
        self.alphabet = alphabet
        self.maxcount = maxcount

    def alt(self, depth: int) -> list:
        r = self.r
        n = 1 if r.random() < 0.6 else r.choice([2, 2, 3])
        return [self.branch(depth) for _ in range(n)]

    def branch(self, depth: int) -> list:
        n = self.r.choice([0, 1, 1, 2, 2, 3, 4]) if depth > 0 else self.r.choice([1, 1, 2])
        return [self.piece(depth) for _ in range(n)]

    def piece(self, depth: int):
        r = self.r
        atom = self.atom(depth)
        quants = []
        while r.random() < (0.45 if not quants else 0.12):
            quants.append(self.quant())
        return (atom, quants)

    def quant(self):
        r = self.r
        k = r.random()
        if k < 0.2:
            return (0, None)
        if k < 0.35:
            return (1, None)
        if k < 0.5:
            return (0, 1)
        lo = r.randint(0, self.maxcount)
        k = r.random()
        if k < 0.35:
            return (lo, lo)
        if k < 0.55:
            return (lo, None)
        return (lo, lo + r.randint(0, self.maxcount))

    def atom(self, depth: int):
        r = self.r
        k = r.random()
        if depth > 0 and k < 0.22:
            return ("grp", self.alt(depth - 1))
        if k < 0.32:
            return ("dot",)
        if k < 0.45:
            items = []
            for _ in range(r.randint(1, 3)):
                a = r.choice(self.alphabet)
                if r.random() < 0.4:
                    b = r.choice(self.alphabet)
                    a, b = min(a, b), max(a, b)
                    items.append((a, b))
                else:
                    items.append((a, a))
            return ("cls", r.random() < 0.3, items)
        if k < 0.48:
            return ("lit", r.choice(".*+?()[]{}|\\^-$ "))
        return ("lit", r.choice(self.alphabet))


def render_alt(alt) -> str:
    return "|".join("".join(render_piece(p) for p in b) for b in alt)


def render_q(q) -> str:
    lo, hi = q
    if (lo, hi) == (0, None):
        return "*"
    if (lo, hi) == (1, None):
        return "+"
    if (lo, hi) == (0, 1):
        return "?"
    if hi is None:
        return "{%d,}" % lo
    if hi == lo:
        return "{%d}" % lo
    return "{%d,%d}" % (lo, hi)


def render_piece(p) -> str:
    atom, quants = p
    return render_atom(atom) + "".join(render_q(q) for q in quants)


def render_class_char(c: str) -> str:
    return "\\" + c if c in "\\]^-[" else c


def render_atom(a) -> str:
    if a[0] == "lit":
        return "\\" + a[1] if a[1] in META else a[1]
    if a[0] == "dot":
        return "."
    if a[0] == "cls":
        body = "".join(render_class_char(lo) if lo == hi else render_class_char(lo) + "-" + render_class_char(hi)
                       for lo, hi in a[2])
        return "[" + ("^" if a[1] else "") + body + "]"
    return "(" + render_alt(a[1]) + ")"


def class_chars(a) -> list[str]:
    s = set()
    for lo, hi in a[2]:
        s.update(chr(x) for x in range(ord(lo), ord(hi) + 1))
    if a[1]:
        return [c for c in PRINTABLE if c not in s]
    return sorted(s)


def sample_alt(r, alt, alphabet) -> str:
    return "".join(sample_piece(r, p, alphabet) for p in r.choice(alt))


def sample_piece(r, p, alphabet) -> str:
    atom, quants = p

    def gen(level: int) -> str:
        if level < 0:
            return sample_atom(r, atom, alphabet)
        lo, hi = quants[level]
        n = r.randint(lo, (lo + r.choice([0, 1, 1, 2, 3])) if hi is None else hi)
        return "".join(gen(level - 1) for _ in range(n))

    return gen(len(quants) - 1)


def sample_atom(r, a, alphabet) -> str:
    if a[0] == "lit":
        return a[1]
    if a[0] == "dot":
        return r.choice(alphabet + "x. ")
    if a[0] == "cls":
        cs = class_chars(a)
        pref = [c for c in cs if c in alphabet + "x. "]
        return r.choice(pref if pref and r.random() < 0.9 else cs)
    return sample_alt(r, a[1], alphabet)


def near_miss(r, s: str, alphabet: str) -> str:
    k = r.random()
    i = r.randint(0, len(s))
    if k < 0.35 or not s:
        return s[:i] + r.choice(alphabet + ".") + s[i:]
    i = min(i, len(s) - 1)
    if k < 0.7:
        return s[:i] + s[i + 1:]
    return s[:i] + r.choice(alphabet) + s[i + 1:]


def random_subjects(r, alt, alphabet, n, maxlen=12) -> list[str]:
    out = []
    for _ in range(n):
        k = r.random()
        if k < 0.45:
            s = sample_alt(r, alt, alphabet)
        elif k < 0.8:
            s = near_miss(r, sample_alt(r, alt, alphabet), alphabet)
        else:
            s = "".join(r.choice(alphabet) for _ in range(r.randint(0, maxlen)))
        out.append(s)
    return out


def corrupt(r, p: str) -> str:
    """Small edit that often (not always) makes a pattern invalid."""
    i = r.randint(0, len(p))
    k = r.random()
    if k < 0.6:
        return p[:i] + r.choice(["(", ")", "[", "]", "{", "}", "\\", "*", "+", "?", "|", "{2", "{,2}", "{3,1}",
                                 "[]", "[^]", "\\d", "{101}", "[c-a]", "-", "^", ","]) + p[i:]
    return p[:i] + p[i + 1:]


def size_alt(alt) -> int:
    return sum(size_piece(p) for b in alt for p in b)


def size_piece(p) -> int:
    atom, quants = p
    s = size_alt(atom[1]) if atom[0] == "grp" else 1
    for lo, hi in quants:
        s *= lo + 1 if hi is None else max(hi, 1)
    return s


def random_test(r, groups: int, depth: int, maxcount: int, subjects: int, alphabet="abc", invalid_rate=0.15,
                maxlen=12) -> str:
    g = Gen(r, alphabet, maxcount)
    parts = []
    for _ in range(groups):
        while True:
            alt = g.alt(depth)
            pat = render_alt(alt)
            if size_alt(alt) <= 300 and len(pat) <= 200:
                break
        if r.random() < invalid_rate:
            pat = corrupt(r, pat)
        parts.append(group(pat, random_subjects(r, alt, alphabet, r.randint(0, subjects), maxlen)))
    return "".join(parts)


# ---- handwritten cases ----------------------------------------------------

def hand() -> list[str]:
    cs = []
    # literals, the empty pattern, empty subjects, spaces, case
    cs.append(test(
        group("abc", ["abc", "ab", "abcd", "", "ABC", "xabc"]),
        group("", ["", "a", " "]),
        group("a b", ["a b", "ab", "a  b"]),
        group("a ", ["a ", "a"]),
        group(" ", [" ", "", "  "]),
        group("x", []),
        group("^ab$", ["^ab$", "ab"]),
        group("a,b;c=d!", ["a,b;c=d!", "a,b;c=d"]),
    ))
    # dot and the basic quantifiers
    cs.append(test(
        group("a.c", ["abc", "a c", "a.c", "a*c", "ac", "abbc"]),
        group("...", ["xyz", "   ", "ab", "abcd"]),
        group(".*", ["", "anything at all ~!", "\\"]),
        group("ab*c", ["ac", "abc", "abbbbc", "abd"]),
        group("ab+c", ["ac", "abc", "abbbbc"]),
        group("ab?c", ["ac", "abc", "abbc"]),
        group("a*a*a*", ["", "a", "aaaaaaa", "aab"]),
        group("(ab)*", ["", "ab", "abab", "aba", "ba"]),
        group("(ab)+", ["", "ab", "ababab"]),
        group("(ab)?c", ["c", "abc", "ababc"]),
    ))
    # stacked quantifiers
    cs.append(test(
        group("a**", ["", "a", "aaaa", "b"]),
        group("a+?", ["", "a", "aaa"]),
        group("a?+", ["", "aaaa"]),
        group("a*?", ["", "aa"]),
        group("a??", ["", "a", "aa"]),
        group("a+*", ["", "aaa"]),
        group("a{2}{3}", ["aaaaaa", "aaaa", "aaaaa", "aaaaaaa"]),
        group("a{2}*", ["", "aa", "aaa", "aaaa"]),
        group("a{2,3}{2}", ["aaa", "aaaa", "aaaaa", "aaaaaa", "aaaaaaa"]),
        group("a?{2}", ["", "a", "aa", "aaa"]),
        group("(ab){2}+", ["abab", "ababab", "abababab", "ab"]),
    ))
    # alternation, precedence, grouping, empty alternatives
    cs.append(test(
        group("ab|cd", ["ab", "cd", "abd", "acd", "abcd", ""]),
        group("a|b*", ["a", "", "bbb", "ab", "abbb"]),
        group("ab*|c", ["a", "abbb", "c", "abc", "cc"]),
        group("(a|b)c", ["ac", "bc", "c", "abc"]),
        group("a(b|c)*d", ["ad", "abcbd", "abe", "abd"]),
        group("a|", ["a", "", "aa"]),
        group("|a", ["a", ""]),
        group("|", ["", "a"]),
        group("||", ["", "|"]),
        group("(a|)b", ["ab", "b", "aab"]),
        group("()", ["", "x"]),
        group("()*", ["", "a"]),
        group("(|)+", [""]),
        group("a()b", ["ab", "a b"]),
        group("a(|b)c", ["ac", "abc", "abbc"]),
        group("((a))((b)|(c))", ["ab", "ac", "abc"]),
        group("(a|ab)(c|bcd)", ["abcd", "abc", "ac", "abbcd"]),
        group("x(a|b|c|)*y", ["xy", "xabcabcy", "xay", "xdy"]),
    ))
    # bounded repetition
    cs.append(test(
        group("a{3}", ["aa", "aaa", "aaaa"]),
        group("a{2,4}", ["a", "aa", "aaa", "aaaa", "aaaaa"]),
        group("a{2,}", ["a", "aa", "aaaaaaaaaa"]),
        group("a{0}", ["", "a"]),
        group("a{0,0}b", ["b", "ab"]),
        group("a{0,}", ["", "aaaaa"]),
        group("a{0,1}", ["", "a", "aa"]),
        group("a{1,1}", ["a", ""]),
        group("(ab){2,3}", ["ab", "abab", "ababab", "abababab"]),
        group("(a|bc){2}", ["aa", "abc", "bca", "bcbc", "a", "abca"]),
        group("a{003}", ["aaa", "aa"]),
        group("a{0000000000000000000000000000002,00000000000000000000000000000000003}", ["a", "aa", "aaa", "aaaa"]),
        group("a{100}", ["a" * 100, "a" * 99, "a" * 101]),
        group("a{1,100}", ["a", "a" * 100, "b", ""]),
        group("a{100,}", ["a" * 99, "a" * 100, "a" * 250]),
        group("a{5,5}", ["aaaaa", "aaaa"]),
        group("x{2}y{1,2}z{0,}", ["xxy", "xxyyzzz", "xy", "xxyyy"]),
        group(".{3,5}", ["ab", "abc", "a c d", "abcdef"]),
    ))
    # escapes
    cs.append(test(
        group("a\\.b", ["a.b", "axb"]),
        group("\\*\\+\\?", ["*+?", "", "**"]),
        group("\\\\", ["\\", "\\\\", ""]),
        group("\\\\*", ["", "\\\\\\", "\\*"]),
        group("\\[\\]\\(\\)\\{\\}", ["[](){}", "[]"]),
        group("a\\|b", ["a|b", "a", "b"]),
        group("\\^\\-", ["^-", "-"]),
        group("\\.*", ["", "....", "ab"]),
        group("\\{2\\}", ["{2}", "", "aa"]),
        group("(\\()+", ["(", "(((", ""]),
    ))
    # character classes
    cs.append(test(
        group("[abc]", ["a", "b", "c", "d", "", "ab"]),
        group("[a-c]x", ["ax", "bx", "cx", "dx", "`x"]),
        group("[^abc]", ["a", "d", " ", "~", "", "dd"]),
        group("[a-]", ["a", "-", "b"]),
        group("[-a]", ["a", "-", "b"]),
        group("[^-]", ["-", "a"]),
        group("[a-c-e]", ["a", "b", "c", "-", "e", "d"]),
        group("[--/]", ["-", ".", "/", "0", ","]),
        group("[\\]]", ["]", "\\"]),
        group("[\\\\]", ["\\", "]"]),
        group("[\\^]", ["^", "a"]),
        group("[a^]", ["a", "^", "b"]),
        group("[^^]", ["^", "a"]),
        group("[[]", ["[", "]"]),
        group("[.]", [".", "a"]),
        group("[*+?(|){}$]+", ["*+?(|){}$", "a"]),
        group("[a-a]", ["a", "b"]),
        group("[ -~]*", ["", "Hello, World! ~ {} []", "\\"]),
        group("[^ -~]", ["a", " ", "~"]),
        group("[A-z]", ["A", "z", "_", "[", "^", "`", "a", "@", "{"]),
        group("[\\-]", ["-", "\\"]),
        group("[a\\-z]", ["a", "-", "z", "b"]),
        group("[\\--/]", ["-", ".", "/"]),
        group("[ ]", [" ", ""]),
        group("[0-9]{3}-[0-9]{4}", ["555-1234", "55-12345", "555 1234", "abc-defg"]),
        group("[a-cx-z]+", ["abcxyz", "abd", "zzz"]),
        group("[^a-c]+", ["xyz", "xbz", "   "]),
        group("[^\\]]", ["]", "a"]),
        group("[\\[-\\]]", ["[", "\\", "]", "^"]),
        group("[!-!]", ["!", "\""]),
    ))
    # invalid patterns: one rule at a time
    bad = [
        # parentheses
        "(", ")", "(a", "a)", "(a))", "((a)", ")(", "a(b|c", "(()",
        # nothing to repeat
        "*", "+a", "?", "{2}", "a|*", "(*a)", "(+)", "(?:a)", "a|+b", "|?", "{",
        # braces
        "a{", "a{2", "a{,3}", "a{2,3", "a{a}", "a{ 2}", "a{2 }", "a{2, 3}", "a{3,2}", "a{-1}", "a{2,3,4}", "a{}",
        "a{,}", "a{101}", "a{0,101}", "a{100,101}", "a{99999999999999999999999}",
        "a{18446744073709551617}", "a{4294967297}", "a{1}}",
        # stray closers
        "a}", "}", "]", "a]", "a]b", "[a]]",
        # escapes
        "\\", "a\\", "\\d", "\\n", "\\$", "\\ ", "\\a", "\\w+", "[\\d]", "[a\\", "\\/",
        # classes
        "[z-a]", "[]", "[^]", "[]a]", "[abc", "[", "[^", "[a-\\]]", "[a-]]", "[b-a-c]", "[a--]", "a[", "[\\]",
        "[^]a]", "[z-a]*|abc",
    ]
    cs.append(test(*(group(p, ["", "a"]) for p in bad)))
    # invalid patterns with zero subjects, valid with zero, mixed
    cs.append(test(
        group("(", []),
        group("a", []),
        group("a", ["a"]),
        group("[", []),
        group("a{3,2}", ["aaa", "aa", ""]),
        group("[x]", ["x"]),
        group("", []),
        group("", [""]),
    ))
    return cs


# ---- stress: patterns that make backtracking exponential -----------------

def stress(r) -> list[str]:
    cs = []
    # classic exponential patterns against long runs of one character
    n = 3000
    cs.append(test(
        group("(a*)*b", ["a" * 30, "a" * n, "a" * n + "b", "a" * (n - 1) + "ba"]),
        group("(a|a)*c", ["a" * 40, "a" * n, "a" * n + "c"]),
        group("(a|aa)*b", ["a" * 60, "a" * n, "a" * n + "b"]),
        group("(a+)+b", ["a" * 40, "a" * n, "a" * n + "b"]),
        group("(x+x+)+y", ["x" * 40, "x" * n, "x" * n + "y"]),
        group("(a*)*(b*)*(a|b)*c", ["ab" * 30, "ab" * (n // 2), "ab" * (n // 2) + "c"]),
        group("((a?)*)*a{20}", ["a" * 19, "a" * 20, "a" * n]),
        group("(.*a){12}", ["a" * 11 + "b" * 40, "ab" * 50, "b" * n + "a" * 11, "ba" * (n // 2)]),
    ))
    # (a?){n}a{n} against a^n: 2^n backtracking paths
    cs.append(test(
        group("(a?){30}a{30}", ["a" * 30, "a" * 29, "a" * 60, "a" * 61]),
        group("(a?){60}a{60}", ["a" * 60, "a" * 59, "a" * 120, "a" * 121, "a" * 90]),
        group("(a?){100}a{100}", ["a" * k for k in (99, 100, 101, 150, 199, 200, 201)]),
        group("(a?a?){50}a{100}", ["a" * k for k in (99, 100, 150, 200, 201)]),
    ))
    # nested bounded repetition
    cs.append(test(
        group("((a{2,3}){3,5}){2,4}", ["a" * k for k in range(0, 70)]),
        group("((a|b){10,20}c?){5,10}", [
            "".join(r.choice("ab") for _ in range(k)) for k in (49, 50, 120, 200, 201)
        ] + ["ab" * 40 + "c" + "ba" * 40, "abc" * 33, "c" + "ab" * 30]),
        group("((a*){5}b?){10}", ["a" * 1500, "a" * 1500 + "b", ("a" * 50 + "b") * 10, ("a" * 50 + "b") * 11]),
        group("(((a|b)?){10}){10}c", ["ab" * 50 + "c", "ab" * 50 + "ac", "ab" * 50, "c", "a" * 101 + "c"]),
        group("a{1,100}", ["a" * 101, "a" * 100]),
        group("(a{1,5}){1,100}b", ["a" * 500 + "b", "a" * 501 + "b", "a" * 499 + "b", "a" * 500, "b"]),
    ))
    # automata with many simultaneously live states: (a|b)*a(a|b){k}
    subs = ["".join(r.choice("ab") for _ in range(2000)) for _ in range(4)]
    subs += ["a" * 60, "b" * 60, "a" + "b" * 99, "ab" * 1000 + "a" * 30]
    cs.append(test(
        group("(a|b)*a(a|b){30}", subs),
        group("[ab]*a[ab]{99}", subs),
        group("(.*)*x(.*)*y(.*)*", ["x" * 1000, "x" * 1000 + "y", "y" * 500 + "x" * 500]),
        group("(a|b|ab)*c", ["ab" * 1000, "ab" * 1000 + "c"]),
        group("([a-c]*b[a-c]*){6}", ["b" * 6, "a" * 500, "ab" * 300, "c" * 400 + "b" * 5]),
    ))
    # long subjects, many groups mixing everything
    parts = []
    for i in range(40):
        k = i % 5
        if k == 0:
            pat = "(a|b|ab|ba)*(c|$)"
            subj = ["".join(r.choice("ab") for _ in range(r.randint(500, 1500))) + r.choice(["c", "$", "", "d"])
                    for _ in range(3)]
        elif k == 1:
            pat = "([^c]*c){%d}[^c]*" % r.randint(5, 20)
            subj = ["".join(r.choice("abcc") for _ in range(r.randint(10, 60))) for _ in range(20)]
        elif k == 2:
            pat = "(a?){%d}(a|b)*b{2,3}" % r.randint(20, 40)
            subj = ["a" * r.randint(30, 400) + "b" * r.randint(1, 4) for _ in range(5)]
        elif k == 3:
            pat = "((ab|a)(bc|c)?)+d"
            subj = ["".join(r.choice(["ab", "a", "bc", "c", "abc"]) for _ in range(r.randint(100, 400)))
                    + r.choice(["d", "", "e"]) for _ in range(4)]
        else:
            pat = "(.?){50}.{50}"
            subj = ["x" * r.randint(45, 105) for _ in range(6)]
        parts.append(group(pat, subj))
    cs.append(test(*parts))
    return cs


def cases() -> list[str]:
    r = random.Random(1212)
    cs = hand()
    cs.append(random_test(r, 60, 2, 2, 8))
    cs.append(random_test(r, 150, 3, 3, 12))
    cs.append(random_test(r, 150, 3, 3, 12, alphabet="ab", invalid_rate=0.5))
    cs.append(random_test(r, 300, 3, 4, 20, alphabet="abcd.", maxlen=20))
    cs.append(random_test(r, 200, 4, 5, 30, alphabet="ab", maxlen=40))
    cs += stress(r)
    return cs
