The bug was in the zero-padded number formatting. The `{d:0>4}` specifier printed a leading `+` on the padded fields, so dates came out as `+2024-+3-+1`. I replaced those format strings with a small helper that writes zero-padded digits directly into the output buffer. The rest of the program is unchanged.

```zig
const std = @import("std");

var in_buf: [1 << 21]u8 = undefined;
var out_buf: [1 << 21]u8 = undefined;
var out_len: usize = 0;
var holidays: [4096]i64 = undefined;
var hcount: usize = 0;

const Civil = struct { y: i64, m: i64, d: i64 };
const WeekDate = struct { y: i64, ww: i64, d: i64 };

const wdnames = [_][]const u8{ "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun" };
const fullnames = [_][]const u8{ "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday" };

fn emit(comptime fmt: []const u8, args: anytype) void {
    const s = std.fmt.bufPrint(out_buf[out_len..], fmt, args) catch return;
    out_len += s.len;
}

fn putByte(c: u8) void {
    out_buf[out_len] = c;
    out_len += 1;
}

fn putBytes(s: []const u8) void {
    for (s) |c| putByte(c);
}

// Writes v as a non-negative decimal number, zero padded to width.
fn putPad(v: i64, width: usize) void {
    var x = v;
    var k: usize = width;
    while (k > 0) {
        k -= 1;
        const digit: u8 = @intCast(@mod(x, 10));
        out_buf[out_len + k] = '0' + digit;
        x = @divFloor(x, 10);
    }
    out_len += width;
}

fn bad() void {
    putBytes("ERROR bad query\n");
}
fn badDate() void {
    putBytes("ERROR invalid date\n");
}
fn badNum() void {
    putBytes("ERROR bad number\n");
}
fn badWd() void {
    putBytes("ERROR bad weekday\n");
}
fn outRange() void {
    putBytes("ERROR out of range\n");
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

fn daysFromCivil(y: i64, m: i64, d: i64) i64 {
    const y1 = y - 1;
    var days: i64 = 365 * y1 + @divFloor(y1, 4) - @divFloor(y1, 100) + @divFloor(y1, 400);
    var mi: i64 = 1;
    while (mi < m) : (mi += 1) {
        days += monthLen(y, mi);
    }
    return days + d - 1;
}

fn maxDay() i64 {
    return daysFromCivil(9999, 12, 31);
}

fn civilFromDays(n: i64) Civil {
    var y: i64 = 1;
    var rem = n;
    while (true) {
        const yl: i64 = if (isLeap(y)) 366 else 365;
        if (rem < yl) break;
        rem -= yl;
        y += 1;
    }
    var m: i64 = 1;
    while (rem >= monthLen(y, m)) {
        rem -= monthLen(y, m);
        m += 1;
    }
    return .{ .y = y, .m = m, .d = rem + 1 };
}

// 0 = Monday ... 6 = Sunday
fn weekday(n: i64) i64 {
    return @mod(n, 7);
}

fn weeksIn(y: i64) i64 {
    const wd1 = weekday(daysFromCivil(y, 1, 1));
    if (wd1 == 3 or (isLeap(y) and wd1 == 2)) return 53;
    return 52;
}

fn digitsVal(s: []const u8) ?i64 {
    var v: i64 = 0;
    for (s) |c| {
        if (c < '0' or c > '9') return null;
        v = v * 10 + @as(i64, c - '0');
    }
    return v;
}

fn parseDate(t: []const u8) ?Civil {
    if (t.len != 10 or t[4] != '-' or t[7] != '-') return null;
    const y = digitsVal(t[0..4]) orelse return null;
    const m = digitsVal(t[5..7]) orelse return null;
    const d = digitsVal(t[8..10]) orelse return null;
    if (y < 1 or m < 1 or m > 12) return null;
    if (d < 1 or d > monthLen(y, m)) return null;
    return Civil{ .y = y, .m = m, .d = d };
}

fn parseMonth(t: []const u8) ?Civil {
    if (t.len != 7 or t[4] != '-') return null;
    const y = digitsVal(t[0..4]) orelse return null;
    const m = digitsVal(t[5..7]) orelse return null;
    if (y < 1 or m < 1 or m > 12) return null;
    return Civil{ .y = y, .m = m, .d = 1 };
}

fn parseWeek(t: []const u8) ?WeekDate {
    if (t.len != 10 or t[4] != '-' or t[5] != 'W' or t[8] != '-') return null;
    const y = digitsVal(t[0..4]) orelse return null;
    const ww = digitsVal(t[6..8]) orelse return null;
    const d = digitsVal(t[9..10]) orelse return null;
    if (y < 1) return null;
    if (ww < 1 or ww > weeksIn(y)) return null;
    if (d < 1 or d > 7) return null;
    return WeekDate{ .y = y, .ww = ww, .d = d };
}

fn parseNumber(t: []const u8) ?i64 {
    var s = t;
    var neg = false;
    if (s.len > 0 and s[0] == '-') {
        neg = true;
        s = s[1..];
    }
    if (s.len < 1 or s.len > 7) return null;
    const v = digitsVal(s) orelse return null;
    return if (neg) -v else v;
}

fn parseCount(t: []const u8) ?i64 {
    if (t.len == 1 and t[0] >= '1' and t[0] <= '5') {
        return @as(i64, t[0] - '0');
    }
    if (t.len == 2 and t[0] == '-' and t[1] >= '1' and t[1] <= '5') {
        return -@as(i64, t[1] - '0');
    }
    return null;
}

fn parseWeekday(t: []const u8) ?i64 {
    for (wdnames, 0..) |name, i| {
        if (std.mem.eql(u8, t, name)) return @as(i64, @intCast(i));
    }
    return null;
}

fn printDate(c: Civil) void {
    putPad(c.y, 4);
    putByte('-');
    putPad(c.m, 2);
    putByte('-');
    putPad(c.d, 2);
    putByte('\n');
}

fn fCount(n: i64) i64 {
    return @divFloor(n, 7) * 5 + @min(@mod(n, 7), 5);
}

fn isHoliday(dn: i64) bool {
    for (holidays[0..hcount]) |h| {
        if (h == dn) return true;
    }
    return false;
}

fn process(t: []const []const u8) void {
    const n = t.len;
    if (n == 0) return;
    const cmd = t[0];

    if (std.mem.eql(u8, cmd, "valid")) {
        if (n != 2) return bad();
        if (parseDate(t[1]) != null) {
            putBytes("YES\n");
        } else {
            putBytes("NO\n");
        }
    } else if (std.mem.eql(u8, cmd, "weekday")) {
        if (n != 2) return bad();
        const dt = parseDate(t[1]) orelse return badDate();
        const wd = weekday(daysFromCivil(dt.y, dt.m, dt.d));
        putBytes(fullnames[@intCast(wd)]);
        putByte('\n');
    } else if (std.mem.eql(u8, cmd, "add")) {
        if (n != 3) return bad();
        const dt = parseDate(t[1]) orelse return badDate();
        const nn = parseNumber(t[2]) orelse return badNum();
        const r = daysFromCivil(dt.y, dt.m, dt.d) + nn;
        if (r < 0 or r > maxDay()) return outRange();
        printDate(civilFromDays(r));
    } else if (std.mem.eql(u8, cmd, "diff")) {
        if (n != 3) return bad();
        const d1 = parseDate(t[1]) orelse return badDate();
        const d2 = parseDate(t[2]) orelse return badDate();
        const a = daysFromCivil(d1.y, d1.m, d1.d);
        const b = daysFromCivil(d2.y, d2.m, d2.d);
        emit("{d}\n", .{b - a});
    } else if (std.mem.eql(u8, cmd, "addmonths")) {
        if (n != 3) return bad();
        const dt = parseDate(t[1]) orelse return badDate();
        const nn = parseNumber(t[2]) orelse return badNum();
        const total = dt.y * 12 + (dt.m - 1) + nn;
        const ty = @divFloor(total, 12);
        const tm = @mod(total, 12) + 1;
        if (ty < 1 or ty > 9999) return outRange();
        const td = @min(dt.d, monthLen(ty, tm));
        printDate(Civil{ .y = ty, .m = tm, .d = td });
    } else if (std.mem.eql(u8, cmd, "isoweek")) {
        if (n != 2) return bad();
        const dt = parseDate(t[1]) orelse return badDate();
        const dn = daysFromCivil(dt.y, dt.m, dt.d);
        const wd = weekday(dn);
        const thu = dn - wd + 3;
        const cT = civilFromDays(thu);
        const iy = cT.y;
        const tdoy = thu - daysFromCivil(iy, 1, 1) + 1;
        const week = 1 + @divFloor(tdoy - 1, 7);
        putPad(iy, 4);
        putBytes("-W");
        putPad(week, 2);
        putByte('-');
        putPad(wd + 1, 1);
        putByte('\n');
    } else if (std.mem.eql(u8, cmd, "fromiso")) {
        if (n != 2) return bad();
        const wk = parseWeek(t[1]) orelse return badDate();
        const j4 = daysFromCivil(wk.y, 1, 4);
        const w4 = weekday(j4);
        const mon1 = j4 - w4;
        const r = mon1 + (wk.ww - 1) * 7 + (wk.d - 1);
        if (r < 0 or r > maxDay()) return outRange();
        printDate(civilFromDays(r));
    } else if (std.mem.eql(u8, cmd, "nth")) {
        if (n != 4) return bad();
        const k = parseCount(t[1]) orelse return badNum();
        const wd = parseWeekday(t[2]) orelse return badWd();
        const mt = parseMonth(t[3]) orelse return badDate();
        const L = monthLen(mt.y, mt.m);
        const first = daysFromCivil(mt.y, mt.m, 1);
        const fwd = weekday(first);
        var day: i64 = 0;
        if (k > 0) {
            const off = @mod(wd - fwd + 7, 7);
            day = 1 + off + 7 * (k - 1);
            if (day > L) {
                putBytes("NONE\n");
                return;
            }
        } else {
            const last = daysFromCivil(mt.y, mt.m, L);
            const lwd = weekday(last);
            const off = @mod(lwd - wd + 7, 7);
            day = L - off - 7 * (-k - 1);
            if (day < 1) {
                putBytes("NONE\n");
                return;
            }
        }
        printDate(Civil{ .y = mt.y, .m = mt.m, .d = day });
    } else if (std.mem.eql(u8, cmd, "workdays")) {
        if (n != 3) return bad();
        const d1 = parseDate(t[1]) orelse return badDate();
        const d2 = parseDate(t[2]) orelse return badDate();
        const a1 = daysFromCivil(d1.y, d1.m, d1.d);
        const a2 = daysFromCivil(d2.y, d2.m, d2.d);
        const lo = @min(a1, a2);
        const hi = @max(a1, a2);
        var cnt: i64 = fCount(hi + 1) - fCount(lo);
        for (holidays[0..hcount]) |h| {
            if (h >= lo and h <= hi and weekday(h) < 5) cnt -= 1;
        }
        emit("{d}\n", .{cnt});
    } else if (std.mem.eql(u8, cmd, "holiday")) {
        if (n != 2) return bad();
        const dt = parseDate(t[1]) orelse return badDate();
        const dn = daysFromCivil(dt.y, dt.m, dt.d);
        if (!isHoliday(dn) and hcount < holidays.len) {
            holidays[hcount] = dn;
            hcount += 1;
        }
        putBytes("OK\n");
    } else {
        bad();
    }
}

fn isWs(c: u8) bool {
    return c == ' ' or c == '\t' or c == '\r';
}

fn processLine(line: []const u8) void {
    var tbuf: [128][]const u8 = undefined;
    var cnt: usize = 0;
    var i: usize = 0;
    while (i < line.len) {
        while (i < line.len and isWs(line[i])) i += 1;
        if (i >= line.len) break;
        var j = i;
        while (j < line.len and !isWs(line[j])) j += 1;
        if (cnt < 128) {
            tbuf[cnt] = line[i..j];
        }
        cnt += 1;
        i = j;
    }
    if (cnt == 0) return;
    const m = @min(cnt, 128);
    process(tbuf[0..m]);
}

pub fn main() void {
    var total: usize = 0;
    while (total < in_buf.len) {
        const k = std.posix.read(std.posix.STDIN_FILENO, in_buf[total..]) catch break;
        if (k == 0) break;
        total += k;
    }

    var start: usize = 0;
    var i: usize = 0;
    while (i <= total) : (i += 1) {
        if (i == total or in_buf[i] == '\n') {
            processLine(in_buf[start..i]);
            start = i + 1;
        }
    }

    var written: usize = 0;
    while (written < out_len) {
        const w = std.posix.write(std.posix.STDOUT_FILENO, out_buf[written..out_len]) catch break;
        if (w == 0) break;
        written += w;
    }
}
```