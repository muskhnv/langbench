```rust
use std::io::{self, Read, Write};

fn check(line: &[u8]) -> String {
    let n = line.len();
    // Stack of (opening bracket byte, 1-based column)
    let mut stack: Vec<(u8, usize)> = Vec::new();
    let mut i = 0usize;
    while i < n {
        let c = line[i];
        match c {
            b'"' => {
                let start = i;
                let mut j = i + 1;
                let mut closed = false;
                while j < n {
                    if line[j] == b'\\' {
                        j += 2;
                    } else if line[j] == b'"' {
                        closed = true;
                        break;
                    } else {
                        j += 1;
                    }
                }
                if !closed {
                    return format!("ERR {} unterminated string", start + 1);
                }
                i = j + 1;
            }
            b'(' | b'[' | b'{' => {
                stack.push((c, i + 1));
                i += 1;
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
                i += 1;
            }
            _ => {
                i += 1;
            }
        }
    }
    if let Some(&(o, col)) = stack.first() {
        return format!("ERR {} unclosed {}", col, o as char);
    }
    "OK".to_string()
}

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).unwrap();
    let mut out = String::new();
    for line in input.lines() {
        out.push_str(&check(line.as_bytes()));
        out.push('\n');
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```