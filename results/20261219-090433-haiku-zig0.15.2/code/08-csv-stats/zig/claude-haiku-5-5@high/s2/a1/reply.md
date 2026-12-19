```zig
const std = @import("std");

const Stat = struct {
    header: []const u8 = "",
    nonempty: usize = 0,
    all_int: bool = true,
    min: i64 = std.math.maxInt(i64),
    max: i64 = std.math.minInt(i64),
    sum: i64 = 0,
    maxlen: usize = 0,
};

fn parseInt(v: []const u8) ?i64 {
    var i: usize = 0;
    var neg = false;
    if (v[0] == '-') {
        neg = true;
        i = 1;
    }
    if (i >= v.len) return null;
    var x: i64 = 0;
    while (i < v.len) : (i += 1) {
        const c = v[i];
        if (c < '0' or c > '9') return null;
        x = x * 10 + @as(i64, c - '0');
    }
    return if (neg) -x else x;
}

fn update(s: *Stat, v: []const u8) void {
    if (v.len == 0) return;
    s.nonempty += 1;
    if (v.len > s.maxlen) s.maxlen = v.len;
    if (s.all_int) {
        if (parseInt(v)) |x| {
            if (x < s.min) s.min = x;
            if (x > s.max) s.max = x;
            s.sum += x;
        } else {
            s.all_int = false;
        }
    }
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;

    var input: std.ArrayList(u8) = .empty;
    var chunk: [65536]u8 = undefined;
    const stdin = std.fs.File.stdin();
    while (true) {
        const n = try stdin.read(&chunk);
        if (n == 0) break;
        try input.appendSlice(gpa, chunk[0..n]);
    }
    const buf = input.items;

    var stats: std.ArrayList(Stat) = .empty;
    var val: std.ArrayList(u8) = .empty;
    var pos: usize = 0;
    var header_done = false;

    while (pos < buf.len) {
        var col: usize = 0;
        while (true) {
            val.clearRetainingCapacity();
            if (pos < buf.len and buf[pos] == '"') {
                pos += 1;
                while (pos < buf.len) {
                    if (buf[pos] == '"') {
                        if (pos + 1 < buf.len and buf[pos + 1] == '"') {
                            try val.append(gpa, '"');
                            pos += 2;
                        } else {
                            pos += 1;
                            break;
                        }
                    } else {
                        try val.append(gpa, buf[pos]);
                        pos += 1;
                    }
                }
            } else {
                const start = pos;
                while (pos < buf.len and buf[pos] != ',' and buf[pos] != '\n') pos += 1;
                try val.appendSlice(gpa, buf[start..pos]);
            }

            if (!header_done) {
                const h = try gpa.dupe(u8, val.items);
                try stats.append(gpa, .{ .header = h });
            } else if (col < stats.items.len) {
                update(&stats.items[col], val.items);
            }
            col += 1;

            if (pos >= buf.len) break;
            const c = buf[pos];
            pos += 1;
            if (c == '\n') break;
        }
        header_done = true;
    }

    var out: std.ArrayList(u8) = .empty;
    for (stats.items) |s| {
        var line: []u8 = undefined;
        if (s.nonempty == 0) {
            line = try std.fmt.allocPrint(gpa, "{s}: empty\n", .{s.header});
        } else if (s.all_int) {
            line = try std.fmt.allocPrint(gpa, "{s}: int count={d} min={d} max={d} sum={d}\n", .{ s.header, s.nonempty, s.min, s.max, s.sum });
        } else {
            line = try std.fmt.allocPrint(gpa, "{s}: text count={d} maxlen={d}\n", .{ s.header, s.nonempty, s.maxlen });
        }
        try out.appendSlice(gpa, line);
    }

    try std.fs.File.stdout().writeAll(out.items);
}
```