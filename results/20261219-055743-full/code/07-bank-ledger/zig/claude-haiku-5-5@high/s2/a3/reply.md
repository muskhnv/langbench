The bug is the `{d:0>2}` format spec. On this toolchain it renders the fractional part as `+25` instead of `25`. I replaced it with manual two-digit formatting of the cents. The whole-units part still uses a plain `{d}`.

```zig
const std = @import("std");

var obuf: [1 << 16]u8 = undefined;
var olen: usize = 0;

fn flushOut() void {
    var off: usize = 0;
    while (off < olen) {
        const rc = std.os.linux.write(1, obuf[off..olen].ptr, olen - off);
        const sr: isize = @bitCast(rc);
        if (sr <= 0) break;
        off += @intCast(sr);
    }
    olen = 0;
}

fn emit(s: []const u8) void {
    var rest = s;
    while (rest.len > 0) {
        if (olen == obuf.len) flushOut();
        const k = @min(rest.len, obuf.len - olen);
        @memcpy(obuf[olen .. olen + k], rest[0..k]);
        olen += k;
        rest = rest[k..];
    }
}

fn isSep(c: u8) bool {
    return c == ' ' or c == '\t' or c == '\r';
}

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn parseAmount(s: []const u8) ?i64 {
    var i: usize = 0;
    while (i < s.len and isDigit(s[i])) : (i += 1) {}
    const ilen = i;
    if (ilen < 1 or ilen > 15) return null;
    var whole: i64 = 0;
    for (s[0..ilen]) |c| {
        whole = whole * 10 + @as(i64, c - '0');
    }
    var cents: i64 = whole * 100;
    if (i == s.len) {
        if (cents == 0) return null;
        return cents;
    }
    if (s[i] != '.') return null;
    i += 1;
    const fd = s.len - i;
    if (fd == 1) {
        if (!isDigit(s[i])) return null;
        cents += @as(i64, s[i] - '0') * 10;
    } else if (fd == 2) {
        if (!isDigit(s[i]) or !isDigit(s[i + 1])) return null;
        cents += @as(i64, s[i] - '0') * 10 + @as(i64, s[i + 1] - '0');
    } else {
        return null;
    }
    if (cents == 0) return null;
    return cents;
}

fn processLine(map: *std.StringHashMap(i64), line: []const u8) !void {
    var toks: [5][]const u8 = undefined;
    var cnt: usize = 0;
    var i: usize = 0;
    while (i < line.len) {
        if (isSep(line[i])) {
            i += 1;
            continue;
        }
        const st = i;
        while (i < line.len and !isSep(line[i])) : (i += 1) {}
        if (cnt < 5) toks[cnt] = line[st..i];
        cnt += 1;
    }
    if (cnt == 0) return;
    const cmd = toks[0];

    if (std.mem.eql(u8, cmd, "OPEN")) {
        if (cnt != 2) return emit("ERR bad command\n");
        if (map.contains(toks[1])) return emit("ERR account exists\n");
        try map.put(toks[1], 0);
        return emit("OK\n");
    } else if (std.mem.eql(u8, cmd, "DEPOSIT")) {
        if (cnt != 3) return emit("ERR bad command\n");
        const amt = parseAmount(toks[2]) orelse {
            return emit("ERR invalid amount\n");
        };
        const p = map.getPtr(toks[1]) orelse {
            return emit("ERR no such account\n");
        };
        p.* += amt;
        return emit("OK\n");
    } else if (std.mem.eql(u8, cmd, "WITHDRAW")) {
        if (cnt != 3) return emit("ERR bad command\n");
        const amt = parseAmount(toks[2]) orelse {
            return emit("ERR invalid amount\n");
        };
        const p = map.getPtr(toks[1]) orelse {
            return emit("ERR no such account\n");
        };
        if (p.* < amt) return emit("ERR insufficient funds\n");
        p.* -= amt;
        return emit("OK\n");
    } else if (std.mem.eql(u8, cmd, "TRANSFER")) {
        if (cnt != 4) return emit("ERR bad command\n");
        const amt = parseAmount(toks[3]) orelse {
            return emit("ERR invalid amount\n");
        };
        const from = map.getPtr(toks[1]) orelse {
            return emit("ERR no such account\n");
        };
        if (!map.contains(toks[2])) return emit("ERR no such account\n");
        if (std.mem.eql(u8, toks[1], toks[2])) return emit("ERR same account\n");
        if (from.* < amt) return emit("ERR insufficient funds\n");
        from.* -= amt;
        map.getPtr(toks[2]).?.* += amt;
        return emit("OK\n");
    } else {
        return emit("ERR bad command\n");
    }
}

fn lessName(_: void, a: []const u8, b: []const u8) bool {
    return std.mem.lessThan(u8, a, b);
}

// Formats cents (non-negative) as "W.FF\n" into buf, returns slice used.
fn formatMoney(buf: []u8, cents: i64) ![]const u8 {
    const whole = @divTrunc(cents, 100);
    const frac = @mod(cents, 100);
    const ws = try std.fmt.bufPrint(buf, "{d}", .{whole});
    var n: usize = ws.len;
    buf[n] = '.';
    n += 1;
    const tens: u8 = @intCast(@divTrunc(frac, 10));
    const ones: u8 = @intCast(@mod(frac, 10));
    buf[n] = '0' + tens;
    buf[n + 1] = '0' + ones;
    n += 2;
    return buf[0..n];
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;

    var cap: usize = 1 << 20;
    var inbuf = try gpa.alloc(u8, cap);
    var len: usize = 0;
    while (true) {
        if (len == cap) {
            const nb = try gpa.alloc(u8, cap * 2);
            @memcpy(nb[0..len], inbuf[0..len]);
            gpa.free(inbuf);
            inbuf = nb;
            cap *= 2;
        }
        const rc = std.os.linux.read(0, inbuf[len..cap].ptr, cap - len);
        const sr: isize = @bitCast(rc);
        if (sr <= 0) break;
        len += @intCast(sr);
    }

    var map = std.StringHashMap(i64).init(gpa);
    var pos: usize = 0;
    while (pos < len) {
        var end = pos;
        while (end < len and inbuf[end] != '\n') : (end += 1) {}
        const line = inbuf[pos..end];
        pos = end + 1;
        try processLine(&map, line);
    }

    emit("BALANCES\n");
    const names = try gpa.alloc([]const u8, map.count());
    var it = map.iterator();
    var k: usize = 0;
    while (it.next()) |e| {
        names[k] = e.key_ptr.*;
        k += 1;
    }
    std.mem.sort([]const u8, names, {}, lessName);
    for (names) |name| {
        const bal = map.get(name).?;
        var tmp: [64]u8 = undefined;
        const s = try formatMoney(&tmp, bal);
        emit(name);
        emit(" ");
        emit(s);
        emit("\n");
    }
    flushOut();
}
```