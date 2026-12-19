```zig
const std = @import("std");

fn parseAmount(s: []const u8) ?u64 {
    var int_end: usize = s.len;
    var frac: ?[]const u8 = null;
    if (std.mem.indexOfScalar(u8, s, '.')) |d| {
        int_end = d;
        frac = s[d + 1 ..];
    }
    const ip = s[0..int_end];
    if (ip.len == 0 or ip.len > 15) return null;
    for (ip) |c| {
        if (c < '0' or c > '9') return null;
    }
    var v: u64 = 0;
    for (ip) |c| {
        v = v * 10 + (c - '0');
    }
    v *= 100;
    if (frac) |f| {
        if (f.len == 0 or f.len > 2) return null;
        for (f) |c| {
            if (c < '0' or c > '9') return null;
        }
        if (f.len == 1) {
            v += (f[0] - '0') * 10;
        } else {
            v += (f[0] - '0') * 10 + (f[1] - '0');
        }
    }
    if (v == 0) return null;
    return v;
}

fn lessThanStr(_: void, a: []const u8, b: []const u8) bool {
    return std.mem.lessThan(u8, a, b);
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;

    const stdin = std.fs.File.stdin();
    var input = std.ArrayList(u8).empty;
    defer input.deinit(gpa);
    var rbuf: [65536]u8 = undefined;
    while (true) {
        const k = try stdin.read(&rbuf);
        if (k == 0) break;
        try input.appendSlice(gpa, rbuf[0..k]);
    }

    var accounts = std.StringHashMap(u64).init(gpa);
    defer accounts.deinit();

    var out = std.ArrayList(u8).empty;
    defer out.deinit(gpa);

    var it = std.mem.splitScalar(u8, input.items, '\n');
    while (it.next()) |raw| {
        var toks: [5][]const u8 = undefined;
        var n: usize = 0;
        var tk = std.mem.tokenizeAny(u8, raw, " \t\r");
        while (tk.next()) |t| {
            if (n < 5) toks[n] = t;
            n += 1;
        }
        if (n == 0) continue;

        const cmd = toks[0];
        var res: []const u8 = "ERR bad command";

        if (std.mem.eql(u8, cmd, "OPEN")) {
            if (n != 2) {
                res = "ERR bad command";
            } else if (accounts.contains(toks[1])) {
                res = "ERR account exists";
            } else {
                try accounts.put(toks[1], 0);
                res = "OK";
            }
        } else if (std.mem.eql(u8, cmd, "DEPOSIT")) {
            if (n != 3) {
                res = "ERR bad command";
            } else if (parseAmount(toks[2])) |amt| {
                if (accounts.getPtr(toks[1])) |bp| {
                    bp.* += amt;
                    res = "OK";
                } else {
                    res = "ERR no such account";
                }
            } else {
                res = "ERR invalid amount";
            }
        } else if (std.mem.eql(u8, cmd, "WITHDRAW")) {
            if (n != 3) {
                res = "ERR bad command";
            } else if (parseAmount(toks[2])) |amt| {
                if (accounts.getPtr(toks[1])) |bp| {
                    if (bp.* < amt) {
                        res = "ERR insufficient funds";
                    } else {
                        bp.* -= amt;
                        res = "OK";
                    }
                } else {
                    res = "ERR no such account";
                }
            } else {
                res = "ERR invalid amount";
            }
        } else if (std.mem.eql(u8, cmd, "TRANSFER")) {
            if (n != 4) {
                res = "ERR bad command";
            } else if (parseAmount(toks[3])) |amt| {
                const from = toks[1];
                const to = toks[2];
                if (accounts.getPtr(from) == null or accounts.getPtr(to) == null) {
                    res = "ERR no such account";
                } else if (std.mem.eql(u8, from, to)) {
                    res = "ERR same account";
                } else {
                    const fp = accounts.getPtr(from).?;
                    if (fp.* < amt) {
                        res = "ERR insufficient funds";
                    } else {
                        fp.* -= amt;
                        const tp = accounts.getPtr(to).?;
                        tp.* += amt;
                        res = "OK";
                    }
                }
            } else {
                res = "ERR invalid amount";
            }
        } else {
            res = "ERR bad command";
        }

        try out.appendSlice(gpa, res);
        try out.append(gpa, '\n');
    }

    try out.appendSlice(gpa, "BALANCES\n");

    var keys = std.ArrayList([]const u8).empty;
    defer keys.deinit(gpa);
    var kit = accounts.keyIterator();
    while (kit.next()) |k| {
        try keys.append(gpa, k.*);
    }
    std.mem.sort([]const u8, keys.items, {}, lessThanStr);

    var line_buf: [512]u8 = undefined;
    for (keys.items) |name| {
        const bal = accounts.get(name).?;
        const line = try std.fmt.bufPrint(&line_buf, "{s} {d}.{d:0>2}\n", .{ name, bal / 100, bal % 100 });
        try out.appendSlice(gpa, line);
    }

    try std.fs.File.stdout().writeAll(out.items);
}
```