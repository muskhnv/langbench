This is a breadth-first search from `S`. Each cell's distance is final when it is popped, so its path count can be pushed to neighbours one level further out. A neighbour reached for the first time takes the current count; one already at distance `d+1` adds to its count modulo 1 000 000 007. Input is read in full and split on whitespace, since grid rows contain no spaces.

```zig
const std = @import("std");

const MOD: u64 = 1_000_000_007;

pub fn main() !void {
    const gpa = std.heap.page_allocator;

    // Read all of stdin.
    var data: std.ArrayList(u8) = .empty;
    defer data.deinit(gpa);
    var chunk: [65536]u8 = undefined;
    const stdin = std.fs.File.stdin();
    while (true) {
        const n = try stdin.read(&chunk);
        if (n == 0) break;
        try data.appendSlice(gpa, chunk[0..n]);
    }

    var it = std.mem.tokenizeAny(u8, data.items, " \r\n\t");
    const H = try std.fmt.parseInt(usize, it.next().?, 10);
    const W = try std.fmt.parseInt(usize, it.next().?, 10);

    const total = H * W;
    const grid = try gpa.alloc(u8, total);
    defer gpa.free(grid);

    var s_idx: usize = 0;
    var e_idx: usize = 0;
    var r: usize = 0;
    while (r < H) : (r += 1) {
        const row = it.next().?;
        @memcpy(grid[r * W .. (r + 1) * W], row[0..W]);
        var c: usize = 0;
        while (c < W) : (c += 1) {
            const ch = grid[r * W + c];
            if (ch == 'S') s_idx = r * W + c;
            if (ch == 'E') e_idx = r * W + c;
        }
    }

    const dist = try gpa.alloc(i32, total);
    defer gpa.free(dist);
    @memset(dist, -1);

    const cnt = try gpa.alloc(u64, total);
    defer gpa.free(cnt);
    @memset(cnt, 0);

    const queue = try gpa.alloc(u32, total);
    defer gpa.free(queue);

    var head: usize = 0;
    var tail: usize = 0;
    dist[s_idx] = 0;
    cnt[s_idx] = 1;
    queue[tail] = @intCast(s_idx);
    tail += 1;

    while (head < tail) {
        const u: usize = queue[head];
        head += 1;
        const ur = u / W;
        const uc = u % W;
        const du = dist[u];
        const cu = cnt[u];

        // Four neighbours.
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

    var buf: [128]u8 = undefined;
    const out = if (dist[e_idx] == -1)
        try std.fmt.bufPrint(&buf, "-1 0\n", .{})
    else
        try std.fmt.bufPrint(&buf, "{d} {d}\n", .{ dist[e_idx], cnt[e_idx] % MOD });

    try std.fs.File.stdout().writeAll(out);
}
```