```zig
const std = @import("std");

const NIL: u32 = std.math.maxInt(u32);

const Lru = struct {
    keys: []i64,
    vals: []i64,
    prev: []u32,
    next: []u32,
    head: u32,
    tail: u32,
    size: usize,
    cap: usize,
    map: std.array_hash_map.Auto(i64, u32),

    fn unlink(self: *Lru, i: u32) void {
        const p = self.prev[i];
        const n = self.next[i];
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

    fn pushFront(self: *Lru, i: u32) void {
        self.prev[i] = NIL;
        self.next[i] = self.head;
        if (self.head != NIL) {
            self.prev[self.head] = i;
        }
        self.head = i;
        if (self.tail == NIL) {
            self.tail = i;
        }
    }

    fn moveFront(self: *Lru, i: u32) void {
        if (self.head == i) return;
        self.unlink(i);
        self.pushFront(i);
    }
};

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.arena.allocator();

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(gpa, .unlimited);

    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    const out = &fw.interface;

    var it = std.mem.tokenizeAny(u8, input, " \t\r\n");
    const C = try std.fmt.parseInt(usize, it.next().?, 10);
    const Q = try std.fmt.parseInt(usize, it.next().?, 10);

    var lru = Lru{
        .keys = try gpa.alloc(i64, C),
        .vals = try gpa.alloc(i64, C),
        .prev = try gpa.alloc(u32, C),
        .next = try gpa.alloc(u32, C),
        .head = NIL,
        .tail = NIL,
        .size = 0,
        .cap = C,
        .map = .empty,
    };

    var q: usize = 0;
    while (q < Q) : (q += 1) {
        const cmd = it.next() orelse break;
        if (std.mem.eql(u8, cmd, "PUT")) {
            const k = try std.fmt.parseInt(i64, it.next().?, 10);
            const v = try std.fmt.parseInt(i64, it.next().?, 10);
            if (lru.map.get(k)) |idx| {
                lru.vals[idx] = v;
                lru.moveFront(idx);
            } else {
                var idx: u32 = undefined;
                if (lru.size == lru.cap) {
                    idx = lru.tail;
                    const old = lru.keys[idx];
                    try out.print("EVICT {d}\n", .{old});
                    _ = lru.map.swapRemove(old);
                    lru.unlink(idx);
                } else {
                    idx = @intCast(lru.size);
                    lru.size += 1;
                }
                lru.keys[idx] = k;
                lru.vals[idx] = v;
                try lru.map.put(gpa, k, idx);
                lru.pushFront(idx);
            }
        } else if (std.mem.eql(u8, cmd, "GET")) {
            const k = try std.fmt.parseInt(i64, it.next().?, 10);
            if (lru.map.get(k)) |idx| {
                try out.print("{d}\n", .{lru.vals[idx]});
                lru.moveFront(idx);
            } else {
                try out.writeAll("NONE\n");
            }
        }
    }

    try out.writeAll("STATE");
    var cur = lru.head;
    while (cur != NIL) : (cur = lru.next[cur]) {
        try out.print(" {d}", .{lru.keys[cur]});
    }
    try out.writeAll("\n");
    try out.flush();
}
```