use std::collections::HashMap;
use std::io::{self, Read, Write};
use std::fmt::Write as FW;

fn main() {
    let mut s = String::new();
    io::stdin().read_to_string(&mut s).unwrap();
    let mut it = s.split_ascii_whitespace();
    let c: usize = it.next().unwrap().parse().unwrap();
    let q: usize = it.next().unwrap().parse().unwrap();
    let mut prev = vec![0usize; 1];
    let mut next = vec![0usize; 1];
    let mut keys = vec![0i64; 1];
    let mut vals = vec![0i64; 1];
    let mut map: HashMap<i64, usize> = HashMap::with_capacity(c.min(q) + 1);
    let mut out = String::new();

    fn unlink(prev: &mut Vec<usize>, next: &mut Vec<usize>, x: usize) {
        let p = prev[x];
        let n = next[x];
        next[p] = n;
        prev[n] = p;
    }
    fn push_front(prev: &mut Vec<usize>, next: &mut Vec<usize>, x: usize) {
        let n = next[0];
        next[x] = n;
        prev[x] = 0;
        prev[n] = x;
        next[0] = x;
    }

    for _ in 0..q {
        let op = it.next().unwrap();
        if op == "PUT" {
            let k: i64 = it.next().unwrap().parse().unwrap();
            let v: i64 = it.next().unwrap().parse().unwrap();
            if let Some(&x) = map.get(&k) {
                vals[x] = v;
                unlink(&mut prev, &mut next, x);
                push_front(&mut prev, &mut next, x);
            } else {
                let x;
                if map.len() >= c {
                    x = prev[0];
                    let ok = keys[x];
                    writeln!(out, "EVICT {}", ok).unwrap();
                    map.remove(&ok);
                    unlink(&mut prev, &mut next, x);
                } else {
                    x = keys.len();
                    keys.push(0);
                    vals.push(0);
                    prev.push(0);
                    next.push(0);
                }
                keys[x] = k;
                vals[x] = v;
                map.insert(k, x);
                push_front(&mut prev, &mut next, x);
            }
        } else {
            let k: i64 = it.next().unwrap().parse().unwrap();
            if let Some(&x) = map.get(&k) {
                writeln!(out, "{}", vals[x]).unwrap();
                unlink(&mut prev, &mut next, x);
                push_front(&mut prev, &mut next, x);
            } else {
                out.push_str("NONE\n");
            }
        }
    }
    out.push_str("STATE");
    let mut x = next[0];
    while x != 0 {
        write!(out, " {}", keys[x]).unwrap();
        x = next[x];
    }
    out.push('\n');
    io::stdout().write_all(out.as_bytes()).unwrap();
}
