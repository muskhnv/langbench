```zig
const std = @import("std");

const Cache = struct {
    keys: []i64,
    vals: []i64,
    prev: []u32,
    next: []u32,
    map: std.AutoHashMap(i64, u32),
    head: u32,
    tail: u32,
    size: usize,
    cap: usize,

    fn unlink(self: *Cache, idx: u32) void {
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

    fn pushFront(self: *Cache, idx: u32) void {
        self.prev[idx] = 0;
        self.next[idx] = self.head;
        if (self.head != 0) {
            self.prev[self.head] = idx;
        } else {
            self.tail = idx;
        }
        self.head = idx;
    }

    fn touch(self: *Cache, idx: u32) void {
        if (self.head == idx) return;
        self.unlink(idx);
        self.pushFront(idx);
    }
};

pub fn main() !void {
    const alloc = std.heap.page_allocator;
    const data = try std.fs.File.stdin().readToEndAlloc(alloc, 1 << 30);
    var it = std.mem.tokenizeAny(u8, data, " \r\n\t");

    const C = try std.fmt.parseInt(usize, it.next().?, 10);
    const Q = try std.fmt.parseInt(usize, it.next().?, 10);

    var cache = Cache{
        .keys = try alloc.alloc(i64, C + 1),
        .vals = try alloc.alloc(i64, C + 1),
        .prev = try alloc.alloc(u32, C + 1),
        .next = try alloc.alloc(u32, C + 1),
        .map = std.AutoHashMap(i64, u32).init(alloc),
        .head = 0,
        .tail = 0,
        .size = 0,
        .cap = C,
    };
    defer cache.map.deinit();
    try cache.map.ensureTotalCapacity(@intCast(C + 1));

    var out = std.ArrayList(u8).empty;
    defer out.deinit(alloc);
    var tmp: [64]u8 = undefined;

    var qi: usize = 0;
    while (qi < Q) : (qi += 1) {
        const op = it.next() orelse break;
        if (op[0] == 'P') {
            const k = try std.fmt.parseInt(i64, it.next().?, 10);
            const v = try std.fmt.parseInt(i64, it.next().?, 10);
            if (cache.map.get(k)) |idx| {
                cache.vals[idx] = v;
                cache.touch(idx);
            } else {
                var idx: u32 = undefined;
                if (cache.size == cache.cap) {
                    const t = cache.tail;
                    const ek = cache.keys[t];
                    const s = try std.fmt.bufPrint(&tmp, "EVICT {d}\n", .{ek});
                    try out.appendSlice(alloc, s);
                    _ = cache.map.remove(ek);
                    cache.unlink(t);
                    idx = t;
                } else {
                    cache.size += 1;
                    idx = @intCast(cache.size);
                }
                cache.keys[idx] = k;
                cache.vals[idx] = v;
                try cache.map.put(k, idx);
                cache.pushFront(idx);
            }
        } else {
            const k = try std.fmt.parseInt(i64, it.next().?, 10);
            if (cache.map.get(k)) |idx| {
                const s = try std.fmt.bufPrint(&tmp, "{d}\n", .{cache.vals[idx]});
                try out.appendSlice(alloc, s);
                cache.touch(idx);
            } else {
                try out.appendSlice(alloc, "NONE\n");
            }
        }
    }

    try out.appendSlice(alloc, "STATE");
    var cur = cache.head;
    while (cur != 0) : (cur = cache.next[cur]) {
        const s = try std.fmt.bufPrint(&tmp, " {d}", .{cache.keys[cur]});
        try out.appendSlice(alloc, s);
    }
    try out.append(alloc, '\n');

    try std.fs.File.stdout().writeAll(out.items);
}
```