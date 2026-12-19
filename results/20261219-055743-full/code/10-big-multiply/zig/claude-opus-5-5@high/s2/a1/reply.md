The program parses both numbers into base-10⁹ limbs and multiplies them with the schoolbook method. With at most about 2,223 limbs per number, that is roughly 5 million limb multiplications, which runs fast.

- **Overflow:** each step computes `res + a[i]*b[j] + carry`. That is below 10⁹ + 10¹⁸ + 10⁹, which fits safely in a `u64`.
- **Sign:** the product is negative only when the signs differ and the result is non-zero. This prevents printing `-0`.
- **I/O:** input and output use raw Linux `read`/`write` syscalls instead of the higher-level standard-library I/O, whose API has changed across recent Zig releases. The program therefore assumes Linux.

```zig
const std = @import("std");
const linux = std.os.linux;

var inbuf: [200000]u8 = undefined;
var la: [4000]u64 = undefined;
var lb: [4000]u64 = undefined;
var res: [8000]u64 = undefined;
var out: [80000]u8 = undefined;

const BASE: u64 = 1000000000;

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn parse(buf: []const u8, pos: *usize, limbs: []u64, neg: *bool) usize {
    var p = pos.*;
    while (p < buf.len and !isDigit(buf[p]) and buf[p] != '-') : (p += 1) {}
    neg.* = false;
    if (p < buf.len and buf[p] == '-') {
        neg.* = true;
        p += 1;
    }
    const start = p;
    while (p < buf.len and isDigit(buf[p])) : (p += 1) {}
    const end = p;
    pos.* = p;
    var n: usize = 0;
    var idx = end;
    while (idx > start) {
        const lo = if (idx - start >= 9) idx - 9 else start;
        var v: u64 = 0;
        var k = lo;
        while (k < idx) : (k += 1) {
            v = v * 10 + (buf[k] - '0');
        }
        limbs[n] = v;
        n += 1;
        idx = lo;
    }
    if (n == 0) {
        limbs[0] = 0;
        n = 1;
    }
    return n;
}

fn writeAll(data: []const u8) void {
    var off: usize = 0;
    while (off < data.len) {
        const r = linux.write(1, data.ptr + off, data.len - off);
        if (r == 0 or r > data.len) break;
        off += r;
    }
}

pub fn main() void {
    var len: usize = 0;
    while (len < inbuf.len) {
        const r = linux.read(0, @as([*]u8, &inbuf) + len, inbuf.len - len);
        if (r == 0 or r > inbuf.len) break;
        len += r;
    }
    const buf = inbuf[0..len];
    var pos: usize = 0;
    var na_neg: bool = false;
    var nb_neg: bool = false;
    const na = parse(buf, &pos, &la, &na_neg);
    const nb = parse(buf, &pos, &lb, &nb_neg);

    var i: usize = 0;
    while (i < na + nb + 1) : (i += 1) res[i] = 0;

    i = 0;
    while (i < na) : (i += 1) {
        var carry: u64 = 0;
        const ai = la[i];
        var j: usize = 0;
        while (j < nb) : (j += 1) {
            const cur = res[i + j] + ai * lb[j] + carry;
            res[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        res[i + nb] = carry;
    }

    var top: usize = na + nb;
    while (top > 0 and res[top] == 0) : (top -= 1) {}

    var o: usize = 0;
    if (top == 0 and res[0] == 0) {
        out[0] = '0';
        out[1] = '\n';
        writeAll(out[0..2]);
        return;
    }
    if (na_neg != nb_neg) {
        out[o] = '-';
        o += 1;
    }
    // top limb without padding
    {
        var tmp: [20]u8 = undefined;
        var t: usize = 0;
        var v = res[top];
        while (v > 0) {
            tmp[t] = @intCast('0' + v % 10);
            t += 1;
            v /= 10;
        }
        while (t > 0) {
            t -= 1;
            out[o] = tmp[t];
            o += 1;
        }
    }
    var k: usize = top;
    while (k > 0) {
        k -= 1;
        var v = res[k];
        var d: usize = 9;
        while (d > 0) {
            d -= 1;
            out[o + d] = @intCast('0' + v % 10);
            v /= 10;
        }
        o += 9;
    }
    out[o] = '\n';
    o += 1;
    writeAll(out[0..o]);
}
```