The bug is in the zero-padded date formatting. `{d:0>4}` on signed `i64` values printed a `+` sign and didn't pad (e.g. `+3` instead of `03`). I replaced those specs with a manual padding helper that formats unsigned values, so no sign or fill logic is involved. The rest of the program is unchanged.

```zig
const std = @import("std");

var outbuf: [1 << 21]u8 = undefined;
var out_len: usize = 0;
var inbuf: [1 << 20]u8 = undefined;
var hol: [4096]i64 = undefined;
var nhol: usize = 0;
var max_ord: i64 = 0;

const full_names = [_][]const u8{ "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday" };
const wd_names = [_][]const u8{ "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun" };

fn appendStr(s: []const u8) void {
    @memcpy(outbuf[out_len..][0..s.len], s);
    out_len += s.len;
}

// Append a non-negative number, zero-padded to the given width.
fn appendNum(v: i64, width: usize) void {
    var tmp: [24]u8 = undefined;
    const u: u64 = @intCast(v);
    const s = std.fmt.bufPrint(&tmp, "{d}", .{u}) catch unreachable;
    var k: usize = s.len;
    while (k < width) : (k += 1) {
        outbuf[out_len] = '0';
        out_len += 1;
    }
    appendStr(s);
}

fn endLine() void {
    appendStr("\n");
}

fn println(comptime fmt: []const u8, args: anytype) void {
    const rem = outbuf[out_len..];
    const s = std.fmt.bufPrint(rem, fmt ++ "\n", args) catch return;
    out_len += s.len;
}

fn badQuery() void {
    println("ERROR bad query", .{});
}
fn invalidDate() void {
    println("ERROR invalid date", .{});
}
fn badNumber() void {
    println("ERROR bad number", .{});
}
fn badWeekday() void {
    println("ERROR bad weekday", .{});
}
fn outOfRange() void {
    println("ERROR out of range", .{});
}

fn isLeap(y: i64) bool {
    return (@mod(y, 4) == 0 and @mod(y, 100) != 0) or @mod(y, 400) == 0;
}

fn monthLen(y: i64, m: i64) i64 {
    return switch (m) {
        1, 3, 5, 7, 8, 10, 12 => 31,
        4, 6, 9, 11 => 30,
        2 => if (isLeap(y)) 29 else 28,
        else => 30,
    };
}

fn daysBefore(y: i64) i64 {
    const p = y - 1;
    return p * 365 + @divFloor(p, 4) - @divFloor(p, 100) + @divFloor(p, 400);
}

fn ordOf(y: i64, m: i64, d: i64) i64 {
    var r = daysBefore(y);
    var i: i64 = 1;
    while (i < m) : (i += 1) {
        r += monthLen(y, i);
    }
    return r + d - 1;
}

const Civil = struct { y: i64, m: i64, d: i64 };

fn civil(ord: i64) Civil {
    var y = @divFloor(ord, 366) + 1;
    while (daysBefore(y + 1) <= ord) y += 1;
    while (daysBefore(y) > ord) y -= 1;
    var doy = ord - daysBefore(y);
    var m: i64 = 1;
    while (doy >= monthLen(y, m)) {
        doy -= monthLen(y, m);
        m += 1;
    }
    return .{ .y = y, .m = m, .d = doy + 1 };
}

fn weeksIn(y: i64) i64 {
    const wdj = @mod(ordOf(y, 1, 1), 7);
    if (wdj == 3 or (isLeap(y) and wdj == 2)) return 53;
    return 52;
}

fn isoOf(ord: i64) [3]i64 {
    const wd = @mod(ord, 7);
    const t = ord - wd + 3;
    const yt = civil(t).y;
    const doy = t - daysBefore(yt);
    const w = @divFloor(doy, 7) + 1;
    return .{ yt, w, wd + 1 };
}

fn isDig(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn digitsVal(s: []const u8) ?i64 {
    if (s.len == 0) return null;
    var v: i64 = 0;
    for (s) |c| {
        if (!isDig(c)) return null;
        v = v * 10 + @as(i64, c - '0');
    }
    return v;
}

fn parseDate(s: []const u8) ?i64 {
    if (s.len != 10 or s[4] != '-' or s[7] != '-') return null;
    const y = digitsVal(s[0..4]) orelse return null;
    const m = digitsVal(s[5..7]) orelse return null;
    const d = digitsVal(s[8..10]) orelse return null;
    if (y < 1 or m < 1 or m > 12) return null;
    if (d < 1 or d > monthLen(y, m)) return null;
    return ordOf(y, m, d);
}

fn parseMonth(s: []const u8) ?[2]i64 {
    if (s.len != 7 or s[4] != '-') return null;
    const y = digitsVal(s[0..4]) orelse return null;
    const m = digitsVal(s[5..7]) orelse return null;
    if (y < 1 or m < 1 or m > 12) return null;
    return .{ y, m };
}

fn parseIso(s: []const u8) ?[3]i64 {
    if (s.len != 10 or s[4] != '-' or s[5] != 'W' or s[8] != '-') return null;
    const y = digitsVal(s[0..4]) orelse return null;
    const w = digitsVal(s[6..8]) orelse return null;
    const d = digitsVal(s[9..10]) orelse return null;
    if (y < 1) return null;
    if (w < 1 or w > weeksIn(y)) return null;
    if (d < 1 or d > 7) return null;
    return .{ y, w, d };
}

fn parseNum(s: []const u8) ?i64 {
    var neg = false;
    var t = s;
    if (t.len > 0 and t[0] == '-') {
        neg = true;
        t = t[1..];
    }
    if (t.len < 1 or t.len > 7) return null;
    const v = digitsVal(t) orelse return null;
    return if (neg) -v else v;
}

fn parseCount(s: []const u8) ?i64 {
    const names = [_][]const u8{ "1", "2", "3", "4", "5", "-1", "-2", "-3", "-4", "-5" };
    for (names, 0..) |n, i| {
        if (std.mem.eql(u8, s, n)) {
            if (i < 5) return @as(i64, @intCast(i)) + 1;
            return -(@as(i64, @intCast(i)) - 4);
        }
    }
    return null;
}

fn parseWd(s: []const u8) ?i64 {
    for (wd_names, 0..) |n, i| {
        if (std.mem.eql(u8, s, n)) return @intCast(i);
    }
    return null;
}

fn workCount(n: i64) i64 {
    return @divFloor(n, 7) * 5 + @min(@mod(n, 7), 5);
}

fn printDate(o: i64) void {
    const c = civil(o);
    appendNum(c.y, 4);
    appendStr("-");
    appendNum(c.m, 2);
    appendStr("-");
    appendNum(c.d, 2);
    endLine();
}

fn handle(t: []const []const u8, nt: usize) void {
    const cmd = t[0];
    const na = nt - 1;
    if (std.mem.eql(u8, cmd, "valid")) {
        if (na != 1) return badQuery();
        if (parseDate(t[1]) != null) {
            println("YES", .{});
        } else {
            println("NO", .{});
        }
    } else if (std.mem.eql(u8, cmd, "weekday")) {
        if (na != 1) return badQuery();
        const o = parseDate(t[1]) orelse return invalidDate();
        println("{s}", .{full_names[@intCast(@mod(o, 7))]});
    } else if (std.mem.eql(u8, cmd, "add")) {
        if (na != 2) return badQuery();
        const o = parseDate(t[1]) orelse return invalidDate();
        const n = parseNum(t[2]) orelse return badNumber();
        const r = o + n;
        if (r < 0 or r > max_ord) return outOfRange();
        printDate(r);
    } else if (std.mem.eql(u8, cmd, "diff")) {
        if (na != 2) return badQuery();
        const a = parseDate(t[1]) orelse return invalidDate();
        const b = parseDate(t[2]) orelse return invalidDate();
        println("{d}", .{b - a});
    } else if (std.mem.eql(u8, cmd, "addmonths")) {
        if (na != 2) return badQuery();
        const o = parseDate(t[1]) orelse return invalidDate();
        const n = parseNum(t[2]) orelse return badNumber();
        const c = civil(o);
        const total = c.y * 12 + (c.m - 1) + n;
        const ny = @divFloor(total, 12);
        const nm = @mod(total, 12) + 1;
        if (ny < 1 or ny > 9999) return outOfRange();
        const dd = @min(c.d, monthLen(ny, nm));
        printDate(ordOf(ny, nm, dd));
    } else if (std.mem.eql(u8, cmd, "isoweek")) {
        if (na != 1) return badQuery();
        const o = parseDate(t[1]) orelse return invalidDate();
        const p = isoOf(o);
        appendNum(p[0], 4);
        appendStr("-W");
        appendNum(p[1], 2);
        appendStr("-");
        appendNum(p[2], 1);
        endLine();
    } else if (std.mem.eql(u8, cmd, "fromiso")) {
        if (na != 1) return badQuery();
        const p = parseIso(t[1]) orelse return invalidDate();
        const jan4 = ordOf(p[0], 1, 4);
        const mon1 = jan4 - @mod(jan4, 7);
        const r = mon1 + (p[1] - 1) * 7 + (p[2] - 1);
        if (r < 0 or r > max_ord) return outOfRange();
        printDate(r);
    } else if (std.mem.eql(u8, cmd, "nth")) {
        if (na != 3) return badQuery();
        const k = parseCount(t[1]) orelse return badNumber();
        const wd = parseWd(t[2]) orelse return badWeekday();
        const ym = parseMonth(t[3]) orelse return invalidDate();
        const y = ym[0];
        const m = ym[1];
        const first = ordOf(y, m, 1);
        const wd1 = @mod(first, 7);
        const L = monthLen(y, m);
        if (k > 0) {
            const day = 1 + @mod(wd - wd1 + 7, 7) + 7 * (k - 1);
            if (day > L) {
                println("NONE", .{});
            } else {
                printDate(ordOf(y, m, day));
            }
        } else {
            const last = first + L - 1;
            const wdl = @mod(last, 7);
            const back = @mod(wdl - wd + 7, 7);
            const lastDay = L - back;
            const day = lastDay - 7 * (-k - 1);
            if (day < 1) {
                println("NONE", .{});
            } else {
                printDate(ordOf(y, m, day));
            }
        }
    } else if (std.mem.eql(u8, cmd, "workdays")) {
        if (na != 2) return badQuery();
        const a = parseDate(t[1]) orelse return invalidDate();
        const b = parseDate(t[2]) orelse return invalidDate();
        const lo = @min(a, b);
        const hi = @max(a, b);
        var cnt = workCount(hi + 1) - workCount(lo);
        for (hol[0..nhol]) |h| {
            if (h >= lo and h <= hi and @mod(h, 7) < 5) cnt -= 1;
        }
        println("{d}", .{cnt});
    } else if (std.mem.eql(u8, cmd, "holiday")) {
        if (na != 1) return badQuery();
        const o = parseDate(t[1]) orelse return invalidDate();
        var found = false;
        for (hol[0..nhol]) |h| {
            if (h == o) found = true;
        }
        if (!found) {
            hol[nhol] = o;
            nhol += 1;
        }
        println("OK", .{});
    } else {
        badQuery();
    }
}

pub fn main() void {
    max_ord = ordOf(9999, 12, 31);

    var in_len: usize = 0;
    const stdin = std.fs.File.stdin();
    while (true) {
        const n = stdin.read(inbuf[in_len..]) catch break;
        if (n == 0) break;
        in_len += n;
    }
    const input = inbuf[0..in_len];

    var it = std.mem.splitScalar(u8, input, '\n');
    while (it.next()) |line| {
        var toks: [12][]const u8 = undefined;
        var nt: usize = 0;
        var i: usize = 0;
        while (i < line.len) {
            if (line[i] == ' ' or line[i] == '\t') {
                i += 1;
                continue;
            }
            const st = i;
            while (i < line.len and line[i] != ' ' and line[i] != '\t') i += 1;
            if (nt < 12) toks[nt] = line[st..i];
            nt += 1;
        }
        if (nt == 0) continue;
        handle(toks[0..@min(nt, 12)], nt);
    }

    std.fs.File.stdout().writeAll(outbuf[0..out_len]) catch {};
}
```