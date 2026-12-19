```zig
const std = @import("std");

const Item = struct {
    ch: u8,
    col: usize,
};

fn processLine(
    gpa: std.mem.Allocator,
    stack: *std.ArrayList(Item),
    line: []const u8,
    out: *std.Io.Writer,
) !void {
    stack.clearRetainingCapacity();
    var in_str = false;
    var str_col: usize = 0;
    var err = false;
    var i: usize = 0;
    while (i < line.len) {
        const c = line[i];
        if (in_str) {
            if (c == '\\') {
                i += 2;
                continue;
            }
            if (c == '"') in_str = false;
            i += 1;
            continue;
        }
        switch (c) {
            '"' => {
                in_str = true;
                str_col = i + 1;
            },
            '(', '[', '{' => try stack.append(gpa, .{ .ch = c, .col = i + 1 }),
            ')', ']', '}' => {
                const want: u8 = switch (c) {
                    ')' => '(',
                    ']' => '[',
                    else => '{',
                };
                if (stack.items.len == 0 or stack.items[stack.items.len - 1].ch != want) {
                    try out.print("ERR {d} unexpected {c}\n", .{ i + 1, c });
                    err = true;
                    break;
                }
                _ = stack.pop();
            },
            else => {},
        }
        i += 1;
    }
    if (err) return;
    if (in_str) {
        try out.print("ERR {d} unterminated string\n", .{str_col});
    } else if (stack.items.len > 0) {
        const top = stack.items[0];
        try out.print("ERR {d} unclosed {c}\n", .{ top.col, top.ch });
    } else {
        try out.writeAll("OK\n");
    }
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

    var stack: std.ArrayList(Item) = .empty;

    var start: usize = 0;
    while (start < input.len) {
        const end = std.mem.indexOfScalarPos(u8, input, start, '\n') orelse input.len;
        const line = input[start..end];
        try processLine(gpa, &stack, line, out);
        start = end + 1;
    }

    try out.flush();
}
```