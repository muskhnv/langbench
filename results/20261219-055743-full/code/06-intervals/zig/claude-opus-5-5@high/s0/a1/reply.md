This reads all of stdin, sorts the intervals by left endpoint, and merges in one pass.

**Algorithm**
- An interval is merged into the current one when its `l ≤ cur.r`. Using `≤` rather than `<` is what makes touching intervals like `[1, 3)` and `[3, 5)` merge.
- Otherwise the current interval is emitted and a new one starts.
- The union length is accumulated in `i128`, so no overflow is possible. The maximum total is 2·10^18, which would also fit in `i64`.
- The cost is O(n log n) for the sort and O(n) for the merge.

**Portability**
- I/O is done with raw Linux `read`/`write` syscalls, with hand-written parsing and formatting. This avoids `std.io` / `std.Io` APIs, which have changed across recent Zig versions.
- The program therefore assumes Linux.

```zig
const std = @import("std");
const linux = std.os.linux;

const Iv = struct { l: i64, r: i64 };

fn lessThan(_: void, a: Iv, b: Iv) bool {
    if (a.l != b.l) return a.l < b.l;
    return a.r < b.r;
}

var pos: usize = 0;

fn readInt(buf: []const u8) i64 {
    while (pos < buf.len and (buf[pos] == ' ' or buf[pos] == '\n' or buf[pos] == '\r' or buf[pos] == '\t')) pos += 1;
    var neg = false;
    if (pos < buf.len and buf[pos] == '-') {
        neg = true;
        pos += 1;
    } else if (pos < buf.len and buf[pos] == '+') {
        pos += 1;
    }
    var v: i64 = 0;
    while (pos < buf.len and buf[pos] >= '0' and buf[pos] <= '9') {
        v = v * 10 + @as(i64, buf[pos] - '0');
        pos += 1;
    }
    return if (neg) -v else v;
}

fn writeInt(out: []u8, o: *usize, val: i128) void {
    var v = val;
    if (v < 0) {
        out[o.*] = '-';
        o.* += 1;
        v = -v;
    }
    var tmp: [48]u8 = undefined;
    var k: usize = 0;
    if (v == 0) {
        tmp[0] = '0';
        k = 1;
    }
    while (v > 0) {
        tmp[k] = @intCast(@as(u8, @intCast(@mod(v, 10))) + '0');
        v = @divTrunc(v, 10);
        k += 1;
    }
    while (k > 0) {
        k -= 1;
        out[o.*] = tmp[k];
        o.* += 1;
    }
}

pub fn main() !void {
    const alloc = std.heap.page_allocator;
    var cap: usize = 1 << 16;
    var buf = try alloc.alloc(u8, cap);
    var len: usize = 0;
    while (true) {
        if (len == cap) {
            const nb = try alloc.alloc(u8, cap * 2);
            @memcpy(nb[0..len], buf[0..len]);
            alloc.free(buf);
            buf = nb;
            cap *= 2;
        }
        const r = linux.read(0, buf.ptr + len, cap - len);
        if (r == 0 or r > std.math.maxInt(usize) - 4096) break;
        len += r;
    }
    const data = buf[0..len];

    const n_raw = readInt(data);
    const n: usize = if (n_raw > 0) @intCast(n_raw) else 0;
    const ivs = try alloc.alloc(Iv, if (n == 0) 1 else n);
    var i: usize = 0;
    while (i < n) : (i += 1) {
        const l = readInt(data);
        const rr = readInt(data);
        ivs[i] = .{ .l = l, .r = rr };
    }
    const arr = ivs[0..n];
    std.mem.sort(Iv, arr, {}, lessThan);

    const merged = try alloc.alloc(Iv, if (n == 0) 1 else n);
    var m: usize = 0;
    for (arr) |iv| {
        if (m > 0 and iv.l <= merged[m - 1].r) {
            if (iv.r > merged[m - 1].r) merged[m - 1].r = iv.r;
        } else {
            merged[m] = iv;
            m += 1;
        }
    }

    const out = try alloc.alloc(u8, m * 48 + 128);
    var o: usize = 0;
    writeInt(out, &o, @intCast(m));
    out[o] = '\n';
    o += 1;
    var total: i128 = 0;
    for (merged[0..m]) |iv| {
        writeInt(out, &o, iv.l);
        out[o] = ' ';
        o += 1;
        writeInt(out, &o, iv.r);
        out[o] = '\n';
        o += 1;
        total += @as(i128, iv.r) - @as(i128, iv.l);
    }
    writeInt(out, &o, total);
    out[o] = '\n';
    o += 1;

    var w: usize = 0;
    while (w < o) {
        const r = linux.write(1, out.ptr + w, o - w);
        if (r == 0 or r > std.math.maxInt(usize) - 4096) break;
        w += r;
    }
}
```