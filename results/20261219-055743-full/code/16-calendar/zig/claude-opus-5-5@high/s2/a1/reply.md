The program streams stdin line by line, works with day numbers, and uses fixed buffers with no allocator. I haven't compiled it against Zig 0.17.1.

**Approach**
- **Day numbering.** Each date maps to a day number counted from 0001-01-01, which is day 0 and a Monday. The weekday is simply `n % 7`, with 0 meaning Monday.
- **Converting back.** Turning a day number into a date estimates the year as `n·400/146097` and then corrects it by at most a step or two. No day-by-day stepping is needed.
- **ISO week of a date.** Find the Thursday of the date's week, `n − wd + 3`. Its calendar year is the ISO year, and its day of the year gives the week number.
- **Date of an ISO week.** Week 01 starts on the Monday on or before January 4.
- **Workdays.** Weekdays in a range are counted with a closed formula (5 per full week plus the remainder). Holidays are kept as a deduplicated list of weekday-only dates, at most 3000. Each query subtracts those that fall in its range.
- **`nth`.** Find the first or last occurrence of the weekday in the month, then step by 7 days. Print `NONE` if that lands outside the month.
- **Error order.** Arguments are checked left to right, matching the required error order.
- **I/O.** Reading and writing use raw Linux `read`/`write` syscalls, to avoid depending on the std I/O API, which has changed across Zig versions.

```zig
const std = @import("std");
const linux = std.os.linux;

var out_buf: [1 << 16]u8 = undefined;
var out_len: usize = 0;

fn flush() void {
    var off: usize = 0;
    while (off < out_len) {
        const rc = linux.write(1, out_buf[off..].ptr, out_len - off);
        const s: isize = @bitCast(rc);
        if (s <= 0) break;
        off += @intCast(s);
    }
    out_len = 0;
}

fn put(s: []const u8) void {
    if (out_len + s.len > out_buf.len) flush();
    @memcpy(out_buf[out_len .. out_len + s.len], s);
    out_len += s.len;
}

fn putInt(v: i64) void {
    var buf: [24]u8 = undefined;
    var i: usize = buf.len;
    var neg = false;
    var x: u64 = 0;
    if (v < 0) {
        neg = true;
        x = @intCast(-v);
    } else x = @intCast(v);
    if (x == 0) {
        i -= 1;
        buf[i] = '0';
    }
    while (x > 0) {
        i -= 1;
        buf[i] = @intCast('0' + (x % 10));
        x /= 10;
    }
    if (neg) {
        i -= 1;
        buf[i] = '-';
    }
    put(buf[i..]);
}

fn putPad(v: i64, w: usize) void {
    var buf: [8]u8 = undefined;
    var x: u64 = @intCast(v);
    var i: usize = w;
    while (i > 0) {
        i -= 1;
        buf[i] = @intCast('0' + (x % 10));
        x /= 10;
    }
    put(buf[0..w]);
}

const MAXDAY: i64 = 3652058;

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

fn dby(y: i64) i64 {
    const p = y - 1;
    return 365 * p + @divTrunc(p, 4) - @divTrunc(p, 100) + @divTrunc(p, 400);
}

fn toDays(y: i64, m: i64, d: i64) i64 {
    var n = dby(y);
    var mm: i64 = 1;
    while (mm < m) : (mm += 1) n += monthLen(y, mm);
    return n + d - 1;
}

const Date = struct { y: i64, m: i64, d: i64 };

fn fromDays(n: i64) Date {
    var y: i64 = @divTrunc(n * 400, 146097) + 1;
    if (y < 1) y = 1;
    while (y > 1 and dby(y) > n) y -= 1;
    while (dby(y + 1) <= n) y += 1;
    var doy = n - dby(y);
    var m: i64 = 1;
    while (doy >= monthLen(y, m)) {
        doy -= monthLen(y, m);
        m += 1;
    }
    return .{ .y = y, .m = m, .d = doy + 1 };
}

fn putDate(n: i64) void {
    const dt = fromDays(n);
    putPad(dt.y, 4);
    put("-");
    putPad(dt.m, 2);
    put("-");
    putPad(dt.d, 2);
}

fn digits(s: []const u8) ?i64 {
    if (s.len == 0) return null;
    var v: i64 = 0;
    for (s) |c| {
        if (c < '0' or c > '9') return null;
        v = v * 10 + (c - '0');
    }
    return v;
}

fn parseDate(s: []const u8) ?i64 {
    if (s.len != 10) return null;
    if (s[4] != '-' or s[7] != '-') return null;
    const y = digits(s[0..4]) orelse return null;
    const m = digits(s[5..7]) orelse return null;
    const d = digits(s[8..10]) orelse return null;
    if (y < 1 or y > 9999) return null;
    if (m < 1 or m > 12) return null;
    if (d < 1 or d > monthLen(y, m)) return null;
    return toDays(y, m, d);
}

const YM = struct { y: i64, m: i64 };

fn parseMonth(s: []const u8) ?YM {
    if (s.len != 7) return null;
    if (s[4] != '-') return null;
    const y = digits(s[0..4]) orelse return null;
    const m = digits(s[5..7]) orelse return null;
    if (y < 1 or y > 9999) return null;
    if (m < 1 or m > 12) return null;
    return .{ .y = y, .m = m };
}

fn isoWeeks(y: i64) i64 {
    const wd = @mod(dby(y), 7);
    if (wd == 3) return 53;
    if (wd == 2 and isLeap(y)) return 53;
    return 52;
}

// returns resulting day number (may be out of range)
fn parseIso(s: []const u8) ?i64 {
    if (s.len != 10) return null;
    if (s[4] != '-' or s[5] != 'W' or s[8] != '-') return null;
    const y = digits(s[0..4]) orelse return null;
    const w = digits(s[6..8]) orelse return null;
    const d = digits(s[9..10]) orelse return null;
    if (y < 1 or y > 9999) return null;
    if (d < 1 or d > 7) return null;
    if (w < 1 or w > isoWeeks(y)) return null;
    const j = dby(y) + 3;
    const mon = j - @mod(j, 7);
    return mon + (w - 1) * 7 + (d - 1);
}

fn parseNum(s: []const u8) ?i64 {
    var t = s;
    var neg = false;
    if (t.len > 0 and t[0] == '-') {
        neg = true;
        t = t[1..];
    }
    if (t.len < 1 or t.len > 7) return null;
    const v = digits(t) orelse return null;
    return if (neg) -v else v;
}

fn parseCount(s: []const u8) ?i64 {
    const v = parseNum(s) orelse return null;
    if (s.len == 1 and v >= 1 and v <= 5) return v;
    if (s.len == 2 and s[0] == '-' and v <= -1 and v >= -5) return v;
    return null;
}

fn parseWd(s: []const u8) ?i64 {
    const names = [_][]const u8{ "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun" };
    for (names, 0..) |nm, i| {
        if (std.mem.eql(u8, nm, s)) return @intCast(i);
    }
    return null;
}

var hols: [8192]i64 = undefined;
var nhols: usize = 0;

fn weekdaysBefore(n: i64) i64 {
    // weekdays in [0, n)
    const r = @mod(n, 7);
    return @divTrunc(n, 7) * 5 + (if (r < 5) r else 5);
}

fn errDate() void {
    put("ERROR invalid date\n");
}
fn errNum() void {
    put("ERROR bad number\n");
}
fn errRange() void {
    put("ERROR out of range\n");
}

fn processLine(line: []const u8) void {
    var toks: [8][]const u8 = undefined;
    var cnt: usize = 0;
    var i: usize = 0;
    while (i < line.len) {
        while (i < line.len and (line[i] == ' ' or line[i] == '\t')) i += 1;
        if (i >= line.len) break;
        const st = i;
        while (i < line.len and line[i] != ' ' and line[i] != '\t') i += 1;
        if (cnt < toks.len) toks[cnt] = line[st..i];
        cnt += 1;
    }
    if (cnt == 0) return;
    const cmd = toks[0];
    const na = cnt - 1;
    const eq = std.mem.eql;
    var expected: usize = 99;
    if (eq(u8, cmd, "valid") or eq(u8, cmd, "weekday") or eq(u8, cmd, "isoweek") or eq(u8, cmd, "fromiso") or eq(u8, cmd, "holiday")) {
        expected = 1;
    } else if (eq(u8, cmd, "add") or eq(u8, cmd, "diff") or eq(u8, cmd, "addmonths") or eq(u8, cmd, "workdays")) {
        expected = 2;
    } else if (eq(u8, cmd, "nth")) {
        expected = 3;
    }
    if (expected == 99 or na != expected) {
        put("ERROR bad query\n");
        return;
    }
    if (eq(u8, cmd, "valid")) {
        if (parseDate(toks[1]) != null) put("YES\n") else put("NO\n");
    } else if (eq(u8, cmd, "weekday")) {
        const n = parseDate(toks[1]) orelse return errDate();
        const names = [_][]const u8{ "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday" };
        put(names[@intCast(@mod(n, 7))]);
        put("\n");
    } else if (eq(u8, cmd, "add")) {
        const n = parseDate(toks[1]) orelse return errDate();
        const k = parseNum(toks[2]) orelse return errNum();
        const r = n + k;
        if (r < 0 or r > MAXDAY) return errRange();
        putDate(r);
        put("\n");
    } else if (eq(u8, cmd, "diff")) {
        const a = parseDate(toks[1]) orelse return errDate();
        const b = parseDate(toks[2]) orelse return errDate();
        putInt(b - a);
        put("\n");
    } else if (eq(u8, cmd, "addmonths")) {
        const n = parseDate(toks[1]) orelse return errDate();
        const k = parseNum(toks[2]) orelse return errNum();
        const dt = fromDays(n);
        const total = dt.y * 12 + (dt.m - 1) + k;
        const ty = @divFloor(total, 12);
        const tm = @mod(total, 12) + 1;
        if (ty < 1 or ty > 9999) return errRange();
        var d = dt.d;
        const ml = monthLen(ty, tm);
        if (d > ml) d = ml;
        putDate(toDays(ty, tm, d));
        put("\n");
    } else if (eq(u8, cmd, "isoweek")) {
        const n = parseDate(toks[1]) orelse return errDate();
        const wd = @mod(n, 7);
        const t = n - wd + 3;
        const dt = fromDays(t);
        const doy = t - dby(dt.y) + 1;
        const wk = 1 + @divTrunc(doy - 1, 7);
        putPad(dt.y, 4);
        put("-W");
        putPad(wk, 2);
        put("-");
        putInt(wd + 1);
        put("\n");
    } else if (eq(u8, cmd, "fromiso")) {
        const r = parseIso(toks[1]) orelse return errDate();
        if (r < 0 or r > MAXDAY) return errRange();
        putDate(r);
        put("\n");
    } else if (eq(u8, cmd, "nth")) {
        const k = parseCount(toks[1]) orelse return errNum();
        const wd = parseWd(toks[2]) orelse {
            put("ERROR bad weekday\n");
            return;
        };
        const ym = parseMonth(toks[3]) orelse return errDate();
        const f = toDays(ym.y, ym.m, 1);
        const l = f + monthLen(ym.y, ym.m) - 1;
        if (k > 0) {
            const first = f + @mod(wd - @mod(f, 7) + 7, 7);
            const day = first + (k - 1) * 7;
            if (day > l) {
                put("NONE\n");
            } else {
                putDate(day);
                put("\n");
            }
        } else {
            const last = l - @mod(@mod(l, 7) - wd + 7, 7);
            const day = last - (-k - 1) * 7;
            if (day < f) {
                put("NONE\n");
            } else {
                putDate(day);
                put("\n");
            }
        }
    } else if (eq(u8, cmd, "workdays")) {
        var a = parseDate(toks[1]) orelse return errDate();
        var b = parseDate(toks[2]) orelse return errDate();
        if (a > b) {
            const t = a;
            a = b;
            b = t;
        }
        var c = weekdaysBefore(b + 1) - weekdaysBefore(a);
        var j: usize = 0;
        while (j < nhols) : (j += 1) {
            if (hols[j] >= a and hols[j] <= b) c -= 1;
        }
        putInt(c);
        put("\n");
    } else if (eq(u8, cmd, "holiday")) {
        const n = parseDate(toks[1]) orelse return errDate();
        if (@mod(n, 7) < 5) {
            var found = false;
            var j: usize = 0;
            while (j < nhols) : (j += 1) {
                if (hols[j] == n) {
                    found = true;
                    break;
                }
            }
            if (!found and nhols < hols.len) {
                hols[nhols] = n;
                nhols += 1;
            }
        }
        put("OK\n");
    }
}

var in_buf: [1 << 16]u8 = undefined;
var line_buf: [1 << 12]u8 = undefined;

pub fn main() void {
    var llen: usize = 0;
    var have = false;
    while (true) {
        const rc = linux.read(0, &in_buf, in_buf.len);
        const s: isize = @bitCast(rc);
        if (s <= 0) break;
        const n: usize = @intCast(s);
        for (in_buf[0..n]) |c| {
            if (c == '\n') {
                processLine(line_buf[0..llen]);
                llen = 0;
                have = false;
            } else {
                have = true;
                if (llen < line_buf.len) {
                    line_buf[llen] = c;
                    llen += 1;
                }
            }
        }
    }
    if (have) processLine(line_buf[0..llen]);
    flush();
}
```