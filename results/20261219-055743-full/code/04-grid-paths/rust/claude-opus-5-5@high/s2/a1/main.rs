use std::io::*;

fn main() {
    let mut s = String::new();
    stdin().read_to_string(&mut s).unwrap();
    let mut it = s.split_whitespace();
    let h: usize = it.next().unwrap().parse().unwrap();
    let w: usize = it.next().unwrap().parse().unwrap();
    let n = h * w;
    let mut free = vec![false; n];
    let mut st = usize::MAX;
    let mut en = usize::MAX;
    for i in 0..h {
        let row = it.next().unwrap_or("").as_bytes();
        for j in 0..w.min(row.len()) {
            let c = row[j];
            let id = i * w + j;
            match c {
                b'#' => {}
                b'S' => { free[id] = true; st = id; }
                b'E' => { free[id] = true; en = id; }
                _ => { free[id] = true; }
            }
        }
    }
    if st == usize::MAX || en == usize::MAX {
        println!("-1 0");
        return;
    }
    const MD: u64 = 1_000_000_007;
    let mut dist = vec![u32::MAX; n];
    let mut cnt = vec![0u64; n];
    let mut q = Vec::with_capacity(n);
    dist[st] = 0;
    cnt[st] = 1;
    q.push(st);
    let mut head = 0;
    while head < q.len() {
        let u = q[head];
        head += 1;
        let r = u / w;
        let c = u % w;
        let du = dist[u];
        let cu = cnt[u];
        let mut nb = [usize::MAX; 4];
        if r > 0 { nb[0] = u - w; }
        if r + 1 < h { nb[1] = u + w; }
        if c > 0 { nb[2] = u - 1; }
        if c + 1 < w { nb[3] = u + 1; }
        for &v in nb.iter() {
            if v == usize::MAX || !free[v] { continue; }
            if dist[v] == u32::MAX {
                dist[v] = du + 1;
                cnt[v] = cu;
                q.push(v);
            } else if dist[v] == du + 1 {
                cnt[v] = (cnt[v] + cu) % MD;
            }
        }
    }
    if dist[en] == u32::MAX {
        println!("-1 0");
    } else {
        println!("{} {}", dist[en], cnt[en] % MD);
    }
}
