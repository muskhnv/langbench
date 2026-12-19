const std = @import("std");
const linux = std.os.linux;

const MOD: u64 = 1_000_000_007;

fn writeAll(s: []const u8) void {
    var off: usize = 0;
    while (off < s.len) {
        const r = linux.write(1, s.ptr + off, s.len - off);
        const sr: isize = @bitCast(r);
        if (sr <= 0) break;
        off += r;
    }
}

pub fn main() void {
    const alloc = std.heap.page_allocator;
    const cap: usize = 8 << 20;
    const buf = alloc.alloc(u8, cap) catch unreachable;
    var len: usize = 0;
    while (len < cap) {
        const r = linux.read(0, buf.ptr + len, cap - len);
        const sr: isize = @bitCast(r);
        if (sr <= 0) break;
        len += r;
    }
    const data = buf[0..len];
    var pos: usize = 0;

    // parse two ints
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
            grid[idx] = c;
            if (c == 'S') s = idx;
            if (c == 'E') e = idx;
        }
    }

    const dist = alloc.alloc(i32, N) catch unreachable;
    const cnt = alloc.alloc(u64, N) catch unreachable;
    const queue = alloc.alloc(u32, N) catch unreachable;
    @memset(dist, -1);
    @memset(cnt, 0);

    var head: usize = 0;
    var tail: usize = 0;
    dist[s] = 0;
    cnt[s] = 1;
    queue[tail] = @intCast(s);
    tail += 1;

    while (head < tail) {
        const u: usize = queue[head];
        head += 1;
        const r = u / W;
        const c = u % W;
        const du = dist[u];
        const cu = cnt[u];
        var nb: [4]usize = undefined;
        var nn: usize = 0;
        if (r > 0) {
            nb[nn] = u - W;
            nn += 1;
        }
        if (r + 1 < H) {
            nb[nn] = u + W;
            nn += 1;
        }
        if (c > 0) {
            nb[nn] = u - 1;
            nn += 1;
        }
        if (c + 1 < W) {
            nb[nn] = u + 1;
            nn += 1;
        }
        for (nb[0..nn]) |v| {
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

    var out: [64]u8 = undefined;
    if (dist[e] == -1) {
        writeAll("-1 0\n");
    } else {
        const str = std.fmt.bufPrint(&out, "{d} {d}\n", .{ dist[e], cnt[e] % MOD }) catch unreachable;
        writeAll(str);
    }
}
