```zig
const std = @import("std");

const NIL: u32 = std.math.maxInt(u32);

const Links = struct {
    prev: []u32,
    next: []u32,
    head: u32 = NIL,
    tail: u32 = NIL,

    fn unlink(self: *Links, i: u32) void {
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

    fn pushFront(self: *Links, i: u32) void {
        self.prev[i] = NIL;
        self.next[i] = self.head;
        if (self.head != NIL) {
            self.prev[self.head] = i;
        } else {
            self.tail = i;
        }
        self.head = i;
    }

    fn moveToFront(self: *Links, i: u32) void {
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
    const cap = try std.fmt.parseInt(usize, it.next() orelse "0", 10);
    const q = try std.fmt.parseInt(usize, it.next() orelse "0", 10);

    const keys = try gpa.alloc(i64, @max(cap, 1));
    const vals = try gpa.alloc(i64, @max(cap, 1));
    const prev = try gpa.alloc(u32, @max(cap, 1));
    const next = try gpa.alloc(u32, @max(cap, 1));
    var links = Links{ .prev = prev, .next = next };

    var map: std.array_hash_map.Auto(i64, u32) = .empty;
    var size: usize = 0;

    var qi: usize = 0;
    while (qi < q) : (qi += 1) {
        const op = it.next() orelse break;
        if (std.mem.eql(u8, op, "PUT")) {
            const k = try std.fmt.parseInt(i64, it.next().?, 10);
            const v = try std.fmt.parseInt(i64, it.next().?, 10);
            if (map.get(k)) |idx| {
                vals[idx] = v;
                links.moveToFront(idx);
            } else {
                var idx: u32 = undefined;
                if (size == cap) {
                    idx = links.tail;
                    try out.print("EVICT {d}\n", .{keys[idx]});
                    _ = map.swapRemove(keys[idx]);
                    links.unlink(idx);
                } else {
                    idx = @intCast(size);
                    size += 1;
                }
                keys[idx] = k;
                vals[idx] = v;
                try map.put(gpa, k, idx);
                links.pushFront(idx);
            }
        } else {
            // GET
            const k = try std.fmt.parseInt(i64, it.next().?, 10);
            if (map.get(k)) |idx| {
                try out.print("{d}\n", .{vals[idx]});
                links.moveToFront(idx);
            } else {
                try out.writeAll("NONE\n");
            }
        }
    }

    try out.writeAll("STATE");
    var cur = links.head;
    while (cur != NIL) : (cur = links.next[cur]) {
        try out.print(" {d}", .{keys[cur]});
    }
    try out.writeAll("\n");
    try out.flush();
}
```