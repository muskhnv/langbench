This uses Kahn's algorithm with a min-heap over the zero-indegree tasks, which always yields the lexicographically smallest topological order. Duplicate edges are counted in the indegrees, so they decrement correctly. A self-loop never reaches indegree zero, so it is caught by the count check. The input is read in one pass and the output is built in a single buffer.

```zig
const std = @import("std");

fn readInt(buf: []const u8, pos: *usize) u32 {
    var p = pos.*;
    while (p < buf.len and (buf[p] < '0' or buf[p] > '9')) : (p += 1) {}
    var v: u32 = 0;
    while (p < buf.len and buf[p] >= '0' and buf[p] <= '9') : (p += 1) {
        v = v * 10 + @as(u32, buf[p] - '0');
    }
    pos.* = p;
    return v;
}

fn heapPush(heap: []u32, hsize: *usize, x: u32) void {
    var i = hsize.*;
    hsize.* += 1;
    heap[i] = x;
    while (i > 0) {
        const parent = (i - 1) / 2;
        if (heap[parent] > heap[i]) {
            const t = heap[parent];
            heap[parent] = heap[i];
            heap[i] = t;
            i = parent;
        } else break;
    }
}

fn heapPop(heap: []u32, hsize: *usize) u32 {
    const top = heap[0];
    hsize.* -= 1;
    const sz = hsize.*;
    if (sz > 0) {
        heap[0] = heap[sz];
        var i: usize = 0;
        while (true) {
            const l = 2 * i + 1;
            const r = l + 1;
            var smallest = i;
            if (l < sz and heap[l] < heap[smallest]) smallest = l;
            if (r < sz and heap[r] < heap[smallest]) smallest = r;
            if (smallest == i) break;
            const t = heap[smallest];
            heap[smallest] = heap[i];
            heap[i] = t;
            i = smallest;
        }
    }
    return top;
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;
    const cap: usize = 1 << 25;
    const buf = try gpa.alloc(u8, cap);
    defer gpa.free(buf);
    var len: usize = 0;
    const stdin = std.fs.File.stdin();
    while (len < cap) {
        const r = try stdin.read(buf[len..]);
        if (r == 0) break;
        len += r;
    }
    const data = buf[0..len];
    var pos: usize = 0;
    const n: usize = readInt(data, &pos);
    const m: usize = readInt(data, &pos);

    const ea = try gpa.alloc(u32, m);
    defer gpa.free(ea);
    const eb = try gpa.alloc(u32, m);
    defer gpa.free(eb);

    const start = try gpa.alloc(usize, n + 2);
    defer gpa.free(start);
    @memset(start, 0);
    const indeg = try gpa.alloc(u32, n + 1);
    defer gpa.free(indeg);
    @memset(indeg, 0);

    for (0..m) |i| {
        const a = readInt(data, &pos);
        const b = readInt(data, &pos);
        ea[i] = a;
        eb[i] = b;
        start[a + 1] += 1;
        indeg[b] += 1;
    }
    // prefix sums: start[v] = beginning index for node v (1-based nodes)
    for (1..n + 2) |i| {
        start[i] += start[i - 1];
    }
    const fill = try gpa.alloc(usize, n + 2);
    defer gpa.free(fill);
    @memcpy(fill, start);
    const adj = try gpa.alloc(u32, m);
    defer gpa.free(adj);
    for (0..m) |i| {
        const a = ea[i];
        adj[fill[a]] = eb[i];
        fill[a] += 1;
    }

    const heap = try gpa.alloc(u32, n + 1);
    defer gpa.free(heap);
    var hsize: usize = 0;
    for (1..n + 1) |v| {
        if (indeg[v] == 0) heapPush(heap, &hsize, @intCast(v));
    }

    const order = try gpa.alloc(u32, n);
    defer gpa.free(order);
    var cnt: usize = 0;
    while (hsize > 0) {
        const v = heapPop(heap, &hsize);
        order[cnt] = v;
        cnt += 1;
        var e = start[v];
        const end = start[v + 1];
        while (e < end) : (e += 1) {
            const w = adj[e];
            indeg[w] -= 1;
            if (indeg[w] == 0) heapPush(heap, &hsize, w);
        }
    }

    const stdout = std.fs.File.stdout();
    if (cnt < n) {
        try stdout.writeAll("CYCLE\n");
        return;
    }

    const out = try gpa.alloc(u8, n * 8 + 16);
    defer gpa.free(out);
    var op: usize = 0;
    for (0..n) |i| {
        if (i > 0) {
            out[op] = ' ';
            op += 1;
        }
        var x = order[i];
        var tmp: [12]u8 = undefined;
        var t: usize = 0;
        while (true) {
            tmp[t] = @as(u8, @intCast(x % 10)) + '0';
            t += 1;
            x /= 10;
            if (x == 0) break;
        }
        while (t > 0) {
            t -= 1;
            out[op] = tmp[t];
            op += 1;
        }
    }
    out[op] = '\n';
    op += 1;
    try stdout.writeAll(out[0..op]);
}
```