```zig
const std = @import("std");

const Parser = struct {
    s: []const u8,
    pos: usize,
    div0: bool,

    fn skip(self: *Parser) void {
        while (self.pos < self.s.len and (self.s[self.pos] == ' ' or self.s[self.pos] == '\t')) {
            self.pos += 1;
        }
    }

    fn expr(self: *Parser, out: *i128) bool {
        var v: i128 = 0;
        if (!self.term(&v)) return false;
        while (true) {
            self.skip();
            if (self.pos >= self.s.len) break;
            const c = self.s[self.pos];
            if (c != '+' and c != '-') break;
            self.pos += 1;
            var r: i128 = 0;
            if (!self.term(&r)) return false;
            v = if (c == '+') v + r else v - r;
        }
        out.* = v;
        return true;
    }

    fn term(self: *Parser, out: *i128) bool {
        var v: i128 = 0;
        if (!self.unary(&v)) return false;
        while (true) {
            self.skip();
            if (self.pos >= self.s.len) break;
            const c = self.s[self.pos];
            if (c != '*' and c != '/' and c != '%') break;
            self.pos += 1;
            var r: i128 = 0;
            if (!self.unary(&r)) return false;
            switch (c) {
                '*' => v = v * r,
                '/' => {
                    if (r == 0) {
                        self.div0 = true;
                        v = 0;
                    } else {
                        v = @divTrunc(v, r);
                    }
                },
                else => {
                    if (r == 0) {
                        self.div0 = true;
                        v = 0;
                    } else {
                        v = @rem(v, r);
                    }
                },
            }
        }
        out.* = v;
        return true;
    }

    fn unary(self: *Parser, out: *i128) bool {
        self.skip();
        if (self.pos < self.s.len and self.s[self.pos] == '-') {
            self.pos += 1;
            var v: i128 = 0;
            if (!self.unary(&v)) return false;
            out.* = -v;
            return true;
        }
        return self.primary(out);
    }

    fn primary(self: *Parser, out: *i128) bool {
        self.skip();
        if (self.pos >= self.s.len) return false;
        const c = self.s[self.pos];
        if (c >= '0' and c <= '9') {
            var v: i128 = 0;
            while (self.pos < self.s.len and self.s[self.pos] >= '0' and self.s[self.pos] <= '9') {
                v = v * 10 + @as(i128, self.s[self.pos] - '0');
                self.pos += 1;
            }
            out.* = v;
            return true;
        }
        if (c == '(') {
            self.pos += 1;
            var v: i128 = 0;
            if (!self.expr(&v)) return false;
            self.skip();
            if (self.pos < self.s.len and self.s[self.pos] == ')') {
                self.pos += 1;
                out.* = v;
                return true;
            }
            return false;
        }
        return false;
    }
};

fn processLine(gpa: std.mem.Allocator, out: *std.ArrayList(u8), line: []const u8) !void {
    var p = Parser{ .s = line, .pos = 0, .div0 = false };
    var v: i128 = 0;
    var ok = p.expr(&v);
    if (ok) {
        p.skip();
        if (p.pos != line.len) ok = false;
    }
    if (!ok) {
        try out.appendSlice(gpa, "ERROR syntax\n");
        return;
    }
    if (p.div0) {
        try out.appendSlice(gpa, "ERROR division by zero\n");
        return;
    }
    var tmp: [64]u8 = undefined;
    const s = try std.fmt.bufPrint(&tmp, "{d}\n", .{v});
    try out.appendSlice(gpa, s);
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;

    var input: std.ArrayList(u8) = .empty;
    defer input.deinit(gpa);

    const stdin = std.fs.File.stdin();
    var buf: [65536]u8 = undefined;
    while (true) {
        const n = try stdin.read(&buf);
        if (n == 0) break;
        try input.appendSlice(gpa, buf[0..n]);
    }

    var out: std.ArrayList(u8) = .empty;
    defer out.deinit(gpa);

    const data = input.items;
    var start: usize = 0;
    var i: usize = 0;
    while (i < data.len) : (i += 1) {
        if (data[i] == '\n') {
            try processLine(gpa, &out, data[start..i]);
            start = i + 1;
        }
    }
    if (start < data.len) {
        try processLine(gpa, &out, data[start..data.len]);
    }

    try std.fs.File.stdout().writeAll(out.items);
}
```