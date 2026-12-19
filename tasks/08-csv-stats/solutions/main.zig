const std = @import("std");

const Col = struct {
    name: []const u8,
    count: u64 = 0,
    all_int: bool = true,
    min: i64 = std.math.maxInt(i64),
    max: i64 = std.math.minInt(i64),
    sum: i64 = 0,
    maxlen: usize = 0,
};

/// Returns the value if `s` matches `^-?[0-9]+$`.
fn parseInt(s: []const u8) ?i64 {
    var i: usize = 0;
    var neg = false;
    if (s.len > 0 and s[0] == '-') {
        neg = true;
        i = 1;
    }
    if (i == s.len) return null;
    var v: i64 = 0;
    while (i < s.len) : (i += 1) {
        if (!std.ascii.isDigit(s[i])) return null;
        v = v *% 10 +% (s[i] - '0');
    }
    return if (neg) -%v else v;
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.gpa;

    var in_buf: [64 * 1024]u8 = undefined;
    var stdin = std.Io.File.stdin().reader(io, &in_buf);
    const data = try stdin.interface.allocRemaining(gpa, .unlimited);
    defer gpa.free(data);

    var cols: std.ArrayList(Col) = .empty;
    defer cols.deinit(gpa);
    var names: std.ArrayList(u8) = .empty; // backing store for unquoted header names
    defer names.deinit(gpa);
    var name_spans: std.ArrayList([2]usize) = .empty;
    defer name_spans.deinit(gpa);
    var buf: std.ArrayList(u8) = .empty; // scratch for unquoting
    defer buf.deinit(gpa);

    var record: usize = 0;
    var c: usize = 0; // field index within the record
    var i: usize = 0;
    const n = data.len;
    while (i < n) {
        // Read one field.
        var value: []const u8 = undefined;
        if (data[i] == '"') {
            i += 1;
            buf.clearRetainingCapacity();
            while (true) {
                if (data[i] == '"') {
                    if (i + 1 < n and data[i + 1] == '"') {
                        try buf.append(gpa, '"');
                        i += 2;
                    } else {
                        i += 1;
                        break;
                    }
                } else {
                    try buf.append(gpa, data[i]);
                    i += 1;
                }
            }
            value = buf.items;
        } else {
            const j = std.mem.indexOfAnyPos(u8, data, i, ",\n") orelse n;
            value = data[i..j];
            i = j;
        }

        var fields_here: usize = 1;
        const at_end = i >= n;
        const comma = !at_end and data[i] == ',';
        if (comma) {
            i += 1;
            if (i == n) fields_here = 2; // trailing comma at EOF: one more empty field
        }

        for (0..fields_here) |f| {
            const v = if (f == 0) value else "";
            if (record == 0) {
                const start = names.items.len;
                try names.appendSlice(gpa, v);
                try name_spans.append(gpa, .{ start, names.items.len });
                try cols.append(gpa, .{ .name = "" });
            } else if (c < cols.items.len and v.len > 0) {
                const col = &cols.items[c];
                col.count += 1;
                col.maxlen = @max(col.maxlen, v.len);
                if (col.all_int) {
                    if (parseInt(v)) |x| {
                        col.min = @min(col.min, x);
                        col.max = @max(col.max, x);
                        col.sum +%= x;
                    } else col.all_int = false;
                }
            }
            c += 1;
        }

        if (at_end) break;
        if (comma) continue;
        // newline: end of record
        i += 1;
        record += 1;
        c = 0;
    }

    var out_buf: [64 * 1024]u8 = undefined;
    var stdout = std.Io.File.stdout().writer(io, &out_buf);
    const w = &stdout.interface;
    for (cols.items, name_spans.items) |col, span| {
        const name = names.items[span[0]..span[1]];
        if (col.count == 0) {
            try w.print("{s}: empty\n", .{name});
        } else if (col.all_int) {
            try w.print("{s}: int count={d} min={d} max={d} sum={d}\n", .{ name, col.count, col.min, col.max, col.sum });
        } else {
            try w.print("{s}: text count={d} maxlen={d}\n", .{ name, col.count, col.maxlen });
        }
    }
    try w.flush();
}
