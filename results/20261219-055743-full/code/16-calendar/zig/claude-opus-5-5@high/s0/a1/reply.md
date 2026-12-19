The program indexes every date by its day count from 0001-01-01. That day is Monday and gets index 0, so the weekday is simply the index mod 7. Converting between dates and day counts uses Howard Hinnant's civil-date formulas, so no query ever steps day by day.

Not compiled or run here; the I/O layer is the main risk:
- Reading and writing go directly through `std.os.linux` system calls, which assumes a Linux target. This sidesteps the `std.io`/`std.Io` interface, which has changed between recent Zig releases. I can't confirm what 0.17.1 exposes.
- Input is read into a fixed 16 MiB buffer, so anything past that is silently ignored.
- Output goes into a 1 MiB buffer that is written once at exit.

```zig
const std = @import("std");
const linux = std.os.linux;

var inbuf: [1 << 24]u8 = undefined;
var outbuf: [1 << 20]u8 = undefined;
var olen: usize = 0;

var hol: [4096]i64 = undefined;
var hcount: usize = 0;

fn put(s: []const u8) void {
    for (s) |c| {
        outbuf[olen] = c;
        olen += 1;
    }
}
fn putc(c: u8) void {
    outbuf[olen] = c;
    olen += 1;
}
fn putPad(v: i64, width: usize) void {
    var tmp: [24]u8 = undefined;
    var n: usize = 0;
    var x: u64 = @intCast(v);
    while (true) {
        tmp[n] = @intCast('0' + x % 10);
        n += 1;
        x /= 10;
        if (x == 0) break;
    }
    while (n < width) {
        tmp[n] = '0';
        n += 1;
    }
    while (n > 0) {
        n -= 1;
        putc(tmp[n]);
    }
}
fn putInt(v: i64) void {
    if (v < 0) {
        putc('-');
        putPad(-v, 1);
    } else putPad(v, 1);
}

fn dv(a: i64, b: i64) i64 {
    return @divFloor(a, b);
}
fn md(a: i64, b: i64) i64 {
    return @mod(a, b);
}

fn isLeap(y: i64) bool {
    return (md(y, 4) == 0 and md(y, 100) != 0) or md(y, 400) == 0;
}
fn monthLen(y: i64, m: i64) i64 {
    return switch (m) {
        1, 3, 5, 7, 8, 10, 12 => 31,
        4, 6, 9, 11 => 30,
        else => if (isLeap(y)) 29 else 28,
    };
}

fn dnum(y0: i64, m: i64, d: i64) i64 {
    const y = if (m <= 2) y0 - 1 else y0;
    const era = dv(y, 400);
    const yoe = y - era * 400;
    const mm: i64 = if (m > 2) m - 3 else m + 9;
    const doy = dv(153 * mm + 2, 5) + d - 1;
    const doe = yoe * 365 + dv(yoe, 4) - dv(yoe, 100) + doy;
    return era * 146097 + doe - 719468 + 719162;
}

const YMD = struct { y: i64, m: i64, d: i64 };
fn ymd(n: i64) YMD {
    const z = n - 719162 + 719468;
    const era = dv(z, 146097);
    const doe = z - era * 146097;
    const yoe = dv(doe - dv(doe, 1460) + dv(doe, 36524) - dv(doe, 146096), 365);
    const y = yoe + era * 400;
    const doy = doe - (365 * yoe + dv(yoe, 4) - dv(yoe, 100));
    const mp = dv(5 * doy + 2, 153);
    const d = doy - dv(153 * mp + 2, 5) + 1;
    const m: i64 = if (mp < 10) mp + 3 else mp - 9;
    return .{ .y = if (m <= 2) y + 1 else y, .m = m, .d = d };
}

fn putDate(n: i64) void {
    const r = ymd(n);
    putPad(r.y, 4);
    putc('-');
    putPad(r.m, 2);
    putc('-');
    putPad(r.d, 2);
}

fn isDig(c: u8) bool {
    return c >= '0' and c <= '9';
}
fn digs(s: []const u8) i64 {
    var v: i64 = 0;
    for (s) |c| v = v * 10 + (c - '0');
    return v;
}

fn parseDate(s: []const u8) ?i64 {
    if (s.len != 10) return null;
    for (s, 0..) |c, i| {
        if (i == 4 or i == 7) {
            if (c != '-') return null;
        } else if (!isDig(c)) return null;
    }
    const y = digs(s[0..4]);
    const m = digs(s[5..7]);
    const d = digs(s[8..10]);
    if (y < 1 or m < 1 or m > 12 or d < 1 or d > monthLen(y, m)) return null;
    return dnum(y, m, d);
}

const YM = struct { y: i64, m: i64 };
fn parseMonth(s: []const u8) ?YM {
    if (s.len != 7) return null;
    for (s, 0..) |c, i| {
        if (i == 4) {
            if (c != '-') return null;
        } else if (!isDig(c)) return null;
    }
    const y = digs(s[0..4]);
    const m = digs(s[5..7]);
    if (y < 1 or m < 1 or m > 12) return null;
    return .{ .y = y, .m = m };
}

fn isoWeeks(y: i64) i64 {
    const w = md(dnum(y, 1, 1), 7);
    if (w == 3 or (isLeap(y) and w == 2)) return 53;
    return 52;
}

fn parseIso(s: []const u8) ?i64 {
    if (s.len != 10) return null;
    for (s, 0..) |c, i| {
        if (i == 4 or i == 8) {
            if (c != '-') return null;
        } else if (i == 5) {
            if (c != 'W') return null;
        } else if (!isDig(c)) return null;
    }
    const y = digs(s[0..4]);
    const w = digs(s[6..8]);
    const d = digs(s[9..10]);
    if (y < 1 or d < 1 or d > 7 or w < 1 or w > isoWeeks(y)) return null;
    const j4 = dnum(y, 1, 4);
    const mon1 = j4 - md(j4, 7);
    return mon1 + (w - 1) * 7 + (d - 1);
}

fn parseNum(s: []const u8) ?i64 {
    var neg = false;
    var t = s;
    if (t.len > 0 and t[0] == '-') {
        neg = true;
        t = t[1..];
    }
    if (t.len < 1 or t.len > 7) return null;
    for (t) |c| if (!isDig(c)) return null;
    const v = digs(t);
    return if (neg) -v else v;
}

fn parseK(s: []const u8) ?i64 {
    if (s.len == 1 and s[0] >= '1' and s[0] <= '5') return @as(i64, s[0] - '0');
    if (s.len == 2 and s[0] == '-' and s[1] >= '1' and s[1] <= '5') return -@as(i64, s[1] - '0');
    return null;
}

const wdShort = [_][]const u8{ "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun" };
const wdLong = [_][]const u8{ "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday" };

fn parseWD(s: []const u8) ?i64 {
    for (wdShort, 0..) |w, i| {
        if (std.mem.eql(u8, w, s)) return @intCast(i);
    }
    return null;
}

var MAXN: i64 = 0;

fn inRange(n: i64) bool {
    return n >= 0 and n <= MAXN;
}

fn eq(a: []const u8, b: []const u8) bool {
    return std.mem.eql(u8, a, b);
}

fn wcount(n: i64) i64 {
    return dv(n, 7) * 5 + @min(md(n, 7), 5);
}

fn handle(toks: [][]const u8, ntok: usize) void {
    const cmd = toks[0];
    const na = ntok - 1;
    const a = toks[1..@min(ntok, toks.len)];
    const BQ = "ERROR bad query\n";
    const ID = "ERROR invalid date\n";
    const BN = "ERROR bad number\n";
    const BW = "ERROR bad weekday\n";
    const OR = "ERROR out of range\n";
    if (eq(cmd, "valid")) {
        if (na != 1) return put(BQ);
        if (parseDate(a[0]) != null) put("YES\n") else put("NO\n");
    } else if (eq(cmd, "weekday")) {
        if (na != 1) return put(BQ);
        const d = parseDate(a[0]) orelse return put(ID);
        put(wdLong[@intCast(md(d, 7))]);
        putc('\n');
    } else if (eq(cmd, "add")) {
        if (na != 2) return put(BQ);
        const d = parseDate(a[0]) orelse return put(ID);
        const n = parseNum(a[1]) orelse return put(BN);
        const r = d + n;
        if (!inRange(r)) return put(OR);
        putDate(r);
        putc('\n');
    } else if (eq(cmd, "diff")) {
        if (na != 2) return put(BQ);
        const d1 = parseDate(a[0]) orelse return put(ID);
        const d2 = parseDate(a[1]) orelse return put(ID);
        putInt(d2 - d1);
        putc('\n');
    } else if (eq(cmd, "addmonths")) {
        if (na != 2) return put(BQ);
        const d = parseDate(a[0]) orelse return put(ID);
        const n = parseNum(a[1]) orelse return put(BN);
        const r = ymd(d);
        const tot = r.y * 12 + (r.m - 1) + n;
        const ty = dv(tot, 12);
        const tm = md(tot, 12) + 1;
        if (ty < 1 or ty > 9999) return put(OR);
        const dd = @min(r.d, monthLen(ty, tm));
        putDate(dnum(ty, tm, dd));
        putc('\n');
    } else if (eq(cmd, "isoweek")) {
        if (na != 1) return put(BQ);
        const d = parseDate(a[0]) orelse return put(ID);
        const wd = md(d, 7);
        const t = d - wd + 3;
        const ty = ymd(t).y;
        const doy = t - dnum(ty, 1, 1) + 1;
        const wk = 1 + dv(doy - 1, 7);
        putPad(ty, 4);
        put("-W");
        putPad(wk, 2);
        putc('-');
        putPad(wd + 1, 1);
        putc('\n');
    } else if (eq(cmd, "fromiso")) {
        if (na != 1) return put(BQ);
        const d = parseIso(a[0]) orelse return put(ID);
        if (!inRange(d)) return put(OR);
        putDate(d);
        putc('\n');
    } else if (eq(cmd, "nth")) {
        if (na != 3) return put(BQ);
        const k = parseK(a[0]) orelse return put(BN);
        const wd = parseWD(a[1]) orelse return put(BW);
        const ym = parseMonth(a[2]) orelse return put(ID);
        const f = dnum(ym.y, ym.m, 1);
        const L = monthLen(ym.y, ym.m);
        const l = f + L - 1;
        var res: i64 = 0;
        if (k > 0) {
            const first = f + md(wd - md(f, 7), 7);
            res = first + (k - 1) * 7;
            if (res > l) return put("NONE\n");
        } else {
            const last = l - md(md(l, 7) - wd, 7);
            res = last - (-k - 1) * 7;
            if (res < f) return put("NONE\n");
        }
        putDate(res);
        putc('\n');
    } else if (eq(cmd, "workdays")) {
        if (na != 2) return put(BQ);
        const d1 = parseDate(a[0]) orelse return put(ID);
        const d2 = parseDate(a[1]) orelse return put(ID);
        const lo = @min(d1, d2);
        const hi = @max(d1, d2);
        var c = wcount(hi + 1) - wcount(lo);
        var i: usize = 0;
        while (i < hcount) : (i += 1) {
            const h = hol[i];
            if (h >= lo and h <= hi and md(h, 7) < 5) c -= 1;
        }
        putInt(c);
        putc('\n');
    } else if (eq(cmd, "holiday")) {
        if (na != 1) return put(BQ);
        const d = parseDate(a[0]) orelse return put(ID);
        var found = false;
        var i: usize = 0;
        while (i < hcount) : (i += 1) {
            if (hol[i] == d) {
                found = true;
                break;
            }
        }
        if (!found and hcount < hol.len) {
            hol[hcount] = d;
            hcount += 1;
        }
        put("OK\n");
    } else {
        put(BQ);
    }
}

pub fn main() void {
    MAXN = dnum(9999, 12, 31);
    var len: usize = 0;
    while (len < inbuf.len) {
        const r = linux.read(0, inbuf[len..].ptr, inbuf.len - len);
        const sr: isize = @bitCast(r);
        if (sr <= 0) break;
        len += @intCast(sr);
    }
    const data = inbuf[0..len];
    var toks: [64][]const u8 = undefined;
    var pos: usize = 0;
    while (pos < data.len) {
        var e = pos;
        while (e < data.len and data[e] != '\n') e += 1;
        const line = data[pos..e];
        pos = e + 1;
        var ntok: usize = 0;
        var i: usize = 0;
        while (i < line.len) {
            while (i < line.len and (line[i] == ' ' or line[i] == '\t')) i += 1;
            if (i >= line.len) break;
            const st = i;
            while (i < line.len and line[i] != ' ' and line[i] != '\t') i += 1;
            if (ntok < toks.len) toks[ntok] = line[st..i];
            ntok += 1;
        }
        if (ntok == 0) continue;
        handle(toks[0..], ntok);
        if (olen > outbuf.len - 256) {
            flush();
        }
    }
    flush();
}

fn flush() void {
    var off: usize = 0;
    while (off < olen) {
        const r = linux.write(1, outbuf[off..].ptr, olen - off);
        const sr: isize = @bitCast(r);
        if (sr <= 0) break;
        off += @intCast(sr);
    }
    olen = 0;
}
```