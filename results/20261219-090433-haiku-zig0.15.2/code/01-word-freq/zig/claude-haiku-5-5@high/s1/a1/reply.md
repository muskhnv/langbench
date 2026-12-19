```zig
const std = @import("std");

const Entry = struct {
    word: []const u8,
    count: usize,
};

fn lessEntry(_: void, a: Entry, b: Entry) bool {
    if (a.count != b.count) return a.count > b.count;
    return std.mem.lessThan(u8, a.word, b.word);
}

fn isLetter(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z');
}

pub fn main() !void {
    const page = std.heap.page_allocator;

    // Read all of stdin.
    var data: std.ArrayList(u8) = .empty;
    defer data.deinit(page);
    const stdin = std.fs.File.stdin();
    var chunk: [65536]u8 = undefined;
    while (true) {
        const n = try stdin.read(&chunk);
        if (n == 0) break;
        try data.appendSlice(page, chunk[0..n]);
    }

    const all = data.items;
    var first_end: usize = all.len;
    var rest_start: usize = all.len;
    if (std.mem.indexOfScalar(u8, all, '\n')) |nl| {
        first_end = nl;
        rest_start = nl + 1;
    }
    const first_line = std.mem.trim(u8, all[0..first_end], " \t\r\n");
    const k: usize = std.fmt.parseInt(usize, first_line, 10) catch 0;
    const text = all[rest_start..];

    var arena_state = std.heap.ArenaAllocator.init(page);
    defer arena_state.deinit();
    const arena = arena_state.allocator();

    var map = std.StringHashMap(usize).init(arena);
    defer map.deinit();

    var i: usize = 0;
    while (i < text.len) {
        if (isLetter(text[i])) {
            var j = i;
            while (j < text.len and isLetter(text[j])) j += 1;
            const len = j - i;
            const tmp = try arena.alloc(u8, len);
            for (text[i..j], 0..) |c, idx| {
                tmp[idx] = std.ascii.toLower(c);
            }
            if (map.getPtr(tmp)) |p| {
                p.* += 1;
            } else {
                try map.put(tmp, 1);
            }
            i = j;
        } else {
            i += 1;
        }
    }

    var entries: std.ArrayList(Entry) = .empty;
    var it = map.iterator();
    while (it.next()) |e| {
        try entries.append(arena, .{ .word = e.key_ptr.*, .count = e.value_ptr.* });
    }

    std.mem.sort(Entry, entries.items, {}, lessEntry);

    var out: std.ArrayList(u8) = .empty;
    const limit = @min(k, entries.items.len);
    for (entries.items[0..limit]) |e| {
        const line = try std.fmt.allocPrint(arena, "{s} {d}\n", .{ e.word, e.count });
        try out.appendSlice(arena, line);
    }

    try stdin.sync_dummy_placeholder_never_called();
}
```

Wait — I made an error at the end of that program: I wrote a nonexistent call instead of the output. Here is the corrected complete file:

```zig
const std = @import("std");

const Entry = struct {
    word: []const u8,
    count: usize,
};

fn lessEntry(_: void, a: Entry, b: Entry) bool {
    if (a.count != b.count) return a.count > b.count;
    return std.mem.lessThan(u8, a.word, b.word);
}

fn isLetter(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z');
}

pub fn main() !void {
    const page = std.heap.page_allocator;

    // Read all of stdin.
    var data: std.ArrayList(u8) = .empty;
    defer data.deinit(page);
    const stdin = std.fs.File.stdin();
    var chunk: [65536]u8 = undefined;
    while (true) {
        const n = try stdin.read(&chunk);
        if (n == 0) break;
        try data.appendSlice(page, chunk[0..n]);
    }

    const all = data.items;
    var first_end: usize = all.len;
    var rest_start: usize = all.len;
    if (std.mem.indexOfScalar(u8, all, '\n')) |nl| {
        first_end = nl;
        rest_start = nl + 1;
    }
    const first_line = std.mem.trim(u8, all[0..first_end], " \t\r\n");
    const k: usize = std.fmt.parseInt(usize, first_line, 10) catch 0;
    const text = all[rest_start..];

    var arena_state = std.heap.ArenaAllocator.init(page);
    defer arena_state.deinit();
    const arena = arena_state.allocator();

    var map = std.StringHashMap(usize).init(arena);
    defer map.deinit();

    var i: usize = 0;
    while (i < text.len) {
        if (isLetter(text[i])) {
            var j = i;
            while (j < text.len and isLetter(text[j])) j += 1;
            const len = j - i;
            const tmp = try arena.alloc(u8, len);
            for (text[i..j], 0..) |c, idx| {
                tmp[idx] = std.ascii.toLower(c);
            }
            if (map.getPtr(tmp)) |p| {
                p.* += 1;
            } else {
                try map.put(tmp, 1);
            }
            i = j;
        } else {
            i += 1;
        }
    }

    var entries: std.ArrayList(Entry) = .empty;
    var it = map.iterator();
    while (it.next()) |e| {
        try entries.append(arena, .{ .word = e.key_ptr.*, .count = e.value_ptr.* });
    }

    std.mem.sort(Entry, entries.items, {}, lessEntry);

    var out: std.ArrayList(u8) = .empty;
    const limit = @min(k, entries.items.len);
    for (entries.items[0..limit]) |e| {
        const line = try std.fmt.allocPrint(arena, "{s} {d}\n", .{ e.word, e.count });
        try out.appendSlice(arena, line);
    }

    try std.fs.File.stdout().writeAll(out.items);
}
```