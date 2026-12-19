This multiplies in base 10^9 limbs with schoolbook multiplication. Each limb product plus accumulated values stays within `u64`, and at 20 000 digits (about 2 223 limbs) the work is roughly 5 million operations.

```zig
const std = @import("std");

const BASE: u64 = 1_000_000_000;

fn toLimbs(gpa: std.mem.Allocator, s: []const u8) ![]u64 {
    const n = s.len;
    const num = (n + 8) / 9;
    const limbs = try gpa.alloc(u64, num);
    for (0..num) |i| {
        const end = n - 9 * i;
        const start = if (end >= 9) end - 9 else 0;
        var v: u64 = 0;
        for (s[start..end]) |c| {
            v = v * 10 + (c - '0');
        }
        limbs[i] = v;
    }
    return limbs;
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.arena.allocator();

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(gpa, .unlimited);

    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    const out = &fw.interface;

    var it = std.mem.tokenizeAny(u8, input, " \t\r\n");
    const t1 = it.next() orelse "0";
    const t2 = it.next() orelse "0";

    var neg1 = false;
    var s1 = t1;
    if (s1.len > 0 and s1[0] == '-') {
        neg1 = true;
        s1 = s1[1..];
    }
    var neg2 = false;
    var s2 = t2;
    if (s2.len > 0 and s2[0] == '-') {
        neg2 = true;
        s2 = s2[1..];
    }

    const a = try toLimbs(gpa, s1);
    const b = try toLimbs(gpa, s2);

    const res = try gpa.alloc(u64, a.len + b.len);
    @memset(res, 0);

    for (a, 0..) |ai, i| {
        if (ai == 0) continue;
        var carry: u64 = 0;
        for (b, 0..) |bj, j| {
            const cur = res[i + j] + ai * bj + carry;
            res[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        var k = i + b.len;
        while (carry > 0) : (k += 1) {
            const cur = res[k] + carry;
            res[k] = cur % BASE;
            carry = cur / BASE;
        }
    }

    var top = res.len;
    while (top > 1 and res[top - 1] == 0) : (top -= 1) {}

    const is_zero = (top == 1 and res[0] == 0);
    const neg = (neg1 != neg2) and !is_zero;

    if (neg) try out.writeAll("-");
    try out.print("{d}", .{res[top - 1]});
    var i: usize = top - 1;
    while (i > 0) {
        i -= 1;
        try out.print("{d:0>9}", .{res[i]});
    }
    try out.writeAll("\n");
    try out.flush();
}
```