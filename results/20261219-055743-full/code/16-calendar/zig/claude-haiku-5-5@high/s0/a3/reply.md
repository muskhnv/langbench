The date output was wrong because the `{d:0>4}` / `{d:0>2}` format specs printed a spurious `+` sign on every padded field. I replaced all padded formatting with a small helper that writes zero-padded digits directly. The plain `{d}` integer output was already correct, so it stays as is.

```zig
const std = @import("std");

const YM = struct { y: i64, m: i64 };
const IsoT = struct { y: i64, w: i64, d: i64 };
const Civil = struct { y: i64, m: i64, d: i64 };

var in_buf: [1 << 21]u8 = undefined;
var out_buf: [1 << 20]u8 = undefined;
var out_len: usize = 0;
var tmp_buf: [256]u8 = undefined;
var holidays: [4096]i64 = undefined;
var nhol: usize = 0;

const day_names = [_][]const u8{ "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday" };
const wd_short = [_][]const u8{ "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun" };

fn emit(s: []const u8) void {
    @memcpy(out_buf[out_len..][0..s.len], s);
    out_len += s.len;
}

// Emit a non-negative integer zero-padded to exactly `width` digits.
fn emitPadded(v: i64, width: usize) void {
    var tmp: [20]u8 = undefined;
    var x = v;
    var k: usize = 0;
    while (k < width) : (k += 1) {
        tmp[width - 1 - k] = '0' + @as(u8, @intCast(@mod(x, 10)));
        x = @divFloor(x, 10);
    }
    emit(tmp[0..width]);
}

fn emitInt(v: i64) void {
    const s = std.fmt.bufPrint(&tmp_buf, "{d}", .{v}) catch unreachable;
    emit(s);
}

fn isLeap(y: i64) bool {
    return (@mod(y, 4) == 0 and @mod(y, 100) != 0) or @mod(y, 400) == 0;
}

fn monthLen(y: i64, m: i64) i64 {
    return switch (m) {
        2 => if (isLeap(y)) 29 else 28,
        4, 6, 9, 11 => 30,
        else => 31,
    };
}

fn yearLen(y: i64) i64 {
    return if (isLeap(y)) 366 else 365;
}

fn daysBeforeYear(y: i64) i64 {
    const p = y - 1;
    return p * 365 + @divFloor(p, 4) - @divFloor(p, 100) + @divFloor(p, 400);
}

fn daysFromCivil(y: i64, m: i64, d: i64) i64 {
    var n = daysBeforeYear(y);
    var mm: i64 = 1;
    while (mm < m) : (mm += 1) {
        n += monthLen(y, mm);
    }
    return n + d - 1;
}

fn civil(n: i64) Civil {
    var y: i64 = 1 + 400 * @divFloor(n, 146097);
    var rem = n - daysBeforeYear(y);
    while (true) {
        const yl = yearLen(y);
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

fn numWeeks(y: i64) i64 {
    const j1 = daysFromCivil(y, 1, 1);
    const w = @mod(j1, 7);
    return if (w == 3 or (isLeap(y) and w == 2)) 53 else 52;
}

fn isoWeekOf(n: i64) IsoT {
    const wd = @mod(n, 7);
    const thu = n - wd + 3;
    const c = civil(thu);
    const doy = thu - daysFromCivil(c.y, 1, 1) + 1;
    const w = 1 + @divFloor(doy - 1, 7);
    return .{ .y = c.y, .w = w, .d = wd + 1 };
}

fn maxDay() i64 {
    return daysFromCivil(9999, 12, 31);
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

fn parseDate(s: []const u8) ?i64 {
    if (s.len != 10 or s[4] != '-' or s[7] != '-') return null;
    const y = digitsVal(s[0..4]) orelse return null;
    const m = digitsVal(s[5..7]) orelse return null;
    const d = digitsVal(s[8..10]) orelse return null;
    if (y < 1 or m < 1 or m > 12) return null;
    if (d < 1 or d > monthLen(y, m)) return null;
    return daysFromCivil(y, m, d);
}

fn parseMonth(s: []const u8) ?YM {
    if (s.len != 7 or s[4] != '-') return null;
    const y = digitsVal(s[0..4]) orelse return null;
    const m = digitsVal(s[5..7]) orelse return null;
    if (y < 1 or m < 1 or m > 12) return null;
    return .{ .y = y, .m = m };
}

fn parseIso(s: []const u8) ?IsoT {
    if (s.len != 10 or s[4] != '-' or s[5] != 'W' or s[8] != '-') return null;
    const y = digitsVal(s[0..4]) orelse return null;
    const w = digitsVal(s[6..8]) orelse return null;
    const d = digitsVal(s[9..10]) orelse return null;
    if (y < 1) return null;
    if (d < 1 or d > 7) return null;
    if (w < 1 or w > numWeeks(y)) return null;
    return .{ .y = y, .w = w, .d = d };
}

fn parseNum(s: []const u8) ?i64 {
    if (s.len == 0) return null;
    const neg = s[0] == '-';
    const body = if (neg) s[1..] else s;
    if (body.len < 1 or body.len > 7) return null;
    const v = digitsVal(body) orelse return null;
    return if (neg) -v else v;
}

fn parseCount(s: []const u8) ?i64 {
    if (s.len == 1 and s[0] >= '1' and s[0] <= '5') {
        return @as(i64, s[0] - '0');
    }
    if (s.len == 2 and s[0] == '-' and s[1] >= '1' and s[1] <= '5') {
        return -@as(i64, s[1] - '0');
    }
    return null;
}

fn parseWd(s: []const u8) ?i64 {
    for (wd_short, 0..) |name, idx| {
        if (std.mem.eql(u8, s, name)) return @as(i64, @intCast(idx));
    }
    return null;
}

fn emitDate(n: i64) void {
    const c = civil(n);
    emitPadded(c.y, 4);
    emit("-");
    emitPadded(c.m, 2);
    emit("-");
    emitPadded(c.d, 2);
}

fn weekdaysUpTo(x: i64) i64 {
    const k = x + 1;
    return 5 * @divFloor(k, 7) + @min(@mod(k, 7), 5);
}

fn badQuery() void {
    emit("ERROR bad query\n");
}

fn invalidDate() void {
    emit("ERROR invalid date\n");
}

fn badNumber() void {
    emit("ERROR bad number\n");
}

fn badWeekday() void {
    emit("ERROR bad weekday\n");
}

fn outOfRange() void {
    emit("ERROR out of range\n");
}

fn processLine(line: []const u8) void {
    var toks: [128][]const u8 = undefined;
    var nt: usize = 0;
    var i: usize = 0;
    while (i < line.len) {
        while (i < line.len and (line[i] == ' ' or line[i] == '\t')) i += 1;
        if (i >= line.len) break;
        const st = i;
        while (i < line.len and line[i] != ' ' and line[i] != '\t') i += 1;
        if (nt < toks.len) toks[nt] = line[st..i];
        nt += 1;
    }
    if (nt == 0) return;
    if (nt > toks.len) {
        badQuery();
        return;
    }
    const cmd = toks[0];
    const a = toks[1..nt];
    const nargs = nt - 1;

    if (std.mem.eql(u8, cmd, "valid")) {
        if (nargs != 1) return badQuery();
        if (parseDate(a[0]) != null) emit("YES\n") else emit("NO\n");
    } else if (std.mem.eql(u8, cmd, "weekday")) {
        if (nargs != 1) return badQuery();
        const d = parseDate(a[0]) orelse return invalidDate();
        const wd: usize = @intCast(@mod(d, 7));
        emit(day_names[wd]);
        emit("\n");
    } else if (std.mem.eql(u8, cmd, "add")) {
        if (nargs != 2) return badQuery();
        const d = parseDate(a[0]) orelse return invalidDate();
        const n = parseNum(a[1]) orelse return badNumber();
        const r = d + n;
        if (r < 0 or r > maxDay()) return outOfRange();
        emitDate(r);
        emit("\n");
    } else if (std.mem.eql(u8, cmd, "diff")) {
        if (nargs != 2) return badQuery();
        const d1 = parseDate(a[0]) orelse return invalidDate();
        const d2 = parseDate(a[1]) orelse return invalidDate();
        emitInt(d2 - d1);
        emit("\n");
    } else if (std.mem.eql(u8, cmd, "addmonths")) {
        if (nargs != 2) return badQuery();
        const d = parseDate(a[0]) orelse return invalidDate();
        const n = parseNum(a[1]) orelse return badNumber();
        const c = civil(d);
        const total = c.y * 12 + (c.m - 1) + n;
        const ny = @divFloor(total, 12);
        const nm = @mod(total, 12) + 1;
        if (ny < 1 or ny > 9999) return outOfRange();
        const dd = @min(c.d, monthLen(ny, nm));
        emitDate(daysFromCivil(ny, nm, dd));
        emit("\n");
    } else if (std.mem.eql(u8, cmd, "isoweek")) {
        if (nargs != 1) return badQuery();
        const d = parseDate(a[0]) orelse return invalidDate();
        const iw = isoWeekOf(d);
        emitPadded(iw.y, 4);
        emit("-W");
        emitPadded(iw.w, 2);
        emit("-");
        emitInt(iw.d);
        emit("\n");
    } else if (std.mem.eql(u8, cmd, "fromiso")) {
        if (nargs != 1) return badQuery();
        const iso = parseIso(a[0]) orelse return invalidDate();
        const j4 = daysFromCivil(iso.y, 1, 4);
        const mon1 = j4 - @mod(j4, 7);
        const n = mon1 + 7 * (iso.w - 1) + (iso.d - 1);
        if (n < 0 or n > maxDay()) return outOfRange();
        emitDate(n);
        emit("\n");
    } else if (std.mem.eql(u8, cmd, "nth")) {
        if (nargs != 3) return badQuery();
        const k = parseCount(a[0]) orelse return badNumber();
        const wt = parseWd(a[1]) orelse return badWeekday();
        const ym = parseMonth(a[2]) orelse return invalidDate();
        const len = monthLen(ym.y, ym.m);
        const first = daysFromCivil(ym.y, ym.m, 1);
        const last = first + len - 1;
        const wdFirst = @mod(first, 7);
        const wdLast = @mod(last, 7);
        var day: i64 = 0;
        if (k > 0) {
            const off = @mod(wt - wdFirst, 7);
            day = 1 + off + 7 * (k - 1);
            if (day > len) {
                emit("NONE\n");
                return;
            }
        } else {
            const kk = -k;
            const off = @mod(wdLast - wt, 7);
            day = len - off - 7 * (kk - 1);
            if (day < 1) {
                emit("NONE\n");
                return;
            }
        }
        emitDate(daysFromCivil(ym.y, ym.m, day));
        emit("\n");
    } else if (std.mem.eql(u8, cmd, "workdays")) {
        if (nargs != 2) return badQuery();
        const d1 = parseDate(a[0]) orelse return invalidDate();
        const d2 = parseDate(a[1]) orelse return invalidDate();
        const lo = @min(d1, d2);
        const hi = @max(d1, d2);
        var cnt: i64 = weekdaysUpTo(hi) - weekdaysUpTo(lo - 1);
        for (holidays[0..nhol]) |h| {
            if (h >= lo and h <= hi and @mod(h, 7) < 5) cnt -= 1;
        }
        emitInt(cnt);
        emit("\n");
    } else if (std.mem.eql(u8, cmd, "holiday")) {
        if (nargs != 1) return badQuery();
        const d = parseDate(a[0]) orelse return invalidDate();
        var found = false;
        for (holidays[0..nhol]) |h| {
            if (h == d) {
                found = true;
                break;
            }
        }
        if (!found and nhol < holidays.len) {
            holidays[nhol] = d;
            nhol += 1;
        }
        emit("OK\n");
    } else {
        badQuery();
    }
}

pub fn main() void {
    // Read all of stdin using raw Linux syscalls (fd 0).
    var total: usize = 0;
    while (total < in_buf.len) {
        const r = std.os.linux.read(0, in_buf[total..].ptr, in_buf.len - total);
        const sr: isize = @bitCast(r);
        if (sr <= 0) break;
        total += r;
    }

    var start: usize = 0;
    var i: usize = 0;
    while (i <= total) : (i += 1) {
        if (i == total or in_buf[i] == '\n') {
            processLine(in_buf[start..i]);
            start = i + 1;
        }
    }

    // Write all output using raw Linux syscalls (fd 1).
    var off: usize = 0;
    while (off < out_len) {
        const w = std.os.linux.write(1, out_buf[off..out_len].ptr, out_len - off);
        const sw: isize = @bitCast(w);
        if (sw <= 0) break;
        off += w;
    }
}
```