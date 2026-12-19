The program converts every date to a day number (0001-01-01 is day 0) and answers each query with arithmetic on that number. It never steps through the calendar day by day.

- **Day number from a date:** `365·(y−1) + (y−1)/4 − (y−1)/100 + (y−1)/400`, plus the days of the earlier months, plus `d − 1`.
- **Date from a day number:** decompose the number into 400-, 100-, 4- and 1-year cycles, then walk the months of that year.
- **Weekday:** day 0 is a Monday, so the weekday is `n mod 7` (0 = Monday).
- **`isoweek`:** take the Thursday `T` of the date's week, then use `T`'s year and day of year.
- **`fromiso`:** start from the Monday of the week containing January 4 and add `(w−1)·7 + (d−1)`.
- **`addmonths`:** compute `Y·12 + (M−1) + N`, split it with floor division, then clamp the day to the target month's length.
- **`nth`:** find the first or last matching weekday in the month, then step by 7 days.
- **`workdays`:** count Monday–Friday days with a closed formula over whole weeks. Then subtract the stored holidays that fall in the range on a weekday. There are at most 3 000 holidays, kept deduplicated, so a linear scan is fast enough.
- **I/O:** it uses raw Linux `read`/`write` syscalls with a buffered output, to avoid depending on std I/O APIs that change between Zig versions.

```zig
const std = @import("std");
const linux = std.os.linux;

var out: [1 << 20]u8 = undefined;
var olen: usize = 0;

fn flush() void {
    var off: usize = 0;
    while (off < olen) {
        const r = linux.write(1, out[off..].ptr, olen - off);
        if (r == 0 or r > olen - off) break;
        off += r;
    }
    olen = 0;
}

fn put(s: []const u8) void {
    if (olen + s.len > out.len) flush();
    @memcpy(out[olen .. olen + s.len], s);
    olen += s.len;
}

fn putc(c: u8) void {
    if (olen + 1 > out.len) flush();
    out[olen] = c;
    olen += 1;
}

fn putInt(v0: i64) void {
    var v = v0;
    if (v < 0) {
        putc('-');
        v = -v;
    }
    var buf: [24]u8 = undefined;
    var i: usize = buf.len;
    if (v == 0) {
        putc('0');
        return;
    }
    while (v > 0) {
        i -= 1;
        buf[i] = @intCast(@as(i64, '0') + @mod(v, 10));
        v = @divTrunc(v, 10);
    }
    put(buf[i..]);
}

fn putPad(v: i64, width: usize) void {
    var buf: [8]u8 = undefined;
    var x = v;
    var i: usize = width;
    while (i > 0) {
        i -= 1;
        buf[i] = @intCast(@as(i64, '0') + @mod(x, 10));
        x = @divTrunc(x, 10);
    }
    put(buf[0..width]);
}

fn isLeap(y: i64) bool {
    return (@mod(y, 4) == 0 and @mod(y, 100) != 0) or @mod(y, 400) == 0;
}

const mlens = [_]i64{ 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31 };

fn monthLen(y: i64, m: i64) i64 {
    if (m == 2 and isLeap(y)) return 29;
    return mlens[@intCast(m - 1)];
}

fn dayNo(y: i64, m: i64, d: i64) i64 {
    const p = y - 1;
    var n: i64 = 365 * p + @divFloor(p, 4) - @divFloor(p, 100) + @divFloor(p, 400);
    var i: i64 = 1;
    while (i < m) : (i += 1) n += monthLen(y, i);
    return n + d - 1;
}

const Date = struct { y: i64, m: i64, d: i64, doy: i64 };

fn fromDay(n: i64) Date {
    const n400 = @divFloor(n, 146097);
    var r = @mod(n, 146097);
    var n100 = @divFloor(r, 36524);
    if (n100 > 3) n100 = 3;
    r -= n100 * 36524;
    const n4 = @divFloor(r, 1461);
    r = @mod(r, 1461);
    var n1 = @divFloor(r, 365);
    if (n1 > 3) n1 = 3;
    r -= n1 * 365;
    const y = 400 * n400 + 100 * n100 + 4 * n4 + n1 + 1;
    const doy = r + 1;
    var m: i64 = 1;
    while (r >= monthLen(y, m)) {
        r -= monthLen(y, m);
        m += 1;
    }
    return .{ .y = y, .m = m, .d = r + 1, .doy = doy };
}

fn putDate(n: i64) void {
    const dt = fromDay(n);
    putPad(dt.y, 4);
    putc('-');
    putPad(dt.m, 2);
    putc('-');
    putPad(dt.d, 2);
    putc('\n');
}

fn isDig(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn digs(s: []const u8) ?i64 {
    var v: i64 = 0;
    for (s) |c| {
        if (!isDig(c)) return null;
        v = v * 10 + @as(i64, c - '0');
    }
    return v;
}

fn parseDate(t: []const u8) ?i64 {
    if (t.len != 10 or t[4] != '-' or t[7] != '-') return null;
    const y = digs(t[0..4]) orelse return null;
    const m = digs(t[5..7]) orelse return null;
    const d = digs(t[8..10]) orelse return null;
    if (y < 1 or y > 9999 or m < 1 or m > 12) return null;
    if (d < 1 or d > monthLen(y, m)) return null;
    return dayNo(y, m, d);
}

const YM = struct { y: i64, m: i64 };

fn parseMonth(t: []const u8) ?YM {
    if (t.len != 7 or t[4] != '-') return null;
    const y = digs(t[0..4]) orelse return null;
    const m = digs(t[5..7]) orelse return null;
    if (y < 1 or y > 9999 or m < 1 or m > 12) return null;
    return .{ .y = y, .m = m };
}

fn isoWeeks(y: i64) i64 {
    const wd = @mod(dayNo(y, 1, 1), 7);
    if (wd == 3 or (wd == 2 and isLeap(y))) return 53;
    return 52;
}

fn parseIso(t: []const u8) ?i64 {
    if (t.len != 10 or t[4] != '-' or t[5] != 'W' or t[8] != '-') return null;
    const y = digs(t[0..4]) orelse return null;
    const w = digs(t[6..8]) orelse return null;
    const d = digs(t[9..10]) orelse return null;
    if (y < 1 or y > 9999 or d < 1 or d > 7) return null;
    if (w < 1 or w > isoWeeks(y)) return null;
    const j = dayNo(y, 1, 4);
    const mon1 = j - @mod(j, 7);
    return mon1 + (w - 1) * 7 + (d - 1);
}

fn parseNum(t: []const u8) ?i64 {
    var s = t;
    var neg = false;
    if (s.len > 0 and s[0] == '-') {
        neg = true;
        s = s[1..];
    }
    if (s.len < 1 or s.len > 7) return null;
    const v = digs(s) orelse return null;
    return if (neg) -v else v;
}

fn parseCount(t: []const u8) ?i64 {
    var s = t;
    var neg = false;
    if (s.len > 0 and s[0] == '-') {
        neg = true;
        s = s[1..];
    }
    if (s.len != 1) return null;
    if (s[0] < '1' or s[0] > '5') return null;
    const v: i64 = @as(i64, s[0] - '0');
    return if (neg) -v else v;
}

const wdShort = [_][]const u8{ "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun" };
const wdLong = [_][]const u8{ "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday" };

fn parseWd(t: []const u8) ?i64 {
    for (wdShort, 0..) |s, i| {
        if (std.mem.eql(u8, s, t)) return @intCast(i);
    }
    return null;
}

var MAXD: i64 = 0;

var holidays: [8192]i64 = undefined;
var nh: usize = 0;

fn eq(a: []const u8, b: []const u8) bool {
    return std.mem.eql(u8, a, b);
}

fn badQuery() void {
    put("ERROR bad query\n");
}
fn badDate() void {
    put("ERROR invalid date\n");
}
fn badNum() void {
    put("ERROR bad number\n");
}
fn outRange() void {
    put("ERROR out of range\n");
}

fn wcount(n: i64) i64 {
    // number of weekdays in [0, n)
    const r = @mod(n, 7);
    return @divFloor(n, 7) * 5 + (if (r < 5) r else 5);
}

fn handle(line: []const u8) void {
    var toks: [8][]const u8 = undefined;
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
    const cmd = toks[0];
    const na = nt - 1;
    if (eq(cmd, "valid")) {
        if (na != 1) return badQuery();
        if (parseDate(toks[1]) != null) put("YES\n") else put("NO\n");
    } else if (eq(cmd, "weekday")) {
        if (na != 1) return badQuery();
        const n = parseDate(toks[1]) orelse return badDate();
        put(wdLong[@intCast(@mod(n, 7))]);
        putc('\n');
    } else if (eq(cmd, "add")) {
        if (na != 2) return badQuery();
        const n = parseDate(toks[1]) orelse return badDate();
        const k = parseNum(toks[2]) orelse return badNum();
        const r = n + k;
        if (r < 0 or r > MAXD) return outRange();
        putDate(r);
    } else if (eq(cmd, "diff")) {
        if (na != 2) return badQuery();
        const a = parseDate(toks[1]) orelse return badDate();
        const b = parseDate(toks[2]) orelse return badDate();
        putInt(b - a);
        putc('\n');
    } else if (eq(cmd, "addmonths")) {
        if (na != 2) return badQuery();
        const n = parseDate(toks[1]) orelse return badDate();
        const k = parseNum(toks[2]) orelse return badNum();
        const dt = fromDay(n);
        const total = dt.y * 12 + (dt.m - 1) + k;
        const ny = @divFloor(total, 12);
        const nm = @mod(total, 12) + 1;
        if (ny < 1 or ny > 9999) return outRange();
        var d = dt.d;
        const ml = monthLen(ny, nm);
        if (d > ml) d = ml;
        putDate(dayNo(ny, nm, d));
    } else if (eq(cmd, "isoweek")) {
        if (na != 1) return badQuery();
        const n = parseDate(toks[1]) orelse return badDate();
        const wd = @mod(n, 7);
        const t = n - wd + 3;
        const dt = fromDay(t);
        const w = 1 + @divFloor(dt.doy - 1, 7);
        putPad(dt.y, 4);
        put("-W");
        putPad(w, 2);
        putc('-');
        putInt(wd + 1);
        putc('\n');
    } else if (eq(cmd, "fromiso")) {
        if (na != 1) return badQuery();
        const r = parseIso(toks[1]) orelse return badDate();
        if (r < 0 or r > MAXD) return outRange();
        putDate(r);
    } else if (eq(cmd, "nth")) {
        if (na != 3) return badQuery();
        const k = parseCount(toks[1]) orelse return badNum();
        const w = parseWd(toks[2]) orelse {
            put("ERROR bad weekday\n");
            return;
        };
        const ym = parseMonth(toks[3]) orelse return badDate();
        const f = dayNo(ym.y, ym.m, 1);
        const l = f + monthLen(ym.y, ym.m) - 1;
        if (k > 0) {
            const first = f + @mod(w - @mod(f, 7), 7);
            const d = first + (k - 1) * 7;
            if (d > l) put("NONE\n") else putDate(d);
        } else {
            const last = l - @mod(@mod(l, 7) - w, 7);
            const d = last - (-k - 1) * 7;
            if (d < f) put("NONE\n") else putDate(d);
        }
    } else if (eq(cmd, "workdays")) {
        if (na != 2) return badQuery();
        var a = parseDate(toks[1]) orelse return badDate();
        var b = parseDate(toks[2]) orelse return badDate();
        if (a > b) {
            const t = a;
            a = b;
            b = t;
        }
        var c = wcount(b + 1) - wcount(a);
        for (holidays[0..nh]) |h| {
            if (h >= a and h <= b and @mod(h, 7) < 5) c -= 1;
        }
        putInt(c);
        putc('\n');
    } else if (eq(cmd, "holiday")) {
        if (na != 1) return badQuery();
        const n = parseDate(toks[1]) orelse return badDate();
        var found = false;
        for (holidays[0..nh]) |h| {
            if (h == n) {
                found = true;
                break;
            }
        }
        if (!found and nh < holidays.len) {
            holidays[nh] = n;
            nh += 1;
        }
        put("OK\n");
    } else {
        badQuery();
    }
}

var ibuf: [65536]u8 = undefined;
var lbuf: [4096]u8 = undefined;

pub fn main() void {
    MAXD = dayNo(9999, 12, 31);
    var ll: usize = 0;
    while (true) {
        const r = linux.read(0, &ibuf, ibuf.len);
        if (r == 0 or r > ibuf.len) break;
        for (ibuf[0..r]) |c| {
            if (c == '\n') {
                handle(lbuf[0..ll]);
                ll = 0;
            } else if (ll < lbuf.len) {
                lbuf[ll] = c;
                ll += 1;
            }
        }
    }
    if (ll > 0) handle(lbuf[0..ll]);
    flush();
}
```