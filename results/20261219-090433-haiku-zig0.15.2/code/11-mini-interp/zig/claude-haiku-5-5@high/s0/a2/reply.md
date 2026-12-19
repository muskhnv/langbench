```zig
const std = @import("std");

const Kind = enum {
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

const Tok = struct {
    kind: Kind,
    line: u32,
    start: usize,
    end: usize,
    val: i64,
};

const BinOp = enum { add, sub, mul, div, mod, eq, ne, lt, le, gt, ge, and_, or_ };

const VarE = struct { name: []const u8, line: u32 };
const IndexE = struct { base: *const Expr, idx: *const Expr, line: u32 };
const CallE = struct { name: []const u8, args: []const *const Expr, line: u32 };
const ListE = struct { items: []const *const Expr, line: u32 };
const UnE = struct { e: *const Expr, line: u32 };
const BinE = struct { op: BinOp, l: *const Expr, r: *const Expr, line: u32 };

const Expr = union(enum) {
    int: i64,
    var_: VarE,
    index: IndexE,
    call: CallE,
    array_lit: ListE,
    array_new: UnE,
    len: UnE,
    neg: UnE,
    not: UnE,
    bin: BinE,
};

const Idx = struct { e: *const Expr, line: u32 };
const LetS = struct { name: []const u8, e: *const Expr, line: u32 };
const AssignS = struct { name: []const u8, name_line: u32, idx: []const Idx, e: *const Expr };
const IfS = struct { cond: *const Expr, line: u32, then_b: []const Stmt, else_b: ?[]const Stmt };
const WhileS = struct { cond: *const Expr, line: u32, body: []const Stmt };

const Stmt = union(enum) {
    let: LetS,
    assign: AssignS,
    expr: *const Expr,
    print: *const Expr,
    if_: IfS,
    while_: WhileS,
    break_,
    continue_,
    ret: ?*const Expr,
    block: []const Stmt,
};

const FuncDef = struct {
    name: []const u8,
    params: []const []const u8,
    body: []const Stmt,
};

fn keywordKind(s: []const u8) ?Kind {
    const kws = [_]struct { []const u8, Kind }{
        .{ "fn", .kw_fn },
        .{ "let", .kw_let },
        .{ "if", .kw_if },
        .{ "else", .kw_else },
        .{ "while", .kw_while },
        .{ "break", .kw_break },
        .{ "continue", .kw_continue },
        .{ "return", .kw_return },
        .{ "print", .kw_print },
        .{ "array", .kw_array },
        .{ "len", .kw_len },
    };
    for (kws) |p| {
        if (std.mem.eql(u8, s, p[0])) return p[1];
    }
    return null;
}

fn twoCharKind(s: []const u8) ?Kind {
    if (std.mem.eql(u8, s, "==")) return .eq;
    if (std.mem.eql(u8, s, "!=")) return .ne;
    if (std.mem.eql(u8, s, "<=")) return .le;
    if (std.mem.eql(u8, s, ">=")) return .ge;
    if (std.mem.eql(u8, s, "&&")) return .andand;
    if (std.mem.eql(u8, s, "||")) return .oror;
    return null;
}

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') or c == '_';
}

fn lex(alloc: std.mem.Allocator, src: []const u8) ![]Tok {
    var toks: std.ArrayList(Tok) = .empty;
    var i: usize = 0;
    var line: u32 = 1;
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
            while (i < src.len and src[i] != '\n') i += 1;
            continue;
        }
        const start = i;
        if (isDigit(c)) {
            while (i < src.len and isDigit(src[i])) i += 1;
            if (std.fmt.parseInt(i64, src[start..i], 10)) |v| {
                try toks.append(alloc, .{ .kind = .int, .line = line, .start = start, .end = i, .val = v });
            } else |_| {
                try toks.append(alloc, .{ .kind = .invalid, .line = line, .start = start, .end = i, .val = 0 });
            }
            continue;
        }
        if (isAlpha(c)) {
            while (i < src.len and (isAlpha(src[i]) or isDigit(src[i]))) i += 1;
            const kind = keywordKind(src[start..i]) orelse Kind.ident;
            try toks.append(alloc, .{ .kind = kind, .line = line, .start = start, .end = i, .val = 0 });
            continue;
        }
        var kind: Kind = .invalid;
        var len: usize = 1;
        if (i + 1 < src.len) {
            if (twoCharKind(src[i .. i + 2])) |k| {
                kind = k;
                len = 2;
            }
        }
        if (len == 1) {
            kind = switch (c) {
                '+' => .plus,
                '-' => .minus,
                '*' => .star,
                '/' => .slash,
                '%' => .percent,
                '<' => .lt,
                '>' => .gt,
                '!' => .bang,
                '=' => .assign,
                '(' => .lparen,
                ')' => .rparen,
                '[' => .lbrack,
                ']' => .rbrack,
                '{' => .lbrace,
                '}' => .rbrace,
                ',' => .comma,
                ';' => .semi,
                else => .invalid,
            };
        }
        try toks.append(alloc, .{ .kind = kind, .line = line, .start = i, .end = i + len, .val = 0 });
        i += len;
    }
    const last_line: u32 = if (toks.items.len > 0) toks.items[toks.items.len - 1].line else 1;
    try toks.append(alloc, .{ .kind = .eof, .line = last_line, .start = src.len, .end = src.len, .val = 0 });
    return toks.toOwnedSlice(alloc);
}

const PErr = error{ Syntax, OutOfMemory };

const Parser = struct {
    alloc: std.mem.Allocator,
    toks: []const Tok,
    src: []const u8,
    pos: usize = 0,
    names: std.ArrayList([]const u8) = .empty,
    cur_mark: usize = 0,
    loop_depth: u32 = 0,
    fn_depth: u32 = 0,
    funcs: std.StringHashMap(FuncDef),
    err_line: u32 = 0,

    fn peek(self: *const Parser) Tok {
        return self.toks[self.pos];
    }

    fn peekKind(self: *const Parser) Kind {
        return self.toks[self.pos].kind;
    }

    fn advance(self: *Parser) void {
        if (self.pos + 1 < self.toks.len) self.pos += 1;
    }

    fn text(self: *const Parser, t: Tok) []const u8 {
        return self.src[t.start..t.end];
    }

    fn fail(self: *Parser, t: Tok) PErr {
        self.err_line = t.line;
        return error.Syntax;
    }

    fn expect(self: *Parser, k: Kind) PErr!Tok {
        const t = self.peek();
        if (t.kind != k) return self.fail(t);
        self.advance();
        return t;
    }

    fn hasName(self: *const Parser, name: []const u8) bool {
        for (self.names.items[self.cur_mark..]) |n| {
            if (std.mem.eql(u8, n, name)) return true;
        }
        return false;
    }

    fn newExpr(self: *Parser, e: Expr) PErr!*const Expr {
        const p = try self.alloc.create(Expr);
        p.* = e;
        return p;
    }

    fn parseProgram(self: *Parser) PErr![]const Stmt {
        var top: std.ArrayList(Stmt) = .empty;
        while (self.peekKind() != .eof) {
            if (self.peekKind() == .kw_fn) {
                try self.parseFuncDef();
            } else {
                const s = try self.parseStatement();
                try top.append(self.alloc, s);
            }
        }
        return top.toOwnedSlice(self.alloc);
    }

    fn parseFuncDef(self: *Parser) PErr!void {
        _ = try self.expect(.kw_fn);
        const nt = try self.expect(.ident);
        const name = self.text(nt);
        if (self.funcs.contains(name)) return self.fail(nt);
        _ = try self.expect(.lparen);
        const saved_mark = self.cur_mark;
        self.cur_mark = self.names.items.len;
        var params: std.ArrayList([]const u8) = .empty;
        if (self.peekKind() == .ident) {
            while (true) {
                const pt = try self.expect(.ident);
                const pn = self.text(pt);
                if (self.hasName(pn)) return self.fail(pt);
                try self.names.append(self.alloc, pn);
                try params.append(self.alloc, pn);
                if (self.peekKind() == .comma) {
                    self.advance();
                    continue;
                }
                break;
            }
        }
        _ = try self.expect(.rparen);
        _ = try self.expect(.lbrace);
        self.fn_depth = 1;
        self.loop_depth = 0;
        const body = try self.parseStmtsUntilRbrace();
        _ = try self.expect(.rbrace);
        self.fn_depth = 0;
        self.names.shrinkRetainingCapacity(self.cur_mark);
        self.cur_mark = saved_mark;
        try self.funcs.put(name, .{
            .name = name,
            .params = try params.toOwnedSlice(self.alloc),
            .body = body,
        });
    }

    fn parseStmtsUntilRbrace(self: *Parser) PErr![]const Stmt {
        var list: std.ArrayList(Stmt) = .empty;
        while (self.peekKind() != .rbrace) {
            const s = try self.parseStatement();
            try list.append(self.alloc, s);
        }
        return list.toOwnedSlice(self.alloc);
    }

    fn parseBlock(self: *Parser) PErr![]const Stmt {
        _ = try self.expect(.lbrace);
        const saved = self.cur_mark;
        self.cur_mark = self.names.items.len;
        const stmts = try self.parseStmtsUntilRbrace();
        self.names.shrinkRetainingCapacity(self.cur_mark);
        self.cur_mark = saved;
        _ = try self.expect(.rbrace);
        return stmts;
    }

    fn parseIf(self: *Parser) PErr!Stmt {
        const it = try self.expect(.kw_if);
        _ = try self.expect(.lparen);
        const c = try self.parseExpr();
        _ = try self.expect(.rparen);
        const then_b = try self.parseBlock();
        var else_b: ?[]const Stmt = null;
        if (self.peekKind() == .kw_else) {
            self.advance();
            if (self.peekKind() == .kw_if) {
                const s = try self.parseIf();
                const arr = try self.alloc.alloc(Stmt, 1);
                arr[0] = s;
                else_b = arr;
            } else {
                else_b = try self.parseBlock();
            }
        }
        return .{ .if_ = .{ .cond = c, .line = it.line, .then_b = then_b, .else_b = else_b } };
    }

    fn parseStatement(self: *Parser) PErr!Stmt {
        const t = self.peek();
        switch (t.kind) {
            .kw_let => {
                self.advance();
                const nt = try self.expect(.ident);
                const name = self.text(nt);
                if (self.hasName(name)) return self.fail(nt);
                try self.names.append(self.alloc, name);
                _ = try self.expect(.assign);
                const e = try self.parseExpr();
                _ = try self.expect(.semi);
                return .{ .let = .{ .name = name, .e = e, .line = nt.line } };
            },
            .kw_print => {
                self.advance();
                const e = try self.parseExpr();
                _ = try self.expect(.semi);
                return .{ .print = e };
            },
            .kw_if => return self.parseIf(),
            .kw_while => {
                self.advance();
                _ = try self.expect(.lparen);
                const c = try self.parseExpr();
                _ = try self.expect(.rparen);
                self.loop_depth += 1;
                const body = try self.parseBlock();
                self.loop_depth -= 1;
                return .{ .while_ = .{ .cond = c, .line = t.line, .body = body } };
            },
            .kw_break, .kw_continue => {
                if (self.loop_depth == 0) return self.fail(t);
                self.advance();
                _ = try self.expect(.semi);
                return if (t.kind == .kw_break) Stmt.break_ else Stmt.continue_;
            },
            .kw_return => {
                if (self.fn_depth == 0) return self.fail(t);
                self.advance();
                var e: ?*const Expr = null;
                if (self.peekKind() != .semi) e = try self.parseExpr();
                _ = try self.expect(.semi);
                return .{ .ret = e };
            },
            .lbrace => return .{ .block = try self.parseBlock() },
            else => return self.parseExprStmt(t.kind == .ident),
        }
    }

    fn parseExprStmt(self: *Parser, starts_ident: bool) PErr!Stmt {
        const e = try self.parseExpr();
        if (self.peekKind() != .assign) {
            _ = try self.expect(.semi);
            return .{ .expr = e };
        }
        const at = self.peek();
        if (!starts_ident) return self.fail(at);
        var idxs: std.ArrayList(Idx) = .empty;
        var cur: *const Expr = e;
        var vname: []const u8 = "";
        var vline: u32 = 0;
        loop: while (true) {
            switch (cur.*) {
                .index => |ix| {
                    try idxs.append(self.alloc, .{ .e = ix.idx, .line = ix.line });
                    cur = ix.base;
                },
                .var_ => |v| {
                    vname = v.name;
                    vline = v.line;
                    break :loop;
                },
                else => return self.fail(at),
            }
        }
        std.mem.reverse(Idx, idxs.items);
        self.advance();
        const rhs = try self.parseExpr();
        _ = try self.expect(.semi);
        return .{ .assign = .{
            .name = vname,
            .name_line = vline,
            .idx = try idxs.toOwnedSlice(self.alloc),
            .e = rhs,
        } };
    }

    fn parseExpr(self: *Parser) PErr!*const Expr {
        return self.parseOr();
    }

    fn parseOr(self: *Parser) PErr!*const Expr {
        var l = try self.parseAnd();
        while (self.peekKind() == .oror) {
            const t = self.peek();
            self.advance();
            const r = try self.parseAnd();
            l = try self.newExpr(.{ .bin = .{ .op = .or_, .l = l, .r = r, .line = t.line } });
        }
        return l;
    }

    fn parseAnd(self: *Parser) PErr!*const Expr {
        var l = try self.parseEquality();
        while (self.peekKind() == .andand) {
            const t = self.peek();
            self.advance();
            const r = try self.parseEquality();
            l = try self.newExpr(.{ .bin = .{ .op = .and_, .l = l, .r = r, .line = t.line } });
        }
        return l;
    }

    fn parseEquality(self: *Parser) PErr!*const Expr {
        const l = try self.parseRelation();
        const t = self.peek();
        const op: BinOp = switch (t.kind) {
            .eq => .eq,
            .ne => .ne,
            else => return l,
        };
        self.advance();
        const r = try self.parseRelation();
        return self.newExpr(.{ .bin = .{ .op = op, .l = l, .r = r, .line = t.line } });
    }

    fn parseRelation(self: *Parser) PErr!*const Expr {
        const l = try self.parseSum();
        const t = self.peek();
        const op: BinOp = switch (t.kind) {
            .lt => .lt,
            .le => .le,
            .gt => .gt,
            .ge => .ge,
            else => return l,
        };
        self.advance();
        const r = try self.parseSum();
        return self.newExpr(.{ .bin = .{ .op = op, .l = l, .r = r, .line = t.line } });
    }

    fn parseSum(self: *Parser) PErr!*const Expr {
        var l = try self.parseProduct();
        while (true) {
            const t = self.peek();
            const op: BinOp = switch (t.kind) {
                .plus => .add,
                .minus => .sub,
                else => break,
            };
            self.advance();
            const r = try self.parseProduct();
            l = try self.newExpr(.{ .bin = .{ .op = op, .l = l, .r = r, .line = t.line } });
        }
        return l;
    }

    fn parseProduct(self: *Parser) PErr!*const Expr {
        var l = try self.parseUnary();
        while (true) {
            const t = self.peek();
            const op: BinOp = switch (t.kind) {
                .star => .mul,
                .slash => .div,
                .percent => .mod,
                else => break,
            };
            self.advance();
            const r = try self.parseUnary();
            l = try self.newExpr(.{ .bin = .{ .op = op, .l = l, .r = r, .line = t.line } });
        }
        return l;
    }

    fn parseUnary(self: *Parser) PErr!*const Expr {
        const t = self.peek();
        if (t.kind == .minus) {
            self.advance();
            const e = try self.parseUnary();
            return self.newExpr(.{ .neg = .{ .e = e, .line = t.line } });
        }
        if (t.kind == .bang) {
            self.advance();
            const e = try self.parseUnary();
            return self.newExpr(.{ .not = .{ .e = e, .line = t.line } });
        }
        return self.parsePostfix();
    }

    fn parsePostfix(self: *Parser) PErr!*const Expr {
        var e = try self.parsePrimary();
        while (self.peekKind() == .lbrack) {
            const t = self.peek();
            self.advance();
            const idx = try self.parseExpr();
            _ = try self.expect(.rbrack);
            e = try self.newExpr(.{ .index = .{ .base = e, .idx = idx, .line = t.line } });
        }
        return e;
    }

    fn parseList(self: *Parser, close: Kind) PErr![]const *const Expr {
        var list: std.ArrayList(*const Expr) = .empty;
        if (self.peekKind() != close) {
            while (true) {
                const e = try self.parseExpr();
                try list.append(self.alloc, e);
                if (self.peekKind() == .comma) {
                    self.advance();
                    continue;
                }
                break;
            }
        }
        _ = try self.expect(close);
        return list.toOwnedSlice(self.alloc);
    }

    fn parsePrimary(self: *Parser) PErr!*const Expr {
        const t = self.peek();
        switch (t.kind) {
            .int => {
                self.advance();
                return self.newExpr(.{ .int = t.val });
            },
            .ident => {
                self.advance();
                const name = self.text(t);
                if (self.peekKind() == .lparen) {
                    self.advance();
                    const args = try self.parseList(.rparen);
                    return self.newExpr(.{ .call = .{ .name = name, .args = args, .line = t.line } });
                }
                return self.newExpr(.{ .var_ = .{ .name = name, .line = t.line } });
            },
            .kw_array, .kw_len => {
                self.advance();
                _ = try self.expect(.lparen);
                const e = try self.parseExpr();
                _ = try self.expect(.rparen);
                const u = UnE{ .e = e, .line = t.line };
                if (t.kind == .kw_array) return self.newExpr(.{ .array_new = u });
                return self.newExpr(.{ .len = u });
            },
            .lparen => {
                self.advance();
                const e = try self.parseExpr();
                _ = try self.expect(.rparen);
                return e;
            },
            .lbrack => {
                self.advance();
                const items = try self.parseList(.rbrack);
                return self.newExpr(.{ .array_lit = .{ .items = items, .line = t.line } });
            },
            else => return self.fail(t),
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

const Err = error{ Runtime, OutOfMemory };

fn boolInt(b: bool) Value {
    return .{ .int = if (b) 1 else 0 };
}

const Interp = struct {
    alloc: std.mem.Allocator,
    funcs: std.StringHashMap(FuncDef),
    vars: std.ArrayList(Binding) = .empty,
    base: usize = 0,
    depth: u32 = 0,
    argstack: std.ArrayList(Value) = .empty,
    out: std.ArrayList(u8) = .empty,
    err_line: u32 = 0,
    err_kind: []const u8 = "",

    fn rtErr(self: *Interp, line: u32, kind: []const u8) Err {
        self.err_line = line;
        self.err_kind = kind;
        return error.Runtime;
    }

    fn intOf(self: *Interp, v: Value, line: u32) Err!i64 {
        return switch (v) {
            .int => |i| i,
            .arr => self.rtErr(line, "type error"),
        };
    }

    fn arrOf(self: *Interp, v: Value, line: u32) Err!*Array {
        return switch (v) {
            .arr => |a| a,
            .int => self.rtErr(line, "type error"),
        };
    }

    fn fit(self: *Interp, v: i128, line: u32) Err!Value {
        if (v < std.math.minInt(i64) or v > std.math.maxInt(i64)) return self.rtErr(line, "overflow");
        return .{ .int = @intCast(v) };
    }

    fn lookup(self: *Interp, name: []const u8, line: u32) Err!usize {
        var i = self.vars.items.len;
        while (i > self.base) {
            i -= 1;
            if (std.mem.eql(u8, self.vars.items[i].name, name)) return i;
        }
        return self.rtErr(line, "undefined variable");
    }

    fn indexGet(self: *Interp, b: Value, iv: Value, line: u32) Err!Value {
        const arr = try self.arrOf(b, line);
        const i = try self.intOf(iv, line);
        const n: i64 = @intCast(arr.items.len);
        if (i < 0 or i >= n) return self.rtErr(line, "index out of range");
        return arr.items[@intCast(i)];
    }

    fn binop(self: *Interp, op: BinOp, l: Value, r: Value, line: u32) Err!Value {
        if (op == .eq or op == .ne) {
            const same: bool = switch (l) {
                .int => |a| switch (r) {
                    .int => |b| a == b,
                    .arr => return self.rtErr(line, "type error"),
                },
                .arr => |a| switch (r) {
                    .arr => |b| a == b,
                    .int => return self.rtErr(line, "type error"),
                },
            };
            return boolInt(if (op == .eq) same else !same);
        }
        const a = try self.intOf(l, line);
        const b = try self.intOf(r, line);
        switch (op) {
            .add => return self.fit(@as(i128, a) + @as(i128, b), line),
            .sub => return self.fit(@as(i128, a) - @as(i128, b), line),
            .mul => return self.fit(@as(i128, a) * @as(i128, b), line),
            .div => {
                if (b == 0) return self.rtErr(line, "division by zero");
                if (a == std.math.minInt(i64) and b == -1) return self.rtErr(line, "overflow");
                return .{ .int = @divTrunc(a, b) };
            },
            .mod => {
                if (b == 0) return self.rtErr(line, "division by zero");
                if (b == -1) return .{ .int = 0 };
                return .{ .int = @rem(a, b) };
            },
            .lt => return boolInt(a < b),
            .le => return boolInt(a <= b),
            .gt => return boolInt(a > b),
            .ge => return boolInt(a >= b),
            else => unreachable,
        }
    }

    fn eval(self: *Interp, e: *const Expr) Err!Value {
        switch (e.*) {
            .int => |v| return .{ .int = v },
            .var_ => |x| {
                const i = try self.lookup(x.name, x.line);
                return self.vars.items[i].val;
            },
            .index => |x| {
                const b = try self.eval(x.base);
                const iv = try self.eval(x.idx);
                return self.indexGet(b, iv, x.line);
            },
            .call => |x| return self.callFn(x.name, x.args, x.line),
            .array_lit => |x| {
                const items = try self.alloc.alloc(Value, x.items.len);
                for (x.items, 0..) |it, i| {
                    items[i] = try self.eval(it);
                }
                const a = try self.alloc.create(Array);
                a.* = .{ .items = items };
                return .{ .arr = a };
            },
            .array_new => |x| {
                const v = try self.eval(x.e);
                const n = try self.intOf(v, x.line);
                if (n < 0) return self.rtErr(x.line, "negative size");
                const items = self.alloc.alloc(Value, @intCast(n)) catch return self.rtErr(x.line, "overflow");
                for (items) |*it| it.* = .{ .int = 0 };
                const a = try self.alloc.create(Array);
                a.* = .{ .items = items };
                return .{ .arr = a };
            },
            .len => |x| {
                const v = try self.eval(x.e);
                const a = try self.arrOf(v, x.line);
                return .{ .int = @intCast(a.items.len) };
            },
            .neg => |x| {
                const v = try self.eval(x.e);
                const a = try self.intOf(v, x.line);
                if (a == std.math.minInt(i64)) return self.rtErr(x.line, "overflow");
                return .{ .int = -a };
            },
            .not => |x| {
                const v = try self.eval(x.e);
                const a = try self.intOf(v, x.line);
                return boolInt(a == 0);
            },
            .bin => |x| {
                if (x.op == .and_) {
                    const lv = try self.eval(x.l);
                    const l = try self.intOf(lv, x.line);
                    if (l == 0) return .{ .int = 0 };
                    const rv = try self.eval(x.r);
                    const r = try self.intOf(rv, x.line);
                    return boolInt(r != 0);
                }
                if (x.op == .or_) {
                    const lv = try self.eval(x.l);
                    const l = try self.intOf(lv, x.line);
                    if (l != 0) return .{ .int = 1 };
                    const rv = try self.eval(x.r);
                    const r = try self.intOf(rv, x.line);
                    return boolInt(r != 0);
                }
                const l = try self.eval(x.l);
                const r = try self.eval(x.r);
                return self.binop(x.op, l, r, x.line);
            },
        }
    }

    fn callFn(self: *Interp, name: []const u8, args: []const *const Expr, line: u32) Err!Value {
        const fd = self.funcs.get(name) orelse return self.rtErr(line, "undefined function");
        if (args.len != fd.params.len) return self.rtErr(line, "wrong argument count");
        const start = self.argstack.items.len;
        for (args) |a| {
            const v = try self.eval(a);
            try self.argstack.append(self.alloc, v);
        }
        if (self.depth >= 1000) return self.rtErr(line, "stack overflow");
        const saved_base = self.base;
        const new_base = self.vars.items.len;
        self.base = new_base;
        for (fd.params, 0..) |p, i| {
            try self.vars.append(self.alloc, .{ .name = p, .val = self.argstack.items[start + i] });
        }
        self.argstack.shrinkRetainingCapacity(start);
        self.depth += 1;
        const f = try self.execStmts(fd.body);
        self.depth -= 1;
        self.vars.shrinkRetainingCapacity(new_base);
        self.base = saved_base;
        return switch (f) {
            .ret => |v| v,
            else => .{ .int = 0 },
        };
    }

    fn execStmts(self: *Interp, stmts: []const Stmt) Err!Flow {
        for (stmts) |s| {
            const f = try self.exec(s);
            switch (f) {
                .normal => {},
                else => return f,
            }
        }
        return .normal;
    }

    fn execBlock(self: *Interp, stmts: []const Stmt) Err!Flow {
        const mark = self.vars.items.len;
        const f = try self.execStmts(stmts);
        self.vars.shrinkRetainingCapacity(mark);
        return f;
    }

    fn doAssign(self: *Interp, x: AssignS) Err!void {
        const vi = try self.lookup(x.name, x.name_line);
        if (x.idx.len == 0) {
            const v = try self.eval(x.e);
            self.vars.items[vi].val = v;
            return;
        }
        var cur = self.vars.items[vi].val;
        const n = x.idx.len;
        for (x.idx[0 .. n - 1]) |ix| {
            const iv = try self.eval(ix.e);
            cur = try self.indexGet(cur, iv, ix.line);
        }
        const last = x.idx[n - 1];
        const kv = try self.eval(last.e);
        const v = try self.eval(x.e);
        const arr = try self.arrOf(cur, last.line);
        const k = try self.intOf(kv, last.line);
        const n64: i64 = @intCast(arr.items.len);
        if (k < 0 or k >= n64) return self.rtErr(last.line, "index out of range");
        arr.items[@intCast(k)] = v;
    }

    fn printVal(self: *Interp, v: Value, stk: *std.ArrayList(*Array)) Err!void {
        switch (v) {
            .int => |x| {
                var buf: [32]u8 = undefined;
                const s = std.fmt.bufPrint(&buf, "{d}", .{x}) catch unreachable;
                try self.out.appendSlice(self.alloc, s);
            },
            .arr => |a| {
                for (stk.items) |p| {
                    if (p == a) {
                        try self.out.appendSlice(self.alloc, "[...]");
                        return;
                    }
                }
                try self.out.append(self.alloc, '[');
                try stk.append(self.alloc, a);
                for (a.items, 0..) |item, i| {
                    if (i > 0) try self.out.appendSlice(self.alloc, ", ");
                    try self.printVal(item, stk);
                }
                _ = stk.pop();
                try self.out.append(self.alloc, ']');
            },
        }
    }

    fn exec(self: *Interp, s: Stmt) Err!Flow {
        switch (s) {
            .let => |x| {
                const v = try self.eval(x.e);
                try self.vars.append(self.alloc, .{ .name = x.name, .val = v });
                return .normal;
            },
            .assign => |x| {
                try self.doAssign(x);
                return .normal;
            },
            .expr => |e| {
                _ = try self.eval(e);
                return .normal;
            },
            .print => |e| {
                const v = try self.eval(e);
                var stk: std.ArrayList(*Array) = .empty;
                try self.printVal(v, &stk);
                try self.out.append(self.alloc, '\n');
                return .normal;
            },
            .if_ => |x| {
                const cv = try self.eval(x.cond);
                const c = try self.intOf(cv, x.line);
                if (c != 0) return self.execBlock(x.then_b);
                if (x.else_b) |eb| return self.execBlock(eb);
                return .normal;
            },
            .while_ => |x| {
                while (true) {
                    const cv = try self.eval(x.cond);
                    const c = try self.intOf(cv, x.line);
                    if (c == 0) break;
                    const f = try self.execBlock(x.body);
                    switch (f) {
                        .brk => break,
                        .ret => return f,
                        .cont, .normal => {},
                    }
                }
                return .normal;
            },
            .break_ => return .brk,
            .continue_ => return .cont,
            .ret => |e| {
                if (e) |ee| {
                    const v = try self.eval(ee);
                    return .{ .ret = v };
                }
                return .{ .ret = .{ .int = 0 } };
            },
            .block => |b| return self.execBlock(b),
        }
    }
};

fn readAll(alloc: std.mem.Allocator) ![]u8 {
    var list: std.ArrayList(u8) = .empty;
    const stdin = std.fs.File.stdin();
    var buf: [65536]u8 = undefined;
    while (true) {
        const n = try stdin.read(&buf);
        if (n == 0) break;
        try list.appendSlice(alloc, buf[0..n]);
    }
    return list.items;
}

pub fn main() !void {
    var arena = std.heap.ArenaAllocator.init(std.heap.page_allocator);
    defer arena.deinit();
    const alloc = arena.allocator();
    const stdout = std.fs.File.stdout();

    const src = try readAll(alloc);
    const toks = try lex(alloc, src);
    var p = Parser{
        .alloc = alloc,
        .toks = toks,
        .src = src,
        .funcs = std.StringHashMap(FuncDef).init(alloc),
    };
    const top = p.parseProgram() catch |err| switch (err) {
        error.Syntax => {
            var buf: [64]u8 = undefined;
            const s = try std.fmt.bufPrint(&buf, "SYNTAX ERROR line {d}\n", .{p.err_line});
            try stdout.writeAll(s);
            return;
        },
        error.OutOfMemory => return err,
    };

    var it = Interp{ .alloc = alloc, .funcs = p.funcs };
    const res = it.execStmts(top);
    try stdout.writeAll(it.out.items);
    if (res) |_| {} else |err| switch (err) {
        error.Runtime => {
            var buf: [256]u8 = undefined;
            const s = try std.fmt.bufPrint(&buf, "RUNTIME ERROR line {d}: {s}\n", .{ it.err_line, it.err_kind });
            try stdout.writeAll(s);
        },
        error.OutOfMemory => return err,
    }
}
```