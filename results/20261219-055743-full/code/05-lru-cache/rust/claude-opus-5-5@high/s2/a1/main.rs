use std::collections::HashMap;
use std::io::{self, Read, Write};
use std::fmt::Write as FW;

fn main() {
    let mut s = String::new();
    io::stdin().read_to_string(&mut s).unwrap();
    let mut it = s.split_ascii_whitespace();
    let c: usize = it.next().unwrap().parse().unwrap();
    let q: usize = it.next().unwrap().parse().unwrap();
    let mut key: Vec<i64> = vec![0];
    let mut val: Vec<i64> = vec![0];
    let mut prev: Vec<usize> = vec![0];
    let mut next: Vec<usize> = vec![0];
    let mut map: HashMap<i64, usize> = HashMap::with_capacity(c.min(q) + 1);
    let mut out = String::new();

    fn unlink(prev: &mut Vec<usize>, next: &mut Vec<usize>, i: usize) {
        let p = prev[i];
        let n = next[i];
        next[p] = n;
        prev[n] = p;
    }
    fn push_front(prev: &mut Vec<usize>, next: &mut Vec<usize>, i: usize) {
        let n = next[0];
        next[i] = n;
        prev[i] = 0;
        prev[n] = i;
        next[0] = i;
    }

    for _ in 0..q {
        let op = it.next().unwrap();
        if op == "PUT" {
            let k: i64 = it.next().unwrap().parse().unwrap();
            let v: i64 = it.next().unwrap().parse().unwrap();
            if let Some(&i) = map.get(&k) {
                val[i] = v;
                unlink(&mut prev, &mut next, i);
                push_front(&mut prev, &mut next, i);
            } else {
                let i;
                if map.len() >= c {
                    let t = prev[0];
                    writeln!(out, "EVICT {}", key[t]).unwrap();
                    map.remove(&key[t]);
                    unlink(&mut prev, &mut next, t);
                    i = t;
                    key[i] = k;
                    val[i] = v;
                } else {
                    i = key.len();
                    key.push(k);
                    val.push(v);
                    prev.push(0);
                    next.push(0);
                }
                map.insert(k, i);
                push_front(&mut prev, &mut next, i);
            }
        } else {
            let k: i64 = it.next().unwrap().parse().unwrap();
            if let Some(&i) = map.get(&k) {
                writeln!(out, "{}", val[i]).unwrap();
                unlink(&mut prev, &mut next, i);
                push_front(&mut prev, &mut next, i);
            } else {
                out.push_str("NONE\n");
            }
        }
    }
    out.push_str("STATE");
    let mut i = next[0];
    while i != 0 {
        write!(out, " {}", key[i]).unwrap();
        i = next[i];
    }
    out.push('\n');
    io::stdout().write_all(out.as_bytes()).unwrap();
}
