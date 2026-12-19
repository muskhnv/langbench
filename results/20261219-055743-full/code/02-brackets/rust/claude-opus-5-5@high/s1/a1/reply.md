The program reads all of standard input as bytes, splits it on `\n`, and scans each line once from left to right.

**Splitting lines**
- If the input ends with `\n`, the empty piece after the final newline is not counted as a line.
- If the last line has no trailing newline, it still counts as a line.
- Empty input produces no output.
- A trailing `\r` is removed defensively. It could never be a bracket, so removing it changes nothing else.

**Scanning a line**
- Opening brackets are pushed onto a stack along with their column.
- A closing bracket must match the top of the stack. If it doesn't, or the stack is empty, the program reports `unexpected` and stops scanning that line.
- A `"` starts string mode and records its column.
- In string mode:
  - A backslash skips the next character.
  - A backslash at the very end of the line has nothing to skip, so the string stays open.
  - The next unescaped `"` ends the string.

**After the scan**
1. If the line ended inside a string, the program reports the column of the opening quote.
2. Otherwise, if brackets are still open, it reports the bottom of the stack. That is the leftmost bracket still open.
3. Otherwise it prints `OK`.

```rust
use std::io::{self, Read, Write};

fn main() {
    let mut input = Vec::new();
    io::stdin().read_to_end(&mut input).unwrap();
    let stdout = io::stdout();
    let mut out = io::BufWriter::new(stdout.lock());

    if input.is_empty() {
        return;
    }
    let mut lines: Vec<&[u8]> = input.split(|&b| b == b'\n').collect();
    if input.last() == Some(&b'\n') {
        lines.pop();
    }

    let mut stack: Vec<(u8, usize)> = Vec::new();
    for line in lines {
        let line = if line.last() == Some(&b'\r') {
            &line[..line.len() - 1]
        } else {
            line
        };
        stack.clear();
        let mut in_str = false;
        let mut str_col = 0usize;
        let mut err: Option<String> = None;
        let n = line.len();
        let mut i = 0;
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
                                err = Some(format!("ERR {} unexpected {}", col, c as char));
                                break;
                            }
                        }
                    }
                    _ => {}
                }
            }
            i += 1;
        }
        if let Some(e) = err {
            writeln!(out, "{}", e).unwrap();
        } else if in_str {
            writeln!(out, "ERR {} unterminated string", str_col).unwrap();
        } else if let Some(&(o, col)) = stack.first() {
            writeln!(out, "ERR {} unclosed {}", col, o as char).unwrap();
        } else {
            writeln!(out, "OK").unwrap();
        }
    }
}
```