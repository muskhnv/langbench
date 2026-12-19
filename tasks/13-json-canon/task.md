---
title: JSON validator and canonicalizer
tags: hard, parsing, unicode, utf-8, errors, sorting
time_limit: 5
---
Read one JSON text, validate it strictly, and print it in canonical form.

This task is about text encoding. The input is valid UTF-8; it may contain any Unicode character except U+0000 (NUL) and U+000D (carriage return). Valid UTF-8 never contains the code points U+D800..U+DFFF, so surrogates can only appear as `\u` escapes. Offsets below are counted in **bytes** of the UTF-8 input, not in characters and not in UTF-16 code units.

## Grammar

The whole input must be exactly one JSON text (RFC 8259):

```
text    := ws value ws
value   := object | array | string | number | "true" | "false" | "null"
object  := "{" ws "}" | "{" member ("," member)* "}"
member  := ws string ws ":" ws value ws
array   := "[" ws "]" | "[" ws value ws ("," ws value ws)* "]"
ws      := zero or more of: space (U+0020), tab (U+0009), line feed (U+000A)
number  := ["-"] int [frac] [exp]
int     := "0" | digit1-9 digit*
frac    := "." digit+
exp     := ("e" | "E") ["+" | "-"] digit+
string  := '"' char* '"'
char    := any character other than '"', '\' and U+0000..U+001F
         | '\' ( '"' | '\' | '/' | 'b' | 'f' | 'n' | 'r' | 't' )
         | '\u' hex hex hex hex
```

`digit` is an ASCII digit `0`-`9`; `hex` is `0`-`9`, `a`-`f` or `A`-`F`. Keywords and escape letters are case-sensitive (`True`, `\U0041` and `\N` are invalid). Nothing else is whitespace: not form feed, vertical tab, U+00A0, nor a byte order mark U+FEFF (a BOM at the start of the input is an error at offset 0). There is no `NaN`, `Infinity`, leading `+`, leading `.`, trailing `.`, hexadecimal, comment, single-quoted string or trailing comma. Characters U+0000..U+001F (including tab and line feed) may not appear raw inside a string; U+007F and every character from U+0080 up may.

## Output

Print exactly one line. Checks are applied in this order and the first failing one is reported:

1. **Syntax.** If the input is not a JSON text according to the grammar, print `ERROR <offset>`. Let P be the longest prefix of the input that is also a prefix of at least one valid JSON text; the offset is the length of P in bytes. Equivalently: the 0-based byte offset of the first character that cannot continue any valid JSON text, or the input length if the input ends while the text is still incomplete. Examples: `01` gives `ERROR 1` (after `0` no digit may follow); `[1.]` gives `ERROR 3` (`1.` can still continue, `]` cannot); `[1,]` gives `ERROR 3`; `nulll` gives `ERROR 4`; `{"a" 1}` gives `ERROR 5`; `"\x"` gives `ERROR 2`; `"\u12G4"` gives `ERROR 5`; `[1` followed by the final line feed gives `ERROR 3` (the input length), while `"abc` followed by the final line feed gives `ERROR 4` (a raw line feed cannot appear in a string). Syntax is checked on the whole input before anything else: a document with a later syntax error prints only `ERROR`.
2. **Unpaired surrogates.** A `\uXXXX` escape with a value in D800..DBFF (high surrogate) that is immediately followed, in the same string, by a `\uXXXX` escape with a value in DC00..DFFF (low surrogate) forms a pair that encodes one character: U+10000 + (high − 0xD800) × 0x400 + (low − 0xDC00). Escapes are paired left to right, so in `\uD800\uD800\uDC00` the first escape is unpaired and the second and third form a pair. Every other escape with a value in D800..DFFF is unpaired (a high surrogate followed by anything other than a low-surrogate escape, including the end of the string, another high surrogate, a raw character or another escape; and a low surrogate not consumed by a pair). If there is any unpaired surrogate escape, print `SURROGATE <offset>` with the byte offset of the backslash of the first one in the input.
3. **Duplicate keys.** Keys are compared after decoding escapes, as sequences of Unicode code points (so `"a"`, `"\u0061"` are the same key, and `"\/"` equals `"/"`; there is no other normalization, so U+00E9 `é` and `e` followed by U+0301 are different keys). If some object has two members with equal keys, print `DUPLICATE <key>`, where `<key>` is the key written as a canonical string (see below, including the quotes). If there are several such pairs, report the one whose second occurrence starts earliest in the input (reading the input from left to right, the first key that repeats a key seen earlier in the same object). Keys in different objects never conflict.
4. Otherwise print the **canonical form** of the value:
   - No whitespace at all outside strings.
   - Arrays keep their element order: `[` elements separated by `,` `]`.
   - Objects: `{` members `"key":value` separated by `,` `}`, sorted by key in increasing **Unicode code point** order, comparing the decoded keys code point by code point, where a key that is a proper prefix of another sorts first. This is the same as comparing the UTF-8 encodings byte by byte. It is **not** UTF-16 code-unit order: U+FF61 sorts before U+1F600 here, although its UTF-16 unit 0xFF61 is greater than 0xD83D. Keys are compared decoded, not as written: `"\u0062"` is `b` and sorts after `"a"`.
   - Numbers are copied exactly as written in the input (`1.0E+2` stays `1.0E+2`, `-0` stays `-0`, `1e400` and 40-digit integers are copied unchanged).
   - `true`, `false`, `null` as is.
   - Strings: decode every escape (pairs as defined above) and write the result between `"` with exactly these escapes: `"` as `\"`, `\` as `\\`, U+0008 as `\b`, U+000C as `\f`, U+000A as `\n`, U+000D as `\r`, U+0009 as `\t`, every other character U+0000..U+001F as `\u00` followed by two **lowercase** hex digits (`\u001f`). Every other character, including `/`, U+007F and all non-ASCII characters (written as their UTF-8 bytes), is written raw.

## Input

One JSON text candidate: the whole of standard input, at most 1 048 576 bytes. The input always ends with a line feed (which is whitespace). Arrays and objects nest at most 500 deep (`[[]]` has depth 2), counting brackets opened and not yet closed at any point of the input.

### Example input
```text
{"b": [1, 2.50, -0], "a": "x\u00e9\/\uD83D\uDE00\n", "\u0041": {"z": null, "y": true}}
```

### Example output
```text
{"A":{"y":true,"z":null},"a":"xé/😀\n","b":[1,2.50,-0]}
```

### Example input
```text
{"é": 01}
```

### Example output
```text
ERROR 8
```

### Example input
```text
["\uD83D\uDE00", "\uDE00"]
```

### Example output
```text
SURROGATE 18
```

### Example input
```text
{"a": 1, "b": {"c": 2}, "\u0061": 3}
```

### Example output
```text
DUPLICATE "a"
```
