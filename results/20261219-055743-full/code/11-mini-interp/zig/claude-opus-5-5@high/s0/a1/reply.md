The program checks the whole input first. It tokenizes, then parses with a recursive-descent parser that also applies the static rules. If that passes, it runs the syntax tree directly. It has not been compiled or run here.

- **Syntax errors.** The parser reads tokens left to right and stops at the first token that cannot continue a valid program, which is the error token. An invalid token stops lexing and always becomes that error token. At end of input, the error line is the line of the last real token.
- **Assignment targets.** An identifier statement is parsed as an expression first. If `=` follows, the expression must be a plain variable with zero or more indexes and no parentheses. Otherwise the error is reported at the `=`.
- **Variables and scopes.** Variables live on one stack. Each block remembers the stack height on entry and cuts back to it on exit. A name lookup searches downward only as far as the start of the current function call, so a function never sees its caller's or top-level variables.
- **Call stack.** The interpreter runs on a thread with a 256 MB stack, so recursion up to the 1000-call limit cannot overflow the native stack. If thread creation fails, it runs directly instead.
- **Standard-library use.** Input and output use raw Linux `read`/`write` calls, and memory comes from a small bump allocator over `page_allocator`. This keeps reliance on standard-library APIs that change between Zig versions to a minimum.

```zig
const std = @import("std");
const linux = std.os.linux;

// ---------- memory ----------
var chunk_ptr: [*]u8 = undefined;
var chunk_len: usize = 0;
var chunk_used: usize = 0;

fn rawAlloc(size: usize, alignment: usize) [*]u8 {
    var base = @intFromPtr(chunk_ptr);
    var start: usize = 0;
    if (chunk_len != 0) {
        start = ((base + chunk_used + alignment - 1) & ~(alignment - 1)) - base;
    }
    if (chunk_len == 0 or start + size > chunk_len) {
        const cs = @max(size + 64, @as(usize, 1 << 22));
        const mem = std.heap.page_allocator.alloc(u8, cs) catch @panic("oom");
        chunk_ptr = mem.ptr;
        chunk_len = cs;
        chunk_used = 0;
        base = @intFromPtr(chunk_ptr);
        start = ((base + alignment - 1) & ~(alignment - 1)) - base;
    }
    chunk_used = start + size;
    return chunk_ptr + start;
}

fn allocN(comptime T: type, n: usize) []T {
    const p = rawAlloc(@sizeOf(T) * n, @alignOf(T));
    const tp: [*]T = @ptrCast(@alignCast(p));
    return tp[0..n];
}

fn create(comptime T: type) *T {
    return &allocN(T, 1)[0];
}

fn List(comptime T: type) type {
    return struct {
        ptr: [*]T = undefined,
        len: usize = 0,
        cap: usize = 0,
        const Self = @This();
        fn append(self: *Self, x: T) void {
            if (self.len == self.cap) {
                const nc = if (self.cap == 0) 8 else self.cap * 2;
                const nb = allocN(T, nc);
                if (self.len > 0) @memcpy(nb[0..self.len], self.ptr[0..self.len]);
                self.ptr = nb.ptr;
                self.cap = nc;
            }
            self.ptr[self.len] = x;
            self.len += 1;
        }
        fn appendSlice(self: *Self, xs: []const T) void {
            for (xs) |x| self.append(x);
        }
        fn items(self: *const Self) []T {
            return self.ptr[0..self.len];
        }
    };
}

// ---------- tokens ----------
const Tk = enum { int, ident, kw_fn, kw_let, kw_if, kw_else, kw_while, kw_break, kw_continue, kw_return, kw_print, kw_array, kw_len, plus, minus, star, slash, percent, eqeq, neq, lt, le, gt, ge, andand, oror, bang, assign, lparen, rparen, lbrack, rbrack, lbrace, rbrace, comma, semi, invalid, eof };
const Token = struct { kind: Tk, line: u32, ival: i64 = 0, name: u32 = 0 };

const KW = struct { s: []const u8, k: Tk };
const kws = [_]KW{
    .{ .s = "fn", .k = .kw_fn },       .{ .s = "let", .k = .kw_let },
    .{ .s = "if", .k = .kw_if },       .{ .s = "else", .k = .kw_else },
    .{ .s = "while", .k = .kw_while }, .{ .s = "break", .k = .kw_break },
    .{ .s = "continue", .k = .kw_continue }, .{ .s = "return", .k = .kw_return },
    .{ .s = "print", .k = .kw_print }, .{ .s = "array", .k = .kw_array },
    .{ .s = "len", .k = .kw_len },
};

var toks: List(Token) = .{};
var names: List([]const u8) = .{};

fn intern(w: []const u8) u32 {
    for (names.items(), 0..) |n, i| {
        if (std.mem.eql(u8, n, w)) return @intCast(i);
    }
    names.append(w);
    return @intCast(names.len - 1);
}

fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') or c == '_';
}
fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

const maxI64: u64 = 9223372036854775807;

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
        if (c == ' ' or c == '\t') {
            i += 1;
            continue;
        }
        if (c == '#') {
            while (i < src.len and src[i] != '\n') i += 1;
            continue;
        }
        if (isDigit(c)) {
            var v: u64 = 0;
            var big = false;
            while (i < src.len and isDigit(src[i])) {
                const m = @mulWithOverflow(v, @as(u64, 10));
                if (m[1] != 0) big = true;
                const a = @addWithOverflow(m[0], @as(u64, src[i] - '0'));
                if (a[1] != 0) big = true;
                v = a[0];
                i += 1;
            }
            if (big or v > maxI64) {
                toks.append(.{ .kind = .invalid, .line = line });
                return;
            }
            toks.append(.{ .kind = .int, .line = line, .ival = @intCast(v) });
            continue;
        }
        if (isAlpha(c)) {
            const st = i;
            while (i < src.len and (isAlpha(src[i]) or isDigit(src[i]))) i += 1;
            const w = src[st..i];
            var kind: Tk = .ident;
            for (kws) |kw| {
                if (std.mem.eql(u8, kw.s, w)) {
                    kind = kw.k;
                    break;
                }
            }
            if (kind == .ident) {
                toks.append(.{ .kind = .ident, .line = line, .name = intern(w) });
            } else {
                toks.append(.{ .kind = kind, .line = line });
            }
            continue;
        }
        const nx: u8 = if (i + 1 < src.len) src[i + 1] else 0;
        var k: Tk = .invalid;
        var w: usize = 1;
        switch (c) {
            '+' => k = .plus,
            '-' => k = .minus,
            '*' => k = .star,
            '/' => k = .slash,
            '%' => k = .percent,
            '=' => {
                if (nx == '=') {
                    k = .eqeq;
                    w = 2;
                } else k = .assign;
            },
            '!' => {
                if (nx == '=') {
                    k = .neq;
                    w = 2;
                } else k = .bang;
            },
            '<' => {
                if (nx == '=') {
                    k = .le;
                    w = 2;
                } else k = .lt;
            },
            '>' => {
                if (nx == '=') {
                    k = .ge;
                    w = 2;
                } else k = .gt;
            },
            '&' => {
                if (nx == '&') {
                    k = .andand;
                    w = 2;
                }
            },
            '|' => {
                if (nx == '|') {
                    k = .oror;
                    w = 2;
                }
            },
            '(' => k = .lparen,
            ')' => k = .rparen,
            '[' => k = .lbrack,
            ']' => k = .rbrack,
            '{' => k = .lbrace,
            '}' => k = .rbrace,
            ',' => k = .comma,
            ';' => k = .semi,
            else => {},
        }
        toks.append(.{ .kind = k, .line = line });
        if (k == .invalid) return;
        i += w;
    }
}

// ---------- AST ----------
const Value = union(enum) { int: i64, arr: *Arr };
const Arr = struct { items: []Value };

const EK = enum { int, vref, call, arr_new, len, arr_lit, index, neg, not, bin };
const BinOp = enum { add, sub, mul, div, mod, eq, ne, lt, le, gt, ge, and_, or_ };
const Expr = struct {
    kind: EK,
    line: u32,
    paren: bool = false,
    ival: i64 = 0,
    name: u32 = 0,
    op: BinOp = .add,
    a: *Expr = undefined,
    b: *Expr = undefined,
    list: []const *Expr = &.{},
};
const SK = enum { let, assign, expr, print, if_, while_, brk, cont, ret, block };
const Stmt = struct {
    kind: SK,
    line: u32,
    name: u32 = 0,
    e: ?*Expr = null,
    idxs: []const *Expr = &.{},
    body: []const *Stmt = &.{},
    else_: ?*Stmt = null,
};
const Func = struct { name: u32, params: []const u32, body: []const *Stmt };

// ---------- parser ----------
var pos: usize = 0;
var syn_line: u32 = 0;
const SynErr = error{Syn};
var decl: List(u32) = .{};
var scope_mark: usize = 0;
var loop_depth: u32 = 0;
var in_func: bool = false;
var funcs: []?*Func = undefined;
var top: List(*Stmt) = .{};

fn cur() Token {
    return toks.ptr[pos];
}
fn fail(line: u32) SynErr {
    syn_line = line;
    return error.Syn;
}
fn expect(k: Tk) SynErr!Token {
    const t = cur();
    if (t.kind != k) return fail(t.line);
    pos += 1;
    return t;
}
fn newExpr(kind: EK, line: u32) *Expr {
    const e = create(Expr);
    e.* = .{ .kind = kind, .line = line };
    return e;
}
fn mkBin(op: BinOp, l: *Expr, r: *Expr, line: u32) *Expr {
    const e = newExpr(.bin, line);
    e.op = op;
    e.a = l;
    e.b = r;
    return e;
}

fn parseExpr() SynErr!*Expr {
    var l = try parseAnd();
    while (cur().kind == .oror) {
        const t = cur();
        pos += 1;
        const r = try parseAnd();
        l = mkBin(.or_, l, r, t.line);
    }
    return l;
}
fn parseAnd() SynErr!*Expr {
    var l = try parseEq();
    while (cur().kind == .andand) {
        const t = cur();
        pos += 1;
        const r = try parseEq();
        l = mkBin(.and_, l, r, t.line);
    }
    return l;
}
fn parseEq() SynErr!*Expr {
    var l = try parseRel();
    const t = cur();
    if (t.kind == .eqeq or t.kind == .neq) {
        pos += 1;
        const r = try parseRel();
        l = mkBin(if (t.kind == .eqeq) .eq else .ne, l, r, t.line);
    }
    return l;
}
fn parseRel() SynErr!*Expr {
    var l = try parseSum();
    const t = cur();
    var op: ?BinOp = null;
    switch (t.kind) {
        .lt => op = .lt,
        .le => op = .le,
        .gt => op = .gt,
        .ge => op = .ge,
        else => {},
    }
    if (op) |o| {
        pos += 1;
        const r = try parseSum();
        l = mkBin(o, l, r, t.line);
    }
    return l;
}
fn parseSum() SynErr!*Expr {
    var l = try parseProd();
    while (cur().kind == .plus or cur().kind == .minus) {
        const t = cur();
        pos += 1;
        const r = try parseProd();
        l = mkBin(if (t.kind == .plus) .add else .sub, l, r, t.line);
    }
    return l;
}
fn parseProd() SynErr!*Expr {
    var l = try parseUnary();
    while (cur().kind == .star or cur().kind == .slash or cur().kind == .percent) {
        const t = cur();
        pos += 1;
        const r = try parseUnary();
        const op: BinOp = switch (t.kind) {
            .star => .mul,
            .slash => .div,
            else => .mod,
        };
        l = mkBin(op, l, r, t.line);
    }
    return l;
}
fn parseUnary() SynErr!*Expr {
    const t = cur();
    if (t.kind == .minus or t.kind == .bang) {
        pos += 1;
        const o = try parseUnary();
        const e = newExpr(if (t.kind == .minus) .neg else .not, t.line);
        e.a = o;
        return e;
    }
    return parsePostfix();
}
fn parsePostfix() SynErr!*Expr {
    var e = try parsePrimary();
    while (cur().kind == .lbrack) {
        const t = cur();
        pos += 1;
        const i = try parseExpr();
        _ = try expect(.rbrack);
        const n = newExpr(.index, t.line);
        n.a = e;
        n.b = i;
        e = n;
    }
    return e;
}
fn parseArgs(close: Tk) SynErr![]const *Expr {
    var l: List(*Expr) = .{};
    if (cur().kind == close) {
        pos += 1;
        return l.items();
    }
    while (true) {
        l.append(try parseExpr());
        if (cur().kind == .comma) {
            pos += 1;
            continue;
        }
        _ = try expect(close);
        return l.items();
    }
}
fn parsePrimary() SynErr!*Expr {
    const t = cur();
    switch (t.kind) {
        .int => {
            pos += 1;
            const e = newExpr(.int, t.line);
            e.ival = t.ival;
            return e;
        },
        .ident => {
            pos += 1;
            if (cur().kind == .lparen) {
                pos += 1;
                const e = newExpr(.call, t.line);
                e.name = t.name;
                e.list = try parseArgs(.rparen);
                return e;
            }
            const e = newExpr(.vref, t.line);
            e.name = t.name;
            return e;
        },
        .kw_array, .kw_len => {
            pos += 1;
            _ = try expect(.lparen);
            const inner = try parseExpr();
            _ = try expect(.rparen);
            const e = newExpr(if (t.kind == .kw_array) .arr_new else .len, t.line);
            e.a = inner;
            return e;
        },
        .lparen => {
            pos += 1;
            const e = try parseExpr();
            _ = try expect(.rparen);
            e.paren = true;
            return e;
        },
        .lbrack => {
            pos += 1;
            const e = newExpr(.arr_lit, t.line);
            e.list = try parseArgs(.rbrack);
            return e;
        },
        else => return fail(t.line),
    }
}

fn isTarget(e: *Expr) bool {
    var x = e;
    while (true) {
        if (x.paren) return false;
        switch (x.kind) {
            .vref => return true,
            .index => x = x.a,
            else => return false,
        }
    }
}

fn parseBlock(params: []const u32) SynErr![]const *Stmt {
    _ = try expect(.lbrace);
    const old = scope_mark;
    scope_mark = decl.len;
    for (params) |p| decl.append(p);
    var list: List(*Stmt) = .{};
    while (cur().kind != .rbrace) {
        if (cur().kind == .eof) return fail(cur().line);
        list.append(try parseStmt());
    }
    pos += 1;
    decl.len = scope_mark;
    scope_mark = old;
    return list.items();
}

fn parseIf() SynErr!*Stmt {
    const t = cur();
    pos += 1;
    const s = create(Stmt);
    s.* = .{ .kind = .if_, .line = t.line };
    _ = try expect(.lparen);
    s.e = try parseExpr();
    _ = try expect(.rparen);
    s.body = try parseBlock(&.{});
    if (cur().kind == .kw_else) {
        pos += 1;
        if (cur().kind == .kw_if) {
            s.else_ = try parseIf();
        } else if (cur().kind == .lbrace) {
            const b = create(Stmt);
            b.* = .{ .kind = .block, .line = cur().line };
            b.body = try parseBlock(&.{});
            s.else_ = b;
        } else return fail(cur().line);
    }
    return s;
}

fn parseStmt() SynErr!*Stmt {
    const t = cur();
    if (t.kind == .kw_if) return parseIf();
    const s = create(Stmt);
    s.* = .{ .kind = .expr, .line = t.line };
    switch (t.kind) {
        .kw_let => {
            pos += 1;
            const nt = try expect(.ident);
            for (decl.items()[scope_mark..]) |n| {
                if (n == nt.name) return fail(nt.line);
            }
            decl.append(nt.name);
            _ = try expect(.assign);
            s.kind = .let;
            s.name = nt.name;
            s.e = try parseExpr();
            _ = try expect(.semi);
        },
        .kw_print => {
            pos += 1;
            s.kind = .print;
            s.e = try parseExpr();
            _ = try expect(.semi);
        },
        .kw_while => {
            pos += 1;
            _ = try expect(.lparen);
            s.e = try parseExpr();
            _ = try expect(.rparen);
            loop_depth += 1;
            s.body = try parseBlock(&.{});
            loop_depth -= 1;
            s.kind = .while_;
        },
        .kw_break, .kw_continue => {
            if (loop_depth == 0) return fail(t.line);
            pos += 1;
            _ = try expect(.semi);
            s.kind = if (t.kind == .kw_break) .brk else .cont;
        },
        .kw_return => {
            if (!in_func) return fail(t.line);
            pos += 1;
            s.kind = .ret;
            if (cur().kind == .semi) {
                pos += 1;
            } else {
                s.e = try parseExpr();
                _ = try expect(.semi);
            }
        },
        .lbrace => {
            s.kind = .block;
            s.body = try parseBlock(&.{});
        },
        else => {
            const e = try parseExpr();
            if (cur().kind == .assign) {
                const at = cur();
                if (!isTarget(e)) return fail(at.line);
                pos += 1;
                var chain: List(*Expr) = .{};
                var x = e;
                while (x.kind == .index) {
                    chain.append(x);
                    x = x.a;
                }
                const it = chain.items();
                var lo: usize = 0;
                var hi: usize = it.len;
                while (lo + 1 < hi) {
                    hi -= 1;
                    const tmp = it[lo];
                    it[lo] = it[hi];
                    it[hi] = tmp;
                    lo += 1;
                }
                s.kind = .assign;
                s.name = x.name;
                s.line = x.line;
                s.idxs = it;
                s.e = try parseExpr();
                _ = try expect(.semi);
            } else {
                _ = try expect(.semi);
                s.kind = .expr;
                s.e = e;
            }
        },
    }
    return s;
}

fn parseFunc() SynErr!void {
    pos += 1;
    const nt = try expect(.ident);
    if (funcs[nt.name] != null) return fail(nt.line);
    const f = create(Func);
    f.* = .{ .name = nt.name, .params = &.{}, .body = &.{} };
    funcs[nt.name] = f;
    _ = try expect(.lparen);
    var ps: List(u32) = .{};
    if (cur().kind == .ident) {
        while (true) {
            const p = try expect(.ident);
            for (ps.items()) |q| {
                if (q == p.name) return fail(p.line);
            }
            ps.append(p.name);
            if (cur().kind == .comma) {
                pos += 1;
                continue;
            }
            break;
        }
    }
    _ = try expect(.rparen);
    in_func = true;
    f.params = ps.items();
    f.body = try parseBlock(f.params);
    in_func = false;
}

fn parseProgram() SynErr!void {
    scope_mark = 0;
    while (cur().kind != .eof) {
        if (cur().kind == .kw_fn) {
            try parseFunc();
        } else {
            top.append(try parseStmt());
        }
    }
}

// ---------- runtime ----------
const RtErr = error{Rt};
var rt_line: u32 = 0;
var rt_kind: []const u8 = "";
fn rtFail(line: u32, kind: []const u8) RtErr {
    rt_line = line;
    rt_kind = kind;
    return error.Rt;
}

const Var = struct { name: u32, val: Value };
var vars: List(Var) = .{};
var frame_base: usize = 0;
var argstack: List(Value) = .{};
var depth: u32 = 0;
var ret_val: Value = Value{ .int = 0 };
var out: List(u8) = .{};
var pstack: List(*Arr) = .{};

const Flow = enum { normal, brk, cont, ret };

fn iv(x: i64) Value {
    return Value{ .int = x };
}

fn lookup(name: u32) ?usize {
    var i = vars.len;
    while (i > frame_base) {
        i -= 1;
        if (vars.ptr[i].name == name) return i;
    }
    return null;
}

fn asInt(v: Value, line: u32) RtErr!i64 {
    switch (v) {
        .int => |x| return x,
        .arr => return rtFail(line, "type error"),
    }
}

fn indexVal(a: Value, i: Value, line: u32) RtErr!Value {
    const arr = switch (a) {
        .arr => |x| x,
        .int => return rtFail(line, "type error"),
    };
    const idx = switch (i) {
        .int => |x| x,
        .arr => return rtFail(line, "type error"),
    };
    if (idx < 0) return rtFail(line, "index out of range");
    const u: u64 = @intCast(idx);
    if (u >= arr.items.len) return rtFail(line, "index out of range");
    return arr.items[@intCast(u)];
}

fn evalBin(e: *const Expr) RtErr!Value {
    const op = e.op;
    if (op == .and_ or op == .or_) {
        const av = try asInt(try eval(e.a), e.line);
        if (op == .and_ and av == 0) return iv(0);
        if (op == .or_ and av != 0) return iv(1);
        const bv = try asInt(try eval(e.b), e.line);
        return iv(if (bv != 0) 1 else 0);
    }
    const a = try eval(e.a);
    const b = try eval(e.b);
    if (op == .eq or op == .ne) {
        var same: bool = false;
        switch (a) {
            .int => |x| switch (b) {
                .int => |y| same = x == y,
                .arr => return rtFail(e.line, "type error"),
            },
            .arr => |x| switch (b) {
                .arr => |y| same = x == y,
                .int => return rtFail(e.line, "type error"),
            },
        }
        const res = if (op == .eq) same else !same;
        return iv(if (res) 1 else 0);
    }
    const x = try asInt(a, e.line);
    const y = try asInt(b, e.line);
    switch (op) {
        .add => {
            const r = @addWithOverflow(x, y);
            if (r[1] != 0) return rtFail(e.line, "overflow");
            return iv(r[0]);
        },
        .sub => {
            const r = @subWithOverflow(x, y);
            if (r[1] != 0) return rtFail(e.line, "overflow");
            return iv(r[0]);
        },
        .mul => {
            const r = @mulWithOverflow(x, y);
            if (r[1] != 0) return rtFail(e.line, "overflow");
            return iv(r[0]);
        },
        .div => {
            if (y == 0) return rtFail(e.line, "division by zero");
            if (x == std.math.minInt(i64) and y == -1) return rtFail(e.line, "overflow");
            return iv(@divTrunc(x, y));
        },
        .mod => {
            if (y == 0) return rtFail(e.line, "division by zero");
            if (y == -1) return iv(0);
            return iv(@rem(x, y));
        },
        .lt => return iv(if (x < y) 1 else 0),
        .le => return iv(if (x <= y) 1 else 0),
        .gt => return iv(if (x > y) 1 else 0),
        .ge => return iv(if (x >= y) 1 else 0),
        else => unreachable,
    }
}

fn callFn(e: *const Expr) RtErr!Value {
    const f = funcs[e.name] orelse return rtFail(e.line, "undefined function");
    if (f.params.len != e.list.len) return rtFail(e.line, "wrong argument count");
    const start = argstack.len;
    for (e.list) |a| {
        const v = try eval(a);
        argstack.append(v);
    }
    if (depth >= 1000) return rtFail(e.line, "stack overflow");
    depth += 1;
    const old_base = frame_base;
    const base = vars.len;
    for (f.params, 0..) |p, i| vars.append(.{ .name = p, .val = argstack.ptr[start + i] });
    argstack.len = start;
    frame_base = base;
    const r = try execStmts(f.body);
    const result = if (r == .ret) ret_val else iv(0);
    vars.len = base;
    frame_base = old_base;
    depth -= 1;
    return result;
}

fn eval(e: *const Expr) RtErr!Value {
    switch (e.kind) {
        .int => return iv(e.ival),
        .vref => {
            const i = lookup(e.name) orelse return rtFail(e.line, "undefined variable");
            return vars.ptr[i].val;
        },
        .call => return callFn(e),
        .arr_new => {
            const v = try eval(e.a);
            const n = try asInt(v, e.line);
            if (n < 0) return rtFail(e.line, "negative size");
            const items = allocN(Value, @intCast(n));
            for (items) |*it| it.* = iv(0);
            const arr = create(Arr);
            arr.* = .{ .items = items };
            return Value{ .arr = arr };
        },
        .len => {
            const v = try eval(e.a);
            switch (v) {
                .arr => |a| return iv(@intCast(a.items.len)),
                .int => return rtFail(e.line, "type error"),
            }
        },
        .arr_lit => {
            const items = allocN(Value, e.list.len);
            for (e.list, 0..) |x, i| items[i] = try eval(x);
            const arr = create(Arr);
            arr.* = .{ .items = items };
            return Value{ .arr = arr };
        },
        .index => {
            const a = try eval(e.a);
            const i = try eval(e.b);
            return indexVal(a, i, e.line);
        },
        .neg => {
            const x = try asInt(try eval(e.a), e.line);
            if (x == std.math.minInt(i64)) return rtFail(e.line, "overflow");
            return iv(-x);
        },
        .not => {
            const x = try asInt(try eval(e.a), e.line);
            return iv(if (x == 0) 1 else 0);
        },
        .bin => return evalBin(e),
    }
}

fn outStr(s: []const u8) void {
    out.appendSlice(s);
}

fn writeInt(x: i64) void {
    var buf: [24]u8 = undefined;
    var i: usize = buf.len;
    var u: u64 = if (x < 0) @bitCast(-%x) else @intCast(x);
    if (u == 0) {
        i -= 1;
        buf[i] = '0';
    }
    while (u > 0) {
        i -= 1;
        buf[i] = @intCast('0' + u % 10);
        u /= 10;
    }
    if (x < 0) {
        i -= 1;
        buf[i] = '-';
    }
    outStr(buf[i..]);
}

fn printVal(v: Value) void {
    switch (v) {
        .int => |x| writeInt(x),
        .arr => |a| {
            for (pstack.items()) |p| {
                if (p == a) {
                    outStr("[...]");
                    return;
                }
            }
            pstack.append(a);
            outStr("[");
            for (a.items, 0..) |it, i| {
                if (i > 0) outStr(", ");
                printVal(it);
            }
            outStr("]");
            pstack.len -= 1;
        },
    }
}

fn execStmts(list: []const *Stmt) RtErr!Flow {
    for (list) |s| {
        const r = try exec(s);
        if (r != .normal) return r;
    }
    return .normal;
}

fn execBlock(list: []const *Stmt) RtErr!Flow {
    const mark = vars.len;
    const r = try execStmts(list);
    vars.len = mark;
    return r;
}

fn exec(s: *const Stmt) RtErr!Flow {
    switch (s.kind) {
        .let => {
            const v = try eval(s.e.?);
            vars.append(.{ .name = s.name, .val = v });
        },
        .assign => {
            const vi = lookup(s.name) orelse return rtFail(s.line, "undefined variable");
            if (s.idxs.len == 0) {
                const v = try eval(s.e.?);
                vars.ptr[vi].val = v;
            } else {
                var curv = vars.ptr[vi].val;
                const n = s.idxs.len;
                for (s.idxs[0 .. n - 1]) |ix| {
                    const ivv = try eval(ix.b);
                    curv = try indexVal(curv, ivv, ix.line);
                }
                const last = s.idxs[n - 1];
                const ivv = try eval(last.b);
                const v = try eval(s.e.?);
                const arr = switch (curv) {
                    .arr => |x| x,
                    .int => return rtFail(last.line, "type error"),
                };
                const idx = switch (ivv) {
                    .int => |x| x,
                    .arr => return rtFail(last.line, "type error"),
                };
                if (idx < 0) return rtFail(last.line, "index out of range");
                const u: u64 = @intCast(idx);
                if (u >= arr.items.len) return rtFail(last.line, "index out of range");
                arr.items[@intCast(u)] = v;
            }
        },
        .expr => {
            _ = try eval(s.e.?);
        },
        .print => {
            const v = try eval(s.e.?);
            printVal(v);
            outStr("\n");
        },
        .if_ => {
            const c = try asInt(try eval(s.e.?), s.line);
            if (c != 0) {
                return execBlock(s.body);
            } else if (s.else_) |el| {
                return exec(el);
            }
        },
        .while_ => {
            while (true) {
                const c = try asInt(try eval(s.e.?), s.line);
                if (c == 0) break;
                const r = try execBlock(s.body);
                switch (r) {
                    .brk => break,
                    .ret => return .ret,
                    else => {},
                }
            }
        },
        .brk => return .brk,
        .cont => return .cont,
        .ret => {
            ret_val = if (s.e) |e| try eval(e) else iv(0);
            return .ret;
        },
        .block => return execBlock(s.body),
    }
    return .normal;
}

fn flush() void {
    var off: usize = 0;
    const b = out.items();
    while (off < b.len) {
        const rc = linux.write(1, b.ptr + off, b.len - off);
        const sv: isize = @bitCast(rc);
        if (sv <= 0) break;
        off += rc;
    }
}

fn run() void {
    const cap: usize = 1 << 20;
    const buf = allocN(u8, cap);
    var n: usize = 0;
    while (n < cap) {
        const rc = linux.read(0, buf.ptr + n, cap - n);
        const sv: isize = @bitCast(rc);
        if (sv <= 0) break;
        n += rc;
    }
    const src = buf[0..n];
    lex(src);
    const ll: u32 = if (toks.len > 0) toks.ptr[toks.len - 1].line else 1;
    toks.append(.{ .kind = .eof, .line = ll });
    funcs = allocN(?*Func, names.len + 1);
    for (funcs) |*f| f.* = null;
    parseProgram() catch {
        outStr("SYNTAX ERROR line ");
        writeInt(@intCast(syn_line));
        outStr("\n");
        flush();
        return;
    };
    if (execStmts(top.items())) |_| {} else |_| {
        outStr("RUNTIME ERROR line ");
        writeInt(@intCast(rt_line));
        outStr(": ");
        outStr(rt_kind);
        outStr("\n");
    }
    flush();
}

pub fn main() void {
    if (@hasDecl(std.Thread, "spawn")) {
        const th = std.Thread.spawn(.{ .stack_size = 256 * 1024 * 1024 }, run, .{}) catch {
            run();
            return;
        };
        th.join();
    } else {
        run();
    }
}
```