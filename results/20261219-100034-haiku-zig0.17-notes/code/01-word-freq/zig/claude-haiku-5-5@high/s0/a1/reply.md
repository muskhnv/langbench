```zig
const std = @import("std");

const Entry = struct {
    word: []const u8,
    count: u32,
};

fn lessThan(_: void, a: Entry, b: Entry) bool {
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

    var nl: usize = input.len;
    if (std.mem.indexOfScalar(u8, input, '\n')) |idx| nl = idx;
    const first = std.mem.trim(u8, input[0..nl], " \t\r");
    const k: usize = std.fmt.parseInt(usize, first, 10) catch 0;
    const text: []const u8 = if (nl < input.len) input[nl + 1 ..] else input[input.len..];

    var map: std.StringHashMapUnmanaged(u32) = .empty;
    const tmp = try gpa.alloc(u8, text.len);

    var i: usize = 0;
    while (i < text.len) {
        if (!std.ascii.isAlphabetic(text[i])) {
            i += 1;
            continue;
        }
        var len: usize = 0;
        while (i < text.len and std.ascii.isAlphabetic(text[i])) : (i += 1) {
            tmp[len] = std.ascii.toLower(text[i]);
            len += 1;
        }
        const w = tmp[0..len];
        const e = try map.getOrPut(gpa, w);
        if (!e.found_existing) {
            e.key_ptr.* = try gpa.dupe(u8, w);
            e.value_ptr.* = 0;
        }
        e.value_ptr.* += 1;
    }

    var entries: std.ArrayList(Entry) = .empty;
    var it = map.iterator();
    while (it.next()) |e| {
        try entries.append(gpa, .{ .word = e.key_ptr.*, .count = e.value_ptr.* });
    }

    std.mem.sort(Entry, entries.items, {}, lessThan);

    const n = @min(k, entries.items.len);
    for (entries.items[0..n]) |en| {
        try out.print("{s} {d}\n", .{ en.word, en.count });
    }
    try out.flush();
}
```