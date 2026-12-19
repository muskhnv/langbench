```zig
const std = @import("std");

fn isSep(c: u8) bool {
    return c == ' ' or c == '\t' or c == '\r';
}

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

// Returns amount in cents (> 0) or null if invalid.
fn parseAmount(s: []const u8) ?u64 {
    var dot: ?usize = null;
    for (s, 0..) |c, idx| {
        if (c == '.') {
            dot = idx;
            break;
        }
    }
    const int_part = if (dot) |d| s[0..d] else s;
    if (int_part.len < 1 or int_part.len > 15) return null;
    for (int_part) |c| {
        if (!isDigit(c)) return null;
    }
    var cents: u64 = 0;
    for (int_part) |c| {
        cents = cents * 10 + (c - '0');
    }
    cents *= 100;
    if (dot) |d| {
        const frac = s[d + 1 ..];
        if (frac.len < 1 or frac.len > 2) return null;
        var f: u64 = 0;
        for (frac) |c| {
            if (!isDigit(c)) return null;
            f = f * 10 + (c - '0');
        }
        if (frac.len == 1) f *= 10;
        cents += f;
    }
    if (cents == 0) return null;
    return cents;
}

fn lessByName(names: []const []const u8, a: usize, b: usize) bool {
    return std.mem.lessThan(u8, names[a], names[b]);
}

pub fn main() !void {
    const alloc = std.heap.page_allocator;

    var input: std.ArrayList(u8) = .empty;
    var rbuf: [65536]u8 = undefined;
    const stdin = std.fs.File.stdin();
    while (true) {
        const n = try stdin.read(&rbuf);
        if (n == 0) break;
        try input.appendSlice(alloc, rbuf[0..n]);
    }

    var out: std.ArrayList(u8) = .empty;
    var map = std.StringHashMap(usize).init(alloc);
    var names: std.ArrayList([]const u8) = .empty;
    var bals: std.ArrayList(u64) = .empty;

    var it = std.mem.splitScalar(u8, input.items, '\n');
    while (it.next()) |line| {
        var toks: [5][]const u8 = undefined;
        var nt: usize = 0;
        var i: usize = 0;
        while (i < line.len) {
            while (i < line.len and isSep(line[i])) i += 1;
            if (i >= line.len) break;
            const st = i;
            while (i < line.len and !isSep(line[i])) i += 1;
            if (nt < 5) {
                toks[nt] = line[st..i];
            }
            nt += 1;
        }
        if (nt == 0) continue;

        const cmd = toks[0];
        if (std.mem.eql(u8, cmd, "OPEN")) {
            if (nt != 2) {
                try out.appendSlice(alloc, "ERR bad command\n");
                continue;
            }
            const name = toks[1];
            if (map.contains(name)) {
                try out.appendSlice(alloc, "ERR account exists\n");
                continue;
            }
            try map.put(name, names.items.len);
            try names.append(alloc, name);
            try bals.append(alloc, 0);
            try out.appendSlice(alloc, "OK\n");
        } else if (std.mem.eql(u8, cmd, "DEPOSIT")) {
            if (nt != 3) {
                try out.appendSlice(alloc, "ERR bad command\n");
                continue;
            }
            const amt = parseAmount(toks[2]) orelse {
                try out.appendSlice(alloc, "ERR invalid amount\n");
                continue;
            };
            const idx = map.get(toks[1]) orelse {
                try out.appendSlice(alloc, "ERR no such account\n");
                continue;
            };
            bals.items[idx] += amt;
            try out.appendSlice(alloc, "OK\n");
        } else if (std.mem.eql(u8, cmd, "WITHDRAW")) {
            if (nt != 3) {
                try out.appendSlice(alloc, "ERR bad command\n");
                continue;
            }
            const amt = parseAmount(toks[2]) orelse {
                try out.appendSlice(alloc, "ERR invalid amount\n");
                continue;
            };
            const idx = map.get(toks[1]) orelse {
                try out.appendSlice(alloc, "ERR no such account\n");
                continue;
            };
            if (amt > bals.items[idx]) {
                try out.appendSlice(alloc, "ERR insufficient funds\n");
                continue;
            }
            bals.items[idx] -= amt;
            try out.appendSlice(alloc, "OK\n");
        } else if (std.mem.eql(u8, cmd, "TRANSFER")) {
            if (nt != 4) {
                try out.appendSlice(alloc, "ERR bad command\n");
                continue;
            }
            const amt = parseAmount(toks[3]) orelse {
                try out.appendSlice(alloc, "ERR invalid amount\n");
                continue;
            };
            const fi = map.get(toks[1]) orelse {
                try out.appendSlice(alloc, "ERR no such account\n");
                continue;
            };
            const ti = map.get(toks[2]) orelse {
                try out.appendSlice(alloc, "ERR no such account\n");
                continue;
            };
            if (fi == ti) {
                try out.appendSlice(alloc, "ERR same account\n");
                continue;
            }
            if (amt > bals.items[fi]) {
                try out.appendSlice(alloc, "ERR insufficient funds\n");
                continue;
            }
            bals.items[fi] -= amt;
            bals.items[ti] += amt;
            try out.appendSlice(alloc, "OK\n");
        } else {
            try out.appendSlice(alloc, "ERR bad command\n");
        }
    }

    try out.appendSlice(alloc, "BALANCES\n");
    const n = names.items.len;
    const order = try alloc.alloc(usize, n);
    for (order, 0..) |*o, k| o.* = k;
    std.mem.sort(usize, order, names.items, lessByName);

    var tmp: [64]u8 = undefined;
    for (order) |idx| {
        try out.appendSlice(alloc, names.items[idx]);
        try out.append(alloc, ' ');
        const c = bals.items[idx];
        const s = try std.fmt.bufPrint(&tmp, "{d}.{d:0>2}", .{ c / 100, c % 100 });
        try out.appendSlice(alloc, s);
        try out.append(alloc, '\n');
    }

    try std.fs.File.stdout().writeAll(out.items);
}
```