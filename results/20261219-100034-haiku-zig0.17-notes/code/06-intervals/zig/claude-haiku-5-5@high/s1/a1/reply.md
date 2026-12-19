```zig
const std = @import("std");

const Iv = struct { l: i64, r: i64 };

fn lessThan(_: void, a: Iv, b: Iv) bool {
    return a.l < b.l;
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

    var it = std.mem.tokenizeAny(u8, input, " \t\r\n");
    const n_str: []const u8 = it.next() orelse "0";
    const n = try std.fmt.parseInt(usize, n_str, 10);

    const ivs = try gpa.alloc(Iv, n);
    for (ivs) |*iv| {
        const ls = it.next() orelse "0";
        const rs = it.next() orelse "0";
        iv.l = try std.fmt.parseInt(i64, ls, 10);
        iv.r = try std.fmt.parseInt(i64, rs, 10);
    }

    std.mem.sort(Iv, ivs, {}, lessThan);

    const merged = try gpa.alloc(Iv, n);
    var m: usize = 0;
    for (ivs) |iv| {
        if (m > 0 and iv.l <= merged[m - 1].r) {
            if (iv.r > merged[m - 1].r) merged[m - 1].r = iv.r;
        } else {
            merged[m] = iv;
            m += 1;
        }
    }

    var total: i64 = 0;
    for (merged[0..m]) |iv| {
        total += iv.r - iv.l;
    }

    try out.print("{d}\n", .{m});
    for (merged[0..m]) |iv| {
        try out.print("{d} {d}\n", .{ iv.l, iv.r });
    }
    try out.print("{d}\n", .{total});
    try out.flush();
}
```