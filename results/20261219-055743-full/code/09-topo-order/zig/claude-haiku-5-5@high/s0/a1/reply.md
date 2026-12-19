This uses Kahn's algorithm with a min-heap, so each step takes the smallest available task. If not all `n` tasks get placed, there is a cycle and the program prints `CYCLE`. Input is read and output is written with raw Linux syscalls into fixed-size static buffers, which avoids depending on the changing `std.io` API. I have not compiled or run this.

```zig
const std = @import("std");
const linux = std.os.linux;

const MAXN = 200005;
const IBUF = 8 << 20;

var ibuf: [IBUF]u8 = undefined;
var obuf: [IBUF]u8 = undefined;
var ea: [MAXN]u32 = undefined;
var eb: [MAXN]u32 = undefined;
var outdeg: [MAXN]u32 = undefined;
var start: [MAXN + 1]u32 = undefined;
var fillp: [MAXN + 1]u32 = undefined;
var adj: [MAXN]u32 = undefined;
var indeg: [MAXN]u32 = undefined;
var heap: [MAXN]u32 = undefined;
var order: [MAXN]u32 = undefined;
var hs: usize = 0;

fn readInt(buf: []const u8, pos: *usize) u32 {
    var p = pos.*;
    while (p < buf.len and (buf[p] < '0' or buf[p] > '9')) p += 1;
    var v: u32 = 0;
    while (p < buf.len and buf[p] >= '0' and buf[p] <= '9') {
        v = v * 10 + @as(u32, buf[p] - '0');
        p += 1;
    }
    pos.* = p;
    return v;
}

fn push(x: u32) void {
    var i: usize = hs;
    hs += 1;
    heap[i] = x;
    while (i > 0) {
        const p = (i - 1) / 2;
        if (heap[p] <= heap[i]) break;
        const t = heap[p];
        heap[p] = heap[i];
        heap[i] = t;
        i = p;
    }
}

fn pop() u32 {
    const top = heap[0];
    hs -= 1;
    heap[0] = heap[hs];
    var i: usize = 0;
    while (true) {
        const l = 2 * i + 1;
        const r = l + 1;
        var smallest = i;
        if (l < hs and heap[l] < heap[smallest]) smallest = l;
        if (r < hs and heap[r] < heap[smallest]) smallest = r;
        if (smallest == i) break;
        const t = heap[smallest];
        heap[smallest] = heap[i];
        heap[i] = t;
        i = smallest;
    }
    return top;
}

pub fn main() void {
    var len: usize = 0;
    while (len < ibuf.len) {
        const r = linux.read(0, ibuf[len..].ptr, ibuf.len - len);
        const rc: isize = @bitCast(r);
        if (rc <= 0) break;
        len += @intCast(rc);
    }
    const input = ibuf[0..len];
    var pos: usize = 0;
    const n: usize = readInt(input, &pos);
    const m: usize = readInt(input, &pos);

    for (0..n + 2) |i| {
        outdeg[i] = 0;
        indeg[i] = 0;
    }
    for (0..m) |i| {
        const a = readInt(input, &pos);
        const b = readInt(input, &pos);
        ea[i] = a;
        eb[i] = b;
        outdeg[a] += 1;
        indeg[b] += 1;
    }
    // CSR
    start[1] = 0;
    for (1..n + 1) |v| {
        start[v + 1] = start[v] + outdeg[v];
    }
    for (1..n + 2) |v| {
        fillp[v] = start[v];
    }
    for (0..m) |i| {
        const a = ea[i];
        adj[fillp[a]] = eb[i];
        fillp[a] += 1;
    }

    hs = 0;
    for (1..n + 1) |v| {
        if (indeg[v] == 0) push(@intCast(v));
    }
    var cnt: usize = 0;
    while (hs > 0) {
        const u = pop();
        order[cnt] = u;
        cnt += 1;
        var e: usize = start[u];
        const end: usize = start[u + 1];
        while (e < end) : (e += 1) {
            const v = adj[e];
            indeg[v] -= 1;
            if (indeg[v] == 0) push(v);
        }
    }

    var out: []u8 = undefined;
    var olen: usize = 0;
    if (cnt < n) {
        const msg = "CYCLE\n";
        for (msg, 0..) |c, i| obuf[i] = c;
        olen = msg.len;
    } else {
        for (0..n) |i| {
            var x = order[i];
            var tmp: [12]u8 = undefined;
            var tl: usize = 0;
            while (true) {
                tmp[tl] = @intCast('0' + x % 10);
                tl += 1;
                x /= 10;
                if (x == 0) break;
            }
            while (tl > 0) {
                tl -= 1;
                obuf[olen] = tmp[tl];
                olen += 1;
            }
            if (i + 1 < n) {
                obuf[olen] = ' ';
            } else {
                obuf[olen] = '\n';
            }
            olen += 1;
        }
    }
    out = obuf[0..olen];
    var written: usize = 0;
    while (written < out.len) {
        const r = linux.write(1, out[written..].ptr, out.len - written);
        const rc: isize = @bitCast(r);
        if (rc <= 0) break;
        written += @intCast(rc);
    }
}
```