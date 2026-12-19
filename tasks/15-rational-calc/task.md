---
title: Exact rational calculator
tags: hard, parsing, bigint, rationals, errors, rounding
time_limit: 5
---
Write an exact calculator for rational numbers. Numerators and denominators are arbitrary-precision integers: values routinely have hundreds or thousands of digits, far beyond 64 or 128 bits, and nothing may be rounded or approximated except where the `: K` form below asks for it. Never use floating point.

The input is ASCII. Each line is one statement. Variables keep their values from one line to the next.

## Tokens

Spaces and tabs may appear between any two tokens and at the start and end of a line; they are never required (`x=2^-3` is fine). The tokens are:

- NUMBER: one or more decimal digits, optionally followed by `.` and one or more decimal digits. It is read greedily, and a `.` that is not followed by a digit does not belong to the number. Leading and trailing zeros are allowed. The value is exact: `1.25` is 5/4, `0.1` is 1/10, `007.50` is 15/2, `3.0` is 3. So `1.`, `.5` and `1.2.3` are syntax errors (a `.` outside a NUMBER is an invalid character).
- NAME: a letter or `_`, followed by any number of letters, digits and `_`. Names are case-sensitive. A name is read greedily, so `2x` is the NUMBER `2` followed by the NAME `x` (a syntax error, since there is no implicit multiplication).
- The six names `floor`, `ceil`, `round`, `abs`, `num` and `den` are function names. They are reserved: they can only be used as a function call `f(...)`, never as a variable.
- The operator characters `+ - * / ^ ( ) = :`.

Any other character (for example `.`, `,`, `#`, `%`, `!`) anywhere on the line makes the line a syntax error.

## Grammar

A line that is empty or contains only spaces and tabs is blank: it is ignored and prints nothing. Every other line must match `statement`:

```
statement := VAR "=" expr
           | expr
           | expr ":" PLACES
expr      := term (("+" | "-") term)*
term      := factor (("*" | "/") factor)*
factor    := "-" factor | power
power     := atom ("^" factor)?
atom      := NUMBER | VAR | FUNC "(" expr ")" | "(" expr ")"
```

`VAR` is a NAME that is not a function name, `FUNC` is a function name. `PLACES` is a NUMBER without a `.` whose value is at most 100 (leading zeros allowed, so `: 007` means 7 places). There is no unary plus, no implicit multiplication, and `=` and `:` appear at most once, only as shown.

What the grammar means:

- `+ - * /` are left-associative: `8 - 3 - 2` is 3, `8 / 4 / 2` is 1.
- `^` is right-associative: `2^3^2` is `2^(3^2)` = 512.
- Unary minus binds looser than `^` and tighter than `* /`: `-2^2` is `-(2^2)` = -4, `(-2)^2` is 4, `-2 * 3` is `(-2) * 3`.
- The exponent of `^` may itself start with unary minus: `2^-3` is 1/8, `2^-1^2` is `2^(-(1^2))` = 1/2, and `2^--2` is 4.
- `x = 1 : 2` and `(x) = 1` are syntax errors.

## Values and operations

Every value is a rational number p/q, always kept in lowest terms with q > 0.

- `a + b`, `a - b`, `a * b`, `a / b`: exact. `a / 0` is an error.
- `a ^ b`: `b` must be an integer (a value whose denominator is 1, so `2^(4/2)` and `2^1.0` are fine), otherwise error `non-integer exponent`. If |b| > 1000 the error is `exponent too large` (this holds for every base, including 0, 1 and -1). Otherwise `a^0` = 1 for every `a` (including `0^0` = 1), `a^b` for b > 0 is a multiplied by itself b times, and `a^b` for b < 0 is `1 / a^(-b)`, which is a division by zero when a = 0. These checks are made in exactly this order: non-integer, too large, division by zero.
- `floor(a)`: the largest integer ≤ a, so `floor(-7/2)` = -4. `ceil(a)`: the smallest integer ≥ a, so `ceil(-7/2)` = -3.
- `round(a)`: the nearest integer; exact halves round away from zero, so `round(5/2)` = 3, `round(-5/2)` = -3, `round(-3/2)` = -2, `round(-7/3)` = -2.
- `abs(a)`: the absolute value.
- `num(a)` and `den(a)`: the numerator and denominator of a in lowest terms with positive denominator: `num(-6/4)` = -3, `den(-6/4)` = 2, `num(0)` = 0, `den(0)` = 1.

## Evaluation and errors

First the whole line is checked against the grammar; if it does not match, print `ERROR syntax` and nothing else happens (no variable changes).

Otherwise the expression is evaluated left to right, depth first: both operands of a binary operator are evaluated, the left one completely before the right one, then the operator is applied; for `^` the base is evaluated before the exponent; a function evaluates its argument and then applies itself. The first error that happens stops the evaluation of the line and is printed. The possible errors are:

- `ERROR undefined variable NAME` when a variable that has not been assigned yet is read (NAME is the variable as written);
- `ERROR division by zero` for `/` with a zero right operand and for `0^b` with b < 0;
- `ERROR non-integer exponent`;
- `ERROR exponent too large`.

So `1/0 + y` prints `ERROR division by zero` and `y + 1/0` prints `ERROR undefined variable y` when y is undefined.

If evaluation succeeds:

- `VAR = expr` stores the value in the variable (creating it or replacing its old value) and prints the value. A statement whose evaluation fails leaves the variable unchanged: a new variable stays undefined and an old one keeps its old value. The right side sees the old value, so `x = x + 1` with x undefined is `ERROR undefined variable x`.
- `expr` prints the value.
- `expr : K` prints the value rounded to exactly K digits after the decimal point.

## Output format

Print exactly one line for every non-blank input line, in order.

A value p/q (lowest terms, q > 0) is printed as `p/q`, or as just `p` when q = 1. Negative values have a single `-` in front of the numerator (`-3/4`), zero is `0`, and there is never a `-0`, a `+`, a leading zero or a space.

With `: K` the value is first rounded to the nearest multiple of 10^-K, exact halves away from zero (so this is `round(a * 10^K) / 10^K`). That rounded value is printed as an optional `-`, the integer part in decimal without leading zeros (`0` if it is zero), and then, only when K > 0, a `.` followed by exactly K digits. The `-` is printed only when the rounded value is negative, so a value that rounds to zero never gets a minus sign. Examples: `2/3 : 0` is `1`, `-1/2 : 0` is `-1`, `1/8 : 2` is `0.13`, `-1/8 : 2` is `-0.13`, `-2/3 : 3` is `-0.667`, `-1/1000 : 2` is `0.00`, `5 : 2` is `5.00`.

## Input limits

- At most 3000 lines, each at most 1000 bytes and ending with `\n`.
- Every NUMBER has at most 60 digits in total.
- At most 200 tokens per line; parentheses nest at most 50 deep.
- On every line, every subexpression that can be evaluated without an error has a value whose numerator and denominator, in lowest terms, have at most 1000 decimal digits each. Before reducing, an intermediate result may be about twice as long. A `^` that fails with an error has no value, so `10^1001` is simply `ERROR exponent too large`.
- The largest tests perform about a thousand operations on values close to that size, so arithmetic must be efficient. In particular, reducing a fraction whose numerator and denominator have 2000 digits must take time roughly proportional to the square of the number of digits; a greatest-common-divisor computation whose cost grows like the cube of the length will exceed the time limit.

### Example input
```text
x = 1/3 + 1/6
x * 4 - 0.25
-2^2 + 2^3^2
(-2/3)^-3
6 / -4
2^100
y + 1/0
1/0 + y
2^0.5
0^-1
2^1001

round(-5/2) floor(1)
x = x + 1
x
floor(-7/2) + ceil(-7/2) * 10
-1/8 : 2
-1/1000 : 2
22/7 : 5
floor = 3
1.
```

### Example output
```text
1/2
7/4
508
-27/8
-3/2
1267650600228229401496703205376
ERROR undefined variable y
ERROR division by zero
ERROR non-integer exponent
ERROR division by zero
ERROR exponent too large
ERROR syntax
3/2
3/2
-34
-0.13
0.00
3.14286
ERROR syntax
ERROR syntax
```
