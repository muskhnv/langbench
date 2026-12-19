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
