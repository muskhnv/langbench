The slowdown was in the standard `AutoHashMap` path and the per-line `std.fmt` formatting. I replaced both with a custom linear-probing hash table (backward-shift deletion) and a hand-written byte parser and buffered writer. The LRU list logic is unchanged.

```zig
const std = @import("std");

const NIL: u32 = std.math.maxInt(u32);

const Out = struct {
    buf: [1 << 16]u8,
    len: usize,
    file: std.fs.File,

    fn flush(self: *Out) !void {
        if (self.len > 0) try self.file.writeAll(self.buf[0..self.len]);
        self.len = 0;
    }

    fn byte(self: *Out, c: u8) !void {
        if (self.len == self.buf.len) try self.flush();
        self.buf[self.len] = c;
        self.len += 1;
    }

    fn bytes(self: *Out, s: []const u8) !void {
        if (self.len + s.len > self.buf.len) try self.flush();
        if (s.len > self.buf.len) {
            try self.file.writeAll(s);
            return;
        }
        @memcpy(self.buf[self.len .. self.len + s.len], s);
        self.len += s.len;
    }

    fn int(self: *Out, v: i64) !void {
        var tmp: [24]u8 = undefined;
        var n: usize = 0;
        const bits: u64 = @bitCast(v);
        var u: u64 = if (v < 0) 0 -% bits else bits;
        if (u == 0) {
            tmp[0] = '0';
            n = 1;
        } else {
            while (u > 0) {
                tmp[n] = '0' + @as(u8, @intCast(u % 10));
                n += 1;
                u /= 10;
            }
        }
        if (v < 0) try self.byte('-');
        while (n > 0) {
            n -= 1;
            try self.byte(tmp[n]);
        }
    }
};

const Parser = struct {
    data: []const u8,
    pos: usize,

    fn isWs(c: u8) bool {
        return c == ' ' or c == '\t' or c == '\r' or c == '\n';
    }

    fn skipWs(self: *Parser) void {
        while (self.pos < self.data.len and isWs(self.data[self.pos])) self.pos += 1;
    }

    fn readWord(self: *Parser) []const u8 {
        self.skipWs();
        const start = self.pos;
        while (self.pos < self.data.len and !isWs(self.data[self.pos])) self.pos += 1;
        return self.data[start..self.pos];
    }

    fn readI64(self: *Parser) i64 {
        self.skipWs();
        var neg = false;
        if (self.pos < self.data.len) {
            if (self.data[self.pos] == '-') {
                neg = true;
                self.pos += 1;
            } else if (self.data[self.pos] == '+') {
                self.pos += 1;
            }
        }
        var mag: u64 = 0;
        while (self.pos < self.data.len) {
            const c = self.data[self.pos];
            if (c < '0' or c > '9') break;
            mag = mag *% 10 +% @as(u64, c - '0');
            self.pos += 1;
        }
        if (neg) {
            return @bitCast(0 -% mag);
        } else {
            return @bitCast(mag);
        }
    }
};

const Cache = struct {
    keys: []i64,
    vals: []i64,
    prev: []u32,
    next: []u32,
    head: u32,
    tail: u32,
    size: usize,
    cap: usize,
    tkey: []i64,
    tnode: []u32,
    mask: usize,
    shift: u6,

    fn slot(self: *const Cache, k: i64) usize {
        const h = @as(u64, @bitCast(k)) *% 0x9E3779B97F4A7C15;
        return @intCast(h >> self.shift);
    }

    // Returns slot that either holds key k or is empty.
    fn findSlot(self: *const Cache, k: i64) usize {
        var s = self.slot(k);
        while (self.tnode[s] != NIL and self.tkey[s] != k) {
            s = (s + 1) & self.mask;
        }
        return s;
    }

    // Remove the entry located at slot s (must be occupied), using backward shift.
    fn removeAt(self: *Cache, s: usize) void {
        var i = s;
        var j = s;
        while (true) {
            j = (j + 1) & self.mask;
            if (self.tnode[j] == NIL) break;
            const home = self.slot(self.tkey[j]);
            const dj = (j -% home) & self.mask;
            const di = (i -% home) & self.mask;
            if (dj >= di) {
                self.tkey[i] = self.tkey[j];
                self.tnode[i] = self.tnode[j];
                i = j;
            }
        }
        self.tnode[i] = NIL;
    }

    fn unlink(self: *Cache, idx: u32) void {
        const p = self.prev[idx];
        const n = self.next[idx];
        if (p != NIL) {
            self.next[p] = n;
        } else {
            self.head = n;
        }
        if (n != NIL) {
            self.prev[n] = p;
        } else {
            self.tail = p;
        }
    }

    fn pushFront(self: *Cache, idx: u32) void {
        self.prev[idx] = NIL;
        self.next[idx] = self.head;
        if (self.head != NIL) {
            self.prev[self.head] = idx;
        }
        self.head = idx;
        if (self.tail == NIL) {
            self.tail = idx;
        }
    }

    fn moveToFront(self: *Cache, idx: u32) void {
        if (self.head == idx) return;
        self.unlink(idx);
        self.pushFront(idx);
    }
};

pub fn main() !void {
    const gpa = std.heap.page_allocator;

    const stdin_file = std.fs.File.stdin();
    const data = try stdin_file.readToEndAlloc(gpa, 1 << 30);
    defer gpa.free(data);

    var p = Parser{ .data = data, .pos = 0 };
    const cap_i = p.readI64();
    const q_i = p.readI64();
    if (cap_i <= 0) return;
    const cap: usize = @intCast(cap_i);
    const q: usize = if (q_i < 0) 0 else @intCast(q_i);

    var bits: u6 = 1;
    while ((@as(usize, 1) << bits) < 2 * cap) bits += 1;
    const tsize: usize = @as(usize, 1) << bits;
    const shift: u6 = @intCast(64 - @as(u32, bits));

    const keys = try gpa.alloc(i64, cap);
    defer gpa.free(keys);
    const vals = try gpa.alloc(i64, cap);
    defer gpa.free(vals);
    const prev = try gpa.alloc(u32, cap);
    defer gpa.free(prev);
    const next = try gpa.alloc(u32, cap);
    defer gpa.free(next);
    const tkey = try gpa.alloc(i64, tsize);
    defer gpa.free(tkey);
    const tnode = try gpa.alloc(u32, tsize);
    defer gpa.free(tnode);
    @memset(tnode, NIL);

    var cache = Cache{
        .keys = keys,
        .vals = vals,
        .prev = prev,
        .next = next,
        .head = NIL,
        .tail = NIL,
        .size = 0,
        .cap = cap,
        .tkey = tkey,
        .tnode = tnode,
        .mask = tsize - 1,
        .shift = shift,
    };

    var out = Out{
        .buf = undefined,
        .len = 0,
        .file = std.fs.File.stdout(),
    };

    var op_i: usize = 0;
    while (op_i < q) : (op_i += 1) {
        const op = p.readWord();
        if (op.len == 0) break;
        if (op[0] == 'P' or op[0] == 'p') {
            const k = p.readI64();
            const v = p.readI64();
            const s = cache.findSlot(k);
            if (cache.tnode[s] != NIL) {
                const idx = cache.tnode[s];
                cache.vals[idx] = v;
                cache.moveToFront(idx);
            } else {
                var idx: u32 = undefined;
                if (cache.size == cache.cap) {
                    idx = cache.tail;
                    const old_key = cache.keys[idx];
                    try out.bytes("EVICT ");
                    try out.int(old_key);
                    try out.byte('\n');
                    const os = cache.findSlot(old_key);
                    cache.removeAt(os);
                    cache.unlink(idx);
                } else {
                    idx = @intCast(cache.size);
                    cache.size += 1;
                }
                cache.keys[idx] = k;
                cache.vals[idx] = v;
                const ns = cache.findSlot(k);
                cache.tkey[ns] = k;
                cache.tnode[ns] = idx;
                cache.pushFront(idx);
            }
        } else {
            const k = p.readI64();
            const s = cache.findSlot(k);
            if (cache.tnode[s] != NIL) {
                const idx = cache.tnode[s];
                try out.int(cache.vals[idx]);
                try out.byte('\n');
                cache.moveToFront(idx);
            } else {
                try out.bytes("NONE\n");
            }
        }
    }

    try out.bytes("STATE");
    var cur = cache.head;
    while (cur != NIL) : (cur = cache.next[cur]) {
        try out.byte(' ');
        try out.int(cache.keys[cur]);
    }
    try out.byte('\n');
    try out.flush();
}
```