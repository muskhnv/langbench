```zig
const std = @import("std");
const Allocator = std.mem.Allocator;

const K = enum {
    int, ident,
    kw_fn, kw_let, kw_if, kw_else, kw_while, kw_break, kw_continue, kw_return, kw_print, kw_array, kw_len,
    plus, minus, star, slash, percent,
    eqeq, neq, lt, le, gt, ge, andand, oror, bang, assign,
    lparen, rparen, lbrack, rbrack, lbrace, rbrace, comma, semi,
    invalid, eof,
};

const Tok = struct {
    kind: K,
    line: u32,
    ival: i64 = 0,
    text: []const u8 = "",
};

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') or c == '_';
}

fn isAlnum(c: u8) bool {
    return isAlpha(c) or isDigit(c);
}

fn keyword(w: []const u8) ?K {
    const table = [_]struct { s: []const u8, k: K }{
        .{ .s = "fn", .k = .kw_fn },
        .{ .s = "let", .k = .kw_let },
        .{ .s = "if", .k = .kw_if },
        .{ .s = "else", .k = .kw_else },
        .{ .s = "while", .k = .kw_while },
        .{ .s = "break", .k = .kw_break },
        .{ .s = "continue", .k = .kw_continue },
        .{ .s = "return", .k = .kw_return },
        .{ .s = "print", .k = .kw_print },
        .{ .s = "array", .k = .kw_array },
        .{ .s = "len", .k = .kw_len },
    };
    for (table) |e| {
        if (std.mem.eql(u8, w, e.s)) return e.k;
    }
    return null;
}

fn lex(gpa: Allocator, src: []const u8) ![]Tok {
    var list: std.ArrayList(Tok) = .empty;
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
            var j = i;
            while (j < src.len and isDigit(src[j])) j += 1;
            if (std.fmt.parseInt(i64, src[i..j], 10)) |v| {
                try list.append(gpa, .{ .kind = .int, .line = line, .ival = v });
            } else |_| {
                try list.append(gpa, .{ .kind = .invalid, .line = line });
            }
            i = j;
        } else if (isAlpha(c)) {
            var j = i;
            while (j < src.len and isAlnum(src[j])) j += 1;
            const w = src[i..j];
            const kind = keyword(w) orelse K.ident;
            try list.append(gpa, .{ .kind = kind, .line = line, .text = w });
            i = j;
        } else {
            var kind: K = .invalid;
            var len: usize = 1;
            const nx: u8 = if (i + 1 < src.len) src[i + 1] else 0;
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
                    if (nx == '=') {
                        kind = .eqeq;
                        len = 2;
                    } else {
                        kind = .assign;
                    }
                },
                '!' => {
                    if (nx == '=') {
                        kind = .neq;
                        len = 2;
                    } else {
                        kind = .bang;
                    }
                },
                '<' => {
                    if (nx == '=') {
                        kind = .le;
                        len = 2;
                    } else {
                        kind = .lt;
                    }
                },
                '>' => {
                    if (nx == '=') {
                        kind = .ge;
                        len = 2;
                    } else {
                        kind = .gt;
                    }
                },
                '&' => {
                    if (nx == '&') {
                        kind = .andand;
                        len = 2;
                    }
                },
                '|' => {
                    if (nx == '|') {
                        kind = .oror;
                        len = 2;
                    }
                },
                else => {},
            }
            try list.append(gpa, .{ .kind = kind, .line = line });
            i += len;
        }
    }
    const eof_line: u32 = if (list.items.len > 0) list.items[list.items.len - 1].line else 1;
    try list.append(gpa, .{ .kind = .eof, .line = eof_line });
    return list.toOwnedSlice(gpa);
}

// ---------- AST ----------

const Expr = union(enum) {
    int: i64,
    paren: *Expr,
    var_: struct { name: []const u8, line: u32 },
    index: struct { base: *Expr, idx: *Expr, line: u32 },
    call: struct { name: []const u8, line: u32, args: []*Expr },
    array_lit: []*Expr,
    new_array: struct { e: *Expr, line: u32 },
    len_of: struct { e: *Expr, line: u32 },
    unary: struct { op: K, e: *Expr, line: u32 },
    binary: struct { op: K, l: *Expr, r: *Expr, line: u32 },
};

const Idx = struct { e: *Expr, line: u32 };

const Stmt = union(enum) {
    let_: struct { name: []const u8, e: *Expr },
    assign: struct { name: []const u8, name_line: u32, idxs: []Idx, e: *Expr },
    expr: *Expr,
    print: *Expr,
    if_: struct { cond: *Expr, line: u32, then_: []Stmt, else_: ?[]Stmt },
    while_: struct { cond: *Expr, line: u32, body: []Stmt },
    brk,
    cont,
    ret: ?*Expr,
    block: []Stmt,
};

const FuncDef = struct {
    name: []const u8,
    line: u32,
    params: []const []const u8,
    body: []Stmt,
};

const Program = struct {
    funcs: []FuncDef,
    stmts: []Stmt,
};

// ---------- Parser ----------

const PErr = error{ Syntax, OutOfMemory };

const Parser = struct {
    gpa: Allocator,
    toks: []const Tok,
    pos: usize = 0,
    loop_depth: u32 = 0,
    in_fn: bool = false,
    names: [][]const u8,
    nlen: usize = 0,
    starts: []usize,
    slen: usize = 0,
    err_line: u32 = 0,

    fn cur(self: *Parser) Tok {
        return self.toks[self.pos];
    }

    fn peek(self: *Parser) K {
        return self.toks[self.pos].kind;
    }

    fn advance(self: *Parser) void {
        if (self.pos + 1 < self.toks.len) self.pos += 1;
    }

    fn fail(self: *Parser, line: u32) PErr {
        self.err_line = line;
        return error.Syntax;
    }

    fn failHere(self: *Parser) PErr {
        return self.fail(self.cur().line);
    }

    fn expect(self: *Parser, k: K) PErr!void {
        if (self.peek() == k) {
            self.advance();
            return;
        }
        return self.failHere();
    }

    fn newExpr(self: *Parser, e: Expr) PErr!*Expr {
        const p = try self.gpa.create(Expr);
        p.* = e;
        return p;
    }

    fn pushScope(self: *Parser) void {
        self.starts[self.slen] = self.nlen;
        self.slen += 1;
    }

    fn popScope(self: *Parser) void {
        self.slen -= 1;
        self.nlen = self.starts[self.slen];
    }

    fn declare(self: *Parser, name: []const u8, line: u32) PErr!void {
        const base = self.starts[self.slen - 1];
        for (self.names[base..self.nlen]) |n| {
            if (std.mem.eql(u8, n, name)) return self.fail(line);
        }
        self.names[self.nlen] = name;
        self.nlen += 1;
    }

    fn parseProgram(self: *Parser) PErr!Program {
        self.pushScope();
        var stmts: std.ArrayList(Stmt) = .empty;
        var funcs: std.ArrayList(FuncDef) = .empty;
        while (self.peek() != .eof) {
            if (self.peek() == .kw_fn) {
                const f = try self.parseFunc(funcs.items);
                try funcs.append(self.gpa, f);
            } else {
                const s = try self.parseStmt();
                try stmts.append(self.gpa, s);
            }
        }
        self.popScope();
        return .{
            .funcs = try funcs.toOwnedSlice(self.gpa),
            .stmts = try stmts.toOwnedSlice(self.gpa),
        };
    }

    fn parseFunc(self: *Parser, existing: []const FuncDef) PErr!FuncDef {
        self.advance(); // fn
        const nt = self.cur();
        if (nt.kind != .ident) return self.failHere();
        for (existing) |f| {
            if (std.mem.eql(u8, f.name, nt.text)) return self.fail(nt.line);
        }
        self.advance();
        try self.expect(.lparen);
        self.pushScope();
        var params: std.ArrayList([]const u8) = .empty;
        if (self.peek() != .rparen) {
            while (true) {
                const pt = self.cur();
                if (pt.kind != .ident) return self.failHere();
                try self.declare(pt.text, pt.line);
                try params.append(self.gpa, pt.text);
                self.advance();
                if (self.peek() == .comma) {
                    self.advance();
                    continue;
                }
                break;
            }
        }
        try self.expect(.rparen);
        const saved_loop = self.loop_depth;
        const saved_fn = self.in_fn;
        self.loop_depth = 0;
        self.in_fn = true;
        const body = try self.parseBlockBody();
        self.loop_depth = saved_loop;
        self.in_fn = saved_fn;
        self.popScope();
        return .{
            .name = nt.text,
            .line = nt.line,
            .params = try params.toOwnedSlice(self.gpa),
            .body = body,
        };
    }

    fn parseBlock(self: *Parser) PErr![]Stmt {
        self.pushScope();
        const body = try self.parseBlockBody();
        self.popScope();
        return body;
    }

    fn parseBlockBody(self: *Parser) PErr![]Stmt {
        try self.expect(.lbrace);
        var list: std.ArrayList(Stmt) = .empty;
        while (self.peek() != .rbrace) {
            const s = try self.parseStmt();
            try list.append(self.gpa, s);
        }
        self.advance();
        return list.toOwnedSlice(self.gpa);
    }

    fn parseIf(self: *Parser) PErr!Stmt {
        const t = self.cur();
        self.advance();
        try self.expect(.lparen);
        const cond = try self.parseExpr();
        try self.expect(.rparen);
        const then_ = try self.parseBlock();
        var else_: ?[]Stmt = null;
        if (self.peek() == .kw_else) {
            self.advance();
            if (self.peek() == .lbrace) {
                else_ = try self.parseBlock();
            } else if (self.peek() == .kw_if) {
                const s = try self.parseIf();
                const arr = try self.gpa.alloc(Stmt, 1);
                arr[0] = s;
                else_ = arr;
            } else {
                return self.failHere();
            }
        }
        return .{ .if_ = .{ .cond = cond, .line = t.line, .then_ = then_, .else_ = else_ } };
    }

    fn parseStmt(self: *Parser) PErr!Stmt {
        const t = self.cur();
        switch (t.kind) {
            .kw_let => {
                self.advance();
                const nt = self.cur();
                if (nt.kind != .ident) return self.failHere();
                try self.declare(nt.text, nt.line);
                self.advance();
                try self.expect(.assign);
                const e = try self.parseExpr();
                try self.expect(.semi);
                return .{ .let_ = .{ .name = nt.text, .e = e } };
            },
            .kw_print => {
                self.advance();
                const e = try self.parseExpr();
                try self.expect(.semi);
                return .{ .print = e };
            },
            .kw_if => return self.parseIf(),
            .kw_while => {
                self.advance();
                try self.expect(.lparen);
                const cond = try self.parseExpr();
                try self.expect(.rparen);
                self.loop_depth += 1;
                const body = try self.parseBlock();
                self.loop_depth -= 1;
                return .{ .while_ = .{ .cond = cond, .line = t.line, .body = body } };
            },
            .kw_break => {
                if (self.loop_depth == 0) return self.fail(t.line);
                self.advance();
                try self.expect(.semi);
                return .brk;
            },
            .kw_continue => {
                if (self.loop_depth == 0) return self.fail(t.line);
                self.advance();
                try self.expect(.semi);
                return .cont;
            },
            .kw_return => {
                if (!self.in_fn) return self.fail(t.line);
                self.advance();
                if (self.peek() == .semi) {
                    self.advance();
                    return .{ .ret = null };
                }
                const e = try self.parseExpr();
                try self.expect(.semi);
                return .{ .ret = e };
            },
            .lbrace => {
                const b = try self.parseBlock();
                return .{ .block = b };
            },
            else => {
                const e = try self.parseExpr();
                if (self.peek() == .assign) {
                    var idxs: std.ArrayList(Idx) = .empty;
                    var node: *Expr = e;
                    var name: []const u8 = "";
                    var name_line: u32 = 0;
                    while (true) {
                        switch (node.*) {
                            .index => |ix| {
                                try idxs.append(self.gpa, .{ .e = ix.idx, .line = ix.line });
                                node = ix.base;
                            },
                            .var_ => |v| {
                                name = v.name;
                                name_line = v.line;
                                break;
                            },
                            else => return self.failHere(),
                        }
                    }
                    std.mem.reverse(Idx, idxs.items);
                    self.advance(); // '='
                    const rhs = try self.parseExpr();
                    try self.expect(.semi);
                    return .{ .assign = .{
                        .name = name,
                        .name_line = name_line,
                        .idxs = try idxs.toOwnedSlice(self.gpa),
                        .e = rhs,
                    } };
                }
                try self.expect(.semi);
                return .{ .expr = e };
            },
        }
    }

    fn parseExpr(self: *Parser) PErr!*Expr {
        return self.parseOr();
    }

    fn parseOr(self: *Parser) PErr!*Expr {
        var l = try self.parseAnd();
        while (self.peek() == .oror) {
            const t = self.cur();
            self.advance();
            const r = try self.parseAnd();
            l = try self.newExpr(.{ .binary = .{ .op = t.kind, .l = l, .r = r, .line = t.line } });
        }
        return l;
    }

    fn parseAnd(self: *Parser) PErr!*Expr {
        var l = try self.parseEq();
        while (self.peek() == .andand) {
            const t = self.cur();
            self.advance();
            const r = try self.parseEq();
            l = try self.newExpr(.{ .binary = .{ .op = t.kind, .l = l, .r = r, .line = t.line } });
        }
        return l;
    }

    fn parseEq(self: *Parser) PErr!*Expr {
        var l = try self.parseRel();
        if (self.peek() == .eqeq or self.peek() == .neq) {
            const t = self.cur();
            self.advance();
            const r = try self.parseRel();
            l = try self.newExpr(.{ .binary = .{ .op = t.kind, .l = l, .r = r, .line = t.line } });
        }
        return l;
    }

    fn parseRel(self: *Parser) PErr!*Expr {
        var l = try self.parseSum();
        if (self.peek() == .lt or self.peek() == .le or self.peek() == .gt or self.peek() == .ge) {
            const t = self.cur();
            self.advance();
            const r = try self.parseSum();
            l = try self.newExpr(.{ .binary = .{ .op = t.kind, .l = l, .r = r, .line = t.line } });
        }
        return l;
    }

    fn parseSum(self: *Parser) PErr!*Expr {
        var l = try self.parseProd();
        while (self.peek() == .plus or self.peek() == .minus) {
            const t = self.cur();
            self.advance();
            const r = try self.parseProd();
            l = try self.newExpr(.{ .binary = .{ .op = t.kind, .l = l, .r = r, .line = t.line } });
        }
        return l;
    }

    fn parseProd(self: *Parser) PErr!*Expr {
        var l = try self.parseUnary();
        while (self.peek() == .star or self.peek() == .slash or self.peek() == .percent) {
            const t = self.cur();
            self.advance();
            const r = try self.parseUnary();
            l = try self.newExpr(.{ .binary = .{ .op = t.kind, .l = l, .r = r, .line = t.line } });
        }
        return l;
    }

    fn parseUnary(self: *Parser) PErr!*Expr {
        const t = self.cur();
        if (t.kind == .minus or t.kind == .bang) {
            self.advance();
            const e = try self.parseUnary();
            return self.newExpr(.{ .unary = .{ .op = t.kind, .e = e, .line = t.line } });
        }
        return self.parsePostfix();
    }

    fn parsePostfix(self: *Parser) PErr!*Expr {
        var e = try self.parsePrimary();
        while (self.peek() == .lbrack) {
            const t = self.cur();
            self.advance();
            const idx = try self.parseExpr();
            try self.expect(.rbrack);
            e = try self.newExpr(.{ .index = .{ .base = e, .idx = idx, .line = t.line } });
        }
        return e;
    }

    fn parseArgs(self: *Parser, closer: K) PErr![]*Expr {
        var list: std.ArrayList(*Expr) = .empty;
        if (self.peek() != closer) {
            while (true) {
                const e = try self.parseExpr();
                try list.append(self.gpa, e);
                if (self.peek() == .comma) {
                    self.advance();
                    continue;
                }
                break;
            }
        }
        try self.expect(closer);
        return list.toOwnedSlice(self.gpa);
    }

    fn parsePrimary(self: *Parser) PErr!*Expr {
        const t = self.cur();
        switch (t.kind) {
            .int => {
                self.advance();
                return self.newExpr(.{ .int = t.ival });
            },
            .ident => {
                self.advance();
                if (self.peek() == .lparen) {
                    self.advance();
                    const args = try self.parseArgs(.rparen);
                    return self.newExpr(.{ .call = .{ .name = t.text, .line = t.line, .args = args } });
                }
                return self.newExpr(.{ .var_ = .{ .name = t.text, .line = t.line } });
            },
            .kw_array, .kw_len => {
                self.advance();
                try self.expect(.lparen);
                const e = try self.parseExpr();
                try self.expect(.rparen);
                if (t.kind == .kw_array) {
                    return self.newExpr(.{ .new_array = .{ .e = e, .line = t.line } });
                }
                return self.newExpr(.{ .len_of = .{ .e = e, .line = t.line } });
            },
            .lparen => {
                self.advance();
                const e = try self.parseExpr();
                try self.expect(.rparen);
                return self.newExpr(.{ .paren = e });
            },
            .lbrack => {
                self.advance();
                const args = try self.parseArgs(.rbrack);
                return self.newExpr(.{ .array_lit = args });
            },
            else => return self.failHere(),
        }
    }
};

// ---------- Runtime ----------

const ArrObj = struct {
    items: []Value,
};

const Value = union(enum) {
    int: i64,
    arr: *ArrObj,
};

const Var = struct {
    name: []const u8,
    value: Value,
};

const Sig = enum { normal, brk, cont, ret };

const RErr = error{ Rt, OutOfMemory };

const Interp = struct {
    gpa: Allocator,
    funcs: []const FuncDef,
    vars: std.ArrayList(Var),
    frame_base: usize,
    depth: u32,
    ret_val: Value,
    out: std.ArrayList(u8),
    print_stack: std.ArrayList(*ArrObj),
    err_line: u32,
    err_kind: []const u8,

    fn fail(self: *Interp, line: u32, kind: []const u8) RErr {
        self.err_line = line;
        self.err_kind = kind;
        return error.Rt;
    }

    fn emit(self: *Interp, s: []const u8) RErr!void {
        try self.out.appendSlice(self.gpa, s);
    }

    fn intOf(self: *Interp, v: Value, line: u32) RErr!i64 {
        switch (v) {
            .int => |x| return x,
            .arr => return self.fail(line, "type error"),
        }
    }

    fn fit(self: *Interp, r: i128, line: u32) RErr!i64 {
        if (r < std.math.minInt(i64) or r > std.math.maxInt(i64)) return self.fail(line, "overflow");
        const r64: i64 = @intCast(r);
        return r64;
    }

    fn mkArr(self: *Interp, items: []Value) RErr!Value {
        const obj = try self.gpa.create(ArrObj);
        obj.* = .{ .items = items };
        return .{ .arr = obj };
    }

    fn lookup(self: *Interp, name: []const u8) ?usize {
        var i = self.vars.items.len;
        while (i > self.frame_base) {
            i -= 1;
            if (std.mem.eql(u8, self.vars.items[i].name, name)) return i;
        }
        return null;
    }

    fn indexGet(self: *Interp, base: Value, iv: Value, line: u32) RErr!Value {
        const a = switch (base) {
            .arr => |x| x,
            .int => return self.fail(line, "type error"),
        };
        const i = try self.intOf(iv, line);
        const n: i64 = @intCast(a.items.len);
        if (i < 0 or i >= n) return self.fail(line, "index out of range");
        const ui: usize = @intCast(i);
        return a.items[ui];
    }

    fn valEq(self: *Interp, lv: Value, rv: Value, line: u32) RErr!bool {
        switch (lv) {
            .int => |x| {
                switch (rv) {
                    .int => |y| return x == y,
                    .arr => return self.fail(line, "type error"),
                }
            },
            .arr => |x| {
                switch (rv) {
                    .arr => |y| return x == y,
                    .int => return self.fail(line, "type error"),
                }
            },
        }
    }

    fn eval(self: *Interp, e: *const Expr) RErr!Value {
        switch (e.*) {
            .int => |v| return .{ .int = v },
            .paren => |inner| return self.eval(inner),
            .var_ => |v| {
                const idx = self.lookup(v.name) orelse return self.fail(v.line, "undefined variable");
                return self.vars.items[idx].value;
            },
            .index => |ix| {
                const base = try self.eval(ix.base);
                const iv = try self.eval(ix.idx);
                return self.indexGet(base, iv, ix.line);
            },
            .call => |c| return self.call(c.name, c.line, c.args),
            .array_lit => |elems| {
                const items = try self.gpa.alloc(Value, elems.len);
                for (elems, 0..) |el, i| {
                    items[i] = try self.eval(el);
                }
                return self.mkArr(items);
            },
            .new_array => |na| {
                const v = try self.eval(na.e);
                const n = try self.intOf(v, na.line);
                if (n < 0) return self.fail(na.line, "negative size");
                const sz: usize = @intCast(n);
                const items = try self.gpa.alloc(Value, sz);
                for (items) |*it| {
                    it.* = .{ .int = 0 };
                }
                return self.mkArr(items);
            },
            .len_of => |l| {
                const v = try self.eval(l.e);
                switch (v) {
                    .arr => |a| {
                        const n: i64 = @intCast(a.items.len);
                        return .{ .int = n };
                    },
                    .int => return self.fail(l.line, "type error"),
                }
            },
            .unary => |u| {
                const x = try self.intOf(try self.eval(u.e), u.line);
                if (u.op == .minus) {
                    const r = try self.fit(-@as(i128, x), u.line);
                    return .{ .int = r };
                }
                return .{ .int = if (x == 0) 1 else 0 };
            },
            .binary => |b| {
                if (b.op == .andand) {
                    const x = try self.intOf(try self.eval(b.l), b.line);
                    if (x == 0) return .{ .int = 0 };
                    const y = try self.intOf(try self.eval(b.r), b.line);
                    return .{ .int = if (y != 0) 1 else 0 };
                }
                if (b.op == .oror) {
                    const x = try self.intOf(try self.eval(b.l), b.line);
                    if (x != 0) return .{ .int = 1 };
                    const y = try self.intOf(try self.eval(b.r), b.line);
                    return .{ .int = if (y != 0) 1 else 0 };
                }
                const lv = try self.eval(b.l);
                const rv = try self.eval(b.r);
                if (b.op == .eqeq or b.op == .neq) {
                    const eq = try self.valEq(lv, rv, b.line);
                    const res = if (b.op == .eqeq) eq else !eq;
                    return .{ .int = if (res) 1 else 0 };
                }
                const x = try self.intOf(lv, b.line);
                const y = try self.intOf(rv, b.line);
                switch (b.op) {
                    .plus => {
                        const r = try self.fit(@as(i128, x) + y, b.line);
                        return .{ .int = r };
                    },
                    .minus => {
                        const r = try self.fit(@as(i128, x) - y, b.line);
                        return .{ .int = r };
                    },
                    .star => {
                        const r = try self.fit(@as(i128, x) * y, b.line);
                        return .{ .int = r };
                    },
                    .slash => {
                        if (y == 0) return self.fail(b.line, "division by zero");
                        const q = @divTrunc(@as(i128, x), @as(i128, y));
                        const r = try self.fit(q, b.line);
                        return .{ .int = r };
                    },
                    .percent => {
                        if (y == 0) return self.fail(b.line, "division by zero");
                        const rem: i128 = @rem(@as(i128, x), @as(i128, y));
                        const r64: i64 = @intCast(rem);
                        return .{ .int = r64 };
                    },
                    .lt => return .{ .int = if (x < y) 1 else 0 },
                    .le => return .{ .int = if (x <= y) 1 else 0 },
                    .gt => return .{ .int = if (x > y) 1 else 0 },
                    .ge => return .{ .int = if (x >= y) 1 else 0 },
                    else => unreachable,
                }
            },
        }
    }

    fn call(self: *Interp, name: []const u8, line: u32, arg_exprs: []const *Expr) RErr!Value {
        var fi: ?usize = null;
        for (self.funcs, 0..) |f, i| {
            if (std.mem.eql(u8, f.name, name)) {
                fi = i;
                break;
            }
        }
        const fidx = fi orelse return self.fail(line, "undefined function");
        const f = self.funcs[fidx];
        if (f.params.len != arg_exprs.len) return self.fail(line, "wrong argument count");
        const vals = try self.gpa.alloc(Value, arg_exprs.len);
        for (arg_exprs, 0..) |a, i| {
            vals[i] = try self.eval(a);
        }
        if (self.depth >= 1000) return self.fail(line, "stack overflow");
        const saved_len = self.vars.items.len;
        const saved_base = self.frame_base;
        self.frame_base = saved_len;
        for (f.params, vals) |pn, v| {
            try self.vars.append(self.gpa, .{ .name = pn, .value = v });
        }
        self.depth += 1;
        const sig = try self.execBlock(f.body);
        self.depth -= 1;
        self.vars.items = self.vars.items[0..saved_len];
        self.frame_base = saved_base;
        if (sig == .ret) return self.ret_val;
        return .{ .int = 0 };
    }

    fn execBlock(self: *Interp, stmts: []const Stmt) RErr!Sig {
        const saved = self.vars.items.len;
        defer self.vars.items = self.vars.items[0..saved];
        for (stmts) |*s| {
            const sig = try self.exec(s);
            if (sig != .normal) return sig;
        }
        return .normal;
    }

    fn execAssign(self: *Interp, a: anytype) RErr!Sig {
        const vi = self.lookup(a.name) orelse return self.fail(a.name_line, "undefined variable");
        if (a.idxs.len == 0) {
            const v = try self.eval(a.e);
            self.vars.items[vi].value = v;
            return .normal;
        }
        var cur = self.vars.items[vi].value;
        const n = a.idxs.len;
        for (a.idxs[0 .. n - 1]) |ix| {
            const iv = try self.eval(ix.e);
            cur = try self.indexGet(cur, iv, ix.line);
        }
        const last = a.idxs[n - 1];
        const iv = try self.eval(last.e);
        const v = try self.eval(a.e);
        const arr = switch (cur) {
            .arr => |x| x,
            .int => return self.fail(last.line, "type error"),
        };
        const i = try self.intOf(iv, last.line);
        const len: i64 = @intCast(arr.items.len);
        if (i < 0 or i >= len) return self.fail(last.line, "index out of range");
        const ui: usize = @intCast(i);
        arr.items[ui] = v;
        return .normal;
    }

    fn exec(self: *Interp, s: *const Stmt) RErr!Sig {
        switch (s.*) {
            .let_ => |l| {
                const v = try self.eval(l.e);
                try self.vars.append(self.gpa, .{ .name = l.name, .value = v });
                return .normal;
            },
            .assign => |a| return self.execAssign(a),
            .expr => |e| {
                _ = try self.eval(e);
                return .normal;
            },
            .print => |e| {
                const v = try self.eval(e);
                try self.writeValue(v);
                try self.emit("\n");
                return .normal;
            },
            .if_ => |i| {
                const c = try self.eval(i.cond);
                const x = try self.intOf(c, i.line);
                if (x != 0) return self.execBlock(i.then_);
                if (i.else_) |eb| return self.execBlock(eb);
                return .normal;
            },
            .while_ => |w| {
                while (true) {
                    const c = try self.eval(w.cond);
                    const x = try self.intOf(c, w.line);
                    if (x == 0) break;
                    const sig = try self.execBlock(w.body);
                    if (sig == .brk) break;
                    if (sig == .ret) return .ret;
                }
                return .normal;
            },
            .brk => return .brk,
            .cont => return .cont,
            .ret => |re| {
                if (re) |e| {
                    self.ret_val = try self.eval(e);
                } else {
                    self.ret_val = .{ .int = 0 };
                }
                return .ret;
            },
            .block => |b| return self.execBlock(b),
        }
    }

    fn writeValue(self: *Interp, v: Value) RErr!void {
        switch (v) {
            .int => |x| {
                var buf: [32]u8 = undefined;
                const s = std.fmt.bufPrint(&buf, "{d}", .{x}) catch unreachable;
                try self.emit(s);
            },
            .arr => |a| {
                for (self.print_stack.items) |p| {
                    if (p == a) {
                        try self.emit("[...]");
                        return;
                    }
                }
                try self.print_stack.append(self.gpa, a);
                try self.emit("[");
                for (a.items, 0..) |el, i| {
                    if (i > 0) try self.emit(", ");
                    try self.writeValue(el);
                }
                try self.emit("]");
                _ = self.print_stack.pop();
            },
        }
    }

    fn runTop(self: *Interp, stmts: []const Stmt) RErr!void {
        for (stmts) |*s| {
            _ = try self.exec(s);
        }
    }
};

// ---------- Driver ----------

const Ctx = struct {
    gpa: Allocator,
    src: []const u8,
    out: std.ArrayList(u8),
};

fn runAll(ctx: *Ctx) !void {
    const gpa = ctx.gpa;
    const toks = try lex(gpa, ctx.src);
    const names = try gpa.alloc([]const u8, toks.len + 2);
    const starts = try gpa.alloc(usize, toks.len + 2);
    var p = Parser{
        .gpa = gpa,
        .toks = toks,
        .names = names,
        .starts = starts,
    };
    const prog = p.parseProgram() catch |e| switch (e) {
        error.Syntax => {
            var buf: [64]u8 = undefined;
            const s = try std.fmt.bufPrint(&buf, "SYNTAX ERROR line {d}\n", .{p.err_line});
            try ctx.out.appendSlice(gpa, s);
            return;
        },
        error.OutOfMemory => return error.OutOfMemory,
    };
    var it = Interp{
        .gpa = gpa,
        .funcs = prog.funcs,
        .vars = .empty,
        .frame_base = 0,
        .depth = 0,
        .ret_val = .{ .int = 0 },
        .out = .empty,
        .print_stack = .empty,
        .err_line = 0,
        .err_kind = "",
    };
    it.runTop(prog.stmts) catch |e| switch (e) {
        error.Rt => {
            var buf: [128]u8 = undefined;
            const s = try std.fmt.bufPrint(&buf, "RUNTIME ERROR line {d}: {s}\n", .{ it.err_line, it.err_kind });
            try it.out.appendSlice(gpa, s);
        },
        error.OutOfMemory => return error.OutOfMemory,
    };
    ctx.out = it.out;
}

fn worker(ctx: *Ctx) void {
    runAll(ctx) catch {};
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.arena.allocator();

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(gpa, .unlimited);

    var ctx = Ctx{ .gpa = gpa, .src = input, .out = .empty };
    const th = try std.Thread.spawn(.{ .stack_size = 256 * 1024 * 1024 }, worker, .{&ctx});
    th.join();

    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    const w = &fw.interface;
    try w.writeAll(ctx.out.items);
    try w.flush();
}
```