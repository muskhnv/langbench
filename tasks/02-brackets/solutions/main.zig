const std = @import("std");

const Open = struct { ch: u8, col: usize };

fn check(line: []const u8, stack: *std.ArrayList(Open), gpa: std.mem.Allocator, w: *std.Io.Writer) !void {
    stack.clearRetainingCapacity();
    var in_str = false;
    var esc = false;
    var str_col: usize = 0;
    for (line, 1..) |ch, col| {
        if (in_str) {
            if (esc) {
                esc = false;
            } else if (ch == '\\') {
                esc = true;
            } else if (ch == '"') {
                in_str = false;
            }
            continue;
        }
        switch (ch) {
            '"' => {
                in_str = true;
                str_col = col;
            },
            '(', '[', '{' => try stack.append(gpa, .{ .ch = ch, .col = col }),
            ')', ']', '}' => {
                const want: u8 = switch (ch) {
                    ')' => '(',
                    ']' => '[',
                    else => '{',
                };
                if (stack.items.len == 0 or stack.items[stack.items.len - 1].ch != want) {
                    return w.print("ERR {d} unexpected {c}\n", .{ col, ch });
                }
                _ = stack.pop();
            },
            else => {},
        }
    }
    if (in_str) return w.print("ERR {d} unterminated string\n", .{str_col});
    if (stack.items.len > 0) return w.print("ERR {d} unclosed {c}\n", .{ stack.items[0].col, stack.items[0].ch });
    try w.writeAll("OK\n");
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.gpa;

    var in_buf: [64 * 1024]u8 = undefined;
    var stdin = std.Io.File.stdin().reader(io, &in_buf);
    const data = try stdin.interface.allocRemaining(gpa, .unlimited);
    defer gpa.free(data);

    var out_buf: [64 * 1024]u8 = undefined;
    var stdout = std.Io.File.stdout().writer(io, &out_buf);
    const w = &stdout.interface;

    var stack: std.ArrayList(Open) = .empty;
    defer stack.deinit(gpa);

    // Split on '\n'; a final empty piece (after a trailing newline) is not a line.
    const body = if (data.len > 0 and data[data.len - 1] == '\n') data[0 .. data.len - 1] else data;
    if (data.len > 0) {
        var it = std.mem.splitScalar(u8, body, '\n');
        while (it.next()) |line| try check(line, &stack, gpa, w);
    }
    try w.flush();
}
