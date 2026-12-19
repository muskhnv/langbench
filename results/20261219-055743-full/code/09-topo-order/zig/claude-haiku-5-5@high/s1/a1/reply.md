This uses Kahn's algorithm with a min-heap: repeatedly take the smallest task whose prerequisites are all done. If fewer than `n` tasks get output, there is a cycle (self-loops included), and the program prints `CYCLE`. I have not compiled or run this, and the stdin/stdout calls use `std.posix`, whose API has shifted between Zig releases.

```zig
const std = @import("std");

fn push(h: []u32, hs: *usize, v: u32) void {
    var i = hs.*;
    hs.* += 1;
    while (i > 0) {
        const p = (i - 1) / 2;
        if (h[p] <= v) break;
        h[i] = h[p];
        i = p;
    }
    h[i] = v;
}

fn pop(h: []u32, hs: *usize) u32 {
    const top = h[0];
    hs.* -= 1;
    const n = hs.*;
    if (n == 0) return top;
    const v = h[n];
    var i: usize = 0;
    while (true) {
        var c = 2 * i + 1;
        if (c >= n) break;
        if (c + 1 < n and h[c + 1] < h[c]) c += 1;
        if (h[c] >= v) break;
        h[i] = h[c];
        i = c;
    }
    h[i] = v;
    return top;
}

pub fn main() !void {
    const alloc = std.heap.page_allocator;

    var cap: usize = 1 << 16;
    var buf = try alloc.alloc(u8, cap);
    var len: usize = 0;
    while (true) {
        if (len == cap) {
            const nc = cap * 2;
            const nb = try alloc.alloc(u8, nc);
            @memcpy(nb[0..len], buf[0..len]);
            alloc.free(buf);
            buf = nb;
            cap = nc;
        }
        const r = std.posix.read(0, buf[len..]) catch break;
        if (r == 0) break;
        len += r;
    }

    var pos: usize = 0;
    // parse helper inline
    const data = buf[0..len];
    var nums: [2]usize = undefined;
    _ = &nums;

    // read n
    var vals_read: usize = 0;
    var out_vals: [2]usize = .{ 0, 0 };
    while (vals_read < 2) : (vals_read += 1) {
        while (pos < data.len and (data[pos] < '0' or data[pos] > '9')) pos += 1;
        var v: usize = 0;
        while (pos < data.len and data[pos] >= '0' and data[pos] <= '9') {
            v = v * 10 + (data[pos] - '0');
            pos += 1;
        }
        out_vals[vals_read] = v;
    }
    const n = out_vals[0];
    const m = out_vals[1];

    const ea = try alloc.alloc(u32, m);
    const eb = try alloc.alloc(u32, m);
    const cnt = try alloc.alloc(u32, n + 1);
    const indeg = try alloc.alloc(u32, n);
    @memset(cnt, 0);
    @memset(indeg, 0);

    for (0..m) |i| {
        var pair: [2]usize = .{ 0, 0 };
        for (0..2) |k| {
            while (pos < data.len and (data[pos] < '0' or data[pos] > '9')) pos += 1;
            var v: usize = 0;
            while (pos < data.len and data[pos] >= '0' and data[pos] <= '9') {
                v = v * 10 + (data[pos] - '0');
                pos += 1;
            }
            pair[k] = v;
        }
        const a: u32 = @intCast(pair[0] - 1);
        const b: u32 = @intCast(pair[1] - 1);
        ea[i] = a;
        eb[i] = b;
        cnt[a] += 1;
        indeg[b] += 1;
    }

    // CSR
    const start = try alloc.alloc(u32, n + 1);
    start[0] = 0;
    for (0..n) |i| {
        start[i + 1] = start[i] + cnt[i];
    }
    const fillpos = try alloc.alloc(u32, n);
    for (0..n) |i| fillpos[i] = start[i];
    const adj = try alloc.alloc(u32, m);
    for (0..m) |i| {
        const a = ea[i];
        adj[fillpos[a]] = eb[i];
        fillpos[a] += 1;
    }

    // Kahn with min-heap
    const heap = try alloc.alloc(u32, n + 1);
    var hs: usize = 0;
    for (0..n) |i| {
        if (indeg[i] == 0) push(heap, &hs, @intCast(i));
    }

    const order = try alloc.alloc(u32, n);
    var oc: usize = 0;
    while (hs > 0) {
        const u = pop(heap, &hs);
        order[oc] = u;
        oc += 1;
        var e: usize = start[u];
        const end: usize = start[u + 1];
        while (e < end) : (e += 1) {
            const v = adj[e];
            indeg[v] -= 1;
            if (indeg[v] == 0) push(heap, &hs, v);
        }
    }

    var out: []u8 = undefined;
    if (oc < n) {
        out = try alloc.alloc(u8, 8);
        @memcpy(out[0..6], "CYCLE\n");
        out = out[0..6];
    } else {
        const ob = try alloc.alloc(u8, n * 8 + 16);
        var op: usize = 0;
        for (0..n) |i| {
            if (i > 0) {
                ob[op] = ' ';
                op += 1;
            }
            var v: usize = order[i] + 1;
            var tmp: [20]u8 = undefined;
            var tl: usize = 0;
            while (v > 0) {
                tmp[tl] = @intCast('0' + v % 10);
                tl += 1;
                v /= 10;
            }
            while (tl > 0) {
                tl -= 1;
                ob[op] = tmp[tl];
                op += 1;
            }
        }
        ob[op] = '\n';
        op += 1;
        out = ob[0..op];
    }

    var written: usize = 0;
    while (written < out.len) {
        const w = std.posix.write(1, out[written..]) catch break;
        if (w == 0) break;
        written += w;
    }
}
```