```zig
const std = @import("std");

const Err = error{Syntax};

const Result = struct {
    value: i64,
    div0: bool,
};

const Parser = struct {
    s: []const u8,
    pos: usize = 0,
    div0: bool = false,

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

    fn parseExpr(self: *Parser) Err!i64 {
        var v = try self.parseTerm();
        while (true) {
            const c = self.peek() orelse break;
            if (c == '+') {
                self.pos += 1;
                const r = try self.parseTerm();
                v = v +% r;
            } else if (c == '-') {
                self.pos += 1;
                const r = try self.parseTerm();
                v = v -% r;
            } else {
                break;
            }
        }
        return v;
    }

    fn parseTerm(self: *Parser) Err!i64 {
        var v = try self.parseUnary();
        while (true) {
            const c = self.peek() orelse break;
            if (c == '*') {
                self.pos += 1;
                const r = try self.parseUnary();
                v = v *% r;
            } else if (c == '/') {
                self.pos += 1;
                const r = try self.parseUnary();
                if (r == 0) {
                    self.div0 = true;
                    v = 0;
                } else if (r == -1) {
                    v = 0 -% v;
                } else {
                    v = @divTrunc(v, r);
                }
            } else if (c == '%') {
                self.pos += 1;
                const r = try self.parseUnary();
                if (r == 0) {
                    self.div0 = true;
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

    fn parseUnary(self: *Parser) Err!i64 {
        const c = self.peek() orelse return error.Syntax;
        if (c == '-') {
            self.pos += 1;
            const v = try self.parseUnary();
            return 0 -% v;
        }
        return self.parsePrimary();
    }

    fn parsePrimary(self: *Parser) Err!i64 {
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
            const v = try self.parseExpr();
            const c2 = self.peek() orelse return error.Syntax;
            if (c2 != ')') return error.Syntax;
            self.pos += 1;
            return v;
        }
        return error.Syntax;
    }
};

fn evalLine(line: []const u8) Err!Result {
    var p = Parser{ .s = line };
    const v = try p.parseExpr();
    p.skipWs();
    if (p.pos != line.len) return error.Syntax;
    return Result{ .value = v, .div0 = p.div0 };
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.arena.allocator();

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(gpa, .unlimited);

    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    const out = &fw.interface;

    var start: usize = 0;
    while (start < input.len) {
        const end = std.mem.indexOfScalarPos(u8, input, start, '\n') orelse input.len;
        const line = input[start..end];
        start = end + 1;

        const res = evalLine(line) catch {
            try out.writeAll("ERROR syntax\n");
            continue;
        };
        if (res.div0) {
            try out.writeAll("ERROR division by zero\n");
        } else {
            try out.print("{d}\n", .{res.value});
        }
    }

    try out.flush();
}
```