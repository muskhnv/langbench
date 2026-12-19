```zig
const std = @import("std");
const linux = std.os.linux;

const Iv = struct { l: i64, r: i64 };

var in_buf: [1 << 16]u8 = undefined;
var in_len: usize = 0;
var in_pos: usize = 0;
var in_eof: bool = false;

fn readByte() ?u8 {
    if (in_pos == in_len) {
        if (in_eof) return null;
        const rc = linux.read(0, &in_buf, in_buf.len);
        const s: isize = @bitCast(rc);
        if (s <= 0) {
            in_eof = true;
            return null;
        }
        in_len = @intCast(s);
        in_pos = 0;
    }
    const c = in_buf[in_pos];
    in_pos += 1;
    return c;
}

fn readI64() ?i64 {
    var c = readByte() orelse return null;
    while (c != '-' and (c < '0' or c > '9')) {
        c = readByte() orelse return null;
    }
    var neg = false;
    if (c == '-') {
        neg = true;
        c = readByte() orelse return null;
    }
    var v: i64 = 0;
    while (c >= '0' and c <= '9') {
        v = v * 10 + @as(i64, c - '0');
        c = readByte() orelse break;
    }
    return if (neg) -v else v;
}

var out_buf: [1 << 16]u8 = undefined;
var out_len: usize = 0;

fn flushOut() void {
    var off: usize = 0;
    while (off < out_len) {
        const rc = linux.write(1, out_buf[off..].ptr, out_len - off);
        const s: isize = @bitCast(rc);
        if (s <= 0) break;
        off += @intCast(s);
    }
    out_len = 0;
}

fn emit(s: []const u8) void {
    if (out_len + s.len > out_buf.len) flushOut();
    @memcpy(out_buf[out_len..][0..s.len], s);
    out_len += s.len;
}

fn mergeSort(a: []Iv, tmp: []Iv) void {
    const n = a.len;
    var width: usize = 1;
    var src: []Iv = a;
    var dst: []Iv = tmp;
    while (width < n) : (width *= 2) {
        var i: usize = 0;
        while (i < n) {
            const mid = @min(i + width, n);
            const hi = @min(i + 2 * width, n);
            var p = i;
            var q = mid;
            var k = i;
            while (p < mid and q < hi) {
                if (src[p].l <= src[q].l) {
                    dst[k] = src[p];
                    p += 1;
                } else {
                    dst[k] = src[q];
                    q += 1;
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
            i = hi;
        }
        const t = src;
        src = dst;
        dst = t;
    }
    if (src.ptr != a.ptr) {
        @memcpy(a, src);
    }
}

pub fn main() !void {
    const allocator = std.heap.page_allocator;

    const n_opt = readI64();
    var n: usize = 0;
    if (n_opt) |v| {
        if (v > 0) n = @intCast(v);
    }

    const arr = try allocator.alloc(Iv, n);
    const tmp = try allocator.alloc(Iv, n);

    var k: usize = 0;
    while (k < n) : (k += 1) {
        const l = readI64() orelse break;
        const r = readI64() orelse break;
        arr[k] = .{ .l = l, .r = r };
    }
    const cnt = k;
    const a = arr[0..cnt];
    const t = tmp[0..cnt];

    mergeSort(a, t);

    var m: usize = 0;
    var idx: usize = 0;
    while (idx < cnt) : (idx += 1) {
        const iv = a[idx];
        if (m > 0 and iv.l <= a[m - 1].r) {
            if (iv.r > a[m - 1].r) a[m - 1].r = iv.r;
        } else {
            a[m] = iv;
            m += 1;
        }
    }

    var total: i64 = 0;
    var tmpbuf: [128]u8 = undefined;
    {
        const s = std.fmt.bufPrint(&tmpbuf, "{d}\n", .{m}) catch unreachable;
        emit(s);
    }
    var j: usize = 0;
    while (j < m) : (j += 1) {
        total += a[j].r - a[j].l;
        const s = std.fmt.bufPrint(&tmpbuf, "{d} {d}\n", .{ a[j].l, a[j].r }) catch unreachable;
        emit(s);
    }
    {
        const s = std.fmt.bufPrint(&tmpbuf, "{d}\n", .{total}) catch unreachable;
        emit(s);
    }
    flushOut();
}
```