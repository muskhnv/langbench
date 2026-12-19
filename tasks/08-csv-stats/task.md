---
title: CSV column stats
tags: easy, parsing, strings, integers
time_limit: 5
---
Parse a CSV file and print statistics for every column.

CSV format: records are separated by `\n`, fields by `,`. A field may be enclosed in double quotes; inside a quoted field, `""` stands for one `"`, and commas and newlines are part of the value. Unquoted fields never contain `"`. There are no `\r` characters. The first record is the header. Every record has the same number of fields as the header, and there are at least 2 columns. The input may or may not end with `\n`; a final `\n` does not start a new record.

A value is *empty* if it has zero length (`""` is empty too). A value is an *integer* if it matches `^-?[0-9]+$` (so `007` and `-0` are integers, `+5` and `1.0` are not).

For each column, in order, print one line:

- `<header>: empty` if all of its values are empty (or there are no data records);
- `<header>: int count=<n> min=<min> max=<max> sum=<sum>` if every non-empty value is an integer;
- `<header>: text count=<n> maxlen=<len>` otherwise, where `<len>` is the length in bytes of the longest value.

`<n>` is the number of non-empty values. `<header>` is the header field after unquoting. Integer values are within ±10^12 and sums fit in 64 bits; print numbers as plain integers (`007` prints as `7`, `-0` as `0`).

## Input

ASCII text, up to 5 MB. Header fields contain no newlines.

### Example input
```text
name,age,city,notes
Alice,30,"New York","likes ""quotes"""
Bob,-5,Paris,
"Smith, J",007,"Multi
line",x
```

### Example output
```text
name: text count=3 maxlen=8
age: int count=3 min=-5 max=30 sum=32
city: text count=3 maxlen=10
notes: text count=2 maxlen=14
```
