```zig
const std = @import("std");

const BASE: u64 = 1_000_000_000;

var in_buf: [1 << 20]u8 = undefined;

fn parseLimbs(alloc: std.mem.Allocator, s: []const u8) ![]u64 {
    const n = s.len;
    const cnt = (n + 8) / 9;
    const limbs = try alloc.alloc(u64, cnt);
    for (0..cnt) |k| {
        const end = n - 9 * k;
        const start = if (end >= 9) end - 9 else 0;
        var v: u64 = 0;
        for (s[start..end]) |c| {
            v = v * 10 + (c - '0');
        }
        limbs[k] = v;
    }
    return limbs;
}

pub fn main() !void {
    const alloc = std.heap.page_allocator;

    var total: usize = 0;
    while (total < in_buf.len) {
        const n = std.posix.read(std.posix.STDIN_FILENO, in_buf[total..]) catch break;
        if (n == 0) break;
        total += n;
    }

    var it = std.mem.tokenizeAny(u8, in_buf[0..total], " \r\n\t");
    const t1 = it.next() orelse "0";
    const t2 = it.next() orelse "0";

    var a_neg = false;
    var b_neg = false;
    var a_digits = t1;
    var b_digits = t2;
    if (a_digits.len > 0 and a_digits[0] == '-') {
        a_neg = true;
        a_digits = a_digits[1..];
    }
    if (b_digits.len > 0 and b_digits[0] == '-') {
        b_neg = true;
        b_digits = b_digits[1..];
    }

    const a = try parseLimbs(alloc, a_digits);
    defer alloc.free(a);
    const b = try parseLimbs(alloc, b_digits);
    defer alloc.free(b);

    const res = try alloc.alloc(u64, a.len + b.len);
    defer alloc.free(res);
    @memset(res, 0);

    for (a, 0..) |ai, i| {
        if (ai == 0) continue;
        var carry: u64 = 0;
        for (b, 0..) |bj, j| {
            const cur = res[i + j] + ai * bj + carry;
            res[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        // position i + b.len is untouched so far
        var k = i + b.len;
        while (carry > 0) : (k += 1) {
            const cur = res[k] + carry;
            res[k] = cur % BASE;
            carry = cur / BASE;
        }
    }

    var len: usize = res.len;
    while (len > 0 and res[len - 1] == 0) len -= 1;

    const stdout = std.fs.File.stdout();

    if (len == 0) {
        try stdout.writeAll("0\n");
        return;
    }

    const neg = (a_neg != b_neg);
    const out = try alloc.alloc(u8, 2 + len * 9);
    defer alloc.free(out);

    var p: usize = 0;
    if (neg) {
        out[p] = '-';
        p += 1;
    }
    const top = res[len - 1];
    const top_str = try std.fmt.bufPrint(out[p..], "{d}", .{top});
    p += top_str.len;

    var i: usize = len - 1;
    while (i > 0) {
        i -= 1;
        var v = res[i];
        var j: usize = 0;
        while (j < 9) : (j += 1) {
            out[p + 8 - j] = @as(u8, @intCast(v % 10)) + '0';
            v /= 10;
        }
        p += 9;
    }
    out[p] = '\n';
    p += 1;

    try stdout.writeAll(out[0..p]);
}
```