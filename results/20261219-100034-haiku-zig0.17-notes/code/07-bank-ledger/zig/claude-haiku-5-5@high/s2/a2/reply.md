The bug is in the cents formatting. `@mod` on a signed `i64` gives a signed value, and Zig's `{d:0>2}` prints a `+` for non-negative signed integers when a width is given, so `25` came out as `+25`. The balance is never negative, so I convert it to `u64` before splitting it into whole and fractional parts.

```zig
const std = @import("std");

fn parseAmount(s: []const u8) ?i64 {
    var int_part = s;
    var frac: []const u8 = "";
    var has_dot = false;
    if (std.mem.indexOfScalar(u8, s, '.')) |d| {
        int_part = s[0..d];
        frac = s[d + 1 ..];
        has_dot = true;
    }
    if (int_part.len < 1 or int_part.len > 15) return null;
    var v: i64 = 0;
    for (int_part) |c| {
        if (c < '0' or c > '9') return null;
        v = v * 10 + @as(i64, c - '0');
    }
    if (has_dot) {
        if (frac.len < 1 or frac.len > 2) return null;
        var f: i64 = 0;
        for (frac) |c| {
            if (c < '0' or c > '9') return null;
            f = f * 10 + @as(i64, c - '0');
        }
        if (frac.len == 1) f *= 10;
        v = v * 100 + f;
    } else {
        v *= 100;
    }
    if (v <= 0) return null;
    return v;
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

    var map: std.StringHashMapUnmanaged(usize) = .empty;
    var names: std.ArrayList([]const u8) = .empty;
    var bals: std.ArrayList(i64) = .empty;

    var lines = std.mem.splitScalar(u8, input, '\n');
    while (lines.next()) |line| {
        var toks: [8][]const u8 = undefined;
        var n: usize = 0;
        var it = std.mem.tokenizeAny(u8, line, " \t\r");
        while (it.next()) |t| {
            if (n < 8) toks[n] = t;
            n += 1;
        }
        if (n == 0) continue;
        const cmd = toks[0];

        if (std.mem.eql(u8, cmd, "OPEN")) {
            if (n != 2) {
                try out.writeAll("ERR bad command\n");
                continue;
            }
            const name = toks[1];
            if (map.contains(name)) {
                try out.writeAll("ERR account exists\n");
                continue;
            }
            const idx = names.items.len;
            try names.append(gpa, name);
            try bals.append(gpa, 0);
            try map.put(gpa, name, idx);
            try out.writeAll("OK\n");
        } else if (std.mem.eql(u8, cmd, "DEPOSIT")) {
            if (n != 3) {
                try out.writeAll("ERR bad command\n");
                continue;
            }
            const name = toks[1];
            const amt = parseAmount(toks[2]) orelse {
                try out.writeAll("ERR invalid amount\n");
                continue;
            };
            const idx = map.get(name) orelse {
                try out.writeAll("ERR no such account\n");
                continue;
            };
            bals.items[idx] += amt;
            try out.writeAll("OK\n");
        } else if (std.mem.eql(u8, cmd, "WITHDRAW")) {
            if (n != 3) {
                try out.writeAll("ERR bad command\n");
                continue;
            }
            const name = toks[1];
            const amt = parseAmount(toks[2]) orelse {
                try out.writeAll("ERR invalid amount\n");
                continue;
            };
            const idx = map.get(name) orelse {
                try out.writeAll("ERR no such account\n");
                continue;
            };
            if (amt > bals.items[idx]) {
                try out.writeAll("ERR insufficient funds\n");
                continue;
            }
            bals.items[idx] -= amt;
            try out.writeAll("OK\n");
        } else if (std.mem.eql(u8, cmd, "TRANSFER")) {
            if (n != 4) {
                try out.writeAll("ERR bad command\n");
                continue;
            }
            const from = toks[1];
            const to = toks[2];
            const amt = parseAmount(toks[3]) orelse {
                try out.writeAll("ERR invalid amount\n");
                continue;
            };
            const fidx = map.get(from) orelse {
                try out.writeAll("ERR no such account\n");
                continue;
            };
            const tidx = map.get(to) orelse {
                try out.writeAll("ERR no such account\n");
                continue;
            };
            if (fidx == tidx) {
                try out.writeAll("ERR same account\n");
                continue;
            }
            if (amt > bals.items[fidx]) {
                try out.writeAll("ERR insufficient funds\n");
                continue;
            }
            bals.items[fidx] -= amt;
            bals.items[tidx] += amt;
            try out.writeAll("OK\n");
        } else {
            try out.writeAll("ERR bad command\n");
        }
    }

    try out.writeAll("BALANCES\n");
    std.mem.sort([]const u8, names.items, {}, struct {
        fn lt(_: void, a: []const u8, b: []const u8) bool {
            return std.mem.lessThan(u8, a, b);
        }
    }.lt);
    for (names.items) |name| {
        const idx = map.get(name).?;
        // Balances are never negative; use unsigned so no '+' sign is printed.
        const c: u64 = @intCast(bals.items[idx]);
        const whole: u64 = c / 100;
        const frac: u64 = c % 100;
        try out.print("{s} {d}.{d:0>2}\n", .{ name, whole, frac });
    }

    try out.flush();
}
```