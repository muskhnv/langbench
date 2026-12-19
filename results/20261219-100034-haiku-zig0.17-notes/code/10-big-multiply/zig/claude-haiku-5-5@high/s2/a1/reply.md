The approach is schoolbook multiplication on base-10⁹ limbs. Each limb pair product fits in `u64`, and the per-row carry keeps every intermediate value below 10¹⁸. For 20 000 digits this is about 2 200 × 2 200 ≈ 5 × 10⁶ multiply-adds. The sign is the XOR of the two input signs, and a zero result is printed without a minus.

```zig
const std = @import("std");

fn toLimbs(gpa: std.mem.Allocator, s: []const u8) ![]u64 {
    const n: usize = s.len;
    const cnt: usize = (n + 8) / 9;
    const limbs = try gpa.alloc(u64, cnt);
    for (0..cnt) |k| {
        const hi: usize = n - 9 * k;
        const lo: usize = if (hi >= 9) hi - 9 else 0;
        var v: u64 = 0;
        for (s[lo..hi]) |c| {
            v = v * 10 + (c - '0');
        }
        limbs[k] = v;
    }
    return limbs;
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.arena.allocator();

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(gpa, .unlimited);

    var it = std.mem.tokenizeAny(u8, input, " \r\n\t");
    const sa: []const u8 = it.next() orelse "0";
    const sb: []const u8 = it.next() orelse "0";

    const neg_a = sa.len > 0 and sa[0] == '-';
    const neg_b = sb.len > 0 and sb[0] == '-';
    const da: []const u8 = if (neg_a) sa[1..] else sa;
    const db: []const u8 = if (neg_b) sb[1..] else sb;

    const a = try toLimbs(gpa, da);
    const b = try toLimbs(gpa, db);
    const la = a.len;
    const lb = b.len;

    const res = try gpa.alloc(u64, la + lb);
    @memset(res, 0);

    const BASE: u64 = 1_000_000_000;
    for (0..la) |i| {
        var carry: u64 = 0;
        const ai = a[i];
        for (0..lb) |j| {
            const cur: u64 = res[i + j] + ai * b[j] + carry;
            res[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        res[i + lb] = carry;
    }

    var top: usize = res.len;
    while (top > 1 and res[top - 1] == 0) top -= 1;

    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    const out = &fw.interface;

    const is_zero = (top == 1 and res[0] == 0);
    if (!is_zero and (neg_a != neg_b)) {
        try out.writeAll("-");
    }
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