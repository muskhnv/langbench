Approach:

1. **Sort** the intervals by their left end.
2. **Sweep** once with a running interval `[cl, cr)`.
   - If the next interval starts at or before `cr`, it overlaps or touches, so extend `cr` to the larger right end.
   - Otherwise, close the current interval and start a new one.
3. **Total length** is the sum of `r - l` over the merged intervals. It can reach 2·10^18, so I accumulate it in `i128` to be safe.

The I/O and number formatting avoid the Zig standard-library reader/writer APIs, because those have changed across recent versions. Instead the program uses raw Linux `read`/`write` syscalls, so it is Linux-only. It also does its own integer parsing and formatting.

```zig
const std = @import("std");
const linux = std.os.linux;

const Iv = struct { l: i64, r: i64 };

fn lessThan(_: void, a: Iv, b: Iv) bool {
    return a.l < b.l;
}

var out_buf: [1 << 16]u8 = undefined;
var out_len: usize = 0;

fn flush() void {
    var off: usize = 0;
    while (off < out_len) {
        const r = linux.write(1, out_buf[off..].ptr, out_len - off);
        const s: isize = @bitCast(r);
        if (s <= 0) break;
        off += @intCast(s);
    }
    out_len = 0;
}

fn putByte(c: u8) void {
    if (out_len >= out_buf.len) flush();
    out_buf[out_len] = c;
    out_len += 1;
}

fn putInt(v: i128) void {
    var x = v;
    if (x < 0) {
        putByte('-');
        x = -x;
    }
    var tmp: [48]u8 = undefined;
    var i: usize = 0;
    if (x == 0) {
        tmp[0] = '0';
        i = 1;
    }
    while (x > 0) {
        tmp[i] = @intCast(@as(u128, @intCast(@mod(x, 10))) + '0');
        x = @divTrunc(x, 10);
        i += 1;
    }
    while (i > 0) {
        i -= 1;
        putByte(tmp[i]);
    }
}

var pos: usize = 0;
var data: []u8 = undefined;

fn readInt() i64 {
    while (pos < data.len and (data[pos] == ' ' or data[pos] == '\n' or data[pos] == '\r' or data[pos] == '\t')) pos += 1;
    var neg = false;
    if (pos < data.len and data[pos] == '-') {
        neg = true;
        pos += 1;
    } else if (pos < data.len and data[pos] == '+') {
        pos += 1;
    }
    var v: i64 = 0;
    while (pos < data.len and data[pos] >= '0' and data[pos] <= '9') {
        v = v * 10 + @as(i64, data[pos] - '0');
        pos += 1;
    }
    return if (neg) -v else v;
}

pub fn main() void {
    const alloc = std.heap.page_allocator;
    var cap: usize = 1 << 20;
    var buf = alloc.alloc(u8, cap) catch return;
    var len: usize = 0;
    while (true) {
        if (len == cap) {
            const ncap = cap * 2;
            buf = alloc.realloc(buf, ncap) catch return;
            cap = ncap;
        }
        const r = linux.read(0, buf[len..].ptr, cap - len);
        const s: isize = @bitCast(r);
        if (s <= 0) break;
        len += @intCast(s);
    }
    data = buf[0..len];

    const n: usize = @intCast(readInt());
    const ivs = alloc.alloc(Iv, if (n == 0) 1 else n) catch return;
    var i: usize = 0;
    while (i < n) : (i += 1) {
        const l = readInt();
        const r = readInt();
        ivs[i] = .{ .l = l, .r = r };
    }
    const items = ivs[0..n];
    std.mem.sort(Iv, items, {}, lessThan);

    const res = alloc.alloc(Iv, if (n == 0) 1 else n) catch return;
    var m: usize = 0;
    var total: i128 = 0;
    if (n > 0) {
        var cl = items[0].l;
        var cr = items[0].r;
        i = 1;
        while (i < n) : (i += 1) {
            if (items[i].l <= cr) {
                if (items[i].r > cr) cr = items[i].r;
            } else {
                res[m] = .{ .l = cl, .r = cr };
                m += 1;
                cl = items[i].l;
                cr = items[i].r;
            }
        }
        res[m] = .{ .l = cl, .r = cr };
        m += 1;
    }

    putInt(@intCast(m));
    putByte('\n');
    i = 0;
    while (i < m) : (i += 1) {
        putInt(res[i].l);
        putByte(' ');
        putInt(res[i].r);
        putByte('\n');
        total += @as(i128, res[i].r) - @as(i128, res[i].l);
    }
    putInt(total);
    putByte('\n');
    flush();
}
```