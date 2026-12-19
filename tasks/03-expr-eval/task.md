---
title: Expression evaluator
tags: easy, parsing, recursion, errors, integers
time_limit: 5
---
Evaluate integer arithmetic expressions, one per line.

Grammar (spaces and tabs may appear between any tokens):

```
expr    := term (("+" | "-") term)*
term    := unary (("*" | "/" | "%") unary)*
unary   := "-" unary | primary
primary := INTEGER | "(" expr ")"
INTEGER := one or more decimal digits (leading zeros allowed)
```

Binary operators are left-associative. Unary minus binds tighter than every binary operator, so `-7 / 2` means `(-7) / 2`. There is no unary plus.

Semantics are 64-bit signed integers. `/` truncates toward zero and `%` takes the sign of the dividend (like C), so `-7 / 2 = -3` and `-7 % 3 = -1`. Every literal is at most 10^18. On every line, including lines that end up as an error, no intermediate value leaves the range [-10^18, 10^18], whatever value you give a division by zero and whether you evaluate while parsing or after.

For each line print:

- `ERROR syntax` if the line does not match the grammar (including empty lines, lines with only whitespace, and any other character such as `.` or `^`);
- otherwise `ERROR division by zero` if any `/` or `%` in the expression has a zero right operand (every subexpression is evaluated, there is no short-circuiting);
- otherwise the value.

## Input

Zero or more lines, each terminated by `\n`, each up to 10 000 bytes. Parentheses nest at most 1000 deep, and at most 1000 unary minus signs appear in a row.

## Output

One line per input line.

### Example input
```text
1 + 2 * 3
(1 + 2) * 3
-7 / 2
-7 % 3
10 / (5 - 5)
2 * (3 + 4
--5
```

### Example output
```text
7
9
-3
-1
ERROR division by zero
ERROR syntax
5
```
