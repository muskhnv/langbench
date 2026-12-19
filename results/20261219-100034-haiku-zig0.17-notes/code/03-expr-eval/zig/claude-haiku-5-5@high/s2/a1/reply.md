```zig
const std = @import("std");

const Parser = struct {
    s: []const u8,
    p: usize,
    divz: bool,

    fn skip(self: *Parser) void {
        while (self.p < self.s.len and (self.s[self.p] == ' ' or self.s[self.p] == '\t')) {
            self.p += 1;
        }
    }

    fn peek(self: *Parser) ?u8 {
        return if (self.p < self.s.len) self.s[self.p] else null;
    }

    fn expr(self: *Parser) error{Syntax}!i64 {
        var v = try self.term();
        while (true) {
            self.skip();
            const c = self.peek() orelse break;
            if (c == '+') {
                self.p += 1;
                const r = try self.term();
                v = v +% r;
            } else if (c == '-') {
                self.p += 1;
                const r = try self.term();
                v = v -% r;
            } else {
                break;
            }
        }
        return v;
    }

    fn term(self: *Parser) error{Syntax}!i64 {
        var v = try self.unary();
        while (true) {
            self.skip();
            const c = self.peek() orelse break;
            if (c == '*') {
                self.p += 1;
                const r = try self.unary();
                v = v *% r;
            } else if (c == '/') {
                self.p += 1;
                const r = try self.unary();
                if (r == 0) {
                    self.divz = true;
                    v = 0;
                } else {
                    v = @divTrunc(v, r);
                }
            } else if (c == '%') {
                self.p += 1;
                const r = try self.unary();
                if (r == 0) {
                    self.divz = true;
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

    fn unary(self: *Parser) error{Syntax}!i64 {
        self.skip();
        if (self.peek()) |c| {
            if (c == '-') {
                self.p += 1;
                const v = try self.unary();
                return 0 -% v;
            }
        }
        return self.primary();
    }

    fn primary(self: *Parser) error{Syntax}!i64 {
        self.skip();
        const c = self.peek() orelse return error.Syntax;
        if (c >= '0' and c <= '9') {
            var v: i64 = 0;
            while (self.p < self.s.len and self.s[self.p] >= '0' and self.s[self.p] <= '9') {
                const d: i64 = @as(i64, self.s[self.p] - '0');
                v = v *% 10 +% d;
                self.p += 1;
            }
            return v;
        }
        if (c == '(') {
            self.p += 1;
            const v = try self.expr();
            self.skip();
            const cc = self.peek() orelse return error.Syntax;
            if (cc != ')') return error.Syntax;
            self.p += 1;
            return v;
        }
        return error.Syntax;
    }
};

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.arena.allocator();

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(gpa, .unlimited);

    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    const out = &fw.interface;

    var pos: usize = 0;
    while (pos < input.len) {
        const end = std.mem.indexOfScalarPos(u8, input, pos, '\n') orelse input.len;
        const line = input[pos..end];
        pos = end + 1;

        var ps = Parser{ .s = line, .p = 0, .divz = false };
        const v_opt: ?i64 = ps.expr() catch null;
        if (v_opt == null) {
            try out.writeAll("ERROR syntax\n");
            continue;
        }
        ps.skip();
        if (ps.p != line.len) {
            try out.writeAll("ERROR syntax\n");
            continue;
        }
        if (ps.divz) {
            try out.writeAll("ERROR division by zero\n");
            continue;
        }
        try out.print("{d}\n", .{v_opt.?});
    }

    try out.flush();
}
```