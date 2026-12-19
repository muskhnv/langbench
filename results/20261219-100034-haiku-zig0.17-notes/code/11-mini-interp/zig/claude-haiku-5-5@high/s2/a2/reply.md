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
    text: []const u8,
    val: i64,
};

const BinOp = enum { add, sub, mul, div, mod, eq, ne, lt, le, gt, ge, and_, or_ };
const UnOp = enum { neg, not };

const EK = union(enum) {
    lit: i64,
    var_: []const u8,
    index: struct { base: *Expr, idx: *Expr },
    bin: struct { op: BinOp, l: *Expr, r: *Expr },
    un: struct { op: UnOp, e: *Expr },
    call: struct { name: []const u8, args: []*Expr },
    arr_lit: []*Expr,
    arr_new: *Expr,
    len: *Expr,
    paren: *Expr,
};

const Expr = struct {
    line: u32,
    kind: EK,
};

const IdxRef = struct { line: u32, idx: *Expr };

const SK = union(enum) {
    let: struct { name: []const u8, e: *Expr },
    assign: struct { name: []const u8, var_line: u32, chain: []IdxRef, rhs: *Expr },
    expr: *Expr,
    print: *Expr,
    if_: struct { cond: *Expr, then_b: []Stmt, else_b: ?[]Stmt },
    while_: struct { cond: *Expr, body: []Stmt },
    break_,
    continue_,
    ret: ?*Expr,
    block: []Stmt,
};

const Stmt = struct {
    line: u32,
    kind: SK,
};

const FuncDef = struct {
    name: []const u8,
    params: [][]const u8,
    body: []Stmt,
};

const PErr = error{ Syntax, OutOfMemory };

const Parser = struct {
    toks: []const Tok,
    pos: usize = 0,
    eof_line: u32,
    gpa: Allocator,
    funcs: std.StringHashMapUnmanaged(*FuncDef) = .empty,
    names: std.ArrayList([]const u8) = .empty,
    block_mark: usize = 0,
    loop_depth: u32 = 0,
    fn_depth: u32 = 0,
    top: std.ArrayList(Stmt) = .empty,
    err_line: u32 = 0,

    fn cur(self: *Parser) Tok {
        if (self.pos < self.toks.len) return self.toks[self.pos];
        return .{ .kind = .eof, .line = self.eof_line, .text = "", .val = 0 };
    }

    fn adv(self: *Parser) void {
        self.pos += 1;
    }

    fn bad(self: *Parser, t: Tok) PErr {
        self.err_line = t.line;
        return error.Syntax;
    }

    fn expect(self: *Parser, k: TK) PErr!void {
        const t = self.cur();
        if (t.kind != k) return self.bad(t);
        self.adv();
    }

    fn mk(self: *Parser, line: u32, kind: EK) PErr!*Expr {
        const e = try self.gpa.create(Expr);
        e.* = .{ .line = line, .kind = kind };
        return e;
    }

    fn parseExpr(self: *Parser) PErr!*Expr {
        return self.parseOr();
    }

    fn parseOr(self: *Parser) PErr!*Expr {
        var l = try self.parseAnd();
        while (self.cur().kind == .oror) {
            const t = self.cur();
            self.adv();
            const r = try self.parseAnd();
            l = try self.mk(t.line, .{ .bin = .{ .op = .or_, .l = l, .r = r } });
        }
        return l;
    }

    fn parseAnd(self: *Parser) PErr!*Expr {
        var l = try self.parseEquality();
        while (self.cur().kind == .andand) {
            const t = self.cur();
            self.adv();
            const r = try self.parseEquality();
            l = try self.mk(t.line, .{ .bin = .{ .op = .and_, .l = l, .r = r } });
        }
        return l;
    }

    fn parseEquality(self: *Parser) PErr!*Expr {
        const l = try self.parseRelation();
        const t = self.cur();
        if (t.kind == .eq or t.kind == .ne) {
            self.adv();
            const r = try self.parseRelation();
            const op: BinOp = if (t.kind == .eq) .eq else .ne;
            return self.mk(t.line, .{ .bin = .{ .op = op, .l = l, .r = r } });
        }
        return l;
    }

    fn parseRelation(self: *Parser) PErr!*Expr {
        const l = try self.parseSum();
        const t = self.cur();
        if (t.kind == .lt or t.kind == .le or t.kind == .gt or t.kind == .ge) {
            self.adv();
            const r = try self.parseSum();
            const op: BinOp = switch (t.kind) {
                .lt => .lt,
                .le => .le,
                .gt => .gt,
                else => .ge,
            };
            return self.mk(t.line, .{ .bin = .{ .op = op, .l = l, .r = r } });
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
            l = try self.mk(t.line, .{ .bin = .{ .op = op, .l = l, .r = r } });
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
            l = try self.mk(t.line, .{ .bin = .{ .op = op, .l = l, .r = r } });
        }
        return l;
    }

    fn parseUnary(self: *Parser) PErr!*Expr {
        const t = self.cur();
        if (t.kind == .minus or t.kind == .bang) {
            self.adv();
            const e = try self.parseUnary();
            const op: UnOp = if (t.kind == .minus) .neg else .not;
            return self.mk(t.line, .{ .un = .{ .op = op, .e = e } });
        }
        return self.parsePostfix();
    }

    fn parsePostfix(self: *Parser) PErr!*Expr {
        var p = try self.parsePrimary();
        while (self.cur().kind == .lbrack) {
            const t = self.cur();
            self.adv();
            const idx = try self.parseExpr();
            try self.expect(.rbrack);
            p = try self.mk(t.line, .{ .index = .{ .base = p, .idx = idx } });
        }
        return p;
    }

    fn parseArgs(self: *Parser, close: TK) PErr![]*Expr {
        var list: std.ArrayList(*Expr) = .empty;
        if (self.cur().kind != close) {
            while (true) {
                const x = try self.parseExpr();
                try list.append(self.gpa, x);
                if (self.cur().kind == .comma) {
                    self.adv();
                } else break;
            }
        }
        try self.expect(close);
        return list.toOwnedSlice(self.gpa);
    }

    fn parsePrimary(self: *Parser) PErr!*Expr {
        const t = self.cur();
        switch (t.kind) {
            .int => {
                self.adv();
                return self.mk(t.line, .{ .lit = t.val });
            },
            .ident => {
                self.adv();
                if (self.cur().kind == .lparen) {
                    self.adv();
                    const args = try self.parseArgs(.rparen);
                    return self.mk(t.line, .{ .call = .{ .name = t.text, .args = args } });
                }
                return self.mk(t.line, .{ .var_ = t.text });
            },
            .kw_array, .kw_len => {
                self.adv();
                try self.expect(.lparen);
                const x = try self.parseExpr();
                try self.expect(.rparen);
                const k: EK = if (t.kind == .kw_array) .{ .arr_new = x } else .{ .len = x };
                return self.mk(t.line, k);
            },
            .lparen => {
                self.adv();
                const x = try self.parseExpr();
                try self.expect(.rparen);
                return self.mk(t.line, .{ .paren = x });
            },
            .lbrack => {
                self.adv();
                const items = try self.parseArgs(.rbrack);
                return self.mk(t.line, .{ .arr_lit = items });
            },
            else => return self.bad(t),
        }
    }

    fn parseBlock(self: *Parser, start: usize) PErr![]Stmt {
        try self.expect(.lbrace);
        const saved = self.block_mark;
        self.block_mark = start;
        var list: std.ArrayList(Stmt) = .empty;
        while (true) {
            const t = self.cur();
            if (t.kind == .rbrace) break;
            if (t.kind == .eof) return self.bad(t);
            const s = try self.parseStatement();
            try list.append(self.gpa, s);
        }
        self.adv();
        self.names.shrinkRetainingCapacity(start);
        self.block_mark = saved;
        return list.toOwnedSlice(self.gpa);
    }

    fn parseIf(self: *Parser) PErr!Stmt {
        const t = self.cur();
        self.adv();
        try self.expect(.lparen);
        const c = try self.parseExpr();
        try self.expect(.rparen);
        const then_b = try self.parseBlock(self.names.items.len);
        var else_b: ?[]Stmt = null;
        if (self.cur().kind == .kw_else) {
            self.adv();
            const nt = self.cur();
            if (nt.kind == .kw_if) {
                const s = try self.parseIf();
                const arr = try self.gpa.alloc(Stmt, 1);
                arr[0] = s;
                else_b = arr;
            } else if (nt.kind == .lbrace) {
                else_b = try self.parseBlock(self.names.items.len);
            } else return self.bad(nt);
        }
        return .{ .line = t.line, .kind = .{ .if_ = .{ .cond = c, .then_b = then_b, .else_b = else_b } } };
    }

    fn parseStatement(self: *Parser) PErr!Stmt {
        const t = self.cur();
        switch (t.kind) {
            .kw_let => {
                self.adv();
                const nt = self.cur();
                if (nt.kind != .ident) return self.bad(nt);
                for (self.names.items[self.block_mark..]) |n| {
                    if (std.mem.eql(u8, n, nt.text)) return self.bad(nt);
                }
                self.adv();
                try self.expect(.assign);
                const e = try self.parseExpr();
                try self.expect(.semi);
                try self.names.append(self.gpa, nt.text);
                return .{ .line = t.line, .kind = .{ .let = .{ .name = nt.text, .e = e } } };
            },
            .kw_print => {
                self.adv();
                const e = try self.parseExpr();
                try self.expect(.semi);
                return .{ .line = t.line, .kind = .{ .print = e } };
            },
            .kw_if => return self.parseIf(),
            .kw_while => {
                self.adv();
                try self.expect(.lparen);
                const c = try self.parseExpr();
                try self.expect(.rparen);
                self.loop_depth += 1;
                const body = try self.parseBlock(self.names.items.len);
                self.loop_depth -= 1;
                return .{ .line = t.line, .kind = .{ .while_ = .{ .cond = c, .body = body } } };
            },
            .kw_break => {
                if (self.loop_depth == 0) return self.bad(t);
                self.adv();
                try self.expect(.semi);
                return .{ .line = t.line, .kind = .break_ };
            },
            .kw_continue => {
                if (self.loop_depth == 0) return self.bad(t);
                self.adv();
                try self.expect(.semi);
                return .{ .line = t.line, .kind = .continue_ };
            },
            .kw_return => {
                if (self.fn_depth == 0) return self.bad(t);
                self.adv();
                var e: ?*Expr = null;
                if (self.cur().kind != .semi) e = try self.parseExpr();
                try self.expect(.semi);
                return .{ .line = t.line, .kind = .{ .ret = e } };
            },
            .lbrace => {
                const body = try self.parseBlock(self.names.items.len);
                return .{ .line = t.line, .kind = .{ .block = body } };
            },
            else => {
                const e = try self.parseExpr();
                if (self.cur().kind == .assign) {
                    const at = self.cur();
                    var refs: std.ArrayList(IdxRef) = .empty;
                    var node = e;
                    while (true) {
                        switch (node.kind) {
                            .index => |ix| {
                                try refs.append(self.gpa, .{ .line = node.line, .idx = ix.idx });
                                node = ix.base;
                            },
                            else => break,
                        }
                    }
                    var name: []const u8 = "";
                    switch (node.kind) {
                        .var_ => |n| name = n,
                        else => return self.bad(at),
                    }
                    std.mem.reverse(IdxRef, refs.items);
                    self.adv();
                    const rhs = try self.parseExpr();
                    try self.expect(.semi);
                    return .{ .line = node.line, .kind = .{ .assign = .{
                        .name = name,
                        .var_line = node.line,
                        .chain = try refs.toOwnedSlice(self.gpa),
                        .rhs = rhs,
                    } } };
                }
                try self.expect(.semi);
                return .{ .line = t.line, .kind = .{ .expr = e } };
            },
        }
    }

    fn parseFuncDef(self: *Parser) PErr!void {
        self.adv();
        const nt = self.cur();
        if (nt.kind != .ident) return self.bad(nt);
        if (self.funcs.get(nt.text) != null) return self.bad(nt);
        self.adv();
        try self.expect(.lparen);
        const mark = self.names.items.len;
        var params: std.ArrayList([]const u8) = .empty;
        if (self.cur().kind != .rparen) {
            while (true) {
                const pt = self.cur();
                if (pt.kind != .ident) return self.bad(pt);
                for (self.names.items[mark..]) |n| {
                    if (std.mem.eql(u8, n, pt.text)) return self.bad(pt);
                }
                try self.names.append(self.gpa, pt.text);
                try params.append(self.gpa, pt.text);
                self.adv();
                if (self.cur().kind == .comma) {
                    self.adv();
                } else break;
            }
        }
        try self.expect(.rparen);
        const saved_loop = self.loop_depth;
        self.loop_depth = 0;
        self.fn_depth += 1;
        const body = try self.parseBlock(mark);
        self.fn_depth -= 1;
        self.loop_depth = saved_loop;
        const fd = try self.gpa.create(FuncDef);
        fd.* = .{ .name = nt.text, .params = try params.toOwnedSlice(self.gpa), .body = body };
        try self.funcs.put(self.gpa, nt.text, fd);
    }

    fn parseProgram(self: *Parser) PErr!void {
        self.block_mark = 0;
        while (self.cur().kind != .eof) {
            if (self.cur().kind == .kw_fn) {
                try self.parseFuncDef();
            } else {
                const s = try self.parseStatement();
                try self.top.append(self.gpa, s);
            }
        }
    }
};

// ---------- Lexer ----------

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn isIdentStart(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') or c == '_';
}

fn keywordKind(s: []const u8) ?TK {
    if (std.mem.eql(u8, s, "fn")) return .kw_fn;
    if (std.mem.eql(u8, s, "let")) return .kw_let;
    if (std.mem.eql(u8, s, "if")) return .kw_if;
    if (std.mem.eql(u8, s, "else")) return .kw_else;
    if (std.mem.eql(u8, s, "while")) return .kw_while;
    if (std.mem.eql(u8, s, "break")) return .kw_break;
    if (std.mem.eql(u8, s, "continue")) return .kw_continue;
    if (std.mem.eql(u8, s, "return")) return .kw_return;
    if (std.mem.eql(u8, s, "print")) return .kw_print;
    if (std.mem.eql(u8, s, "array")) return .kw_array;
    if (std.mem.eql(u8, s, "len")) return .kw_len;
    return null;
}

fn twoKind(s: []const u8) ?TK {
    if (std.mem.eql(u8, s, "==")) return .eq;
    if (std.mem.eql(u8, s, "!=")) return .ne;
    if (std.mem.eql(u8, s, "<=")) return .le;
    if (std.mem.eql(u8, s, ">=")) return .ge;
    if (std.mem.eql(u8, s, "&&")) return .andand;
    if (std.mem.eql(u8, s, "||")) return .oror;
    return null;
}

fn oneKind(c: u8) ?TK {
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
        else => null,
    };
}

fn lexAll(al: Allocator, src: []const u8, toks: *std.ArrayList(Tok)) !void {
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
            const text = src[start..i];
            if (std.fmt.parseInt(i64, text, 10)) |v| {
                try toks.append(al, .{ .kind = .int, .line = line, .text = text, .val = v });
            } else |_| {
                try toks.append(al, .{ .kind = .invalid, .line = line, .text = text, .val = 0 });
            }
            continue;
        }
        if (isIdentStart(c)) {
            while (i < src.len and (isIdentStart(src[i]) or isDigit(src[i]))) i += 1;
            const text = src[start..i];
            const kind: TK = keywordKind(text) orelse .ident;
            try toks.append(al, .{ .kind = kind, .line = line, .text = text, .val = 0 });
            continue;
        }
        if (i + 1 < src.len) {
            if (twoKind(src[i .. i + 2])) |k| {
                try toks.append(al, .{ .kind = k, .line = line, .text = src[i .. i + 2], .val = 0 });
                i += 2;
                continue;
            }
        }
        if (oneKind(c)) |k| {
            try toks.append(al, .{ .kind = k, .line = line, .text = src[i .. i + 1], .val = 0 });
            i += 1;
            continue;
        }
        try toks.append(al, .{ .kind = .invalid, .line = line, .text = src[i .. i + 1], .val = 0 });
        i += 1;
    }
}

// ---------- Runtime ----------

const Array = struct { items: []Value };

const Value = union(enum) {
    int: i64,
    arr: *Array,
};

const Binding = struct { name: []const u8, val: Value };

const Ctl = enum { normal, brk, cont, ret };

const E = error{ Rt, OutOfMemory };

var galloc: Allocator = undefined;
var obuf: std.ArrayList(u8) = .empty;
var vars: std.ArrayList(Binding) = .empty;
var argstack: std.ArrayList(Value) = .empty;
var pstack: std.ArrayList(*Array) = .empty;
var frame_base: usize = 0;
var call_depth: u32 = 0;
var ret_val: Value = .{ .int = 0 };
var func_table: std.StringHashMapUnmanaged(*FuncDef) = .empty;
var err_line: u32 = 0;
var err_kind: []const u8 = "";

fn rtErr(line: u32, kind: []const u8) E {
    err_line = line;
    err_kind = kind;
    return error.Rt;
}

fn emit(s: []const u8) E!void {
    try obuf.appendSlice(galloc, s);
}

fn newArr(vals: []Value) E!*Array {
    const a = try galloc.create(Array);
    a.* = .{ .items = vals };
    return a;
}

fn needInt(v: Value, line: u32) E!i64 {
    switch (v) {
        .int => |x| return x,
        .arr => return rtErr(line, "type error"),
    }
}

fn valEq(l: Value, r: Value, line: u32) E!bool {
    switch (l) {
        .int => |a| switch (r) {
            .int => |b| return a == b,
            .arr => return rtErr(line, "type error"),
        },
        .arr => |a| switch (r) {
            .arr => |b| return a == b,
            .int => return rtErr(line, "type error"),
        },
    }
}

fn indexGet(base: Value, iv: Value, line: u32) E!Value {
    const arr = switch (base) {
        .arr => |p| p,
        .int => return rtErr(line, "type error"),
    };
    const k = try needInt(iv, line);
    if (k < 0) return rtErr(line, "index out of range");
    const ku: usize = @intCast(k);
    if (ku >= arr.items.len) return rtErr(line, "index out of range");
    return arr.items[ku];
}

fn binop(op: BinOp, l: Value, r: Value, line: u32) E!Value {
    if (op == .eq or op == .ne) {
        const same = try valEq(l, r, line);
        const res = if (op == .eq) same else !same;
        return .{ .int = if (res) 1 else 0 };
    }
    const a = try needInt(l, line);
    const b = try needInt(r, line);
    switch (op) {
        .add => {
            const res = @addWithOverflow(a, b);
            if (res[1] != 0) return rtErr(line, "overflow");
            return .{ .int = res[0] };
        },
        .sub => {
            const res = @subWithOverflow(a, b);
            if (res[1] != 0) return rtErr(line, "overflow");
            return .{ .int = res[0] };
        },
        .mul => {
            const res = @mulWithOverflow(a, b);
            if (res[1] != 0) return rtErr(line, "overflow");
            return .{ .int = res[0] };
        },
        .div => {
            if (b == 0) return rtErr(line, "division by zero");
            if (a == std.math.minInt(i64) and b == -1) return rtErr(line, "overflow");
            return .{ .int = @divTrunc(a, b) };
        },
        .mod => {
            if (b == 0) return rtErr(line, "division by zero");
            if (b == -1) return .{ .int = 0 };
            return .{ .int = @rem(a, b) };
        },
        .lt => return .{ .int = if (a < b) 1 else 0 },
        .le => return .{ .int = if (a <= b) 1 else 0 },
        .gt => return .{ .int = if (a > b) 1 else 0 },
        .ge => return .{ .int = if (a >= b) 1 else 0 },
        .eq, .ne, .and_, .or_ => unreachable,
    }
}

fn findVar(name: []const u8) ?usize {
    var i = vars.items.len;
    while (i > frame_base) {
        i -= 1;
        if (std.mem.eql(u8, vars.items[i].name, name)) return i;
    }
    return null;
}

fn eval(e: *Expr) E!Value {
    switch (e.kind) {
        .lit => |v| return .{ .int = v },
        .paren => |inner| return eval(inner),
        .var_ => |name| {
            const idx = findVar(name) orelse return rtErr(e.line, "undefined variable");
            return vars.items[idx].val;
        },
        .index => |ix| {
            const base = try eval(ix.base);
            const i = try eval(ix.idx);
            return indexGet(base, i, e.line);
        },
        .bin => |b| {
            if (b.op == .and_) {
                const l = try needInt(try eval(b.l), e.line);
                if (l == 0) return .{ .int = 0 };
                const r = try needInt(try eval(b.r), e.line);
                return .{ .int = if (r != 0) 1 else 0 };
            }
            if (b.op == .or_) {
                const l = try needInt(try eval(b.l), e.line);
                if (l != 0) return .{ .int = 1 };
                const r = try needInt(try eval(b.r), e.line);
                return .{ .int = if (r != 0) 1 else 0 };
            }
            const l = try eval(b.l);
            const r = try eval(b.r);
            return binop(b.op, l, r, e.line);
        },
        .un => |u| {
            const v = try needInt(try eval(u.e), e.line);
            switch (u.op) {
                .neg => {
                    if (v == std.math.minInt(i64)) return rtErr(e.line, "overflow");
                    return .{ .int = -v };
                },
                .not => return .{ .int = if (v == 0) 1 else 0 },
            }
        },
        .call => |c| {
            const fd = func_table.get(c.name) orelse return rtErr(e.line, "undefined function");
            if (c.args.len != fd.params.len) return rtErr(e.line, "wrong argument count");
            const abase = argstack.items.len;
            for (c.args) |a| {
                const v = try eval(a);
                try argstack.append(galloc, v);
            }
            if (call_depth >= 1000) return rtErr(e.line, "stack overflow");
            return callFunc(fd, abase);
        },
        .arr_lit => |items| {
            const vals = try galloc.alloc(Value, items.len);
            for (items, 0..) |it, i| vals[i] = try eval(it);
            return .{ .arr = try newArr(vals) };
        },
        .arr_new => |x| {
            const n = try needInt(try eval(x), e.line);
            if (n < 0) return rtErr(e.line, "negative size");
            const vals = try galloc.alloc(Value, @intCast(n));
            const zero: Value = .{ .int = 0 };
            @memset(vals, zero);
            return .{ .arr = try newArr(vals) };
        },
        .len => |x| {
            const v = try eval(x);
            switch (v) {
                .arr => |a| {
                    const n: i64 = @intCast(a.items.len);
                    return .{ .int = n };
                },
                .int => return rtErr(e.line, "type error"),
            }
        },
    }
}

fn callFunc(fd: *FuncDef, abase: usize) E!Value {
    const saved_len = vars.items.len;
    const saved_base = frame_base;
    frame_base = saved_len;
    for (fd.params, 0..) |p, i| {
        try vars.append(galloc, .{ .name = p, .val = argstack.items[abase + i] });
    }
    argstack.shrinkRetainingCapacity(abase);
    call_depth += 1;
    const ctl = try execBlock(fd.body);
    call_depth -= 1;
    vars.shrinkRetainingCapacity(saved_len);
    frame_base = saved_base;
    if (ctl == .ret) return ret_val;
    return .{ .int = 0 };
}

fn execAssign(name: []const u8, var_line: u32, chain: []IdxRef, rhs: *Expr) E!void {
    const idx = findVar(name) orelse return rtErr(var_line, "undefined variable");
    if (chain.len == 0) {
        const v = try eval(rhs);
        vars.items[idx].val = v;
        return;
    }
    var cv = vars.items[idx].val;
    for (chain[0 .. chain.len - 1]) |ref| {
        const i = try eval(ref.idx);
        cv = try indexGet(cv, i, ref.line);
    }
    const last = chain[chain.len - 1];
    const ik = try eval(last.idx);
    const v = try eval(rhs);
    const arr = switch (cv) {
        .arr => |p| p,
        .int => return rtErr(last.line, "type error"),
    };
    const k = try needInt(ik, last.line);
    if (k < 0) return rtErr(last.line, "index out of range");
    const ku: usize = @intCast(k);
    if (ku >= arr.items.len) return rtErr(last.line, "index out of range");
    arr.items[ku] = v;
}

fn printArr(a: *Array) E!void {
    for (pstack.items) |p| {
        if (p == a) return emit("[...]");
    }
    try pstack.append(galloc, a);
    try emit("[");
    for (a.items, 0..) |it, i| {
        if (i > 0) try emit(", ");
        try printValue(it);
    }
    try emit("]");
    pstack.shrinkRetainingCapacity(pstack.items.len - 1);
}

fn printValue(v: Value) E!void {
    switch (v) {
        .int => |x| {
            var buf: [24]u8 = undefined;
            const s = std.fmt.bufPrint(&buf, "{d}", .{x}) catch unreachable;
            try emit(s);
        },
        .arr => |a| try printArr(a),
    }
}

fn execBlock(stmts: []Stmt) E!Ctl {
    const mark = vars.items.len;
    for (stmts) |*s| {
        const c = try execStmt(s);
        if (c != .normal) {
            vars.shrinkRetainingCapacity(mark);
            return c;
        }
    }
    vars.shrinkRetainingCapacity(mark);
    return .normal;
}

fn execStmt(s: *const Stmt) E!Ctl {
    switch (s.kind) {
        .let => |l| {
            const v = try eval(l.e);
            try vars.append(galloc, .{ .name = l.name, .val = v });
            return .normal;
        },
        .assign => |a| {
            try execAssign(a.name, a.var_line, a.chain, a.rhs);
            return .normal;
        },
        .expr => |e| {
            _ = try eval(e);
            return .normal;
        },
        .print => |e| {
            const v = try eval(e);
            try printValue(v);
            try emit("\n");
            return .normal;
        },
        .if_ => |f| {
            const c = try needInt(try eval(f.cond), s.line);
            if (c != 0) return execBlock(f.then_b);
            if (f.else_b) |eb| return execBlock(eb);
            return .normal;
        },
        .while_ => |w| {
            while (true) {
                const c = try needInt(try eval(w.cond), s.line);
                if (c == 0) break;
                const ctl = try execBlock(w.body);
                if (ctl == .brk) break;
                if (ctl == .ret) return .ret;
            }
            return .normal;
        },
        .break_ => return .brk,
        .continue_ => return .cont,
        .ret => |re| {
            if (re) |x| {
                ret_val = try eval(x);
            } else {
                ret_val = .{ .int = 0 };
            }
            return .ret;
        },
        .block => |b| return execBlock(b),
    }
}

fn writeOut(io: std.Io, bytes: []const u8) !void {
    var wbuf: [4096]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    try fw.interface.writeAll(bytes);
    try fw.interface.flush();
}

fn runAll(al: Allocator, io: std.Io, input: []const u8) void {
    galloc = al;
    var toks: std.ArrayList(Tok) = .empty;
    lexAll(al, input, &toks) catch return;
    const eof_line: u32 = if (toks.items.len > 0) toks.items[toks.items.len - 1].line else 1;
    var p = Parser{ .toks = toks.items, .eof_line = eof_line, .gpa = al };
    p.parseProgram() catch |err| {
        switch (err) {
            error.Syntax => {
                var buf: [64]u8 = undefined;
                const s = std.fmt.bufPrint(&buf, "SYNTAX ERROR line {d}\n", .{p.err_line}) catch unreachable;
                writeOut(io, s) catch {};
            },
            error.OutOfMemory => {},
        }
        return;
    };
    func_table = p.funcs;
    frame_base = 0;
    var failed = false;
    for (p.top.items) |*s| {
        _ = execStmt(s) catch |err| {
            if (err == error.Rt) {
                var buf: [256]u8 = undefined;
                const msg = std.fmt.bufPrint(&buf, "RUNTIME ERROR line {d}: {s}\n", .{ err_line, err_kind }) catch unreachable;
                emit(msg) catch {};
            }
            failed = true;
            break;
        };
    }
    _ = failed;
    writeOut(io, obuf.items) catch {};
}

const Ctx = struct {
    al: Allocator,
    io: std.Io,
    input: []const u8,
};

fn worker(ctx: *Ctx) void {
    runAll(ctx.al, ctx.io, ctx.input);
}

pub fn main(init: std.process.Init) !void {
    const alloc = init.arena.allocator();
    const io = init.io;
    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(alloc, .unlimited);
    var ctx = Ctx{ .al = alloc, .io = io, .input = input };
    const th = std.Thread.spawn(.{ .stack_size = 256 * 1024 * 1024 }, worker, .{&ctx}) catch {
        runAll(alloc, io, input);
        return;
    };
    th.join();
}
```