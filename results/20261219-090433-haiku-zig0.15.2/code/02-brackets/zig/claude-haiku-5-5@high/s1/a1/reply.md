```zig
const std = @import("std");

const Open = struct {
    c: u8,
    col: usize,
};

fn matchingOpen(close: u8) u8 {
    return switch (close) {
        ')' => '(',
        ']' => '[',
        '}' => '{',
        else => 0,
    };
}

fn emitLine(gpa: std.mem.Allocator, out: *std.ArrayList(u8), comptime fmt: []const u8, args: anytype) !void {
    const s = try std.fmt.allocPrint(gpa, fmt, args);
    defer gpa.free(s);
    try out.appendSlice(gpa, s);
}

fn processLine(gpa: std.mem.Allocator, line: []const u8, out: *std.ArrayList(u8)) !void {
    var stack: std.ArrayList(Open) = .empty;
    defer stack.deinit(gpa);

    var i: usize = 0;
    while (i < line.len) {
        const c = line[i];
        const col = i + 1;

        if (c == '"') {
            var j = i + 1;
            var closed = false;
            while (j < line.len) {
                if (line[j] == '\\') {
                    j += 2;
                    continue;
                }
                if (line[j] == '"') {
                    closed = true;
                    break;
                }
                j += 1;
            }
            if (!closed) {
                try emitLine(gpa, out, "ERR {d} unterminated string\n", .{col});
                return;
            }
            i = j + 1;
            continue;
        }

        if (c == '(' or c == '[' or c == '{') {
            try stack.append(gpa, .{ .c = c, .col = col });
        } else if (c == ')' or c == ']' or c == '}') {
            const want = matchingOpen(c);
            if (stack.items.len == 0 or stack.items[stack.items.len - 1].c != want) {
                try emitLine(gpa, out, "ERR {d} unexpected {c}\n", .{ col, c });
                return;
            }
            _ = stack.pop();
        }
        i += 1;
    }

    if (stack.items.len > 0) {
        const first = stack.items[0];
        try emitLine(gpa, out, "ERR {d} unclosed {c}\n", .{ first.col, first.c });
    } else {
        try out.appendSlice(gpa, "OK\n");
    }
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;

    var input: std.ArrayList(u8) = .empty;
    defer input.deinit(gpa);

    var chunk: [65536]u8 = undefined;
    const stdin = std.fs.File.stdin();
    while (true) {
        const n = try stdin.read(&chunk);
        if (n == 0) break;
        try input.appendSlice(gpa, chunk[0..n]);
    }

    var out: std.ArrayList(u8) = .empty;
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