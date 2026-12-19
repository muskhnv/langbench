This uses Kahn's algorithm with a min-heap: start with all tasks that have no unmet prerequisites, always take the smallest available task next, and release its successors. If fewer than `n` tasks get output, there is a cycle (self-loops included, since they never reach in-degree zero). Input is read in one go and parsed by tokenizing on whitespace, and the adjacency list is stored in CSR form to keep memory compact.

```zig
const std = @import("std");

fn lessU32(_: void, a: u32, b: u32) std.math.Order {
    return std.math.order(a, b);
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.arena.allocator();

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(gpa, .unlimited);

    var it = std.mem.tokenizeAny(u8, input, " \t\r\n");
    const n = try std.fmt.parseInt(usize, it.next().?, 10);
    const m = try std.fmt.parseInt(usize, it.next().?, 10);

    const ea = try gpa.alloc(u32, m);
    const eb = try gpa.alloc(u32, m);
    const indeg = try gpa.alloc(u32, n + 1);
    @memset(indeg, 0);
    const start = try gpa.alloc(usize, n + 2);
    @memset(start, 0);

    var i: usize = 0;
    while (i < m) : (i += 1) {
        const a = try std.fmt.parseInt(u32, it.next().?, 10);
        const b = try std.fmt.parseInt(u32, it.next().?, 10);
        ea[i] = a;
        eb[i] = b;
        start[a] += 1;
        indeg[b] += 1;
    }

    // prefix sums: start[v] = beginning offset of v's adjacency
    // convert counts into offsets
    var acc: usize = 0;
    var v: usize = 0;
    while (v <= n + 1) : (v += 1) {
        const c = start[v];
        start[v] = acc;
        acc += c;
    }
    const pos = try gpa.alloc(usize, n + 2);
    @memcpy(pos, start);
    const adj = try gpa.alloc(u32, m);
    i = 0;
    while (i < m) : (i += 1) {
        const a = ea[i];
        adj[pos[a]] = eb[i];
        pos[a] += 1;
    }

    var pq: std.PriorityQueue(u32, void, lessU32) = .empty;
    var u: usize = 1;
    while (u <= n) : (u += 1) {
        if (indeg[u] == 0) try pq.push(gpa, @intCast(u));
    }

    const order = try gpa.alloc(u32, n);
    var cnt: usize = 0;
    while (pq.pop()) |x| {
        order[cnt] = x;
        cnt += 1;
        const s = start[x];
        const e = if (x + 1 <= n + 1) start[x + 1] else acc;
        var k: usize = s;
        while (k < e) : (k += 1) {
            const y = adj[k];
            indeg[y] -= 1;
            if (indeg[y] == 0) try pq.push(gpa, y);
        }
    }

    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    const out = &fw.interface;

    if (cnt < n) {
        try out.writeAll("CYCLE\n");
    } else {
        for (order[0..cnt], 0..) |x, idx| {
            if (idx > 0) try out.writeByte(' ');
            try out.print("{d}", .{x});
        }
        try out.writeByte('\n');
    }
    try out.flush();
}
```