The program reads all input as raw bytes and checks one line at a time, building one output string and printing it at the end.

**Splitting lines**
- Input is split on `\n`.
- The empty piece after the final terminating `\n` is dropped.
- A last line with no trailing `\n` is still treated as a line.
- A trailing `\r` is stripped so CRLF input also works. Lines are otherwise printable ASCII, so this is a defensive choice and not something the task asks for.

**Scanning a line** (columns start at 1)
- **Outside a string:**
  - `"` starts a string, and its column is remembered.
  - An opening bracket is pushed onto a stack together with its column.
  - A closing bracket must match the top of the stack. Otherwise the result is `ERR <col> unexpected <char>` and scanning of that line stops.
- **Inside a string:**
  - A backslash skips the next character. If the backslash is the last character on the line, it escapes nothing.
  - An unescaped `"` ends the string.
  - Brackets are ignored.

**After the scan**, checks are made in this order:
1. If the line ended inside a string: `ERR <col> unterminated string`, using the column of the opening `"`.
2. Else if the stack is not empty: `ERR <col> unclosed <char>`, using the bottom of the stack, which is the leftmost bracket still open.
3. Otherwise: `OK`.

```rust
use std::io::{self, Read, Write};

fn main() {
    let mut input = Vec::new();
    io::stdin().read_to_end(&mut input).unwrap();
    let mut lines: Vec<&[u8]> = input.split(|&b| b == b'\n').collect();
    if let Some(last) = lines.last() {
        if last.is_empty() {
            lines.pop();
        }
    }
    let mut out = String::new();
    for line in lines {
        let line = if line.last() == Some(&b'\r') { &line[..line.len() - 1] } else { line };
        out.push_str(&check(line));
        out.push('\n');
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}

fn check(line: &[u8]) -> String {
    let mut stack: Vec<(u8, usize)> = Vec::new();
    let mut in_str = false;
    let mut str_col = 0usize;
    let n = line.len();
    let mut i = 0usize;
    while i < n {
        let c = line[i];
        let col = i + 1;
        if in_str {
            if c == b'\\' {
                i += 2;
                continue;
            } else if c == b'"' {
                in_str = false;
            }
        } else {
            match c {
                b'"' => {
                    in_str = true;
                    str_col = col;
                }
                b'(' | b'[' | b'{' => stack.push((c, col)),
                b')' | b']' | b'}' => {
                    let want = match c {
                        b')' => b'(',
                        b']' => b'[',
                        _ => b'{',
                    };
                    match stack.last() {
                        Some(&(o, _)) if o == want => {
                            stack.pop();
                        }
                        _ => {
                            return format!("ERR {} unexpected {}", col, c as char);
                        }
                    }
                }
                _ => {}
            }
        }
        i += 1;
    }
    if in_str {
        return format!("ERR {} unterminated string", str_col);
    }
    if let Some(&(o, col)) = stack.first() {
        return format!("ERR {} unclosed {}", col, o as char);
    }
    "OK".to_string()
}
```