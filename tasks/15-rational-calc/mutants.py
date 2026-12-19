MUTANTS = [
    ("fractions not reduced", [("    g = gcd(p, q)\n", "    g = 1\n")]),
    ("sign left on the denominator", [("    if q < 0:\n        p, q = -p, -q\n    g", "    if False:\n        p, q = -p, -q\n    g")]),
    ("^ left-associative", [(
        '        if self.kind() == "^":\n            self.take()\n            return ("pow", base, self.factor())\n        return base',
        '        while self.kind() == "^":\n            self.take()\n            neg = self.kind() == "-"\n            if neg:\n                self.take()\n'
        '            e = self.atom()\n            base = ("pow", base, ("neg", e) if neg else e)\n        return base',
    )]),
    ("unary minus binds tighter than ^", [
        ('        if self.kind() == "-":\n            self.take()\n            return ("neg", self.factor())\n        return self.power()',
         '        return self.power()'),
        ('            return node\n        raise SyntaxErr', '            return node\n        if kind == "-":\n            return ("neg", self.atom())\n        raise SyntaxErr'),
    ]),
    ("round: ties to even", [(
        "    n = (2 * abs(p) + q) // (2 * q)\n    return -n if p < 0 else n",
        "    f, r = divmod(p, q)\n    return f + (1 if 2 * r > q or (2 * r == q and f % 2) else 0)",
    )]),
    ("round: floor(x + 1/2), ties toward +infinity", [(
        "    n = (2 * abs(p) + q) // (2 * q)\n    return -n if p < 0 else n",
        "    return (2 * p + q) // (2 * q)",
    )]),
    ("floor truncates toward zero", [(
        "    return a[0] // a[1]  # Python // rounds toward minus infinity",
        "    return abs(a[0]) // a[1] * (1 if a[0] >= 0 else -1)",
    )]),
    ("64-bit wraparound of numerators", [("    return (p // g, q // g)", "    return ((p // g + 2**63) % 2**64 - 2**63, q // g)")]),
    ("decimal literal read as a float", [(
        "    return make(int(whole + frac), 10 ** len(frac))",
        "    return make(*float(text).as_integer_ratio())",
    )]),
    (": K takes the sign from the unrounded value (-0.00)", [('    sign = "-" if n < 0 else ""', '    sign = "-" if a[0] < 0 else ""')]),
    ("right operand evaluated before the left one", [(
        "    a = ev(node[2], env)\n    b = ev(node[3], env)",
        "    b = ev(node[3], env)\n    a = ev(node[2], env)",
    )]),
    ("exponent size checked before integrality", [(
        '    if e[1] != 1:\n        raise CalcError("non-integer exponent")\n    n = e[0]\n    if abs(n) > MAX_EXP:\n        raise CalcError("exponent too large")',
        '    n = e[0]\n    if abs(n) > MAX_EXP:\n        raise CalcError("exponent too large")\n    if e[1] != 1:\n        raise CalcError("non-integer exponent")',
    )]),
]
