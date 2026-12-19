MUTANTS = [
    ("&& evaluates both sides", [(
        '            if need_int(self.eval(e[1], env), e[3]) == 0:\n                return 0\n            return 1 if',
        '            a = need_int(self.eval(e[1], env), e[3])\n            b = need_int(self.eval(e[2], env), e[3])\n            return int(a != 0 and b != 0)\n            return 1 if',
    )]),
    ("floor division", [("q = abs(a) // abs(b)\n            if (a < 0) != (b < 0):", "q = a // b\n            if False:")]),
    ("remainder takes the sign of the divisor", [("            return a - b * q", "            return a % b")]),
    ("64-bit wraparound instead of overflow error", [(
        '    if v < INT_MIN or v > INT_MAX:\n        raise RtErr(line, "overflow")\n    return v',
        "    return (v - INT_MIN) % (1 << 64) + INT_MIN",
    )]),
    ("unary operators bind looser than * / %", [(
        'return ("neg" if op == "-" else "not", self.unary(), line)',
        'return ("neg" if op == "-" else "not", self.mul(), line)',
    )]),
    ("arrays copied when passed to a function", [(
        "r = self.run_stmts(body, [dict(zip(params, vals))])",
        "r = self.run_stmts(body, [dict(zip(params, [v[:] if type(v) is list else v for v in vals]))])",
    )]),
    ("unexpected end of input reported on the last line of the file", [(
        'toks.append(("eof", None, toks[-1][2] if toks else 1))',
        'toks.append(("eof", None, src.count("\\n") + 1))',
    )]),
    ("break also leaves the enclosing loop", [(
        '                if r == "break":\n                    break\n                if r == "return":',
        '                if r == "break":\n                    return r\n                if r == "return":',
    )]),
    ("blocks share the enclosing scope", [(
        "        env.append({})\n        r = self.run_stmts(stmts, env)\n        env.pop()",
        "        r = self.run_stmts(stmts, env)",
    )]),
    ("functions see top-level variables", [
        ("it.run_stmts(main, [{}])", "it.top = {}\n        it.run_stmts(main, [it.top])"),
        ("r = self.run_stmts(body, [dict(zip(params, vals))])", "r = self.run_stmts(body, [self.top, dict(zip(params, vals))])"),
    ]),
    ("arrays printed before are shown as [...]", [("    path.discard(id(v))\n    return s", "    return s")]),
    ("assignment evaluates the right-hand side first", [
        ("    def assign(self, target, rhs, env):\n", "    def assign(self, target, rhs, env):\n        v = self.eval(rhs, env)\n"),
        ("            scope[target[1]] = self.eval(rhs, env)", "            scope[target[1]] = v"),
        ("        i = self.eval(last[2], env)\n        v = self.eval(rhs, env)", "        i = self.eval(last[2], env)"),
    ]),
]
