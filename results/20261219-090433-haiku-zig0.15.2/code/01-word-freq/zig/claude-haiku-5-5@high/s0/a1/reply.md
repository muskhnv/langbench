```zig
const std = @import("std");

const Entry = struct {
    word: []const u8,
    count: usize,
};

fn isAlpha(c: u8) bool {
    return (c >= 'A' and c <= 'Z') or (c >= 'a' and c <= 'z');
}

fn lessEntry(_: void, a: Entry, b: Entry) bool {
    if (a.count != b.count) return a.count > b.count;
    return std.mem.lessThan(u8, a.word, b.word);
}

pub fn main() !void {
    const alloc = std.heap.page_allocator;
    const stdin = std.fs.File.stdin();

    var list: std.ArrayList(u8) = .empty;
    defer list.deinit(alloc);

    var chunk: [65536]u8 = undefined;
    while (true) {
        const n = try stdin.read(&chunk);
        if (n == 0) break;
        try list.appendSlice(alloc, chunk[0..n]);
    }

    const data = list.items;

    var k: usize = 0;
    var text: []u8 = data[data.len..];
    if (std.mem.indexOfScalar(u8, data, '\n')) |nl| {
        k = std.fmt.parseInt(usize, std.mem.trim(u8, data[0..nl], " \t\r"), 10) catch 0;
        text = data[nl + 1 ..];
    } else {
        k = std.fmt.parseInt(usize, std.mem.trim(u8, data, " \t\r"), 10) catch 0;
        text = data[data.len..];
    }

    var map = std.StringHashMap(usize).init(alloc);
    defer map.deinit();

    var i: usize = 0;
    while (i < text.len) {
        if (!isAlpha(text[i])) {
            i += 1;
            continue;
        }
        const start = i;
        while (i < text.len and isAlpha(text[i])) : (i += 1) {
            text[i] = std.ascii.toLower(text[i]);
        }
        const key = text[start..i];
        const gop = try map.getOrPut(key);
        if (!gop.found_existing) {
            gop.value_ptr.* = 0;
        }
        gop.value_ptr.* += 1;
    }

    const entries = try alloc.alloc(Entry, map.count());
    defer alloc.free(entries);

    var idx: usize = 0;
    var it = map.iterator();
    while (it.next()) |e| {
        entries[idx] = .{ .word = e.key_ptr.*, .count = e.value_ptr.* };
        idx += 1;
    }

    std.mem.sort(Entry, entries, {}, lessEntry);

    var out: std.ArrayList(u8) = .empty;
    defer out.deinit(alloc);

    const limit = @min(k, entries.len);
    for (entries[0..limit]) |en| {
        const line = try std.fmt.allocPrint(alloc, "{s} {d}\n", .{ en.word, en.count });
        defer alloc.free(line);
        try out.appendSlice(alloc, line);
    }

    try std.fs.File.stdout().writeAll(out.items);
}
```