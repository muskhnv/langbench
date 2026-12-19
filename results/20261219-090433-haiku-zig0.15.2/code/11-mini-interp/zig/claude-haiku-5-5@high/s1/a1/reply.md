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
        const tag: Tag = if (k == .minus) .neg else .not_;
        return p.mk(.{ .tag = tag, .line = t.line, .lhs = operand });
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
            _ = try p.expect(.sem