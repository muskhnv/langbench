This lowercases the input in place, so each word is a slice of the input buffer and needs no copies. Words are counted in a hash map, sorted by count descending then word ascending, and the top K are printed. I have not compiled or run it.

```zig
const std = @import("std");

const Entry = struct {
    word: []const u8,
    count: u32,
};

fn entryLess(_: void, a: Entry, b: Entry) bool {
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

    var first_end: usize = input.len;
    var body_start: usize = input.len;
    if (std.mem.indexOfScalar(u8, input, '\n')) |nl| {
        first_end = nl;
        body_start = nl + 1;
    }
    const k = std.fmt.parseInt(usize, std.mem.trim(u8, input[0..first_end], " \t\r"), 10) catch 0;

    const body = input[body_start..];
    for (body) |*c| {
        if (c.* >= 'A' and c.* <= 'Z') c.* += 32;
    }

    var map: std.StringHashMapUnmanaged(u32) = .empty;
    const n = body.len;
    var i: usize = 0;
    while (i < n) {
        if (!(body[i] >= 'a' and body[i] <= 'z')) {
            i += 1;
            continue;
        }
        const start = i;
        while (i < n and body[i] >= 'a' and body[i] <= 'z') : (i += 1) {}
        const word = body[start..i];
        const e = try map.getOrPut(gpa, word);
        if (!e.found_existing) e.value_ptr.* = 0;
        e.value_ptr.* += 1;
    }

    var entries: std.ArrayList(Entry) = .empty;
    var it = map.iterator();
    while (it.next()) |en| {
        try entries.append(gpa, .{ .word = en.key_ptr.*, .count = en.value_ptr.* });
    }

    std.mem.sort(Entry, entries.items, {}, entryLess);

    const limit = @min(k, entries.items.len);
    for (entries.items[0..limit]) |en| {
        try out.print("{s} {d}\n", .{ en.word, en.count });
    }
    try out.flush();
}
```