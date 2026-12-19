```zig
const std = @import("std");

fn unlink(prev: []u32, next: []u32, s: u32) void {
    next[prev[s]] = next[s];
    prev[next[s]] = prev[s];
}

fn pushFront(prev: []u32, next: []u32, h: u32, s: u32) void {
    const first = next[h];
    next[s] = first;
    prev[s] = h;
    prev[first] = s;
    next[h] = s;
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.arena.allocator();

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(gpa, .unlimited);

    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    const out = &fw.interface;

    var it = std.mem.tokenizeAny(u8, input, " \r\n\t");
    const cap: u32 = try std.fmt.parseInt(u32, it.next().?, 10);
    const q: usize = try std.fmt.parseInt(usize, it.next().?, 10);

    const h: u32 = cap;
    const keys = try gpa.alloc(i64, cap + 1);
    const vals = try gpa.alloc(i64, cap + 1);
    const prev = try gpa.alloc(u32, cap + 1);
    const next = try gpa.alloc(u32, cap + 1);
    prev[h] = h;
    next[h] = h;

    var map: std.array_hash_map.Auto(i64, u32) = .empty;
    var used: u32 = 0;

    for (0..q) |_| {
        const op = it.next() orelse break;
        const k = try std.fmt.parseInt(i64, it.next().?, 10);
        if (std.mem.eql(u8, op, "PUT")) {
            const v = try std.fmt.parseInt(i64, it.next().?, 10);
            if (map.get(k)) |s| {
                vals[s] = v;
                unlink(prev, next, s);
                pushFront(prev, next, h, s);
            } else {
                var s: u32 = undefined;
                if (used == cap) {
                    s = prev[h];
                    unlink(prev, next, s);
                    _ = map.swapRemove(keys[s]);
                    try out.print("EVICT {d}\n", .{keys[s]});
                } else {
                    s = used;
                    used += 1;
                }
                keys[s] = k;
                vals[s] = v;
                try map.put(gpa, k, s);
                pushFront(prev, next, h, s);
            }
        } else {
            if (map.get(k)) |s| {
                try out.print("{d}\n", .{vals[s]});
                unlink(prev, next, s);
                pushFront(prev, next, h, s);
            } else {
                try out.writeAll("NONE\n");
            }
        }
    }

    try out.writeAll("STATE");
    var s = next[h];
    while (s != h) {
        try out.print(" {d}", .{keys[s]});
        s = next[s];
    }
    try out.writeAll("\n");
    try out.flush();
}
```