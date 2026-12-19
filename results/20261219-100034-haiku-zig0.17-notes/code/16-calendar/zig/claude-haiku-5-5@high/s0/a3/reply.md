The problem is the signed-integer width trap. `{d:0>4}` on an `i64` prints a `+` sign for non-negative values, so dates come out as `+2024-+3-+1`. I cast the date fields and ISO week fields to `u64` before formatting them with a width. Nothing else changes.

```zig
const std = @import("std");

const TOTAL: i64 = 3652059;

const day_names = [_][]const u8{ "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday" };
const wd_names = [_][]const u8{ "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun" };

const Date = struct { y: i64, m: i64, d: i64 };
const YM = struct { y: i64, m: i64 };

fn isLeap(y: i64) bool {
    return (@mod(y, 4) == 0 and @mod(y, 100) != 0) or @mod(y, 400) == 0;
}

fn daysBefore(y: i64) i64 {
    const p = y - 1;
    return p * 365 + @divFloor(p, 4) - @divFloor(p, 100) + @divFloor(p, 400);
}

fn monthLen(y: i64, m: i64) i64 {
    const lens = [_]i64{ 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31 };
    if (m == 2 and isLeap(y)) return 29;
    const idx: usize = @intCast(m - 1);
    return lens[idx];
}

fn toNum(y: i64, m: i64, d: i64) i64 {
    var n = daysBefore(y);
    var i: i64 = 1;
    while (i < m) : (i += 1) {
        n += monthLen(y, i);
    }
    return n + d - 1;
}

fn yearOf(n: i64) i64 {
    var lo: i64 = 1;
    var hi: i64 = 9999;
    while (lo < hi) {
        const mid = @divFloor(lo + hi + 1, 2);
        if (daysBefore(mid) <= n) {
            lo = mid;
        } else {
            hi = mid - 1;
        }
    }
    return lo;
}

fn fromNum(n: i64) Date {
    const y = yearOf(n);
    var left = n - daysBefore(y);
    var m: i64 = 1;
    while (true) {
        const ml = monthLen(y, m);
        if (left < ml) break;
        left -= ml;
        m += 1;
    }
    return .{ .y = y, .m = m, .d = left + 1 };
}

fn weekdayOf(n: i64) i64 {
    return @mod(n, 7);
}

fn isoWeeks(y: i64) i64 {
    const w1 = weekdayOf(toNum(y, 1, 1));
    if (w1 == 3 or (isLeap(y) and w1 == 2)) return 53;
    return 52;
}

fn isoToNum(y: i64, ww: i64, d: i64) i64 {
    const j4 = toNum(y, 1, 4);
    const w4 = weekdayOf(j4);
    const mon1 = j4 - w4;
    return mon1 + (ww - 1) * 7 + (d - 1);
}

fn digitsVal(s: []const u8) ?i64 {
    var v: i64 = 0;
    for (s) |c| {
        if (c < '0' or c > '9') return null;
        v = v * 10 + @as(i64, c - '0');
    }
    return v;
}

fn parseDate(s: []const u8) ?i64 {
    if (s.len != 10) return null;
    if (s[4] != '-' or s[7] != '-') return null;
    const y = digitsVal(s[0..4]) orelse return null;
    const m = digitsVal(s[5..7]) orelse return null;
    const d = digitsVal(s[8..10]) orelse return null;
    if (y < 1 or y > 9999) return null;
    if (m < 1 or m > 12) return null;
    if (d < 1 or d > monthLen(y, m)) return null;
    return toNum(y, m, d);
}

fn parseMonth(s: []const u8) ?YM {
    if (s.len != 7) return null;
    if (s[4] != '-') return null;
    const y = digitsVal(s[0..4]) orelse return null;
    const m = digitsVal(s[5..7]) orelse return null;
    if (y < 1 or y > 9999) return null;
    if (m < 1 or m > 12) return null;
    return YM{ .y = y, .m = m };
}

fn parseWeek(s: []const u8) ?i64 {
    if (s.len != 10) return null;
    if (s[4] != '-' or s[5] != 'W' or s[8] != '-') return null;
    const y = digitsVal(s[0..4]) orelse return null;
    const ww = digitsVal(s[6..8]) orelse return null;
    const d = digitsVal(s[9..10]) orelse return null;
    if (y < 1 or y > 9999) return null;
    if (d < 1 or d > 7) return null;
    if (ww < 1 or ww > isoWeeks(y)) return null;
    return isoToNum(y, ww, d);
}

fn parseNum(s: []const u8) ?i64 {
    var t = s;
    var neg = false;
    if (t.len > 0 and t[0] == '-') {
        neg = true;
        t = t[1..];
    }
    if (t.len < 1 or t.len > 7) return null;
    const v = digitsVal(t) orelse return null;
    return if (neg) -v else v;
}

fn parseCount(s: []const u8) ?i64 {
    if (s.len == 1 and s[0] >= '1' and s[0] <= '5') return @as(i64, s[0] - '0');
    if (s.len == 2 and s[0] == '-' and s[1] >= '1' and s[1] <= '5') return -@as(i64, s[1] - '0');
    return null;
}

fn parseWeekday(s: []const u8) ?i64 {
    for (wd_names, 0..) |nm, i| {
        if (std.mem.eql(u8, s, nm)) return @as(i64, @intCast(i));
    }
    return null;
}

fn errOut(out: *std.Io.Writer, msg: []const u8) !void {
    try out.print("ERROR {s}\n", .{msg});
}

fn printDate(out: *std.Io.Writer, n: i64) !void {
    const dt = fromNum(n);
    const uy: u64 = @intCast(dt.y);
    const um: u64 = @intCast(dt.m);
    const ud: u64 = @intCast(dt.d);
    try out.print("{d:0>4}-{d:0>2}-{d:0>2}\n", .{ uy, um, ud });
}

fn weekCount(x: i64) i64 {
    return @divFloor(x, 7) * 5 + @min(@mod(x, 7), 5);
}

fn handle(out: *std.Io.Writer, gpa: std.mem.Allocator, hol: *std.ArrayList(i64), cmd: []const u8, args: []const []const u8) !void {
    if (std.mem.eql(u8, cmd, "valid")) {
        if (args.len != 1) return errOut(out, "bad query");
        if (parseDate(args[0]) != null) {
            try out.writeAll("YES\n");
        } else {
            try out.writeAll("NO\n");
        }
    } else if (std.mem.eql(u8, cmd, "weekday")) {
        if (args.len != 1) return errOut(out, "bad query");
        const a = parseDate(args[0]) orelse return errOut(out, "invalid date");
        try out.print("{s}\n", .{day_names[@intCast(weekdayOf(a))]});
    } else if (std.mem.eql(u8, cmd, "add")) {
        if (args.len != 2) return errOut(out, "bad query");
        const a = parseDate(args[0]) orelse return errOut(out, "invalid date");
        const k = parseNum(args[1]) orelse return errOut(out, "bad number");
        const r = a + k;
        if (r < 0 or r >= TOTAL) return errOut(out, "out of range");
        try printDate(out, r);
    } else if (std.mem.eql(u8, cmd, "diff")) {
        if (args.len != 2) return errOut(out, "bad query");
        const a = parseDate(args[0]) orelse return errOut(out, "invalid date");
        const b = parseDate(args[1]) orelse return errOut(out, "invalid date");
        try out.print("{d}\n", .{b - a});
    } else if (std.mem.eql(u8, cmd, "addmonths")) {
        if (args.len != 2) return errOut(out, "bad query");
        const a = parseDate(args[0]) orelse return errOut(out, "invalid date");
        const k = parseNum(args[1]) orelse return errOut(out, "bad number");
        const dt = fromNum(a);
        const total = dt.y * 12 + (dt.m - 1) + k;
        const ty = @divFloor(total, 12);
        const tm = @mod(total, 12) + 1;
        if (ty < 1 or ty > 9999) return errOut(out, "out of range");
        const td = @min(dt.d, monthLen(ty, tm));
        try printDate(out, toNum(ty, tm, td));
    } else if (std.mem.eql(u8, cmd, "isoweek")) {
        if (args.len != 1) return errOut(out, "bad query");
        const a = parseDate(args[0]) orelse return errOut(out, "invalid date");
        const w = weekdayOf(a);
        const t = a - w + 3;
        const ty = yearOf(t);
        const tday = t - daysBefore(ty) + 1;
        const wk = 1 + @divFloor(tday - 1, 7);
        const uy: u64 = @intCast(ty);
        const uw: u64 = @intCast(wk);
        const ud: u64 = @intCast(w + 1);
        try out.print("{d:0>4}-W{d:0>2}-{d}\n", .{ uy, uw, ud });
    } else if (std.mem.eql(u8, cmd, "fromiso")) {
        if (args.len != 1) return errOut(out, "bad query");
        const a = parseWeek(args[0]) orelse return errOut(out, "invalid date");
        if (a < 0 or a >= TOTAL) return errOut(out, "out of range");
        try printDate(out, a);
    } else if (std.mem.eql(u8, cmd, "nth")) {
        if (args.len != 3) return errOut(out, "bad query");
        const k = parseCount(args[0]) orelse return errOut(out, "bad number");
        const wd = parseWeekday(args[1]) orelse return errOut(out, "bad weekday");
        const ym = parseMonth(args[2]) orelse return errOut(out, "invalid date");
        const first = toNum(ym.y, ym.m, 1);
        const mlen = monthLen(ym.y, ym.m);
        var found: [31]i64 = undefined;
        var cnt: i64 = 0;
        var day: i64 = 1;
        while (day <= mlen) : (day += 1) {
            if (@mod(first + day - 1, 7) == wd) {
                found[@intCast(cnt)] = day;
                cnt += 1;
            }
        }
        const idx: i64 = if (k > 0) k - 1 else cnt + k;
        if (idx < 0 or idx >= cnt) {
            try out.writeAll("NONE\n");
        } else {
            try printDate(out, toNum(ym.y, ym.m, found[@intCast(idx)]));
        }
    } else if (std.mem.eql(u8, cmd, "workdays")) {
        if (args.len != 2) return errOut(out, "bad query");
        const a = parseDate(args[0]) orelse return errOut(out, "invalid date");
        const b = parseDate(args[1]) orelse return errOut(out, "invalid date");
        const lo = @min(a, b);
        const hi = @max(a, b);
        var c: i64 = weekCount(hi + 1) - weekCount(lo);
        for (hol.items) |h| {
            if (h >= lo and h <= hi and @mod(h, 7) < 5) c -= 1;
        }
        try out.print("{d}\n", .{c});
    } else if (std.mem.eql(u8, cmd, "holiday")) {
        if (args.len != 1) return errOut(out, "bad query");
        const a = parseDate(args[0]) orelse return errOut(out, "invalid date");
        var found = false;
        for (hol.items) |h| {
            if (h == a) {
                found = true;
                break;
            }
        }
        if (!found) try hol.append(gpa, a);
        try out.writeAll("OK\n");
    } else {
        return errOut(out, "bad query");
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

    var hol: std.ArrayList(i64) = .empty;

    var lines = std.mem.splitScalar(u8, input, '\n');
    while (lines.next()) |raw| {
        var toks: [128][]const u8 = undefined;
        var nt: usize = 0;
        var ti = std.mem.tokenizeAny(u8, raw, " \t");
        while (ti.next()) |t| {
            if (nt < 128) toks[nt] = t;
            nt += 1;
        }
        if (nt == 0) continue;
        if (nt > 128) {
            try errOut(out, "bad query");
            continue;
        }
        try handle(out, gpa, &hol, toks[0], toks[1..nt]);
    }

    try out.flush();
}
```