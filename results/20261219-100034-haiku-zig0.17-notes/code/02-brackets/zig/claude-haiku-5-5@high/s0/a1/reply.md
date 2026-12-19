```zig
const std = @import("std");

fn checkLine(out: *std.Io.Writer, line: []const u8, stc: []u8, stcol: []usize) !void {
    var sp: usize = 0;
    var in_str = false;
    var str_col: usize = 0;
    var i: usize = 0;
    while (i < line.len) {
        const c = line[i];
        const col = i + 1;
        if (in_str) {
            if (c == '\\') {
                i += 2;
                continue;
            }
            if (c == '"') in_str = false;
            i += 1;
        } else {
            switch (c) {
                '"' => {
                    in_str = true;
                    str_col = col;
                },
                '(', '[', '{' => {
                    stc[sp] = c;
                    stcol[sp] = col;
                    sp += 1;
                },
                ')', ']', '}' => {
                    const want: u8 = switch (c) {
                        ')' => '(',
                        ']' => '[',
                        else => '{',
                    };
                    if (sp == 0 or stc[sp - 1] != want) {
                        try out.print("ERR {d} unexpected {c}\n", .{ col, c });
                        return;
                    }
                    sp -= 1;
                },
                else => {},
            }
            i += 1;
        }
    }
    if (in_str) {
        try out.print("ERR {d} unterminated string\n", .{str_col});
    } else if (sp > 0) {
        try out.print("ERR {d} unclosed {c}\n", .{ stcol[0], stc[0] });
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

    var stc: [10005]u8 = undefined;
    var stcol: [10005]usize = undefined;

    var start: usize = 0;
    while (start < input.len) {
        const end = std.mem.indexOfScalarPos(u8, input, start, '\n') orelse input.len;
        const line = input[start..end];
        start = end + 1;
        try checkLine(out, line, &stc, &stcol);
    }
    try out.flush();
}
```