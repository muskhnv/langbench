This is a BFS from `S` over the grid. When a neighbour is first reached, it gets distance `d+1` and inherits the path count of the current cell. When a neighbour is already at distance `d+1`, the current cell's count is added to it, modulo 1 000 000 007. The whole BFS runs to completion, so the count at `E` is final when it is printed. I haven't compiled or run this.

```zig
const std = @import("std");

const MOD: u64 = 1_000_000_007;

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.arena.allocator();

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(gpa, .unlimited);

    var it = std.mem.tokenizeAny(u8, input, " \r\n\t");
    const H = try std.fmt.parseInt(usize, it.next().?, 10);
    const W = try std.fmt.parseInt(usize, it.next().?, 10);
    const n = H * W;

    const grid = try gpa.alloc(u8, n);
    for (0..H) |r| {
        const line = it.next().?;
        @memcpy(grid[r * W .. (r + 1) * W], line[0..W]);
    }

    var s: usize = 0;
    var e: usize = 0;
    for (grid, 0..) |ch, i| {
        if (ch == 'S') s = i;
        if (ch == 'E') e = i;
    }

    const dist = try gpa.alloc(i32, n);
    @memset(dist, -1);
    const cnt = try gpa.alloc(u64, n);
    @memset(cnt, 0);
    const queue = try gpa.alloc(usize, n);

    var head: usize = 0;
    var tail: usize = 0;
    dist[s] = 0;
    cnt[s] = 1;
    queue[tail] = s;
    tail += 1;

    while (head < tail) {
        const u = queue[head];
        head += 1;
        const r = u / W;
        const c = u % W;
        var nb: [4]usize = undefined;
        var k: usize = 0;
        if (r > 0) {
            nb[k] = u - W;
            k += 1;
        }
        if (r + 1 < H) {
            nb[k] = u + W;
            k += 1;
        }
        if (c > 0) {
            nb[k] = u - 1;
            k += 1;
        }
        if (c + 1 < W) {
            nb[k] = u + 1;
            k += 1;
        }
        for (nb[0..k]) |v| {
            if (grid[v] == '#') continue;
            if (dist[v] == -1) {
                dist[v] = dist[u] + 1;
                cnt[v] = cnt[u];
                queue[tail] = v;
                tail += 1;
            } else if (dist[v] == dist[u] + 1) {
                cnt[v] = (cnt[v] + cnt[u]) % MOD;
            }
        }
    }

    var wbuf: [4096]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    const out = &fw.interface;
    if (dist[e] == -1) {
        try out.print("-1 0\n", .{});
    } else {
        try out.print("{d} {d}\n", .{ dist[e], cnt[e] });
    }
    try out.flush();
}
```