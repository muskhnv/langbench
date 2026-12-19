```zig
const std = @import("std");

const Col = struct {
    name: []const u8 = "",
    n: u64 = 0,
    all_int: bool = true,
    min: i64 = std.math.maxInt(i64),
    max: i64 = std.math.minInt(i64),
    sum: i64 = 0,
    maxlen: usize = 0,
};

fn parseInt(s: []const u8) ?i64 {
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

fn update(c: *Col, v: []const u8) void {
    if (v.len > c.maxlen) c.maxlen = v.len;
    if (v.len == 0) return;
    c.n += 1;
    if (c.all_int) {
        if (parseInt(v)) |x| {
            if (x < c.min) c.min = x;
            if (x > c.max) c.max = x;
            c.sum += x;
        } else {
            c.all_int = false;
        }
    }
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;

    var data: std.ArrayList(u8) = .empty;
    var chunk: [65536]u8 = undefined;
    while (true) {
        const k = try std.fs.File.stdin().read(&chunk);
        if (k == 0) break;
        try data.appendSlice(gpa, chunk[0..k]);
    }

    const d = data.items;
    const n = d.len;

    var cols: std.ArrayList(Col) = .empty;
    var field: std.ArrayList(u8) = .empty;
    var i: usize = 0;
    var col: usize = 0;
    var in_header = true;

    if (n > 0) {
        while (true) {
            field.clearRetainingCapacity();
            if (i < n and d[i] == '"') {
                i += 1;
                while (true) {
                    if (i >= n) break;
                    if (d[i] == '"') {
                        if (i + 1 < n and d[i + 1] == '"') {
                            try field.append(gpa, '"');
                            i += 2;
                        } else {
                            i += 1;
                            break;
                        }
                    } else {
                        try field.append(gpa, d[i]);
                        i += 1;
                    }
                }
                while (i < n and d[i] != ',' and d[i] != '\n') {
                    try field.append(gpa, d[i]);
                    i += 1;
                }
            } else {
                while (i < n and d[i] != ',' and d[i] != '\n') {
                    try field.append(gpa, d[i]);
                    i += 1;
                }
            }

            // complete field
            const v = field.items;
            if (in_header) {
                const name = try gpa.dupe(u8, v);
                try cols.append(gpa, .{ .name = name });
            } else if (col < cols.items.len) {
                update(&cols.items[col], v);
            }
            col += 1;

            if (i >= n) {
                // end of record
                in_header = false;
                col = 0;
                break;
            }
            if (d[i] == ',') {
                i += 1;
                continue;
            }
            // newline
            i += 1;
            in_header = false;
            col = 0;
            if (i >= n) break;
        }
    }

    var stdout_buf: [8192]u8 = undefined;
    var fw = std.fs.File.stdout().writer(&stdout_buf);
    const w = &fw.interface;

    for (cols.items) |c| {
        if (c.n == 0) {
            try w.print("{s}: empty\n", .{c.name});
        } else if (c.all_int) {
            try w.print("{s}: int count={d} min={d} max={d} sum={d}\n", .{ c.name, c.n, c.min, c.max, c.sum });
        } else {
            try w.print("{s}: text count={d} maxlen={d}\n", .{ c.name, c.n, c.maxlen });
        }
    }
    try w.flush();
}
```