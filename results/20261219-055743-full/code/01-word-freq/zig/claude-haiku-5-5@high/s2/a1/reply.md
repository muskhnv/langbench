```zig
const std = @import("std");
const linux = std.os.linux;

const Ctx = struct {
    text: []const u8,
    starts: []const u32,
    lens: []const u32,
};

const Group = struct {
    rep: u32,
    cnt: u32,
};

fn isLetter(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z');
}

fn wordSlice(c: Ctx, w: u32) []const u8 {
    const s: usize = c.starts[w];
    const l: usize = c.lens[w];
    return c.text[s .. s + l];
}

fn bytesLess(a: []const u8, b: []const u8) bool {
    const n = @min(a.len, b.len);
    var i: usize = 0;
    while (i < n) : (i += 1) {
        if (a[i] != b[i]) return a[i] < b[i];
    }
    return a.len < b.len;
}

fn wordLess(c: Ctx, a: u32, b: u32) bool {
    return bytesLess(wordSlice(c, a), wordSlice(c, b));
}

fn wordEq(c: Ctx, a: u32, b: u32) bool {
    const sa = wordSlice(c, a);
    const sb = wordSlice(c, b);
    return !bytesLess(sa, sb) and !bytesLess(sb, sa);
}

fn groupLess(c: Ctx, a: Group, b: Group) bool {
    if (a.cnt != b.cnt) return a.cnt > b.cnt;
    return wordLess(c, a.rep, b.rep);
}

fn siftDown(comptime T: type, items: []T, start: usize, end: usize, ctx: Ctx, comptime less: anytype) void {
    var root = start;
    while (true) {
        var child = 2 * root + 1;
        if (child >= end) break;
        if (child + 1 < end and less(ctx, items[child], items[child + 1])) child += 1;
        if (!less(ctx, items[root], items[child])) break;
        const t = items[root];
        items[root] = items[child];
        items[child] = t;
        root = child;
    }
}

fn heapSort(comptime T: type, items: []T, ctx: Ctx, comptime less: anytype) void {
    const n = items.len;
    if (n < 2) return;
    var i = n / 2;
    while (i > 0) {
        i -= 1;
        siftDown(T, items, i, n, ctx, less);
    }
    var end = n;
    while (end > 1) {
        end -= 1;
        const t = items[0];
        items[0] = items[end];
        items[end] = t;
        siftDown(T, items, 0, end, ctx, less);
    }
}

fn writeAll(bytes: []const u8) void {
    var off: usize = 0;
    while (off < bytes.len) {
        const rc = linux.write(1, bytes.ptr + off, bytes.len - off);
        const sr: isize = @bitCast(rc);
        if (sr <= 0) return;
        off += rc;
    }
}

pub fn main() !void {
    const alloc = std.heap.page_allocator;

    var cap: usize = 1 << 22;
    var buf = try alloc.alloc(u8, cap);
    var len: usize = 0;
    while (true) {
        if (len == cap) {
            const nc = cap * 2;
            const nb = try alloc.alloc(u8, nc);
            @memcpy(nb[0..len], buf[0..len]);
            buf = nb;
            cap = nc;
        }
        const rc = linux.read(0, buf.ptr + len, cap - len);
        const sr: isize = @bitCast(rc);
        if (sr <= 0) break;
        len += rc;
    }

    const data = buf[0..len];
    var p: usize = 0;
    while (p < len and !(data[p] >= '0' and data[p] <= '9')) p += 1;
    var k: usize = 0;
    while (p < len and data[p] >= '0' and data[p] <= '9') {
        k = k * 10 + (data[p] - '0');
        p += 1;
    }
    while (p < len and data[p] != '\n') p += 1;
    if (p < len) p += 1;

    const text = buf[p..len];
    const n = text.len;
    const maxw = n / 2 + 1;
    const starts = try alloc.alloc(u32, maxw);
    const lens = try alloc.alloc(u32, maxw);

    var m: usize = 0;
    var i: usize = 0;
    while (i < n) {
        if (isLetter(text[i])) {
            const s = i;
            while (i < n and isLetter(text[i])) {
                text[i] |= 0x20;
                i += 1;
            }
            starts[m] = @intCast(s);
            lens[m] = @intCast(i - s);
            m += 1;
        } else {
            i += 1;
        }
    }

    const ctx = Ctx{
        .text = text,
        .starts = starts[0..m],
        .lens = lens[0..m],
    };

    const idx = try alloc.alloc(u32, m);
    for (idx, 0..) |*v, j| {
        v.* = @intCast(j);
    }
    heapSort(u32, idx, ctx, wordLess);

    const groups = try alloc.alloc(Group, m);
    var d: usize = 0;
    for (idx) |w| {
        if (d > 0 and wordEq(ctx, groups[d - 1].rep, w)) {
            groups[d - 1].cnt += 1;
        } else {
            groups[d] = .{ .rep = w, .cnt = 1 };
            d += 1;
        }
    }

    heapSort(Group, groups[0..d], ctx, groupLess);

    const outN = @min(k, d);
    var total: usize = 0;
    for (groups[0..outN]) |g| {
        total += wordSlice(ctx, g.rep).len + 1 + 24 + 1;
    }

    const out = try alloc.alloc(u8, total);
    var op: usize = 0;
    var tmp: [32]u8 = undefined;
    for (groups[0..outN]) |g| {
        const word = wordSlice(ctx, g.rep);
        @memcpy(out[op .. op + word.len], word);
        op += word.len;
        out[op] = ' ';
        op += 1;
        const s = std.fmt.bufPrint(&tmp, "{d}", .{g.cnt}) catch unreachable;
        @memcpy(out[op .. op + s.len], s);
        op += s.len;
        out[op] = '\n';
        op += 1;
    }

    writeAll(out[0..op]);
}
```