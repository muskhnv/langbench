The program parses the input with a byte-level state machine, keeping per-column statistics and printing one line per column at the end.

**Parsing**
- I track whether we are inside quotes and whether the current record has consumed any characters.
- Inside quotes, `""` yields one `"`, and a single `"` closes the field. Commas and newlines inside quotes are kept as part of the value.
- Outside quotes, a `,` ends the field and a `\n` ends the record.
- At end of input, a pending record is flushed only if it has started. This way a trailing `\n` does not create an empty record.

**Statistics**
- For each column I keep the non-empty count, whether every non-empty value is an integer, and the integer min, max and sum.
- I also keep the maximum byte length of the unquoted values. In the example, `"Multi\nline"` has length 10.

**Integer check**
- A value is tested against `-?[0-9]+` by hand before calling `parse::<i64>`. This is needed because Rust's parser also accepts `+5`, which the task says is not an integer.
- Leading zeros and `-0` parse naturally to `7` and `0`.

```rust
use std::io::{self, Read, Write};

fn is_int(v: &[u8]) -> bool {
    let d = if !v.is_empty() && v[0] == b'-' { &v[1..] } else { v };
    !d.is_empty() && d.iter().all(|c| c.is_ascii_digit())
}

fn main() {
    let mut input = Vec::new();
    io::stdin().read_to_end(&mut input).unwrap();

    let mut records: Vec<Vec<Vec<u8>>> = Vec::new();
    let mut fields: Vec<Vec<u8>> = Vec::new();
    let mut cur: Vec<u8> = Vec::new();
    let mut in_q = false;
    let mut started = false;
    let n = input.len();
    let mut i = 0;
    while i < n {
        let c = input[i];
        if in_q {
            if c == b'"' {
                if i + 1 < n && input[i + 1] == b'"' {
                    cur.push(b'"');
                    i += 2;
                    continue;
                } else {
                    in_q = false;
                }
            } else {
                cur.push(c);
            }
        } else {
            match c {
                b'"' => {
                    in_q = true;
                    started = true;
                }
                b',' => {
                    fields.push(std::mem::take(&mut cur));
                    started = true;
                }
                b'\n' => {
                    fields.push(std::mem::take(&mut cur));
                    records.push(std::mem::take(&mut fields));
                    started = false;
                }
                _ => {
                    cur.push(c);
                    started = true;
                }
            }
        }
        i += 1;
    }
    if started || !cur.is_empty() || !fields.is_empty() {
        fields.push(std::mem::take(&mut cur));
        records.push(std::mem::take(&mut fields));
    }

    if records.is_empty() {
        return;
    }
    let header = &records[0];
    let ncol = header.len();
    let mut count = vec![0u64; ncol];
    let mut all_int = vec![true; ncol];
    let mut mn = vec![i64::MAX; ncol];
    let mut mx = vec![i64::MIN; ncol];
    let mut sum = vec![0i64; ncol];
    let mut maxlen = vec![0usize; ncol];

    for rec in &records[1..] {
        for (j, v) in rec.iter().enumerate().take(ncol) {
            if v.len() > maxlen[j] {
                maxlen[j] = v.len();
            }
            if v.is_empty() {
                continue;
            }
            count[j] += 1;
            if all_int[j] {
                if is_int(v) {
                    let s = std::str::from_utf8(v).unwrap();
                    let x: i64 = s.parse().unwrap();
                    if x < mn[j] {
                        mn[j] = x;
                    }
                    if x > mx[j] {
                        mx[j] = x;
                    }
                    sum[j] = sum[j].wrapping_add(x);
                } else {
                    all_int[j] = false;
                }
            }
        }
    }

    let mut out = String::new();
    for j in 0..ncol {
        let h = String::from_utf8_lossy(&header[j]);
        if count[j] == 0 {
            out.push_str(&format!("{}: empty\n", h));
        } else if all_int[j] {
            out.push_str(&format!(
                "{}: int count={} min={} max={} sum={}\n",
                h, count[j], mn[j], mx[j], sum[j]
            ));
        } else {
            out.push_str(&format!(
                "{}: text count={} maxlen={}\n",
                h, count[j], maxlen[j]
            ));
        }
    }
    io::stdout().write_all(out.as_bytes()).unwrap();
}
```