```zig
const std = @import("std");

const Item = struct {
    open: u8,
    close: u8,
    col: usize,
};

fn closerFor(c: u8) ?u8 {
    return switch (c) {
        '(' => ')',
        '[' => ']',
        '{' => '}',
        else => null,
    };
}

fn isCloser(c: u8) bool {
    return c == ')' or c == ']' or c == '}';
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;

    var input: std.ArrayList(u8) = .empty;
    defer input.deinit(gpa);

    var buf: [65536]u8 = undefined;
    while (true) {
        const n = std.posix.read(std.posix.STDIN_FILENO, &buf) catch break;
        if (n == 0) break;
        try input.appendSlice(gpa, buf[0..n]);
    }

    var out: std.ArrayList(u8) = .empty;
    defer out.deinit(gpa);

    var stack: std.ArrayList(Item) = .empty;
    defer stack.deinit(gpa);

    const items = input.items;
    var start: usize = 0;
    while (start < items.len) {
        const end = std.mem.indexOfScalarPos(u8, items, start, '\n') orelse items.len;
        const line = items[start..end];
        start = end + 1;

        stack.clearRetainingCapacity();
        var i: usize = 0;
        var done = false;

        while (i < line.len) {
            const ch = line[i];
            const col = i + 1;
            if (ch == '"') {
                const open_col = col;
                i += 1;
                var terminated = false;
                while (i < line.len) {
                    const c = line[i];
                    if (c == '\\') {
                        if (i + 1 < line.len) {
                            i += 2;
                            continue;
                        } else {
                            i += 1;
                            break;
                        }
                    }
                    if (c == '"') {
                        terminated = true;
                        i += 1;
                        break;
                    }
                    i += 1;
                }
                if (!terminated) {
                    const msg = try std.fmt.allocPrint(gpa, "ERR {d} unterminated string\n", .{open_col});
                    defer gpa.free(msg);
                    try out.appendSlice(gpa, msg);
                    done = true;
                    break;
                }
                continue;
            }
            if (closerFor(ch)) |cl| {
                try stack.append(gpa, .{ .open = ch, .close = cl, .col = col });
            } else if (isCloser(ch)) {
                var ok = false;
                if (stack.items.len > 0) {
                    const top = stack.items[stack.items.len - 1];
                    if (top.close == ch) ok = true;
                }
                if (!ok) {
                    const msg = try std.fmt.allocPrint(gpa, "ERR {d} unexpected {c}\n", .{ col, ch });
                    defer gpa.free(msg);
                    try out.appendSlice(gpa, msg);
                    done = true;
                    break;
                }
                _ = stack.pop();
            }
            i += 1;
        }

        if (!done) {
            if (stack.items.len > 0) {
                const first = stack.items[0];
                const msg = try std.fmt.allocPrint(gpa, "ERR {d} unclosed {c}\n", .{ first.col, first.open });
                defer gpa.free(msg);
                try out.appendSlice(gpa, msg);
            } else {
                try out.appendSlice(gpa, "OK\n");
            }
        }
    }

    var off: usize = 0;
    while (off < out.items.len) {
        const w = try std.posix.write(std.posix.STDOUT_FILENO, out.items[off..]);
        if (w == 0) break;
        off += w;
    }
}
```