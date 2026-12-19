```zig
const std = @import("std");

const Stats = struct {
    count: usize,
    all_int: bool,
    min: i64,
    max: i64,
    sum: i64,
    maxlen: usize,
};

fn parseIntStrict(s: []const u8) ?i64 {
    if (s.len == 0) return null;
    var i: usize = 0;
    var neg = false;
    if (s[0] == '-') {
        neg = true;
        i = 1;
    }
    if (i >= s.len) return null;
    var v: i64 = 0;
    while (i < s.len) : (i += 1) {
        const c = s[i];
        if (c < '0' or c > '9') return null;
        v = v * 10 + @as(i64, c - '0');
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

    const n = input.len;
    if (n == 0) {
        try out.flush();
        return;
    }

    var vals: std.ArrayList([]const u8) = .empty;
    var k: usize = 0;
    var pos: usize = 0;

    while (true) {
        var val: []const u8 = undefined;
        if (pos < n and input[pos] == '"') {
            var buf: std.ArrayList(u8) = .empty;
            pos += 1;
            while (pos < n) {
                if (input[pos] == '"') {
                    if (pos + 1 < n and input[pos + 1] == '"') {
                        try buf.append(gpa, '"');
                        pos += 2;
                    } else {
                        pos += 1;
                        break;
                    }
                } else {
                    try buf.append(gpa, input[pos]);
                    pos += 1;
                }
            }
            val = buf.items;
        } else {
            const start = pos;
            while (pos < n and input[pos] != ',' and input[pos] != '\n') pos += 1;
            val = input[start..pos];
        }
        try vals.append(gpa, val);
        if (pos < n and input[pos] == ',') {
            pos += 1;
            continue;
        }
        // end of record
        if (k == 0) k = vals.items.len;
        if (pos < n and input[pos] == '\n') pos += 1;
        if (pos >= n) break;
    }

    if (k == 0) {
        try out.flush();
        return;
    }

    const stats = try gpa.alloc(Stats, k);
    for (stats) |*s| {
        s.* = .{
            .count = 0,
            .all_int = true,
            .min = std.math.maxInt(i64),
            .max = std.math.minInt(i64),
            .sum = 0,
            .maxlen = 0,
        };
    }

    var i: usize = k;
    while (i < vals.items.len) : (i += 1) {
        const col = i % k;
        const v = vals.items[i];
        const s = &stats[col];
        if (v.len > s.maxlen) s.maxlen = v.len;
        if (v.len == 0) continue;
        s.count += 1;
        if (s.all_int) {
            if (parseIntStrict(v)) |x| {
                if (x < s.min) s.min = x;
                if (x > s.max) s.max = x;
                s.sum += x;
            } else {
                s.all_int = false;
            }
        }
    }

    for (0..k) |c| {
        const name = vals.items[c];
        const s = stats[c];
        if (s.count == 0) {
            try out.print("{s}: empty\n", .{name});
        } else if (s.all_int) {
            try out.print("{s}: int count={d} min={d} max={d} sum={d}\n", .{ name, s.count, s.min, s.max, s.sum });
        } else {
            try out.print("{s}: text count={d} maxlen={d}\n", .{ name, s.count, s.maxlen });
        }
    }

    try out.flush();
}
```