This uses Kahn's algorithm with a min-heap: start with every task that has no unfinished prerequisites, always output the smallest available task, and release its dependents. If fewer than `n` tasks get output, there is a cycle. It runs in O((n + m) log n).

The input is read with `std.posix.read` into a 32 MB buffer, and the output is built in a single buffer and written with `std.posix.write`. I have not compiled this against Zig 0.17.1, so the I/O calls are the part most likely to need adjusting if the standard library API has shifted.

```zig
const std = @import("std");

fn readInt(buf: []const u8, pos: *usize) usize {
    while (pos.* < buf.len and (buf[pos.*] < '0' or buf[pos.*] > '9')) pos.* += 1;
    var v: usize = 0;
    while (pos.* < buf.len and buf[pos.*] >= '0' and buf[pos.*] <= '9') : (pos.* += 1) {
        v = v * 10 + @as(usize, buf[pos.*] - '0');
    }
    return v;
}

fn heapPush(h: []u32, hs: *usize, v: u32) void {
    var i = hs.*;
    h[i] = v;
    hs.* += 1;
    while (i > 0) {
        const p = (i - 1) / 2;
        if (h[p] > h[i]) {
            const t = h[p];
            h[p] = h[i];
            h[i] = t;
            i = p;
        } else break;
    }
}

fn heapPop(h: []u32, hs: *usize) u32 {
    const top = h[0];
    hs.* -= 1;
    h[0] = h[hs.*];
    var i: usize = 0;
    const n = hs.*;
    while (true) {
        const l = 2 * i + 1;
        const r = l + 1;
        var s = i;
        if (l < n and h[l] < h[s]) s = l;
        if (r < n and h[r] < h[s]) s = r;
        if (s == i) break;
        const t = h[s];
        h[s] = h[i];
        h[i] = t;
        i = s;
    }
    return top;
}

fn writeAll(bytes: []const u8) void {
    var off: usize = 0;
    while (off < bytes.len) {
        const w = std.posix.write(std.posix.STDOUT_FILENO, bytes[off..]) catch return;
        if (w == 0) return;
        off += w;
    }
}

pub fn main() !void {
    const alloc = std.heap.page_allocator;
    const cap: usize = 1 << 25;
    const buf = try alloc.alloc(u8, cap);
    var len: usize = 0;
    while (len < cap) {
        const r = std.posix.read(std.posix.STDIN_FILENO, buf[len..]) catch break;
        if (r == 0) break;
        len += r;
    }
    const data = buf[0..len];
    var pos: usize = 0;
    const n = readInt(data, &pos);
    const m = readInt(data, &pos);

    const ea = try alloc.alloc(u32, m);
    const eb = try alloc.alloc(u32, m);
    const start = try alloc.alloc(u32, n + 2);
    @memset(start, 0);
    const indeg = try alloc.alloc(u32, n + 1);
    @memset(indeg, 0);

    for (0..m) |i| {
        const a = readInt(data, &pos);
        const b = readInt(data, &pos);
        ea[i] = @intCast(a);
        eb[i] = @intCast(b);
        start[a + 1] += 1;
        indeg[b] += 1;
    }
    // prefix sums: start[v] = begin index for v (1-based v)
    var v: usize = 1;
    while (v <= n + 1) : (v += 1) {
        start[v] += start[v - 1];
    }
    const fill = try alloc.alloc(u32, n + 2);
    @memcpy(fill, start);
    const adj = try alloc.alloc(u32, if (m == 0) 1 else m);
    for (0..m) |i| {
        const a = ea[i];
        adj[fill[a]] = eb[i];
        fill[a] += 1;
    }

    const heap = try alloc.alloc(u32, n + 1);
    var hs: usize = 0;
    var u: usize = 1;
    while (u <= n) : (u += 1) {
        if (indeg[u] == 0) heapPush(heap, &hs, @intCast(u));
    }

    const order = try alloc.alloc(u32, n);
    var cnt: usize = 0;
    while (hs > 0) {
        const x = heapPop(heap, &hs);
        order[cnt] = x;
        cnt += 1;
        var e: usize = start[x];
        const end: usize = start[x + 1];
        while (e < end) : (e += 1) {
            const y = adj[e];
            indeg[y] -= 1;
            if (indeg[y] == 0) heapPush(heap, &hs, y);
        }
    }

    if (cnt < n) {
        writeAll("CYCLE\n");
        return;
    }

    const out = try alloc.alloc(u8, n * 8 + 16);
    var op: usize = 0;
    for (0..n) |i| {
        if (i > 0) {
            out[op] = ' ';
            op += 1;
        }
        const s = std.fmt.bufPrint(out[op..], "{d}", .{order[i]}) catch unreachable;
        op += s.len;
    }
    out[op] = '\n';
    op += 1;
    writeAll(out[0..op]);
}
```