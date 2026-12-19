const std = @import("std");
const linux = std.os.linux;

var inbuf: [1 << 16]u8 = undefined;
var out: [1 << 16]u8 = undefined;
var olen: usize = 0;

var stk_c: [20000]u8 = undefined;
var stk_p: [20000]usize = undefined;

fn flush() void {
    var off: usize = 0;
    while (off < olen) {
        const rc = linux.write(1, out[off..].ptr, olen - off);
        if (rc == 0 or rc > (std.math.maxInt(usize) / 2)) break;
        off += rc;
    }
    olen = 0;
}

fn putStr(s: []const u8) void {
    if (olen + s.len > out.len) flush();
    @memcpy(out[olen .. olen + s.len], s);
    olen += s.len;
}

fn putNum(v: usize) void {
    var tmp: [24]u8 = undefined;
    var i: usize = tmp.len;
    var x = v;
    if (x == 0) {
        i -= 1;
        tmp[i] = '0';
    }
    while (x > 0) {
        i -= 1;
        tmp[i] = @intCast('0' + x % 10);
        x /= 10;
    }
    putStr(tmp[i..]);
}

fn err(col: usize, msg: []const u8) void {
    putStr("ERR ");
    putNum(col);
    putStr(" ");
    putStr(msg);
}

fn processLine(line: []const u8) void {
    var sp: usize = 0;
    var i: usize = 0;
    const n = line.len;
    while (i < n) {
        const c = line[i];
        if (c == '"') {
            const scol = i + 1;
            i += 1;
            var closed = false;
            while (i < n) {
                if (line[i] == '\\') {
                    i += 2;
                    continue;
                }
                if (line[i] == '"') {
                    closed = true;
                    break;
                }
                i += 1;
            }
            if (!closed) {
                err(scol, "unterminated string\n");
                return;
            }
            i += 1;
            continue;
        }
        if (c == '(' or c == '[' or c == '{') {
            stk_c[sp] = c;
            stk_p[sp] = i + 1;
            sp += 1;
        } else if (c == ')' or c == ']' or c == '}') {
            const want: u8 = switch (c) {
                ')' => '(',
                ']' => '[',
                else => '{',
            };
            if (sp == 0 or stk_c[sp - 1] != want) {
                err(i + 1, "unexpected ");
                const s = [_]u8{ c, '\n' };
                putStr(&s);
                return;
            }
            sp -= 1;
        }
        i += 1;
    }
    if (sp > 0) {
        err(stk_p[0], "unclosed ");
        const s = [_]u8{ stk_c[0], '\n' };
        putStr(&s);
        return;
    }
    putStr("OK\n");
}

pub fn main() void {
    var start: usize = 0;
    var end: usize = 0;
    while (true) {
        if (std.mem.indexOfScalar(u8, inbuf[start..end], '\n')) |rel| {
            processLine(inbuf[start .. start + rel]);
            start = start + rel + 1;
            continue;
        }
        if (start > 0) {
            const rem = end - start;
            std.mem.copyForwards(u8, inbuf[0..rem], inbuf[start..end]);
            start = 0;
            end = rem;
        }
        if (end == inbuf.len) {
            // Line too long (should not happen); process as is.
            processLine(inbuf[0..end]);
            end = 0;
            continue;
        }
        const rc = linux.read(0, inbuf[end..].ptr, inbuf.len - end);
        if (rc == 0 or rc > (std.math.maxInt(usize) / 2)) {
            if (end > start) processLine(inbuf[start..end]);
            break;
        }
        end += rc;
    }
    flush();
}
