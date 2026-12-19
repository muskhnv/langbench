This is a recursive-descent parser that evaluates while it parses.

- **Error priority:** a syntax error is returned immediately, so it takes priority. A zero divisor only sets a flag and gives the value 0, and parsing continues to the end of the line. If the whole line parses, the flag decides between `ERROR division by zero` and printing the value.
- **Division semantics:** `@divTrunc` and `@rem` give C-style truncation and remainder sign. The arithmetic uses wrapping operators so a safety check can never abort the program; the problem guarantees values stay in range anyway.
- **I/O:** it reads and writes through raw Linux syscalls with static buffers. This avoids depending on the standard library's I/O interfaces, which change between Zig versions. The trade-off is that it only runs on Linux.
- **Line endings:** any character other than space or tab between tokens is a syntax error, including `\r`. A final line without a trailing `\n` is still evaluated if it is non-empty.

```zig
const std = @import("std");
const linux = std.os.linux;

var inbuf: [65536]u8 = undefined;
var linebuf: [1 << 20]u8 = undefined;
var linelen: usize = 0;
var outbuf: [1 << 16]u8 = undefined;
var outlen: usize = 0;

var src: []const u8 = undefined;
var pos: usize = 0;
var divzero: bool = false;

const PErr = error{Syntax};

fn flush() void {
    var off: usize = 0;
    while (off < outlen) {
        const r = linux.write(1, outbuf[off..].ptr, outlen - off);
        const s: isize = @bitCast(r);
        if (s <= 0) break;
        off += r;
    }
    outlen = 0;
}

fn outStr(s: []const u8) void {
    if (outlen + s.len > outbuf.len) flush();
    @memcpy(outbuf[outlen .. outlen + s.len], s);
    outlen += s.len;
}

fn outInt(v: i64) void {
    var tmp: [32]u8 = undefined;
    var i: usize = tmp.len;
    var neg = false;
    var m: u64 = 0;
    if (v < 0) {
        neg = true;
        m = @as(u64, @bitCast(-%v));
    } else {
        m = @intCast(v);
    }
    if (m == 0) {
        i -= 1;
        tmp[i] = '0';
    }
    while (m > 0) {
        i -= 1;
        tmp[i] = @intCast('0' + (m % 10));
        m /= 10;
    }
    if (neg) {
        i -= 1;
        tmp[i] = '-';
    }
    outStr(tmp[i..]);
}

fn skipWs() void {
    while (pos < src.len and (src[pos] == ' ' or src[pos] == '\t')) pos += 1;
}

fn parseExpr() PErr!i64 {
    var v = try parseTerm();
    while (true) {
        skipWs();
        if (pos < src.len and (src[pos] == '+' or src[pos] == '-')) {
            const op = src[pos];
            pos += 1;
            const r = try parseTerm();
            if (op == '+') v = v +% r else v = v -% r;
        } else break;
    }
    return v;
}

fn parseTerm() PErr!i64 {
    var v = try parseUnary();
    while (true) {
        skipWs();
        if (pos < src.len and (src[pos] == '*' or src[pos] == '/' or src[pos] == '%')) {
            const op = src[pos];
            pos += 1;
            const r = try parseUnary();
            if (op == '*') {
                v = v *% r;
            } else if (r == 0) {
                divzero = true;
                v = 0;
            } else if (r == -1) {
                if (op == '/') v = 0 -% v else v = 0;
            } else if (op == '/') {
                v = @divTrunc(v, r);
            } else {
                v = @rem(v, r);
            }
        } else break;
    }
    return v;
}

fn parseUnary() PErr!i64 {
    skipWs();
    if (pos < src.len and src[pos] == '-') {
        pos += 1;
        const v = try parseUnary();
        return 0 -% v;
    }
    return parsePrimary();
}

fn parsePrimary() PErr!i64 {
    skipWs();
    if (pos >= src.len) return error.Syntax;
    const c = src[pos];
    if (c == '(') {
        pos += 1;
        const v = try parseExpr();
        skipWs();
        if (pos >= src.len or src[pos] != ')') return error.Syntax;
        pos += 1;
        return v;
    }
    if (c >= '0' and c <= '9') {
        var v: i64 = 0;
        while (pos < src.len and src[pos] >= '0' and src[pos] <= '9') {
            v = v *% 10 +% @as(i64, src[pos] - '0');
            pos += 1;
        }
        return v;
    }
    return error.Syntax;
}

fn processLine(l: []const u8) void {
    src = l;
    pos = 0;
    divzero = false;
    const res = parseExpr();
    if (res) |v| {
        skipWs();
        if (pos != src.len) {
            outStr("ERROR syntax\n");
        } else if (divzero) {
            outStr("ERROR division by zero\n");
        } else {
            outInt(v);
            outStr("\n");
        }
    } else |_| {
        outStr("ERROR syntax\n");
    }
}

pub fn main() void {
    while (true) {
        const r = linux.read(0, &inbuf, inbuf.len);
        const s: isize = @bitCast(r);
        if (s <= 0) break;
        for (inbuf[0..r]) |ch| {
            if (ch == '\n') {
                processLine(linebuf[0..linelen]);
                linelen = 0;
            } else {
                if (linelen < linebuf.len) {
                    linebuf[linelen] = ch;
                    linelen += 1;
                }
            }
        }
    }
    if (linelen > 0) {
        processLine(linebuf[0..linelen]);
        linelen = 0;
    }
    flush();
}
```