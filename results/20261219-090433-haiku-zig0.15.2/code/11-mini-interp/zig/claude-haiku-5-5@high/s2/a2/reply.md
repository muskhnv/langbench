```zig
const std = @import("std");

const TK = enum {
    int,
    ident,
    kw_fn,
    kw_let,
    kw_if,
    kw_else,
    kw_while,
    kw_break,
    kw_continue,
    kw_return,
    kw_print,
    kw_array,
    kw_len,
    plus,
    minus,
    star,
    slash,
    percent,
    eq,
    ne,
    lt,
    le,
    gt,
    ge,
    andand,
    oror,
    bang,
    assign,
    lparen,
    rparen,
    lbrack,
    rbrack,
    lbrace,
    rbrace,
    comma,
    semi,
    invalid,
    eof,
};

const Token = struct {
    kind: TK,
    line: usize,
    text: []const u8,
    val: i64,
};

const BinOp = enum { add, sub, mul, div, mod, eq, ne, lt, le, gt, ge, and_, or_ };
const UnOp = enum { neg, not };

const Expr = union(enum) {
    lit: i64,
    variable: struct { name: []const u8, line: usize },
    index: struct { base: *Expr, idx: *Expr, line: usize },
    call: struct { name: []const u8, args: []const *Expr, line: usize },
    arr_lit: []const *Expr,
    arr_new: struct { e: *Expr, line: usize },
    alen: struct { e: *Expr, line: usize },
    unary: struct { op: UnOp, e: *Expr, line: usize },
    binary: struct { op: BinOp, l: *Expr, r: *Expr, line: usize },
};

const Stmt = union(enum) {
    let: struct { name: []const u8, e: *Expr },
    assign: struct { name: []const u8, line: usize, idx: []const *Expr, lines: []const usize, e: *Expr },
    expr: *Expr,
    print: *Expr,
    ifs: struct { cond: *Expr, line: usize, then_b: []const Stmt, else_b: []const Stmt },
    whiles: struct { cond: *Expr, line: usize, body: []const Stmt },
    brk,
    cont,
    ret: ?*Expr,
    block: []const Stmt,
};

const FuncDef = struct {
    name: []const u8,
    params: []const []const u8,
    body: []const Stmt,
};

const PErr = error{ Syntax, OutOfMemory };
var syntax_line: usize = 0;

fn synErr(line: usize) PErr {
    syntax_line = line;
    return error.Syntax;
}

const RtErr = error{ Runtime, OutOfMemory };
var rt_line: usize = 0;
var rt_kind: []const u8 = "";

fn rtFail(line: usize, kind: []const u8) RtErr {
    rt_line = line;
    rt_kind = kind;
    return error.Runtime;
}

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') or c == '_';
}

fn keywordKind(s: []const u8) ?TK {
    const names = [_][]const u8{ "fn", "let", "if", "else", "while", "break", "continue", "return", "print", "array", "len" };
    const kinds = [_]TK{ .kw_fn, .kw_let, .kw_if, .kw_else, .kw_while, .kw_break, .kw_continue, .kw_return, .kw_print, .kw_array, .kw_len };
    for (names, 0..) |n, i| {
        if (std.mem.eql(u8, n, s)) return kinds[i];
    }
    return null;
}

fn lex(alloc: std.mem.Allocator, src: []const u8) std.mem.Allocator.Error!std.ArrayList(Token) {
    var toks: std.ArrayList(Token) = .empty;
    var i: usize = 0;
    var line: usize = 1;
    while (i < src.len) {
        const c = src[i];
        if (c == '\n') {
            line += 1;
            i += 1;
            continue;
        }
        if (c == ' ' or c == '\t' or c == '\r') {
            i += 1;
            continue;
        }
        if (c == '#') {
            while (i < src.len and src[i] != '\n') : (i += 1) {}
            continue;
        }
        if (isDigit(c)) {
            const start = i;
            var v: i64 = 0;
            var bad = false;
            while (i < src.len and isDigit(src[i])) : (i += 1) {
                if (bad) continue;
                const d: i64 = src[i] - '0';
                const m = @mulWithOverflow(v, 10);
                if (m[1] != 0) {
                    bad = true;
                    continue;
                }
                const a = @addWithOverflow(m[0], d);
                if (a[1] != 0) {
                    bad = true;
                    continue;
                }
                v = a[0];
            }
            const kind: TK = if (bad) TK.invalid else TK.int;
            try toks.append(alloc, .{ .kind = kind, .line = line, .text = src[start..i], .val = v });
            continue;
        }
        if (isAlpha(c)) {
            const start = i;
            while (i < src.len and (isAlpha(src[i]) or isDigit(src[i]))) : (i += 1) {}
            const s = src[start..i];
            const kind: TK = keywordKind(s) orelse TK.ident;
            try toks.append(alloc, .{ .kind = kind, .line = line, .text = s, .val = 0 });
            continue;
        }
        const n1: u8 = if (i + 1 < src.len) src[i + 1] else 0;
        var kind: TK = .invalid;
        var len: usize = 1;
        switch (c) {
            '+' => {
                kind = .plus;
            },
            '-' => {
                kind = .minus;
            },
            '*' => {
                kind = .star;
            },
            '/' => {
                kind = .slash;
            },
            '%' => {
                kind = .percent;
            },
            '(' => {
                kind = .lparen;
            },
            ')' => {
                kind = .rparen;
            },
            '[' => {
                kind = .lbrack;
            },
            ']' => {
                kind = .rbrack;
            },
            '{' => {
                kind = .lbrace;
            },
            '}' => {
                kind = .rbrace;
            },
            ',' => {
                kind = .comma;
            },
            ';' => {
                kind = .semi;
            },
            '=' => {
                if (n1 == '=') {
                    kind = .eq;
                    len = 2;
                } else {
                    kind = .assign;
                }
            },
            '!' => {
                if (n1 == '=') {
                    kind = .ne;
                    len = 2;
                } else {
                    kind = .bang;
                }
            },
            '<' => {
                if (n1 == '=') {
                    kind = .le;
                    len = 2;
                } else {
                    kind = .lt;
                }
            },
            '>' => {
                if (n1 == '=') {
                    kind = .ge;
                    len = 2;
                } else {
                    kind = .gt;
                }
            },
            '&' => {
                if (n1 == '&') {
                    kind = .andand;
                    len = 2;
                }
            },
            '|' => {
                if (n1 == '|') {
                    kind = .oror;
                    len = 2;
                }
            },
            else => {},
        }
        try toks.append(alloc, .{ .kind = kind, .line = line, .text = src[i .. i + len], .val = 0 });
        i += len;
    }
    return toks;
}

fn makeAssign(alloc: std.mem.Allocator, target: *Expr, rhs: *Expr) PErr!Stmt {
    var idxs: std.ArrayList(*Expr) = .empty;
    var lines: std.ArrayList(usize) = .empty;
    var cur = target;
    while (true) {
        switch (cur.*) {
            .index => |ix| {
                try idxs.append(alloc, ix.idx);
                try lines.append(alloc, ix.line);
                cur = ix.base;
            },
            else => break,
        }
    }
    std.mem.reverse(*Expr, idxs.items);
    std.mem.reverse(usize, lines.items);
    return .{ .assign = .{
        .name = cur.variable.name,
        .line = cur.variable.line,
        .idx = try idxs.toOwnedSlice(alloc),
        .lines = try lines.toOwnedSlice(alloc),
        .e = rhs,
    } };
}

fn isPureChain(e: *Expr) bool {
    var cur = e;
    while (true) {
        switch (cur.*) {
            .index => |ix| {
                cur = ix.base;
            },
            .variable => return true,
            else => return false,
        }
    }
}

const Parser = struct {
    alloc: std.mem.Allocator,
    toks: []const Token,
    pos: usize = 0,
    eof_line: usize,
    loop_depth: usize = 0,
    in_func: bool = false,
    decl_names: std.ArrayList([]const u8) = .empty,
    decl_marks: std.ArrayList(usize) = .empty,
    funcs: std.ArrayList(FuncDef) = .empty,
    func_map: std.StringHashMap(usize),

    fn peek(self: *Parser) Token {
        if (self.pos < self.toks.len) return self.toks[self.pos];
        return .{ .kind = .eof, .line = self.eof_line, .text = "", .val = 0 };
    }

    fn advance(self: *Parser) void {
        if (self.pos < self.toks.len) self.pos += 1;
    }

    fn expect(self: *Parser, k: TK) PErr!Token {
        const t = self.peek();
        if (t.kind != k) return synErr(t.line);
        self.advance();
        return t;
    }

    fn pushScope(self: *Parser) PErr!void {
        try self.decl_marks.append(self.alloc, self.decl_names.items.len);
    }

    fn popScope(self: *Parser) void {
        const m = self.decl_marks.pop().?;
        self.decl_names.shrinkRetainingCapacity(m);
    }

    fn declare(self: *Parser, t: Token) PErr!void {
        const m = self.decl_marks.items[self.decl_marks.items.len - 1];
        for (self.decl_names.items[m..]) |n| {
            if (std.mem.eql(u8, n, t.text)) return synErr(t.line);
        }
        try self.decl_names.append(self.alloc, t.text);
    }

    fn mk(self: *Parser, e: Expr) PErr!*Expr {
        const p = try self.alloc.create(Expr);
        p.* = e;
        return p;
    }

    fn parseFuncDef(self: *Parser) PErr!void {
        self.advance(); // 'fn'
        const nt = self.peek();
        if (nt.kind != .ident) return synErr(nt.line);
        if (self.func_map.contains(nt.text)) return synErr(nt.line);
        self.advance();
        _ = try self.expect(.lparen);
        try self.pushScope();
        var params: std.ArrayList([]const u8) = .empty;
        if (self.peek().kind == .ident) {
            const p = self.peek();
            try self.declare(p);
            try params.append(self.alloc, p.text);
            self.advance();
            while (self.peek().kind == .comma) {
                self.advance();
                const q = self.peek();
                if (q.kind != .ident) return synErr(q.line);
                try self.declare(q);
                try params.append(self.alloc, q.text);
                self.advance();
            }
        }
        _ = try self.expect(.rparen);
        const saved_in = self.in_func;
        const saved_loop = self.loop_depth;
        self.in_func = true;
        self.loop_depth = 0;
        const body = try self.parseBlockContents();
        self.in_func = saved_in;
        self.loop_depth = saved_loop;
        self.popScope();
        try self.func_map.put(nt.text, self.funcs.items.len);
        try self.funcs.append(self.alloc, .{
            .name = nt.text,
            .params = try params.toOwnedSlice(self.alloc),
            .body = body,
        });
    }

    fn parseBlockContents(self: *Parser) PErr![]const Stmt {
        _ = try self.expect(.lbrace);
        var list: std.ArrayList(Stmt) = .empty;
        while (self.peek().kind != .rbrace) {
            const s = try self.parseStatement();
            try list.append(self.alloc, s);
        }
        self.advance();
        return try list.toOwnedSlice(self.alloc);
    }

    fn parseBlockScoped(self: *Parser) PErr![]const Stmt {
        try self.pushScope();
        const b = try self.parseBlockContents();
        self.popScope();
        return b;
    }

    fn parseIf(self: *Parser) PErr!Stmt {
        const t = self.peek();
        self.advance(); // 'if'
        _ = try self.expect(.lparen);
        const cond = try self.parseExpr();
        _ = try self.expect(.rparen);
        const then_b = try self.parseBlockScoped();
        var else_b: []const Stmt = &.{};
        if (self.peek().kind == .kw_else) {
            self.advance();
            if (self.peek().kind == .kw_if) {
                const s = try self.parseIf();
                var l: std.ArrayList(Stmt) = .empty;
                try l.append(self.alloc, s);
                else_b = try l.toOwnedSlice(self.alloc);
            } else {
                else_b = try self.parseBlockScoped();
            }
        }
        return .{ .ifs = .{ .cond = cond, .line = t.line, .then_b = then_b, .else_b = else_b } };
    }

    fn parseStatement(self: *Parser) PErr!Stmt {
        const t = self.peek();
        switch (t.kind) {
            .kw_let => {
                self.advance();
                const nt = self.peek();
                if (nt.kind != .ident) return synErr(nt.line);
                try self.declare(nt);
                self.advance();
                _ = try self.expect(.assign);
                const e = try self.parseExpr();
                _ = try self.expect(.semi);
                return .{ .let = .{ .name = nt.text, .e = e } };
            },
            .kw_print => {
                self.advance();
                const e = try self.parseExpr();
                _ = try self.expect(.semi);
                return .{ .print = e };
            },
            .kw_if => return try self.parseIf(),
            .kw_while => {
                self.advance();
                _ = try self.expect(.lparen);
                const c = try self.parseExpr();
                _ = try self.expect(.rparen);
                self.loop_depth += 1;
                const body = try self.parseBlockScoped();
                self.loop_depth -= 1;
                return .{ .whiles = .{ .cond = c, .line = t.line, .body = body } };
            },
            .kw_break => {
                if (self.loop_depth == 0) return synErr(t.line);
                self.advance();
                _ = try self.expect(.semi);
                return .brk;
            },
            .kw_continue => {
                if (self.loop_depth == 0) return synErr(t.line);
                self.advance();
                _ = try self.expect(.semi);
                return .cont;
            },
            .kw_return => {
                if (!self.in_func) return synErr(t.line);
                self.advance();
                if (self.peek().kind == .semi) {
                    self.advance();
                    return .{ .ret = null };
                }
                const e = try self.parseExpr();
                _ = try self.expect(.semi);
                return .{ .ret = e };
            },
            .lbrace => {
                const body = try self.parseBlockScoped();
                return .{ .block = body };
            },
            else => {
                const e = try self.parseExpr();
                if (self.peek().kind == .assign) {
                    const at = self.peek();
                    if (t.kind != .ident or !isPureChain(e)) return synErr(at.line);
                    self.advance();
                    const rhs = try self.parseExpr();
                    _ = try self.expect(.semi);
                    return try makeAssign(self.alloc, e, rhs);
                }
                _ = try self.expect(.semi);
                return .{ .expr = e };
            },
        }
    }

    fn parseExpr(self: *Parser) PErr!*Expr {
        return self.parseOr();
    }

    fn parseOr(self: *Parser) PErr!*Expr {
        var l = try self.parseAnd();
        while (self.peek().kind == .oror) {
            const t = self.peek();
            self.advance();
            const r = try self.parseAnd();
            l = try self.mk(.{ .binary = .{ .op = BinOp.or_, .l = l, .r = r, .line = t.line } });
        }
        return l;
    }

    fn parseAnd(self: *Parser) PErr!*Expr {
        var l = try self.parseEquality();
        while (self.peek().kind == .andand) {
            const t = self.peek();
            self.advance();
            const r = try self.parseEquality();
            l = try self.mk(.{ .binary = .{ .op = BinOp.and_, .l = l, .r = r, .line = t.line } });
        }
        return l;
    }

    fn parseEquality(self: *Parser) PErr!*Expr {
        const l = try self.parseRelation();
        const k = self.peek().kind;
        if (k == .eq or k == .ne) {
            const t = self.peek();
            self.advance();
            const r = try self.parseRelation();
            const op: BinOp = if (k == .eq) BinOp.eq else BinOp.ne;
            return try self.mk(.{ .binary = .{ .op = op, .l = l, .r = r, .line = t.line } });
        }
        return l;
    }

    fn parseRelation(self: *Parser) PErr!*Expr {
        const l = try self.parseSum();
        const k = self.peek().kind;
        if (k == .lt or k == .le or k == .gt or k == .ge) {
            const t = self.peek();
            self.advance();
            const r = try self.parseSum();
            const op: BinOp = switch (k) {
                .lt => BinOp.lt,
                .le => BinOp.le,
                .gt => BinOp.gt,
                else => BinOp.ge,
            };
            return try self.mk(.{ .binary = .{ .op = op, .l = l, .r = r, .line = t.line } });
        }
        return l;
    }

    fn parseSum(self: *Parser) PErr!*Expr {
        var l = try self.parseProduct();
        while (true) {
            const k = self.peek().kind;
            if (k != .plus and k != .minus) break;
            const t = self.peek();
            self.advance();
            const r = try self.parseProduct();
            const op: BinOp = if (k == .plus) BinOp.add else BinOp.sub;
            l = try self.mk(.{ .binary = .{ .op = op, .l = l, .r = r, .line = t.line } });
        }
        return l;
    }

    fn parseProduct(self: *Parser) PErr!*Expr {
        var l = try self.parseUnary();
        while (true) {
            const k = self.peek().kind;
            if (k != .star and k != .slash and k != .percent) break;
            const t = self.peek();
            self.advance();
            const r = try self.parseUnary();
            const op: BinOp = switch (k) {
                .star => BinOp.mul,
                .slash => BinOp.div,
                else => BinOp.mod,
            };
            l = try self.mk(.{ .binary = .{ .op = op, .l = l, .r = r, .line = t.line } });
        }
        return l;
    }

    fn parseUnary(self: *Parser) PErr!*Expr {
        const t = self.peek();
        if (t.kind == .minus or t.kind == .bang) {
            self.advance();
            const e = try self.parseUnary();
            const op: UnOp = if (t.kind == .minus) UnOp.neg else UnOp.not;
            return try self.mk(.{ .unary = .{ .op = op, .e = e, .line = t.line } });
        }
        return self.parsePostfix();
    }

    fn parsePostfix(self: *Parser) PErr!*Expr {
        var e = try self.parsePrimary();
        while (self.peek().kind == .lbrack) {
            const t = self.peek();
            self.advance();
            const i = try self.parseExpr();
            _ = try self.expect(.rbrack);
            e = try self.mk(.{ .index = .{ .base = e, .idx = i, .line = t.line } });
        }
        return e;
    }

    fn parseArgList(self: *Parser) PErr![]const *Expr {
        var list: std.ArrayList(*Expr) = .empty;
        const first = try self.parseExpr();
        try list.append(self.alloc, first);
        while (self.peek().kind == .comma) {
            self.advance();
            const e = try self.parseExpr();
            try list.append(self.alloc, e);
        }
        return try list.toOwnedSlice(self.alloc);
    }

    fn parsePrimary(self: *Parser) PErr!*Expr {
        const t = self.peek();
        switch (t.kind) {
            .int => {
                self.advance();
                return try self.mk(.{ .lit = t.val });
            },
            .ident => {
                self.advance();
                if (self.peek().kind == .lparen) {
                    self.advance();
                    var args: []const *Expr = &.{};
                    if (self.peek().kind != .rparen) args = try self.parseArgList();
                    _ = try self.expect(.rparen);
                    return try self.mk(.{ .call = .{ .name = t.text, .args = args, .line = t.line } });
                }
                return try self.mk(.{ .variable = .{ .name = t.text, .line = t.line } });
            },
            .kw_array => {
                self.advance();
                _ = try self.expect(.lparen);
                const e = try self.parseExpr();
                _ = try self.expect(.rparen);
                return try self.mk(.{ .arr_new = .{ .e = e, .line = t.line } });
            },
            .kw_len => {
                self.advance();
                _ = try self.expect(.lparen);
                const e = try self.parseExpr();
                _ = try self.expect(.rparen);
                return try self.mk(.{ .alen = .{ .e = e, .line = t.line } });
            },
            .lparen => {
                self.advance();
                const e = try self.parseExpr();
                _ = try self.expect(.rparen);
                return e;
            },
            .lbrack => {
                self.advance();
                var items: []const *Expr = &.{};
                if (self.peek().kind != .rbrack) items = try self.parseArgList();
                _ = try self.expect(.rbrack);
                return try self.mk(.{ .arr_lit = items });
            },
            else => return synErr(t.line),
        }
    }

    fn parseTop(self: *Parser, top: *std.ArrayList(Stmt)) PErr!void {
        while (self.peek().kind != .eof) {
            if (self.peek().kind == .kw_fn) {
                try self.parseFuncDef();
            } else {
                const s = try self.parseStatement();
                try top.append(self.alloc, s);
            }
        }
    }
};

const Value = union(enum) {
    int: i64,
    arr: *Array,
};

const Array = struct {
    items: []Value,
};

const Binding = struct {
    name: []const u8,
    val: Value,
};

const Flow = union(enum) {
    normal,
    brk,
    cont,
    ret: Value,
};

fn asInt(v: Value) ?i64 {
    return switch (v) {
        .int => |i| i,
        .arr => null,
    };
}

fn asArr(v: Value) ?*Array {
    return switch (v) {
        .int => null,
        .arr => |a| a,
    };
}

fn b2v(b: bool) Value {
    return Value{ .int = if (b) 1 else 0 };
}

fn indexGet(base: Value, ix: Value, line: usize) RtErr!Value {
    const arr = asArr(base) orelse return rtFail(line, "type error");
    const i = asInt(ix) orelse return rtFail(line, "type error");
    const n: i64 = @intCast(arr.items.len);
    if (i < 0 or i >= n) return rtFail(line, "index out of range");
    return arr.items[@intCast(i)];
}

fn binOp(op: BinOp, a: Value, b: Value, line: usize) RtErr!Value {
    if (op == .eq or op == .ne) {
        const same: bool = switch (a) {
            .int => |x| blk: {
                const y = asInt(b) orelse return rtFail(line, "type error");
                break :blk x == y;
            },
            .arr => |x| blk: {
                const y = asArr(b) orelse return rtFail(line, "type error");
                break :blk x == y;
            },
        };
        return b2v(if (op == .eq) same else !same);
    }
    const x = asInt(a) orelse return rtFail(line, "type error");
    const y = asInt(b) orelse return rtFail(line, "type error");
    const MIN = std.math.minInt(i64);
    switch (op) {
        .add => {
            const r = @addWithOverflow(x, y);
            if (r[1] != 0) return rtFail(line, "overflow");
            return Value{ .int = r[0] };
        },
        .sub => {
            const r = @subWithOverflow(x, y);
            if (r[1] != 0) return rtFail(line, "overflow");
            return Value{ .int = r[0] };
        },
        .mul => {
            const r = @mulWithOverflow(x, y);
            if (r[1] != 0) return rtFail(line, "overflow");
            return Value{ .int = r[0] };
        },
        .div => {
            if (y == 0) return rtFail(line, "division by zero");
            if (y == -1) {
                if (x == MIN) return rtFail(line, "overflow");
                return Value{ .int = -x };
            }
            return Value{ .int = @divTrunc(x, y) };
        },
        .mod => {
            if (y == 0) return rtFail(line, "division by zero");
            if (y == -1) return Value{ .int = 0 };
            return Value{ .int = @rem(x, y) };
        },
        .lt => return b2v(x < y),
        .le => return b2v(x <= y),
        .gt => return b2v(x > y),
        .ge => return b2v(x >= y),
        else => unreachable,
    }
}

const Interp = struct {
    alloc: std.mem.Allocator,
    funcs: []const FuncDef,
    func_map: std.StringHashMap(usize),
    vars: std.ArrayList(Binding) = .empty,
    base: usize = 0,
    depth: usize = 0,
    out: std.ArrayList(u8) = .empty,

    fn lookup(self: *Interp, name: []const u8) ?usize {
        var i = self.vars.items.len;
        while (i > self.base) {
            i -= 1;
            if (std.mem.eql(u8, self.vars.items[i].name, name)) return i;
        }
        return null;
    }

    fn eval(self: *Interp, e: *const Expr) RtErr!Value {
        switch (e.*) {
            .lit => |v| return Value{ .int = v },
            .variable => |v| {
                const i = self.lookup(v.name) orelse return rtFail(v.line, "undefined variable");
                return self.vars.items[i].val;
            },
            .index => |v| {
                const b = try self.eval(v.base);
                const ix = try self.eval(v.idx);
                return try indexGet(b, ix, v.line);
            },
            .call => |v| return try self.callFn(v.name, v.args, v.line),
            .arr_lit => |items| {
                const arr = try self.alloc.alloc(Value, items.len);
                for (items, 0..) |ie, k| {
                    arr[k] = try self.eval(ie);
                }
                const a = try self.alloc.create(Array);
                a.* = .{ .items = arr };
                return Value{ .arr = a };
            },
            .arr_new => |v| {
                const x = try self.eval(v.e);
                const n = asInt(x) orelse return rtFail(v.line, "type error");
                if (n < 0) return rtFail(v.line, "negative size");
                const arr = try self.alloc.alloc(Value, @intCast(n));
                @memset(arr, Value{ .int = 0 });
                const a = try self.alloc.create(Array);
                a.* = .{ .items = arr };
                return Value{ .arr = a };
            },
            .alen => |v| {
                const x = try self.eval(v.e);
                const arr = asArr(x) orelse return rtFail(v.line, "type error");
                const n: i64 = @intCast(arr.items.len);
                return Value{ .int = n };
            },
            .unary => |v| {
                const x = try self.eval(v.e);
                const a = asInt(x) orelse return rtFail(v.line, "type error");
                switch (v.op) {
                    .neg => {
                        const r = @subWithOverflow(@as(i64, 0), a);
                        if (r[1] != 0) return rtFail(v.line, "overflow");
                        return Value{ .int = r[0] };
                    },
                    .not => return Value{ .int = if (a == 0) 1 else 0 },
                }
            },
            .binary => |v| {
                if (v.op == .and_ or v.op == .or_) {
                    const a = asInt(try self.eval(v.l)) orelse return rtFail(v.line, "type error");
                    if (v.op == .and_) {
                        if (a == 0) return Value{ .int = 0 };
                    } else {
                        if (a != 0) return Value{ .int = 1 };
                    }
                    const b = asInt(try self.eval(v.r)) orelse return rtFail(v.line, "type error");
                    return Value{ .int = if (b != 0) 1 else 0 };
                }
                const a = try self.eval(v.l);
                const b = try self.eval(v.r);
                return try binOp(v.op, a, b, v.line);
            },
        }
    }

    fn callFn(self: *Interp, name: []const u8, args: []const *Expr, line: usize) RtErr!Value {
        const fidx = self.func_map.get(name) orelse return rtFail(line, "undefined function");
        const f = self.funcs[fidx];
        if (args.len != f.params.len) return rtFail(line, "wrong argument count");
        const argv = try self.alloc.alloc(Value, args.len);
        for (args, 0..) |ae, k| {
            argv[k] = try self.eval(ae);
        }
        if (self.depth >= 1000) return rtFail(line, "stack overflow");
        const saved_len = self.vars.items.len;
        const saved_base = self.base;
        self.base = saved_len;
        for (f.params, 0..) |pn, k| {
            try self.vars.append(self.alloc, .{ .name = pn, .val = argv[k] });
        }
        self.depth += 1;
        const flow = try self.execStmts(f.body);
        self.depth -= 1;
        self.vars.shrinkRetainingCapacity(saved_len);
        self.base = saved_base;
        switch (flow) {
            .ret => |rv| return rv,
            else => return Value{ .int = 0 },
        }
    }

    fn execStmts(self: *Interp, stmts: []const Stmt) RtErr!Flow {
        for (stmts) |*s| {
            const f = try self.exec(s);
            switch (f) {
                .normal => {},
                else => return f,
            }
        }
        return .normal;
    }

    fn execBlock(self: *Interp, stmts: []const Stmt) RtErr!Flow {
        const saved = self.vars.items.len;
        const f = try self.execStmts(stmts);
        self.vars.shrinkRetainingCapacity(saved);
        return f;
    }

    fn execAssign(self: *Interp, name: []const u8, line: usize, idx: []const *Expr, lines: []const usize, e: *Expr) RtErr!void {
        const vi = self.lookup(name) orelse return rtFail(line, "undefined variable");
        if (idx.len == 0) {
            const val = try self.eval(e);
            self.vars.items[vi].val = val;
            return;
        }
        var cur = self.vars.items[vi].val;
        const k = idx.len;
        var j: usize = 0;
        while (j + 1 < k) : (j += 1) {
            const ix = try self.eval(idx[j]);
            cur = try indexGet(cur, ix, lines[j]);
        }
        const last = try self.eval(idx[k - 1]);
        const val = try self.eval(e);
        const ln = lines[k - 1];
        const arr = asArr(cur) orelse return rtFail(ln, "type error");
        const ii = asInt(last) orelse return rtFail(ln, "type error");
        const n: i64 = @intCast(arr.items.len);
        if (ii < 0 or ii >= n) return rtFail(ln, "index out of range");
        arr.items[@intCast(ii)] = val;
    }

    fn writeValue(self: *Interp, v: Value, stack: *std.ArrayList(*Array)) std.mem.Allocator.Error!void {
        switch (v) {
            .int => |i| {
                var tmp: [32]u8 = undefined;
                const s = std.fmt.bufPrint(&tmp, "{d}", .{i}) catch unreachable;
                try self.out.appendSlice(self.alloc, s);
            },
            .arr => |a| {
                for (stack.items) |p| {
                    if (p == a) {
                        try self.out.appendSlice(self.alloc, "[...]");
                        return;
                    }
                }
                try self.out.append(self.alloc, '[');
                try stack.append(self.alloc, a);
                for (a.items, 0..) |item, k| {
                    if (k > 0) try self.out.appendSlice(self.alloc, ", ");
                    try self.writeValue(item, stack);
                }
                _ = stack.pop();
                try self.out.append(self.alloc, ']');
            },
        }
    }

    fn exec(self: *Interp, s: *const Stmt) RtErr!Flow {
        switch (s.*) {
            .let => |v| {
                const val = try self.eval(v.e);
                try self.vars.append(self.alloc, .{ .name = v.name, .val = val });
                return .normal;
            },
            .assign => |v| {
                try self.execAssign(v.name, v.line, v.idx, v.lines, v.e);
                return .normal;
            },
            .expr => |e| {
                _ = try self.eval(e);
                return .normal;
            },
            .print => |e| {
                const val = try self.eval(e);
                var stack: std.ArrayList(*Array) = .empty;
                try self.writeValue(val, &stack);
                try self.out.append(self.alloc, '\n');
                return .normal;
            },
            .ifs => |v| {
                const c = try self.eval(v.cond);
                const iv = asInt(c) orelse return rtFail(v.line, "type error");
                if (iv != 0) return try self.execBlock(v.then_b);
                return try self.execBlock(v.else_b);
            },
            .whiles => |v| {
                while (true) {
                    const c = try self.eval(v.cond);
                    const iv = asInt(c) orelse return rtFail(v.line, "type error");
                    if (iv == 0) break;
                    const f = try self.execBlock(v.body);
                    switch (f) {
                        .brk => break,
                        .ret => return f,
                        .normal, .cont => {},
                    }
                }
                return .normal;
            },
            .brk => return .brk,
            .cont => return .cont,
            .ret => |oe| {
                if (oe) |ex| {
                    const val = try self.eval(ex);
                    return Flow{ .ret = val };
                }
                return Flow{ .ret = Value{ .int = 0 } };
            },
            .block => |b| return try self.execBlock(b),
        }
    }
};

fn writeAll(data: []const u8) !void {
    var off: usize = 0;
    while (off < data.len) {
        off += try std.posix.write(std.posix.STDOUT_FILENO, data[off..]);
    }
}

pub fn main() !void {
    var arena = std.heap.ArenaAllocator.init(std.heap.page_allocator);
    defer arena.deinit();
    const alloc = arena.allocator();

    var input: std.ArrayList(u8) = .empty;
    var buf: [65536]u8 = undefined;
    while (true) {
        const n = std.posix.read(std.posix.STDIN_FILENO, &buf) catch break;
        if (n == 0) break;
        try input.appendSlice(alloc, buf[0..n]);
    }

    const toks = try lex(alloc, input.items);
    const eof_line: usize = if (toks.items.len > 0) toks.items[toks.items.len - 1].line else 1;
    var p = Parser{
        .alloc = alloc,
        .toks = toks.items,
        .eof_line = eof_line,
        .func_map = std.StringHashMap(usize).init(alloc),
    };
    try p.pushScope();
    var top: std.ArrayList(Stmt) = .empty;
    if (p.parseTop(&top)) |_| {} else |e| switch (e) {
        error.Syntax => {
            var msg: [64]u8 = undefined;
            const s = std.fmt.bufPrint(&msg, "SYNTAX ERROR line {d}\n", .{syntax_line}) catch unreachable;
            try writeAll(s);
            return;
        },
        error.OutOfMemory => return error.OutOfMemory,
    }

    var it = Interp{
        .alloc = alloc,
        .funcs = try p.funcs.toOwnedSlice(alloc),
        .func_map = p.func_map,
    };
    if (it.execStmts(top.items)) |_| {} else |e| switch (e) {
        error.Runtime => {
            try writeAll(it.out.items);
            var msg: [192]u8 = undefined;
            const s = std.fmt.bufPrint(&msg, "RUNTIME ERROR line {d}: {s}\n", .{ rt_line, rt_kind }) catch unreachable;
            try writeAll(s);
            return;
        },
        error.OutOfMemory => return error.OutOfMemory,
    }
    try writeAll(it.out.items);
}
```