import importlib.util
import random
from pathlib import Path

_spec = importlib.util.spec_from_file_location("ref13", Path(__file__).with_name("reference.py"))
ref = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ref)

# Small focused cases. Each is a whole input; "\n" is appended unless the case already ends with one.
HAND = [
    # --- valid documents ---
    '{"b": 1, "a": [true, false, null], "c": {}}',
    '{ "x" : { } , "y" : [ [ ] , { } ] }',
    '"hello, world"',
    '1.0E+2',
    '[0, -0, 0.0, -0.5e-0, 1e007, 2E+3, 12345678901234567890123456789, 1e400, 1.000000000000000000001]',
    r'"\"\\\/\b\f\n\r\t"',
    r'"\u0000\u0001\u001F\u001f\u0020\u007f\u0041\u00e9\u00E9\u20ac\u2028\uFEFF\uffff"',
    '"\x7f héllo wörld 日本語 😀 \u2028 \ufeff / ~"',
    r'"\uD83D\uDE00\ud834\udd1e\uDBFF\uDFFF\uD800\uDC00\ud83d\UDE00"'.replace(r"\UDE00", r"\uDE00"),
    # sorting: code point order, not UTF-16 order, not escaped-text order
    '{"😀": 1, "\uff61": 2, "\\uFF61x": 3, "a": 4, "": 5, "\ue000": 6, "\\ud83c\\udf89": 7}',
    r'{"\u0062": 1, "a": 2, "\"": 3, "#": 4, "\n": 5, "A": 6, "\\": 7, "[": 8, "\u001f": 9, " ": 10}',
    '{"ab": 1, "a": 2, "abc": 3, "b": 0, "aa": 4, "a\\u0000": 5}',
    '{"z": 1, "é": 2, "e\u0301": 3, "\u00ff": 4, "\u0100": 5, "~": 6}',
    '{"\U00010000": 1, "\uffff": 2, "\ufffd": 3, "\U0010ffff": 4, "\U0001f600": 5, "\U00020000": 6}',
    '[{"b": 1, "a": 2}, {"d": {"z": [], "y": {"q": 1, "p": 2}}, "c": 3}]',
    # same key in different objects is fine
    '[{"a": 1}, {"a": 2}, {"a": {"a": {"a": 3}}}]',
    # --- duplicates ---
    '{"a": 1, "a": 2}',
    '{"é": 1, "\\u00e9": 2}',
    '{"😀": 1, "\\ud83d\\ude00": 2}',
    r'{"\u000a": 1, "\n": 2}',
    '{"a": {"x": 1, "x": 2}, "a": 3}',
    '{"a": 1, "a": 2, "b": {"x": 1, "x": 2}}',
    '{"b": 1, "a": 1, "b": 2, "a": 2}',
    '{"k": 1, "K": 2, "k ": 3, "e\u0301": 4, "é": 5}',
    '{"a": 1, "a": 2, "b": tru}',
    r'{"a": 1, "a": 2, "b": "\uDC00"}',
    # --- unpaired surrogates ---
    r'"\uD800"',
    r'"ab\uDC00"',
    r'"\uD800\uD800\uDC00"',
    r'"\uDC00\uD800"',
    r'"\uD83D\uDE00\uDE00"',
    '"é\\uD800"',
    '["😀", "日本\\udbff "]',
    '"\\ud800\U0001f600"',
    r'{"k\uDFFF": 1}',
    r'["\uD800", "x" "y"]',
    r'["\uDBFF\uDFFF", "\uDBFF", "\uDC00"]',
    # --- syntax errors ---
    '   \t',
    '01',
    '[-01]',
    '-',
    '[1.]',
    '1.e5',
    '.5',
    '+1',
    '[1e]',
    '[1e5e3]',
    '[0x10, 1]',
    '[1,]',
    '{"a": 1,}',
    '[,1]',
    '{"a" 1}',
    '{1: 2}',
    '{"a":}',
    '[tru]',
    'nulll',
    '[1 2]',
    '[1] [2]',
    '["a\tb"]',
    '"line\nbreak"',
    r'"\x41"',
    r'"\u12G4"',
    r'"\u004"',
    '[NaN]',
    '[1,\x0c2]',
    '[1,\u00a02]',
    '\ufeff[1]',
    '["ok\x01"]',
    '["日本", x]',
    '{"😀":tru}',
    '{"é":1, "\U0001f600" 2}',
    '{"a": [1, {"b": ',
    '"unterminated',
    r'"\uD800\uDZ00"',
    '[' * 500 + ']' * 500,
    '[{"a":' * 249 + '[[]]' + '}]' * 249,
    '[' * 500 + '1' + ']' * 499,
    '[' * 499 + '"\\uDE00"' + ']' * 499,
]

PRINT_ASCII = [chr(c) for c in range(0x20, 0x7F)]
CTRL = [chr(c) for c in range(0x00, 0x20)]
OTHER = list("\x7féßñüΩжÿĀ€\u2028\u0301\u00a0\ufeff\ue000\uf8ff\ufb01\uff61\uffe5\ufffd日本語中文") + [
    "\U0001f600", "\U0001f389", "\U0001d11e", "\U00020000", "\U00010000", "\U0010ffff", "\U0001f1fa",
]
KEY_CHARS = list('aAbz_~"\\/\n\t \x00\x1f') + ["é", "ÿ", "\uff61", "\ue000", "\ufffd", "\U0001f600", "\U00010000", "\U0010ffff", "日"]


def ws(r: random.Random, p: float = 0.5) -> str:
    if r.random() > p:
        return ""
    return "".join(r.choice(" \t\n  ") for _ in range(r.randint(1, 3)))


def esc_u(r: random.Random, u: int) -> str:
    h = "%04x" % u
    return "\\u" + (h.upper() if r.random() < 0.5 else h)


def ser_char(r: random.Random, c: str) -> str:
    o = ord(c)
    x = r.random()
    short = {'"': '\\"', "\\": "\\\\", "\b": "\\b", "\f": "\\f", "\n": "\\n", "\r": "\\r", "\t": "\\t"}
    if c in short:
        return short[c] if x < 0.7 else esc_u(r, o)
    if o < 0x20:
        return esc_u(r, o)
    if c == "/":
        return "/" if x < 0.5 else ("\\/" if x < 0.8 else esc_u(r, o))
    if o > 0xFFFF:
        if x < 0.5:
            return c
        v = o - 0x10000
        return esc_u(r, 0xD800 + (v >> 10)) + esc_u(r, 0xDC00 + (v & 0x3FF))
    return c if x < 0.8 else esc_u(r, o)


def ser_str(r: random.Random, s: str) -> str:
    return '"' + "".join(ser_char(r, c) for c in s) + '"'


def rand_text(r: random.Random, lo: int, hi: int) -> str:
    out = []
    for _ in range(r.randint(lo, hi)):
        x = r.random()
        out.append(r.choice(PRINT_ASCII) if x < 0.6 else r.choice(OTHER) if x < 0.9 else r.choice(CTRL))
    return "".join(out)


def rand_key(r: random.Random) -> str:
    return "".join(r.choice(KEY_CHARS) for _ in range(r.randint(0, 3)))


def rand_number(r: random.Random) -> str:
    s = "-" if r.random() < 0.3 else ""
    x = r.random()
    if x < 0.2:
        s += "0"
    elif x < 0.9:
        s += str(r.randint(1, 9)) + "".join(r.choice("0123456789") for _ in range(r.randint(0, 6)))
    else:
        s += str(r.randint(1, 9)) + "".join(r.choice("0123456789") for _ in range(r.randint(20, 40)))
    if r.random() < 0.3:
        s += "." + "".join(r.choice("0123456789") for _ in range(r.randint(1, 5)))
    if r.random() < 0.2:
        s += r.choice("eE") + r.choice(["", "+", "-"]) + "".join(r.choice("0123456789") for _ in range(r.randint(1, 3)))
    return s


def rand_doc(r: random.Random, depth: int, width: int) -> str:
    """Serialized random valid JSON value (no duplicate keys, no unpaired surrogates)."""
    x = r.random()
    if depth > 0 and x < 0.3:
        items = [rand_doc(r, depth - 1, width) for _ in range(r.randint(0, width))]
        if not items:
            return "[" + ws(r) + "]"
        return "[" + ",".join(ws(r) + it + ws(r) for it in items) + "]"
    if depth > 0 and x < 0.6:
        keys = {}  # a dict, not a set: set order changes between Python processes
        for _ in range(r.randint(0, width)):
            keys[rand_key(r) if r.random() < 0.7 else rand_text(r, 0, 6)] = None
        keys = list(keys)
        r.shuffle(keys)
        if not keys:
            return "{" + ws(r) + "}"
        return "{" + ",".join(
            ws(r) + ser_str(r, k) + ws(r) + ":" + ws(r) + rand_doc(r, depth - 1, width) + ws(r) for k in keys) + "}"
    y = r.random()
    if y < 0.45:
        return ser_str(r, rand_text(r, 0, 12))
    if y < 0.85:
        return rand_number(r)
    return r.choice(["true", "false", "null"])


def doc_of_size(r: random.Random, target: int, depth: int, width: int) -> str:
    parts, size = [], 0
    while size < target:
        d = rand_doc(r, depth, width)
        if d[0] not in "[{":
            continue
        parts.append(d)
        size += len(d.encode("utf-8")) + 2
    return "[" + ",\n".join(parts) + "]"


def wrap(r: random.Random, s: str) -> str:
    return ws(r) + s + ws(r) + "\n"


MUT_INSERT = [",", "]", "}", "[", "{", ":", '"', "\\", "0", "-", ".", "e", "x", "\t", "\x01", "\x0c", "é", "\u00a0",
              "+", "\U0001f600", "\\u", "\\ud800"]


def mutate(r: random.Random, s: str) -> str:
    i = r.randrange(len(s))
    k = r.random()
    if k < 0.35:
        return s[:i] + r.choice(MUT_INSERT) + s[i:]
    if k < 0.6:
        return s[:i] + s[i + 1:]
    if k < 0.8:
        return s[:i] + r.choice(MUT_INSERT) + s[i + 1:]
    if k < 0.9 and i + 1 < len(s):
        return s[:i] + s[i + 1] + s[i] + s[i + 2:]
    return s[:i]


def error_case(r: random.Random, target: int, want: str, near_end: bool = False) -> str:
    """A random document, mutated until the reference answers with `want` (ERROR / SURROGATE / DUPLICATE)."""
    while True:
        base = doc_of_size(r, target, 4, 5)
        for _ in range(200):
            if want == "ERROR":
                s = mutate(r, base) if not near_end else base[:len(base) - 200] + mutate(r, base[len(base) - 200:])
            elif want == "SURROGATE":
                # an unpaired escape somewhere inside a string, after plenty of non-ASCII text
                pos = [m for m in range(len(base) // 2, len(base)) if base[m] == '"' and base[m - 1] not in "\\"]
                if not pos:
                    break
                m = r.choice(pos)
                u = r.choice([0xD800, 0xDBFF, 0xDC00, 0xDFFF, 0xD83D, 0xDE00])
                s = base[:m] + esc_u(r, u) + r.choice(["", "x", "\\n", esc_u(r, 0x41)]) + base[m:]
            else:
                s = base
            inp = wrap(r, s)
            if ref.solve(inp).startswith(want):
                return inp
        # try a fresh base


def dup_case(r: random.Random, target: int) -> str:
    """Valid document with a duplicated key (written with different escapes) somewhere deep inside."""
    while True:
        base = doc_of_size(r, target, 4, 5)
        # find a key start: '"' preceded by '{' or ',' + optional whitespace, inside an object
        starts = [i for i in range(1, len(base)) if base[i] == '"' and base[i - 1] == "{"]
        if not starts:
            continue
        i = r.choice(starts[len(starts) // 3:])
        p = ref.Parser(base)
        key, j = p.string(i)
        dup = ser_str(r, key)
        s = base[:i] + dup + ":" + ws(r) + rand_doc(r, 1, 3) + "," + ws(r) + base[i:]
        inp = wrap(r, s)
        if ref.solve(inp).startswith("DUPLICATE"):
            return inp


def cases() -> list[str]:
    r = random.Random(1313)
    cs = [h if h.endswith("\n") else h + "\n" for h in HAND]
    # medium random valid documents
    for target, depth, width in [(60, 2, 3), (200, 3, 4), (800, 3, 4), (5000, 5, 6), (20000, 6, 5), (60000, 8, 4)]:
        cs.append(wrap(r, doc_of_size(r, target, depth, width)))
    # random errors at random positions
    for target in [100, 200, 400, 1000, 3000, 10000]:
        cs.append(error_case(r, target, "ERROR"))
    cs.append(error_case(r, 20000, "SURROGATE"))
    cs.append(dup_case(r, 3000))
    cs.append(dup_case(r, 30000))
    # big documents (~1 MB): valid, and with an error near the end
    cs.append(wrap(r, doc_of_size(r, 1_000_000, 6, 6)))
    cs.append(error_case(r, 1_000_000, "ERROR", near_end=True))
    for c in cs:
        assert "\r" not in c and "\x00" not in c and len(c.encode("utf-8")) <= 1 << 20, c[:50]
    return cs
