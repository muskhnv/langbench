## Approach

This is a BFS over the grid with path counting.

- **Distances:** BFS from `S` over free cells (anything except `#`), with unit-weight moves in four directions. This gives `dist[v]`, the shortest distance from `S`.
- **Counting:** When BFS examines an edge `u → v` with `dist[v] == dist[u] + 1`, it adds `cnt[u]` into `cnt[v]` modulo 1 000 000 007. A cell is popped only after every predecessor at distance one less has been popped, so each `cnt[u]` is final when it is used.
- **Output:** If `E` was never reached, print `-1 0`. Otherwise print `dist[E]` and `cnt[E]`.

**I/O:** Input is read with a raw `read` syscall into a 4 MB static buffer, since the input is at most about 1 MB. Output uses a raw `write` syscall. Both assume Linux, which matches the stated toolchain setup. Grid rows are parsed as whitespace-separated tokens, which is safe because the grid characters contain no spaces.

**Complexity:** O(H·W) time and memory, about 10⁶ cells.

```zig
const std = @import("std");

const MOD: u64 = 1_000_000_007;

var inbuf: [4 * 1024 * 1024]u8 = undefined;

fn readAll() []const u8 {
    var n: usize = 0;
    while (n < inbuf.len) {
        const rc = std.os.linux.read(0, inbuf[n..].ptr, inbuf.len - n);
        const signed: isize = @bitCast(rc);
        if (signed <= 0) break;
        n += @intCast(signed);
    }
    return inbuf[0..n];
}

const Parser = struct {
    data: []const u8,
    pos: usize = 0,

    fn skipWs(self: *Parser) void {
        while (self.pos < self.data.len and std.ascii.isWhitespace(self.data[self.pos])) : (self.pos += 1) {}
    }

    fn token(self: *Parser) []const u8 {
        self.skipWs();
        const start = self.pos;
        while (self.pos < self.data.len and !std.ascii.isWhitespace(self.data[self.pos])) : (self.pos += 1) {}
        return self.data[start..self.pos];
    }
};

fn writeOut(s: []const u8) void {
    var off: usize = 0;
    while (off < s.len) {
        const rc = std.os.linux.write(1, s[off..].ptr, s.len - off);
        const signed: isize = @bitCast(rc);
        if (signed <= 0) break;
        off += @intCast(signed);
    }
}

pub fn main() !void {
    const data = readAll();
    var p = Parser{ .data = data };

    const H = try std.fmt.parseInt(usize, p.token(), 10);
    const W = try std.fmt.parseInt(usize, p.token(), 10);
    const total = H * W;

    const alloc = std.heap.page_allocator;
    const grid = try alloc.alloc(u8, total);
    defer alloc.free(grid);

    var s_idx: usize = 0;
    var e_idx: usize = 0;
    var r: usize = 0;
    while (r < H) : (r += 1) {
        const row = p.token();
        var c: usize = 0;
        while (c < W) : (c += 1) {
            const ch: u8 = if (c < row.len) row[c] else '#';
            grid[r * W + c] = ch;
            if (ch == 'S') s_idx = r * W + c;
            if (ch == 'E') e_idx = r * W + c;
        }
    }

    const dist = try alloc.alloc(i32, total);
    defer alloc.free(dist);
    const cnt = try alloc.alloc(u64, total);
    defer alloc.free(cnt);
    const queue = try alloc.alloc(u32, total);
    defer alloc.free(queue);

    @memset(dist, -1);
    @memset(cnt, 0);

    dist[s_idx] = 0;
    cnt[s_idx] = 1;
    var head: usize = 0;
    var tail: usize = 0;
    queue[tail] = @intCast(s_idx);
    tail += 1;

    while (head < tail) {
        const u = queue[head];
        head += 1;
        const ur = u / W;
        const uc = u % W;
        const nd = dist[u] + 1;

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
                dist[v] = nd;
                queue[tail] = @intCast(v);
                tail += 1;
            }
            if (dist[v] == nd) {
                cnt[v] = (cnt[v] + cnt[u]) % MOD;
            }
        }
    }

    var buf: [64]u8 = undefined;
    const out = if (dist[e_idx] == -1)
        try std.fmt.bufPrint(&buf, "-1 0\n", .{})
    else
        try std.fmt.bufPrint(&buf, "{d} {d}\n", .{ dist[e_idx], cnt[e_idx] });
    writeOut(out);
}
```