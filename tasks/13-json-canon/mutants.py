MUTANTS = [
    ("keys sorted by UTF-16 code units", [
        ("members.sort(key=lambda m: m[0])", 'members.sort(key=lambda m: m[0].encode("utf-16-be", "surrogatepass"))'),
    ]),
    ("keys sorted by their escaped output text", [
        ("members.sort(key=lambda m: m[0])", "members.sort(key=lambda m: enc(m[0]))"),
    ]),
    ("unpaired surrogates silently replaced by U+FFFD", [
        ("if self.surrogate is None:\n                    self.surrogate = at", "if False:\n                    self.surrogate = at"),
    ]),
    ("surrogate error reported before the rest is syntax-checked", [
        ("if self.surrogate is None:\n                    self.surrogate = at",
         "if self.surrogate is None:\n                    raise SurrogateFound(at)"),
        ("class SyntaxErr(Exception):",
         "class SurrogateFound(Exception):\n    pass\n\n\nclass SyntaxErr(Exception):"),
        ("    except SyntaxErr as e:\n        return f\"ERROR {offset(data, e.pos)}\\n\"",
         "    except SyntaxErr as e:\n        return f\"ERROR {offset(data, e.pos)}\\n\"\n"
         "    except SurrogateFound as e:\n        return f\"SURROGATE {offset(data, e.args[0])}\\n\""),
    ]),
    ("leading zeros accepted", [
        ('if j < n and s[j] == "0":\n            j += 1\n        elif', "if False:\n            pass\n        elif"),
        ('"1" <= s[j] <= "9":\n            j = DIGITS', '"0" <= s[j] <= "9":\n            j = DIGITS'),
    ]),
    ("trailing comma accepted in arrays", [
        ('                j = self.ws(j + 1)\n                continue\n            if j < self.n and s[j] == "]":',
         '                j = self.ws(j + 1)\n                if j < self.n and s[j] == "]":\n                    return "[" + ",".join(items) + "]", j + 1\n'
         '                continue\n            if j < self.n and s[j] == "]":'),
    ]),
    ("offsets counted in code points instead of bytes", [
        ('return len(data[:i].encode("utf-8"))', "return i"),
    ]),
    ("bad number reported at the start of the number", [
        ("            j = self.number(i)\n", "            try:\n                j = self.number(i)\n            except SyntaxErr:\n                raise SyntaxErr(i)\n"),
    ]),
    ("non-ASCII written as \\u escapes", [
        ('return \'"\' + s.translate(ESC) + \'"\'',
         'return \'"\' + "".join(c if ord(c) < 128 else "\\\\u%04x" % ord(c) if ord(c) < 0x10000 else '
         '"\\\\u%04x\\\\u%04x" % (0xD7C0 + (ord(c) >> 10), 0xDC00 + (ord(c) & 0x3FF)) for c in s.translate(ESC)) + \'"\''),
    ]),
    ("uppercase hex in control escapes", [
        ('ESC.setdefault(_c, "\\\\u%04x" % _c)', 'ESC.setdefault(_c, "\\\\u%04X" % _c)'),
    ]),
    ("duplicates compared as written, not decoded", [
        ("kid = key\n", "kid = s[ks:j]\n"),
    ]),
    ("last duplicate reported instead of first", [
        ("if kid in seen and self.dup is None:", "if kid in seen:"),
    ]),
]
