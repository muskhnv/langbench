---
title: Regular expression matcher
tags: hard, parsing, automata, errors, performance
time_limit: 5
---
Decide whether whole strings match regular expressions.

The input consists of groups. Each group is a **pattern** line, then a line with a count `k`, then `k` **subject** lines. For each group, if the pattern is invalid (see below) print one line `INVALID` (even when `k` is 0) and ignore its subjects. Otherwise print, for each subject in order, `YES` if the **entire** subject matches the pattern and `NO` otherwise (a valid pattern with `k = 0` prints nothing).

Matching is always against the whole subject: there are no anchors, and the answer depends only on the set of strings the pattern denotes, not on any matching order.

## Syntax

Patterns and subjects are taken exactly as they appear on their lines: a space is an ordinary character, and an empty line is an empty pattern or an empty subject.

```
regex      := branch ("|" branch)*
branch     := piece*                       (may be empty)
piece      := atom quantifier*
quantifier := "*" | "+" | "?" | "{" NUM "}" | "{" NUM ",}" | "{" NUM "," NUM "}"
atom       := "(" regex ")" | "." | "\" ESCAPABLE | class | LITERAL
class      := "[" "^"? item+ "]"
NUM        := one or more decimal digits
item       := a single class character or a range (see "Classes")
```

The 12 **special characters** are `\ . [ ] ( ) | * + ? { }`. A `LITERAL` is any other single character; it matches exactly itself (case-sensitive). In particular `^`, `$`, `-`, `,` and space are ordinary literals outside classes.

`ESCAPABLE` is one of the 14 characters `\ . [ ] ( ) | * + ? { } ^ -`. An escape `\c` matches exactly the character `c`, both outside and inside classes. A `\` followed by any other character (for example `\d`, `\n`, `\$`, `\ `), or at the very end of the pattern, makes the pattern invalid.

Meaning, from tightest to loosest binding:

1. Atoms: `.` matches any one character; a literal or an escape matches that character; a class matches one character (see below); `( )` groups.
2. Quantifiers (postfix, applied to the piece on their left): `X*` zero or more X; `X+` one or more; `X?` zero or one; `X{m}` exactly m; `X{m,}` at least m; `X{m,n}` between m and n inclusive.
3. Concatenation: `XY` is an X followed by a Y.
4. Alternation: `X|Y` is an X or a Y.

So `ab|cd` means `(ab)|(cd)`, `ab*` means `a(b*)`, and `a|b*` means `a|(b*)`.

- **Stacked quantifiers** are allowed and apply to everything to their left in the piece: `a**` is `(a*)*`, `a{2}{3}` is `(a{2}){3}` (exactly 6 `a`), and `a+?` is `(a+)?`, which also matches the empty string. There are no lazy or possessive quantifiers.
- **Empty branches and groups** are allowed: the empty pattern matches only the empty subject; `a|` matches `a` and the empty string; `()` matches only the empty string; `(|)+` and `()*` are valid.
- **Bounds**: in `{m}`, `{m,}`, `{m,n}` there are no spaces, `m` and `n` are decimal numbers that may have leading zeros and any number of digits, and each value must be at most 100. `{m,n}` needs `m <= n`; `m = n = 0` is allowed (`X{0}` matches only the empty string).

## Classes

A class matches exactly one character. Inside `[` ... `]` only `\`, `]` and `-` are special, plus `^` as the very first character:

- An optional `^` directly after `[` negates the class: it then matches every character that the rest of the class does not match. A `^` anywhere else in the class is literal.
- A `]` always closes the class. To put `]` in a class, write `\]`. So `[]` and `[^]` are empty classes, which are invalid (`[]a]` is invalid too), and a class with no closing `]` is invalid.
- Every other character (including `[`, `.`, `*`, `(`, `|`, `{`, `$`, space) is literal inside a class. An escape `\c` (same 14 escapable characters) stands for the character `c`.
- Items are read from left to right. Each item starts with a class character `x` (an unescaped character other than `]` and `\`, or an escape). If `x` is followed by an unescaped `-` that is **not** immediately followed by `]`, the item is a range `x-y`, where `y` is the next class character (possibly an escape), and it matches every character whose ASCII code is between those of `x` and `y`, inclusive. A range with `x` after `y` in ASCII order is invalid; `x = y` is fine. Otherwise the item is the single character `x`.
- Consequences: `[a-]` and `[-a]` contain `a` and `-`; `[a-c-e]` contains `a b c - e`; `[--/]` is the range from `-` to `/`; `[\--/]` is the same; `[a\-z]` contains `a - z`; `[A-z]` also contains `[ \ ] ^ _` and backtick; `[a--]` is invalid (range from `a` down to `-`).
- A negated class may end up matching nothing (`[^ -~]`); that is valid and never matches.

## Invalid patterns

A pattern is invalid exactly when it does not match the grammar or breaks one of the rules above. That covers:

- unbalanced parentheses: `(a`, `a)`, `)(`;
- a quantifier with nothing to repeat: at the start of the pattern, right after `(`, or right after `|` (`*a`, `(+a)`, `a|?b`, `(?:a)`);
- a `{` that does not form a complete quantifier as defined above (`a{`, `a{,3}`, `a{x}`, `a{2, 3}`, `a{1,2,3}`), a bound above 100 (`a{101}`, `a{99999999999999999999}`), or `{m,n}` with `m > n`;
- a `}` or `]` outside a class that does not close a quantifier or class (`a}`, `]`, `a]`);
- a bad escape or a trailing `\`;
- an empty class, an unterminated class, or a reversed range.

Only one `INVALID` line is printed per invalid pattern, whatever the reason.

## Input

All lines consist of printable ASCII characters (codes 32 to 126) and every line, including the last one, ends with `\n`. `k` is written in decimal without leading zeros or spaces.

Limits:

- at most 2 000 groups and at most 3 MB of input;
- each pattern is at most 200 characters long, and parentheses nest at most 100 deep;
- 0 <= k <= 10 000, and each subject is at most 10 000 characters long;
- for each valid pattern define its **size** as the number of literals, escapes, dots and classes it contains after rewriting, from the innermost out, `X{m}` as m copies of X, `X{m,n}` as m copies of X followed by n−m copies of `X?`, `X{m,}` as m copies of X followed by `X*`, and `X+` as `X X*`. Every valid pattern has size at most 1 000 (for example `(a?){100}a{100}` has size 200, `(ab|c+){3}` has size 12).
- summed over all groups with a valid pattern, (size + 1) × (k + total length of the group's subjects) is at most 2 000 000.
- counting everything, not just the four kinds above: after the same rewriting, every valid pattern contains at most 5 000 literals, escapes, dots, classes, groups and quantifiers in total. This rules out patterns such as `(){0,100}{0,100}{0,100}`, whose rewriting contains no literal at all but over a million empty groups.

Expect patterns that make backtracking matchers take exponential time, such as `(a*)*b` or `(a?){100}a{100}` against long subjects.

## Output

One line per subject of a valid pattern (`YES` or `NO`) and one `INVALID` line per invalid pattern, in input order.

### Example input
```text
a(b|c)*d
4
ad
abcbd
abe

(a
2
a
(a
[^a-c]x{2,3}
3
dxx
axx
-xxxx
a+?
2

aa

2

a
```

### Example output
```text
YES
YES
NO
NO
INVALID
YES
NO
NO
YES
YES
YES
NO
```
