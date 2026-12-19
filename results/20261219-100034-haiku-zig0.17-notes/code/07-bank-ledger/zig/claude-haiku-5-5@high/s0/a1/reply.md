```zig
const std = @import("std");

fn parseAmount(s: []const u8) ?i64 {
    var i: usize = 0;
    var ip: i64 = 0;
    var n: usize = 0;
    while (i < s.len and s[i] >= '0' and s[i] <= '9') : (i += 1) {
        if (n >= 15) return null;
        ip = ip * 10 + @as(i64, s[i] - '0');
        n += 1;
    }
    if (n == 0) return null;
    var frac: i64 = 0;
    if (i < s.len and s[i] == '.') {
        i += 1;
        var fd: usize = 0;
        while (i < s.len and s[i] >= '0' and s[i] <= '9') : (i += 1) {
            if (fd >= 2) return null;
            frac = frac * 10 + @as(i64, s[i] - '0');
            fd += 1;
        }
        if (fd == 0) return null;
        if (fd == 1) frac *= 10;
    }
    if (i != s.len) return null;
    const cents = ip * 100 + frac;
    if (cents <= 0) return null;
    return cents;
}

fn lessByName(ctx: []const []const u8, a: usize, b: usize) bool {
    return std.mem.lessThan(u8, ctx[a], ctx[b]);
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

    var names: std.ArrayList([]const u8) = .empty;
    var bals: std.ArrayList(i64) = .empty;
    var map: std.StringHashMapUnmanaged(usize) = .empty;

    var it = std.mem.splitScalar(u8, input, '\n');
    while (it.next()) |raw| {
        const line = std.mem.trimEnd(u8, raw, "\r");
        var tok_it = std.mem.tokenizeAny(u8, line, " \t");
        var toks: [5][]const u8 = undefined;
        var cnt: usize = 0;
        while (tok_it.next()) |t| {
            if (cnt < 5) toks[cnt] = t;
            cnt += 1;
        }
        if (cnt == 0) continue;
        const cmd = toks[0];

        if (std.mem.eql(u8, cmd, "OPEN")) {
            if (cnt != 2) {
                try out.writeAll("ERR bad command\n");
            } else if (map.contains(toks[1])) {
                try out.writeAll("ERR account exists\n");
            } else {
                try map.put(gpa, toks[1], names.items.len);
                try names.append(gpa, toks[1]);
                try bals.append(gpa, 0);
                try out.writeAll("OK\n");
            }
        } else if (std.mem.eql(u8, cmd, "DEPOSIT")) {
            if (cnt != 3) {
                try out.writeAll("ERR bad command\n");
            } else if (parseAmount(toks[2])) |amt| {
                if (map.get(toks[1])) |idx| {
                    bals.items[idx] += amt;
                    try out.writeAll("OK\n");
                } else {
                    try out.writeAll("ERR no such account\n");
                }
            } else {
                try out.writeAll("ERR invalid amount\n");
            }
        } else if (std.mem.eql(u8, cmd, "WITHDRAW")) {
            if (cnt != 3) {
                try out.writeAll("ERR bad command\n");
            } else if (parseAmount(toks[2])) |amt| {
                if (map.get(toks[1])) |idx| {
                    if (bals.items[idx] < amt) {
                        try out.writeAll("ERR insufficient funds\n");
                    } else {
                        bals.items[idx] -= amt;
                        try out.writeAll("OK\n");
                    }
                } else {
                    try out.writeAll("ERR no such account\n");
                }
            } else {
                try out.writeAll("ERR invalid amount\n");
            }
        } else if (std.mem.eql(u8, cmd, "TRANSFER")) {
            if (cnt != 4) {
                try out.writeAll("ERR bad command\n");
            } else if (parseAmount(toks[3])) |amt| {
                if (map.get(toks[1])) |fi| {
                    if (map.get(toks[2])) |ti| {
                        if (fi == ti) {
                            try out.writeAll("ERR same account\n");
                        } else if (bals.items[fi] < amt) {
                            try out.writeAll("ERR insufficient funds\n");
                        } else {
                            bals.items[fi] -= amt;
                            bals.items[ti] += amt;
                            try out.writeAll("OK\n");
                        }
                    } else {
                        try out.writeAll("ERR no such account\n");
                    }
                } else {
                    try out.writeAll("ERR no such account\n");
                }
            } else {
                try out.writeAll("ERR invalid amount\n");
            }
        } else {
            try out.writeAll("ERR bad command\n");
        }
    }

    try out.writeAll("BALANCES\n");
    const n = names.items.len;
    const order = try gpa.alloc(usize, n);
    for (order, 0..) |*o, i| o.* = i;
    std.mem.sort(usize, order, names.items, lessByName);
    for (order) |idx| {
        const b = bals.items[idx];
        const whole: u64 = @intCast(@divTrunc(b, 100));
        const frac: u64 = @intCast(@mod(b, 100));
        try out.print("{s} {d}.{d:0>2}\n", .{ names.items[idx], whole, frac });
    }

    try out.flush();
}
```