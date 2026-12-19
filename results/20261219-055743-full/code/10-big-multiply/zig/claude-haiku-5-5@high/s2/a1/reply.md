This program reads both numbers, splits each into base-10⁹ limbs, and multiplies them with schoolbook multiplication. At 20 000 digits that is roughly 5 million limb operations, which is fast. Each product term is carried immediately so the `u64` accumulator never overflows. The sign is negative only when the operands' signs differ and the product is nonzero. I haven't compiled this; it relies on `std.posix.read` and `std.posix.write`, which I believe exist in Zig 0.17.1.

```zig
const std = @import("std");

const BASE: u64 = 1_000_000_000;
var inbuf: [1 << 17]u8 = undefined;
var outbuf: [1 << 17]u8 = undefined;
var limA: [4000]u64 = undefined;
var limB: [4000]u64 = undefined;
var res: [8200]u64 = undefined;

fn parse(s: []const u8, out: []u64) usize {
    var n: usize = 0;
    var end: usize = s.len;
    while (end > 0) {
        const start = if (end >= 9) end - 9 else 0;
        var v: u64 = 0;
        for (s[start..end]) |c| {
            v = v * 10 + (c - '0');
        }
        out[n] = v;
        n += 1;
        end = start;
    }
    return n;
}

pub fn main() !void {
    var len: usize = 0;
    while (true) {
        if (len >= inbuf.len) break;
        const n = try std.posix.read(0, inbuf[len..]);
        if (n == 0) break;
        len += n;
    }

    var it = std.mem.tokenizeAny(u8, inbuf[0..len], " \t\r\n");
    const ta = it.next() orelse return;
    const tb = it.next() orelse return;

    const negA = ta[0] == '-';
    const negB = tb[0] == '-';
    const da = if (negA) ta[1..] else ta;
    const db = if (negB) tb[1..] else tb;

    const na = parse(da, &limA);
    const nb = parse(db, &limB);

    const total = na + nb;
    for (0..total) |i| res[i] = 0;

    for (0..na) |i| {
        var carry: u64 = 0;
        const ai = limA[i];
        for (0..nb) |j| {
            const cur = res[i + j] + ai * limB[j] + carry;
            res[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        res[i + nb] = carry;
    }

    // find top nonzero limb
    var top: usize = total;
    while (top > 1 and res[top - 1] == 0) {
        top -= 1;
    }
    if (top == 0) top = 1;

    var pos: usize = 0;
    const isZero = (top == 1 and res[0] == 0);
    if ((negA != negB) and !isZero) {
        outbuf[pos] = '-';
        pos += 1;
    }

    {
        const s = try std.fmt.bufPrint(outbuf[pos..], "{d}", .{res[top - 1]});
        pos += s.len;
    }
    var idx: usize = top - 1;
    while (idx > 0) {
        idx -= 1;
        const s = try std.fmt.bufPrint(outbuf[pos..], "{d:0>9}", .{res[idx]});
        pos += s.len;
    }
    outbuf[pos] = '\n';
    pos += 1;

    var off: usize = 0;
    while (off < pos) {
        off += try std.posix.write(1, outbuf[off..pos]);
    }
}
```