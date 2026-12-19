This is a BFS from `S` over the free cells. Each cell records its distance and the number of shortest paths reaching it modulo 1 000 000 007. A neighbour reached for the first time takes the current cell's distance plus one and inherits its count. A neighbour already at that distance adds the current count to its own. Every predecessor of `E` is dequeued before `E` itself, so the count at `E` is final once BFS completes. I have not compiled or run this.

```zig
const std = @import("std");

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.arena.allocator();
    const MOD: u64 = 1_000_000_007;

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(gpa, .unlimited);

    var it = std.mem.tokenizeAny(u8, input, " \r\n\t");
    const h = try std.fmt.parseInt(usize, it.next().?, 10);
    const w = try std.fmt.parseInt(usize, it.next().?, 10);
    const n = h * w;

    const grid = try gpa.alloc(u8, n);
    var r: usize = 0;
    while (r < h) : (r += 1) {
        const row = it.next().?;
        @memcpy(grid[r * w ..][0..w], row[0..w]);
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
        const ur = u / w;
        const uc = u % w;
        const du = dist[u];
        var d: usize = 0;
        while (d < 4) : (d += 1) {
            const ok = switch (d) {
                0 => ur > 0,
                1 => ur + 1 < h,
                2 => uc > 0,
                else => uc + 1 < w,
            };
            if (!ok) continue;
            const v = switch (d) {
                0 => u - w,
                1 => u + w,
                2 => u - 1,
                else => u + 1,
            };
            if (grid[v] == '#') continue;
            if (dist[v] == -1) {
                dist[v] = du + 1;
                cnt[v] = cnt[u];
                queue[tail] = v;
                tail += 1;
            } else if (dist[v] == du + 1) {
                cnt[v] = (cnt[v] + cnt[u]) % MOD;
            }
        }
    }

    var wbuf: [256]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    const out = &fw.interface;
    if (dist[e] == -1) {
        try out.print("-1 0\n", .{});
    } else {
        try out.print("{d} {d}\n", .{ dist[e], cnt[e] % MOD });
    }
    try out.flush();
}
```