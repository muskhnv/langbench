const std = @import("std");

const NIL: u32 = std.math.maxInt(u32);

const Node = struct { key: i64, val: i64, prev: u32, next: u32 };

// Doubly linked list over an array of nodes; head = most recently used.
const Lru = struct {
    nodes: []Node,
    len: u32 = 0,
    head: u32 = NIL,
    tail: u32 = NIL,

    fn unlink(l: *Lru, i: u32) void {
        const n = l.nodes[i];
        if (n.prev != NIL) l.nodes[n.prev].next = n.next else l.head = n.next;
        if (n.next != NIL) l.nodes[n.next].prev = n.prev else l.tail = n.prev;
    }

    fn pushFront(l: *Lru, i: u32) void {
        l.nodes[i].prev = NIL;
        l.nodes[i].next = l.head;
        if (l.head != NIL) l.nodes[l.head].prev = i else l.tail = i;
        l.head = i;
    }

    fn touch(l: *Lru, i: u32) void {
        if (l.head == i) return;
        l.unlink(i);
        l.pushFront(i);
    }
};

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.gpa;

    var in_buf: [64 * 1024]u8 = undefined;
    var stdin = std.Io.File.stdin().reader(io, &in_buf);
    const data = try stdin.interface.allocRemaining(gpa, .unlimited);
    defer gpa.free(data);

    var out_buf: [64 * 1024]u8 = undefined;
    var stdout = std.Io.File.stdout().writer(io, &out_buf);
    const w = &stdout.interface;

    var it = std.mem.tokenizeAny(u8, data, " \t\r\n");
    const cap = try std.fmt.parseInt(u32, it.next().?, 10);
    const q = try std.fmt.parseInt(usize, it.next().?, 10);

    const nodes = try gpa.alloc(Node, cap);
    defer gpa.free(nodes);
    var lru: Lru = .{ .nodes = nodes };

    var map: std.AutoHashMapUnmanaged(i64, u32) = .empty;
    defer map.deinit(gpa);
    try map.ensureTotalCapacity(gpa, cap + 1);
    // std's hash map deletes with tombstones and never cleans them up on its own;
    // with a long stream of evictions, misses degrade into long probes. Rehash
    // in place after every capacity/2 removals (amortized O(1) per removal).
    var removals: usize = 0;

    for (0..q) |_| {
        const op = it.next().?;
        const k = try std.fmt.parseInt(i64, it.next().?, 10);
        if (op[0] == 'P') {
            const v = try std.fmt.parseInt(i64, it.next().?, 10);
            if (map.get(k)) |idx| {
                nodes[idx].val = v;
                lru.touch(idx);
            } else {
                var idx: u32 = undefined;
                if (lru.len >= cap) {
                    idx = lru.tail;
                    try w.print("EVICT {d}\n", .{nodes[idx].key});
                    _ = map.remove(nodes[idx].key);
                    removals += 1;
                    if (removals >= map.capacity() / 2) {
                        map.rehash(std.hash_map.AutoContext(i64){});
                        removals = 0;
                    }
                    lru.unlink(idx);
                } else {
                    idx = lru.len;
                    lru.len += 1;
                }
                nodes[idx].key = k;
                nodes[idx].val = v;
                lru.pushFront(idx);
                map.putAssumeCapacity(k, idx);
            }
        } else {
            if (map.get(k)) |idx| {
                lru.touch(idx);
                try w.print("{d}\n", .{nodes[idx].val});
            } else {
                try w.writeAll("NONE\n");
            }
        }
    }

    try w.writeAll("STATE");
    var i = lru.head;
    while (i != NIL) : (i = nodes[i].next) try w.print(" {d}", .{nodes[i].key});
    try w.writeByte('\n');
    try w.flush();
}
