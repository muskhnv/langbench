```zig
const std = @import("std");

const Item = struct {
    c: u8,
    col: usize,
};

fn emit(gpa: std.mem.Allocator, out: *std.ArrayList(u8), comptime fmt: []const u8, args: anytype) !void {
    const s = try std.fmt.allocPrint(gpa, fmt, args);
    defer gpa.free(s);
    try out.appendSlice(gpa, s);
}

fn processLine(gpa: std.mem.Allocator, line: []const u8, out: *std.ArrayList(u8)) !void {
    var stack = std.ArrayList(Item).empty;
    defer stack.deinit(gpa);

    var i: usize = 0;
    while (i < line.len) {
        const c = line[i];
        if (c == '"') {
            const scol = i + 1;
            i += 1;
            var closed = false;
            while (i < line.len) {
                if (line[i] == '\\') {
                    i += 2;
                    continue;
                }
                if (line[i] == '"') {
                    closed = true;
                    i += 1;
                    break;
                }
                i += 1;
            }
            if (!closed) {
                try emit(gpa, out, "ERR {d} unterminated string\n", .{scol});
                return;
            }
            continue;
        }

        if (c == '(' or c == '[' or c == '{') {
            try stack.append(gpa, .{ .c = c, .col = i + 1 });
        } else if (c == ')' or c == ']' or c == '}') {
            const expected: u8 = switch (c) {
                ')' => '(',
                ']' => '[',
                else => '{',
            };
            if (stack.items.len == 0 or stack.items[stack.items.len - 1].c != expected) {
                try emit(gpa, out, "ERR {d} unexpected {c}\n", .{ i + 1, c });
                return;
            }
            _ = stack.pop();
        }
        i += 1;
    }

    if (stack.items.len > 0) {
        const first = stack.items[0];
        try emit(gpa, out, "ERR {d} unclosed {c}\n", .{ first.col, first.c });
    } else {
        try emit(gpa, out, "OK\n", .{});
    }
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;

    var input = std.ArrayList(u8).empty;
    defer input.deinit(gpa);

    const stdin = std.fs.File.stdin();
    var buf: [65536]u8 = undefined;
    while (true) {
        const n = try stdin.read(&buf);
        if (n == 0) break;
        try input.appendSlice(gpa, buf[0..n]);
    }

    var out = std.ArrayList(u8).empty;
    defer out.deinit(gpa);

    const data = input.items;
    var start: usize = 0;
    while (start < data.len) {
        var end = start;
        while (end < data.len and data[end] != '\n') end += 1;
        const line = data[start..end];
        try processLine(gpa, line, &out);
        start = end + 1;
    }

    try std.fs.File.stdout().writeAll(out.items);
}
```