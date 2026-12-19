This is a BFS from `S` that also counts shortest paths. Each cell's count is the sum of the counts of its predecessors one step closer to `S`, taken modulo 1 000 000 007. Input is read in one go from stdin and output is written with a single `posix.write`. I have not compiled or run it.

```zig
const std = @import("std");

var inbuf: [1 << 23]u8 = undefined;

fn nextTok(data: []const u8, pos: *usize) []const u8 {
    while (pos.* < data.len and std.ascii.isWhitespace(data[pos.*])) pos.* += 1;
    const start = pos.*;
    while (pos.* < data.len and !std.ascii.isWhitespace(data[pos.*])) pos.* += 1;
    return data[start..pos.*];
}

pub fn main() !void {
    var len: usize = 0;
    while (len < inbuf.len) {
        const n = try std.posix.read(0, inbuf[len..]);
        if (n == 0) break;
        len += n;
    }
    const data = inbuf[0..len];
    var pos: usize = 0;

    const H = try std.fmt.parseInt(usize, nextTok(data, &pos), 10);
    const W = try std.fmt.parseInt(usize, nextTok(data, &pos), 10);
    const N = H * W;

    const alloc = std.heap.page_allocator;
    const grid = try alloc.alloc(u8, N);
    defer alloc.free(grid);
    const dist = try alloc.alloc(i32, N);
    defer alloc.free(dist);
    const cnt = try alloc.alloc(u32, N);
    defer alloc.free(cnt);
    const queue = try alloc.alloc(u32, N);
    defer alloc.free(queue);

    var s_idx: usize = 0;
    var e_idx: usize = 0;
    for (0..H) |r| {
        const tok = nextTok(data, &pos);
        for (0..W) |c| {
            const ch: u8 = if (c < tok.len) tok[c] else '#';
            grid[r * W + c] = ch;
            if (ch == 'S') s_idx = r * W + c;
            if (ch == 'E') e_idx = r * W + c;
        }
    }

    @memset(dist, -1);
    @memset(cnt, 0);

    const MOD: u64 = 1_000_000_007;
    var head: usize = 0;
    var tail: usize = 0;
    dist[s_idx] = 0;
    cnt[s_idx] = 1;
    queue[tail] = @intCast(s_idx);
    tail += 1;

    while (head < tail) {
        const u = queue[head];
        head += 1;
        const r = u / W;
        const c = u % W;
        const du = dist[u];
        const cu = cnt[u];

        var nb: [4]usize = undefined;
        var nc: usize = 0;
        if (r > 0) {
            nb[nc] = u - W;
            nc += 1;
        }
        if (r + 1 < H) {
            nb[nc] = u + W;
            nc += 1;
        }
        if (c > 0) {
            nb[nc] = u - 1;
            nc += 1;
        }
        if (c + 1 < W) {
            nb[nc] = u + 1;
            nc += 1;
        }
        for (nb[0..nc]) |v| {
            if (grid[v] == '#') continue;
            if (dist[v] == -1) {
                dist[v] = du + 1;
                cnt[v] = cu;
                queue[tail] = @intCast(v);
                tail += 1;
            } else if (dist[v] == du + 1) {
                const sum = (@as(u64, cnt[v]) + @as(u64, cu)) % MOD;
                cnt[v] = @intCast(sum);
            }
        }
    }

    var out_buf: [64]u8 = undefined;
    const out = if (dist[e_idx] < 0)
        try std.fmt.bufPrint(&out_buf, "-1 0\n", .{})
    else
        try std.fmt.bufPrint(&out_buf, "{d} {d}\n", .{ dist[e_idx], cnt[e_idx] });
    _ = try std.posix.write(1, out);
}
```