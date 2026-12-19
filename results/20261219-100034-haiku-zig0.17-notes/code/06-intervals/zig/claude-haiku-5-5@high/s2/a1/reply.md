```zig
const std = @import("std");

const Iv = struct { l: i64, r: i64 };

fn lessThan(_: void, a: Iv, b: Iv) bool {
    return a.l < b.l;
}

fn nextInt(it: *std.mem.TokenIterator(u8, .any)) !i64 {
    const tok = it.next() orelse return 0;
    return try std.fmt.parseInt(i64, tok, 10);
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.arena.allocator();

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(gpa, .unlimited);

    var it = std.mem.tokenizeAny(u8, input, " \t\r\n");
    const n_i64: i64 = try nextInt(&it);
    const n: usize = if (n_i64 < 0) 0 else @intCast(n_i64);

    const ivs = try gpa.alloc(Iv, n);
    for (ivs) |*iv| {
        iv.l = try nextInt(&it);
        iv.r = try nextInt(&it);
    }

    std.mem.sort(Iv, ivs, {}, lessThan);

    var merged: std.ArrayList(Iv) = .empty;
    if (n > 0) {
        var cur = ivs[0];
        for (ivs[1..]) |iv| {
            if (iv.l <= cur.r) {
                if (iv.r > cur.r) cur.r = iv.r;
            } else {
                try merged.append(gpa, cur);
                cur = iv;
            }
        }
        try merged.append(gpa, cur);
    }

    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    const out = &fw.interface;

    try out.print("{d}\n", .{merged.items.len});
    var total: i64 = 0;
    for (merged.items) |iv| {
        try out.print("{d} {d}\n", .{ iv.l, iv.r });
        total += iv.r - iv.l;
    }
    try out.print("{d}\n", .{total});
    try out.flush();
}
```