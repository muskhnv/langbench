The bug is in the date formatting. Zig's `{d}` with a width and zero-fill prints a `+` sign for non-negative signed integers (`i64`), so `2024` came out as `+2024`. The fix is to cast the padded values to unsigned integers before formatting. The signed `diff` and `workdays` outputs use plain `{d}`, which prints `-366` correctly, so they are unchanged.

```zig
const std = @import("std");

const NAMES_LONG = [_][]const u8{ "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday" };
const NAMES_SHORT = [_][]const u8{ "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun" };

const Out = struct {
    buf: [1 << 20]u8 = undefined,
    len: usize = 0,

    fn w(self: *Out, s: []const u8) void {
        @memcpy(self.buf[self.len .. self.len + s.len], s);
        self.len += s.len;
    }

    fn print(self: *Out, comptime fmt: []const u8, args: anytype) void {
        const s = std.fmt.bufPrint(self.buf[self.len..], fmt, args) catch unreachable;
        self.len += s.len;
    }
};

const Hol = struct {
    arr: [4096]i64 = undefined,
    n: usize = 0,
};

var g_in: [1 << 20]u8 = undefined;
var g_out: Out = .{};
var g_hol: Hol = .{};

fn isLeap(y: i64) bool {
    return (@mod(y, 4) == 0 and @mod(y, 100) != 0) or @mod(y, 400) == 0;
}

fn monthLen(y: i64, m: i64) i64 {
    return switch (m) {
        1, 3, 5, 7, 8, 10, 12 => 31,
        4, 6, 9, 11 => 30,
        2 => if (isLeap(y)) 29 else 28,
        else => 0,
    };
}

// days from 0001-01-01 to y-01-01
fn daysBefore(y: i64) i64 {
    const p = y - 1;
    return p * 365 + @divFloor(p, 4) - @divFloor(p, 100) + @divFloor(p, 400);
}

fn monthStart(y: i64, m: i64) i64 {
    var s: i64 = 0;
    var i: i64 = 1;
    while (i < m) : (i += 1) s += monthLen(y, i);
    return s;
}

fn toOrd(y: i64, m: i64, d: i64) i64 {
    return daysBefore(y) + monthStart(y, m) + d - 1;
}

fn maxOrd() i64 {
    return toOrd(9999, 12, 31);
}

const YMD = struct { y: i64, m: i64, d: i64 };

fn fromOrd(n: i64) YMD {
    var y: i64 = 1 + @divFloor(n, 366);
    while (daysBefore(y + 1) <= n) y += 1;
    var rem = n - daysBefore(y);
    var m: i64 = 1;
    while (rem >= monthLen(y, m)) {
        rem -= monthLen(y, m);
        m += 1;
    }
    return .{ .y = y, .m = m, .d = rem + 1 };
}

fn wdOf(n: i64) i64 {
    return @mod(n, 7);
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

fn parseDate(t: []const u8) ?i64 {
    if (t.len != 10) return null;
    if (t[4] != '-' or t[7] != '-') return null;
    const y = digitsVal(t[0..4]) orelse return null;
    const m = digitsVal(t[5..7]) orelse return null;
    const d = digitsVal(t[8..10]) orelse return null;
    if (y < 1 or m < 1 or m > 12) return null;
    if (d < 1 or d > monthLen(y, m)) return null;
    return toOrd(y, m, d);
}

fn parseMonth(t: []const u8) ?[2]i64 {
    if (t.len != 7) return null;
    if (t[4] != '-') return null;
    const y = digitsVal(t[0..4]) orelse return null;
    const m = digitsVal(t[5..7]) orelse return null;
    if (y < 1 or m < 1 or m > 12) return null;
    return .{ y, m };
}

fn weeksIn(y: i64) i64 {
    const j = wdOf(daysBefore(y));
    if (j == 3 or (isLeap(y) and j == 2)) return 53;
    return 52;
}

fn parseWeek(t: []const u8) ?i64 {
    if (t.len != 10) return null;
    if (t[4] != '-' or t[5] != 'W' or t[8] != '-') return null;
    const y = digitsVal(t[0..4]) orelse return null;
    const w = digitsVal(t[6..8]) orelse return null;
    const dd = digitsVal(t[9..10]) orelse return null;
    if (y < 1) return null;
    if (w < 1 or w > weeksIn(y)) return null;
    if (dd < 1 or dd > 7) return null;
    const n4 = toOrd(y, 1, 4);
    const mon1 = n4 - wdOf(n4);
    return mon1 + 7 * (w - 1) + (dd - 1);
}

fn parseNum(t: []const u8) ?i64 {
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

fn parseWd(t: []const u8) ?i64 {
    for (NAMES_SHORT, 0..) |nm, i| {
        if (std.mem.eql(u8, t, nm)) return @as(i64, @intCast(i));
    }
    return null;
}

// number of x in [0, n] with x mod 7 < 5
fn cntWd(n: i64) i64 {
    if (n < 0) return 0;
    const v = n + 1;
    const full = @divFloor(v, 7);
    const rem = @mod(v, 7);
    return full * 5 + @min(rem, 5);
}

const IsoD = struct { y: i64, w: i64, d: i64 };

fn isoWeek(n: i64) IsoD {
    const wdn = wdOf(n);
    const T = n - wdn + 3;
    const ft = fromOrd(T);
    const t = T - daysBefore(ft.y) + 1;
    return .{ .y = ft.y, .w = 1 + @divFloor(t - 1, 7), .d = wdn + 1 };
}

// Formats a non-negative value as an unsigned integer so that zero padding
// never emits a '+' sign.
fn putDate(out: *Out, n: i64) void {
    const f = fromOrd(n);
    const yy: u32 = @intCast(f.y);
    const mm: u32 = @intCast(f.m);
    const dd: u32 = @intCast(f.d);
    out.print("{d:0>4}-{d:0>2}-{d:0>2}\n", .{ yy, mm, dd });
}

fn badQuery(out: *Out) void {
    out.w("ERROR bad query\n");
}

fn invalidDate(out: *Out) void {
    out.w("ERROR invalid date\n");
}

fn badNumber(out: *Out) void {
    out.w("ERROR bad number\n");
}

fn badWeekday(out: *Out) void {
    out.w("ERROR bad weekday\n");
}

fn outOfRange(out: *Out) void {
    out.w("ERROR out of range\n");
}

fn processLine(line: []const u8, out: *Out, hol: *Hol) void {
    var toks: [8][]const u8 = undefined;
    var nt: usize = 0;
    var i: usize = 0;
    while (i < line.len) {
        while (i < line.len and (line[i] == ' ' or line[i] == '\t')) i += 1;
        if (i >= line.len) break;
        const st = i;
        while (i < line.len and line[i] != ' ' and line[i] != '\t') i += 1;
        if (nt < 8) toks[nt] = line[st..i];
        nt += 1;
    }
    if (nt == 0) return;
    const cmd = toks[0];

    if (std.mem.eql(u8, cmd, "valid")) {
        if (nt != 2) return badQuery(out);
        if (parseDate(toks[1]) != null) {
            out.w("YES\n");
        } else {
            out.w("NO\n");
        }
    } else if (std.mem.eql(u8, cmd, "weekday")) {
        if (nt != 2) return badQuery(out);
        const o = parseDate(toks[1]) orelse return invalidDate(out);
        out.w(NAMES_LONG[@intCast(wdOf(o))]);
        out.w("\n");
    } else if (std.mem.eql(u8, cmd, "add")) {
        if (nt != 3) return badQuery(out);
        const o = parseDate(toks[1]) orelse return invalidDate(out);
        const n = parseNum(toks[2]) orelse return badNumber(out);
        const r = o + n;
        if (r < 0 or r > maxOrd()) return outOfRange(out);
        putDate(out, r);
    } else if (std.mem.eql(u8, cmd, "diff")) {
        if (nt != 3) return badQuery(out);
        const o1 = parseDate(toks[1]) orelse return invalidDate(out);
        const o2 = parseDate(toks[2]) orelse return invalidDate(out);
        out.print("{d}\n", .{o2 - o1});
    } else if (std.mem.eql(u8, cmd, "addmonths")) {
        if (nt != 3) return badQuery(out);
        const o = parseDate(toks[1]) orelse return invalidDate(out);
        const n = parseNum(toks[2]) orelse return badNumber(out);
        const f = fromOrd(o);
        const total = f.y * 12 + (f.m - 1) + n;
        const ty = @divFloor(total, 12);
        const tm = @mod(total, 12) + 1;
        if (ty < 1 or ty > 9999) return outOfRange(out);
        const td = @min(f.d, monthLen(ty, tm));
        putDate(out, toOrd(ty, tm, td));
    } else if (std.mem.eql(u8, cmd, "isoweek")) {
        if (nt != 2) return badQuery(out);
        const o = parseDate(toks[1]) orelse return invalidDate(out);
        const iso = isoWeek(o);
        const yy: u32 = @intCast(iso.y);
        const ww: u32 = @intCast(iso.w);
        const dd: u32 = @intCast(iso.d);
        out.print("{d:0>4}-W{d:0>2}-{d}\n", .{ yy, ww, dd });
    } else if (std.mem.eql(u8, cmd, "fromiso")) {
        if (nt != 2) return badQuery(out);
        const o = parseWeek(toks[1]) orelse return invalidDate(out);
        if (o < 0 or o > maxOrd()) return outOfRange(out);
        putDate(out, o);
    } else if (std.mem.eql(u8, cmd, "nth")) {
        if (nt != 4) return badQuery(out);
        const k = parseCount(toks[1]) orelse return badNumber(out);
        const wdt = parseWd(toks[2]) orelse return badWeekday(out);
        const ym = parseMonth(toks[3]) orelse return invalidDate(out);
        const y = ym[0];
        const m = ym[1];
        const n1 = toOrd(y, m, 1);
        const wd1 = wdOf(n1);
        const L = monthLen(y, m);
        if (k > 0) {
            const off = @mod(wdt - wd1 + 7, 7);
            const day = 1 + off + 7 * (k - 1);
            if (day > L) {
                out.w("NONE\n");
            } else {
                putDate(out, toOrd(y, m, day));
            }
        } else {
            const lastOrd = n1 + L - 1;
            const wdL = wdOf(lastOrd);
            const off = @mod(wdL - wdt + 7, 7);
            const day = L - off - 7 * (-k - 1);
            if (day < 1) {
                out.w("NONE\n");
            } else {
                putDate(out, toOrd(y, m, day));
            }
        }
    } else if (std.mem.eql(u8, cmd, "workdays")) {
        if (nt != 3) return badQuery(out);
        const o1 = parseDate(toks[1]) orelse return invalidDate(out);
        const o2 = parseDate(toks[2]) orelse return invalidDate(out);
        const a = @min(o1, o2);
        const b = @max(o1, o2);
        var cnt: i64 = cntWd(b) - cntWd(a - 1);
        var idx: usize = 0;
        while (idx < hol.n) : (idx += 1) {
            const h = hol.arr[idx];
            if (h >= a and h <= b and wdOf(h) < 5) cnt -= 1;
        }
        out.print("{d}\n", .{cnt});
    } else if (std.mem.eql(u8, cmd, "holiday")) {
        if (nt != 2) return badQuery(out);
        const o = parseDate(toks[1]) orelse return invalidDate(out);
        var found = false;
        var idx: usize = 0;
        while (idx < hol.n) : (idx += 1) {
            if (hol.arr[idx] == o) {
                found = true;
                break;
            }
        }
        if (!found and hol.n < hol.arr.len) {
            hol.arr[hol.n] = o;
            hol.n += 1;
        }
        out.w("OK\n");
    } else {
        badQuery(out);
    }
}

pub fn main() !void {
    var total: usize = 0;
    while (total < g_in.len) {
        const r = std.posix.read(std.posix.STDIN_FILENO, g_in[total..]) catch break;
        if (r == 0) break;
        total += r;
    }
    var pos: usize = 0;
    while (pos <= total) {
        var e = pos;
        while (e < total and g_in[e] != '\n') e += 1;
        processLine(g_in[pos..e], &g_out, &g_hol);
        pos = e + 1;
    }
    try std.fs.File.stdout().writeAll(g_out.buf[0..g_out.len]);
}
```