```zig
const std = @import("std");

const Parser = struct {
    s: []const u8,
    pos: usize = 0,
    divzero: bool = false,

    const E = error{Syntax};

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

    fn expr(self: *Parser) E!i128 {
        var v = try self.term();
        while (true) {
            const c = self.peek() orelse break;
            if (c == '+') {
                self.pos += 1;
                const r = try self.term();
                v = v +% r;
            } else if (c == '-') {
                self.pos += 1;
                const r = try self.term();
                v = v -% r;
            } else {
                break;
            }
        }
        return v;
    }

    fn term(self: *Parser) E!i128 {
        var v = try self.unary();
        while (true) {
            const c = self.peek() orelse break;
            if (c == '*') {
                self.pos += 1;
                const r = try self.unary();
                v = v *% r;
            } else if (c == '/') {
                self.pos += 1;
                const r = try self.unary();
                if (r == 0) {
                    self.divzero = true;
                    v = 0;
                } else {
                    v = @divTrunc(v, r);
                }
            } else if (c == '%') {
                self.pos += 1;
                const r = try self.unary();
                if (r == 0) {
                    self.divzero = true;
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

    fn unary(self: *Parser) E!i128 {
        const c = self.peek() orelse return E.Syntax;
        if (c == '-') {
            self.pos += 1;
            const v = try self.unary();
            return 0 -% v;
        }
        return self.primary();
    }

    fn primary(self: *Parser) E!i128 {
        const c = self.peek() orelse return E.Syntax;
        if (c >= '0' and c <= '9') {
            var v: i128 = 0;
            while (self.pos < self.s.len and self.s[self.pos] >= '0' and self.s[self.pos] <= '9') {
                const d: i128 = @as(i128, self.s[self.pos] - '0');
                v = v *% 10 +% d;
                self.pos += 1;
            }
            return v;
        }
        if (c == '(') {
            self.pos += 1;
            const v = try self.expr();
            const c2 = self.peek() orelse return E.Syntax;
            if (c2 != ')') return E.Syntax;
            self.pos += 1;
            return v;
        }
        return E.Syntax;
    }
};

fn processLine(line: []const u8, out: *std.Io.Writer) !void {
    var p = Parser{ .s = line };
    const v = p.expr() catch {
        try out.writeAll("ERROR syntax\n");
        return;
    };
    p.skipWs();
    if (p.pos != line.len) {
        try out.writeAll("ERROR syntax\n");
        return;
    }
    if (p.divzero) {
        try out.writeAll("ERROR division by zero\n");
        return;
    }
    try out.print("{d}\n", .{v});
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;
    const input = try std.fs.File.stdin().readToEndAlloc(gpa, 1 << 28);
    defer gpa.free(input);

    var buf: [4096]u8 = undefined;
    var w = std.fs.File.stdout().writer(&buf);
    const out = &w.interface;

    var start: usize = 0;
    var i: usize = 0;
    while (i < input.len) : (i += 1) {
        if (input[i] == '\n') {
            try processLine(input[start..i], out);
            start = i + 1;
        }
    }
    if (start < input.len) {
        try processLine(input[start..], out);
    }
    try out.flush();
}
```