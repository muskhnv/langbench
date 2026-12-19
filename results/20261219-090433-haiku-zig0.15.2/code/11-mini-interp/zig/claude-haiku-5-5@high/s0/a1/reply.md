## Approach

The program is a single-file Zig interpreter with four stages.

1. **Lexer.** It produces tokens with line numbers and always takes the longest match. Integer literals that overflow `i64` and stray characters become `invalid` tokens, which the parser rejects when it reaches them.
2. **Parser.** It is recursive descent with one-token lookahead, so it fails at the first token that cannot continue a valid prefix. It also enforces the static rules as it goes: `break`/`continue` need an enclosing loop, `return` needs a function, function names and parameters must be unique, and `let` names must be unique within a block. Assignment is accepted only when the statement starts with an identifier and the left side is a variable followed by indexes; otherwise the error is at the `=`. An unexpected end of input reports the line of the last token.
3. **Interpreter.** It is a tree-walker with a single variable stack and a per-call base index, so a call sees only its own scopes. Block exit truncates the stack. Arrays are heap references. Integer `+`, `-`, `*` are computed in `i128` and range-checked. Control flow (`break`, `continue`, `return`) is returned as a `Flow` value. Runtime errors use a Zig error with the line and kind stored on the interpreter.
4. **Output.** All output is buffered and written at the end, followed by either a syntax error line or a runtime error line.

I have not compiled or run this against the test suite.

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
            