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
