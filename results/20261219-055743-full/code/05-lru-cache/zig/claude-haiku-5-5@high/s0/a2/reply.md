The crash comes from `parseI64`. It accumulates the magnitude directly in an `i64`, so parsing `-9223372036854775808` computes `9223372036854775808` first, which overflows before the negation is applied. The fix is to accumulate in `u64` and convert at the end using wrapping negation, which maps the magnitude 2^63 correctly to the minimum `i64`.

```zig
const std = @import("std");
const linux = std.os.linux;

fn grow(gpa: std.mem.Allocator, old: []u8, need: usize) ![]u8 {
    if (old.len >= need) return old;
    var nl = old.len * 2;
    if (nl < need) nl = need;
    if (nl < 1024) nl = 1024;
    const n = try gpa.alloc(u8, nl);
    @memcpy(n[0..old.len], old);
    gpa.free(old);
    return n;
}

const Out = struct {
    gpa: std.mem.Allocator,
    buf: []u8,
    len: usize,

    fn bytes(self: *Out, s: []const u8) !void {
        self.buf = try grow(self.gpa, self.buf, self.len + s.len);
        @memcpy(self.buf[self.len .. self.len + s.len], s);
        self.len += s.len;
    }

    fn byte(self: *Out, c: u8) !void {
        const arr = [_]u8{c};
        try self.bytes(&arr);
    }

    fn int(self: *Out, v: i64) !void {
        var tmp: [24]u8 = undefined;
        var p: usize = tmp.len;
        const neg = v < 0;
        var u: u64 = if (neg) @as(u64, @bitCast(0 -% v)) else @as(u64, @intCast(v));
        while (true) {
            p -= 1;
            tmp[p] = '0' + @as(u8, @intCast(u % 10));
            u /= 10;
            if (u == 0) break;
        }
        if (neg) {
            p -= 1;
            tmp[p] = '-';
        }
        try self.bytes(tmp[p..]);
    }
};

const Cache = struct {
    keys: []i64,
    vals: []i64,
    prv: []i32,
    nxt: []i32,
    hnx: []i32,
    buckets: []i32,
    mask: u64,
    count: usize,
    cap: usize,
    head: i32,
    tail: i32,

    fn bucket(self: *Cache, k: i64) usize {
        var x: u64 = @bitCast(k);
        x *%= 0x9E3779B97F4A7C15;
        x ^= x >> 29;
        return @intCast(x & self.mask);
    }

    fn find(self: *Cache, k: i64) i32 {
        var i = self.buckets[self.bucket(k)];
        while (i != -1) : (i = self.hnx[@intCast(i)]) {
            if (self.keys[@intCast(i)] == k) return i;
        }
        return -1;
    }

    fn bucketRemove(self: *Cache, i: i32) void {
        const idx: usize = @intCast(i);
        const b = self.bucket(self.keys[idx]);
        if (self.buckets[b] == i) {
            self.buckets[b] = self.hnx[idx];
            return;
        }
        var j = self.buckets[b];
        while (j != -1) {
            const ji: usize = @intCast(j);
            if (self.hnx[ji] == i) {
                self.hnx[ji] = self.hnx[idx];
                return;
            }
            j = self.hnx[ji];
        }
    }

    fn bucketInsert(self: *Cache, i: i32) void {
        const idx: usize = @intCast(i);
        const b = self.bucket(self.keys[idx]);
        self.hnx[idx] = self.buckets[b];
        self.buckets[b] = i;
    }

    fn unlink(self: *Cache, i: i32) void {
        const idx: usize = @intCast(i);
        const p = self.prv[idx];
        const n = self.nxt[idx];
        if (p != -1) {
            self.nxt[@intCast(p)] = n;
        } else {
            self.head = n;
        }
        if (n != -1) {
            self.prv[@intCast(n)] = p;
        } else {
            self.tail = p;
        }
    }

    fn pushFront(self: *Cache, i: i32) void {
        const idx: usize = @intCast(i);
        self.prv[idx] = -1;
        self.nxt[idx] = self.head;
        if (self.head != -1) {
            self.prv[@intCast(self.head)] = i;
        }
        self.head = i;
        if (self.tail == -1) self.tail = i;
    }

    fn put(self: *Cache, k: i64, v: i64) ?i64 {
        const f = self.find(k);
        if (f != -1) {
            const fi: usize = @intCast(f);
            self.vals[fi] = v;
            self.unlink(f);
            self.pushFront(f);
            return null;
        }
        var ev: ?i64 = null;
        var idx: i32 = undefined;
        if (self.count == self.cap) {
            const t = self.tail;
            const ti: usize = @intCast(t);
            ev = self.keys[ti];
            self.bucketRemove(t);
            self.unlink(t);
            idx = t;
        } else {
            idx = @intCast(self.count);
            self.count += 1;
        }
        const ii: usize = @intCast(idx);
        self.keys[ii] = k;
        self.vals[ii] = v;
        self.bucketInsert(idx);
        self.pushFront(idx);
        return ev;
    }

    fn get(self: *Cache, k: i64) ?i64 {
        const f = self.find(k);
        if (f == -1) return null;
        self.unlink(f);
        self.pushFront(f);
        return self.vals[@intCast(f)];
    }
};

fn isSpace(c: u8) bool {
    return c == ' ' or c == '\n' or c == '\r' or c == '\t';
}

fn nextTok(data: []const u8, pos: *usize) []const u8 {
    var p = pos.*;
    while (p < data.len and isSpace(data[p])) p += 1;
    const s = p;
    while (p < data.len and !isSpace(data[p])) p += 1;
    pos.* = p;
    return data[s..p];
}

fn parseI64(s: []const u8) i64 {
    if (s.len == 0) return 0;
    var i: usize = 0;
    var neg = false;
    if (s[0] == '-') {
        neg = true;
        i = 1;
    } else if (s[0] == '+') {
        i = 1;
    }
    // Accumulate the magnitude in u64 so that 2^63 (the magnitude of
    // i64 minimum) does not overflow; negate with wrapping arithmetic.
    var r: u64 = 0;
    while (i < s.len) : (i += 1) {
        const c = s[i];
        if (c < '0' or c > '9') break;
        r = r *% 10 +% @as(u64, c - '0');
    }
    if (neg) {
        return @as(i64, @bitCast(0 -% r));
    }
    return @as(i64, @intCast(r));
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;

    var in = try gpa.alloc(u8, 1 << 22);
    var ilen: usize = 0;
    while (true) {
        if (ilen == in.len) in = try grow(gpa, in, in.len * 2);
        const r = linux.read(0, in.ptr + ilen, in.len - ilen);
        const sr: isize = @bitCast(r);
        if (sr <= 0) break;
        ilen += @intCast(sr);
    }
    const data = in[0..ilen];

    var pos: usize = 0;
    const C = parseI64(nextTok(data, &pos));
    const Q = parseI64(nextTok(data, &pos));
    const cap: usize = @intCast(C);

    var logB: u6 = 1;
    while ((@as(usize, 1) << logB) < 2 * cap) logB += 1;
    const B: usize = @as(usize, 1) << logB;

    var cache = Cache{
        .keys = try gpa.alloc(i64, cap),
        .vals = try gpa.alloc(i64, cap),
        .prv = try gpa.alloc(i32, cap),
        .nxt = try gpa.alloc(i32, cap),
        .hnx = try gpa.alloc(i32, cap),
        .buckets = try gpa.alloc(i32, B),
        .mask = @as(u64, B - 1),
        .count = 0,
        .cap = cap,
        .head = -1,
        .tail = -1,
    };
    @memset(cache.buckets, -1);

    var out = Out{
        .gpa = gpa,
        .buf = try gpa.alloc(u8, 1 << 20),
        .len = 0,
    };

    var qi: i64 = 0;
    while (qi < Q) : (qi += 1) {
        const cmd = nextTok(data, &pos);
        if (cmd.len == 0) break;
        if (cmd[0] == 'P') {
            const k = parseI64(nextTok(data, &pos));
            const v = parseI64(nextTok(data, &pos));
            const ev = cache.put(k, v);
            if (ev) |ek| {
                try out.bytes("EVICT ");
                try out.int(ek);
                try out.byte('\n');
            }
        } else if (cmd[0] == 'G') {
            const k = parseI64(nextTok(data, &pos));
            if (cache.get(k)) |v| {
                try out.int(v);
                try out.byte('\n');
            } else {
                try out.bytes("NONE\n");
            }
        }
    }

    try out.bytes("STATE");
    var i = cache.head;
    while (i != -1) {
        try out.byte(' ');
        try out.int(cache.keys[@intCast(i)]);
        i = cache.nxt[@intCast(i)];
    }
    try out.byte('\n');

    var off: usize = 0;
    while (off < out.len) {
        const r = linux.write(1, out.buf.ptr + off, out.len - off);
        const sr: isize = @bitCast(r);
        if (sr <= 0) break;
        off += @intCast(sr);
    }
}
```