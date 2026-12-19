```zig
const std = @import("std");
const linux = std.os.linux;

const Iv = struct { l: i64, r: i64 };

fn sift(a: []Iv, root0: usize, n: usize) void {
    var root = root0;
    while (true) {
        var child = 2 * root + 1;
        if (child >= n) break;
        if (child + 1 < n and a[child].l < a[child + 1].l) child += 1;
        if (a[root].l < a[child].l) {
            const tmp = a[root];
            a[root] = a[child];
            a[child] = tmp;
            root = child;
        } else {
            break;
        }
    }
}

fn heapSort(a: []Iv) void {
    const n = a.len;
    if (n < 2) return;
    var i: usize = n / 2;
    while (true) {
        sift(a, i, n);
        if (i == 0) break;
        i -= 1;
    }
    var end: usize = n;
    while (end > 1) {
        end -= 1;
        const tmp = a[0];
        a[0] = a[end];
        a[end] = tmp;
        sift(a, 0, end);
    }
}

var g_buf: []u8 = undefined;
var g_pos: usize = 0;
var g_len: usize = 0;

fn readInt() ?i64 {
    // skip to digit or '-'
    while (g_pos < g_len) {
        const c = g_buf[g_pos];
        if (c == '-' or (c >= '0' and c <= '9')) break;
        g_pos += 1;
    }
    if (g_pos >= g_len) return null;
    var neg = false;
    if (g_buf[g_pos] == '-') {
        neg = true;
        g_pos += 1;
    }
    var v: i64 = 0;
    while (g_pos < g_len) {
        const c = g_buf[g_pos];
        if (c < '0' or c > '9') break;
        v = v * 10 + @as(i64, c - '0');
        g_pos += 1;
    }
    return if (neg) -v else v;
}

pub fn main() !void {
    const alloc = std.heap.page_allocator;
    g_buf = try alloc.alloc(u8, 32 << 20);
    var len: usize = 0;
    while (true) {
        if (len >= g_buf.len) break;
        const rc = linux.read(0, g_buf[len..].ptr, g_buf.len - len);
        if (@as(isize, @bitCast(rc)) <= 0) break;
        len += rc;
    }
    g_len = len;

    const n_opt = readInt();
    const n: usize = if (n_opt) |v| @intCast(v) else 0;

    const ivs = try alloc.alloc(Iv, n);
    var cnt: usize = 0;
    var i: usize = 0;
    while (i < n) : (i += 1) {
        const l = readInt() orelse break;
        const r = readInt() orelse break;
        ivs[cnt] = .{ .l = l, .r = r };
        cnt += 1;
    }
    const arr = ivs[0..cnt];
    heapSort(arr);

    // merge in place
    var m: usize = 0;
    for (arr) |iv| {
        if (m == 0 or iv.l > arr[m - 1].r) {
            arr[m] = iv;
            m += 1;
        } else {
            if (iv.r > arr[m - 1].r) arr[m - 1].r = iv.r;
        }
    }

    var total: i64 = 0;
    for (arr[0..m]) |iv| total += iv.r - iv.l;

    const out = try alloc.alloc(u8, (m + 4) * 80);
    var pos: usize = 0;
    {
        const s = try std.fmt.bufPrint(out[pos..], "{d}\n", .{m});
        pos += s.len;
    }
    for (arr[0..m]) |iv| {
        const s = try std.fmt.bufPrint(out[pos..], "{d} {d}\n", .{ iv.l, iv.r });
        pos += s.len;
    }
    {
        const s = try std.fmt.bufPrint(out[pos..], "{d}\n", .{total});
        pos += s.len;
    }

    var off: usize = 0;
    while (off < pos) {
        const rc = linux.write(1, out[off..].ptr, pos - off);
        if (@as(isize, @bitCast(rc)) <= 0) break;
        off += rc;
    }
}
```