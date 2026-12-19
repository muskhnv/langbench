```zig
const std = @import("std");

const Entry = struct {
    word: []const u8,
    count: usize,
};

fn lessFn(_: void, a: Entry, b: Entry) bool {
    if (a.count != b.count) return a.count > b.count;
    return std.mem.lessThan(u8, a.word, b.word);
}

fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z');
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;

    // Read all of stdin.
    var data: std.ArrayList(u8) = .empty;
    var rbuf: [65536]u8 = undefined;
    while (true) {
        const n = try std.posix.read(std.posix.STDIN_FILENO, &rbuf);
        if (n == 0) break;
        try data.appendSlice(gpa, rbuf[0..n]);
    }
    const all = data.items;

    // First line: K.
    var nl: usize = 0;
    while (nl < all.len and all[nl] != '\n') nl += 1;
    const kstr = std.mem.trim(u8, all[0..nl], " \t\r");
    const k = std.fmt.parseInt(usize, kstr, 10) catch 0;

    const text: []u8 = if (nl < all.len) all[nl + 1 ..] else all[all.len..];

    // Lowercase ASCII letters in place.
    for (text) |*c| {
        if (c.* >= 'A' and c.* <= 'Z') c.* += 32;
    }

    // Count words.
    var map = std.StringHashMap(usize).init(gpa);
    defer map.deinit();

    var i: usize = 0;
    while (i < text.len) {
        if (!isAlpha(text[i])) {
            i += 1;
            continue;
        }
        const start = i;
        while (i < text.len and isAlpha(text[i])) i += 1;
        const word = text[start..i];
        const gop = try map.getOrPut(word);
        if (!gop.found_existing) gop.value_ptr.* = 0;
        gop.value_ptr.* += 1;
    }

    // Collect and sort.
    const items = try gpa.alloc(Entry, map.count());
    defer gpa.free(items);
    var it = map.iterator();
    var idx: usize = 0;
    while (it.next()) |e| {
        items[idx] = .{ .word = e.key_ptr.*, .count = e.value_ptr.* };
        idx += 1;
    }
    std.mem.sort(Entry, items, {}, lessFn);

    // Build output.
    var out: std.ArrayList(u8) = .empty;
    const limit = @min(k, items.len);
    for (items[0..limit]) |e| {
        const line = try std.fmt.allocPrint(gpa, "{s} {d}\n", .{ e.word, e.count });
        defer gpa.free(line);
        try out.appendSlice(gpa, line);
    }

    // Write to stdout.
    var off: usize = 0;
    while (off < out.items.len) {
        off += try std.posix.write(std.posix.STDOUT_FILENO, out.items[off..]);
    }
}
```