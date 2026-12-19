```zig
const std = @import("std");

const Parser = struct {
    s: []const u8,
    pos: usize = 0,
    div_zero: bool = false,

    const Err = error{Syntax};

    fn skipWs(self: *Parser) void {
        while (self.pos < self.s.len and (self.s[self.pos] == ' ' or self.s[self.pos] == '\t')) {
            self.pos += 1;
        }
    }

    fn peek(self: *Parser) ?u8 {
        self.skipWs();
        if (self.pos < self.s.len) return self.s[self.pos];
        return null;
    }

    fn parseExpr(self: *Parser) Err!i128 {
        var v = try self.parseTerm();
        while (true) {
            const c = self.peek() orelse break;
            if (c == '+') {
                self.pos += 1;
                const r = try self.parseTerm();
                v += r;
            } else if (c == '-') {
                self.pos += 1;
                const r = try self.parseTerm();
                v -= r;
            } else {
                break;
            }
        }
        return v;
    }

    fn parseTerm(self: *Parser) Err!i128 {
        var v = try self.parseUnary();
        while (true) {
            const c = self.peek() orelse break;
            if (c == '*') {
                self.pos += 1;
                const r = try self.parseUnary();
                v *= r;
            } else if (c == '/') {
                self.pos += 1;
                const r = try self.parseUnary();
                if (r == 0) {
                    self.div_zero = true;
                    v = 0;
                } else {
                    v = @divTrunc(v, r);
                }
            } else if (c == '%') {
                self.pos += 1;
                const r = try self.parseUnary();
                if (r == 0) {
                    self.div_zero = true;
                    v = 0;
                } else {
                    v = @rem(v, r);
                }
            } else {
                break;
            }
        }
        return v;
    }

    fn parseUnary(self: *Parser) Err!i128 {
        const c = self.peek() orelse return Err.Syntax;
        if (c == '-') {
            self.pos += 1;
            const v = try self.parseUnary();
            return -v;
        }
        return self.parsePrimary();
    }

    fn parsePrimary(self: *Parser) Err!i128 {
        const c = self.peek() orelse return Err.Syntax;
        if (c >= '0' and c <= '9') {
            var v: i128 = 0;
            while (self.pos < self.s.len and self.s[self.pos] >= '0' and self.s[self.pos] <= '9') {
                v = v * 10 + @as(i128, self.s[self.pos] - '0');
                self.pos += 1;
            }
            return v;
        }
        if (c == '(') {
            self.pos += 1;
            const v = try self.parseExpr();
            const c2 = self.peek() orelse return Err.Syntax;
            if (c2 != ')') return Err.Syntax;
            self.pos += 1;
            return v;
        }
        return Err.Syntax;
    }
};

fn evalLine(out: std.fs.File, s: []const u8) !void {
    var p = Parser{ .s = s };
    const v = p.parseExpr() catch {
        try out.writeAll("ERROR syntax\n");
        return;
    };
    if (p.peek() != null) {
        try out.writeAll("ERROR syntax\n");
        return;
    }
    if (p.div_zero) {
        try out.writeAll("ERROR division by zero\n");
        return;
    }
    var tmp: [64]u8 = undefined;
    const str = try std.fmt.bufPrint(&tmp, "{d}\n", .{v});
    try out.writeAll(str);
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;
    const stdin = std.fs.File.stdin();
    const stdout = std.fs.File.stdout();

    var cap: usize = 1 << 16;
    var buf = try gpa.alloc(u8, cap);
    var len: usize = 0;
    while (true) {
        if (len == cap) {
            cap *= 2;
            buf = try gpa.realloc(buf, cap);
        }
        const n = try stdin.read(buf[len..]);
        if (n == 0) break;
        len += n;
    }

    var start: usize = 0;
    var i: usize = 0;
    while (i < len) : (i += 1) {
        if (buf[i] == '\n') {
            try evalLine(stdout, buf[start..i]);
            start = i + 1;
        }
    }
    if (start < len) {
        try evalLine(stdout, buf[start..len]);
    }
}
```