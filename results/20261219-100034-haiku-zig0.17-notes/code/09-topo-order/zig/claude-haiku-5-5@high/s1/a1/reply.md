This uses Kahn's algorithm with a min-heap. Each task whose dependencies are all placed goes into the heap, and the smallest available task is always taken next. If fewer than `n` tasks are placed, a cycle exists (self-loops included) and the program prints `CYCLE`. The input is read in one pass, and adjacency lists are stored in CSR form for speed. I have not compiled or run this against the Zig 0.17.1 toolchain.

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

    var it = std.mem.tokenizeAny(u8, input, " \r\n\t");
    const n = try std.fmt.parseInt(usize, it.next().?, 10);
    const m = try std.fmt.parseInt(usize, it.next().?, 10);

    const ea = try gpa.alloc(u32, m);
    const eb = try gpa.alloc(u32, m);
    const outcnt = try gpa.alloc(usize, n + 2);
    @memset(outcnt, 0);
    const indeg = try gpa.alloc(u32, n + 2);
    @memset(indeg, 0);

    for (0..m) |i| {
        const a = try std.fmt.parseInt(u32, it.next().?, 10);
        const b = try std.fmt.parseInt(u32, it.next().?, 10);
        ea[i] = a;
        eb[i] = b;
        outcnt[a] += 1;
        indeg[b] += 1;
    }

    // CSR adjacency
    const start = try gpa.alloc(usize, n + 2);
    @memset(start, 0);
    start[1] = 0;
    var v: usize = 1;
    while (v <= n) : (v += 1) {
        start[v + 1] = start[v] + outcnt[v];
    }
    const pos = try gpa.alloc(usize, n + 2);
    @memcpy(pos, start);
    const adj = try gpa.alloc(u32, m);
    for (0..m) |i| {
        const a = ea[i];
        adj[pos[a]] = eb[i];
        pos[a] += 1;
    }

    var pq: std.PriorityQueue(u32, void, lessU32) = .empty;
    v = 1;
    while (v <= n) : (v += 1) {
        if (indeg[v] == 0) try pq.push(gpa, @intCast(v));
    }

    const result = try gpa.alloc(u32, n);
    var cnt: usize = 0;
    while (pq.pop()) |x| {
        result[cnt] = x;
        cnt += 1;
        var e = start[x];
        while (e < start[x + 1]) : (e += 1) {
            const w = adj[e];
            indeg[w] -= 1;
            if (indeg[w] == 0) try pq.push(gpa, w);
        }
    }

    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    const out = &fw.interface;

    if (cnt < n) {
        try out.writeAll("CYCLE\n");
    } else {
        for (0..n) |i| {
            if (i > 0) try out.writeByte(' ');
            try out.print("{d}", .{result[i]});
        }
        try out.writeByte('\n');
    }
    try out.flush();
}
```