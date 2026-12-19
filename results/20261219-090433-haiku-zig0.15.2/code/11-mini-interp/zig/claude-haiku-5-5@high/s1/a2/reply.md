```zig
const std = @import("std");

const Kind = enum {
    kw_fn, kw_let, kw_if, kw_else, kw_while, kw_break, kw_continue, kw_return, kw_print, kw_array, kw_len,
    plus, minus, star, slash, percent, eq, ne, lt, le, gt, ge, andand, oror, bang, assign,
    lparen, rparen, lbrack, rbrack, lbrace, rbrace, comma, semi,
    int, ident, invalid, eof,
};

const Token = struct {
    kind: Kind,
    line: u32,
    text: []const u8,
    ival: i64 = 0,
};

const E = error{ Syntax, Runtime, OutOfMemory };

var syn_line: u32 = 0;
var rt_line: u32 = 0;
var rt_kind: []const u8 = "";

fn rtErr(line: u32, kind: []const u8) E {
    rt_line = line;
    rt_kind = kind;
    return error.Runtime;
}

fn synErr(t: Token) E {
    syn_line = t.line;
    return error.Syntax;
}

const KW = struct { name: []const u8, kind: Kind };
const kw_table = [_]KW{
    .{ .name = "fn", .kind = .kw_fn },
    .{ .name = "let", .kind = .kw_let },
    .{ .name = "if", .kind = .kw_if },
    .{ .name = "else", .kind = .kw_else },
    .{ .name = "while", .kind = .kw_while },
    .{ .name = "break", .kind = .kw_break },
    .{ .name = "continue", .kind = .kw_continue },
    .{ .name = "return", .kind = .kw_return },
    .{ .name = "print", .kind = .kw_print },
    .{ .name = "array", .kind = .kw_array },
    .{ .name = "len", .kind = .kw_len },
};

fn keywordKind(s: []const u8) Kind {
    for (kw_table) |kw| {
        if (std.mem.eql(u8, kw.name, s)) return kw.kind;
    }
    return .ident;
}

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') or c == '_';
}

fn lex(alloc: std.mem.Allocator, src: []const u8) E!std.ArrayList(Token) {
    var toks: std.ArrayList(Token) = .empty;
    var i: usize = 0;
    var line: u32 = 1;
    while (i < src.len) {
        const c = src[i];
        if (c == '\n') {
            line += 1;
            i += 1;
        } else if (c == ' ' or c == '\t' or c == '\r') {
            i += 1;
        } else if (c == '#') {
            while (i < src.len and src[i] != '\n') i += 1;
        } else if (isDigit(c)) {
            const start = i;
            while (i < src.len and isDigit(src[i])) i += 1;
            const text = src[start..i];
            if (std.fmt.parseInt(i64, text, 10)) |v| {
                try toks.append(alloc, .{ .kind = .int, .line = line, .text = text, .ival = v });
            } else |_| {
                try toks.append(alloc, .{ .kind = .invalid, .line = line, .text = text });
            }
        } else if (isAlpha(c)) {
            const start = i;
            while (i < src.len and (isAlpha(src[i]) or isDigit(src[i]))) i += 1;
            const text = src[start..i];
            try toks.append(alloc, .{ .kind = keywordKind(text), .line = line, .text = text });
        } else {
            const n1: u8 = if (i + 1 < src.len) src[i + 1] else 0;
            var kind: Kind = .invalid;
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
                else => {},
            }
            const text = src[i .. i + len];
            try toks.append(alloc, .{ .kind = kind, .line = line, .text = text });
            i += len;
        }
    }
    const last_line: u32 = if (toks.items.len > 0) toks.items[toks.items.len - 1].line else 1;
    try toks.append(alloc, .{ .kind = .eof, .line = last_line, .text = "" });
    return toks;
}

// ---------------- AST ----------------

const Tag = enum { int, var_, index, binop, and_, or_, neg, not_, call, array_lit, array_new, len_, paren };

const Expr = struct {
    tag: Tag,
    line: u32 = 0,
    op: Kind = .eof,
    ival: i64 = 0,
    name: []const u8 = "",
    lhs: ?*Expr = null,
    rhs: ?*Expr = null,
    items: []*Expr = &.{},
};

const SKind = enum { let_, assign, expr, print, block, if_, while_, break_, continue_, return_ };

const IdxEnt = struct { e: *Expr, line: u32 };

const Stmt = struct {
    tag: SKind,
    line: u32 = 0,
    name: []const u8 = "",
    name_line: u32 = 0,
    e1: ?*Expr = null,
    idx: []IdxEnt = &.{},
    body: []*Stmt = &.{},
    els: []*Stmt = &.{},
};

const Func = struct {
    params: [][]const u8,
    body: []*Stmt,
};

const Program = struct {
    funcs: std.StringHashMap(*Func),
    top: []*Stmt,
};

const P = struct {
    alloc: std.mem.Allocator,
    toks: []const Token,
    pos: usize = 0,
    names: std.ArrayList([]const u8) = .empty,
    starts: std.ArrayList(usize) = .empty,
    loop_depth: u32 = 0,
    in_fn: bool = false,
    funcs: std.StringHashMap(*Func),

    fn peek(self: *P) Token {
        return self.toks[self.pos];
    }

    fn advance(self: *P) Token {
        const t = self.toks[self.pos];
        if (self.pos + 1 < self.toks.len) self.pos += 1;
        return t;
    }

    fn expect(self: *P, k: Kind) E!Token {
        const t = self.peek();
        if (t.kind != k) return synErr(t);
        return self.advance();
    }

    fn pushScope(self: *P) E!void {
        try self.starts.append(self.alloc, self.names.items.len);
    }

    fn popScope(self: *P) void {
        const st = self.starts.pop().?;
        self.names.shrinkRetainingCapacity(st);
    }

    fn declare(self: *P, t: Token) E!void {
        const st = self.starts.items[self.starts.items.len - 1];
        for (self.names.items[st..]) |n| {
            if (std.mem.eql(u8, n, t.text)) return synErr(t);
        }
        try self.names.append(self.alloc, t.text);
    }

    fn mk(self: *P, e: Expr) E!*Expr {
        const ptr = try self.alloc.create(Expr);
        ptr.* = e;
        return ptr;
    }

    fn mkS(self: *P, s: Stmt) E!*Stmt {
        const ptr = try self.alloc.create(Stmt);
        ptr.* = s;
        return ptr;
    }
};

fn parseExpr(p: *P) E!*Expr {
    var lhs = try parseAnd(p);
    while (p.peek().kind == .oror) {
        const t = p.advance();
        const rhs = try parseAnd(p);
        lhs = try p.mk(.{ .tag = .or_, .line = t.line, .lhs = lhs, .rhs = rhs });
    }
    return lhs;
}

fn parseAnd(p: *P) E!*Expr {
    var lhs = try parseEquality(p);
    while (p.peek().kind == .andand) {
        const t = p.advance();
        const rhs = try parseEquality(p);
        lhs = try p.mk(.{ .tag = .and_, .line = t.line, .lhs = lhs, .rhs = rhs });
    }
    return lhs;
}

fn parseEquality(p: *P) E!*Expr {
    const lhs = try parseRelation(p);
    const k = p.peek().kind;
    if (k == .eq or k == .ne) {
        const t = p.advance();
        const rhs = try parseRelation(p);
        return p.mk(.{ .tag = .binop, .op = t.kind, .line = t.line, .lhs = lhs, .rhs = rhs });
    }
    return lhs;
}

fn parseRelation(p: *P) E!*Expr {
    const lhs = try parseSum(p);
    const k = p.peek().kind;
    if (k == .lt or k == .le or k == .gt or k == .ge) {
        const t = p.advance();
        const rhs = try parseSum(p);
        return p.mk(.{ .tag = .binop, .op = t.kind, .line = t.line, .lhs = lhs, .rhs = rhs });
    }
    return lhs;
}

fn parseSum(p: *P) E!*Expr {
    var lhs = try parseProduct(p);
    while (true) {
        const k = p.peek().kind;
        if (k != .plus and k != .minus) break;
        const t = p.advance();
        const rhs = try parseProduct(p);
        lhs = try p.mk(.{ .tag = .binop, .op = t.kind, .line = t.line, .lhs = lhs, .rhs = rhs });
    }
    return lhs;
}

fn parseProduct(p: *P) E!*Expr {
    var lhs = try parseUnary(p);
    while (true) {
        const k = p.peek().kind;
        if (k != .star and k != .slash and k != .percent) break;
        const t = p.advance();
        const rhs = try parseUnary(p);
        lhs = try p.mk(.{ .tag = .binop, .op = t.kind, .line = t.line, .lhs = lhs, .rhs = rhs });
    }
    return lhs;
}

fn parseUnary(p: *P) E!*Expr {
    const k = p.peek().kind;
    if (k == .minus or k == .bang) {
        const t = p.advance();
        const operand = try parseUnary(p);
        const tg: Tag = if (k == .minus) .neg else .not_;
        return p.mk(.{ .tag = tg, .line = t.line, .lhs = operand });
    }
    return parsePostfix(p);
}

fn parsePostfix(p: *P) E!*Expr {
    var e = try parsePrimary(p);
    while (p.peek().kind == .lbrack) {
        const t = p.advance();
        const idx = try parseExpr(p);
        _ = try p.expect(.rbrack);
        e = try p.mk(.{ .tag = .index, .line = t.line, .lhs = e, .rhs = idx });
    }
    return e;
}

fn parseArgs(p: *P) E![]*Expr {
    var list: std.ArrayList(*Expr) = .empty;
    while (true) {
        const e = try parseExpr(p);
        try list.append(p.alloc, e);
        if (p.peek().kind != .comma) break;
        _ = p.advance();
    }
    return list.toOwnedSlice(p.alloc);
}

fn parsePrimary(p: *P) E!*Expr {
    const t = p.peek();
    switch (t.kind) {
        .int => {
            _ = p.advance();
            return p.mk(.{ .tag = .int, .line = t.line, .ival = t.ival });
        },
        .ident => {
            _ = p.advance();
            if (p.peek().kind == .lparen) {
                _ = p.advance();
                var items: []*Expr = &.{};
                if (p.peek().kind != .rparen) items = try parseArgs(p);
                _ = try p.expect(.rparen);
                return p.mk(.{ .tag = .call, .line = t.line, .name = t.text, .items = items });
            }
            return p.mk(.{ .tag = .var_, .line = t.line, .name = t.text });
        },
        .kw_array, .kw_len => {
            _ = p.advance();
            _ = try p.expect(.lparen);
            const inner = try parseExpr(p);
            _ = try p.expect(.rparen);
            const tg: Tag = if (t.kind == .kw_array) .array_new else .len_;
            return p.mk(.{ .tag = tg, .line = t.line, .lhs = inner });
        },
        .lparen => {
            _ = p.advance();
            const inner = try parseExpr(p);
            _ = try p.expect(.rparen);
            return p.mk(.{ .tag = .paren, .line = t.line, .lhs = inner });
        },
        .lbrack => {
            _ = p.advance();
            var items: []*Expr = &.{};
            if (p.peek().kind != .rbrack) items = try parseArgs(p);
            _ = try p.expect(.rbrack);
            return p.mk(.{ .tag = .array_lit, .line = t.line, .items = items });
        },
        else => return synErr(t),
    }
}

fn parseBlockBody(p: *P) E![]*Stmt {
    var list: std.ArrayList(*Stmt) = .empty;
    while (p.peek().kind != .rbrace) {
        const s = try parseStmt(p);
        try list.append(p.alloc, s);
    }
    _ = p.advance();
    return list.toOwnedSlice(p.alloc);
}

fn parseBlock(p: *P) E![]*Stmt {
    _ = try p.expect(.lbrace);
    try p.pushScope();
    const body = try parseBlockBody(p);
    p.popScope();
    return body;
}

fn parseIf(p: *P) E!*Stmt {
    const t = p.advance();
    _ = try p.expect(.lparen);
    const c = try parseExpr(p);
    _ = try p.expect(.rparen);
    const body = try parseBlock(p);
    var els: []*Stmt = &.{};
    if (p.peek().kind == .kw_else) {
        _ = p.advance();
        if (p.peek().kind == .kw_if) {
            const inner = try parseIf(p);
            const arr = try p.alloc.alloc(*Stmt, 1);
            arr[0] = inner;
            els = arr;
        } else {
            els = try parseBlock(p);
        }
    }
    return p.mkS(.{ .tag = .if_, .line = t.line, .e1 = c, .body = body, .els = els });
}

fn parseStmt(p: *P) E!*Stmt {
    const t = p.peek();
    switch (t.kind) {
        .kw_let => {
            _ = p.advance();
            const nt = p.peek();
            if (nt.kind != .ident) return synErr(nt);
            _ = p.advance();
            try p.declare(nt);
            _ = try p.expect(.assign);
            const e = try parseExpr(p);
            _ = try p.expect(.semi);
            return p.mkS(.{ .tag = .let_, .line = t.line, .name = nt.text, .e1 = e });
        },
        .kw_print => {
            _ = p.advance();
            const e = try parseExpr(p);
            _ = try p.expect(.semi);
            return p.mkS(.{ .tag = .print, .line = t.line, .e1 = e });
        },
        .kw_if => return parseIf(p),
        .kw_while => {
            _ = p.advance();
            _ = try p.expect(.lparen);
            const c = try parseExpr(p);
            _ = try p.expect(.rparen);
            p.loop_depth += 1;
            const body = try parseBlock(p);
            p.loop_depth -= 1;
            return p.mkS(.{ .tag = .while_, .line = t.line, .e1 = c, .body = body });
        },
        .kw_break, .kw_continue => {
            _ = p.advance();
            if (p.loop_depth == 0) return synErr(t);
            _ = try p.expect(.semi);
            const tg: SKind = if (t.kind == .kw_break) .break_ else .continue_;
            return p.mkS(.{ .tag = tg, .line = t.line });
        },
        .kw_return => {
            _ = p.advance();
            if (!p.in_fn) return synErr(t);
            var e: ?*Expr = null;
            if (p.peek().kind != .semi) e = try parseExpr(p);
            _ = try p.expect(.semi);
            return p.mkS(.{ .tag = .return_, .line = t.line, .e1 = e });
        },
        .lbrace => {
            const body = try parseBlock(p);
            return p.mkS(.{ .tag = .block, .line = t.line, .body = body });
        },
        else => {
            const e = try parseExpr(p);
            if (p.peek().kind == .assign) {
                const at = p.peek();
                var base = e;
                while (base.tag == .index) base = base.lhs.?;
                if (base.tag != .var_) return synErr(at);
                _ = p.advance();
                var chain: std.ArrayList(IdxEnt) = .empty;
                var cur = e;
                while (cur.tag == .index) {
                    try chain.append(p.alloc, .{ .e = cur.rhs.?, .line = cur.line });
                    cur = cur.lhs.?;
                }
                std.mem.reverse(IdxEnt, chain.items);
                const v = try parseExpr(p);
                _ = try p.expect(.semi);
                const idx_slice = try chain.toOwnedSlice(p.alloc);
                return p.mkS(.{ .tag = .assign, .line = at.line, .name = cur.name, .name_line = cur.line, .e1 = v, .idx = idx_slice });
            }
            _ = try p.expect(.semi);
            return p.mkS(.{ .tag = .expr, .line = t.line, .e1 = e });
        },
    }
}

fn parseFunc(p: *P) E!void {
    _ = p.advance();
    const nt = p.peek();
    if (nt.kind != .ident) return synErr(nt);
    _ = p.advance();
    if (p.funcs.contains(nt.text)) return synErr(nt);
    _ = try p.expect(.lparen);
    try p.pushScope();
    var params: std.ArrayList([]const u8) = .empty;
    if (p.peek().kind != .rparen) {
        while (true) {
            const pt = p.peek();
            if (pt.kind != .ident) return synErr(pt);
            _ = p.advance();
            try p.declare(pt);
            try params.append(p.alloc, pt.text);
            if (p.peek().kind != .comma) break;
            _ = p.advance();
        }
    }
    _ = try p.expect(.rparen);
    _ = try p.expect(.lbrace);
    const saved_loop = p.loop_depth;
    const saved_fn = p.in_fn;
    p.loop_depth = 0;
    p.in_fn = true;
    const body = try parseBlockBody(p);
    p.loop_depth = saved_loop;
    p.in_fn = saved_fn;
    p.popScope();
    const f = try p.alloc.create(Func);
    const params_slice = try params.toOwnedSlice(p.alloc);
    f.* = .{ .params = params_slice, .body = body };
    try p.funcs.put(nt.text, f);
}

fn parseProgram(alloc: std.mem.Allocator, toks: []const Token) E!Program {
    var p = P{
        .alloc = alloc,
        .toks = toks,
        .funcs = std.StringHashMap(*Func).init(alloc),
    };
    try p.pushScope();
    var top: std.ArrayList(*Stmt) = .empty;
    while (p.peek().kind != .eof) {
        if (p.peek().kind == .kw_fn) {
            try parseFunc(&p);
        } else {
            const s = try parseStmt(&p);
            try top.append(alloc, s);
        }
    }
    const top_slice = try top.toOwnedSlice(alloc);
    return .{ .funcs = p.funcs, .top = top_slice };
}

// ---------------- Interpreter ----------------

const Array = struct { items: []Value };
const Value = union(enum) { int: i64, arr: *Array };

const Flow = enum { normal, brk, cont, ret };

const VarEnt = struct { name: []const u8, val: Value };

var g_alloc: std.mem.Allocator = undefined;
var g_out: std.ArrayList(u8) = .empty;
var g_vars: std.ArrayList(VarEnt) = .empty;
var g_fb: usize = 0;
var g_depth: u32 = 0;
var g_ret: Value = .{ .int = 0 };
var g_funcs: std.StringHashMap(*Func) = undefined;
var print_stack: std.ArrayList(*Array) = .empty;

fn findVarIdx(name: []const u8) ?usize {
    var i: usize = g_vars.items.len;
    while (i > g_fb) {
        i -= 1;
        if (std.mem.eql(u8, g_vars.items[i].name, name)) return i;
    }
    return null;
}

fn needInt(v: Value, line: u32) E!i64 {
    return switch (v) {
        .int => |x| x,
        .arr => return rtErr(line, "type error"),
    };
}

fn b2i(b: bool) i64 {
    return if (b) 1 else 0;
}

fn indexInto(base: Value, iv: Value, line: u32) E!Value {
    const arr = switch (base) {
        .arr => |a| a,
        .int => return rtErr(line, "type error"),
    };
    const i = try needInt(iv, line);
    if (i < 0 or i >= @as(i64, @intCast(arr.items.len))) return rtErr(line, "index out of range");
    return arr.items[@intCast(i)];
}

fn binop(e: *Expr, a: Value, b: Value) E!Value {
    const line = e.line;
    if (e.op == .eq or e.op == .ne) {
        var same: bool = false;
        switch (a) {
            .int => |p| {
                switch (b) {
                    .int => |q| {
                        same = p == q;
                    },
                    .arr => return rtErr(line, "type error"),
                }
            },
            .arr => |p| {
                switch (b) {
                    .arr => |q| {
                        same = p == q;
                    },
                    .int => return rtErr(line, "type error"),
                }
            },
        }
        const res = if (e.op == .eq) same else !same;
        return .{ .int = b2i(res) };
    }
    const x = try needInt(a, line);
    const y = try needInt(b, line);
    switch (e.op) {
        .plus => {
            const r = @addWithOverflow(x, y);
            if (r[1] != 0) return rtErr(line, "overflow");
            return .{ .int = r[0] };
        },
        .minus => {
            const r = @subWithOverflow(x, y);
            if (r[1] != 0) return rtErr(line, "overflow");
            return .{ .int = r[0] };
        },
        .star => {
            const r = @mulWithOverflow(x, y);
            if (r[1] != 0) return rtErr(line, "overflow");
            return .{ .int = r[0] };
        },
        .slash => {
            if (y == 0) return rtErr(line, "division by zero");
            if (x == std.math.minInt(i64) and y == -1) return rtErr(line, "overflow");
            return .{ .int = @divTrunc(x, y) };
        },
        .percent => {
            if (y == 0) return rtErr(line, "division by zero");
            if (y == -1) return .{ .int = 0 };
            return .{ .int = @rem(x, y) };
        },
        .lt => return .{ .int = b2i(x < y) },
        .le => return .{ .int = b2i(x <= y) },
        .gt => return .{ .int = b2i(x > y) },
        .ge => return .{ .int = b2i(x >= y) },
        else => unreachable,
    }
}

fn callFunc(f: *Func, args: []const Value) E!Value {
    const saved_fb = g_fb;
    const base = g_vars.items.len;
    g_fb = base;
    for (f.params, 0..) |pn, i| {
        try g_vars.append(g_alloc, .{ .name = pn, .val = args[i] });
    }
    g_depth += 1;
    const code = try execList(f.body);
    g_depth -= 1;
    g_vars.shrinkRetainingCapacity(base);
    g_fb = saved_fb;
    if (code == .ret) return g_ret;
    return Value{ .int = 0 };
}

fn eval(e: *Expr) E!Value {
    switch (e.tag) {
        .int => return .{ .int = e.ival },
        .paren => return eval(e.lhs.?),
        .var_ => {
            const idx = findVarIdx(e.name) orelse return rtErr(e.line, "undefined variable");
            return g_vars.items[idx].val;
        },
        .index => {
            const base = try eval(e.lhs.?);
            const iv = try eval(e.rhs.?);
            return indexInto(base, iv, e.line);
        },
        .binop => {
            const a = try eval(e.lhs.?);
            const b = try eval(e.rhs.?);
            return binop(e, a, b);
        },
        .and_ => {
            const a = try needInt(try eval(e.lhs.?), e.line);
            if (a == 0) return .{ .int = 0 };
            const b = try needInt(try eval(e.rhs.?), e.line);
            return .{ .int = b2i(b != 0) };
        },
        .or_ => {
            const a = try needInt(try eval(e.lhs.?), e.line);
            if (a != 0) return .{ .int = 1 };
            const b = try needInt(try eval(e.rhs.?), e.line);
            return .{ .int = b2i(b != 0) };
        },
        .neg => {
            const a = try needInt(try eval(e.lhs.?), e.line);
            if (a == std.math.minInt(i64)) return rtErr(e.line, "overflow");
            return .{ .int = -a };
        },
        .not_ => {
            const a = try needInt(try eval(e.lhs.?), e.line);
            return .{ .int = b2i(a == 0) };
        },
        .call => {
            const f = g_funcs.get(e.name) orelse return rtErr(e.line, "undefined function");
            if (e.items.len != f.params.len) return rtErr(e.line, "wrong argument count");
            const args = try g_alloc.alloc(Value, e.items.len);
            for (e.items, 0..) |a, i| {
                args[i] = try eval(a);
            }
            if (g_depth >= 1000) return rtErr(e.line, "stack overflow");
            return callFunc(f, args);
        },
        .array_lit => {
            const items = try g_alloc.alloc(Value, e.items.len);
            for (e.items, 0..) |it, i| {
                items[i] = try eval(it);
            }
            const arr = try g_alloc.create(Array);
            arr.* = .{ .items = items };
            return .{ .arr = arr };
        },
        .array_new => {
            const n = try needInt(try eval(e.lhs.?), e.line);
            if (n < 0) return rtErr(e.line, "negative size");
            const len: usize = @intCast(n);
            const items = try g_alloc.alloc(Value, len);
            @memset(items, Value{ .int = 0 });
            const arr = try g_alloc.create(Array);
            arr.* = .{ .items = items };
            return .{ .arr = arr };
        },
        .len_ => {
            const v = try eval(e.lhs.?);
            switch (v) {
                .arr => |a| return .{ .int = @intCast(a.items.len) },
                .int => return rtErr(e.line, "type error"),
            }
        },
    }
}

fn printVal(v: Value) E!void {
    switch (v) {
        .int => |x| {
            const s = try std.fmt.allocPrint(g_alloc, "{d}", .{x});
            try g_out.appendSlice(g_alloc, s);
        },
        .arr => |a| {
            for (print_stack.items) |pa| {
                if (pa == a) {
                    try g_out.appendSlice(g_alloc, "[...]");
                    return;
                }
            }
            try g_out.append(g_alloc, '[');
            try print_stack.append(g_alloc, a);
            for (a.items, 0..) |it, i| {
                if (i > 0) try g_out.appendSlice(g_alloc, ", ");
                try printVal(it);
            }
            _ = print_stack.pop();
            try g_out.append(g_alloc, ']');
        },
    }
}

fn execAssign(s: *Stmt) E!void {
    const vidx = findVarIdx(s.name) orelse return rtErr(s.name_line, "undefined variable");
    const k = s.idx.len;
    if (k == 0) {
        const v = try eval(s.e1.?);
        g_vars.items[vidx].val = v;
        return;
    }
    var cur = g_vars.items[vidx].val;
    var i: usize = 0;
    while (i + 1 < k) : (i += 1) {
        const iv = try eval(s.idx[i].e);
        cur = try indexInto(cur, iv, s.idx[i].line);
    }
    const last = s.idx[k - 1];
    const ik = try eval(last.e);
    const v = try eval(s.e1.?);
    const arr = switch (cur) {
        .arr => |a| a,
        .int => return rtErr(last.line, "type error"),
    };
    const ii = try needInt(ik, last.line);
    if (ii < 0 or ii >= @as(i64, @intCast(arr.items.len))) return rtErr(last.line, "index out of range");
    arr.items[@intCast(ii)] = v;
}

fn execBlock(stmts: []*Stmt) E!Flow {
    const mark = g_vars.items.len;
    const f = try execList(stmts);
    g_vars.shrinkRetainingCapacity(mark);
    return f;
}

fn execList(stmts: []*Stmt) E!Flow {
    for (stmts) |s| {
        const f = try execStmt(s);
        if (f != .normal) return f;
    }
    return .normal;
}

fn execStmt(s: *Stmt) E!Flow {
    switch (s.tag) {
        .let_ => {
            const v = try eval(s.e1.?);
            try g_vars.append(g_alloc, .{ .name = s.name, .val = v });
        },
        .assign => {
            try execAssign(s);
        },
        .expr => {
            _ = try eval(s.e1.?);
        },
        .print => {
            const v = try eval(s.e1.?);
            try printVal(v);
            try g_out.append(g_alloc, '\n');
        },
        .block => return execBlock(s.body),
        .if_ => {
            const c = try needInt(try eval(s.e1.?), s.line);
            if (c != 0) return execBlock(s.body);
            return execBlock(s.els);
        },
        .while_ => {
            while (true) {
                const c = try needInt(try eval(s.e1.?), s.line);
                if (c == 0) break;
                const f = try execBlock(s.body);
                if (f == .brk) break;
                if (f == .ret) return .ret;
            }
        },
        .break_ => return .brk,
        .continue_ => return .cont,
        .return_ => {
            if (s.e1) |e| {
                g_ret = try eval(e);
            } else {
                g_ret = Value{ .int = 0 };
            }
            return .ret;
        },
    }
    return .normal;
}

pub fn main() !void {
    var arena = std.heap.ArenaAllocator.init(std.heap.page_allocator);
    defer arena.deinit();
    const alloc = arena.allocator();
    g_alloc = alloc;

    var input: std.ArrayList(u8) = .empty;
    var buf: [65536]u8 = undefined;
    const stdin = std.fs.File.stdin();
    while (true) {
        const n = try stdin.read(&buf);
        if (n == 0) break;
        try input.appendSlice(alloc, buf[0..n]);
    }

    const toks_list = try lex(alloc, input.items);

    const prog = parseProgram(alloc, toks_list.items) catch |err| switch (err) {
        error.Syntax => {
            const msg = try std.fmt.allocPrint(alloc, "SYNTAX ERROR line {d}\n", .{syn_line});
            try std.fs.File.stdout().writeAll(msg);
            return;
        },
        else => return err,
    };

    g_funcs = prog.funcs;
    _ = execList(prog.top) catch |err| switch (err) {
        error.Runtime => {
            const msg = try std.fmt.allocPrint(alloc, "RUNTIME ERROR line {d}: {s}\n", .{ rt_line, rt_kind });
            try g_out.appendSlice(alloc, msg);
            try std.fs.File.stdout().writeAll(g_out.items);
            return;
        },
        else => return err,
    };
    try std.fs.File.stdout().writeAll(g_out.items);
}
```