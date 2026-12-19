```zig
const std = @import("std");

const Item = struct {
    word: []const u8,
    count: u32,
};

fn isLetter(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z');
}

fn lessThan(_: void, a: Item, b: Item) bool {
    if (a.count != b.count) return a.count > b.count;
    return std.mem.lessThan(u8, a.word, b.word);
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

    const nl = std.mem.indexOfScalar(u8, input, '\n');
    const first = if (nl) |p| input[0..p] else input;
    const body = if (nl) |p| input[p + 1 ..] else input[input.len..];
    const k: usize = std.fmt.parseInt(usize, std.mem.trim(u8, first, " \t\r"), 10) catch 0;

    var map: std.StringHashMapUnmanaged(u32) = .empty;
    var i: usize = 0;
    while (i < body.len) {
        if (!isLetter(body[i])) {
            i += 1;
            continue;
        }
        const s = i;
        while (i < body.len and isLetter(body[i])) i += 1;
        const len = i - s;
        const lower = try gpa.alloc(u8, len);
        for (body[s..i], 0..) |c, j| lower[j] = std.ascii.toLower(c);
        const e = try map.getOrPut(gpa, lower);
        if (!e.found_existing) e.value_ptr.* = 0;
        e.value_ptr.* += 1;
    }

    var items: std.ArrayList(Item) = .empty;
    var it = map.iterator();
    while (it.next()) |entry| {
        try items.append(gpa, .{ .word = entry.key_ptr.*, .count = entry.value_ptr.* });
    }

    std.mem.sort(Item, items.items, {}, lessThan);

    const n = @min(k, items.items.len);
    for (items.items[0..n]) |item| {
        try out.print("{s} {d}\n", .{ item.word, item.count });
    }
    try out.flush();
}
```