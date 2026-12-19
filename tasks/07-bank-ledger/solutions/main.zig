const std = @import("std");

const Accounts = std.StringHashMapUnmanaged(i64);

/// Parses `^[0-9]{1,15}(\.[0-9]{1,2})?$` into cents; null if invalid or zero.
fn parseCents(tok: []const u8) ?i64 {
    const dot = std.mem.indexOfScalar(u8, tok, '.');
    const whole = tok[0 .. dot orelse tok.len];
    if (whole.len < 1 or whole.len > 15) return null;
    var c: i64 = 0;
    for (whole) |ch| {
        if (!std.ascii.isDigit(ch)) return null;
        c = c * 10 + (ch - '0');
    }
    c *= 100;
    if (dot) |d| {
        const frac = tok[d + 1 ..];
        if (frac.len < 1 or frac.len > 2) return null;
        for (frac) |ch| if (!std.ascii.isDigit(ch)) return null;
        c += @as(i64, frac[0] - '0') * 10;
        if (frac.len == 2) c += frac[1] - '0';
    }
    return if (c > 0) c else null;
}

fn run(toks: []const []const u8, acc: *Accounts, gpa: std.mem.Allocator) ![]const u8 {
    const cmd = toks[0];
    const arity: usize = if (std.mem.eql(u8, cmd, "OPEN"))
        2
    else if (std.mem.eql(u8, cmd, "DEPOSIT") or std.mem.eql(u8, cmd, "WITHDRAW"))
        3
    else if (std.mem.eql(u8, cmd, "TRANSFER"))
        4
    else
        return "ERR bad command";
    if (toks.len != arity) return "ERR bad command";

    if (arity == 2) {
        const gop = try acc.getOrPut(gpa, toks[1]);
        if (gop.found_existing) return "ERR account exists";
        gop.value_ptr.* = 0;
        return "OK";
    }
    const amt = parseCents(toks[arity - 1]) orelse return "ERR invalid amount";
    const from = acc.getPtr(toks[1]) orelse return "ERR no such account";
    if (cmd[0] == 'D') {
        from.* += amt;
        return "OK";
    }
    if (cmd[0] == 'T') {
        const to = acc.getPtr(toks[2]) orelse return "ERR no such account";
        if (std.mem.eql(u8, toks[1], toks[2])) return "ERR same account";
        if (from.* < amt) return "ERR insufficient funds";
        from.* -= amt;
        to.* += amt;
        return "OK";
    }
    if (from.* < amt) return "ERR insufficient funds";
    from.* -= amt;
    return "OK";
}

const Row = struct { name: []const u8, cents: i64 };

fn byName(_: void, a: Row, b: Row) bool {
    return std.mem.lessThan(u8, a.name, b.name);
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.gpa;

    var in_buf: [64 * 1024]u8 = undefined;
    var stdin = std.Io.File.stdin().reader(io, &in_buf);
    const data = try stdin.interface.allocRemaining(gpa, .unlimited);
    defer gpa.free(data);

    var out_buf: [64 * 1024]u8 = undefined;
    var stdout = std.Io.File.stdout().writer(io, &out_buf);
    const w = &stdout.interface;

    var acc: Accounts = .empty;
    defer acc.deinit(gpa);

    var lines = std.mem.splitScalar(u8, data, '\n');
    while (lines.next()) |line| {
        var toks: [5][]const u8 = undefined;
        var n: usize = 0;
        var it = std.mem.tokenizeAny(u8, line, " \t");
        while (it.next()) |t| {
            if (n == toks.len) { // too many tokens for any command
                n += 1;
                break;
            }
            toks[n] = t;
            n += 1;
        }
        if (n == 0) continue;
        const res = if (n > 4) "ERR bad command" else try run(toks[0..n], &acc, gpa);
        try w.writeAll(res);
        try w.writeByte('\n');
    }

    const rows = try gpa.alloc(Row, acc.count());
    defer gpa.free(rows);
    var it = acc.iterator();
    var i: usize = 0;
    while (it.next()) |kv| : (i += 1) rows[i] = .{ .name = kv.key_ptr.*, .cents = kv.value_ptr.* };
    std.mem.sort(Row, rows, {}, byName);

    try w.writeAll("BALANCES\n");
    for (rows) |r| {
        try w.print("{s} {d}.{d:0>2}\n", .{ r.name, @divTrunc(r.cents, 100), @as(u64, @intCast(@rem(r.cents, 100))) });
    }
    try w.flush();
}
