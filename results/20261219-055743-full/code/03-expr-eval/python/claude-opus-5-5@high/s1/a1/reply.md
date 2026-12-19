The program uses an iterative shunting-yard evaluator with explicit stacks instead of recursive descent. Parentheses can nest 1000 deep and each level can carry up to 1000 unary minus signs, so recursion could get too deep.

**Parsing state.** The parser alternates between two states:
- **Expecting an operand:** it accepts an integer, `(`, or a unary `-`.
- **Expecting an operator:** it accepts a binary operator, `)`, or the end of the line.

Any other token in either state is a syntax error. The same applies to any other character, to an unmatched parenthesis, and to an empty or whitespace-only line.

**Precedence.** Unary minus is a prefix operator with the highest precedence (3), above `*` `/` `%` (2) and `+` `-` (1). Before pushing a binary operator, the parser applies every stacked operator with precedence greater than or equal to it. This makes binary operators left-associative and makes unary minus bind tightest.

**Error order.** A division or modulo by zero sets a flag and yields 0, and evaluation continues. A syntax error anywhere on the line therefore still takes priority over division by zero.

**Division semantics.** Division truncates toward zero and the remainder takes the dividend's sign, as in C. Python integers cannot overflow, and the statement guarantees every value stays within ±10^18.

```python
import sys

def cdiv(a, b):
    q = abs(a) // abs(b)
    if (a < 0) != (b < 0):
        q = -q
    return q

PREC = {'+': 1, '-': 1, '*': 2, '/': 2, '%': 2, 'u': 3}

def evaluate(line):
    n = len(line)
    i = 0
    vals = []
    ops = []
    dz = [False]

    def apply(op):
        if op == 'u':
            vals[-1] = -vals[-1]
            return
        b = vals.pop()
        a = vals.pop()
        if op == '+':
            vals.append(a + b)
        elif op == '-':
            vals.append(a - b)
        elif op == '*':
            vals.append(a * b)
        else:
            if b == 0:
                dz[0] = True
                vals.append(0)
            elif op == '/':
                vals.append(cdiv(a, b))
            else:
                vals.append(a - b * cdiv(a, b))

    expect_operand = True
    while True:
        while i < n and line[i] in ' \t':
            i += 1
        if i >= n:
            break
        c = line[i]
        if expect_operand:
            if c.isdigit() and c in '0123456789':
                j = i
                while j < n and line[j] in '0123456789':
                    j += 1
                vals.append(int(line[i:j]))
                i = j
                expect_operand = False
            elif c == '(':
                ops.append('(')
                i += 1
            elif c == '-':
                ops.append('u')
                i += 1
            else:
                return "ERROR syntax"
        else:
            if c in '+-*/%':
                p = PREC[c]
                while ops and ops[-1] != '(' and PREC[ops[-1]] >= p:
                    apply(ops.pop())
                ops.append(c)
                i += 1
                expect_operand = True
            elif c == ')':
                while ops and ops[-1] != '(':
                    apply(ops.pop())
                if not ops:
                    return "ERROR syntax"
                ops.pop()
                i += 1
            else:
                return "ERROR syntax"
    if expect_operand:
        return "ERROR syntax"
    while ops:
        op = ops.pop()
        if op == '(':
            return "ERROR syntax"
        apply(op)
    if dz[0]:
        return "ERROR division by zero"
    return str(vals[-1])

def main():
    data = sys.stdin.buffer.read().decode('latin-1')
    lines = data.split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    out = []
    for line in lines:
        out.append(evaluate(line))
    if out:
        sys.stdout.write('\n'.join(out) + '\n')

main()
```