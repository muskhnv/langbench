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
                if (q.kind != .ident