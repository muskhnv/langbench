const std = @import("std");

// Recursive-descent parser that evaluates while parsing. Every subexpression is
// evaluated (no short-circuit); a zero divisor only sets a flag, so a syntax
// error found later on the line still wins.
const Parser = struct {
    s: []const u8,
    i: usize = 0,
    div_zero: bool = false,

    fn skipWs(p: *Parser) void {
        while (p.i < p.s.len and (p.s[p.i] == ' ' or p.s[p.i] == '\t')) p.i += 1;
    }

    fn peek(p: *Parser) ?u8 {
        p.skipWs();
        return if (p.i < p.s.len) p.s[p.i] else null;
    }

    fn expr(p: *Parser) error{Syntax}!i64 {
        var v = try p.term();
        while (p.peek()) |c| {
            if (c != '+' and c != '-') break;
            p.i += 1;
            const r = try p.term();
            v = if (c == '+') v +% r else v -% r;
        }
        return v;
    }

    fn term(p: *Parser) error{Syntax}!i64 {
        var v = try p.unary();
        while (p.peek()) |c| {
            if (c != '*' and c != '/' and c != '%') break;
            p.i += 1;
            const r = try p.unary();
            if (c == '*') {
                v = v *% r;
            } else if (r == 0) {
                p.div_zero = true;
                v = 0;
            } else if (c == '/') {
                v = @divTrunc(v, r);
            } else {
                v = @rem(v, r);
            }
        }
        return v;
    }

    fn unary(p: *Parser) error{Syntax}!i64 {
        var neg = false;
        while (p.peek() == '-') {
            p.i += 1;
            neg = !neg;
        }
        const v = try p.primary();
        return if (neg) 0 -% v else v;
    }

    fn primary(p: *Parser) error{Syntax}!i64 {
        const c = p.peek() orelse return error.Syntax;
        if (c == '(') {
            p.i += 1;
            const v = try p.expr();
            if (p.peek() != ')') return error.Syntax;
            p.i += 1;
            return v;
        }
        if (!std.ascii.isDigit(c)) return error.Syntax;
        var v: i64 = 0;
        while (p.i < p.s.len and std.ascii.isDigit(p.s[p.i])) : (p.i += 1) {
            v = v *% 10 +% (p.s[p.i] - '0');
        }
        return v;
    }
};

fn evalLine(line: []const u8, w: *std.Io.Writer) !void {
    var p: Parser = .{ .s = line };
    const v = p.expr() catch return w.writeAll("ERROR syntax\n");
    if (p.peek() != null) return w.writeAll("ERROR syntax\n");
    if (p.div_zero) return w.writeAll("ERROR division by zero\n");
    try w.print("{d}\n", .{v});
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.gpa;

    var in_buf: [64 * 1024]u8 = undefined;
    var stdin = std.Io.File.stdin().reader(io, &in_buf);
    const data = try stdin.interface.allocRemaining(gpa, .unlimited);
    defer gpa.free(data);

    var out_buf: [64 * 1024]u8 = undefined;
    var stdout = std.Io.File.stdout().writer(io, &out_buf);
    const w = &stdout.interface;

    if (data.len > 0) {
        const body = if (data[data.len - 1] == '\n') data[0 .. data.len - 1] else data;
        var it = std.mem.splitScalar(u8, body, '\n');
        while (it.next()) |line| try evalLine(line, w);
    }
    try w.flush();
}
