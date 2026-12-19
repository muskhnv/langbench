The likely bottleneck is `std.AutoHashMap` with `remove`: its tombstones force periodic rehashes under heavy eviction churn. I replaced it with a custom open-addressing table using linear probing and backward-shift deletion, which needs no tombstones. I also switched to a hand-written byte parser and a single buffered write.

```zig
const std = @import("std");

const Solver = struct {
    // open addressing hash table: slots hold node index (0 = empty)
    tkeys: []i64,
    slots: []u32,
    mask: usize,
    // LRU nodes, 1..cap
    nkey: []i64,
    nval: []i64,
    prev: []u32,
    next: []u32,
    head: u32,
    tail: u32,
    size: usize,
    cap: usize,

    fn hashOf(k: i64) usize {
        const x: u64 = @as(u64, @bitCast(k)) *% 0x9E3779B97F4A7C15;
        return @as(usize, @truncate(x >> 32));
    }

    // returns position; slot is occupied iff slots[pos] != 0 and then key matches
    fn find(self: *Solver, k: i64) usize {
        var i = hashOf(k) & self.mask;
        while (self.slots[i] != 0 and self.tkeys[i] != k) {
            i = (i + 1) & self.mask;
        }
        return i;
    }

    fn tableDelete(self: *Solver, pos: usize) void {
        var i = pos;
        var j = (i + 1) & self.mask;
        while (self.slots[j] != 0) {
            const h = hashOf(self.tkeys[j]) & self.mask;
            const movable = if (i <= j)
                (h <= i or h > j)
            else
                (h <= i and h > j);
            if (movable) {
                self.tkeys[i] = self.tkeys[j];
                self.slots[i] = self.slots[j];
                i = j;
            }
            j = (j + 1) & self.mask;
        }
        self.slots[i] = 0;
    }

    fn unlink(self: *Solver, idx: u32) void {
        const p = self.prev[idx];
        const n = self.next[idx];
        if (p != 0) {
            self.next[p] = n;
        } else {
            self.head = n;
        }
        if (n != 0) {
            self.prev[n] = p;
        } else {
            self.tail = p;
        }
    }

    fn pushFront(self: *Solver, idx: u32) void {
        self.prev[idx] = 0;
        self.next[idx] = self.head;
        if (self.head != 0) {
            self.prev[self.head] = idx;
        } else {
            self.tail = idx;
        }
        self.head = idx;
    }

    fn touch(self: *Solver, idx: u32) void {
        if (self.head == idx) return;
        self.unlink(idx);
        self.pushFront(idx);
    }
};

fn skipWs(data: []const u8, pos: *usize) void {
    while (pos.* < data.len and (data[pos.*] == ' ' or data[pos.*] == '\n' or data[pos.*] == '\r' or data[pos.*] == '\t')) {
        pos.* += 1;
    }
}

fn readWord(data: []const u8, pos: *usize) []const u8 {
    skipWs(data, pos);
    const start = pos.*;
    while (pos.* < data.len and !(data[pos.*] == ' ' or data[pos.*] == '\n' or data[pos.*] == '\r' or data[pos.*] == '\t')) {
        pos.* += 1;
    }
    return data[start..pos.*];
}

fn parseI64(data: []const u8, pos: *usize) i64 {
    skipWs(data, pos);
    var neg = false;
    if (pos.* < data.len and data[pos.*] == '-') {
        neg = true;
        pos.* += 1;
    } else if (pos.* < data.len and data[pos.*] == '+') {
        pos.* += 1;
    }
    var r: u64 = 0;
    while (pos.* < data.len and data[pos.*] >= '0' and data[pos.*] <= '9') {
        r = r *% 10 +% @as(u64, data[pos.*] - '0');
        pos.* += 1;
    }
    if (neg) r = 0 -% r;
    return @bitCast(r);
}

fn parseUsize(data: []const u8, pos: *usize) usize {
    const v = parseI64(data, pos);
    return @intCast(v);
}

pub fn main() !void {
    const alloc = std.heap.page_allocator;
    const data = try std.fs.File.stdin().readToEndAlloc(alloc, 1 << 30);

    var pos: usize = 0;
    const C = parseUsize(data, &pos);
    const Q = parseUsize(data, &pos);

    var tsize: usize = 2;
    while (tsize < 2 * C) tsize <<= 1;

    var s = Solver{
        .tkeys = try alloc.alloc(i64, tsize),
        .slots = try alloc.alloc(u32, tsize),
        .mask = tsize - 1,
        .nkey = try alloc.alloc(i64, C + 1),
        .nval = try alloc.alloc(i64, C + 1),
        .prev = try alloc.alloc(u32, C + 1),
        .next = try alloc.alloc(u32, C + 1),
        .head = 0,
        .tail = 0,
        .size = 0,
        .cap = C,
    };
    @memset(s.slots, 0);
    @memset(s.prev, 0);
    @memset(s.next, 0);

    var out = std.ArrayList(u8).empty;
    defer out.deinit(alloc);
    try out.ensureTotalCapacity(alloc, 1 << 16);

    var qi: usize = 0;
    while (qi < Q) : (qi += 1) {
        skipWs(data, &pos);
        if (pos >= data.len) break;
        const op = readWord(data, &pos);
        if (op[0] == 'P') {
            const k = parseI64(data, &pos);
            const v = parseI64(data, &pos);
            const p = s.find(k);
            if (s.slots[p] != 0) {
                const node = s.slots[p];
                s.nval[node] = v;
                s.touch(node);
            } else {
                var node: u32 = undefined;
                if (s.size == s.cap) {
                    const t = s.tail;
                    const ek = s.nkey[t];
                    var buf: [32]u8 = undefined;
                    const str = try std.fmt.bufPrint(&buf, "EVICT {d}\n", .{ek});
                    try out.appendSlice(alloc, str);
                    const ep = s.find(ek);
                    s.tableDelete(ep);
                    s.unlink(t);
                    node = t;
                } else {
                    s.size += 1;
                    node = @intCast(s.size);
                }
                s.nkey[node] = k;
                s.nval[node] = v;
                // re-find position since table may have changed
                const ip = s.find(k);
                s.tkeys[ip] = k;
                s.slots[ip] = node;
                s.pushFront(node);
            }
        } else {
            const k = parseI64(data, &pos);
            const p = s.find(k);
            if (s.slots[p] != 0) {
                const node = s.slots[p];
                var buf: [32]u8 = undefined;
                const str = try std.fmt.bufPrint(&buf, "{d}\n", .{s.nval[node]});
                try out.appendSlice(alloc, str);
                s.touch(node);
            } else {
                try out.appendSlice(alloc, "NONE\n");
            }
        }
    }

    try out.appendSlice(alloc, "STATE");
    var cur = s.head;
    while (cur != 0) : (cur = s.next[cur]) {
        var buf: [32]u8 = undefined;
        const str = try std.fmt.bufPrint(&buf, " {d}", .{s.nkey[cur]});
        try out.appendSlice(alloc, str);
    }
    try out.append(alloc, '\n');

    try std.fs.File.stdout().writeAll(out.items);
}
```