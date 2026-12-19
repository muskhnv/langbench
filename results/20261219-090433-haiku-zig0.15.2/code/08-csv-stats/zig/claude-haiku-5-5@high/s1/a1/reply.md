```zig
const std = @import("std");

const Col = struct {
    count: usize = 0,
    allint: bool = true,
    min: i64 = 0,
    max: i64 = 0,
    sum: i64 = 0,
    maxlen: usize = 0,
};

fn parseInt(s: []const u8) ?i64 {
    if (s.len == 0) return null;
    var idx: usize = 0;
    var neg = false;
    if (s[0] == '-') {
        neg = true;
        idx = 1;
    }
    if (idx >= s.len) return null;
    var val: i64 = 0;
    while (idx < s.len) : (idx += 1) {
        const c = s[idx];
        if (c < '0' or c > '9') return null;
        val = val * 10 + @as(i64, c - '0');
    }
    return if (neg) -val else val;
}

fn update(c: *Col, v: []const u8) void {
    if (v.len == 0) return;
    c.count += 1;
    if (v.len > c.maxlen) c.maxlen = v.len;
    if (c.allint) {
        if (parseInt(v)) |x| {
            if (c.count == 1) {
                c.min = x;
                c.max = x;
                c.sum = x;
            } else {
                if (x < c.min) c.min = x;
                if (x > c.max) c.max = x;
                c.sum += x;
            }
        } else {
            c.allint = false;
        }
    }
}

pub fn main() !void {
    var arena_state = std.heap.ArenaAllocator.init(std.heap.page_allocator);
    defer arena_state.deinit();
    const alloc = arena_state.allocator();

    var data: std.ArrayList(u8) = .empty;
    var chunk: [65536]u8 = undefined;
    const stdin = std.fs.File.stdin();
    while (true) {
        const n = try stdin.read(&chunk);
        if (n == 0) break;
        try data.appendSlice(alloc, chunk[0..n]);
    }
    const buf = data.items;

    var i: usize = 0;
    var field: std.ArrayList(u8) = .empty;
    var headers: std.ArrayList([]const u8) = .empty;
    var cols: std.ArrayList(Col) = .empty;
    var first = true;

    while (i < buf.len) {
        var col_idx: usize = 0;
        while (true) {
            field.clearRetainingCapacity();
            if (i < buf.len and buf[i] == '"') {
                i += 1;
                while (i < buf.len) {
                    if (buf[i] == '"') {
                        if (i + 1 < buf.len and buf[i + 1] == '"') {
                            try field.append(alloc, '"');
                            i += 2;
                        } else {
                            i += 1;
                            break;
                        }
                    } else {
                        try field.append(alloc, buf[i]);
                        i += 1;
                    }
                }
            } else {
                while (i < buf.len and buf[i] != ',' and buf[i] != '\n') {
                    try field.append(alloc, buf[i]);
                    i += 1;
                }
            }
            // skip any stray characters until separator
            while (i < buf.len and buf[i] != ',' and buf[i] != '\n') i += 1;
            const at_end_of_record = i >= buf.len or buf[i] == '\n';

            if (first) {
                try headers.append(alloc, try alloc.dupe(u8, field.items));
                try cols.append(alloc, .{});
            } else if (col_idx < cols.items.len) {
                update(&cols.items[col_idx], field.items);
            }
            col_idx += 1;

            if (i < buf.len) i += 1;
            if (at_end_of_record) break;
        }
        first = false;
    }

    var out_buf: [8192]u8 = undefined;
    var fw = std.fs.File.stdout().writer(&out_buf);
    const w = &fw.interface;

    for (cols.items, 0..) |c, j| {
        const name = headers.items[j];
        if (c.count == 0) {
            try w.print("{s}: empty\n", .{name});
        } else if (c.allint) {
            try w.print("{s}: int count={d} min={d} max={d} sum={d}\n", .{ name, c.count, c.min, c.max, c.sum });
        } else {
            try w.print("{s}: text count={d} maxlen={d}\n", .{ name, c.count, c.maxlen });
        }
    }
    try w.flush();
}
```