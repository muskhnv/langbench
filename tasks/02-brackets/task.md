---
title: Bracket checker
tags: easy, strings, stack, errors
time_limit: 5
---
Check every line of input for balanced brackets and report the first problem.

Brackets are `()`, `[]` and `{}`. Double-quoted strings are skipped: everything between a `"` and the next unescaped `"` on the same line is ignored. Inside a string a backslash escapes the next character, so `\"` does not end the string and `\\` is a literal backslash. A backslash at the very end of a line escapes nothing (the string is then unterminated). Outside strings, a backslash is an ordinary character.

Scan each line left to right, with columns numbered from 1:

1. A closing bracket that does not match the most recent unclosed opening bracket (or appears when nothing is open) is an error: `ERR <col> unexpected <char>`. Stop scanning that line.
2. If the line ends inside a string: `ERR <col> unterminated string`, where `<col>` is the column of the opening `"`.
3. Otherwise, if brackets remain open: `ERR <col> unclosed <char>`, reporting the **leftmost** bracket that is still open.
4. Otherwise: `OK`.

## Input

Zero or more lines, each terminated by `\n`, each up to 10 000 bytes of printable ASCII and spaces. Lines may be empty.

## Output

One line per input line, in order.

### Example input
```text
foo(bar[1], {x: 2})
(]
print("(")
((a)
"abc
```

### Example output
```text
OK
ERR 2 unexpected ]
OK
ERR 1 unclosed (
ERR 1 unterminated string
```
