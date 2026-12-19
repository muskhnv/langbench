const std = @import("std");

const BASE: u64 = 1_000_000_000; // 9 decimal digits per limb

/// Decimal digit string (no sign) -> little-endian base-10^9 limbs.
fn toLimbs(gpa: std.mem.Allocator, digits: []const u8) ![]u64 {
    const len = (digits.len + 8) / 9;
    const limbs = try gpa.alloc(u64, len);
    var end = digits.len;
    for (limbs) |*l| {
        const begin = if (end >= 9) end - 9 else 0;
        var v: u64 = 0;
        for (digits[begin..end]) |ch| v = v * 10 + (ch - '0');
        l.* = v;
        end = begin;
    }
    return limbs;
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.gpa;

    var in_buf: [64 * 1024]u8 = undefined;
    var stdin = std.Io.File.stdin().reader(io, &in_buf);
    const data = try stdin.interface.allocRemaining(gpa, .unlimited);
    defer gpa.free(data);

    var it = std.mem.tokenizeAny(u8, data, " \t\r\n");
    var sa = it.next().?;
    var sb = it.next().?;
    var neg = false;
    if (sa[0] == '-') {
        neg = !neg;
        sa = sa[1..];
    }
    if (sb[0] == '-') {
        neg = !neg;
        sb = sb[1..];
    }

    const a = try toLimbs(gpa, sa);
    defer gpa.free(a);
    const b = try toLimbs(gpa, sb);
    defer gpa.free(b);
    const r = try gpa.alloc(u64, a.len + b.len);
    defer gpa.free(r);
    @memset(r, 0);

    // Schoolbook multiplication; each step stays below 10^9 + (10^9-1)^2 + 10^9 < 2^64.
    for (a, 0..) |x, i| {
        var carry: u64 = 0;
        for (b, 0..) |y, j| {
            const t = r[i + j] + x * y + carry;
            r[i + j] = t % BASE;
            carry = t / BASE;
        }
        var k = i + b.len;
        while (carry != 0) : (k += 1) {
            const t = r[k] + carry;
            r[k] = t % BASE;
            carry = t / BASE;
        }
    }

    var top = r.len;
    while (top > 1 and r[top - 1] == 0) top -= 1;

    var out_buf: [64 * 1024]u8 = undefined;
    var stdout = std.Io.File.stdout().writer(io, &out_buf);
    const w = &stdout.interface;
    if (neg and !(top == 1 and r[0] == 0)) try w.writeByte('-');
    try w.print("{d}", .{r[top - 1]});
    var k = top - 1;
    while (k > 0) {
        k -= 1;
        try w.print("{d:0>9}", .{r[k]});
    }
    try w.writeByte('\n');
    try w.flush();
}
