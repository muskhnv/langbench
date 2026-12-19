```zig
const std = @import("std");

const MOD: u64 = 1_000_000_007;

var input_buf: [1 << 23]u8 = undefined;

fn readAllStdin() ![]u8 {
    var len: usize = 0;
    while (len < input_buf.len) {
        const n = try std.posix.read(std.posix.STDIN_FILENO, input_buf[len..]);
        if (n == 0) break;
        len += n;
    }
    return input_buf[0..len];
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;
    const data = try readAllStdin();

    var it = std.mem.tokenizeAny(u8, data, " \r\n\t");
    const H = try std.fmt.parseInt(usize, it.next().?, 10);
    const W = try std.fmt.parseInt(usize, it.next().?, 10);

    const n = H * W;
    const grid = try gpa.alloc(u8, n);
    defer gpa.free(grid);

    var r: usize = 0;
    while (r < H) : (r += 1) {
        const row = it.next().?;
        @memcpy(grid[r * W .. (r + 1) * W], row[0..W]);
    }

    var s_idx: usize = 0;
    var e_idx: usize = 0;
    for (grid, 0..) |ch, i| {
        if (ch == 'S') s_idx = i;
        if (ch == 'E') e_idx = i;
    }

    const dist = try gpa.alloc(i32, n);
    defer gpa.free(dist);
    @memset(dist, -1);

    const cnt = try gpa.alloc(u64, n);
    defer gpa.free(cnt);
    @memset(cnt, 0);

    const queue = try gpa.alloc(u32, n);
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

        // Up, down, left, right neighbors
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
            if (dist[v] < 0) {
                dist[v] = du + 1;
                cnt[v] = cu;
                queue[tail] = @intCast(v);
                tail += 1;
            } else if (dist[v] == du + 1) {
                cnt[v] = (cnt[v] + cu) % MOD;
            }
        }
    }

    var buf: [64]u8 = undefined;
    var s: []const u8 = undefined;
    if (dist[e_idx] < 0) {
        s = try std.fmt.bufPrint(&buf, "-1 0\n", .{});
    } else {
        s = try std.fmt.bufPrint(&buf, "{d} {d}\n", .{ dist[e_idx], cnt[e_idx] % MOD });
    }
    try std.fs.File.stdout().writeAll(s);
}
```