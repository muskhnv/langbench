## Approach

Read all of stdin as bytes and split it on `\n`. If the input ends with a newline, the trailing empty piece is dropped so it doesn't produce an extra output line. Empty lines are kept and produce `OK`.

For each line, scan left to right with 1-based columns, tracking:

- **A stack of open brackets**, each stored with its column. A closer must match the top of the stack, or the line stops with `ERR <col> unexpected <char>`.
- **The column of the opening quote** when inside a string. Inside a string, a backslash skips the next byte, and an unescaped `"` closes the string. Brackets inside strings are ignored.
- **Escape at end of line:** a backslash with no following byte escapes nothing, so the string stays open and the line ends as unterminated.

After the scan, the checks run in order:

1. An unexpected closer has already stopped the line.
2. If still inside a string, report `unterminated string` at the opening quote's column.
3. If brackets remain open, report the leftmost one, which is the bottom of the stack.
4. Otherwise print `OK`.

Output is collected into a single buffer and written once at the end.

```rust
use std::io::{self, Read, Write};

fn check_line(line: &[u8]) -> String {
    // stack of (bracket char, column)
    let mut stack: Vec<(u8, usize)> = Vec::new();
    let mut in_string: Option<usize> = None; // column of opening quote
    let n = line.len();
    let mut j = 0usize;
    while j < n {
        let b = line[j];
        let col = j + 1;
        if let Some(_) = in_string {
            if b == b'\\' {
                // escape next char if it exists
                j += 2;
                continue;
            } else if b == b'"' {
                in_string = None;
            }
            j += 1;
            continue;
        }
        match b {
            b'"' => {
                in_string = Some(col);
            }
            b'(' | b'[' | b'{' => {
                stack.push((b, col));
            }
            b')' | b']' | b'}' => {
                let expected = match b {
                    b')' => b'(',
                    b']' => b'[',
                    _ => b'{',
                };
                match stack.last() {
                    Some(&(open, _)) if open == expected => {
                        stack.pop();
                    }
                    _ => {
                        return format!("ERR {} unexpected {}", col, b as char);
                    }
                }
            }
            _ => {}
        }
        j += 1;
    }
    if let Some(qcol) = in_string {
        return format!("ERR {} unterminated string", qcol);
    }
    if let Some(&(open, col)) = stack.first() {
        return format!("ERR {} unclosed {}", col, open as char);
    }
    "OK".to_string()
}

fn main() {
    let mut input = Vec::new();
    io::stdin().read_to_end(&mut input).unwrap();

    let mut pieces: Vec<&[u8]> = input.split(|&c| c == b'\n').collect();
    if let Some(last) = pieces.last() {
        if last.is_empty() {
            pieces.pop();
        }
    }

    let mut out = String::new();
    for line in pieces {
        out.push_str(&check_line(line));
        out.push('\n');
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```