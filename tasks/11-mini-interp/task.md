---
title: Mini interpreter
tags: hard, parsing, interpreter, scoping, errors, integers, recursion
time_limit: 5
---
Write an interpreter for Mini, a tiny imperative language. The input is one Mini program. Check the whole program first; if it is valid, run it and print what it prints, stopping at the first runtime error.

Every rule below matters: the tests check exact output, error kinds and error line numbers.

## Lexical structure

- The program is ASCII text made of printable characters, spaces, tabs and newlines (`\n`). The last line may or may not end with `\n`. Lines are numbered from 1: line N is the text after the (N-1)-th newline.
- Spaces, tabs, newlines and comments separate tokens and are otherwise ignored. A comment starts with `#` and runs to the end of the line.
- Tokens are read from left to right, always taking the longest possible token at the current position. So `<=` is one token, `a<=b` is three, `1--1` is `1`, `-`, `-`, `1`, and `12ab` is the integer `12` followed by the identifier `ab`.
- **Integer literal**: one or more digits `0`-`9`. Leading zeros are allowed (`007` is 7). Its value must be at most 9223372036854775807; a larger literal (for example `9223372036854775808` or `99999999999999999999`) is an *invalid token*. There are no negative literals: `-5` is unary minus applied to `5`, so `-9223372036854775808` contains an invalid token. Write `-9223372036854775807 - 1` instead.
- **Identifier**: a letter (`a`-`z`, `A`-`Z`) or `_`, followed by any number of letters, digits and `_`. Identifiers are case-sensitive.
- **Keywords**: `fn let if else while break continue return print array len`. A keyword is never an identifier (`let len = 1;` is a syntax error).
- **Operators and punctuation**: `+ - * / % == != < <= > >= && || ! = ( ) [ ] { } , ;`
- Any other character (for example `$`, `.`, `"`, `@`, or a single `&` or `|`) is an *invalid token*.

## Grammar

In this EBNF, `{ x }` means zero or more `x`, `[ x ]` means optional `x`, `|` separates alternatives, quoted text is a keyword or operator token, `INT` is an integer literal and `IDENT` an identifier.

```
program   = { funcdef | statement } ;
funcdef   = "fn" IDENT "(" [ IDENT { "," IDENT } ] ")" block ;
block     = "{" { statement } "}" ;
statement = "let" IDENT "=" expr ";"
          | target "=" expr ";"
          | expr ";"
          | "print" expr ";"
          | ifstmt
          | "while" "(" expr ")" block
          | "break" ";"
          | "continue" ";"
          | "return" [ expr ] ";"
          | block ;
ifstmt    = "if" "(" expr ")" block [ "else" ( block | ifstmt ) ] ;
target    = IDENT { "[" expr "]" } ;
expr      = and { "||" and } ;
and       = equality { "&&" equality } ;
equality  = relation [ ( "==" | "!=" ) relation ] ;
relation  = sum [ ( "<" | "<=" | ">" | ">=" ) sum ] ;
sum       = product { ( "+" | "-" ) product } ;
product   = unary { ( "*" | "/" | "%" ) unary } ;
unary     = ( "-" | "!" ) unary | postfix ;
postfix   = primary { "[" expr "]" } ;
primary   = INT | IDENT | IDENT "(" [ args ] ")"
          | "array" "(" expr ")" | "len" "(" expr ")"
          | "(" expr ")" | "[" [ args ] "]" ;
args      = expr { "," expr } ;
```

Consequences worth spelling out:

- Precedence from loosest to tightest: `||`, then `&&`, then `==` `!=`, then `<` `<=` `>` `>=`, then `+` `-`, then `*` `/` `%`, then the unary operators `-` `!`, then indexing `[...]`. So `!x * 5` means `(!x) * 5`, `-a[0]` means `-(a[0])`, and `1 + 2 < 4 == 1` means `((1 + 2) < 4) == 1`.
- `||`, `&&`, `+`, `-`, `*`, `/`, `%` are left-associative: `10 - 4 - 3` is 3, `100 / 10 / 5` is 2.
- Comparisons do not chain: at most one `==`/`!=` and at most one relational operator per level, so `1 < 2 < 3` and `a == b == c` are syntax errors (at the second operator). `(1 < 2) < 3` and `a < b == c < d` are fine.
- Braces are required around every `if`, `else` and `while` body. There is no empty statement: a lone `;` is a syntax error.
- Assignment is a statement, not an expression. Its target is a variable name followed by zero or more indexes, so `(a) = 1;`, `f()[0] = 1;` and `a + 1 = 2;` are syntax errors (at the `=`).
- Function definitions appear only at the top level of the program, never inside a block.
- `[]` is an empty array literal. No trailing comma is allowed in calls or array literals (`[1, 2,]` is a syntax error).

## Static rules

Besides matching the grammar, a valid program obeys these rules. The token named in parentheses is the one that breaks the rule (see "Syntax errors" below).

1. Every `break` and `continue` is inside the body of a `while` loop, in the text of the program. A loop around a call does not count for the body of the called function. (the `break` / `continue` keyword)
2. Every `return` is inside a function body. (the `return` keyword)
3. No two functions have the same name. (the name in the later definition)
4. No two parameters of one function have the same name. (the later parameter)
5. A `let` never declares a name that an earlier `let` of the *same* block already declared. The parameters of a function count as declared in its body block, and all top-level statements of the program form one block. Declaring a name that exists in an enclosing block (shadowing) is allowed. (the name after the `let`)

Nothing else is checked before the program runs. In particular, calling an undefined function, calling with the wrong number of arguments and using an undeclared variable are runtime errors, reported only if that code actually executes.

## Syntax errors

If the program is not valid, print exactly one line `SYNTAX ERROR line N` and nothing else; the program does not run, not even partly.

N is the line of the **error token**: the first token T (in source order) such that no valid program starts with all the tokens up to and including T. An invalid token always is such a token, and so is a token that breaks one of the static rules. If there is no such token, because the program ends too early (for example a missing `;` or `}` at the end), N is the line of the last token of the program; comments and blank lines after it do not count.

Examples: `print 1 2;` errors at the `2`. In `print 1;\nprint 2 +;\nprint 3 $ 4;` the error is on line 2 (the `;` after `+`), not at the `$` on line 3. A program `fn f() {\n  print 1;\n# end\n` errors on line 2, the line of the final `;`. If the closing `}` of a function is missing, the next `fn` is inside a block and is the error token.

## Values

There are two kinds of values: **integers** (64-bit signed, from -9223372036854775808 to 9223372036854775807) and **arrays**. An array is a fixed-length sequence of values (each an integer or an array). Arrays are **references**: a variable, parameter, array element or return value holds a reference to an array, and assignment, `let`, passing arguments and returning never copy it.

```text
let a = [1, 2];
let b = a;
b[0] = 9;
print a;        # prints [9, 2]
```

## Running the program

Function definitions are collected before anything runs; a function may be called from anywhere, including code that comes before its definition in the text. Then the top-level statements run in order. The program ends after the last top-level statement or at the first runtime error.

### Scopes and variables

- Each block (the body of an `if`, `else`, `while` or function, or a block statement `{ ... }`) is a scope. A new scope is created every time the block is entered (so every loop iteration starts with a fresh one) and it disappears when the block ends. The top-level statements share one top-level scope.
- `let x = e;` first evaluates `e`, then creates the variable `x` in the current scope holding that value. Because `e` is evaluated first, in `{ let x = x + 1; }` the `x` on the right is the variable from an enclosing scope.
- A name used in an expression or as an assignment target refers to the variable with that name in the innermost scope that has it at that moment, searching outward from the current scope. The search covers only the scopes of the current function call (the scope of its body block, which holds the parameters, and the scopes of the blocks nested in it) or, for top-level code, the top-level scope and the scopes of the blocks nested in it. A function never sees top-level variables or the variables of its caller. If no variable is found, it is a runtime error `undefined variable`.
- Functions and variables have separate names: a variable `f` and a function `f` can coexist, and `f(...)` always calls the function.

### Statements

- `print e;` prints the value of `e` followed by a newline. An integer is printed in decimal with a leading `-` if negative. An array is printed as `[`, its elements separated by `, ` (comma and space), then `]`; the empty array is `[]`; elements that are arrays are printed the same way, recursively. If an element is an array that is currently being printed (the array itself or one that encloses this position), print `[...]` for it instead. An array that merely appears twice is printed in full both times:

  ```text
  let b = [7];
  print [b, [b, []]];   # [[7], [[7], []]]
  let a = [1, 2];
  a[1] = a;
  print a;              # [1, [...]]
  ```
- `e;` evaluates `e` and discards the value.
- `x = e;`: first find the variable `x` (`undefined variable` if there is none), then evaluate `e` and store the value in it.
- `x[i1][i2]...[ik] = e;` (k ≥ 1) runs in this order: find the variable `x`; then for each of `i1` ... `i(k-1)`, evaluate the index and index into the current array exactly like the `[...]` operator in an expression (with the same errors); then evaluate `ik`; then evaluate `e`; finally check that the current value is an array and `ik` an integer (`type error` otherwise), then that `ik` is in range (`index out of range` otherwise), and store the value. The checks of the final step are reported at the line of the last `[` of the target.
- `if (c) A else B`: evaluate `c`; it must be an integer (`type error` otherwise, reported at the `if` keyword). If it is not 0, run `A`; otherwise run `B` if there is an `else`.
- `while (c) A`: evaluate `c`; it must be an integer (`type error` otherwise, reported at the `while` keyword); if it is 0 the loop ends, otherwise run `A` and repeat. `break` ends the innermost enclosing loop immediately; `continue` ends the current iteration of the innermost enclosing loop and goes back to evaluating its condition.
- `return e;` ends the current function call with the value of `e`; `return;` returns 0. A function whose body ends without `return` returns 0.

### Expressions

Operands and arguments are evaluated from left to right, each completely before the next. Integer results that do not fit in 64 bits are never wrapped: they are a runtime error `overflow`.

- `a + b`, `a - b`, `a * b`: both operands must be integers (`type error`); the exact result must fit (`overflow`).
- `a / b` truncates toward zero; `a % b` is `a - (a / b) * b`, so it has the sign of `a`: `-7 / 2` is -3, `7 / -2` is -3, `-7 % 3` is -1, `7 % -3` is 1. Both operands must be integers (`type error`), then `b` must not be 0 (`division by zero`). The only overflow is `-9223372036854775808 / -1`; `-9223372036854775808 % -1` is 0.
- Unary `-a`: `a` must be an integer (`type error`); `-(-9223372036854775808)` is `overflow`.
- `!a`: `a` must be an integer (`type error`); the result is 1 if `a` is 0, else 0.
- `<` `<=` `>` `>=`: both operands must be integers (`type error`); the result is 1 if true, 0 if false.
- `==` `!=`: two integers compare by value; two arrays compare by identity (whether they are the same array), so `[1] == [1]` is 0 while `a == a` is 1; an integer and an array is a `type error`. The result is 1 or 0.
- `a && b`: evaluate `a`, which must be an integer (`type error`). If it is 0 the result is 0 and `b` is **not evaluated**. Otherwise evaluate `b`, which must be an integer (`type error`); the result is 1 if `b` is not 0, else 0.
- `a || b`: evaluate `a`, which must be an integer (`type error`). If it is not 0 the result is 1 and `b` is **not evaluated**. Otherwise evaluate `b`, which must be an integer (`type error`); the result is 1 if `b` is not 0, else 0.
- For binary operators other than `&&` and `||`: evaluate both operands, then check the types, then division by zero, then overflow.
- `a[i]`: evaluate `a`, then `i`. `a` must be an array and `i` an integer (`type error`), and 0 ≤ `i` < length of `a` (`index out of range`; negative indexes are out of range).
- `[e1, ..., en]`: a new array holding the values of `e1` ... `en`.
- `array(e)`: `e` must be an integer (`type error`) and not negative (`negative size`); the result is a new array of `e` zeros.
- `len(e)`: `e` must be an array (`type error`); the result is its length.
- `f(e1, ..., en)` runs in this order: (1) if there is no function named `f`: `undefined function`; (2) if `n` differs from the number of parameters: `wrong argument count`; (3) evaluate the arguments left to right; (4) if 1000 function calls are already active: `stack overflow`; (5) run the body in a new scope where the parameters hold the argument values. The value of the call is the returned value. Top-level code is not a call, so a recursion may have 1000 calls active at once but not 1001: with `fn d(n) { if (n == 0) { return 0; } return 1 + d(n - 1); }`, `d(999)` returns 999 and `d(1000)` is a `stack overflow`.

## Runtime errors

When a runtime error happens, the program stops. Print everything the program printed before it, then one line `RUNTIME ERROR line N: KIND`, where KIND is one of:

`overflow`, `division by zero`, `type error`, `undefined variable`, `undefined function`, `wrong argument count`, `index out of range`, `negative size`, `stack overflow`

N is the line of the token the error belongs to; an expression can span several lines, so this matters:

- an operator's errors (`+ - * / % ! < <= > >= == != && ||` and unary `-`): the operator token;
- indexing in an expression: its `[`; the final step of an indexed assignment: the last `[` of the target;
- `undefined variable`: the identifier;
- `undefined function`, `wrong argument count`, `stack overflow`: the function name in the call;
- `array(...)` and `len(...)`: the keyword `array` or `len`;
- a non-integer condition: the `if` or `while` keyword.

## Input

One Mini program, at most 30 000 bytes. A program with no tokens is valid and prints nothing. Blocks, parentheses, brackets and unary operators are nested at most 100 deep, an expression has at most 500 tokens, and printed arrays are nested at most 100 deep. Programs are small: no test runs more than a few hundred thousand operations or creates more than 100 000 array elements in total, so a straightforward tree-walking interpreter is fast enough. Deep recursion (up to the 1000-call limit) does occur.

## Output

What the program prints, followed by the error line if there is one.

### Example input
```text
# functions may be called before they are defined
fn fill(a, v) {
  let i = 0;
  while (i < len(a)) {
    a[i] = v;
    i = i + 1;
  }
}
let xs = array(3);
let ys = xs;
fill(ys, fib(10));
print xs;
print [-7 / 2, -7 % 3, 1 < 2 == 1, xs == ys, [] == []];
let big = 9223372036854775807;
print 0 && big + 1;
print big +
  1;
print 0;
fn fib(n) {
  if (n < 2) { return n; }
  return fib(n - 1) + fib(n - 2);
}
```

### Example output
```text
[55, 55, 55]
[-3, -1, 1, 1, 0]
0
RUNTIME ERROR line 16: overflow
```

### Example input
```text
let x = 1;
while (x < 10) {
  x = x * 2;
}
if (x > 5) {
  break;
}
print x;
```

### Example output
```text
SYNTAX ERROR line 6
```
