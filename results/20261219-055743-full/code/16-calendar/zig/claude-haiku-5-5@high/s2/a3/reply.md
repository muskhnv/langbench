The bug is in the date formatting. Zig prints a `+` sign for signed integers that use zero-padded width specifiers, so `{d:0>4}` on an `i64` produced `+2024-+3-+1`. I cast the year, month, day and week values to `u64` before formatting, so no sign is printed. The rest of the file is unchanged.

```zig
const std = @import("std");
const mem = std.mem;

var inbuf: [4 << 20]u8 = undefined;
var outbuf: [1 << 20]u8 = undefined;
var outlen: usize = 0;
var hols: [4096]i64 = undefined;
var nhol: usize = 0;

const BAD = "ERROR bad query\n";
const INVD = "ERROR invalid date\n";
const BADN = "ERROR bad number\n";
const BADWD = "ERROR bad weekday\n";
const OOR = "ERROR out of range\n";

const WD_SHORT = [_][]const u8{ "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun" };
const WD_LONG = [_][]const u8{ "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday" };

fn emit(s: []const u8) void {
    if (outlen + s.len > outbuf.len) return;
    @memcpy(outbuf[outlen .. outlen + s.len], s);
    outlen += s.len;
}

fn emitInt(v: i64) void {
    var buf: [64]u8 = undefined;
    const str = std.fmt.bufPrint(&buf, "{d}\n", .{v}) catch unreachable;
    emit(str);
}

fn isLeap(y: i64) bool {
    return (@mod(y, 4) == 0 and @mod(y, 100) != 0) or @mod(y, 400) == 0;
}

fn monthLen(y: i64, m: i64) i64 {
    if (m == 2) return if (isLeap(y)) 29 else 28;
    const lens = [_]i64{ 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31 };
    const idx: usize = @intCast(m - 1);
    return lens[idx];
}

fn daysBefore(y: i64) i64 {
    const p = y - 1;
    return p * 365 + @divFloor(p, 4) - @divFloor(p, 100) + @divFloor(p, 400);
}

fn maxS() i64 {
    return daysBefore(10000) - 1;
}

fn serialOf(y: i64, m: i64, d: i64) i64 {
    const cum = [_]i64{ 0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334 };
    const mi: usize = @intCast(m - 1);
    var s = daysBefore(y) + cum[mi] + d - 1;
    if (m > 2 and isLeap(y)) s += 1;
    return s;
}

const Civil = struct { y: i64, m: i64, d: i64 };

fn civil(n: i64) Civil {
    var y = @divFloor(n * 400, 146097) + 1;
    while (daysBefore(y + 1) <= n) y += 1;
    while (daysBefore(y) > n) y -= 1;
    var rem = n - daysBefore(y);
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

fn isoWeeks(y: i64) i64 {
    const j1 = weekday(daysBefore(y));
    if (j1 == 3 or (isLeap(y) and j1 == 2)) return 53;
    return 52;
}

fn emitDate(s: i64) void {
    const c = civil(s);
    var buf: [64]u8 = undefined;
    const str = std.fmt.bufPrint(&buf, "{d:0>4}-{d:0>2}-{d:0>2}\n", .{
        @as(u64, @intCast(c.y)),
        @as(u64, @intCast(c.m)),
        @as(u64, @intCast(c.d)),
    }) catch unreachable;
    emit(str);
}

fn digitsVal(s: []const u8) ?i64 {
    if (s.len == 0) return null;
    var v: i64 = 0;
    for (s) |c| {
        if (c < '0' or c > '9') return null;
        v = v * 10 + (c - '0');
    }
    return v;
}

fn parseDate(t: []const u8) ?i64 {
    if (t.len != 10 or t[4] != '-' or t[7] != '-') return null;
    const y = digitsVal(t[0..4]) orelse return null;
    const m = digitsVal(t[5..7]) orelse return null;
    const d = digitsVal(t[8..10]) orelse return null;
    if (y < 1 or y > 9999) return null;
    if (m < 1 or m > 12) return null;
    if (d < 1 or d > monthLen(y, m)) return null;
    return serialOf(y, m, d);
}

const YM = struct { y: i64, m: i64 };

fn parseMonth(t: []const u8) ?YM {
    if (t.len != 7 or t[4] != '-') return null;
    const y = digitsVal(t[0..4]) orelse return null;
    const m = digitsVal(t[5..7]) orelse return null;
    if (y < 1 or y > 9999) return null;
    if (m < 1 or m > 12) return null;
    return YM{ .y = y, .m = m };
}

const IsoD = struct { y: i64, w: i64, d: i64 };

fn parseIso(t: []const u8) ?IsoD {
    if (t.len != 10 or t[4] != '-' or t[5] != 'W' or t[8] != '-') return null;
    const y = digitsVal(t[0..4]) orelse return null;
    const w = digitsVal(t[6..8]) orelse return null;
    const d = digitsVal(t[9..10]) orelse return null;
    if (y < 1 or y > 9999) return null;
    if (d < 1 or d > 7) return null;
    if (w < 1 or w > isoWeeks(y)) return null;
    return IsoD{ .y = y, .w = w, .d = d };
}

fn parseNumber(t: []const u8) ?i64 {
    var neg = false;
    var s = t;
    if (s.len > 0 and s[0] == '-') {
        neg = true;
        s = s[1..];
    }
    if (s.len < 1 or s.len > 7) return null;
    const v = digitsVal(s) orelse return null;
    return if (neg) -v else v;
}

fn parseCount(t: []const u8) ?i64 {
    const names = [_][]const u8{ "1", "2", "3", "4", "5", "-1", "-2", "-3", "-4", "-5" };
    const vals = [_]i64{ 1, 2, 3, 4, 5, -1, -2, -3, -4, -5 };
    for (names, 0..) |nm, idx| {
        if (mem.eql(u8, t, nm)) return vals[idx];
    }
    return null;
}

fn parseWd(t: []const u8) ?usize {
    for (WD_SHORT, 0..) |nm, i| {
        if (mem.eql(u8, t, nm)) return i;
    }
    return null;
}

fn wcount(n: i64) i64 {
    const q = @divFloor(n, 7);
    const r = n - 7 * q;
    return q * 5 + @min(r, 5);
}

fn processLine(line: []const u8) void {
    var toks: [16][]const u8 = undefined;
    var nt: usize = 0;
    var p: usize = 0;
    while (p < line.len) {
        while (p < line.len and (line[p] == ' ' or line[p] == '\t')) p += 1;
        if (p >= line.len) break;
        const st = p;
        while (p < line.len and line[p] != ' ' and line[p] != '\t') p += 1;
        if (nt < 16) toks[nt] = line[st..p];
        nt += 1;
    }
    if (nt == 0) return;
    const cmd = toks[0];
    const na = nt - 1;

    if (mem.eql(u8, cmd, "valid")) {
        if (na != 1) {
            emit(BAD);
        } else if (parseDate(toks[1]) != null) {
            emit("YES\n");
        } else {
            emit("NO\n");
        }
    } else if (mem.eql(u8, cmd, "weekday")) {
        if (na != 1) {
            emit(BAD);
            return;
        }
        const s = parseDate(toks[1]) orelse {
            emit(INVD);
            return;
        };
        const wi: usize = @intCast(weekday(s));
        emit(WD_LONG[wi]);
        emit("\n");
    } else if (mem.eql(u8, cmd, "add")) {
        if (na != 2) {
            emit(BAD);
            return;
        }
        const s = parseDate(toks[1]) orelse {
            emit(INVD);
            return;
        };
        const n = parseNumber(toks[2]) orelse {
            emit(BADN);
            return;
        };
        const r = s + n;
        if (r < 0 or r > maxS()) {
            emit(OOR);
        } else {
            emitDate(r);
        }
    } else if (mem.eql(u8, cmd, "diff")) {
        if (na != 2) {
            emit(BAD);
            return;
        }
        const a = parseDate(toks[1]) orelse {
            emit(INVD);
            return;
        };
        const b = parseDate(toks[2]) orelse {
            emit(INVD);
            return;
        };
        emitInt(b - a);
    } else if (mem.eql(u8, cmd, "addmonths")) {
        if (na != 2) {
            emit(BAD);
            return;
        }
        const s = parseDate(toks[1]) orelse {
            emit(INVD);
            return;
        };
        const n = parseNumber(toks[2]) orelse {
            emit(BADN);
            return;
        };
        const c = civil(s);
        const total = c.y * 12 + (c.m - 1) + n;
        const ny = @divFloor(total, 12);
        const nm = @mod(total, 12) + 1;
        if (ny < 1 or ny > 9999) {
            emit(OOR);
            return;
        }
        const nd = @min(c.d, monthLen(ny, nm));
        emitDate(serialOf(ny, nm, nd));
    } else if (mem.eql(u8, cmd, "isoweek")) {
        if (na != 1) {
            emit(BAD);
            return;
        }
        const s = parseDate(toks[1]) orelse {
            emit(INVD);
            return;
        };
        const wd = weekday(s);
        const th = s - wd + 3;
        const yy = civil(th).y;
        const t = th - daysBefore(yy) + 1;
        const w = 1 + @divFloor(t - 1, 7);
        var buf: [64]u8 = undefined;
        const str = std.fmt.bufPrint(&buf, "{d:0>4}-W{d:0>2}-{d}\n", .{
            @as(u64, @intCast(yy)),
            @as(u64, @intCast(w)),
            @as(u64, @intCast(wd + 1)),
        }) catch unreachable;
        emit(str);
    } else if (mem.eql(u8, cmd, "fromiso")) {
        if (na != 1) {
            emit(BAD);
            return;
        }
        const iso = parseIso(toks[1]) orelse {
            emit(INVD);
            return;
        };
        const jan4 = daysBefore(iso.y) + 3;
        const wd4 = weekday(jan4);
        const mon1 = jan4 - wd4;
        const r = mon1 + (iso.w - 1) * 7 + (iso.d - 1);
        if (r < 0 or r > maxS()) {
            emit(OOR);
        } else {
            emitDate(r);
        }
    } else if (mem.eql(u8, cmd, "nth")) {
        if (na != 3) {
            emit(BAD);
            return;
        }
        const k = parseCount(toks[1]) orelse {
            emit(BADN);
            return;
        };
        const wdi = parseWd(toks[2]) orelse {
            emit(BADWD);
            return;
        };
        const ym = parseMonth(toks[3]) orelse {
            emit(INVD);
            return;
        };
        const len = monthLen(ym.y, ym.m);
        const first = serialOf(ym.y, ym.m, 1);
        const wd1 = weekday(first);
        const wdv: i64 = @intCast(wdi);
        const off = @mod(wdv - wd1 + 7, 7);
        const cnt: i64 = if (off < len) @divFloor(len - 1 - off, 7) + 1 else 0;
        const j: i64 = if (k > 0) k else -k;
        if (j > cnt) {
            emit("NONE\n");
            return;
        }
        const day0: i64 = if (k > 0) off + 7 * (j - 1) else off + 7 * (cnt - j);
        emitDate(first + day0);
    } else if (mem.eql(u8, cmd, "workdays")) {
        if (na != 2) {
            emit(BAD);
            return;
        }
        const a = parseDate(toks[1]) orelse {
            emit(INVD);
            return;
        };
        const b = parseDate(toks[2]) orelse {
            emit(INVD);
            return;
        };
        const lo = @min(a, b);
        const hi = @max(a, b);
        var cntv = wcount(hi + 1) - wcount(lo);
        for (hols[0..nhol]) |h| {
            if (h >= lo and h <= hi) cntv -= 1;
        }
        emitInt(cntv);
    } else if (mem.eql(u8, cmd, "holiday")) {
        if (na != 1) {
            emit(BAD);
            return;
        }
        const s = parseDate(toks[1]) orelse {
            emit(INVD);
            return;
        };
        if (weekday(s) < 5) {
            var found = false;
            for (hols[0..nhol]) |h| {
                if (h == s) found = true;
            }
            if (!found and nhol < hols.len) {
                hols[nhol] = s;
                nhol += 1;
            }
        }
        emit("OK\n");
    } else {
        emit(BAD);
    }
}

pub fn main() void {
    // Read all of stdin using the raw Linux syscall (errors are returned as -errno).
    var total: usize = 0;
    while (total < inbuf.len) {
        const rc = std.os.linux.read(0, inbuf[total..].ptr, inbuf.len - total);
        if (rc > std.math.maxInt(usize) - 4095) break;
        if (rc == 0) break;
        total += rc;
    }

    var i: usize = 0;
    while (i < total) {
        var j = i;
        while (j < total and inbuf[j] != '\n') j += 1;
        processLine(inbuf[i..j]);
        i = j + 1;
    }

    // Write all output using the raw Linux syscall.
    var off: usize = 0;
    while (off < outlen) {
        const rc = std.os.linux.write(1, outbuf[off..outlen].ptr, outlen - off);
        if (rc > std.math.maxInt(usize) - 4095) break;
        if (rc == 0) break;
        off += rc;
    }
}
```