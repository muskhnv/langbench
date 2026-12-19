The approach is to sort the intervals by left endpoint, then sweep once and merge.

**Merge rule.** Keep a current interval `[cl, cr)`. For the next interval `[l, r)`:
- If `l <= cr`, it overlaps or touches, so extend `cr` to `max(cr, r)`.
- Otherwise, emit `[cl, cr)` and start a new current interval.

Using `<=` is what merges intervals that only touch, such as `[1, 3)` and `[3, 5)`.

**Total length.** The union is at most 2·10^18, so the sum fits in an `i64`.

**Portability.** The standard-library I/O API has changed a lot across recent Zig releases. To avoid depending on it:
- I/O uses raw Linux `read`/`write` syscalls through `std.os.linux`, which assumes the program runs on Linux.
- Sorting uses my own bottom-up merge sort instead of `std.mem.sort`. It runs in O(n log n) over static arrays.

```zig
const std = @import("std");
const linux = std.os.linux;

const Iv = struct { l: i64, r: i64 };

var a: [200005]Iv = undefined;
var tmp: [200005]Iv = undefined;

var inbuf: [1 << 16]u8 = undefined;
var inlen: usize = 0;
var inpos: usize = 0;
var eof: bool = false;

fn getc() ?u8 {
    if (inpos == inlen) {
        if (eof) return null;
        const r = linux.read(0, &inbuf, inbuf.len);
        if (r == 0 or r > std.math.maxInt(usize) - 4096) {
            eof = true;
            return null;
        }
        inlen = r;
        inpos = 0;
    }
    const c = inbuf[inpos];
    inpos += 1;
    return c;
}

fn readInt() i64 {
    var c: u8 = 0;
    while (true) {
        const o = getc();
        if (o == null) return 0;
        c = o.?;
        if (c == '-' or (c >= '0' and c <= '9')) break;
    }
    var neg = false;
    if (c == '-') {
        neg = true;
        const o = getc();
        if (o == null) return 0;
        c = o.?;
    }
    var v: i64 = 0;
    while (c >= '0' and c <= '9') {
        v = v * 10 + @as(i64, c - '0');
        const o = getc();
        if (o == null) break;
        c = o.?;
    }
    return if (neg) -v else v;
}

var outbuf: [1 << 16]u8 = undefined;
var outlen: usize = 0;

fn flush() void {
    var off: usize = 0;
    while (off < outlen) {
        const r = linux.write(1, outbuf[off..].ptr, outlen - off);
        if (r == 0 or r > std.math.maxInt(usize) - 4096) break;
        off += r;
    }
    outlen = 0;
}

fn putc(c: u8) void {
    if (outlen == outbuf.len) flush();
    outbuf[outlen] = c;
    outlen += 1;
}

fn putInt(x: i64) void {
    var buf: [24]u8 = undefined;
    var n: usize = 0;
    var neg = false;
    var u: u64 = 0;
    if (x < 0) {
        neg = true;
        u = @as(u64, @intCast(-(x + 1))) + 1;
    } else {
        u = @intCast(x);
    }
    if (u == 0) {
        buf[0] = '0';
        n = 1;
    }
    while (u > 0) {
        buf[n] = @intCast('0' + (u % 10));
        n += 1;
        u /= 10;
    }
    if (neg) putc('-');
    while (n > 0) {
        n -= 1;
        putc(buf[n]);
    }
}

pub fn main() void {
    const n: usize = @intCast(@max(readInt(), 0));
    var i: usize = 0;
    while (i < n) : (i += 1) {
        const l = readInt();
        const r = readInt();
        a[i] = .{ .l = l, .r = r };
    }
    // bottom-up merge sort by l
    var src: []Iv = a[0..n];
    var dst: []Iv = tmp[0..n];
    var width: usize = 1;
    while (width < n) : (width *= 2) {
        var lo: usize = 0;
        while (lo < n) : (lo += 2 * width) {
            const mid = @min(lo + width, n);
            const hi = @min(lo + 2 * width, n);
            var p = lo;
            var q = mid;
            var k = lo;
            while (p < mid and q < hi) {
                if (src[q].l < src[p].l) {
                    dst[k] = src[q];
                    q += 1;
                } else {
                    dst[k] = src[p];
                    p += 1;
                }
                k += 1;
            }
            while (p < mid) : (p += 1) {
                dst[k] = src[p];
                k += 1;
            }
            while (q < hi) : (q += 1) {
                dst[k] = src[q];
                k += 1;
            }
        }
        const t = src;
        src = dst;
        dst = t;
    }
    // merge in place into dst-free storage: reuse src
    var m: usize = 0;
    i = 0;
    while (i < n) : (i += 1) {
        const cur = src[i];
        if (m > 0 and cur.l <= src[m - 1].r) {
            if (cur.r > src[m - 1].r) src[m - 1].r = cur.r;
        } else {
            src[m] = cur;
            m += 1;
        }
    }
    putInt(@intCast(m));
    putc('\n');
    var total: i64 = 0;
    i = 0;
    while (i < m) : (i += 1) {
        putInt(src[i].l);
        putc(' ');
        putInt(src[i].r);
        putc('\n');
        total += src[i].r - src[i].l;
    }
    putInt(total);
    putc('\n');
    flush();
}
```