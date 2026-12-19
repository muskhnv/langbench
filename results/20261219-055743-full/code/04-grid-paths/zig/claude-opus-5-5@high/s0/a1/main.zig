const std = @import("std");

const MOD: u32 = 1_000_000_007;

fn writeAll(data: []const u8) void {
    var off: usize = 0;
    while (off < data.len) {
        const rc = std.os.linux.write(1, data.ptr + off, data.len - off);
        const s: isize = @bitCast(rc);
        if (s <= 0) break;
        off += @intCast(s);
    }
}

pub fn main() void {
    const alloc = std.heap.page_allocator;
    const cap: usize = 8 * 1024 * 1024;
    const buf = alloc.alloc(u8, cap) catch return;
    var n: usize = 0;
    while (n < cap) {
        const rc = std.os.linux.read(0, buf.ptr + n, cap - n);
        const s: isize = @bitCast(rc);
        if (s <= 0) break;
        n += @intCast(s);
    }
    const data = buf[0..n];
    var pos: usize = 0;

    // parse ints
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

    const grid = alloc.alloc(u8, N) catch return;
    var start: usize = 0;
    var end: usize = 0;
    for (0..H) |r| {
        while (pos < data.len and (data[pos] == ' ' or data[pos] == '\n' or data[pos] == '\r' or data[pos] == '\t')) pos += 1;
        for (0..W) |c| {
            var ch: u8 = '#';
            if (pos < data.len) {
                ch = data[pos];
                pos += 1;
            }
            const idx = r * W + c;
            grid[idx] = ch;
            if (ch == 'S') start = idx;
            if (ch == 'E') end = idx;
        }
    }

    const dist = alloc.alloc(i32, N) catch return;
    const cnt = alloc.alloc(u32, N) catch return;
    const queue = alloc.alloc(u32, N) catch return;
    @memset(dist, -1);
    @memset(cnt, 0);

    dist[start] = 0;
    cnt[start] = 1;
    var head: usize = 0;
    var tail: usize = 0;
    queue[tail] = @intCast(start);
    tail += 1;

    while (head < tail) {
        const u: usize = queue[head];
        head += 1;
        const r = u / W;
        const c = u % W;
        const du = dist[u];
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
            if (grid[v] == '#') continue;
            if (dist[v] == -1) {
                dist[v] = du + 1;
                cnt[v] = cnt[u];
                queue[tail] = @intCast(v);
                tail += 1;
            } else if (dist[v] == du + 1) {
                cnt[v] = @intCast((@as(u64, cnt[v]) + cnt[u]) % MOD);
            }
        }
    }

    var out: [64]u8 = undefined;
    var s: []u8 = undefined;
    if (dist[end] == -1) {
        s = std.fmt.bufPrint(&out, "-1 0\n", .{}) catch return;
    } else {
        s = std.fmt.bufPrint(&out, "{d} {d}\n", .{ dist[end], cnt[end] }) catch return;
    }
    writeAll(s);
}
