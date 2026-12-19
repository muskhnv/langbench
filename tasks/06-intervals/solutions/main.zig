const std = @import("std");

const Iv = struct { l: i64, r: i64 };

fn lessThan(_: void, a: Iv, b: Iv) bool {
    return a.l < b.l or (a.l == b.l and a.r < b.r);
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.gpa;

    var in_buf: [64 * 1024]u8 = undefined;
    var stdin = std.Io.File.stdin().reader(io, &in_buf);
    const data = try stdin.interface.allocRemaining(gpa, .unlimited);
    defer gpa.free(data);

    var it = std.mem.tokenizeAny(u8, data, " \t\r\n");
    const n = if (it.next()) |tok| try std.fmt.parseInt(usize, tok, 10) else 0;
    const v = try gpa.alloc(Iv, n);
    defer gpa.free(v);
    for (v) |*iv| {
        iv.l = try std.fmt.parseInt(i64, it.next().?, 10);
        iv.r = try std.fmt.parseInt(i64, it.next().?, 10);
    }
    std.mem.sort(Iv, v, {}, lessThan);

    var k: usize = 0;
    for (v) |iv| {
        if (k > 0 and iv.l <= v[k - 1].r) {
            v[k - 1].r = @max(v[k - 1].r, iv.r);
        } else {
            v[k] = iv;
            k += 1;
        }
    }

    var out_buf: [64 * 1024]u8 = undefined;
    var stdout = std.Io.File.stdout().writer(io, &out_buf);
    const w = &stdout.interface;
    try w.print("{d}\n", .{k});
    var total: i64 = 0;
    for (v[0..k]) |iv| {
        try w.print("{d} {d}\n", .{ iv.l, iv.r });
        total += iv.r - iv.l;
    }
    try w.print("{d}\n", .{total});
    try w.flush();
}
