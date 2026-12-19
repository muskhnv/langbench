```zig
const std = @import("std");

const TOTAL: i64 = 3652059; // number of days in 0001-01-01 .. 9999-12-31

const Ymd = struct { y: i64, m: i64, d: i64 };
const Iso = struct { y: i64, w: i64, d: i64 };

const WD_LONG = [_][]const u8{ "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday" };
const WD_SHORT = [_][]const u8{ "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun" };

fn isLeap(y: i64) bool {
    return (@mod(y, 4) == 0 and @mod(y, 100) != 0) or @mod(y, 400) == 0;
}

fn monthLen(y: i64, m: i64) i64 {
    const lens = [_]i64{ 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31 };
    if (m == 2 and isLeap(y)) return 29;
    const idx: usize = @intCast(m - 1);
    return lens[idx];
}

// days from 0001-01-01 to y-01-01, y >= 1
fn daysBeforeYear(y: i64) i64 {
    const p = y - 1;
    return p * 365 + @divFloor(p, 4) - @divFloor(p, 100) + @divFloor(p, 400);
}

fn dayNum(y: i64, m: i64, d: i64) i64 {
    var n = daysBeforeYear(y);
    var mm: i64 = 1;
    while (mm < m) : (mm += 1) {
        n += monthLen(y, mm);
    }
    return n + d - 1;
}

fn yearOf(n: i64) i64 {
    var y: i64 = @divFloor(n * 400, 146097) + 1;
    while (daysBeforeYear(y + 1) <= n) y += 1;
    while (daysBeforeYear(y) > n) y -= 1;
    return y;
}

fn toYmd(n: i64) Ymd {
    const y = yearOf(n);
    var rem = n - daysBeforeYear(y);
    var m: i64 = 1;
    while (rem >= monthLen(y, m)) {
        rem -= monthLen(y, m);
        m += 1;
    }
    return .{ .y = y, .m = m, .d = rem + 1 };
}

fn digitsVal(s: []const u8) ?i64 {
    if (s.len == 0) return null;
    var v: i64 = 0;
    for (s) |c| {
        if (c < '0' or c > '9') return null;
        v = v * 10 + @as(i64, c - '0');
    }
    return v;
}

fn numWeeks(y: i64) i64 {
    const jan1 = @mod(daysBeforeYear(y), 7);
    if (jan1 == 3 or (isLeap(y) and jan1 == 2)) return 53;
    return 52;
}

fn parseDate(t: []const u8) ?Ymd {
    if (t.len != 10 or t[4] != '-' or t[7] != '-') return null;
    const y = digitsVal(t[0..4]) orelse return null;
    const m = digitsVal(t[5..7]) orelse return null;
    const d = digitsVal(t[8..10]) orelse return null;
    if (y < 1 or m < 1 or m > 12) return null;
    if (d < 1 or d > monthLen(y, m)) return null;
    return .{ .y = y, .m = m, .d = d };
}

fn parseMonth(t: []const u8) ?Ymd {
    if (t.len != 7 or t[4] != '-') return null;
    const y = digitsVal(t[0..4]) orelse return null;
    const m = digitsVal(t[5..7]) orelse return null;
    if (y < 1 or m < 1 or m > 12) return null;
    return .{ .y = y, .m = m, .d = 1 };
}

fn parseIsoWeek(t: []const u8) ?Iso {
    if (t.len != 10 or t[4] != '-' or t[5] != 'W' or t[8] != '-') return null;
    const y = digitsVal(t[0..4]) orelse return null;
    const w = digitsVal(t[6..8]) orelse return null;
    const d = digitsVal(t[9..10]) orelse return null;
    if (y < 1 or y > 9999) return null;
    if (d < 1 or d > 7) return null;
    if (w < 1 or w > numWeeks(y)) return null;
    return .{ .y = y, .w = w, .d = d };
}

fn parseNumber(t: []const u8) ?i64 {
    if (t.len == 0) return null;
    const neg = t[0] == '-';
    const body = if (neg) t[1..] else t;
    if (body.len < 1 or body.len > 7) return null;
    const v = digitsVal(body) orelse return null;
    return if (neg) -v else v;
}

fn parseCount(t: []const u8) ?i64 {
    const list = [_][]const u8{ "1", "2", "3", "4", "5", "-1", "-2", "-3", "-4", "-5" };
    for (list, 0..) |s, i| {
        if (std.mem.eql(u8, s, t)) {
            if (i < 5) return @as(i64, @intCast(i)) + 1;
            return -(@as(i64, @intCast(i)) - 4);
        }
    }
    return null;
}

fn parseWeekday(t: []const u8) ?i64 {
    for (WD_SHORT, 0..) |s, i| {
        if (std.mem.eql(u8, s, t)) return @as(i64, @intCast(i));
    }
    return null;
}

fn isoOf(n: i64) Iso {
    const wdi = @mod(n, 7);
    const t = n - wdi + 3;
    const ty = yearOf(t);
    const tday = t - daysBeforeYear(ty);
    return .{ .y = ty, .w = @divFloor(tday, 7) + 1, .d = wdi + 1 };
}

fn weekdaysUpTo(x: i64) i64 {
    if (x < 0) return 0;
    const full = @divFloor(x + 1, 7);
    const rem = @mod(x + 1, 7);
    return full * 5 + @min(rem, 5);
}

fn writeYmd(out: *std.Io.Writer, y: i64, m: i64, d: i64) !void {
    try out.print("{d:0>4}-{d:0>2}-{d:0>2}\n", .{
        @as(u32, @intCast(y)),
        @as(u32, @intCast(m)),
        @as(u32, @intCast(d)),
    });
}

fn errMsg(out: *std.Io.Writer, msg: []const u8) !void {
    try out.print("ERROR {s}\n", .{msg});
}

fn process(out: *std.Io.Writer, gpa: std.mem.Allocator, hol: *std.ArrayList(i64), toks: []const []const u8) !void {
    const cmd = toks[0];
    const args = toks[1..];

    if (std.mem.eql(u8, cmd, "valid")) {
        if (args.len != 1) return errMsg(out, "bad query");
        if (parseDate(args[0]) != null) {
            try out.writeAll("YES\n");
        } else {
            try out.writeAll("NO\n");
        }
    } else if (std.mem.eql(u8, cmd, "weekday")) {
        if (args.len != 1) return errMsg(out, "bad query");
        const p = parseDate(args[0]) orelse return errMsg(out, "invalid date");
        const n = dayNum(p.y, p.m, p.d);
        const idx: usize = @intCast(@mod(n, 7));
        try out.print("{s}\n", .{WD_LONG[idx]});
    } else if (std.mem.eql(u8, cmd, "add")) {
        if (args.len != 2) return errMsg(out, "bad query");
        const p = parseDate(args[0]) orelse return errMsg(out, "invalid date");
        const k = parseNumber(args[1]) orelse return errMsg(out, "bad number");
        const r = dayNum(p.y, p.m, p.d) + k;
        if (r < 0 or r >= TOTAL) return errMsg(out, "out of range");
        const z = toYmd(r);
        try writeYmd(out, z.y, z.m, z.d);
    } else if (std.mem.eql(u8, cmd, "diff")) {
        if (args.len != 2) return errMsg(out, "bad query");
        const p1 = parseDate(args[0]) orelse return errMsg(out, "invalid date");
        const p2 = parseDate(args[1]) orelse return errMsg(out, "invalid date");
        const diff = dayNum(p2.y, p2.m, p2.d) - dayNum(p1.y, p1.m, p1.d);
        try out.print("{d}\n", .{diff});
    } else if (std.mem.eql(u8, cmd, "addmonths")) {
        if (args.len != 2) return errMsg(out, "bad query");
        const p = parseDate(args[0]) orelse return errMsg(out, "invalid date");
        const k = parseNumber(args[1]) orelse return errMsg(out, "bad number");
        const total = p.y * 12 + (p.m - 1) + k;
        const ny = @divFloor(total, 12);
        const nm = @mod(total, 12) + 1;
        if (ny < 1 or ny > 9999) return errMsg(out, "out of range");
        const nd = @min(p.d, monthLen(ny, nm));
        try writeYmd(out, ny, nm, nd);
    } else if (std.mem.eql(u8, cmd, "isoweek")) {
        if (args.len != 1) return errMsg(out, "bad query");
        const p = parseDate(args[0]) orelse return errMsg(out, "invalid date");
        const n = dayNum(p.y, p.m, p.d);
        const iso = isoOf(n);
        try out.print("{d:0>4}-W{d:0>2}-{d}\n", .{
            @as(u32, @intCast(iso.y)),
            @as(u32, @intCast(iso.w)),
            @as(u32, @intCast(iso.d)),
        });
    } else if (std.mem.eql(u8, cmd, "fromiso")) {
        if (args.len != 1) return errMsg(out, "bad query");
        const iso = parseIsoWeek(args[0]) orelse return errMsg(out, "invalid date");
        const j = daysBeforeYear(iso.y) + 3;
        const mon1 = j - @mod(j, 7);
        const n = mon1 + (iso.w - 1) * 7 + (iso.d - 1);
        if (n < 0 or n >= TOTAL) return errMsg(out, "out of range");
        const z = toYmd(n);
        try writeYmd(out, z.y, z.m, z.d);
    } else if (std.mem.eql(u8, cmd, "nth")) {
        if (args.len != 3) return errMsg(out, "bad query");
        const k = parseCount(args[0]) orelse return errMsg(out, "bad number");
        const wd = parseWeekday(args[1]) orelse return errMsg(out, "bad weekday");
        const mo = parseMonth(args[2]) orelse return errMsg(out, "invalid date");
        const first = dayNum(mo.y, mo.m, 1);
        const len = monthLen(mo.y, mo.m);
        if (k > 0) {
            const off = @mod(wd - @mod(first, 7), 7);
            const day = 1 + off + 7 * (k - 1);
            if (day > len) {
                try out.writeAll("NONE\n");
            } else {
                try writeYmd(out, mo.y, mo.m, day);
            }
        } else {
            const kk = -k;
            const lwd = @mod(first + len - 1, 7);
            const off = @mod(lwd - wd, 7);
            const day = len - off - 7 * (kk - 1);
            if (day < 1) {
                try out.writeAll("NONE\n");
            } else {
                try writeYmd(out, mo.y, mo.m, day);
            }
        }
    } else if (std.mem.eql(u8, cmd, "workdays")) {
        if (args.len != 2) return errMsg(out, "bad query");
        const p1 = parseDate(args[0]) orelse return errMsg(out, "invalid date");
        const p2 = parseDate(args[1]) orelse return errMsg(out, "invalid date");
        const n1 = dayNum(p1.y, p1.m, p1.d);
        const n2 = dayNum(p2.y, p2.m, p2.d);
        const lo = @min(n1, n2);
        const hi = @max(n1, n2);
        var count: i64 = weekdaysUpTo(hi) - weekdaysUpTo(lo - 1);
        for (hol.items) |h| {
            if (h >= lo and h <= hi) count -= 1;
        }
        try out.print("{d}\n", .{count});
    } else if (std.mem.eql(u8, cmd, "holiday")) {
        if (args.len != 1) return errMsg(out, "bad query");
        const p = parseDate(args[0]) orelse return errMsg(out, "invalid date");
        const n = dayNum(p.y, p.m, p.d);
        if (@mod(n, 7) < 5) {
            var found = false;
            for (hol.items) |h| {
                if (h == n) {
                    found = true;
                    break;
                }
            }
            if (!found) try hol.append(gpa, n);
        }
        try out.writeAll("OK\n");
    } else {
        return errMsg(out, "bad query");
    }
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

    var holidays: std.ArrayList(i64) = .empty;

    var lines = std.mem.splitScalar(u8, input, '\n');
    while (lines.next()) |line| {
        var tk = std.mem.tokenizeAny(u8, line, " \t\r");
        var toks: [8][]const u8 = undefined;
        var cnt: usize = 0;
        while (tk.next()) |t| {
            if (cnt < 8) toks[cnt] = t;
            cnt += 1;
        }
        if (cnt == 0) continue;
        if (cnt > 4) {
            try errMsg(out, "bad query");
            continue;
        }
        try process(out, gpa, &holidays, toks[0..cnt]);
    }

    try out.flush();
}
```