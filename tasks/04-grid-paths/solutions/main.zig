const std = @import("std");

const MOD: u32 = 1_000_000_007;

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.gpa;

    var in_buf: [64 * 1024]u8 = undefined;
    var stdin = std.Io.File.stdin().reader(io, &in_buf);
    const data = try stdin.interface.allocRemaining(gpa, .unlimited);
    defer gpa.free(data);

    var lines = std.mem.splitScalar(u8, data, '\n');
    var hdr = std.mem.tokenizeAny(u8, lines.next().?, " \t\r");
    const h = try std.fmt.parseInt(usize, hdr.next().?, 10);
    const w = try std.fmt.parseInt(usize, hdr.next().?, 10);
    const n = h * w;

    const wall = try gpa.alloc(bool, n);
    defer gpa.free(wall);
    var s: usize = 0;
    var e: usize = 0;
    for (0..h) |r| {
        const row = lines.next().?;
        for (0..w) |c| {
            const ch = row[c];
            wall[r * w + c] = ch == '#';
            if (ch == 'S') s = r * w + c;
            if (ch == 'E') e = r * w + c;
        }
    }

    const dist = try gpa.alloc(i32, n);
    defer gpa.free(dist);
    const ways = try gpa.alloc(u32, n);
    defer gpa.free(ways);
    const queue = try gpa.alloc(u32, n);
    defer gpa.free(queue);
    @memset(dist, -1);
    @memset(ways, 0);

    dist[s] = 0;
    ways[s] = 1;
    queue[0] = @intCast(s);
    var head: usize = 0;
    var tail: usize = 1;
    while (head < tail) : (head += 1) {
        const v: usize = queue[head];
        if (v == e) break; // all predecessors of E (distance L-1) were processed before E
        const r = v / w;
        const c = v % w;
        var nb: [4]usize = undefined;
        var k: usize = 0;
        if (r > 0) {
            nb[k] = v - w;
            k += 1;
        }
        if (r + 1 < h) {
            nb[k] = v + w;
            k += 1;
        }
        if (c > 0) {
            nb[k] = v - 1;
            k += 1;
        }
        if (c + 1 < w) {
            nb[k] = v + 1;
            k += 1;
        }
        for (nb[0..k]) |u| {
            if (wall[u]) continue;
            if (dist[u] == -1) {
                dist[u] = dist[v] + 1;
                ways[u] = ways[v];
                queue[tail] = @intCast(u);
                tail += 1;
            } else if (dist[u] == dist[v] + 1) {
                ways[u] = @intCast((@as(u64, ways[u]) + ways[v]) % MOD);
            }
        }
    }

    var out_buf: [256]u8 = undefined;
    var stdout = std.Io.File.stdout().writer(io, &out_buf);
    const o = &stdout.interface;
    if (dist[e] == -1) {
        try o.writeAll("-1 0\n");
    } else {
        try o.print("{d} {d}\n", .{ dist[e], ways[e] });
    }
    try o.flush();
}
