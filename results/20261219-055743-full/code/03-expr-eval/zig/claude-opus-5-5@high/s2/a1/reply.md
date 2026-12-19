The program reads all of standard input, splits it into lines, and evaluates each line with a recursive-descent parser that follows the grammar. Error handling and I/O work as follows:

- **Syntax errors win over division by zero.** The parser checks syntax while it evaluates. A `/` or `%` with a zero right operand sets a flag and produces 0, and parsing continues. After a full successful parse, the flag decides between the value and `ERROR division by zero`.
- **I/O uses raw Linux system calls.** The code calls `std.os.linux.read` and `write` directly. This avoids the `std.io` reader/writer APIs, which have changed between recent Zig versions. The trade-off is that this only works on Linux.
- **Robustness details:**
  - Arithmetic uses wrapping operators, so the safety checks in `ReleaseSafe` can never trip.
  - A final line without a trailing `\n` is still evaluated, as long as it is non-empty.
  - Recursion depth stays within a few thousand frames for 1000 nested parentheses plus 1000 unary minus signs.

```zig
const std = @import("std");
const linux = std.os.linux;

const Parser = struct {
    s: []const u8,
    i: usize = 0,
    err: bool = false,
    dz: bool = false,

    fn skip(p: *Parser) void {
        while (p.i < p.s.len and (p.s[p.i] == ' ' or p.s[p.i] == '\t')) p.i += 1;
    }

    fn expr(p: *Parser) i64 {
        var v = p.term();
        while (!p.err) {
            p.skip();
            if (p.i < p.s.len and p.s[p.i] == '+') {
                p.i += 1;
                const r = p.term();
                v = v +% r;
            } else if (p.i < p.s.len and p.s[p.i] == '-') {
                p.i += 1;
                const r = p.term();
                v = v -% r;
            } else break;
        }
        return v;
    }

    fn term(p: *Parser) i64 {
        var v = p.unary();
        while (!p.err) {
            p.skip();
            if (p.i >= p.s.len) break;
            const c = p.s[p.i];
            if (c == '*') {
                p.i += 1;
                const r = p.unary();
                v = v *% r;
            } else if (c == '/' or c == '%') {
                p.i += 1;
                const r = p.unary();
                if (r == 0) {
                    p.dz = true;
                    v = 0;
                } else if (r == -1) {
                    if (c == '/') v = 0 -% v else v = 0;
                } else {
                    if (c == '/') v = @divTrunc(v, r) else v = @rem(v, r);
                }
            } else break;
        }
        return v;
    }

    fn unary(p: *Parser) i64 {
        p.skip();
        if (p.i < p.s.len and p.s[p.i] == '-') {
            p.i += 1;
            const r = p.unary();
            return 0 -% r;
        }
        return p.primary();
    }

    fn primary(p: *Parser) i64 {
        p.skip();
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
            p.skip();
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

var out_buf: [1 << 16]u8 = undefined;
var out_len: usize = 0;

fn flush() void {
    var off: usize = 0;
    while (off < out_len) {
        const rc = linux.write(1, out_buf[off..].ptr, out_len - off);
        const sr: isize = @bitCast(rc);
        if (sr <= 0) break;
        off += @intCast(sr);
    }
    out_len = 0;
}

fn emit(s: []const u8) void {
    if (out_len + s.len > out_buf.len) flush();
    @memcpy(out_buf[out_len .. out_len + s.len], s);
    out_len += s.len;
}

fn processLine(line: []const u8) void {
    var p = Parser{ .s = line };
    const v = p.expr();
    if (!p.err) {
        p.skip();
        if (p.i != line.len) p.err = true;
    }
    if (p.err) {
        emit("ERROR syntax\n");
    } else if (p.dz) {
        emit("ERROR division by zero\n");
    } else {
        var b: [32]u8 = undefined;
        const s = std.fmt.bufPrint(&b, "{d}\n", .{v}) catch unreachable;
        emit(s);
    }
}

pub fn main() void {
    const alloc = std.heap.page_allocator;
    var cap: usize = 1 << 20;
    var buf = alloc.alloc(u8, cap) catch return;
    var len: usize = 0;
    while (true) {
        if (len == cap) {
            const ncap = cap * 2;
            buf = alloc.realloc(buf, ncap) catch return;
            cap = ncap;
        }
        const rc = linux.read(0, buf[len..].ptr, cap - len);
        const sr: isize = @bitCast(rc);
        if (sr <= 0) break;
        len += @intCast(sr);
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
```