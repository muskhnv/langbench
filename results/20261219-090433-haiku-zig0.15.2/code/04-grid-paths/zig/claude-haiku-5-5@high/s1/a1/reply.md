## Approach

This is a breadth-first search from `S` that also counts shortest paths.

- **Distances:** BFS gives each cell its shortest distance from `S`. Cells are stored in a flat array with index `r * W + c`.
- **Counting:** `cnt[S] = 1`. When BFS first reaches a neighbour `v` from `u`, it sets `dist[v] = dist[u] + 1` and copies `cnt[u]`. If `v` was already reached at exactly `dist[u] + 1`, the count is added in modulo 1 000 000 007. Each shortest path to `v` ends with a step from some predecessor at distance one less, so summing predecessor counts gives the total.
- **Output:** If `E` is unreachable, print `-1 0`. Otherwise print `dist[E]` and `cnt[E]`.

**Input parsing:** Grid rows contain no spaces, so whitespace tokenisation reads the `H` rows directly.

**Complexity:** O(H·W) time and memory, about 10⁶ cells at most.

```zig
const std = @import("std");

const MOD: u64 = 1_000_000_007;

pub fn main() !void {
    const alloc = std.heap.page_allocator;

    const input = try std.fs.File.stdin().readToEndAlloc(alloc, 1 << 26);
    defer alloc.free(input);

    var it = std.mem.tokenizeAny(u8, input, " \r\n\t");
    const H = try std.fmt.parseInt(usize, it.next().?, 10);
    const W = try std.fmt.parseInt(usize, it.next().?, 10);
    const n = H * W;

    const grid = try alloc.alloc(u8, n);
    defer alloc.free(grid);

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

    const dist = try alloc.alloc(i32, n);
    defer alloc.free(dist);
    const cnt = try alloc.alloc(u32, n);
    defer alloc.free(cnt);
    const queue = try alloc.alloc(u32, n);
    defer alloc.free(queue);

    @memset(dist, -1);
    @memset(cnt, 0);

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
            var vr: usize = ur;
            var vc: usize = uc;
            var ok = true;
            switch (k) {
                0 => {
                    if (ur == 0) ok = false else vr = ur - 1;
                },
                1 => {
                    if (ur + 1 >= H) ok = false else vr = ur + 1;
                },
                2 => {
                    if (uc == 0) ok = false else vc = uc - 1;
                },
                else => {
                    if (uc + 1 >= W) ok = false else vc = uc + 1;
                },
            }
            if (!ok) continue;
            const v = vr * W + vc;
            if (grid[v] == '#') continue;
            if (dist[v] == -1) {
                dist[v] = du + 1;
                cnt[v] = cu;
                queue[tail] = @intCast(v);
                tail += 1;
            } else if (dist[v] == du + 1) {
                cnt[v] = @intCast((@as(u64, cnt[v]) + @as(u64, cu)) % MOD);
            }
        }
    }

    const out = if (dist[e_idx] == -1)
        try std.fmt.allocPrint(alloc, "-1 0\n", .{})
    else
        try std.fmt.allocPrint(alloc, "{d} {d}\n", .{ dist[e_idx], cnt[e_idx] });
    defer alloc.free(out);

    try std.fs.File.stdout().writeAll(out);
}
```