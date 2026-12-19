const std = @import("std");
const linux = std.os.linux;

const Parser = struct {
    s: []const u8,
    i: usize,
    err: bool,
    dz: bool,

    fn ws(p: *Parser) void {
        while (p.i < p.s.len and (p.s[p.i] == ' ' or p.s[p.i] == '\t')) p.i += 1;
    }

    fn expr(p: *Parser) i64 {
        var v = p.term();
        if (p.err) return 0;
        while (true) {
            p.ws();
            if (p.i < p.s.len and (p.s[p.i] == '+' or p.s[p.i] == '-')) {
                const op = p.s[p.i];
                p.i += 1;
                const r = p.term();
                if (p.err) return 0;
                if (op == '+') v = v +% r else v = v -% r;
            } else break;
        }
        return v;
    }

    fn term(p: *Parser) i64 {
        var v = p.unary();
        if (p.err) return 0;
        while (true) {
            p.ws();
            if (p.i < p.s.len and (p.s[p.i] == '*' or p.s[p.i] == '/' or p.s[p.i] == '%')) {
                const op = p.s[p.i];
                p.i += 1;
                const r = p.unary();
                if (p.err) return 0;
                if (op == '*') {
                    v = v *% r;
                } else if (r == 0) {
                    p.dz = true;
                    v = 0;
                } else if (op == '/') {
                    if (r == -1) v = 0 -% v else v = @divTrunc(v, r);
                } else {
                    if (r == -1) v = 0 else v = @rem(v, r);
                }
            } else break;
        }
        return v;
    }

    fn unary(p: *Parser) i64 {
        p.ws();
        if (p.i < p.s.len and p.s[p.i] == '-') {
            p.i += 1;
            const v = p.unary();
            if (p.err) return 0;
            return 0 -% v;
        }
        return p.primary();
    }

    fn primary(p: *Parser) i64 {
        p.ws();
        if (p.i >= p.s.len) {
            p.err = true;
            return 0;
        }
        const c = p.s[p.i];
        if (c >= '0' and c <= '9') {
            var v: i64 = 0;
            while (p.i < p.s.len and p.s[p.i] >= '0' and p.s[p.i] <= '9') {
                v = v *% 10 +% @as(i64, p.s[p.i] - '0');
                p.i += 1;
            }
            return v;
        } else if (c == '(') {
            p.i += 1;
            const v = p.expr();
            if (p.err) return 0;
            p.ws();
            if (p.i < p.s.len and p.s[p.i] == ')') {
                p.i += 1;
                return v;
            }
            p.err = true;
            return 0;
        }
        p.err = true;
        return 0;
    }
};

var outbuf: [65536]u8 = undefined;
var outlen: usize = 0;

fn flush() void {
    var off: usize = 0;
    while (off < outlen) {
        const rc = linux.write(1, outbuf[off..].ptr, outlen - off);
        if (@as(isize, @bitCast(rc)) <= 0) break;
        off += rc;
    }
    outlen = 0;
}

fn out(s: []const u8) void {
    if (outlen + s.len > outbuf.len) flush();
    @memcpy(outbuf[outlen .. outlen + s.len], s);
    outlen += s.len;
}

fn processLine(line: []const u8) void {
    var p = Parser{ .s = line, .i = 0, .err = false, .dz = false };
    const v = p.expr();
    if (!p.err) {
        p.ws();
        if (p.i != line.len) p.err = true;
    }
    if (p.err) {
        out("ERROR syntax\n");
    } else if (p.dz) {
        out("ERROR division by zero\n");
    } else {
        var b: [32]u8 = undefined;
        const s = std.fmt.bufPrint(&b, "{d}\n", .{v}) catch unreachable;
        out(s);
    }
}

pub fn main() !void {
    const alloc = std.heap.page_allocator;
    var cap: usize = 1 << 16;
    var buf = try alloc.alloc(u8, cap);
    var len: usize = 0;
    while (true) {
        if (len == cap) {
            const ncap = cap * 2;
            const nb = try alloc.alloc(u8, ncap);
            @memcpy(nb[0..len], buf[0..len]);
            alloc.free(buf);
            buf = nb;
            cap = ncap;
        }
        const rc = linux.read(0, buf[len..].ptr, cap - len);
        const sr: isize = @bitCast(rc);
        if (sr < 0) {
            if (sr == -4) continue; // EINTR
            break;
        }
        if (rc == 0) break;
        len += rc;
    }
    const data = buf[0..len];
    var start: usize = 0;
    var i: usize = 0;
    while (i < data.len) : (i += 1) {
        if (data[i] == '\n') {
            processLine(data[start..i]);
            start = i + 1;
        }
    }
    if (start < data.len) processLine(data[start..]);
    flush();
}
