The bug is in the output formatting. Zig prints a `+` sign for signed integers that use a width and zero-fill spec like `{d:0>4}`, so every padded year, month, day and week came out with a `+`. I now convert the padded values to unsigned integers before formatting, through a single `emitYMD` helper. The rest of the file is unchanged.

```zig
const std = @import("std");

var in_buf: [1 << 22]u8 = undefined;
var out_buf: [1 << 20]u8 = undefined;
var out_len: usize = 0;
var holidays: [4096]i64 = undefined;
var hcount: usize = 0;

const names = [_][]const u8{ "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday" };
const wd_abbr = [_][]const u8{ "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun" };
const counts = [_][]const u8{ "1", "2", "3", "4", "5", "-1", "-2", "-3", "-4", "-5" };
const count_vals = [_]i64{ 1, 2, 3, 4, 5, -1, -2, -3, -4, -5 };

const Ymd = struct { y: i64, m: i64, d: i64 };
const YM = struct { y: i64, m: i64 };
const IsoW = struct { y: i64, w: i64, d: i64 };

fn emit(comptime fmt: []const u8, args: anytype) void {
    const s = std.fmt.bufPrint(out_buf[out_len..], fmt, args) catch return;
    out_len += s.len;
}

fn errMsg(msg: []const u8) void {
    emit("ERROR {s}\n", .{msg});
}

fn badQuery() void {
    emit("ERROR bad query\n", .{});
}

fn u(x: i64) u64 {
    return @intCast(x);
}

fn emitYMD(y: i64, m: i64, d: i64) void {
    emit("{d:0>4}-{d:0>2}-{d:0>2}\n", .{ u(y), u(m), u(d) });
}

fn isLeap(y: i64) bool {
    return (@mod(y, 4) == 0 and @mod(y, 100) != 0) or @mod(y, 400) == 0;
}

fn monthLen(y: i64, m: i64) i64 {
    const lens = [_]i64{ 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31 };
    if (m == 2 and isLeap(y)) return 29;
    return lens[@intCast(m - 1)];
}

fn daysBefore(y: i64) i64 {
    const p = y - 1;
    return p * 365 + @divFloor(p, 4) - @divFloor(p, 100) + @divFloor(p, 400);
}

fn daysBeforeMonth(y: i64, m: i64) i64 {
    var s: i64 = 0;
    var i: i64 = 1;
    while (i < m) : (i += 1) {
        s += monthLen(y, i);
    }
    return s;
}

fn toDays(y: i64, m: i64, d: i64) i64 {
    return daysBefore(y) + daysBeforeMonth(y, m) + d - 1;
}

fn maxDay() i64 {
    return toDays(9999, 12, 31);
}

fn fromDays(n: i64) Ymd {
    var y: i64 = @divFloor(n * 400, 146097) + 1;
    if (y < 1) y = 1;
    while (daysBefore(y + 1) <= n) y += 1;
    while (daysBefore(y) > n) y -= 1;
    var rem = n - daysBefore(y);
    var m: i64 = 1;
    while (rem >= monthLen(y, m)) {
        rem -= monthLen(y, m);
        m += 1;
    }
    return Ymd{ .y = y, .m = m, .d = rem + 1 };
}

fn isoWeeks(y: i64) i64 {
    const j = @mod(daysBefore(y), 7);
    if (j == 3) return 53;
    if (isLeap(y) and j == 2) return 53;
    return 52;
}

fn dig(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn allDigits(s: []const u8) bool {
    for (s) |c| {
        if (!dig(c)) return false;
    }
    return true;
}

fn digitsVal(s: []const u8) i64 {
    var v: i64 = 0;
    for (s) |c| {
        v = v * 10 + @as(i64, c - '0');
    }
    return v;
}

fn parseYMD(t: []const u8) ?Ymd {
    if (t.len != 10) return null;
    if (t[4] != '-' or t[7] != '-') return null;
    const ys = t[0..4];
    const ms = t[5..7];
    const ds = t[8..10];
    if (!allDigits(ys) or !allDigits(ms) or !allDigits(ds)) return null;
    const y = digitsVal(ys);
    const m = digitsVal(ms);
    const d = digitsVal(ds);
    if (y < 1 or m < 1 or m > 12) return null;
    if (d < 1 or d > monthLen(y, m)) return null;
    return Ymd{ .y = y, .m = m, .d = d };
}

fn parseMonth(t: []const u8) ?YM {
    if (t.len != 7) return null;
    if (t[4] != '-') return null;
    if (!allDigits(t[0..4]) or !allDigits(t[5..7])) return null;
    const y = digitsVal(t[0..4]);
    const m = digitsVal(t[5..7]);
    if (y < 1 or m < 1 or m > 12) return null;
    return YM{ .y = y, .m = m };
}

fn parseIso(t: []const u8) ?IsoW {
    if (t.len != 10) return null;
    if (t[4] != '-' or t[5] != 'W' or t[8] != '-') return null;
    if (!allDigits(t[0..4]) or !allDigits(t[6..8]) or !allDigits(t[9..10])) return null;
    const y = digitsVal(t[0..4]);
    const w = digitsVal(t[6..8]);
    const d = digitsVal(t[9..10]);
    if (y < 1 or y > 9999) return null;
    if (d < 1 or d > 7) return null;
    if (w < 1 or w > isoWeeks(y)) return null;
    return IsoW{ .y = y, .w = w, .d = d };
}

fn parseNumber(t: []const u8) ?i64 {
    var s = t;
    var neg = false;
    if (s.len > 0 and s[0] == '-') {
        neg = true;
        s = s[1..];
    }
    if (s.len < 1 or s.len > 7) return null;
    if (!allDigits(s)) return null;
    const v = digitsVal(s);
    return if (neg) -v else v;
}

fn parseCount(t: []const u8) ?i64 {
    for (counts, 0..) |s, i| {
        if (std.mem.eql(u8, t, s)) return count_vals[i];
    }
    return null;
}

fn parseWeekday(t: []const u8) ?usize {
    for (wd_abbr, 0..) |s, i| {
        if (std.mem.eql(u8, t, s)) return i;
    }
    return null;
}

fn dayOf(t: []const u8) ?i64 {
    const ymd = parseYMD(t) orelse return null;
    return toDays(ymd.y, ymd.m, ymd.d);
}

fn emitDate(n: i64) void {
    const r = fromDays(n);
    emitYMD(r.y, r.m, r.d);
}

fn f(x: i64) i64 {
    return @divFloor(x, 7) * 5 + @min(@mod(x, 7), 5);
}

fn processLine(line: []const u8) void {
    var toks: [9][]const u8 = undefined;
    var nt: usize = 0;
    var i: usize = 0;
    while (i < line.len) {
        while (i < line.len and (line[i] == ' ' or line[i] == '\t')) i += 1;
        if (i >= line.len) break;
        const st = i;
        while (i < line.len and line[i] != ' ' and line[i] != '\t') i += 1;
        if (nt < 9) toks[nt] = line[st..i];
        nt += 1;
    }
    if (nt == 0) return;
    const cmd = toks[0];
    const nargs = nt - 1;
    const eql = std.mem.eql;

    if (eql(u8, cmd, "valid")) {
        if (nargs != 1) return badQuery();
        const ok = parseYMD(toks[1]) != null;
        emit("{s}\n", .{if (ok) "YES" else "NO"});
    } else if (eql(u8, cmd, "weekday")) {
        if (nargs != 1) return badQuery();
        const n = dayOf(toks[1]) orelse {
            errMsg("invalid date");
            return;
        };
        const wi: usize = @intCast(@mod(n, 7));
        emit("{s}\n", .{names[wi]});
    } else if (eql(u8, cmd, "add")) {
        if (nargs != 2) return badQuery();
        const base = dayOf(toks[1]) orelse {
            errMsg("invalid date");
            return;
        };
        const nn = parseNumber(toks[2]) orelse {
            errMsg("bad number");
            return;
        };
        const r = base + nn;
        if (r < 0 or r > maxDay()) {
            errMsg("out of range");
            return;
        }
        emitDate(r);
    } else if (eql(u8, cmd, "diff")) {
        if (nargs != 2) return badQuery();
        const d1 = dayOf(toks[1]) orelse {
            errMsg("invalid date");
            return;
        };
        const d2 = dayOf(toks[2]) orelse {
            errMsg("invalid date");
            return;
        };
        emit("{d}\n", .{d2 - d1});
    } else if (eql(u8, cmd, "addmonths")) {
        if (nargs != 2) return badQuery();
        const D = parseYMD(toks[1]) orelse {
            errMsg("invalid date");
            return;
        };
        const nn = parseNumber(toks[2]) orelse {
            errMsg("bad number");
            return;
        };
        const total = D.y * 12 + (D.m - 1) + nn;
        const ny = @divFloor(total, 12);
        const nm = @mod(total, 12) + 1;
        if (ny < 1 or ny > 9999) {
            errMsg("out of range");
            return;
        }
        const nd = @min(D.d, monthLen(ny, nm));
        emitYMD(ny, nm, nd);
    } else if (eql(u8, cmd, "isoweek")) {
        if (nargs != 1) return badQuery();
        const n = dayOf(toks[1]) orelse {
            errMsg("invalid date");
            return;
        };
        const wd = @mod(n, 7);
        const t = n - wd + 3;
        const ty = fromDays(t).y;
        const tday = t - daysBefore(ty) + 1;
        const week = 1 + @divFloor(tday - 1, 7);
        emit("{d:0>4}-W{d:0>2}-{d}\n", .{ u(ty), u(week), wd + 1 });
    } else if (eql(u8, cmd, "fromiso")) {
        if (nargs != 1) return badQuery();
        const W = parseIso(toks[1]) orelse {
            errMsg("invalid date");
            return;
        };
        const jan4 = daysBefore(W.y) + 3;
        const mon1 = jan4 - @mod(jan4, 7);
        const target = mon1 + 7 * (W.w - 1) + (W.d - 1);
        if (target < 0 or target > maxDay()) {
            errMsg("out of range");
            return;
        }
        emitDate(target);
    } else if (eql(u8, cmd, "nth")) {
        if (nargs != 3) return badQuery();
        const k = parseCount(toks[1]) orelse {
            errMsg("bad number");
            return;
        };
        const wi = parseWeekday(toks[2]) orelse {
            errMsg("bad weekday");
            return;
        };
        const M = parseMonth(toks[3]) orelse {
            errMsg("invalid date");
            return;
        };
        const w: i64 = @intCast(wi);
        const first = toDays(M.y, M.m, 1);
        const wdf = @mod(first, 7);
        const offset = @mod(w - wdf + 7, 7);
        const len = monthLen(M.y, M.m);
        const cnt: i64 = if (offset + 1 > len) 0 else @divFloor(len - 1 - offset, 7) + 1;
        var found = true;
        var day: i64 = 1;
        if (k > 0) {
            if (k > cnt) {
                found = false;
            } else {
                day = 1 + offset + 7 * (k - 1);
            }
        } else {
            const kk = -k;
            if (kk > cnt) {
                found = false;
            } else {
                day = 1 + offset + 7 * (cnt - kk);
            }
        }
        if (!found) {
            emit("NONE\n", .{});
        } else {
            emitYMD(M.y, M.m, day);
        }
    } else if (eql(u8, cmd, "workdays")) {
        if (nargs != 2) return badQuery();
        const d1 = dayOf(toks[1]) orelse {
            errMsg("invalid date");
            return;
        };
        const d2 = dayOf(toks[2]) orelse {
            errMsg("invalid date");
            return;
        };
        const a = @min(d1, d2);
        const b = @max(d1, d2);
        var cnt: i64 = f(b + 1) - f(a);
        var idx: usize = 0;
        while (idx < hcount) : (idx += 1) {
            const h = holidays[idx];
            if (h >= a and h <= b and @mod(h, 7) < 5) cnt -= 1;
        }
        emit("{d}\n", .{cnt});
    } else if (eql(u8, cmd, "holiday")) {
        if (nargs != 1) return badQuery();
        const n = dayOf(toks[1]) orelse {
            errMsg("invalid date");
            return;
        };
        var present = false;
        var idx: usize = 0;
        while (idx < hcount) : (idx += 1) {
            if (holidays[idx] == n) {
                present = true;
                break;
            }
        }
        if (!present and hcount < holidays.len) {
            holidays[hcount] = n;
            hcount += 1;
        }
        emit("OK\n", .{});
    } else {
        badQuery();
    }
}

pub fn main() void {
    var total: usize = 0;
    while (total < in_buf.len) {
        const r = std.os.linux.read(0, in_buf[total..].ptr, in_buf.len - total);
        const sr: isize = @bitCast(r);
        if (sr <= 0) break;
        total += @intCast(sr);
    }
    var it = std.mem.splitScalar(u8, in_buf[0..total], '\n');
    while (it.next()) |line| {
        processLine(line);
    }
    var off: usize = 0;
    const s = out_buf[0..out_len];
    while (off < s.len) {
        const r = std.os.linux.write(1, s[off..].ptr, s.len - off);
        const sr: isize = @bitCast(r);
        if (sr <= 0) break;
        off += @intCast(sr);
    }
}
```