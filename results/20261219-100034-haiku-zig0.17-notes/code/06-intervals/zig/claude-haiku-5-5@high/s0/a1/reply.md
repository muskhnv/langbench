The program reads all input, sorts the intervals by left endpoint, and merges in place. An interval merges into the last one when its `l` is at most the current `r`, so touching intervals join. Values fit in `i64`, and the union length is at most 2·10^18. I haven't compiled or run it.

```zig
const std = @import("std");

const Iv = struct { l: i64, r: i64 };

fn lessFn(_: void, a: Iv, b: Iv) bool {
    return a.l < b.l;
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.arena.allocator();

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(gpa, .unlimited);

    var it = std.mem.tokenizeAny(u8, input, " \r\n\t");
    const n = try std.fmt.parseInt(usize, it.next() orelse "0", 10);

    const ivs = try gpa.alloc(Iv, n);
    for (0..n) |i| {
        const a = it.next() orelse "0";
        const b = it.next() orelse "0";
        ivs[i] = .{
            .l = try std.fmt.parseInt(i64, a, 10),
            .r = try std.fmt.parseInt(i64, b, 10),
        };
    }

    std.mem.sort(Iv, ivs, {}, lessFn);

    var m: usize = 0;
    for (0..n) |i| {
        const iv = ivs[i];
        if (m > 0 and iv.l <= ivs[m - 1].r) {
            if (iv.r > ivs[m - 1].r) ivs[m - 1].r = iv.r;
        } else {
            ivs[m] = iv;
            m += 1;
        }
    }

    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    const out = &fw.interface;

    var total: i64 = 0;
    for (0..m) |i| {
        total += ivs[i].r - ivs[i].l;
    }

    try out.print("{d}\n", .{m});
    for (0..m) |i| {
        try out.print("{d} {d}\n", .{ ivs[i].l, ivs[i].r });
    }
    try out.print("{d}\n", .{total});
    try out.flush();
}
```