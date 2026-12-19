The interpreter checks the whole program first, then runs it.

**Lexing.** Tokens are read greedily, longest match first. An integer literal above `i64` max becomes an invalid token, and lexing stops at the first invalid token. A final EOF token carries the line of the last real token, so a program that ends too early reports that line.

**Parsing and static checks.** The parser is recursive descent with one token of lookahead. It stops at the first token it cannot accept, which is exactly the spec's "error token". The static rules are checked as each token is read, so the earliest violation wins:
- `break`/`continue` outside a loop, and `return` outside a function, fail at the keyword.
- A duplicate function name or parameter fails at that name.
- A duplicate `let` in the same block fails at the name after `let`.
- `fn` inside a block fails at `fn`.

**Assignment.** A statement starting with an identifier is parsed as an expression first. If `=` follows, that expression must be a variable with zero or more indexes. Otherwise the error is at the `=`.

**Running.** The interpreter walks the tree directly.
- Variables live on one stack with scope marks. Lookup searches downward only to the current call's base, so functions never see top-level or caller variables.
- Arrays are shared references.
- Overflow and the other runtime errors are checked in the order the spec gives, each reported at its token's line.
- When printing, arrays currently being printed are tracked so cycles show as `[...]`.

**Deep recursion.** The interpreter runs on a thread with a 256 MB stack, so 1000 nested calls cannot overflow the native stack.

```zig
const std = @import("std");
const linux = std.os.linux;
const pa = std.heap.page_allocator;
const NONE: u32 = 0xFFFF_FFFF;

fn oom() noreturn {
    std.process.exit(1);
}

fn Vec(comptime T: type) type {
    return struct {
        const Self = @This();
        ptr: [*]T = undefined,
        cap: usize = 0,
        len: usize = 0,
        fn push(self: *Self, v: T) void {
            if (self.len == self.cap) self.grow();
            self.ptr[self.len] = v;
            self.len += 1;
        }
        fn grow(self: *Self) void {
            const nc: usize = if (self.cap == 0) 64 else self.cap * 2;
            const nb = pa.alloc(T, nc) catch oom();
            if (self.cap > 0) {
                @memcpy(nb[0..self.len], self.ptr[0..self.len]);
                pa.free(self.ptr[0..self.cap]);
            }
            self.ptr = nb.ptr;
            self.cap = nc;
        }
        fn items(self: *const Self) []T {
            return self.ptr[0..self.len];
        }
    };
}

fn Pool(comptime T: type) type {
    return struct {
        const Self = @This();
        ptr: [*]T = undefined,
        cap: usize = 0,
        used: usize = 0,
        fn alloc(self: *Self, n: usize) []T {
            if (self.cap == 0 or self.used + n > self.cap) {
                const sz = @max(n, 16384);
                const b = pa.alloc(T, sz) catch oom();
                self.ptr = b.ptr;
                self.cap = sz;
                self.used = 0;
            }
            const s = self.ptr[self.used .. self.used + n];
            self.used += n;
            return s;
        }
    };
}

const Tk = enum(u8) { int, ident, kw_fn, kw_let, kw_if, kw_else, kw_while, kw_break, kw_continue, kw_return, kw_print, kw_array, kw_len, plus, minus, star, slash, percent, eq, ne, lt, le, gt, ge, andand, oror, bang, assign, lparen, rparen, lbrack, rbrack, lbrace, rbrace, comma, semi, invalid, eof };
const Token = struct { k: Tk, line: u32, v: i64 };
const KwEnt = struct { s: []const u8, k: Tk };
const KW = [_]KwEnt{
    .{ .s = "fn", .k = .kw_fn },         .{ .s = "let", .k = .kw_let },
    .{ .s = "if", .k = .kw_if },         .{ .s = "else", .k = .kw_else },
    .{ .s = "while", .k = .kw_while },   .{ .s = "break", .k = .kw_break },
    .{ .s = "continue", .k = .kw_continue }, .{ .s = "return", .k = .kw_return },
    .{ .s = "print", .k = .kw_print },   .{ .s = "array", .k = .kw_array },
    .{ .s = "len", .k = .kw_len },
};

const EK = enum(u8) { int, variable, call, newarr, length, index, arrlit, neg, not, bin, land, lor };
const Expr = struct { k: EK, op: Tk = .eof, line: u32 = 0, a: u32 = 0, b: u32 = 0, v: i64 = 0, ls: u32 = 0, ln: u32 = 0 };
const SK = enum(u8) { let, assign, expr, print, if_, while_, brk, cont, ret, block };
const Stmt = struct { k: SK, line: u32 = 0, name: u32 = 0, e: u32 = NONE, t: u32 = 0, ls: u32 = 0, ln: u32 = 0, els: u32 = NONE };
const Func = struct { ps: u32, pn: u32, bs: u32, bn: u32 };
const ListRef = struct { ls: u32, ln: u32 };

const Arr = struct { items: []Value };
const Value = union(enum) { int: i64, arr: *Arr };
const VarEnt = struct { name: u32, val: Value };
const Flow = enum { normal, brk, cont, ret };

var src: []const u8 = "";
var toks: Vec(Token) = .{};
var names: Vec([]const u8) = .{};
var exprs: Vec(Expr) = .{};
var stmts: Vec(Stmt) = .{};
var lists: Vec(u32) = .{};
var scratch: Vec(u32) = .{};
var decls: Vec(u32) = .{};
var funcs: Vec(Func) = .{};
var funcOf: Vec(u32) = .{};
var vars: Vec(VarEnt) = .{};
var tmp: Vec(Value) = .{};
var pstack: Vec(*Arr) = .{};
var out: Vec(u8) = .{};
var arrPool: Pool(Arr) = .{};
var valPool: Pool(Value) = .{};

fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') or c == '_';
}
fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn intern(s: []const u8) u32 {
    for (names.items(), 0..) |n, idx| {
        if (std.mem.eql(u8, n, s)) return @intCast(idx);
    }
    names.push(s);
    return @intCast(names.len - 1);
}

fn lex() void {
    var i: usize = 0;
    var line: u32 = 1;
    var last_line: u32 = 1;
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
        last_line = line;
        if (isDigit(c)) {
            var v: i64 = 0;
            var bad = false;
            while (i < src.len and isDigit(src[i])) : (i += 1) {
                if (!bad) {
                    const m = @mulWithOverflow(v, 10);
                    if (m[1] != 0) {
                        bad = true;
                    } else {
                        const a = @addWithOverflow(m[0], @as(i64, src[i] - '0'));
                        if (a[1] != 0) bad = true else v = a[0];
                    }
                }
            }
            if (bad) {
                toks.push(.{ .k = .invalid, .line = line, .v = 0 });
                break;
            }
            toks.push(.{ .k = .int, .line = line, .v = v });
            continue;
        }
        if (isAlpha(c)) {
            const st = i;
            while (i < src.len and (isAlpha(src[i]) or isDigit(src[i]))) : (i += 1) {}
            const w = src[st..i];
            var k: Tk = .ident;
            for (KW) |kw| {
                if (std.mem.eql(u8, w, kw.s)) {
                    k = kw.k;
                    break;
                }
            }
            if (k == .ident) {
                const id = intern(w);
                toks.push(.{ .k = .ident, .line = line, .v = @as(i64, id) });
            } else {
                toks.push(.{ .k = k, .line = line, .v = 0 });
            }
            continue;
        }
        const n: u8 = if (i + 1 < src.len) src[i + 1] else 0;
        var k: Tk = .invalid;
        var w: usize = 1;
        switch (c) {
            '=' => {
                if (n == '=') {
                    k = .eq;
                    w = 2;
                } else k = .assign;
            },
            '!' => {
                if (n == '=') {
                    k = .ne;
                    w = 2;
                } else k = .bang;
            },
            '<' => {
                if (n == '=') {
                    k = .le;
                    w = 2;
                } else k = .lt;
            },
            '>' => {
                if (n == '=') {
                    k = .ge;
                    w = 2;
                } else k = .gt;
            },
            '&' => {
                if (n == '&') {
                    k = .andand;
                    w = 2;
                }
            },
            '|' => {
                if (n == '|') {
                    k = .oror;
                    w = 2;
                }
            },
            '+' => k = .plus,
            '-' => k = .minus,
            '*' => k = .star,
            '/' => k = .slash,
            '%' => k = .percent,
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
        toks.push(.{ .k = k, .line = line, .v = 0 });
        if (k == .invalid) break;
        i += w;
    }
    toks.push(.{ .k = .eof, .line = last_line, .v = 0 });
}

// ---------------- Parser ----------------
const PErr = error{Syntax};
var syn_line: u32 = 0;
var pos: usize = 0;
var cur_mark: usize = 0;
var loop_depth: u32 = 0;
var in_func: bool = false;

fn peek() Tk {
    return toks.ptr[pos].k;
}
fn fail() PErr {
    syn_line = toks.ptr[pos].line;
    return error.Syntax;
}
fn expect(k: Tk) PErr!void {
    if (peek() != k) return fail();
    pos += 1;
}
fn newExpr(e: Expr) u32 {
    exprs.push(e);
    return @intCast(exprs.len - 1);
}
fn newStmt(s: Stmt) u32 {
    stmts.push(s);
    return @intCast(stmts.len - 1);
}
fn finishList(start: usize) ListRef {
    const ls = lists.len;
    var i = start;
    while (i < scratch.len) : (i += 1) lists.push(scratch.ptr[i]);
    const n = scratch.len - start;
    scratch.len = start;
    return .{ .ls = @intCast(ls), .ln = @intCast(n) };
}

fn parseArgs(close: Tk) PErr!ListRef {
    const start = scratch.len;
    if (peek() != close) {
        while (true) {
            const e = try parseExpr();
            scratch.push(e);
            if (peek() == .comma) {
                pos += 1;
                continue;
            }
            break;
        }
    }
    try expect(close);
    return finishList(start);
}

fn parsePrimary() PErr!u32 {
    const t = toks.ptr[pos];
    switch (t.k) {
        .int => {
            pos += 1;
            return newExpr(.{ .k = .int, .line = t.line, .v = t.v });
        },
        .ident => {
            pos += 1;
            if (peek() == .lparen) {
                pos += 1;
                const r = try parseArgs(.rparen);
                return newExpr(.{ .k = .call, .line = t.line, .v = t.v, .ls = r.ls, .ln = r.ln });
            }
            return newExpr(.{ .k = .variable, .line = t.line, .v = t.v });
        },
        .kw_array, .kw_len => {
            pos += 1;
            try expect(.lparen);
            const a = try parseExpr();
            try expect(.rparen);
            const kk: EK = if (t.k == .kw_array) .newarr else .length;
            return newExpr(.{ .k = kk, .line = t.line, .a = a });
        },
        .lparen => {
            pos += 1;
            const a = try parseExpr();
            try expect(.rparen);
            return a;
        },
        .lbrack => {
            pos += 1;
            const r = try parseArgs(.rbrack);
            return newExpr(.{ .k = .arrlit, .line = t.line, .ls = r.ls, .ln = r.ln });
        },
        else => return fail(),
    }
}

fn parsePostfix() PErr!u32 {
    var p = try parsePrimary();
    while (peek() == .lbrack) {
        const line = toks.ptr[pos].line;
        pos += 1;
        const i = try parseExpr();
        try expect(.rbrack);
        p = newExpr(.{ .k = .index, .line = line, .a = p, .b = i });
    }
    return p;
}

fn parseUnary() PErr!u32 {
    const t = toks.ptr[pos];
    if (t.k == .minus or t.k == .bang) {
        pos += 1;
        const a = try parseUnary();
        const kk: EK = if (t.k == .minus) .neg else .not;
        return newExpr(.{ .k = kk, .line = t.line, .a = a });
    }
    return parsePostfix();
}

fn parseProd() PErr!u32 {
    var l = try parseUnary();
    while (peek() == .star or peek() == .slash or peek() == .percent) {
        const t = toks.ptr[pos];
        pos += 1;
        const r = try parseUnary();
        l = newExpr(.{ .k = .bin, .op = t.k, .line = t.line, .a = l, .b = r });
    }
    return l;
}

fn parseSum() PErr!u32 {
    var l = try parseProd();
    while (peek() == .plus or peek() == .minus) {
        const t = toks.ptr[pos];
        pos += 1;
        const r = try parseProd();
        l = newExpr(.{ .k = .bin, .op = t.k, .line = t.line, .a = l, .b = r });
    }
    return l;
}

fn parseRel() PErr!u32 {
    var l = try parseSum();
    const k = peek();
    if (k == .lt or k == .le or k == .gt or k == .ge) {
        const t = toks.ptr[pos];
        pos += 1;
        const r = try parseSum();
        l = newExpr(.{ .k = .bin, .op = t.k, .line = t.line, .a = l, .b = r });
    }
    return l;
}

fn parseEq() PErr!u32 {
    var l = try parseRel();
    const k = peek();
    if (k == .eq or k == .ne) {
        const t = toks.ptr[pos];
        pos += 1;
        const r = try parseRel();
        l = newExpr(.{ .k = .bin, .op = t.k, .line = t.line, .a = l, .b = r });
    }
    return l;
}

fn parseAnd() PErr!u32 {
    var l = try parseEq();
    while (peek() == .andand) {
        const line = toks.ptr[pos].line;
        pos += 1;
        const r = try parseEq();
        l = newExpr(.{ .k = .land, .line = line, .a = l, .b = r });
    }
    return l;
}

fn parseExpr() PErr!u32 {
    var l = try parseAnd();
    while (peek() == .oror) {
        const line = toks.ptr[pos].line;
        pos += 1;
        const r = try parseAnd();
        l = newExpr(.{ .k = .lor, .line = line, .a = l, .b = r });
    }
    return l;
}

fn parseBlockBody() PErr!ListRef {
    const saved = cur_mark;
    cur_mark = decls.len;
    const start = scratch.len;
    while (peek() != .rbrace) {
        const s = try parseStmt();
        scratch.push(s);
    }
    pos += 1;
    decls.len = cur_mark;
    cur_mark = saved;
    return finishList(start);
}

fn isTarget(e0: u32) bool {
    var e = e0;
    while (exprs.ptr[e].k == .index) e = exprs.ptr[e].a;
    return exprs.ptr[e].k == .variable;
}

fn parseIf() PErr!u32 {
    const line = toks.ptr[pos].line;
    pos += 1;
    try expect(.lparen);
    const c = try parseExpr();
    try expect(.rparen);
    try expect(.lbrace);
    const body = try parseBlockBody();
    var els: u32 = NONE;
    if (peek() == .kw_else) {
        pos += 1;
        if (peek() == .lbrace) {
            const eline = toks.ptr[pos].line;
            pos += 1;
            const b = try parseBlockBody();
            els = newStmt(.{ .k = .block, .line = eline, .ls = b.ls, .ln = b.ln });
        } else if (peek() == .kw_if) {
            els = try parseIf();
        } else return fail();
    }
    return newStmt(.{ .k = .if_, .line = line, .e = c, .ls = body.ls, .ln = body.ln, .els = els });
}

fn parseStmt() PErr!u32 {
    const t = toks.ptr[pos];
    switch (t.k) {
        .kw_let => {
            pos += 1;
            if (peek() != .ident) return fail();
            const nm: u32 = @intCast(toks.ptr[pos].v);
            for (decls.items()[cur_mark..]) |d| {
                if (d == nm) return fail();
            }
            decls.push(nm);
            pos += 1;
            try expect(.assign);
            const e = try parseExpr();
            try expect(.semi);
            return newStmt(.{ .k = .let, .line = t.line, .name = nm, .e = e });
        },
        .kw_print => {
            pos += 1;
            const e = try parseExpr();
            try expect(.semi);
            return newStmt(.{ .k = .print, .line = t.line, .e = e });
        },
        .kw_if => return parseIf(),
        .kw_while => {
            pos += 1;
            try expect(.lparen);
            const c = try parseExpr();
            try expect(.rparen);
            try expect(.lbrace);
            loop_depth += 1;
            const b = try parseBlockBody();
            loop_depth -= 1;
            return newStmt(.{ .k = .while_, .line = t.line, .e = c, .ls = b.ls, .ln = b.ln });
        },
        .kw_break, .kw_continue => {
            if (loop_depth == 0) return fail();
            pos += 1;
            try expect(.semi);
            const kk: SK = if (t.k == .kw_break) .brk else .cont;
            return newStmt(.{ .k = kk, .line = t.line });
        },
        .kw_return => {
            if (!in_func) return fail();
            pos += 1;
            var e: u32 = NONE;
            if (peek() == .semi) {
                pos += 1;
            } else {
                e = try parseExpr();
                try expect(.semi);
            }
            return newStmt(.{ .k = .ret, .line = t.line, .e = e });
        },
        .lbrace => {
            pos += 1;
            const b = try parseBlockBody();
            return newStmt(.{ .k = .block, .line = t.line, .ls = b.ls, .ln = b.ln });
        },
        else => {
            const first_ident = t.k == .ident;
            const e = try parseExpr();
            if (peek() == .assign) {
                if (!first_ident or !isTarget(e)) return fail();
                pos += 1;
                const v = try parseExpr();
                try expect(.semi);
                return newStmt(.{ .k = .assign, .line = t.line, .t = e, .e = v });
            }
            try expect(.semi);
            return newStmt(.{ .k = .expr, .line = t.line, .e = e });
        },
    }
}

fn parseFunc() PErr!void {
    pos += 1;
    if (peek() != .ident) return fail();
    const nm: u32 = @intCast(toks.ptr[pos].v);
    if (funcOf.ptr[nm] != NONE) return fail();
    funcOf.ptr[nm] = @intCast(funcs.len);
    funcs.push(.{ .ps = 0, .pn = 0, .bs = 0, .bn = 0 });
    const fidx = funcs.len - 1;
    pos += 1;
    try expect(.lparen);
    const saved = cur_mark;
    cur_mark = decls.len;
    const pstart = scratch.len;
    if (peek() != .rparen) {
        while (true) {
            if (peek() != .ident) return fail();
            const p: u32 = @intCast(toks.ptr[pos].v);
            for (decls.items()[cur_mark..]) |d| {
                if (d == p) return fail();
            }
            decls.push(p);
            scratch.push(p);
            pos += 1;
            if (peek() == .comma) {
                pos += 1;
                continue;
            }
            break;
        }
    }
    try expect(.rparen);
    const pl = finishList(pstart);
    try expect(.lbrace);
    in_func = true;
    loop_depth = 0;
    const bstart = scratch.len;
    while (peek() != .rbrace) {
        const s = try parseStmt();
        scratch.push(s);
    }
    pos += 1;
    const bl = finishList(bstart);
    in_func = false;
    decls.len = cur_mark;
    cur_mark = saved;
    funcs.ptr[fidx] = .{ .ps = pl.ls, .pn = pl.ln, .bs = bl.ls, .bn = bl.ln };
}

fn parseProgram() PErr!ListRef {
    cur_mark = 0;
    const start = scratch.len;
    while (peek() != .eof) {
        if (peek() == .kw_fn) {
            try parseFunc();
        } else {
            const s = try parseStmt();
            scratch.push(s);
        }
    }
    return finishList(start);
}

// ---------------- Interpreter ----------------
const RErr = error{Rt};
var err_line: u32 = 0;
var err_kind: []const u8 = "";
var base: usize = 0;
var depth: u32 = 0;
var ret_val: Value = .{ .int = 0 };

fn rt(line: u32, kind: []const u8) RErr {
    err_line = line;
    err_kind = kind;
    return error.Rt;
}

fn outStr(s: []const u8) void {
    for (s) |c| out.push(c);
}

fn writeInt(x: i64) void {
    var buf: [24]u8 = undefined;
    var n: usize = 0;
    var m: u64 = if (x < 0) @as(u64, @bitCast(0 -% x)) else @as(u64, @intCast(x));
    if (x < 0) out.push('-');
    if (m == 0) {
        out.push('0');
        return;
    }
    while (m > 0) {
        buf[n] = @intCast('0' + m % 10);
        n += 1;
        m /= 10;
    }
    while (n > 0) {
        n -= 1;
        out.push(buf[n]);
    }
}

fn flush() void {
    var off: usize = 0;
    while (off < out.len) {
        const rc = linux.write(1, out.ptr + off, out.len - off);
        const n: isize = @bitCast(rc);
        if (n <= 0) break;
        off += @intCast(n);
    }
    out.len = 0;
}

fn printArr(a: *Arr) void {
    pstack.push(a);
    out.push('[');
    for (a.items, 0..) |it, i| {
        if (i > 0) outStr(", ");
        switch (it) {
            .int => |x| writeInt(x),
            .arr => |b| {
                var cyc = false;
                for (pstack.items()) |p| {
                    if (p == b) {
                        cyc = true;
                        break;
                    }
                }
                if (cyc) outStr("[...]") else printArr(b);
            },
        }
    }
    out.push(']');
    pstack.len -= 1;
}

fn printVal(v: Value) void {
    switch (v) {
        .int => |x| writeInt(x),
        .arr => |a| printArr(a),
    }
}

fn newArray(n: usize) *Arr {
    const a = &arrPool.alloc(1)[0];
    a.* = .{ .items = valPool.alloc(n) };
    return a;
}

fn lookup(name: u32) ?usize {
    var i = vars.len;
    while (i > base) {
        i -= 1;
        if (vars.ptr[i].name == name) return i;
    }
    return null;
}

fn indexVal(b: Value, i: Value, line: u32) RErr!Value {
    const a = switch (b) {
        .arr => |p| p,
        .int => return rt(line, "type error"),
    };
    const ii = switch (i) {
        .int => |x| x,
        .arr => return rt(line, "type error"),
    };
    if (ii < 0 or ii >= @as(i64, @intCast(a.items.len))) return rt(line, "index out of range");
    return a.items[@intCast(ii)];
}

fn binop(op: Tk, l: Value, r: Value, line: u32) RErr!Value {
    if (op == .eq or op == .ne) {
        var same: bool = false;
        switch (l) {
            .int => |a| switch (r) {
                .int => |b| same = a == b,
                .arr => return rt(line, "type error"),
            },
            .arr => |a| switch (r) {
                .arr => |b| same = a == b,
                .int => return rt(line, "type error"),
            },
        }
        const res = if (op == .eq) same else !same;
        return .{ .int = @intFromBool(res) };
    }
    const a = switch (l) {
        .int => |x| x,
        .arr => return rt(line, "type error"),
    };
    const b = switch (r) {
        .int => |x| x,
        .arr => return rt(line, "type error"),
    };
    switch (op) {
        .plus => {
            const t = @addWithOverflow(a, b);
            if (t[1] != 0) return rt(line, "overflow");
            return .{ .int = t[0] };
        },
        .minus => {
            const t = @subWithOverflow(a, b);
            if (t[1] != 0) return rt(line, "overflow");
            return .{ .int = t[0] };
        },
        .star => {
            const t = @mulWithOverflow(a, b);
            if (t[1] != 0) return rt(line, "overflow");
            return .{ .int = t[0] };
        },
        .slash => {
            if (b == 0) return rt(line, "division by zero");
            if (a == std.math.minInt(i64) and b == -1) return rt(line, "overflow");
            return .{ .int = @divTrunc(a, b) };
        },
        .percent => {
            if (b == 0) return rt(line, "division by zero");
            if (b == -1) return .{ .int = 0 };
            return .{ .int = @rem(a, b) };
        },
        .lt => return .{ .int = @intFromBool(a < b) },
        .le => return .{ .int = @intFromBool(a <= b) },
        .gt => return .{ .int = @intFromBool(a > b) },
        .ge => return .{ .int = @intFromBool(a >= b) },
        else => unreachable,
    }
}

fn callFn(id: u32) RErr!Value {
    const e = exprs.ptr[id];
    const fi = funcOf.ptr[@intCast(e.v)];
    if (fi == NONE) return rt(e.line, "undefined function");
    const f = funcs.ptr[fi];
    if (f.pn != e.ln) return rt(e.line, "wrong argument count");
    const start = tmp.len;
    var k: u32 = 0;
    while (k < e.ln) : (k += 1) {
        const v = try eval(lists.ptr[e.ls + k]);
        tmp.push(v);
    }
    if (depth >= 1000) return rt(e.line, "stack overflow");
    const saved = base;
    const nb = vars.len;
    k = 0;
    while (k < f.pn) : (k += 1) {
        vars.push(.{ .name = lists.ptr[f.ps + k], .val = tmp.ptr[start + k] });
    }
    tmp.len = start;
    base = nb;
    depth += 1;
    const r = try execList(f.bs, f.bn);
    depth -= 1;
    base = saved;
    vars.len = nb;
    if (r == .ret) return ret_val;
    return .{ .int = 0 };
}

fn eval(id: u32) RErr!Value {
    const e = exprs.ptr[id];
    switch (e.k) {
        .int => return .{ .int = e.v },
        .variable => {
            const i = lookup(@intCast(e.v)) orelse return rt(e.line, "undefined variable");
            return vars.ptr[i].val;
        },
        .call => return callFn(id),
        .newarr => {
            const v = try eval(e.a);
            switch (v) {
                .int => |n| {
                    if (n < 0) return rt(e.line, "negative size");
                    const a = newArray(@intCast(n));
                    for (a.items) |*x| x.* = .{ .int = 0 };
                    return .{ .arr = a };
                },
                .arr => return rt(e.line, "type error"),
            }
        },
        .length => {
            const v = try eval(e.a);
            switch (v) {
                .arr => |a| return .{ .int = @intCast(a.items.len) },
                .int => return rt(e.line, "type error"),
            }
        },
        .index => {
            const b = try eval(e.a);
            const i = try eval(e.b);
            return indexVal(b, i, e.line);
        },
        .arrlit => {
            const start = tmp.len;
            var k: u32 = 0;
            while (k < e.ln) : (k += 1) {
                const v = try eval(lists.ptr[e.ls + k]);
                tmp.push(v);
            }
            const a = newArray(e.ln);
            @memcpy(a.items, tmp.ptr[start .. start + e.ln]);
            tmp.len = start;
            return .{ .arr = a };
        },
        .neg => {
            const v = try eval(e.a);
            const x = switch (v) {
                .int => |x| x,
                .arr => return rt(e.line, "type error"),
            };
            if (x == std.math.minInt(i64)) return rt(e.line, "overflow");
            return .{ .int = -x };
        },
        .not => {
            const v = try eval(e.a);
            const x = switch (v) {
                .int => |x| x,
                .arr => return rt(e.line, "type error"),
            };
            return .{ .int = @intFromBool(x == 0) };
        },
        .bin => {
            const l = try eval(e.a);
            const r = try eval(e.b);
            return binop(e.op, l, r, e.line);
        },
        .land, .lor => {
            const l = try eval(e.a);
            const li = switch (l) {
                .int => |x| x,
                .arr => return rt(e.line, "type error"),
            };
            if (e.k == .land and li == 0) return .{ .int = 0 };
            if (e.k == .lor and li != 0) return .{ .int = 1 };
            const r = try eval(e.b);
            const ri = switch (r) {
                .int => |x| x,
                .arr => return rt(e.line, "type error"),
            };
            return .{ .int = @intFromBool(ri != 0) };
        },
    }
}

fn execList(ls: u32, ln: u32) RErr!Flow {
    var k: u32 = 0;
    while (k < ln) : (k += 1) {
        const f = try exec(lists.ptr[ls + k]);
        if (f != .normal) return f;
    }
    return .normal;
}

fn execBlock(ls: u32, ln: u32) RErr!Flow {
    const mark = vars.len;
    const r = try execList(ls, ln);
    vars.len = mark;
    return r;
}

fn exec(id: u32) RErr!Flow {
    const s = stmts.ptr[id];
    switch (s.k) {
        .let => {
            const v = try eval(s.e);
            vars.push(.{ .name = s.name, .val = v });
        },
        .assign => {
            const t = exprs.ptr[s.t];
            if (t.k == .variable) {
                const vi = lookup(@intCast(t.v)) orelse return rt(t.line, "undefined variable");
                const v = try eval(s.e);
                vars.ptr[vi].val = v;
            } else {
                const cont = try eval(t.a);
                const idx = try eval(t.b);
                const v = try eval(s.e);
                const a = switch (cont) {
                    .arr => |p| p,
                    .int => return rt(t.line, "type error"),
                };
                const ii = switch (idx) {
                    .int => |x| x,
                    .arr => return rt(t.line, "type error"),
                };
                if (ii < 0 or ii >= @as(i64, @intCast(a.items.len))) return rt(t.line, "index out of range");
                a.items[@intCast(ii)] = v;
            }
        },
        .expr => {
            _ = try eval(s.e);
        },
        .print => {
            const v = try eval(s.e);
            printVal(v);
            out.push('\n');
            if (out.len >= 1 << 16) flush();
        },
        .if_ => {
            const c = try eval(s.e);
            const ci = switch (c) {
                .int => |x| x,
                .arr => return rt(s.line, "type error"),
            };
            if (ci != 0) return execBlock(s.ls, s.ln);
            if (s.els != NONE) return exec(s.els);
        },
        .while_ => {
            while (true) {
                const c = try eval(s.e);
                const ci = switch (c) {
                    .int => |x| x,
                    .arr => return rt(s.line, "type error"),
                };
                if (ci == 0) break;
                const r = try execBlock(s.ls, s.ln);
                if (r == .brk) break;
                if (r == .ret) return .ret;
            }
        },
        .brk => return .brk,
        .cont => return .cont,
        .ret => {
            if (s.e == NONE) {
                ret_val = .{ .int = 0 };
            } else {
                ret_val = try eval(s.e);
            }
            return .ret;
        },
        .block => return execBlock(s.ls, s.ln),
    }
    return .normal;
}

fn run() void {
    var cap: usize = 1 << 16;
    var buf = pa.alloc(u8, cap) catch oom();
    var n: usize = 0;
    while (true) {
        if (n == cap) {
            const nb = pa.alloc(u8, cap * 2) catch oom();
            @memcpy(nb[0..n], buf[0..n]);
            buf = nb;
            cap *= 2;
        }
        const rc = linux.read(0, buf.ptr + n, cap - n);
        const k: isize = @bitCast(rc);
        if (k <= 0) break;
        n += @intCast(k);
    }
    src = buf[0..n];
    lex();
    var i: usize = 0;
    while (i < names.len) : (i += 1) funcOf.push(NONE);
    const tl = parseProgram() catch {
        outStr("SYNTAX ERROR line ");
        writeInt(syn_line);
        out.push('\n');
        flush();
        return;
    };
    if (execList(tl.ls, tl.ln)) |_| {} else |_| {
        outStr("RUNTIME ERROR line ");
        writeInt(err_line);
        outStr(": ");
        outStr(err_kind);
        out.push('\n');
    }
    flush();
}

pub fn main() void {
    const th = std.Thread.spawn(.{ .stack_size = 256 << 20 }, run, .{}) catch {
        run();
        return;
    };
    th.join();
}
```