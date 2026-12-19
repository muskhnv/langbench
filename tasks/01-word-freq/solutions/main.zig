const std = @import("std");

const Entry = struct { word: []const u8, count: u32 };

fn better(_: void, a: Entry, b: Entry) bool {
    if (a.count != b.count) return a.count > b.count;
    return std.mem.lessThan(u8, a.word, b.word);
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.gpa;

    var in_buf: [64 * 1024]u8 = undefined;
    var stdin = std.Io.File.stdin().reader(io, &in_buf);
    const data = try stdin.interface.allocRemaining(gpa, .unlimited);
    defer gpa.free(data);

    const nl = std.mem.indexOfScalar(u8, data, '\n') orelse data.len;
    const k = try std.fmt.parseInt(usize, std.mem.trim(u8, data[0..nl], " \t\r"), 10);
    const text = data[@min(nl + 1, data.len)..];

    var counts: std.StringHashMapUnmanaged(u32) = .empty;
    defer counts.deinit(gpa);

    var i: usize = 0;
    while (i < text.len) {
        if (!std.ascii.isAlphabetic(text[i])) {
            i += 1;
            continue;
        }
        const start = i;
        while (i < text.len and std.ascii.isAlphabetic(text[i])) : (i += 1) {
            text[i] = std.ascii.toLower(text[i]);
        }
        const gop = try counts.getOrPut(gpa, text[start..i]);
        if (gop.found_existing) gop.value_ptr.* += 1 else gop.value_ptr.* = 1;
    }

    const entries = try gpa.alloc(Entry, counts.count());
    defer gpa.free(entries);
    var it = counts.iterator();
    var n: usize = 0;
    while (it.next()) |kv| : (n += 1) {
        entries[n] = .{ .word = kv.key_ptr.*, .count = kv.value_ptr.* };
    }
    std.mem.sort(Entry, entries, {}, better);

    var out_buf: [64 * 1024]u8 = undefined;
    var stdout = std.Io.File.stdout().writer(io, &out_buf);
    const w = &stdout.interface;
    for (entries[0..@min(k, entries.len)]) |e| {
        try w.print("{s} {d}\n", .{ e.word, e.count });
    }
    try w.flush();
}
