const std = @import("std");
const Allocator = std.mem.Allocator;
const Managed = std.math.big.int.Managed;

const max_exponent = 1000;
const max_places = 100;

// ---------------------------------------------------------------- tokens

const Tok = union(enum) {
    num: []const u8,
    name: []const u8,
    op: u8,
    end,
};

const ParseError = error{Syntax} || Allocator.Error;

fn isNameChar(c: u8) bool {
    return std.ascii.isAlphanumeric(c) or c == '_';
}

/// The tokens of a line followed by `.end`.
fn lex(arena: Allocator, s: []const u8) ParseError![]const Tok {
    var toks: std.ArrayList(Tok) = .empty;
    var i: usize = 0;
    while (i < s.len) {
        const c = s[i];
        var j = i + 1;
        if (c == ' ' or c == '\t') {
            i = j;
            continue;
        }
        const tok: Tok = if (std.ascii.isDigit(c)) blk: {
            while (j < s.len and std.ascii.isDigit(s[j])) j += 1;
            if (j + 1 < s.len and s[j] == '.' and std.ascii.isDigit(s[j + 1])) {
                j += 2;
                while (j < s.len and std.ascii.isDigit(s[j])) j += 1;
            }
            break :blk .{ .num = s[i..j] };
        } else if (std.ascii.isAlphabetic(c) or c == '_') blk: {
            while (j < s.len and isNameChar(s[j])) j += 1;
            break :blk .{ .name = s[i..j] };
        } else if (std.mem.findScalar(u8, "+-*/^()=:", c) != null)
            .{ .op = c }
        else
            return error.Syntax;
        try toks.append(arena, tok);
        i = j;
    }
    try toks.append(arena, .end);
    return toks.items;
}

// ---------------------------------------------------------------- parser

const Func = enum { floor, ceil, round, abs, num, den };

const Node = union(enum) {
    num: []const u8,
    variable: []const u8,
    neg: *const Node,
    binary: struct { op: u8, left: *const Node, right: *const Node },
    call: struct { func: Func, arg: *const Node },
};

const Parser = struct {
    toks: []const Tok,
    pos: usize = 0,
    arena: Allocator,

    fn atOp(p: *const Parser, op: u8) bool {
        return switch (p.toks[p.pos]) {
            .op => |c| c == op,
            else => false,
        };
    }

    fn expect(p: *Parser, op: u8) ParseError!void {
        if (!p.atOp(op)) return error.Syntax;
        p.pos += 1;
    }

    fn new(p: *Parser, node: Node) ParseError!*const Node {
        const ptr = try p.arena.create(Node);
        ptr.* = node;
        return ptr;
    }

    fn binary(p: *Parser, op: u8, left: *const Node, right: *const Node) ParseError!*const Node {
        return p.new(.{ .binary = .{ .op = op, .left = left, .right = right } });
    }

    fn expr(p: *Parser) ParseError!*const Node {
        var left = try p.term();
        while (p.atOp('+') or p.atOp('-')) {
            const op = p.toks[p.pos].op;
            p.pos += 1;
            left = try p.binary(op, left, try p.term());
        }
        return left;
    }

    fn term(p: *Parser) ParseError!*const Node {
        var left = try p.factor();
        while (p.atOp('*') or p.atOp('/')) {
            const op = p.toks[p.pos].op;
            p.pos += 1;
            left = try p.binary(op, left, try p.factor());
        }
        return left;
    }

    fn factor(p: *Parser) ParseError!*const Node {
        if (!p.atOp('-')) return p.power();
        p.pos += 1;
        return p.new(.{ .neg = try p.factor() });
    }

    fn power(p: *Parser) ParseError!*const Node {
        const base = try p.atom();
        if (!p.atOp('^')) return base;
        p.pos += 1;
        return p.binary('^', base, try p.factor());
    }

    fn atom(p: *Parser) ParseError!*const Node {
        const tok = p.toks[p.pos];
        p.pos += 1;
        switch (tok) {
            .num => |text| return p.new(.{ .num = text }),
            .name => |name| {
                const func = std.meta.stringToEnum(Func, name) orelse
                    return p.new(.{ .variable = name });
                try p.expect('(');
                const arg = try p.expr();
                try p.expect(')');
                return p.new(.{ .call = .{ .func = func, .arg = arg } });
            },
            .op => |c| if (c == '(') {
                const e = try p.expr();
                try p.expect(')');
                return e;
            },
            .end => {},
        }
        return error.Syntax;
    }
};

const Statement = struct {
    target: ?[]const u8 = null,
    expr: *const Node,
    places: ?u32 = null,
};

/// PLACES: a NUMBER without '.' whose value is at most 100.
fn parsePlaces(tok: Tok) ParseError!u32 {
    const text = switch (tok) {
        .num => |t| t,
        else => return error.Syntax,
    };
    if (std.mem.findScalar(u8, text, '.') != null) return error.Syntax;
    const digits = std.mem.trimStart(u8, text, "0");
    if (digits.len > 3) return error.Syntax;
    const k = if (digits.len == 0) 0 else std.fmt.parseInt(u32, digits, 10) catch unreachable;
    if (k > max_places) return error.Syntax;
    return k;
}

fn parseStatement(arena: Allocator, toks: []const Tok) ParseError!Statement {
    var p: Parser = .{ .toks = toks, .arena = arena };
    var target: ?[]const u8 = null;
    const is_var = toks[0] == .name and std.meta.stringToEnum(Func, toks[0].name) == null;
    if (is_var and toks[1] == .op and toks[1].op == '=') {
        target = toks[0].name;
        p.pos = 2;
    }
    const tree = try p.expr();
    var places: ?u32 = null;
    if (target == null and p.atOp(':')) {
        places = try parsePlaces(toks[p.pos + 1]);
        p.pos += 2;
    }
    if (toks[p.pos] != .end) return error.Syntax;
    return .{ .target = target, .expr = tree, .places = places };
}

// ---------------------------------------------------------------- rationals

/// p/q in lowest terms with q > 0. Values are never modified after they are
/// built, so they may share limbs with each other and with variables.
const Rat = struct {
    num: Managed,
    den: Managed,

    fn isNegative(r: Rat) bool {
        return !r.num.isPositive() and !r.num.eqlZero();
    }

    fn isInteger(r: Rat) bool {
        return r.den.toConst().orderAgainstScalar(1) == .eq;
    }
};

const EvalError = error{
    UndefinedVariable,
    DivisionByZero,
    NonIntegerExponent,
    ExponentTooLarge,
} || Allocator.Error;

const Calc = struct {
    gpa: Allocator, // variables
    arena: Allocator, // everything computed on the current line
    scratch: *std.heap.ArenaAllocator, // gcd temporaries, reset after each reduction
    vars: std.StringHashMapUnmanaged(Rat) = .empty, // keys point into the input
    undefined_name: []const u8 = "",

    fn deinit(c: *Calc) void {
        var it = c.vars.valueIterator();
        while (it.next()) |v| {
            v.num.deinit();
            v.den.deinit();
        }
        c.vars.deinit(c.gpa);
    }

    fn int(c: *Calc, value: anytype) !Managed {
        return Managed.initSet(c.arena, value);
    }

    fn copy(c: *Calc, m: Managed) !Managed {
        return m.cloneWithDifferentAllocator(c.arena);
    }

    fn mul(c: *Calc, a: Managed, b: Managed) !Managed {
        var r = try Managed.init(c.arena);
        try r.mul(&a, &b);
        return r;
    }

    fn integer(c: *Calc, n: Managed) !Rat {
        return .{ .num = n, .den = try c.int(1) };
    }

    /// num/den in lowest terms; requires den > 0.
    fn reduce(c: *Calc, num: Managed, den: Managed) !Rat {
        // std's gcd sizes its result by the shorter operand, so gcd(0, d) must not reach it
        if (num.eqlZero()) return c.integer(try c.int(0));
        defer _ = c.scratch.reset(.retain_capacity);
        const tmp = c.scratch.allocator();
        var g = try Managed.init(tmp);
        try g.gcd(&num, &den); // Lehmer's algorithm: quadratic in the length
        if (g.toConst().orderAgainstScalar(1) == .eq) return .{ .num = num, .den = den };
        var rem = try Managed.init(tmp);
        var n = try Managed.init(c.arena);
        try n.divTrunc(&rem, &num, &g);
        var d = try Managed.init(c.arena);
        try d.divTrunc(&rem, &den, &g);
        return .{ .num = n, .den = d };
    }

    fn literal(c: *Calc, text: []const u8) !Rat {
        const dot = std.mem.findScalar(u8, text, '.');
        const places = if (dot) |i| text.len - i - 1 else 0;
        const digits = try c.arena.alloc(u8, text.len);
        var n: usize = 0;
        for (text) |ch| {
            if (ch == '.') continue;
            digits[n] = ch;
            n += 1;
        }
        var num = try Managed.init(c.arena);
        num.setString(10, digits[0..n]) catch |err| switch (err) {
            error.OutOfMemory => return error.OutOfMemory,
            else => unreachable, // the lexer only lets digits through
        };
        return c.reduce(num, try c.pow10(@intCast(places)));
    }

    fn pow10(c: *Calc, k: u32) !Managed {
        const ten = try c.int(10);
        var r = try Managed.init(c.arena);
        try r.pow(&ten, k);
        return r;
    }

    fn addSub(c: *Calc, op: u8, a: Rat, b: Rat) !Rat {
        const x = try c.mul(a.num, b.den);
        const y = try c.mul(b.num, a.den);
        var num = try Managed.init(c.arena);
        if (op == '+') try num.add(&x, &y) else try num.sub(&x, &y);
        return c.reduce(num, try c.mul(a.den, b.den));
    }

    fn div(c: *Calc, a: Rat, b: Rat) !Rat {
        if (b.num.eqlZero()) return error.DivisionByZero;
        var num = try c.mul(a.num, b.den);
        var den = try c.mul(a.den, b.num);
        if (!den.isPositive()) {
            num.negate();
            den.negate();
        }
        return c.reduce(num, den);
    }

    fn pow(c: *Calc, a: Rat, b: Rat) EvalError!Rat {
        if (!b.isInteger()) return error.NonIntegerExponent;
        const e = b.num.toInt(i32) catch return error.ExponentTooLarge;
        if (@abs(e) > max_exponent) return error.ExponentTooLarge;
        if (e < 0 and a.num.eqlZero()) return error.DivisionByZero;
        // a power of a reduced fraction is reduced
        var pn = try Managed.init(c.arena);
        try pn.pow(&a.num, @abs(e));
        var pd = try Managed.init(c.arena);
        try pd.pow(&a.den, @abs(e));
        if (e >= 0) return .{ .num = pn, .den = pd };
        if (!pn.isPositive()) { // keep the sign on the numerator
            pn.negate();
            pd.negate();
        }
        return .{ .num = pd, .den = pn };
    }

    /// floor((2|n| + d) / 2d): |n|/d rounded to the nearest integer, halves up.
    fn roundAbs(c: *Calc, n: Managed, d: Managed) !Managed {
        var twice = try Managed.init(c.arena);
        try twice.add(&n, &n);
        twice.abs();
        var top = try Managed.init(c.arena);
        try top.add(&twice, &d);
        var bottom = try Managed.init(c.arena);
        try bottom.add(&d, &d);
        var q = try Managed.init(c.arena);
        var r = try Managed.init(c.arena);
        try q.divFloor(&r, &top, &bottom);
        return q;
    }

    fn call(c: *Calc, func: Func, v: Rat) !Rat {
        var q = try Managed.init(c.arena);
        var r = try Managed.init(c.arena);
        switch (func) {
            .floor => try q.divFloor(&r, &v.num, &v.den),
            .ceil => try q.divCeil(&r, &v.num, &v.den),
            .round => {
                q = try c.roundAbs(v.num, v.den);
                if (v.isNegative()) q.negate();
            },
            .abs => {
                var n = try c.copy(v.num);
                n.abs();
                return .{ .num = n, .den = v.den };
            },
            .num => q = v.num,
            .den => q = v.den,
        }
        return c.integer(q);
    }

    /// Left to right, depth first; the first error stops the evaluation.
    fn eval(c: *Calc, node: *const Node) EvalError!Rat {
        switch (node.*) {
            .num => |text| return c.literal(text),
            .variable => |name| return c.vars.get(name) orelse {
                c.undefined_name = name;
                return error.UndefinedVariable;
            },
            .neg => |arg| {
                const v = try c.eval(arg);
                var n = try c.copy(v.num);
                n.negate();
                return .{ .num = n, .den = v.den };
            },
            .call => |f| return c.call(f.func, try c.eval(f.arg)),
            .binary => |b| {
                const left = try c.eval(b.left);
                const right = try c.eval(b.right);
                return switch (b.op) {
                    '+', '-' => c.addSub(b.op, left, right),
                    '*' => c.reduce(try c.mul(left.num, right.num), try c.mul(left.den, right.den)),
                    '/' => c.div(left, right),
                    else => c.pow(left, right),
                };
            },
        }
    }

    fn writeAbs(c: *Calc, w: *std.Io.Writer, m: Managed) !void {
        try w.writeAll(try m.toConst().abs().toStringAlloc(c.arena, 10, .lower));
    }

    fn writeRat(c: *Calc, w: *std.Io.Writer, v: Rat) !void {
        if (v.isNegative()) try w.writeByte('-');
        try c.writeAbs(w, v.num);
        if (!v.isInteger()) {
            try w.writeByte('/');
            try c.writeAbs(w, v.den);
        }
    }

    /// v rounded to k decimal places, halves away from zero.
    fn writePlaces(c: *Calc, w: *std.Io.Writer, v: Rat, k: u32) !void {
        const n = try c.roundAbs(try c.mul(v.num, try c.pow10(k)), v.den);
        const digits = try n.toConst().toStringAlloc(c.arena, 10, .lower);
        if (v.isNegative() and !n.eqlZero()) try w.writeByte('-');
        if (k == 0) return w.writeAll(digits);
        if (digits.len > k) {
            try w.print("{s}.{s}", .{ digits[0 .. digits.len - k], digits[digits.len - k ..] });
        } else { // |value| < 1: "0." and the digits padded to k places
            try w.writeAll("0.");
            try w.splatByteAll('0', k - digits.len);
            try w.writeAll(digits);
        }
    }

    fn runLine(c: *Calc, line: []const u8, w: *std.Io.Writer) !void {
        const toks = lex(c.arena, line) catch |err| switch (err) {
            error.Syntax => return w.writeAll("ERROR syntax\n"),
            else => return err,
        };
        if (toks.len == 1) return; // blank
        const st = parseStatement(c.arena, toks) catch |err| switch (err) {
            error.Syntax => return w.writeAll("ERROR syntax\n"),
            else => return err,
        };
        const v = c.eval(st.expr) catch |err| return switch (err) {
            error.UndefinedVariable => w.print("ERROR undefined variable {s}\n", .{
                c.undefined_name,
            }),
            error.DivisionByZero => w.writeAll("ERROR division by zero\n"),
            error.NonIntegerExponent => w.writeAll("ERROR non-integer exponent\n"),
            error.ExponentTooLarge => w.writeAll("ERROR exponent too large\n"),
            error.OutOfMemory => err,
        };
        if (st.places) |k| {
            try c.writePlaces(w, v, k);
        } else {
            try c.writeRat(w, v);
        }
        try w.writeByte('\n');
        if (st.target) |name| {
            const stored: Rat = .{
                .num = try v.num.cloneWithDifferentAllocator(c.gpa),
                .den = try v.den.cloneWithDifferentAllocator(c.gpa),
            };
            const gop = try c.vars.getOrPut(c.gpa, name);
            if (gop.found_existing) {
                gop.value_ptr.num.deinit();
                gop.value_ptr.den.deinit();
            }
            gop.value_ptr.* = stored;
        }
    }
};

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

    var line_arena = std.heap.ArenaAllocator.init(gpa);
    defer line_arena.deinit();
    var scratch = std.heap.ArenaAllocator.init(gpa);
    defer scratch.deinit();

    var calc: Calc = .{ .gpa = gpa, .arena = line_arena.allocator(), .scratch = &scratch };
    defer calc.deinit();

    if (data.len > 0) {
        const body = if (data[data.len - 1] == '\n') data[0 .. data.len - 1] else data;
        var it = std.mem.splitScalar(u8, body, '\n');
        while (it.next()) |line| {
            try calc.runLine(line, w);
            _ = line_arena.reset(.retain_capacity);
        }
    }
    try w.flush();
}
