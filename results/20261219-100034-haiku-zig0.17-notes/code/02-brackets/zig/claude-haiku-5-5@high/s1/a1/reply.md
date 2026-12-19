```zig
const std = @import("std");

fn process(line: []const u8, w: *std.Io.Writer, sc: []u8, scol: []usize) !void {
    var sp: usize = 0;
    var in_str = false;
    var str_col: usize = 0;
    var i: usize = 0;
    while (i < line.len) : (i += 1) {
        const c = line[i];
        const col = i + 1;
        if (in_str) {
            if (c == '\\') {
                // escape: skip the next character (if any)
                i += 1;
            } else if (c == '"') {
                in_str = false;
            }
            continue;
        }
        if (c == '"') {
            in_str = true;
            str_col = col;
        } else if (c == '(' or c == '[' or c == '{') {
            sc[sp] = c;
            scol[sp] = col;
            sp += 1;
        } else if (c == ')' or c == ']' or c == '}') {
            const want: u8 = switch (c) {
                ')' => '(',
                ']' => '[',
                else => '{',
            };
            if (sp == 0 or sc[sp - 1] != want) {
                try w.print("ERR {d} unexpected {c}\n", .{ col, c });
                return;
            }
            sp -= 1;
        }
    }
    if (in_str) {
        try w.print("ERR {d} unterminated string\n", .{str_col});
    } else if (sp > 0) {
        try w.print("ERR {d} unclosed {c}\n", .{ scol[0], sc[0] });
    } else {
        try w.writeAll("OK\n");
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

    const sc = try gpa.alloc(u8, 10005);
    const scol = try gpa.alloc(usize, 10005);

    var it = std.mem.splitScalar(u8, input, '\n');
    while (it.next()) |line| {
        // The final piece after the last newline is not a line.
        if (it.index == null and line.len == 0) break;
        try process(line, out, sc, scol);
    }
    try out.flush();
}
```