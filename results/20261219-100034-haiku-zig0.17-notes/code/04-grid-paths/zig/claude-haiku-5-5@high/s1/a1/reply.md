This is a BFS from `S` that also counts shortest paths. Each cell's count is final when it is popped, because all its predecessors sit one BFS layer earlier and have already been processed. When a neighbour is first reached, it takes the current distance and count. When it is reached again at exactly one more step, the count is added modulo 1 000 000 007. The input is tokenised on whitespace, which is safe because grid rows contain no spaces.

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
    var r: usize = 0;
    while (r < H) : (r += 1) {
        const row = it.next().?;
        @memcpy(grid[r * W ..][0..W], row[0..W]);
    }

    var s_idx: usize = 0;
    var e_idx: usize = 0;
    for (grid, 0..) |ch, i| {
        if (ch == 'S') s_idx = i;
        if (ch == 'E') e_idx = i;
    }

    const dist = try gpa.alloc(i32, n);
    @memset(dist, -1);
    const cnt = try gpa.alloc(u64, n);
    @memset(cnt, 0);
    const queue = try gpa.alloc(u32, n);

    var head: usize = 0;
    var tail: usize = 0;
    dist[s_idx] = 0;
    cnt[s_idx] = 1;
    queue[tail] = @intCast(s_idx);
    tail += 1;

    while (head < tail) {
        const u = queue[head];
        head += 1;
        const ur = u / W;
        const uc = u % W;
        const du = dist[u];
        const cu = cnt[u];

        var k: usize = 0;
        while (k < 4) : (k += 1) {
            var v: usize = undefined;
            switch (k) {
                0 => {
                    if (ur == 0) continue;
                    v = u - W;
                },
                1 => {
                    if (ur + 1 >= H) continue;
                    v = u + W;
                },
                2 => {
                    if (uc == 0) continue;
                    v = u - 1;
                },
                else => {
                    if (uc + 1 >= W) continue;
                    v = u + 1;
                },
            }
            if (grid[v] == '#') continue;
            if (dist[v] == -1) {
                dist[v] = du + 1;
                cnt[v] = cu;
                queue[tail] = @intCast(v);
                tail += 1;
            } else if (dist[v] == du + 1) {
                cnt[v] = (cnt[v] + cu) % MOD;
            }
        }
    }

    var wbuf: [4096]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    const out = &fw.interface;

    if (dist[e_idx] == -1) {
        try out.print("-1 0\n", .{});
    } else {
        try out.print("{d} {d}\n", .{ dist[e_idx], cnt[e_idx] });
    }
    try out.flush();
}
```