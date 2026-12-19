```zig
const std = @import("std");

const BASE: u64 = 1_000_000_000;

const Parsed = struct {
    neg: bool,
    limbs: []u64, // little endian, base 1e9
};

fn parseBig(gpa: std.mem.Allocator, s: []const u8) !Parsed {
    var negative = false;
    var digits = s;
    if (digits.len > 0 and digits[0] == '-') {
        negative = true;
        digits = digits[1..];
    }
    if (digits.len == 0) digits = "0";
    const n = (digits.len + 8) / 9;
    const limbs = try gpa.alloc(u64, n);
    var i: usize = 0;
    while (i < n) : (i += 1) {
        const end = digits.len - i * 9;
        const start = if (end >= 9) end - 9 else 0;
        limbs[i] = try std.fmt.parseInt(u64, digits[start..end], 10);
    }
    return .{ .neg = negative, .limbs = limbs };
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.arena.allocator();

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(gpa, .unlimited);

    var it = std.mem.tokenizeAny(u8, input, " \t\r\n");
    const s1 = it.next() orelse "0";
    const s2 = it.next() orelse "0";

    const a = try parseBig(gpa, s1);
    const b = try parseBig(gpa, s2);
    const na = a.limbs.len;
    const nb = b.limbs.len;

    const res = try gpa.alloc(u64, na + nb);
    @memset(res, 0);

    for (0..na) |i| {
        var carry: u64 = 0;
        const ai = a.limbs[i];
        for (0..nb) |j| {
            const cur = res[i + j] + ai * b.limbs[j] + carry;
            res[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        // res[i + nb] is zero at this point
        res[i + nb] = carry;
    }

    var len = na + nb;
    while (len > 1 and res[len - 1] == 0) len -= 1;
    const is_zero = (len == 1 and res[0] == 0);
    const negative = (a.neg != b.neg) and !is_zero;

    const buf = try gpa.alloc(u8, len * 9 + 2);
    var pos: usize = 0;
    if (negative) {
        buf[pos] = '-';
        pos += 1;
    }
    const top = res[len - 1];
    const top_str = try std.fmt.bufPrint(buf[pos..], "{d}", .{top});
    pos += top_str.len;
    var k: usize = len - 1;
    while (k > 0) {
        k -= 1;
        _ = try std.fmt.bufPrint(buf[pos .. pos + 9], "{d:0>9}", .{res[k]});
        pos += 9;
    }
    buf[pos] = '\n';
    pos += 1;

    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    try fw.interface.writeAll(buf[0..pos]);
    try fw.interface.flush();
}
```