```zig
const std = @import("std");

const Err = error{Syntax};

const Parser = struct {
    s: []const u8,
    pos: usize = 0,
    dz: bool = false,

    fn skip(self: *Parser) void {
        while (self.pos < self.s.len and (self.s[self.pos] == ' ' or self.s[self.pos] == '\t')) {
            self.pos += 1;
        }
    }

    fn peek(self: *Parser) ?u8 {
        self.skip();
        if (self.pos < self.s.len) return self.s[self.pos];
        return null;
    }

    fn expr(self: *Parser) Err!i128 {
        var v = try self.term();
        while (self.peek()) |c| {
            if (c == '+') {
                self.pos += 1;
                const r = try self.term();
                v += r;
            } else if (c == '-') {
                self.pos += 1;
                const r = try self.term();
                v -= r;
            } else {
                break;
            }
        }
        return v;
    }

    fn term(self: *Parser) Err!i128 {
        var v = try self.unary();
        while (self.peek()) |c| {
            if (c == '*') {
                self.pos += 1;
                const r = try self.unary();
                v *= r;
            } else if (c == '/') {
                self.pos += 1;
                const r = try self.unary();
                if (r == 0) {
                    self.dz = true;
                    v = 0;
                } else {
                    v = @divTrunc(v, r);
                }
            } else if (c == '%') {
                self.pos += 1;
                const r = try self.unary();
                if (r == 0) {
                    self.dz = true;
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

    fn unary(self: *Parser) Err!i128 {
        const c = self.peek();
        if (c != null and c.? == '-') {
            self.pos += 1;
            const v = try self.unary();
            return -v;
        }
        return self.primary();
    }

    fn primary(self: *Parser) Err!i128 {
        const c = self.peek() orelse return Err.Syntax;
        if (c == '(') {
            self.pos += 1;
            const v = try self.expr();
            const d = self.peek() orelse return Err.Syntax;
            if (d != ')') return Err.Syntax;
            self.pos += 1;
            return v;
        }
        if (c >= '0' and c <= '9') {
            var v: i128 = 0;
            while (self.pos < self.s.len and self.s[self.pos] >= '0' and self.s[self.pos] <= '9') {
                v = v * 10 + @as(i128, self.s[self.pos] - '0');
                self.pos += 1;
            }
            return v;
        }
        return Err.Syntax;
    }
};

fn processLine(gpa: std.mem.Allocator, out: *std.ArrayList(u8), line: []const u8) !void {
    var p = Parser{ .s = line };
    const v = p.expr() catch {
        try out.appendSlice(gpa, "ERROR syntax\n");
        return;
    };
    p.skip();
    if (p.pos != line.len) {
        try out.appendSlice(gpa, "ERROR syntax\n");
        return;
    }
    if (p.dz) {
        try out.appendSlice(gpa, "ERROR division by zero\n");
        return;
    }
    var tmp: [64]u8 = undefined;
    const s = try std.fmt.bufPrint(&tmp, "{d}\n", .{v});
    try out.appendSlice(gpa, s);
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;

    var data: std.ArrayList(u8) = .empty;
    defer data.deinit(gpa);

    const stdin = std.fs.File.stdin();
    var buf: [65536]u8 = undefined;
    while (true) {
        const n = try stdin.read(&buf);
        if (n == 0) break;
        try data.appendSlice(gpa, buf[0..n]);
    }

    var out: std.ArrayList(u8) = .empty;
    defer out.deinit(gpa);

    const items = data.items;
    var start: usize = 0;
    for (items, 0..) |ch, i| {
        if (ch == '\n') {
            try processLine(gpa, &out, items[start..i]);
            start = i + 1;
        }
    }
    if (start < items.len) {
        try processLine(gpa, &out, items[start..]);
    }

    try std.fs.File.stdout().writeAll(out.items);
}
```