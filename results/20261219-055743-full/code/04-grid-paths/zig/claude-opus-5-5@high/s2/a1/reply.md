The program runs a breadth-first search from `S` and counts shortest paths at the same time:

- **Distances:** when a free neighbour is reached for the first time, its distance is the current cell's distance plus one. It is then added to the queue.
- **Path counts:** every time a neighbour is reached with exactly that shortest distance, the current cell's path count is added to the neighbour's count, modulo 1 000 000 007. A cell is processed only after all cells one step closer have been processed, so its count is final when it is processed.
- **Answer:** print the distance and count of `E`, or `-1 0` if `E` was never reached.

The grid has up to 10⁶ cells, so this is linear time and memory.

I/O uses raw Linux system calls (`std.os.linux.read` / `write`) instead of the higher-level `std.io` API, because I couldn't verify the latter's shape in Zig 0.17. As a result the program is Linux-only.

```zig
const std = @import("std");
const linux = std.os.linux;

const MOD: u64 = 1_000_000_007;

fn writeAll(data: []const u8) void {
    var off: usize = 0;
    while (off < data.len) {
        const r = linux.write(1, data.ptr + off, data.len - off);
        const sr: isize = @bitCast(r);
        if (sr <= 0) break;
        off += r;
    }
}

pub fn main() void {
    const alloc = std.heap.page_allocator;
    const cap: usize = 1 << 23;
    const buf = alloc.alloc(u8, cap) catch unreachable;
    var n: usize = 0;
    while (n < cap) {
        const r = linux.read(0, buf.ptr + n, cap - n);
        const sr: isize = @bitCast(r);
        if (sr <= 0) break;
        n += r;
    }
    const data = buf[0..n];
    var pos: usize = 0;

    // parse H W
    var nums: [2]usize = .{ 0, 0 };
    for (0..2) |k| {
        while (pos < data.len and (data[pos] < '0' or data[pos] > '9')) pos += 1;
        var v: usize = 0;
        while (pos < data.len and data[pos] >= '0' and data[pos] <= '9') {
            v = v * 10 + (data[pos] - '0');
            pos += 1;
        }
        nums[k] = v;
    }
    const H = nums[0];
    const W = nums[1];
    const N = H * W;
    const grid = alloc.alloc(u8, N) catch unreachable;
    var s: usize = 0;
    var e: usize = 0;
    for (0..H) |i| {
        while (pos < data.len and (data[pos] == ' ' or data[pos] == '\n' or data[pos] == '\r' or data[pos] == '\t')) pos += 1;
        for (0..W) |j| {
            var c: u8 = '#';
            if (pos < data.len) {
                c = data[pos];
                pos += 1;
            }
            const idx = i * W + j;
            if (c == 'S') s = idx;
            if (c == 'E') e = idx;
            grid[idx] = if (c == '#') 1 else 0;
        }
    }

    const dist = alloc.alloc(i32, N) catch unreachable;
    const cnt = alloc.alloc(u32, N) catch unreachable;
    const q = alloc.alloc(u32, N) catch unreachable;
    @memset(dist, -1);
    @memset(cnt, 0);
    dist[s] = 0;
    cnt[s] = 1;
    var head: usize = 0;
    var tail: usize = 0;
    q[tail] = @intCast(s);
    tail += 1;
    while (head < tail) {
        const u: usize = q[head];
        head += 1;
        const r = u / W;
        const c = u % W;
        const du = dist[u];
        const cu: u64 = cnt[u];
        var nb: [4]usize = undefined;
        var m: usize = 0;
        if (r > 0) {
            nb[m] = u - W;
            m += 1;
        }
        if (r + 1 < H) {
            nb[m] = u + W;
            m += 1;
        }
        if (c > 0) {
            nb[m] = u - 1;
            m += 1;
        }
        if (c + 1 < W) {
            nb[m] = u + 1;
            m += 1;
        }
        for (nb[0..m]) |v| {
            if (grid[v] != 0) continue;
            if (dist[v] == -1) {
                dist[v] = du + 1;
                cnt[v] = @intCast(cu);
                q[tail] = @intCast(v);
                tail += 1;
            } else if (dist[v] == du + 1) {
                cnt[v] = @intCast((@as(u64, cnt[v]) + cu) % MOD);
            }
        }
    }

    var out: [64]u8 = undefined;
    if (dist[e] == -1) {
        writeAll("-1 0\n");
    } else {
        const str = std.fmt.bufPrint(&out, "{d} {d}\n", .{ dist[e], cnt[e] }) catch unreachable;
        writeAll(str);
    }
}
```