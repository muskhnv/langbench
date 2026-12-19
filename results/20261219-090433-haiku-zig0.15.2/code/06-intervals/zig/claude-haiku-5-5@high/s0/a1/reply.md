## Approach

1. Read all of stdin and parse integers manually, handling negative values.
2. Sort the intervals by their left endpoint.
3. Sweep through the sorted list, keeping a current merged interval. If the next interval's `l` is at most the current `r`, the two overlap or touch, so extend `r` to the maximum of the two. Otherwise, emit the current interval and start a new one.
4. Print the count, each merged interval, and the total length.

The total length is at most 2·10^18, which fits in `i64`. For `n = 0` the program prints `0` followed by `0`.

I used `readToEndAlloc` and `File.writeAll` with `Io.Writer.Allocating` for output, since these are the Zig 0.15 I/O APIs I'm confident about. I have not compiled this.

```zig
const std = @import("std");

const Interval = struct {
    l: i64,
    r: i64,
};

fn readInt(data: []const u8, pos: *usize) i64 {
    var p = pos.*;
    while (p < data.len and !(data[p] == '-' or (data[p] >= '0' and data[p] <= '9'))) p += 1;
    var neg = false;
    if (p < data.len and data[p] == '-') {
        neg = true;
        p += 1;
    }
    var v: i64 = 0;
    while (p < data.len and data[p] >= '0' and data[p] <= '9') {
        v = v * 10 + @as(i64, data[p] - '0');
        p += 1;
    }
    pos.* = p;
    return if (neg) -v else v;
}

fn lessThan(_: void, a: Interval, b: Interval) bool {
    return a.l < b.l;
}

pub fn main() !void {
    const alloc = std.heap.page_allocator;
    const stdin = std.fs.File.stdin();
    const data = try stdin.readToEndAlloc(alloc, 1 << 27);
    defer alloc.free(data);

    var pos: usize = 0;
    const n_raw = readInt(data, &pos);
    const n: usize = if (n_raw < 0) 0 else @intCast(n_raw);

    const items = try alloc.alloc(Interval, n);
    defer alloc.free(items);

    for (items) |*it| {
        it.l = readInt(data, &pos);
        it.r = readInt(data, &pos);
    }

    std.mem.sort(Interval, items, {}, lessThan);

    var merged: std.ArrayList(Interval) = .empty;
    defer merged.deinit(alloc);

    if (n > 0) {
        var cur = items[0];
        for (items[1..]) |it| {
            if (it.l <= cur.r) {
                if (it.r > cur.r) cur.r = it.r;
            } else {
                try merged.append(alloc, cur);
                cur = it;
            }
        }
        try merged.append(alloc, cur);
    }

    var total: i64 = 0;
    for (merged.items) |m| {
        total += m.r - m.l;
    }

    var aw: std.Io.Writer.Allocating = .init(alloc);
    defer aw.deinit();
    const w = &aw.writer;

    try w.print("{d}\n", .{merged.items.len});
    for (merged.items) |m| {
        try w.print("{d} {d}\n", .{ m.l, m.r });
    }
    try w.print("{d}\n", .{total});

    try stdin.writeAll("");
    try std.fs.File.stdout().writeAll(aw.written());
}
```