This uses schoolbook multiplication on base-10⁹ limbs. At 20 000 digits that is about 5 million limb multiplications, well within limits. Each inner step reduces the accumulator immediately, so the `u64` arithmetic never overflows. I/O uses the raw Linux syscalls to avoid depending on the std I/O API, which changed across recent Zig releases.

```zig
const std = @import("std");

const BASE: u64 = 1_000_000_000;
const MAXL = 4000;

fn parseNum(s: []const u8, limbs: []u64) struct { n: usize, neg: bool } {
    var digits = s;
    var neg = false;
    if (digits.len > 0 and digits[0] == '-') {
        neg = true;
        digits = s[1..];
    }
    var n: usize = 0;
    var end = digits.len;
    while (end > 0) {
        const start = if (end >= 9) end - 9 else 0;
        var v: u64 = 0;
        for (digits[start..end]) |c| {
            v = v * 10 + @as(u64, c - '0');
        }
        limbs[n] = v;
        n += 1;
        end = start;
    }
    while (n > 0 and limbs[n - 1] == 0) n -= 1;
    return .{ .n = n, .neg = neg };
}

fn digitCount(v: u64) usize {
    var x = v;
    var c: usize = 1;
    while (x >= 10) {
        x /= 10;
        c += 1;
    }
    return c;
}

fn writePadded(buf: []u8, pos: *usize, v: u64, width: usize) void {
    var d: usize = width;
    var x = v;
    while (d > 0) {
        d -= 1;
        buf[pos.* + d] = @as(u8, @intCast('0' + x % 10));
        x /= 10;
    }
    pos.* += width;
}

pub fn main() void {
    var in_buf: [1 << 17]u8 = undefined;
    var total: usize = 0;
    while (total < in_buf.len) {
        const r = std.os.linux.read(0, in_buf[total..].ptr, in_buf.len - total);
        const s: isize = @bitCast(r);
        if (s <= 0) break;
        total += @as(usize, @intCast(s));
    }
    const input = in_buf[0..total];

    // Tokenize: find two whitespace-separated tokens
    var tokens: [2][]const u8 = undefined;
    var tcount: usize = 0;
    var i: usize = 0;
    while (i < input.len and tcount < 2) {
        while (i < input.len and (input[i] == ' ' or input[i] == '\n' or input[i] == '\r' or input[i] == '\t')) i += 1;
        if (i >= input.len) break;
        const st = i;
        while (i < input.len and !(input[i] == ' ' or input[i] == '\n' or input[i] == '\r' or input[i] == '\t')) i += 1;
        tokens[tcount] = input[st..i];
        tcount += 1;
    }

    var la: [MAXL]u64 = undefined;
    var lb: [MAXL]u64 = undefined;
    const pa = parseNum(tokens[0], &la);
    const pb = parseNum(tokens[1], &lb);
    const na = pa.n;
    const nb = pb.n;

    var res: [2 * MAXL]u64 = undefined;
    var rn: usize = 0;
    if (na > 0 and nb > 0) {
        const tot = na + nb;
        for (res[0..tot]) |*x| x.* = 0;
        for (0..na) |ii| {
            var carry: u64 = 0;
            const ai = la[ii];
            for (0..nb) |jj| {
                const cur = res[ii + jj] + ai * lb[jj] + carry;
                res[ii + jj] = cur % BASE;
                carry = cur / BASE;
            }
            res[ii + nb] = carry;
        }
        rn = tot;
        while (rn > 0 and res[rn - 1] == 0) rn -= 1;
    }

    var out: [1 << 17]u8 = undefined;
    var pos: usize = 0;
    if (rn == 0) {
        out[0] = '0';
        pos = 1;
    } else {
        if (pa.neg != pb.neg) {
            out[pos] = '-';
            pos += 1;
        }
        const top = res[rn - 1];
        writePadded(&out, &pos, top, digitCount(top));
        var k: usize = rn - 1;
        while (k > 0) {
            k -= 1;
            writePadded(&out, &pos, res[k], 9);
        }
    }
    out[pos] = '\n';
    pos += 1;

    var written: usize = 0;
    while (written < pos) {
        const w = std.os.linux.write(1, out[written..].ptr, pos - written);
        const s: isize = @bitCast(w);
        if (s <= 0) break;
        written += @as(usize, @intCast(s));
    }
}
```