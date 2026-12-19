The program reads both numbers, splits them into base-10^9 limbs and multiplies them with the schoolbook method.

- **Cost:** a 20 000-digit number becomes about 2 223 limbs, so the multiplication is about 5 million limb products. That runs instantly.
- **Overflow:** carries are propagated within each row. The intermediate value `res + a·b + carry` therefore stays below about 10^18 + 2·10^9, which fits in a `u64`.
- **I/O:** it uses raw Linux `read`/`write` syscalls with static buffers. I chose these to avoid the standard-library I/O API, which has changed across recent Zig versions. The program assumes Linux.
- **Not compiled here:** I have not built or run this program against Zig 0.17.1.

```zig
const std = @import("std");
const linux = std.os.linux;

var inbuf: [200000]u8 = undefined;
var A: [3000]u64 = undefined;
var B: [3000]u64 = undefined;
var R: [6200]u64 = undefined;
var out: [60000]u8 = undefined;

const BASE: u64 = 1000000000;

fn parse(tok: []const u8, limbs: []u64, neg: *bool) usize {
    var s = tok;
    neg.* = false;
    if (s.len > 0 and s[0] == '-') {
        neg.* = true;
        s = s[1..];
    }
    var n: usize = 0;
    var end: usize = s.len;
    while (end > 0) {
        const start: usize = if (end >= 9) end - 9 else 0;
        var v: u64 = 0;
        var k = start;
        while (k < end) : (k += 1) {
            v = v * 10 + (s[k] - '0');
        }
        limbs[n] = v;
        n += 1;
        end = start;
    }
    // trim
    while (n > 1 and limbs[n - 1] == 0) n -= 1;
    return n;
}

fn isWs(c: u8) bool {
    return c == ' ' or c == '\n' or c == '\r' or c == '\t';
}

pub fn main() void {
    var total: usize = 0;
    while (total < inbuf.len) {
        const r = linux.read(0, @as([*]u8, @ptrCast(&inbuf[total])), inbuf.len - total);
        if (r == 0 or r > inbuf.len) break;
        total += r;
    }
    const data = inbuf[0..total];
    // tokens
    var toks: [2][]const u8 = undefined;
    var tc: usize = 0;
    var i: usize = 0;
    while (i < data.len and tc < 2) {
        while (i < data.len and isWs(data[i])) i += 1;
        if (i >= data.len) break;
        const st = i;
        while (i < data.len and !isWs(data[i])) i += 1;
        toks[tc] = data[st..i];
        tc += 1;
    }
    if (tc < 2) return;
    var na: bool = false;
    var nb: bool = false;
    const la = parse(toks[0], A[0..], &na);
    const lb = parse(toks[1], B[0..], &nb);
    const lr = la + lb;
    var k: usize = 0;
    while (k < lr + 1) : (k += 1) R[k] = 0;
    var x: usize = 0;
    while (x < la) : (x += 1) {
        const av = A[x];
        if (av == 0) continue;
        var carry: u64 = 0;
        var y: usize = 0;
        while (y < lb) : (y += 1) {
            const cur = R[x + y] + av * B[y] + carry;
            R[x + y] = cur % BASE;
            carry = cur / BASE;
        }
        var p = x + lb;
        while (carry != 0) {
            const cur = R[p] + carry;
            R[p] = cur % BASE;
            carry = cur / BASE;
            p += 1;
        }
    }
    var n = lr + 1;
    while (n > 1 and R[n - 1] == 0) n -= 1;
    var o: usize = 0;
    const isZero = (n == 1 and R[0] == 0);
    if (!isZero and (na != nb)) {
        out[o] = '-';
        o += 1;
    }
    // top limb
    {
        var tmp: [10]u8 = undefined;
        var t: usize = 0;
        var v = R[n - 1];
        if (v == 0) {
            tmp[0] = '0';
            t = 1;
        }
        while (v > 0) {
            tmp[t] = @intCast('0' + v % 10);
            v /= 10;
            t += 1;
        }
        while (t > 0) {
            t -= 1;
            out[o] = tmp[t];
            o += 1;
        }
    }
    var idx = n - 1;
    while (idx > 0) {
        idx -= 1;
        var v = R[idx];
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
    var w: usize = 0;
    while (w < o) {
        const r = linux.write(1, @as([*]const u8, @ptrCast(&out[w])), o - w);
        if (r == 0 or r > o) break;
        w += r;
    }
}
```