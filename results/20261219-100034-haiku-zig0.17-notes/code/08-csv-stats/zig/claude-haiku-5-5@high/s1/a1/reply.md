```zig
const std = @import("std");

const Col = struct {
    header: []const u8,
    count: usize = 0,
    all_int: bool = true,
    min: i64 = 0,
    max: i64 = 0,
    sum: i64 = 0,
    maxlen: usize = 0,
};

fn parseIntVal(s: []const u8) ?i64 {
    var idx: usize = 0;
    var neg = false;
    if (s.len > 0 and s[0] == '-') {
        neg = true;
        idx = 1;
    }
    if (idx >= s.len) return null;
    var v: i64 = 0;
    for (s[idx..]) |ch| {
        if (ch < '0' or ch > '9') return null;
        v = v * 10 + @as(i64, ch - '0');
    }
    return if (neg) -v else v;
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

    var cols: std.ArrayList(Col) = .empty;
    var buf: std.ArrayList(u8) = .empty;

    const n = input.len;
    var i: usize = 0;
    var first = true;

    while (i < n) {
        var col: usize = 0;
        while (true) {
            buf.clearRetainingCapacity();
            if (i < n and input[i] == '"') {
                i += 1;
                while (i < n) {
                    if (input[i] == '"') {
                        if (i + 1 < n and input[i + 1] == '"') {
                            try buf.append(gpa, '"');
                            i += 2;
                        } else {
                            i += 1;
                            break;
                        }
                    } else {
                        try buf.append(gpa, input[i]);
                        i += 1;
                    }
                }
            } else {
                while (i < n and input[i] != ',' and input[i] != '\n') : (i += 1) {
                    try buf.append(gpa, input[i]);
                }
            }
            const val = buf.items;
            const at_end = i >= n or input[i] == '\n';
            if (i < n) i += 1;

            if (first) {
                try cols.append(gpa, .{ .header = try gpa.dupe(u8, val) });
            } else if (col < cols.items.len) {
                const c = &cols.items[col];
                if (val.len > 0) {
                    c.count += 1;
                    if (c.all_int) {
                        if (parseIntVal(val)) |v| {
                            if (c.count == 1) {
                                c.min = v;
                                c.max = v;
                            } else {
                                c.min = @min(c.min, v);
                                c.max = @max(c.max, v);
                            }
                            c.sum += v;
                        } else {
                            c.all_int = false;
                        }
                    }
                }
                c.maxlen = @max(c.maxlen, val.len);
            }
            col += 1;
            if (at_end) break;
        }
        first = false;
    }

    for (cols.items) |c| {
        if (c.count == 0) {
            try out.print("{s}: empty\n", .{c.header});
        } else if (c.all_int) {
            try out.print("{s}: int count={d} min={d} max={d} sum={d}\n", .{ c.header, c.count, c.min, c.max, c.sum });
        } else {
            try out.print("{s}: text count={d} maxlen={d}\n", .{ c.header, c.count, c.maxlen });
        }
    }
    try out.flush();
}
```