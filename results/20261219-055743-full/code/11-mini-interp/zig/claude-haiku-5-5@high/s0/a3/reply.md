The compile error came from the parameter names `kind` in `mkExpr` and `mkStmt`, which shadow the parser's `kind()` function. I renamed those parameters to `k` and left everything else unchanged.

```zig
const std = @import("std");

const Allocator = std.mem.Allocator;
var arena_state: std.heap.ArenaAllocator = undefined;
var gpa: Allocator = undefined;

fn Vec(comptime T: type) type {
    return struct {
        buf: []T,
        len: usize,

        const Self = @This();

        fn init() Self {
            return .{ .buf = gpa.alloc(T, 0) catch @panic("oom"), .len = 0 };
        }

        fn push(self: *Self, v: T) void {
            if (self.len == self.buf.len) {
                const ncap: usize = if (self.buf.len == 0) 16 else self.buf.len * 2;
                const nb = gpa.alloc(T, ncap) catch @panic("oom");
                if (self.len > 0) @memcpy(nb[0..self.len], self.buf[0..self.len]);
                self.buf = nb;
            }
            self.buf[self.len] = v;
            self.len += 1;
        }

        fn items(self: *Self) []T {
            return self.buf[0..self.len];
        }
    };
}

const Tk = enum {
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

const Token = struct { kind: Tk, line: u32, ival: i64, text: []const u8 };

const MAXI: i64 = 9223372036854775807;
const MINI: i64 = -9223372036854775808;

var toks: Vec(Token) = undefined;
var syn_line: u32 = 1;

const KW = struct { s: []const u8, k: Tk };
const kws = [_]KW{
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

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') or c == '_';
}

fn lex(src: []const u8) void {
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
        if (isDigit(c)) {
            const start = i;
            var v: i64 = 0;
            var bad = false;
            while (i < src.len and isDigit(src[i])) : (i += 1) {
                if (!bad) {
                    const d: i64 = @as(i64, src[i] - '0');
                    if (v > @divTrunc(MAXI - d, 10)) {
                        bad = true;
                    } else {
                        v = v * 10 + d;
                    }
                }
            }
            const k: Tk = if (bad) .invalid else .int;
            toks.push(.{ .kind = k, .line = line, .ival = v, .text = src[start..i] });
            continue;
        }
        if (isAlpha(c)) {
            const start = i;
            while (i < src.len and (isAlpha(src[i]) or isDigit(src[i]))) : (i += 1) {}
            const text = src[start..i];
            var k: Tk = .ident;
            for (kws) |kw| {
                if (std.mem.eql(u8, kw.s, text)) {
                    k = kw.k;
                    break;
                }
            }
            toks.push(.{ .kind = k, .line = line, .ival = 0, .text = text });
            continue;
        }
        if (i + 1 < src.len) {
            const c2 = src[i + 1];
            const two: ?Tk = if (c == '=' and c2 == '=') .eq else if (c == '!' and c2 == '=') .ne else if (c == '<' and c2 == '=') .le else if (c == '>' and c2 == '=') .ge else if (c == '&' and c2 == '&') .andand else if (c == '|' and c2 == '|') .oror else null;
            if (two) |k| {
                toks.push(.{ .kind = k, .line = line, .ival = 0, .text = src[i .. i + 2] });
                i += 2;
                continue;
            }
        }
        const one: ?Tk = switch (c) {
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
        if (one) |k| {
            toks.push(.{ .kind = k, .line = line, .ival = 0, .text = src[i .. i + 1] });
        } else {
            toks.push(.{ .kind = .invalid, .line = line, .ival = 0, .text = src[i .. i + 1] });
        }
        i += 1;
    }
}

const EK = enum { lit, var_, call, unop, binop, index, arr_lit, arr_new, len_ };

const Expr = struct {
    kind: EK,
    line: u32,
    op: Tk = .eof,
    ival: i64 = 0,
    name: []const u8 = "",
    a: ?*Expr = null,
    b: ?*Expr = null,
    args: []const *Expr = &.{},
};

const SK = enum { let, assign, expr, print, if_, while_, brk, cont, ret, block };

const Stmt = struct {
    kind: SK,
    line: u32,
    name: []const u8 = "",
    name_line: u32 = 0,
    chain: []const *Expr = &.{},
    e: ?*Expr = null,
    body: []const *Stmt = &.{},
    then_s: ?*Stmt = null,
    else_s: ?*Stmt = null,
};

const FuncDef = struct {
    name: []const u8,
    params: []const []const u8,
    body: []const *Stmt,
};

fn mkExpr(k: EK, line: u32) *Expr {
    const e = gpa.create(Expr) catch @panic("oom");
    e.* = .{ .kind = k, .line = line };
    return e;
}

fn mkStmt(k: SK, line: u32) *Stmt {
    const s = gpa.create(Stmt) catch @panic("oom");
    s.* = .{ .kind = k, .line = line };
    return s;
}

fn bin(op: Tk, l: *Expr, r: *Expr, line: u32) *Expr {
    const e = mkExpr(.binop, line);
    e.op = op;
    e.a = l;
    e.b = r;
    return e;
}

// ---------------- Parser ----------------

var p: usize = 0;
var loop_depth: u32 = 0;
var in_func: bool = false;
var scope_names: Vec([]const u8) = undefined;
var scope_starts: Vec(usize) = undefined;
var funcs: Vec(FuncDef) = undefined;
var top: Vec(*Stmt) = undefined;

const PErr = error{Syntax};

fn failAt(line: u32) PErr {
    syn_line = line;
    return error.Syntax;
}

fn kind() Tk {
    return toks.buf[p].kind;
}

fn cur() Token {
    return toks.buf[p];
}

fn advance() void {
    if (p + 1 < toks.len) p += 1;
}

fn expect(k: Tk) PErr!void {
    if (kind() != k) return failAt(cur().line);
    advance();
}

fn pushScope() void {
    scope_starts.push(scope_names.len);
}

fn popScope() void {
    const st = scope_starts.buf[scope_starts.len - 1];
    scope_starts.len -= 1;
    scope_names.len = st;
}

fn declare(name: []const u8, line: u32) PErr!void {
    const st = scope_starts.buf[scope_starts.len - 1];
    var k: usize = st;
    while (k < scope_names.len) : (k += 1) {
        if (std.mem.eql(u8, scope_names.buf[k], name)) return failAt(line);
    }
    scope_names.push(name);
}

fn parseExpr() PErr!*Expr {
    return parseOr();
}

fn parseOr() PErr!*Expr {
    var left = try parseAnd();
    while (kind() == .oror) {
        const t = cur();
        advance();
        const right = try parseAnd();
        left = bin(.oror, left, right, t.line);
    }
    return left;
}

fn parseAnd() PErr!*Expr {
    var left = try parseEquality();
    while (kind() == .andand) {
        const t = cur();
        advance();
        const right = try parseEquality();
        left = bin(.andand, left, right, t.line);
    }
    return left;
}

fn parseEquality() PErr!*Expr {
    var left = try parseRelation();
    if (kind() == .eq or kind() == .ne) {
        const t = cur();
        advance();
        const right = try parseRelation();
        left = bin(t.kind, left, right, t.line);
    }
    return left;
}

fn parseRelation() PErr!*Expr {
    var left = try parseSum();
    if (kind() == .lt or kind() == .le or kind() == .gt or kind() == .ge) {
        const t = cur();
        advance();
        const right = try parseSum();
        left = bin(t.kind, left, right, t.line);
    }
    return left;
}

fn parseSum() PErr!*Expr {
    var left = try parseProduct();
    while (kind() == .plus or kind() == .minus) {
        const t = cur();
        advance();
        const right = try parseProduct();
        left = bin(t.kind, left, right, t.line);
    }
    return left;
}

fn parseProduct() PErr!*Expr {
    var left = try parseUnary();
    while (kind() == .star or kind() == .slash or kind() == .percent) {
        const t = cur();
        advance();
        const right = try parseUnary();
        left = bin(t.kind, left, right, t.line);
    }
    return left;
}

fn parseUnary() PErr!*Expr {
    if (kind() == .minus or kind() == .bang) {
        const t = cur();
        advance();
        const operand = try parseUnary();
        const e = mkExpr(.unop, t.line);
        e.op = t.kind;
        e.a = operand;
        return e;
    }
    return parsePostfix();
}

fn parsePostfix() PErr!*Expr {
    var e = try parsePrimary();
    while (kind() == .lbrack) {
        const t = cur();
        advance();
        const idx = try parseExpr();
        try expect(.rbrack);
        const n = mkExpr(.index, t.line);
        n.a = e;
        n.b = idx;
        e = n;
    }
    return e;
}

fn parsePrimary() PErr!*Expr {
    const t = cur();
    switch (t.kind) {
        .int => {
            advance();
            const e = mkExpr(.lit, t.line);
            e.ival = t.ival;
            return e;
        },
        .ident => {
            advance();
            if (kind() == .lparen) {
                advance();
                const e = mkExpr(.call, t.line);
                e.name = t.text;
                var args = Vec(*Expr).init();
                if (kind() != .rparen) {
                    args.push(try parseExpr());
                    while (kind() == .comma) {
                        advance();
                        args.push(try parseExpr());
                    }
                }
                try expect(.rparen);
                e.args = args.items();
                return e;
            }
            const e = mkExpr(.var_, t.line);
            e.name = t.text;
            return e;
        },
        .kw_array, .kw_len => {
            advance();
            try expect(.lparen);
            const x = try parseExpr();
            try expect(.rparen);
            const e = mkExpr(if (t.kind == .kw_array) .arr_new else .len_, t.line);
            e.a = x;
            return e;
        },
        .lparen => {
            advance();
            const x = try parseExpr();
            try expect(.rparen);
            return x;
        },
        .lbrack => {
            advance();
            const e = mkExpr(.arr_lit, t.line);
            var args = Vec(*Expr).init();
            if (kind() != .rbrack) {
                args.push(try parseExpr());
                while (kind() == .comma) {
                    advance();
                    args.push(try parseExpr());
                }
            }
            try expect(.rbrack);
            e.args = args.items();
            return e;
        },
        else => return failAt(t.line),
    }
}

fn isChain(e: *Expr) bool {
    var n = e;
    while (n.kind == .index) n = n.a.?;
    return n.kind == .var_;
}

fn parseBlock() PErr!*Stmt {
    const t = cur();
    try expect(.lbrace);
    pushScope();
    var list = Vec(*Stmt).init();
    while (kind() != .rbrace) {
        list.push(try parseStatement());
    }
    popScope();
    advance();
    const s = mkStmt(.block, t.line);
    s.body = list.items();
    return s;
}

fn parseIf() PErr!*Stmt {
    const t = cur();
    advance();
    try expect(.lparen);
    const c = try parseExpr();
    try expect(.rparen);
    const then_b = try parseBlock();
    var els: ?*Stmt = null;
    if (kind() == .kw_else) {
        advance();
        if (kind() == .lbrace) {
            els = try parseBlock();
        } else if (kind() == .kw_if) {
            els = try parseIf();
        } else {
            return failAt(cur().line);
        }
    }
    const s = mkStmt(.if_, t.line);
    s.e = c;
    s.then_s = then_b;
    s.else_s = els;
    return s;
}

fn parseStatement() PErr!*Stmt {
    const t = cur();
    switch (t.kind) {
        .kw_let => {
            advance();
            const nt = cur();
            if (nt.kind != .ident) return failAt(nt.line);
            advance();
            try declare(nt.text, nt.line);
            try expect(.assign);
            const e = try parseExpr();
            try expect(.semi);
            const s = mkStmt(.let, t.line);
            s.name = nt.text;
            s.e = e;
            return s;
        },
        .kw_print => {
            advance();
            const e = try parseExpr();
            try expect(.semi);
            const s = mkStmt(.print, t.line);
            s.e = e;
            return s;
        },
        .kw_if => return parseIf(),
        .kw_while => {
            advance();
            try expect(.lparen);
            const c = try parseExpr();
            try expect(.rparen);
            loop_depth += 1;
            const body = try parseBlock();
            loop_depth -= 1;
            const s = mkStmt(.while_, t.line);
            s.e = c;
            s.then_s = body;
            return s;
        },
        .kw_break => {
            if (loop_depth == 0) return failAt(t.line);
            advance();
            try expect(.semi);
            return mkStmt(.brk, t.line);
        },
        .kw_continue => {
            if (loop_depth == 0) return failAt(t.line);
            advance();
            try expect(.semi);
            return mkStmt(.cont, t.line);
        },
        .kw_return => {
            if (!in_func) return failAt(t.line);
            advance();
            var re: ?*Expr = null;
            if (kind() != .semi) re = try parseExpr();
            try expect(.semi);
            const s = mkStmt(.ret, t.line);
            s.e = re;
            return s;
        },
        .lbrace => return parseBlock(),
        else => {
            const e = try parseExpr();
            if (kind() == .assign) {
                if (t.kind != .ident or !isChain(e)) return failAt(cur().line);
                advance();
                const val = try parseExpr();
                try expect(.semi);
                var chain = Vec(*Expr).init();
                var node = e;
                while (node.kind == .index) {
                    chain.push(node);
                    node = node.a.?;
                }
                // reverse chain into source order
                const items = chain.items();
                var lo: usize = 0;
                var hi: usize = items.len;
                while (hi > 0 and lo < hi - 1) {
                    const tmp = items[lo];
                    items[lo] = items[hi - 1];
                    items[hi - 1] = tmp;
                    lo += 1;
                    hi -= 1;
                }
                const s = mkStmt(.assign, t.line);
                s.name = node.name;
                s.name_line = node.line;
                s.chain = items;
                s.e = val;
                return s;
            }
            try expect(.semi);
            const s = mkStmt(.expr, t.line);
            s.e = e;
            return s;
        },
    }
}

fn parseFuncDef() PErr!void {
    advance();
    const nt = cur();
    if (nt.kind != .ident) return failAt(nt.line);
    for (funcs.buf[0..funcs.len]) |f| {
        if (std.mem.eql(u8, f.name, nt.text)) return failAt(nt.line);
    }
    advance();
    try expect(.lparen);
    pushScope();
    var params = Vec([]const u8).init();
    if (kind() != .rparen) {
        while (true) {
            const pt = cur();
            if (pt.kind != .ident) return failAt(pt.line);
            try declare(pt.text, pt.line);
            params.push(pt.text);
            advance();
            if (kind() == .comma) {
                advance();
            } else {
                break;
            }
        }
    }
    try expect(.rparen);
    try expect(.lbrace);
    const saved_loop = loop_depth;
    const saved_in = in_func;
    loop_depth = 0;
    in_func = true;
    var list = Vec(*Stmt).init();
    while (kind() != .rbrace) {
        list.push(try parseStatement());
    }
    loop_depth = saved_loop;
    in_func = saved_in;
    popScope();
    advance();
    funcs.push(.{ .name = nt.text, .params = params.items(), .body = list.items() });
}

fn parseProgram() PErr!void {
    while (kind() != .eof) {
        if (kind() == .kw_fn) {
            try parseFuncDef();
        } else {
            top.push(try parseStatement());
        }
    }
}

// ---------------- Runtime ----------------

const Err = error{RT};
var rt_line: u32 = 0;
var rt_kind: []const u8 = "";

const Arr = struct { items: []Value };
const Value = union(enum) { int: i64, arr: *Arr };
const Var = struct { name: []const u8, value: Value };

var vars: Vec(Var) = undefined;
var frame_base: usize = 0;
var call_depth: u32 = 0;
var ret_val: Value = .{ .int = 0 };
var out: Vec(u8) = undefined;
var pstack: Vec(*Arr) = undefined;
var inbuf: Vec(u8) = undefined;

fn rtErr(line: u32, k: []const u8) Err {
    rt_line = line;
    rt_kind = k;
    return error.RT;
}

fn b2i(b: bool) i64 {
    return if (b) 1 else 0;
}

fn asInt(v: Value, line: u32) Err!i64 {
    return switch (v) {
        .int => |x| x,
        .arr => return rtErr(line, "type error"),
    };
}

fn newArr(items: []Value) *Arr {
    const a = gpa.create(Arr) catch @panic("oom");
    a.* = .{ .items = items };
    return a;
}

fn indexInto(base: Value, idx: Value, line: u32) Err!Value {
    const arr = switch (base) {
        .arr => |a| a,
        .int => return rtErr(line, "type error"),
    };
    const i = switch (idx) {
        .int => |x| x,
        .arr => return rtErr(line, "type error"),
    };
    if (i < 0 or i >= @as(i64, @intCast(arr.items.len))) return rtErr(line, "index out of range");
    return arr.items[@intCast(i)];
}

fn findVar(name: []const u8) ?usize {
    var i = vars.len;
    while (i > frame_base) {
        i -= 1;
        if (std.mem.eql(u8, vars.buf[i].name, name)) return i;
    }
    return null;
}

fn findFunc(name: []const u8) ?usize {
    for (funcs.buf[0..funcs.len], 0..) |f, k| {
        if (std.mem.eql(u8, f.name, name)) return k;
    }
    return null;
}

fn evalBin(e: *Expr) Err!Value {
    if (e.op == .andand) {
        const l = try eval(e.a.?);
        const x = try asInt(l, e.line);
        if (x == 0) return .{ .int = 0 };
        const r = try eval(e.b.?);
        const y = try asInt(r, e.line);
        return .{ .int = b2i(y != 0) };
    }
    if (e.op == .oror) {
        const l = try eval(e.a.?);
        const x = try asInt(l, e.line);
        if (x != 0) return .{ .int = 1 };
        const r = try eval(e.b.?);
        const y = try asInt(r, e.line);
        return .{ .int = b2i(y != 0) };
    }
    const l = try eval(e.a.?);
    const r = try eval(e.b.?);
    if (e.op == .eq or e.op == .ne) {
        const same: bool = switch (l) {
            .int => |x| switch (r) {
                .int => |y| x == y,
                .arr => return rtErr(e.line, "type error"),
            },
            .arr => |x| switch (r) {
                .arr => |y| x == y,
                .int => return rtErr(e.line, "type error"),
            },
        };
        const res = if (e.op == .eq) same else !same;
        return .{ .int = b2i(res) };
    }
    const x = try asInt(l, e.line);
    const y = try asInt(r, e.line);
    switch (e.op) {
        .plus => {
            const t = @addWithOverflow(x, y);
            if (t[1] != 0) return rtErr(e.line, "overflow");
            return .{ .int = t[0] };
        },
        .minus => {
            const t = @subWithOverflow(x, y);
            if (t[1] != 0) return rtErr(e.line, "overflow");
            return .{ .int = t[0] };
        },
        .star => {
            const t = @mulWithOverflow(x, y);
            if (t[1] != 0) return rtErr(e.line, "overflow");
            return .{ .int = t[0] };
        },
        .slash, .percent => {
            if (y == 0) return rtErr(e.line, "division by zero");
            if (y == -1) {
                if (e.op == .percent) return .{ .int = 0 };
                if (x == MINI) return rtErr(e.line, "overflow");
                return .{ .int = -x };
            }
            if (e.op == .slash) return .{ .int = @divTrunc(x, y) };
            return .{ .int = @rem(x, y) };
        },
        .lt => return .{ .int = b2i(x < y) },
        .le => return .{ .int = b2i(x <= y) },
        .gt => return .{ .int = b2i(x > y) },
        .ge => return .{ .int = b2i(x >= y) },
        else => unreachable,
    }
}

fn eval(e: *Expr) Err!Value {
    switch (e.kind) {
        .lit => return .{ .int = e.ival },
        .var_ => {
            const idx = findVar(e.name) orelse return rtErr(e.line, "undefined variable");
            return vars.buf[idx].value;
        },
        .call => return evalCall(e),
        .unop => {
            const x = try asInt(try eval(e.a.?), e.line);
            if (e.op == .minus) {
                if (x == MINI) return rtErr(e.line, "overflow");
                return .{ .int = -x };
            }
            return .{ .int = b2i(x == 0) };
        },
        .binop => return evalBin(e),
        .index => {
            const base = try eval(e.a.?);
            const iv = try eval(e.b.?);
            return indexInto(base, iv, e.line);
        },
        .arr_lit => {
            const s = gpa.alloc(Value, e.args.len) catch @panic("oom");
            for (e.args, 0..) |a, k| {
                s[k] = try eval(a);
            }
            return .{ .arr = newArr(s) };
        },
        .arr_new => {
            const n = try asInt(try eval(e.a.?), e.line);
            if (n < 0) return rtErr(e.line, "negative size");
            const cnt: usize = @intCast(n);
            const s = gpa.alloc(Value, cnt) catch @panic("oom");
            for (s) |*x| x.* = .{ .int = 0 };
            return .{ .arr = newArr(s) };
        },
        .len_ => {
            const v = try eval(e.a.?);
            switch (v) {
                .arr => |a| return .{ .int = @intCast(a.items.len) },
                .int => return rtErr(e.line, "type error"),
            }
        },
    }
}

fn evalCall(e: *Expr) Err!Value {
    const fi = findFunc(e.name) orelse return rtErr(e.line, "undefined function");
    const fd = funcs.buf[fi];
    if (e.args.len != fd.params.len) return rtErr(e.line, "wrong argument count");
    const base = vars.len;
    for (e.args) |a| {
        const v = try eval(a);
        vars.push(.{ .name = "", .value = v });
    }
    if (call_depth >= 1000) return rtErr(e.line, "stack overflow");
    for (fd.params, 0..) |pn, k| {
        vars.buf[base + k].name = pn;
    }
    const saved = frame_base;
    frame_base = base;
    call_depth += 1;
    const st = try execList(fd.body);
    call_depth -= 1;
    frame_base = saved;
    vars.len = base;
    if (st == .ret) return ret_val;
    return .{ .int = 0 };
}

const Status = enum { normal, brk, cont, ret };

fn execList(list: []const *Stmt) Err!Status {
    for (list) |s| {
        const st = try exec(s);
        if (st != .normal) return st;
    }
    return .normal;
}

fn execBlock(s: *Stmt) Err!Status {
    const mark = vars.len;
    const st = try execList(s.body);
    vars.len = mark;
    return st;
}

fn execAssign(s: *Stmt) Err!void {
    const idx = findVar(s.name) orelse return rtErr(s.name_line, "undefined variable");
    if (s.chain.len == 0) {
        const v = try eval(s.e.?);
        vars.buf[idx].value = v;
        return;
    }
    var cur_v: Value = vars.buf[idx].value;
    const n = s.chain.len;
    for (s.chain[0 .. n - 1]) |node| {
        const iv = try eval(node.b.?);
        cur_v = try indexInto(cur_v, iv, node.line);
    }
    const last = s.chain[n - 1];
    const ik = try eval(last.b.?);
    const v = try eval(s.e.?);
    const arr = switch (cur_v) {
        .arr => |a| a,
        .int => return rtErr(last.line, "type error"),
    };
    const i = switch (ik) {
        .int => |x| x,
        .arr => return rtErr(last.line, "type error"),
    };
    if (i < 0 or i >= @as(i64, @intCast(arr.items.len))) return rtErr(last.line, "index out of range");
    arr.items[@intCast(i)] = v;
}

fn exec(s: *Stmt) Err!Status {
    switch (s.kind) {
        .let => {
            const v = try eval(s.e.?);
            vars.push(.{ .name = s.name, .value = v });
            return .normal;
        },
        .assign => {
            try execAssign(s);
            return .normal;
        },
        .expr => {
            _ = try eval(s.e.?);
            return .normal;
        },
        .print => {
            const v = try eval(s.e.?);
            printValue(v);
            emit("\n");
            return .normal;
        },
        .if_ => {
            const c = try eval(s.e.?);
            const x = try asInt(c, s.line);
            if (x != 0) return exec(s.then_s.?);
            if (s.else_s) |es| return exec(es);
            return .normal;
        },
        .while_ => {
            while (true) {
                const c = try eval(s.e.?);
                const x = try asInt(c, s.line);
                if (x == 0) break;
                const st = try exec(s.then_s.?);
                if (st == .brk) break;
                if (st == .ret) return .ret;
            }
            return .normal;
        },
        .brk => return .brk,
        .cont => return .cont,
        .ret => {
            var v: Value = .{ .int = 0 };
            if (s.e) |x| {
                v = try eval(x);
            }
            ret_val = v;
            return .ret;
        },
        .block => return execBlock(s),
    }
}

// ---------------- Output ----------------

fn emit(str: []const u8) void {
    for (str) |c| out.push(c);
}

fn emitInt(x: i64) void {
    var digits: [24]u8 = undefined;
    var n: usize = 0;
    var m: u64 = if (x < 0) @as(u64, @intCast(-(x + 1))) + 1 else @as(u64, @intCast(x));
    if (m == 0) {
        digits[n] = '0';
        n += 1;
    }
    while (m > 0) : (m /= 10) {
        digits[n] = '0' + @as(u8, @intCast(m % 10));
        n += 1;
    }
    if (x < 0) emit("-");
    var k: usize = n;
    while (k > 0) {
        k -= 1;
        out.push(digits[k]);
    }
}

fn inStack(a: *Arr) bool {
    for (pstack.buf[0..pstack.len]) |x| {
        if (x == a) return true;
    }
    return false;
}

fn printArr(a: *Arr) void {
    pstack.push(a);
    emit("[");
    for (a.items, 0..) |it, k| {
        if (k > 0) emit(", ");
        switch (it) {
            .int => |x| emitInt(x),
            .arr => |b| {
                if (inStack(b)) {
                    emit("[...]");
                } else {
                    printArr(b);
                }
            },
        }
    }
    emit("]");
    pstack.len -= 1;
}

fn printValue(v: Value) void {
    switch (v) {
        .int => |x| emitInt(x),
        .arr => |a| printArr(a),
    }
}

fn readInput() void {
    var chunk: [65536]u8 = undefined;
    while (true) {
        const rc = std.os.linux.read(0, &chunk, chunk.len);
        const sres: isize = @bitCast(rc);
        if (sres <= 0) break;
        const n: usize = @intCast(sres);
        var k: usize = 0;
        while (k < n) : (k += 1) {
            inbuf.push(chunk[k]);
        }
    }
}

fn flush() void {
    var off: usize = 0;
    while (off < out.len) {
        const rc = std.os.linux.write(1, out.buf.ptr + off, out.len - off);
        const sres: isize = @bitCast(rc);
        if (sres <= 0) break;
        off += @as(usize, @intCast(sres));
    }
}

pub fn main() void {
    arena_state = std.heap.ArenaAllocator.init(std.heap.page_allocator);
    gpa = arena_state.allocator();
    toks = Vec(Token).init();
    vars = Vec(Var).init();
    out = Vec(u8).init();
    pstack = Vec(*Arr).init();
    inbuf = Vec(u8).init();
    funcs = Vec(FuncDef).init();
    top = Vec(*Stmt).init();
    scope_names = Vec([]const u8).init();
    scope_starts = Vec(usize).init();

    readInput();
    lex(inbuf.items());
    const last_line: u32 = if (toks.len > 0) toks.buf[toks.len - 1].line else 1;
    toks.push(.{ .kind = .eof, .line = last_line, .ival = 0, .text = "" });
    scope_starts.push(0);

    parseProgram() catch {
        emit("SYNTAX ERROR line ");
        emitInt(syn_line);
        emit("\n");
        flush();
        return;
    };

    _ = execList(top.items()) catch {
        emit("RUNTIME ERROR line ");
        emitInt(rt_line);
        emit(": ");
        emit(rt_kind);
        emit("\n");
        flush();
        return;
    };
    flush();
}
```