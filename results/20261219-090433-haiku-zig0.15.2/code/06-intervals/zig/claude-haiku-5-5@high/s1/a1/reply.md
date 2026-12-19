```zig
const std = @import("std");

const Iv = struct { l: i64, r: i64 };

fn lessThan(_: void, a: Iv, b: Iv) bool {
    return a.l < b.l;
}

pub fn main() !void {
    const alloc = std.heap.page_allocator;

    // Read all of stdin.
    const stdin = std.fs.File.stdin();
    var data: std.ArrayList(u8) = .empty;
    var chunk: [65536]u8 = undefined;
    while (true) {
        const k = try stdin.read(&chunk);
        if (k == 0) break;
        try data.appendSlice(alloc, chunk[0..k]);
    }

    var it = std.mem.tokenizeAny(u8, data.items, " \t\r\n");
    const n: usize = if (it.next()) |t| try std.fmt.parseInt(usize, t, 10) else 0;

    const ivs = try alloc.alloc(Iv, n);
    for (ivs) |*iv| {
        const ltok = it.next() orelse "0";
        const rtok = it.next() orelse "0";
        iv.l = try std.fmt.parseInt(i64, ltok, 10);
        iv.r = try std.fmt.parseInt(i64, rtok, 10);
    }

    std.mem.sort(Iv, ivs, {}, lessThan);

    var merged: std.ArrayList(Iv) = .empty;
    for (ivs) |iv| {
        if (merged.items.len > 0 and iv.l <= merged.items[merged.items.len - 1].r) {
            const last = &merged.items[merged.items.len - 1];
            if (iv.r > last.r) last.r = iv.r;
        } else {
            try merged.append(alloc, iv);
        }
    }

    var out: std.ArrayList(u8) = .empty;
    const header = try std.fmt.allocPrint(alloc, "{d}\n", .{merged.items.len});
    try out.appendSlice(alloc, header);

    var total: i64 = 0;
    for (merged.items) |m| {
        const line = try std.fmt.allocPrint(alloc, "{d} {d}\n", .{ m.l, m.r });
        try out.appendSlice(alloc, line);
        total += m.r - m.l;
    }

    const tail = try std.fmt.allocPrint(alloc, "{d}\n", .{total});
    try out.appendSlice(alloc, tail);

    try std.fs.File.stdout().writeAll(out.items);
}
```