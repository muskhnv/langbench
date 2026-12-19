The program scans each line left to right, tracking whether it is inside a string and keeping a stack of open brackets with their columns.

- **Outside a string:**
  - A `"` starts a string, and its column is remembered.
  - An opening bracket is pushed onto the stack.
  - A closing bracket must match the top of the stack. If it does not, or the stack is empty, the line reports `ERR <col> unexpected <char>` and scanning stops.
- **Inside a string:**
  - A backslash skips the next character, if one exists. A backslash at the end of the line escapes nothing.
  - A `"` ends the string.
- **At the end of the line:** the checks run in priority order.
  1. If the line ends inside a string, report the opening quote's column as unterminated.
  2. Otherwise, if brackets remain open, report the leftmost one, which is the bottom of the stack.
  3. Otherwise, print `OK`.

Input handling:
- Input is read as raw bytes and split on `\n`.
- A trailing `\r` is stripped as a safeguard; it cannot appear in valid lines anyway.
- A final segment with no `\n` after it is still checked if it is non-empty.

```rust
use std::io::{self, Read, Write};

fn check(line: &[u8]) -> String {
    let mut stack: Vec<(u8, usize)> = Vec::new();
    let mut in_str = false;
    let mut str_col = 0usize;
    let n = line.len();
    let mut i = 0;
    while i < n {
        let c = line[i];
        if in_str {
            if c == b'\\' {
                if i + 1 < n {
                    i += 2;
                    continue;
                }
            } else if c == b'"' {
                in_str = false;
            }
        } else {
            match c {
                b'"' => {
                    in_str = true;
                    str_col = i + 1;
                }
                b'(' | b'[' | b'{' => stack.push((c, i + 1)),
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
                            return format!("ERR {} unexpected {}", i + 1, c as char);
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

fn main() {
    let mut data = Vec::new();
    io::stdin().read_to_end(&mut data).unwrap();
    let mut out = String::new();
    let mut parts: Vec<&[u8]> = data.split(|&b| b == b'\n').collect();
    // last part after final '\n' is empty if input ends with newline
    if let Some(last) = parts.last() {
        if last.is_empty() {
            parts.pop();
        }
    }
    for p in parts {
        let mut line = p;
        if let Some(&b'\r') = line.last() {
            line = &line[..line.len() - 1];
        }
        out.push_str(&check(line));
        out.push('\n');
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```