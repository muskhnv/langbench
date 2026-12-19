```zig
const std = @import("std");
const Allocator = std.mem.Allocator;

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

const Tok = struct {
    kind: TK,
    line: u32,
    start: usize,
    end: usize,
    val: i64,
};

const BinOp = enum { add, sub, mul, div, mod, eq, ne, lt, le, gt, ge, and_, or_ };

const ExprKind = union(enum) {
    int: i64,
    ident: []const u8,
    bin: struct { op: BinOp, l: *Expr, r: *Expr },
    neg: *Expr,
    lnot: *Expr,
    index: struct { a: *Expr, i: *Expr },
    call: struct { name: []const u8, args: []*Expr },
    arr_lit: []*Expr,
    arr_new: *Expr,
    len: *Expr,
};

const Expr = struct { line: u32, kind: ExprKind };

const AssignData = struct {
    name: []const u8,
    name_line: u32,
    idx: []*Expr,
    idx_lines: []u32,
    e: *Expr,
};

const StmtKind = union(enum) {
    let: struct { name: []const u8, e: *Expr },
    assign: AssignData,
    expr: *Expr,
    print: *Expr,
    if_: struct { cond: *Expr, then_b: []*Stmt, else_b: ?[]*Stmt },
    while_: struct { cond: *Expr, body: []*Stmt },
    brk,
    cont,
    ret: ?*Expr,
    block: []*Stmt,
};

const Stmt = struct { line: u32, kind: StmtKind };

const FuncDef = struct {
    name: []const u8,
    params: [][]const u8,
    body: []*Stmt,
};

const PErr = error{ Syntax, OutOfMemory };
const RErr = error{ Runtime, OutOfMemory };

var syntax_line: u32 = 0;

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') or c == '_';
}

fn keywordKind(text: []const u8) ?TK {
    const kws = [_]struct { []const u8, TK }{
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
    for (kws) |kw| {
        if (std.mem.eql(u8, text, kw[0])) return kw[1];
    }
    return null;
}

fn twoCharKind(a: u8, b: u8) ?TK {
    if (a == '=' and b == '=') return .eq;
    if (a == '!' and b == '=') return .ne;
    if (a == '<' and b == '=') return .le;
    if (a == '>' and b == '=') return .ge;
    if (a == '&' and b == '&') return .andand;
    if (a == '|' and b == '|') return .oror;
    return null;
}

fn oneCharKind(c: u8) TK {
    return switch (c) {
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

fn lexSource(alloc: Allocator, src: []const u8) Allocator.Error![]Tok {
    var toks: std.ArrayList(Tok) = .empty;
    var i: usize = 0;
    var line: u32 = 1;
    const maxv: i64 = std.math.maxInt(i64);
    while (true) {
        while (i < src.len) {
            const c = src[i];
            if (c == '\n') {
                line += 1;
                i += 1;
            } else if (c == ' ' or c == '\t' or c == '\r') {
                i += 1;
            } else if (c == '#') {
                while (i < src.len and src[i] != '\n') i += 1;
            } else break;
        }
        if (i >= src.len) break;
        const start = i;
        const c = src[i];
        var kind: TK = .invalid;
        var val: i64 = 0;
        var end: usize = i + 1;
        if (isDigit(c)) {
            var j = i;
            var v: i64 = 0;
            var ok = true;
            while (j < src.len and isDigit(src[j])) : (j += 1) {
                const d: i64 = src[j] - '0';
                if (ok) {
                    if (v > @divFloor(maxv - d, 10)) {
                        ok = false;
                    } else {
                        v = v * 10 + d;
                    }
                }
            }
            end = j;
            if (ok) {
                kind = .int;
                val = v;
            }
        } else if (isAlpha(c)) {
            var j = i + 1;
            while (j < src.len and (isAlpha(src[j]) or isDigit(src[j]))) : (j += 1) {}
            end = j;
            kind = keywordKind(src[i..j]) orelse .ident;
        } else {
            const two: ?TK = if (i + 1 < src.len) twoCharKind(c, src[i + 1]) else null;
            if (two) |tk| {
                kind = tk;
                end = i + 2;
            } else {
                kind = oneCharKind(c);
                end = i + 1;
            }
        }
        try toks.append(alloc, .{ .kind = kind, .line = line, .start = start, .end = end, .val = val });
        i = end;
    }
    const last_line: u32 = if (toks.items.len > 0) toks.items[toks.items.len - 1].line else 1;
    try toks.append(alloc, .{ .kind = .eof, .line = last_line, .start = src.len, .end = src.len, .val = 0 });
    return toks.toOwnedSlice(alloc);
}

const Parser = struct {
    alloc: Allocator,
    src: []const u8,
    toks: []const Tok,
    pos: usize = 0,
    loop_depth: u32 = 0,
    in_func: bool = false,
    fn_names: std.ArrayList([]const u8) = .empty,
    funcs: std.ArrayList(FuncDef) = .empty,

    fn cur(self: *Parser) Tok {
        return self.toks[self.pos];
    }

    fn adv(self: *Parser) void {
        if (self.pos + 1 < self.toks.len) self.pos += 1;
    }

    fn fail(self: *Parser) error{Syntax} {
        syntax_line = self.toks[self.pos].line;
        return error.Syntax;
    }

    fn expect(self: *Parser, k: TK) PErr!Tok {
        const t = self.cur();
        if (t.kind != k) return self.fail();
        self.adv();
        return t;
    }

    fn mkExpr(self: *Parser, line: u32, kind: ExprKind) PErr!*Expr {
        const e = try self.alloc.create(Expr);
        e.* = .{ .line = line, .kind = kind };
        return e;
    }

    fn mkStmt(self: *Parser, line: u32, kind: StmtKind) PErr!*Stmt {
        const s = try self.alloc.create(Stmt);
        s.* = .{ .line = line, .kind = kind };
        return s;
    }

    fn parseExpr(self: *Parser) PErr!*Expr {
        var l = try self.parseAnd();
        while (self.cur().kind == .oror) {
            const t = self.cur();
            self.adv();
            const r = try self.parseAnd();
            l = try self.mkExpr(t.line, .{ .bin = .{ .op = .or_, .l = l, .r = r } });
        }
        return l;
    }

    fn parseAnd(self: *Parser) PErr!*Expr {
        var l = try self.parseEquality();
        while (self.cur().kind == .andand) {
            const t = self.cur();
            self.adv();
            const r = try self.parseEquality();
            l = try self.mkExpr(t.line, .{ .bin = .{ .op = .and_, .l = l, .r = r } });
        }
        return l;
    }

    fn parseEquality(self: *Parser) PErr!*Expr {
        const l = try self.parseRelation();
        const t = self.cur();
        const op: ?BinOp = switch (t.kind) {
            .eq => .eq,
            .ne => .ne,
            else => null,
        };
        if (op) |o| {
            self.adv();
            const r = try self.parseRelation();
            return self.mkExpr(t.line, .{ .bin = .{ .op = o, .l = l, .r = r } });
        }
        return l;
    }

    fn parseRelation(self: *Parser) PErr!*Expr {
        const l = try self.parseSum();
        const t = self.cur();
        const op: ?BinOp = switch (t.kind) {
            .lt => .lt,
            .le => .le,
            .gt => .gt,
            .ge => .ge,
            else => null,
        };
        if (op) |o| {
            self.adv();
            const r = try self.parseSum();
            return self.mkExpr(t.line, .{ .bin = .{ .op = o, .l = l, .r = r } });
        }
        return l;
    }

    fn parseSum(self: *Parser) PErr!*Expr {
        var l = try self.parseProduct();
        while (true) {
            const t = self.cur();
            const op: BinOp = switch (t.kind) {
                .plus => .add,
                .minus => .sub,
                else => break,
            };
            self.adv();
            const r = try self.parseProduct();
            l = try self.mkExpr(t.line, .{ .bin = .{ .op = op, .l = l, .r = r } });
        }
        return l;
    }

    fn parseProduct(self: *Parser) PErr!*Expr {
        var l = try self.parseUnary();
        while (true) {
            const t = self.cur();
            const op: BinOp = switch (t.kind) {
                .star => .mul,
                .slash => .div,
                .percent => .mod,
                else => break,
            };
            self.adv();
            const r = try self.parseUnary();
            l = try self.mkExpr(t.line, .{ .bin = .{ .op = op, .l = l, .r = r } });
        }
        return l;
    }

    fn parseUnary(self: *Parser) PErr!*Expr {
        const t = self.cur();
        if (t.kind == .minus) {
            self.adv();
            const e = try self.parseUnary();
            return self.mkExpr(t.line, .{ .neg = e });
        }
        if (t.kind == .bang) {
            self.adv();
            const e = try self.parseUnary();
            return self.mkExpr(t.line, .{ .lnot = e });
        }
        return self.parsePostfix();
    }

    fn parsePostfix(self: *Parser) PErr!*Expr {
        var e = try self.parsePrimary();
        while (self.cur().kind == .lbrack) {
            const t = self.cur();
            self.adv();
            const ix = try self.parseExpr();
            _ = try self.expect(.rbrack);
            e = try self.mkExpr(t.line, .{ .index = .{ .a = e, .i = ix } });
        }
        return e;
    }

    fn parseArgs(self: *Parser, close: TK) PErr![]*Expr {
        var list: std.ArrayList(*Expr) = .empty;
        if (self.cur().kind == close) {
            self.adv();
            return list.toOwnedSlice(self.alloc);
        }
        while (true) {
            const e = try self.parseExpr();
            try list.append(self.alloc, e);
            if (self.cur().kind == .comma) {
                self.adv();
                continue;
            }
            _ = try self.expect(close);
            break;
        }
        return list.toOwnedSlice(self.alloc);
    }

    fn parsePrimary(self: *Parser) PErr!*Expr {
        const t = self.cur();
        switch (t.kind) {
            .int => {
                self.adv();
                return self.mkExpr(t.line, .{ .int = t.val });
            },
            .ident => {
                self.adv();
                const name = self.src[t.start..t.end];
                if (self.cur().kind == .lparen) {
                    self.adv();
                    const args = try self.parseArgs(.rparen);
                    return self.mkExpr(t.line, .{ .call = .{ .name = name, .args = args } });
                }
                return self.mkExpr(t.line, .{ .ident = name });
            },
            .kw_array, .kw_len => {
                self.adv();
                _ = try self.expect(.lparen);
                const e = try self.parseExpr();
                _ = try self.expect(.rparen);
                if (t.kind == .kw_array) return self.mkExpr(t.line, .{ .arr_new = e });
                return self.mkExpr(t.line, .{ .len = e });
            },
            .lparen => {
                self.adv();
                const e = try self.parseExpr();
                _ = try self.expect(.rparen);
                return e;
            },
            .lbrack => {
                self.adv();
                const args = try self.parseArgs(.rbrack);
                return self.mkExpr(t.line, .{ .arr_lit = args });
            },
            else => return self.fail(),
        }
    }

    fn isAssignStart(self: *Parser) bool {
        var j = self.pos + 1;
        while (self.toks[j].kind == .lbrack) {
            var depth: u32 = 0;
            var k = j;
            while (true) {
                const kk = self.toks[k].kind;
                if (kk == .eof) return false;
                if (kk == .lbrack) depth += 1;
                if (kk == .rbrack) {
                    depth -= 1;
                    if (depth == 0) break;
                }
                k += 1;
            }
            j = k + 1;
        }
        return self.toks[j].kind == .assign;
    }

    fn parseAssign(self: *Parser) PErr!*Stmt {
        const nt = self.cur();
        self.adv();
        const name = self.src[nt.start..nt.end];
        var idx: std.ArrayList(*Expr) = .empty;
        var lines: std.ArrayList(u32) = .empty;
        while (self.cur().kind == .lbrack) {
            const lb = self.cur();
            self.adv();
            const ie = try self.parseExpr();
            _ = try self.expect(.rbrack);
            try idx.append(self.alloc, ie);
            try lines.append(self.alloc, lb.line);
        }
        _ = try self.expect(.assign);
        const rhs = try self.parseExpr();
        _ = try self.expect(.semi);
        const idx_s = try idx.toOwnedSlice(self.alloc);
        const lines_s = try lines.toOwnedSlice(self.alloc);
        return self.mkStmt(nt.line, .{ .assign = .{
            .name = name,
            .name_line = nt.line,
            .idx = idx_s,
            .idx_lines = lines_s,
            .e = rhs,
        } });
    }

    fn parseBody(self: *Parser, names: *std.ArrayList([]const u8)) PErr![]*Stmt {
        _ = try self.expect(.lbrace);
        var list: std.ArrayList(*Stmt) = .empty;
        while (self.cur().kind != .rbrace) {
            const s = try self.parseStmt(names);
            try list.append(self.alloc, s);
        }
        self.adv();
        return list.toOwnedSlice(self.alloc);
    }

    fn parseBlock(self: *Parser) PErr![]*Stmt {
        var names: std.ArrayList([]const u8) = .empty;
        return self.parseBody(&names);
    }

    fn parseIf(self: *Parser) PErr!*Stmt {
        const t = self.cur();
        self.adv();
        _ = try self.expect(.lparen);
        const c = try self.parseExpr();
        _ = try self.expect(.rparen);
        const then_b = try self.parseBlock();
        var else_b: ?[]*Stmt = null;
        if (self.cur().kind == .kw_else) {
            self.adv();
            if (self.cur().kind == .kw_if) {
                const st = try self.parseIf();
                const lst = try self.alloc.alloc(*Stmt, 1);
                lst[0] = st;
                else_b = lst;
            } else {
                else_b = try self.parseBlock();
            }
        }
        return self.mkStmt(t.line, .{ .if_ = .{ .cond = c, .then_b = then_b, .else_b = else_b } });
    }

    fn parseStmt(self: *Parser, names: *std.ArrayList([]const u8)) PErr!*Stmt {
        const t = self.cur();
        switch (t.kind) {
            .kw_let => {
                self.adv();
                const nt = try self.expect(.ident);
                const name = self.src[nt.start..nt.end];
                for (names.items) |n| {
                    if (std.mem.eql(u8, n, name)) {
                        syntax_line = nt.line;
                        return error.Syntax;
                    }
                }
                try names.append(self.alloc, name);
                _ = try self.expect(.assign);
                const e = try self.parseExpr();
                _ = try self.expect(.semi);
                return self.mkStmt(t.line, .{ .let = .{ .name = name, .e = e } });
            },
            .kw_print => {
                self.adv();
                const e = try self.parseExpr();
                _ = try self.expect(.semi);
                return self.mkStmt(t.line, .{ .print = e });
            },
            .kw_if => return self.parseIf(),
            .kw_while => {
                self.adv();
                _ = try self.expect(.lparen);
                const c = try self.parseExpr();
                _ = try self.expect(.rparen);
                self.loop_depth += 1;
                const body = try self.parseBlock();
                self.loop_depth -= 1;
                return self.mkStmt(t.line, .{ .while_ = .{ .cond = c, .body = body } });
            },
            .kw_break => {
                if (self.loop_depth == 0) return self.fail();
                self.adv();
                _ = try self.expect(.semi);
                return self.mkStmt(t.line, .brk);
            },
            .kw_continue => {
                if (self.loop_depth == 0) return self.fail();
                self.adv();
                _ = try self.expect(.semi);
                return self.mkStmt(t.line, .cont);
            },
            .kw_return => {
                if (!self.in_func) return self.fail();
                self.adv();
                var re: ?*Expr = null;
                if (self.cur().kind != .semi) re = try self.parseExpr();
                _ = try self.expect(.semi);
                return self.mkStmt(t.line, .{ .ret = re });
            },
            .lbrace => {
                const b = try self.parseBlock();
                return self.mkStmt(t.line, .{ .block = b });
            },
            .ident => {
                if (self.isAssignStart()) return self.parseAssign();
            },
            else => {},
        }
        const e = try self.parseExpr();
        _ = try self.expect(.semi);
        return self.mkStmt(t.line, .{ .expr = e });
    }

    fn parseFuncDef(self: *Parser) PErr!void {
        self.adv();
        const nt = try self.expect(.ident);
        const name = self.src[nt.start..nt.end];
        for (self.fn_names.items) |n| {
            if (std.mem.eql(u8, n, name)) {
                syntax_line = nt.line;
                return error.Syntax;
            }
        }
        try self.fn_names.append(self.alloc, name);
        _ = try self.expect(.lparen);
        var params: std.ArrayList([]const u8) = .empty;
        if (self.cur().kind == .rparen) {
            self.adv();
        } else {
            while (true) {
                const pt = try self.expect(.ident);
                const pn = self.src[pt.start..pt.end];
                for (params.items) |n| {
                    if (std.mem.eql(u8, n, pn)) {
                        syntax_line = pt.line;
                        return error.Syntax;
                    }
                }
                try params.append(self.alloc, pn);
                if (self.cur().kind == .comma) {
                    self.adv();
                    continue;
                }
                _ = try self.expect(.rparen);
                break;
            }
        }
        self.in_func = true;
        self.loop_depth = 0;
        var names: std.ArrayList([]const u8) = .empty;
        try names.appendSlice(self.alloc, params.items);
        const body = try self.parseBody(&names);
        self.in_func = false;
        const params_s = try params.toOwnedSlice(self.alloc);
        try self.funcs.append(self.alloc, .{ .name = name, .params = params_s, .body = body });
    }

    fn parseProgram(self: *Parser) PErr![]*Stmt {
        var names: std.ArrayList([]const u8) = .empty;
        var list: std.ArrayList(*Stmt) = .empty;
        while (self.cur().kind != .eof) {
            if (self.cur().kind == .kw_fn) {
                try self.parseFuncDef();
            } else {
                const s = try self.parseStmt(&names);
                try list.append(self.alloc, s);
            }
        }
        return list.toOwnedSlice(self.alloc);
    }
};

// ---------------- Runtime ----------------

const Arr = struct { items: []Value };
const Value = union(enum) { int: i64, arr: *Arr };
const Var = struct { name: []const u8, val: Value };
const Flow = union(enum) { normal, brk, cont, ret: Value };

var g_alloc: Allocator = undefined;
var out_buf: std.ArrayList(u8) = .empty;
var vars: std.ArrayList(Var) = .empty;
var print_stack: std.ArrayList(*Arr) = .empty;
var frame_base: usize = 0;
var call_depth: u32 = 0;
var g_funcs: []const FuncDef = &.{};
var rt_line: u32 = 0;
var rt_kind: []const u8 = "";

fn rtFail(line: u32, kind: []const u8) RErr {
    rt_line = line;
    rt_kind = kind;
    return error.Runtime;
}

fn intOf(v: Value, line: u32) RErr!i64 {
    return switch (v) {
        .int => |x| x,
        .arr => return rtFail(line, "type error"),
    };
}

fn arrOf(v: Value, line: u32) RErr!*Arr {
    return switch (v) {
        .arr => |p| p,
        .int => return rtFail(line, "type error"),
    };
}

fn findVar(name: []const u8) ?usize {
    var k = vars.items.len;
    while (k > frame_base) {
        k -= 1;
        if (std.mem.eql(u8, vars.items[k].name, name)) return k;
    }
    return null;
}

fn findFunc(name: []const u8) ?*const FuncDef {
    for (g_funcs) |*f| {
        if (std.mem.eql(u8, f.name, name)) return f;
    }
    return null;
}

fn indexGet(cv: Value, iv: Value, line: u32) RErr!Value {
    const arr = try arrOf(cv, line);
    const k = try intOf(iv, line);
    const n: i64 = @intCast(arr.items.len);
    if (k < 0 or k >= n) return rtFail(line, "index out of range");
    return arr.items[@intCast(k)];
}

fn divOp(line: u32, a: i64, b: i64, is_mod: bool) RErr!i64 {
    if (b == 0) return rtFail(line, "division by zero");
    if (b == -1) {
        if (is_mod) return 0;
        return std.math.sub(i64, 0, a) catch return rtFail(line, "overflow");
    }
    if (is_mod) return @rem(a, b);
    return @divTrunc(a, b);
}

fn evalBin(line: u32, op: BinOp, le: *const Expr, re: *const Expr) RErr!Value {
    if (op == .and_) {
        const l = try intOf(try eval(le), line);
        if (l == 0) return .{ .int = 0 };
        const r = try intOf(try eval(re), line);
        return .{ .int = if (r != 0) 1 else 0 };
    }
    if (op == .or_) {
        const l = try intOf(try eval(le), line);
        if (l != 0) return .{ .int = 1 };
        const r = try intOf(try eval(re), line);
        return .{ .int = if (r != 0) 1 else 0 };
    }
    const lv = try eval(le);
    const rv = try eval(re);
    if (op == .eq or op == .ne) {
        const same: bool = switch (lv) {
            .int => |a| switch (rv) {
                .int => |b| a == b,
                .arr => return rtFail(line, "type error"),
            },
            .arr => |a| switch (rv) {
                .arr => |b| a == b,
                .int => return rtFail(line, "type error"),
            },
        };
        const res = if (op == .eq) same else !same;
        return .{ .int = if (res) 1 else 0 };
    }
    const a = try intOf(lv, line);
    const b = try intOf(rv, line);
    const r: i64 = switch (op) {
        .add => std.math.add(i64, a, b) catch return rtFail(line, "overflow"),
        .sub => std.math.sub(i64, a, b) catch return rtFail(line, "overflow"),
        .mul => std.math.mul(i64, a, b) catch return rtFail(line, "overflow"),
        .div => try divOp(line, a, b, false),
        .mod => try divOp(line, a, b, true),
        .lt => if (a < b) 1 else 0,
        .le => if (a <= b) 1 else 0,
        .gt => if (a > b) 1 else 0,
        .ge => if (a >= b) 1 else 0,
        .and_, .or_, .eq, .ne => unreachable,
    };
    return .{ .int = r };
}

fn evalCall(e: *const Expr, name: []const u8, args: []*Expr) RErr!Value {
    const fd = findFunc(name) orelse return rtFail(e.line, "undefined function");
    if (args.len != fd.params.len) return rtFail(e.line, "wrong argument count");
    var small: [8]Value = undefined;
    const argv: []Value = if (args.len <= 8) small[0..args.len] else try g_alloc.alloc(Value, args.len);
    for (args, 0..) |a, k| {
        argv[k] = try eval(a);
    }
    if (call_depth >= 1000) return rtFail(e.line, "stack overflow");
    return callFunc(fd, argv);
}

fn callFunc(fd: *const FuncDef, argv: []const Value) RErr!Value {
    const saved_base = frame_base;
    frame_base = vars.items.len;
    call_depth += 1;
    for (fd.params, argv) |pn, av| {
        try vars.append(g_alloc, .{ .name = pn, .val = av });
    }
    var result: Value = .{ .int = 0 };
    for (fd.body) |s| {
        const fl = try execStmt(s);
        switch (fl) {
            .normal => {},
            .ret => |rv| {
                result = rv;
                break;
            },
            .brk, .cont => break,
        }
    }
    vars.shrinkRetainingCapacity(frame_base);
    call_depth -= 1;
    frame_base = saved_base;
    return result;
}

fn eval(e: *const Expr) RErr!Value {
    switch (e.kind) {
        .int => |x| return .{ .int = x },
        .ident => |name| {
            const k = findVar(name) orelse return rtFail(e.line, "undefined variable");
            return vars.items[k].val;
        },
        .bin => |b| return evalBin(e.line, b.op, b.l, b.r),
        .neg => |x| {
            const v = try intOf(try eval(x), e.line);
            const r = std.math.sub(i64, 0, v) catch return rtFail(e.line, "overflow");
            return .{ .int = r };
        },
        .lnot => |x| {
            const v = try intOf(try eval(x), e.line);
            return .{ .int = if (v == 0) 1 else 0 };
        },
        .index => |ix| {
            const av = try eval(ix.a);
            const iv = try eval(ix.i);
            return indexGet(av, iv, e.line);
        },
        .call => |c| return evalCall(e, c.name, c.args),
        .arr_lit => |items| {
            const arr = try g_alloc.create(Arr);
            const vals = try g_alloc.alloc(Value, items.len);
            for (items, 0..) |it, k| {
                vals[k] = try eval(it);
            }
            arr.* = .{ .items = vals };
            return .{ .arr = arr };
        },
        .arr_new => |x| {
            const n = try intOf(try eval(x), e.line);
            if (n < 0) return rtFail(e.line, "negative size");
            const cnt: usize = @intCast(n);
            const vals = try g_alloc.alloc(Value, cnt);
            for (vals) |*slot| slot.* = .{ .int = 0 };
            const arr = try g_alloc.create(Arr);
            arr.* = .{ .items = vals };
            return .{ .arr = arr };
        },
        .len => |x| {
            const v = try eval(x);
            const arr = try arrOf(v, e.line);
            const n: i64 = @intCast(arr.items.len);
            return .{ .int = n };
        },
    }
}

fn printRec(v: Value) RErr!void {
    switch (v) {
        .int => |x| {
            var buf: [32]u8 = undefined;
            const s = std.fmt.bufPrint(&buf, "{d}", .{x}) catch unreachable;
            try out_buf.appendSlice(g_alloc, s);
        },
        .arr => |a| {
            for (print_stack.items) |pa| {
                if (pa == a) {
                    try out_buf.appendSlice(g_alloc, "[...]");
                    return;
                }
            }
            try print_stack.append(g_alloc, a);
            try out_buf.append(g_alloc, '[');
            for (a.items, 0..) |item, idx| {
                if (idx > 0) try out_buf.appendSlice(g_alloc, ", ");
                try printRec(item);
            }
            try out_buf.append(g_alloc, ']');
            _ = print_stack.pop();
        },
    }
}

fn execBlock(stmts: []*Stmt) RErr!Flow {
    const saved = vars.items.len;
    for (stmts) |s| {
        const fl = try execStmt(s);
        switch (fl) {
            .normal => {},
            else => {
                vars.shrinkRetainingCapacity(saved);
                return fl;
            },
        }
    }
    vars.shrinkRetainingCapacity(saved);
    return .normal;
}

fn execAssign(a: AssignData) RErr!void {
    const k0 = findVar(a.name) orelse return rtFail(a.name_line, "undefined variable");
    const n = a.idx.len;
    if (n == 0) {
        const rv0 = try eval(a.e);
        vars.items[k0].val = rv0;
        return;
    }
    var cur: Value = vars.items[k0].val;
    var j: usize = 0;
    while (j + 1 < n) : (j += 1) {
        const iv = try eval(a.idx[j]);
        cur = try indexGet(cur, iv, a.idx_lines[j]);
    }
    const kv = try eval(a.idx[n - 1]);
    const rv = try eval(a.e);
    const last_line = a.idx_lines[n - 1];
    const arr = try arrOf(cur, last_line);
    const k = try intOf(kv, last_line);
    const len: i64 = @intCast(arr.items.len);
    if (k < 0 or k >= len) return rtFail(last_line, "index out of range");
    arr.items[@intCast(k)] = rv;
}

fn execStmt(s: *const Stmt) RErr!Flow {
    switch (s.kind) {
        .let => |l| {
            const v = try eval(l.e);
            try vars.append(g_alloc, .{ .name = l.name, .val = v });
            return .normal;
        },
        .assign => |a| {
            try execAssign(a);
            return .normal;
        },
        .expr => |e| {
            _ = try eval(e);
            return .normal;
        },
        .print => |e| {
            const v = try eval(e);
            try printRec(v);
            try out_buf.append(g_alloc, '\n');
            return .normal;
        },
        .if_ => |f| {
            const c = try intOf(try eval(f.cond), s.line);
            if (c != 0) return execBlock(f.then_b);
            if (f.else_b) |eb| return execBlock(eb);
            return .normal;
        },
        .while_ => |w| {
            while (true) {
                const c = try intOf(try eval(w.cond), s.line);
                if (c == 0) break;
                const fl = try execBlock(w.body);
                switch (fl) {
                    .normal, .cont => {},
                    .brk => break,
                    .ret => return fl,
                }
            }
            return .normal;
        },
        .brk => return .brk,
        .cont => return .cont,
        .ret => |re| {
            if (re) |e| return .{ .ret = try eval(e) };
            return .{ .ret = .{ .int = 0 } };
        },
        .block => |b| return execBlock(b),
    }
}

fn threadMain(gpa: Allocator, input: []const u8) void {
    program(gpa, input) catch {};
}

fn program(gpa: Allocator, input: []const u8) RErr!void {
    g_alloc = gpa;
    const toks = try lexSource(gpa, input);
    var p = Parser{ .alloc = gpa, .src = input, .toks = toks };
    const top = p.parseProgram() catch |err| switch (err) {
        error.Syntax => {
            const msg = try std.fmt.allocPrint(gpa, "SYNTAX ERROR line {d}\n", .{syntax_line});
            try out_buf.appendSlice(gpa, msg);
            return;
        },
        error.OutOfMemory => return error.OutOfMemory,
    };
    g_funcs = p.funcs.items;
    for (top) |s| {
        _ = execStmt(s) catch |err| {
            if (err == error.Runtime) {
                const msg = try std.fmt.allocPrint(gpa, "RUNTIME ERROR line {d}: {s}\n", .{ rt_line, rt_kind });
                try out_buf.appendSlice(gpa, msg);
                return;
            }
            return err;
        };
    }
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.arena.allocator();

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(gpa, .unlimited);

    const th = try std.Thread.spawn(.{ .stack_size = 256 * 1024 * 1024 }, threadMain, .{ gpa, input });
    th.join();

    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    const w = &fw.interface;
    try w.writeAll(out_buf.items);
    try w.flush();
}
```