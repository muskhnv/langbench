The program reads both numbers, multiplies them in base 10⁹ with schoolbook multiplication, and prints the result.

- **Size:** 20 000 digits is about 2 223 limbs per number. That makes roughly 5 million limb multiplications, which runs comfortably fast.
- **No overflow:** the carry is propagated within each row. Each intermediate value is then at most about 10¹⁸ + 2·10⁹, which fits in a `u64`.
- **I/O:** it uses raw Linux `read`/`write` syscalls rather than the standard-library reader and writer, because that API has changed across recent Zig versions. This means it assumes a Linux target.
- **Sign:** the product is negative only when exactly one input has a `-` and the result is not zero, so `-0` is never printed.

```zig
const std = @import("std");
const linux = std.os.linux;

var inbuf: [200000]u8 = undefined;
var a: [4000]u64 = undefined;
var b: [4000]u64 = undefined;
var res: [8000]u64 = undefined;
var outbuf: [100000]u8 = undefined;

const BASE: u64 = 1000000000;

fn parseDigits(s: []const u8, limbs: []u64) usize {
    var cnt: usize = 0;
    var end: usize = s.len;
    while (end > 0) {
        const start: usize = if (end >= 9) end - 9 else 0;
        var v: u64 = 0;
        var k: usize = start;
        while (k < end) : (k += 1) {
            v = v * 10 + @as(u64, s[k] - '0');
        }
        limbs[cnt] = v;
        cnt += 1;
        end = start;
    }
    return cnt;
}

pub fn main() void {
    var n: usize = 0;
    while (n < inbuf.len) {
        const r = linux.read(0, inbuf[n..].ptr, inbuf.len - n);
        if (r == 0 or r > inbuf.len) break;
        n += r;
    }
    const data = inbuf[0..n];
    var pos: usize = 0;
    var neg: [2]bool = .{ false, false };
    var lens: [2]usize = .{ 0, 0 };
    var t: usize = 0;
    while (t < 2) : (t += 1) {
        while (pos < data.len and data[pos] <= ' ') pos += 1;
        if (pos < data.len and data[pos] == '-') {
            neg[t] = true;
            pos += 1;
        } else if (pos < data.len and data[pos] == '+') {
            pos += 1;
        }
        const st = pos;
        while (pos < data.len and data[pos] >= '0' and data[pos] <= '9') pos += 1;
        const s = data[st..pos];
        if (t == 0) {
            lens[0] = parseDigits(s, a[0..]);
        } else {
            lens[1] = parseDigits(s, b[0..]);
        }
    }
    const na = lens[0];
    const nb = lens[1];
    const total = na + nb;
    var i: usize = 0;
    while (i < total + 1) : (i += 1) res[i] = 0;
    i = 0;
    while (i < na) : (i += 1) {
        var carry: u64 = 0;
        const ai = a[i];
        var j: usize = 0;
        while (j < nb) : (j += 1) {
            const cur = res[i + j] + ai * b[j] + carry;
            res[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        res[i + nb] = carry;
    }
    var top: usize = total;
    while (top > 0 and res[top - 1] == 0) top -= 1;
    var o: usize = 0;
    if (top == 0) {
        outbuf[0] = '0';
        o = 1;
    } else {
        if (neg[0] != neg[1]) {
            outbuf[o] = '-';
            o += 1;
        }
        // first limb unpadded
        var tmp: [10]u8 = undefined;
        var v = res[top - 1];
        var tl: usize = 0;
        while (v > 0) {
            tmp[tl] = @intCast('0' + v % 10);
            v /= 10;
            tl += 1;
        }
        while (tl > 0) {
            tl -= 1;
            outbuf[o] = tmp[tl];
            o += 1;
        }
        var k: usize = top - 1;
        while (k > 0) {
            k -= 1;
            var w = res[k];
            var d: usize = 9;
            while (d > 0) {
                d -= 1;
                outbuf[o + d] = @intCast('0' + w % 10);
                w /= 10;
            }
            o += 9;
        }
    }
    outbuf[o] = '\n';
    o += 1;
    var wpos: usize = 0;
    while (wpos < o) {
        const r = linux.write(1, outbuf[wpos..].ptr, o - wpos);
        if (r == 0 or r > o) break;
        wpos += r;
    }
}
```