The bug is in the balance formatting. `bal`, `whole` and `frac` are signed `i64`, and Zig's `{d:0>2}` on a signed integer emits a sign-related `+`, which produced `70.+25`. The fix is to convert the balance to `u64` before splitting it into whole and fractional parts, so only unsigned values reach the formatter. Balances are never negative here, so the conversion is safe.

```zig
const std = @import("std");

fn parseAmount(s: []const u8) ?i64 {
    var i: usize = 0;
    var int_val: i64 = 0;
    while (i < s.len and s[i] >= '0' and s[i] <= '9') : (i += 1) {
        int_val = int_val * 10 + @as(i64, s[i] - '0');
    }
    const int_digits = i;
    if (int_digits < 1 or int_digits > 15) return null;
    var frac: i64 = 0;
    if (i == s.len) {
        // no fractional part
    } else if (s[i] == '.') {
        i += 1;
        const fstart = i;
        while (i < s.len and s[i] >= '0' and s[i] <= '9') : (i += 1) {
            frac = frac * 10 + @as(i64, s[i] - '0');
        }
        const fd = i - fstart;
        if (fd < 1 or fd > 2) return null;
        if (i != s.len) return null;
        if (fd == 1) frac *= 10;
    } else {
        return null;
    }
    const cents = int_val * 100 + frac;
    if (cents <= 0) return null;
    return cents;
}

fn lessThanStr(_: void, a: []const u8, b: []const u8) bool {
    return std.mem.lessThan(u8, a, b);
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;

    var input: std.ArrayList(u8) = .empty;
    const stdin = std.fs.File.stdin();
    var chunk: [65536]u8 = undefined;
    while (true) {
        const n = try stdin.read(&chunk);
        if (n == 0) break;
        try input.appendSlice(gpa, chunk[0..n]);
    }

    var out: std.ArrayList(u8) = .empty;
    var accounts = std.StringHashMap(i64).init(gpa);

    var it = std.mem.splitScalar(u8, input.items, '\n');
    while (it.next()) |line| {
        var toks: [5][]const u8 = undefined;
        var nt: usize = 0;
        var tk = std.mem.tokenizeAny(u8, line, " \t\r");
        while (tk.next()) |t| {
            if (nt < 5) toks[nt] = t;
            nt += 1;
        }
        if (nt == 0) continue;

        var msg: []const u8 = "";
        const cmd = toks[0];

        if (std.mem.eql(u8, cmd, "OPEN")) {
            if (nt != 2) {
                msg = "ERR bad command";
            } else {
                const name = toks[1];
                if (accounts.contains(name)) {
                    msg = "ERR account exists";
                } else {
                    try accounts.put(name, 0);
                    msg = "OK";
                }
            }
        } else if (std.mem.eql(u8, cmd, "DEPOSIT")) {
            if (nt != 3) {
                msg = "ERR bad command";
            } else {
                const amt_opt = parseAmount(toks[2]);
                if (amt_opt == null) {
                    msg = "ERR invalid amount";
                } else if (accounts.getPtr(toks[1])) |p| {
                    p.* += amt_opt.?;
                    msg = "OK";
                } else {
                    msg = "ERR no such account";
                }
            }
        } else if (std.mem.eql(u8, cmd, "WITHDRAW")) {
            if (nt != 3) {
                msg = "ERR bad command";
            } else {
                const amt_opt = parseAmount(toks[2]);
                if (amt_opt == null) {
                    msg = "ERR invalid amount";
                } else if (accounts.getPtr(toks[1])) |p| {
                    if (amt_opt.? > p.*) {
                        msg = "ERR insufficient funds";
                    } else {
                        p.* -= amt_opt.?;
                        msg = "OK";
                    }
                } else {
                    msg = "ERR no such account";
                }
            }
        } else if (std.mem.eql(u8, cmd, "TRANSFER")) {
            if (nt != 4) {
                msg = "ERR bad command";
            } else {
                const amt_opt = parseAmount(toks[3]);
                if (amt_opt == null) {
                    msg = "ERR invalid amount";
                } else {
                    const from_name = toks[1];
                    const to_name = toks[2];
                    const from_p = accounts.getPtr(from_name);
                    if (from_p == null) {
                        msg = "ERR no such account";
                    } else if (!accounts.contains(to_name)) {
                        msg = "ERR no such account";
                    } else if (std.mem.eql(u8, from_name, to_name)) {
                        msg = "ERR same account";
                    } else {
                        const amt = amt_opt.?;
                        if (amt > from_p.?.*) {
                            msg = "ERR insufficient funds";
                        } else {
                            from_p.?.* -= amt;
                            const to_p = accounts.getPtr(to_name).?;
                            to_p.* += amt;
                            msg = "OK";
                        }
                    }
                }
            }
        } else {
            msg = "ERR bad command";
        }

        try out.appendSlice(gpa, msg);
        try out.append(gpa, '\n');
    }

    try out.appendSlice(gpa, "BALANCES\n");

    var names: std.ArrayList([]const u8) = .empty;
    var kit = accounts.keyIterator();
    while (kit.next()) |k| {
        try names.append(gpa, k.*);
    }
    std.mem.sort([]const u8, names.items, {}, lessThanStr);

    var buf: [64]u8 = undefined;
    for (names.items) |name| {
        const bal_signed = accounts.get(name).?;
        const bal: u64 = @intCast(bal_signed);
        const whole: u64 = bal / 100;
        const frac: u64 = bal % 100;
        const s = try std.fmt.bufPrint(&buf, "{d}.{d:0>2}", .{ whole, frac });
        try out.appendSlice(gpa, name);
        try out.append(gpa, ' ');
        try out.appendSlice(gpa, s);
        try out.append(gpa, '\n');
    }

    try std.fs.File.stdout().writeAll(out.items);
}
```