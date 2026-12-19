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
