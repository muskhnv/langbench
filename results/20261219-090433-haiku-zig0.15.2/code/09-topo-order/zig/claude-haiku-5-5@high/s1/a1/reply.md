This uses Kahn's algorithm with a min-heap. Tasks with zero remaining indegree go into the heap, and the smallest available task is always taken next. If fewer than `n` tasks get output, there is a cycle (self-loops count as cycles because they never reach indegree zero). Input is read in one go and parsed by hand, and output is written through a single buffer.

```zig
const std = @import("std");

fn nextInt(data: []const u8, pos: *usize) u32 {
    while (pos.* < data.len and (data[pos.*] < '0' or data[pos.*] > '9')) pos.* += 1;
    var v: u32 = 0;
    while (pos.* < data.len and data[pos.*] >= '0' and data[pos.*] <= '9') {
        v = v * 10 + (data[pos.*] - '0');
        pos.* += 1;
    }
    return v;
}

fn heapPush(h: []u32, sz: *usize, v: u32) void {
    var i = sz.*;
    sz.* += 1;
    h[i] = v;
    while (i > 0) {
        const p = (i - 1) / 2;
        if (h[p] <= h[i]) break;
        const t = h[p];
        h[p] = h[i];
        h[i] = t;
        i = p;
    }
}

fn heapPop(h: []u32, sz: *usize) u32 {
    const top = h[0];
    sz.* -= 1;
    h[0] = h[sz.*];
    var i: usize = 0;
    const n = sz.*;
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

pub fn main() !void {
    const allocator = std.heap.page_allocator;
    const data = try std.fs.File.stdin().readToEndAlloc(allocator, 1 << 27);
    defer allocator.free(data);

    var pos: usize = 0;
    const n: usize = nextInt(data, &pos);
    const m: usize = nextInt(data, &pos);

    const ea = try allocator.alloc(u32, m);
    defer allocator.free(ea);
    const eb = try allocator.alloc(u32, m);
    defer allocator.free(eb);

    const start = try allocator.alloc(usize, n + 2);
    defer allocator.free(start);
    @memset(start, 0);

    const indeg = try allocator.alloc(u32, n + 1);
    defer allocator.free(indeg);
    @memset(indeg, 0);

    var i: usize = 0;
    while (i < m) : (i += 1) {
        const a = nextInt(data, &pos);
        const b = nextInt(data, &pos);
        ea[i] = a;
        eb[i] = b;
        start[a + 1] += 1;
        indeg[b] += 1;
    }
    // prefix sums: start[v] = beginning index for node v (v in 1..n)
    var v: usize = 1;
    while (v <= n + 1) : (v += 1) {
        start[v] += start[v - 1];
    }

    const fill = try allocator.alloc(usize, n + 2);
    defer allocator.free(fill);
    @memcpy(fill, start);

    const adj = try allocator.alloc(u32, m);
    defer allocator.free(adj);
    i = 0;
    while (i < m) : (i += 1) {
        const a = ea[i];
        adj[fill[a]] = eb[i];
        fill[a] += 1;
    }

    const heap = try allocator.alloc(u32, n + 1);
    defer allocator.free(heap);
    var hs: usize = 0;

    v = 1;
    while (v <= n) : (v += 1) {
        if (indeg[v] == 0) heapPush(heap, &hs, @intCast(v));
    }

    const order = try allocator.alloc(u32, n);
    defer allocator.free(order);
    var cnt: usize = 0;

    while (hs > 0) {
        const u = heapPop(heap, &hs);
        order[cnt] = u;
        cnt += 1;
        var e = start[u];
        const end = start[u + 1];
        while (e < end) : (e += 1) {
            const w = adj[e];
            indeg[w] -= 1;
            if (indeg[w] == 0) heapPush(heap, &hs, w);
        }
    }

    const stdout = std.fs.File.stdout();
    if (cnt < n) {
        try stdout.writeAll("CYCLE\n");
        return;
    }

    const buf = try allocator.alloc(u8, n * 8 + 16);
    defer allocator.free(buf);
    var bl: usize = 0;
    for (order, 0..) |x, idx| {
        if (idx > 0) {
            buf[bl] = ' ';
            bl += 1;
        }
        var tmp: [12]u8 = undefined;
        var t: usize = 0;
        var y: u32 = x;
        if (y == 0) {
            tmp[0] = '0';
            t = 1;
        }
        while (y > 0) {
            tmp[t] = @as(u8, @intCast(y % 10)) + '0';
            t += 1;
            y /= 10;
        }
        while (t > 0) {
            t -= 1;
            buf[bl] = tmp[t];
            bl += 1;
        }
    }
    buf[bl] = '\n';
    bl += 1;
    try stdout.writeAll(buf[0..bl]);
}
```