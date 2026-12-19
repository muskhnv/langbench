```rust
use std::io::{self, Read, Write};

fn check(line: &[u8]) -> String {
    let n = line.len();
    let mut stack: Vec<(u8, usize)> = Vec::new();
    let mut in_str: Option<usize> = None;
    let mut i = 0;
    while i < n {
        let c = line[i];
        if in_str.is_some() {
            if c == b'\\' {
                // Escape the next character (if any); skip both.
                i += 2;
                continue;
            }
            if c == b'"' {
                in_str = None;
            }
            i += 1;
            continue;
        }
        match c {
            b'"' => {
                in_str = Some(i + 1);
            }
            b'(' | b'[' | b'{' => {
                stack.push((c, i + 1));
            }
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
        i += 1;
    }
    if let Some(col) = in_str {
        return format!("ERR {} unterminated string", col);
    }
    if let Some(&(o, col)) = stack.first() {
        return format!("ERR {} unclosed {}", col, o as char);
    }
    "OK".to_string()
}

fn main() {
    let mut input = Vec::new();
    io::stdin().read_to_end(&mut input).unwrap();
    let mut out = String::new();
    // Split on '\n'; a trailing newline does not create an extra line.
    let mut parts: Vec<&[u8]> = input.split(|&b| b == b'\n').collect();
    if let Some(last) = parts.last() {
        if last.is_empty() {
            parts.pop();
        }
    }
    for line in parts {
        let line = if let Some(&b'\r') = line.last() {
            &line[..line.len() - 1]
        } else {
            line
        };
        out.push_str(&check(line));
        out.push('\n');
    }
    let stdout = io::stdout();
    let mut handle = stdout.lock();
    handle.write_all(out.as_bytes()).unwrap();
    handle.flush().unwrap();
}
```