MUTANTS = [
    ("dot matches only a literal dot", [('return ("set", ALL)', 'return ("set", frozenset("."))')]),
    ("+ treated as *", [('return ("rep", node, 1, None)', 'return ("rep", node, 0, None)')]),
    ("class range excludes its upper end", [("range(ord(lo), ord(hi) + 1)", "range(ord(lo), ord(hi))")]),
    ("{m,n} allows one repetition too many", [("for _ in range(hi - lo):", "for _ in range(hi - lo + 1):")]),
    ("alternation binds tighter than concatenation", [(
        "        while self.peek() is not None and self.peek() not in \"|)\":\n            items.append(self.piece())\n",
        "        while self.peek() is not None and self.peek() not in \"|)\":\n            items.append(self.piece())\n"
        "            while self.peek() == \"|\" and self.i + 1 < len(self.p) and self.p[self.i + 1] not in \"|)\":\n"
        "                self.i += 1\n                items[-1] = (\"alt\", [items[-1], self.piece()])\n",
    )]),
    ("stacked quantifiers rejected", [(
        'while self.peek() is not None and self.peek() in "*+?{":\n            node = self.quant(node)',
        'if self.peek() is not None and self.peek() in "*+?{":\n            node = self.quant(node)',
    )]),
    ("? after a quantifier is a lazy marker", [(
        'if c == "?":\n            return ("rep", node, 0, 1)',
        'if c == "?":\n            return node if self.p[self.i - 2] in "*+?}" else ("rep", node, 0, 1)',
    )]),
    ("{m,n} with m > n accepted", [("if hi is not None and lo > hi:\n            raise Invalid", "if False:\n            raise Invalid")]),
    ("unknown escape is a literal", [("if c is None or c not in ESCAPABLE:", "if c is None:")]),
    ("] right after [ is literal", [(
        "            if c == \"]\":\n                self.i += 1\n                break",
        "            if c == \"]\" and items > 0:\n                self.i += 1\n                break",
    )]),
    ("trailing - starts a range", [(
        'if self.peek() == "-" and self.i + 1 < len(self.p) and self.p[self.i + 1] != "]":',
        'if self.peek() == "-" and self.i + 1 < len(self.p):',
    )]),
    ("lines stripped", [("pattern = lines[i]\n", "pattern = lines[i].strip()\n"),
                        ("subjects = lines[i + 2:i + 2 + k]", "subjects = [s.strip() for s in lines[i + 2:i + 2 + k]]")]),
]
