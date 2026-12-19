use std::io::{self, Read, Write};

fn opener(close: u8) -> u8 {
    match close {
        b')' => b'(',
        b']' => b'[',
        _ => b'{',
    }
}

fn check(line: &[u8]) -> String {
    let mut stack: Vec<(u8, usize)> = Vec::new();
    let mut in_str = false;
    let mut esc = false;
    let mut str_col = 0;
    for (i, &ch) in line.iter().enumerate() {
        let col = i + 1;
        if in_str {
            if esc {
                esc = false;
            } else if ch == b'\\' {
                esc = true;
            } else if ch == b'"' {
                in_str = false;
            }
            continue;
        }
        match ch {
            b'"' => {
                in_str = true;
                str_col = col;
            }
            b'(' | b'[' | b'{' => stack.push((ch, col)),
            b')' | b']' | b'}' => {
                if stack.last().map(|&(c, _)| c) != Some(opener(ch)) {
                    return format!("ERR {col} unexpected {}", ch as char);
                }
                stack.pop();
            }
            _ => {}
        }
    }
    if in_str {
        return format!("ERR {str_col} unterminated string");
    }
    if let Some(&(c, col)) = stack.first() {
        return format!("ERR {col} unclosed {}", c as char);
    }
    "OK".to_string()
}

fn main() {
    let mut data = Vec::new();
    io::stdin().read_to_end(&mut data).unwrap();
    let body = data.strip_suffix(b"\n").unwrap_or(&data);
    let mut out = String::new();
    if !data.is_empty() {
        for line in body.split(|&b| b == b'\n') {
            out.push_str(&check(line));
            out.push('\n');
        }
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
