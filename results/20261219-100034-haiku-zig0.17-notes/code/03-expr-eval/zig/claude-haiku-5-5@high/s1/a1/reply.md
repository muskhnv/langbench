```zig
const std = @import("std");

const E = error{Syntax};

const P = struct {
    s: []const u8,
    pos: usize,
    dz: bool,

    fn skip(self: *P) void {
        while (self.pos < self.s.len and (self.s[self.pos] == ' ' or self.s[self.pos] == '\t')) {
            self.pos += 1;
        }
    }

    fn peek(self: *P) ?u8 {
        self.skip();
        if (self.pos < self.s.len) return self.s[self.pos];
        return null;
    }

    fn expr(self: *P) E!i64 {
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

    fn term(self: *P) E!i64 {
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
                    self.dz = true;
                    v = 0;
                } else if (r == -1) {
                    v = 0 -% v;
                } else {
                    v = @divTrunc(v, r);
                }
            } else if (c == '%') {
                self.pos += 1;
                const r = try self.unary();
                if (r == 0) {
                    self.dz = true;
                    v = 0;
                } else if (r == -1) {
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

    fn unary(self: *P) E!i64 {
        const c = self.peek() orelse return error.Syntax;
        if (c == '-') {
            self.pos += 1;
            const v = try self.unary();
            return 0 -% v;
        }
        return self.primary();
    }

    fn primary(self: *P) E!i64 {
        const c = self.peek() orelse return error.Syntax;
        if (c >= '0' and c <= '9') {
            var v: i64 = 0;
            while (self.pos < self.s.len and self.s[self.pos] >= '0' and self.s[self.pos] <= '9') {
                const d: i64 = @as(i64, self.s[self.pos] - '0');
                v = v *% 10 +% d;
                self.pos += 1;
            }
            return v;
        }
        if (c == '(') {
            self.pos += 1;
            const v = try self.expr();
            const c2 = self.peek() orelse return error.Syntax;
            if (c2 != ')') return error.Syntax;
            self.pos += 1;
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

    if (input.len == 0) {
        try out.flush();
        return;
    }

    var body = input;
    if (body.len > 0 and body[body.len - 1] == '\n') {
        body = body[0 .. body.len - 1];
    }

    var lines = std.mem.splitScalar(u8, body, '\n');
    while (lines.next()) |line| {
        var p = P{ .s = line, .pos = 0, .dz = false };
        const v_opt: ?i64 = p.expr() catch null;
        var ok = false;
        var val: i64 = 0;
        if (v_opt) |v| {
            p.skip();
            if (p.pos == line.len) {
                ok = true;
                val = v;
            }
        }
        if (!ok) {
            try out.writeAll("ERROR syntax\n");
        } else if (p.dz) {
            try out.writeAll("ERROR division by zero\n");
        } else {
            try out.print("{d}\n", .{val});
        }
    }

    try out.flush();
}
```