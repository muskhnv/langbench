```zig
const std = @import("std");

const Iv = struct { l: i64, r: i64 };

fn lessThan(_: void, a: Iv, b: Iv) bool {
    return a.l < b.l;
}

var data: []const u8 = &[_]u8{};
var pos: usize = 0;

fn nextInt() i64 {
    while (pos < data.len and data[pos] != '-' and (data[pos] < '0' or data[pos] > '9')) : (pos += 1) {}
    var neg = false;
    if (pos < data.len and data[pos] == '-') {
        neg = true;
        pos += 1;
    }
    var v: i64 = 0;
    while (pos < data.len and data[pos] >= '0' and data[pos] <= '9') : (pos += 1) {
        v = v * 10 + @as(i64, data[pos] - '0');
    }
    return if (neg) -v else v;
}

pub fn main() !void {
    const alloc = std.heap.page_allocator;

    var input: std.ArrayList(u8) = .empty;
    var chunk: [65536]u8 = undefined;
    const stdin = std.fs.File.stdin();
    while (true) {
        const k = try stdin.read(&chunk);
        if (k == 0) break;
        try input.appendSlice(alloc, chunk[0..k]);
    }
    data = input.items;
    pos = 0;

    const n: usize = @intCast(nextInt());
    const ivs = try alloc.alloc(Iv, n);
    for (ivs) |*iv| {
        const l = nextInt();
        const r = nextInt();
        iv.* = .{ .l = l, .r = r };
    }

    std.mem.sort(Iv, ivs, {}, lessThan);

    var merged: std.ArrayList(Iv) = .empty;
    if (n > 0) {
        var cur = ivs[0];
        for (ivs[1..]) |iv| {
            if (iv.l <= cur.r) {
                if (iv.r > cur.r) cur.r = iv.r;
            } else {
                try merged.append(alloc, cur);
                cur = iv;
            }
        }
        try merged.append(alloc, cur);
    }

    var out: std.ArrayList(u8) = .empty;
    const m = merged.items.len;
    const head = try std.fmt.allocPrint(alloc, "{d}\n", .{m});
    try out.appendSlice(alloc, head);
    var total: i64 = 0;
    for (merged.items) |iv| {
        const line = try std.fmt.allocPrint(alloc, "{d} {d}\n", .{ iv.l, iv.r });
        try out.appendSlice(alloc, line);
        total += iv.r - iv.l;
    }
    const tail = try std.fmt.allocPrint(alloc, "{d}\n", .{total});
    try out.appendSlice(alloc, tail);

    try std.fs.File.stdout().writeAll(out.items);
}
```