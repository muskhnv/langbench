```zig
const std = @import("std");

const Stats = struct {
    cnt: usize = 0,
    all_int: bool = true,
    min: i64 = 0,
    max: i64 = 0,
    sum: i64 = 0,
    maxlen: usize = 0,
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

fn processValue(st: *Stats, v: []const u8) void {
    if (v.len > st.maxlen) st.maxlen = v.len;
    if (v.len == 0) return;
    st.cnt += 1;
    if (st.all_int) {
        if (parseIntStrict(v)) |x| {
            if (st.cnt == 1) {
                st.min = x;
                st.max = x;
            } else {
                st.min = @min(st.min, x);
                st.max = @max(st.max, x);
            }
            st.sum += x;
        } else {
            st.all_int = false;
        }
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

    var headers: std.ArrayList([]const u8) = .empty;
    var stats: std.ArrayList(Stats) = .empty;
    var header_done = false;
    var ncols: usize = 0;
    var cur: usize = 0;
    var scratch: std.ArrayList(u8) = .empty;

    const n = input.len;
    var pos: usize = 0;
    while (pos < n) {
        while (true) {
            var value: []const u8 = undefined;
            if (pos < n and input[pos] == '"') {
                scratch.clearRetainingCapacity();
                pos += 1;
                while (pos < n) {
                    const c = input[pos];
                    if (c == '"') {
                        if (pos + 1 < n and input[pos + 1] == '"') {
                            try scratch.append(gpa, '"');
                            pos += 2;
                        } else {
                            pos += 1;
                            break;
                        }
                    } else {
                        try scratch.append(gpa, c);
                        pos += 1;
                    }
                }
                value = scratch.items;
            } else {
                const start = pos;
                while (pos < n and input[pos] != ',' and input[pos] != '\n') pos += 1;
                value = input[start..pos];
            }

            var comma = false;
            if (pos < n) {
                if (input[pos] == ',') {
                    comma = true;
                    pos += 1;
                } else {
                    pos += 1; // newline
                }
            }

            if (!header_done) {
                try headers.append(gpa, try gpa.dupe(u8, value));
                if (!comma) {
                    header_done = true;
                    ncols = headers.items.len;
                    for (0..ncols) |_| try stats.append(gpa, .{});
                }
            } else {
                const col = cur % ncols;
                cur += 1;
                processValue(&stats.items[col], value);
            }

            if (!comma) break;
        }
    }

    for (0..ncols) |i| {
        const name = headers.items[i];
        const st = stats.items[i];
        if (st.cnt == 0) {
            try out.print("{s}: empty\n", .{name});
        } else if (st.all_int) {
            try out.print("{s}: int count={d} min={d} max={d} sum={d}\n", .{ name, st.cnt, st.min, st.max, st.sum });
        } else {
            try out.print("{s}: text count={d} maxlen={d}\n", .{ name, st.cnt, st.maxlen });
        }
    }
    try out.flush();
}
```