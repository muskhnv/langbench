const std = @import("std");

fn lessThan(_: void, a: u32, b: u32) std.math.Order {
    return std.math.order(a, b);
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.gpa;

    var in_buf: [64 * 1024]u8 = undefined;
    var stdin = std.Io.File.stdin().reader(io, &in_buf);
    const data = try stdin.interface.allocRemaining(gpa, .unlimited);
    defer gpa.free(data);

    var it = std.mem.tokenizeAny(u8, data, " \t\r\n");
    const n = try std.fmt.parseInt(usize, it.next().?, 10);
    const m = try std.fmt.parseInt(usize, it.next().?, 10);

    const ea = try gpa.alloc(u32, m);
    defer gpa.free(ea);
    const eb = try gpa.alloc(u32, m);
    defer gpa.free(eb);
    // Compressed adjacency (CSR): start[v]..start[v+1] indexes into adj.
    const start = try gpa.alloc(u32, n + 2);
    defer gpa.free(start);
    const indeg = try gpa.alloc(u32, n + 1);
    defer gpa.free(indeg);
    @memset(start, 0);
    @memset(indeg, 0);
    for (0..m) |i| {
        ea[i] = try std.fmt.parseInt(u32, it.next().?, 10);
        eb[i] = try std.fmt.parseInt(u32, it.next().?, 10);
        start[ea[i] + 1] += 1;
        indeg[eb[i]] += 1;
    }
    for (1..n + 2) |v| start[v] += start[v - 1];
    const adj = try gpa.alloc(u32, m);
    defer gpa.free(adj);
    const fill = try gpa.dupe(u32, start);
    defer gpa.free(fill);
    for (0..m) |i| {
        adj[fill[ea[i]]] = eb[i];
        fill[ea[i]] += 1;
    }

    var heap: std.PriorityQueue(u32, void, lessThan) = .empty;
    defer heap.deinit(gpa);
    try heap.ensureTotalCapacity(gpa, n);
    for (1..n + 1) |v| {
        if (indeg[v] == 0) try heap.push(gpa, @intCast(v));
    }

    const order = try gpa.alloc(u32, n);
    defer gpa.free(order);
    var k: usize = 0;
    while (heap.pop()) |v| {
        order[k] = v;
        k += 1;
        for (adj[start[v]..start[v + 1]]) |u| {
            indeg[u] -= 1;
            if (indeg[u] == 0) try heap.push(gpa, u);
        }
    }

    var out_buf: [64 * 1024]u8 = undefined;
    var stdout = std.Io.File.stdout().writer(io, &out_buf);
    const w = &stdout.interface;
    if (k < n) {
        try w.writeAll("CYCLE\n");
    } else {
        for (order, 0..) |v, i| {
            if (i > 0) try w.writeByte(' ');
            try w.print("{d}", .{v});
        }
        try w.writeByte('\n');
    }
    try w.flush();
}
