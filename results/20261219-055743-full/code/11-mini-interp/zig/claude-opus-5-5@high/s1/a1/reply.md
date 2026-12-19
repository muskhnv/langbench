The program reads the whole input, lexes it, parses and checks it, and only runs it if no syntax error was found.

**Syntax errors.** The parser is a predictive recursive-descent parser that fails on the first token it cannot accept, which is the "first token T" the spec asks for.
- Invalid tokens are a token kind that no grammar rule accepts, so the parser stops there.
- The static rules (break/continue outside a loop, return outside a function, duplicate function, parameter or `let` name) are checked as soon as the offending token is reached.
- The end-of-input token takes the line of the last real token, so a program that ends too early reports that line.
- Assignment statements are parsed as an expression first. At the `=`, the expression must be a plain identifier optionally followed by index brackets. A parenthesized node is rejected, so `(a) = 1` fails at the `=`.

**Running.**
- **Variables:** one variable stack holds all variables. Each call records where its own variables start, so name lookup never sees the caller's or top-level variables. Each block cuts the stack back to its starting size when it ends.
- **Calls:** arguments are evaluated onto a separate stack before the parameters are pushed, so later arguments cannot see the new parameter names.
- **Runtime errors:** checks follow the order the spec lists for each operator and statement.
- **Printing:** cyclic arrays print as `[...]` by tracking the arrays currently being printed.

**Compatibility choices.**
- Input and output go through raw Linux `read`/`write` syscalls, to avoid depending on `std` I/O APIs that change between Zig versions.
- The interpreter runs in a thread with a 512 MB stack, so 1000 nested Mini calls cannot overflow the native stack.

```zig
const std = @import("std");
const linux = std.os.linux;

var arena_state: std.heap.ArenaAllocator = undefined;
var alloc: std.mem.Allocator = undefined;

fn oom() noreturn {
    @panic("out of memory");
}

fn Vec(comptime T: type) type {
    return struct {
        const Self = @This();
        buf: []T,
        len: usize,
        fn init() Self {
            return .{ .buf = alloc.alloc(T, 8) catch oom(), .len = 0 };
        }
        fn push(self: *Self, v: T) void {
            if (self.len == self.buf.len) {
                const nb = alloc.alloc(T, self.buf.len * 2) catch oom();
                @memcpy(nb[0..self.len], self.buf[0..self.len]);
                alloc.free(self.buf);
                self.buf = nb;
            }
            self.buf[self.len] = v;
            self.len += 1;
        }
        fn items(self: *const Self) []T {
            return self.buf[0..self.len];
        }
    };
}

const Tk = enum { int, ident, kw_fn, kw_let, kw_if, kw_else, kw_while, kw_break, kw_continue, kw_return, kw_print, kw_array, kw_len, plus, minus, star, slash, percent, eq, ne, lt, le, gt, ge, andand, oror, bang, assign, lparen, rparen, lbrack, rbrack, lbrace, rbrace, comma, semi, invalid, eof };
const Token = struct { kind: Tk, line: u32, val: i64 };

const KW = struct { s: []const u8, k: Tk };
const kws = [_]KW{
    .{ .s = "fn", .k = .kw_fn },         .{ .s = "let", .k = .kw_let },
    .{ .s = "if", .k = .kw_if },         .{ .s = "else", .k = .kw_else },
    .{ .s = "while", .k = .kw_while },   .{ .s = "break", .k = .kw_break },
    .{ .s = "continue", .k = .kw_continue }, .{ .s = "return", .k = .kw_return },
    .{ .s = "print", .k = .kw_print },   .{ .s = "array", .k = .kw_array },
    .{ .s = "len", .k = .kw_len },
};

var names: Vec([]const u8) = undefined;
var tokv: Vec(Token) = undefined;
var out: Vec(u8) = undefined;

fn intern(s: []const u8) u32 {
    for (names.items(), 0..) |n, i| {
        if (std.mem.eql(u8, n, s)) return @intCast(i);
    }
    names.push(s);
    return @intCast(names.len - 1);
}

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}
fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z');
}

fn lex(src: []const u8) void {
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
        if (c == ' ' or c == '\t') {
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
            var ovf = false;
            while (i < src.len and isDigit(src[i])) : (i += 1) {
                const d: i64 = src[i] - '0';
                if (!ovf) {
                    if (v > @divTrunc(std.math.maxInt(i64) - d, 10)) {
                        ovf = true;
                    } else {
                        v = v * 10 + d;
                    }
                }
            }
            if (ovf) {
                tokv.push(.{ .kind = .invalid, .line = line, .val = 0 });
                break;
            }
            tokv.push(.{ .kind = .int, .line = line, .val = v });
            continue;
        }
        if (isAlpha(c) or c == '_') {
            const st = i;
            while (i < src.len and (isAlpha(src[i]) or isDigit(src[i]) or src[i] == '_')) : (i += 1) {}
            const s = src[st..i];
            var kind: Tk = .ident;
            for (kws) |kw| {
                if (std.mem.eql(u8, kw.s, s)) kind = kw.k;
            }
            var val: i64 = 0;
            if (kind == .ident) val = intern(s);
            tokv.push(.{ .kind = kind, .line = line, .val = val });
            continue;
        }
        const n: u8 = if (i + 1 < src.len) src[i + 1] else 0;
        var kind: Tk = .invalid;
        var l: usize = 1;
        switch (c) {
            '+' => kind = .plus,
            '-' => kind = .minus,
            '*' => kind = .star,
            '/' => kind = .slash,
            '%' => kind = .percent,
            '(' => kind = .lparen,
            ')' => kind = .rparen,
            '[' => kind = .lbrack,
            ']' => kind = .rbrack,
            '{' => kind = .lbrace,
            '}' => kind = .rbrace,
            ',' => kind = .comma,
            ';' => kind = .semi,
            '=' => {
                if (n == '=') {
                    kind = .eq;
                    l = 2;
                } else kind = .assign;
            },
            '!' => {
                if (n == '=') {
                    kind = .ne;
                    l = 2;
                } else kind = .bang;
            },
            '<' => {
                if (n == '=') {
                    kind = .le;
                    l = 2;
                } else kind = .lt;
            },
            '>' => {
                if (n == '=') {
                    kind = .ge;
                    l = 2;
                } else kind = .gt;
            },
            '&' => {
                if (n == '&') {
                    kind = .andand;
                    l = 2;
                }
            },
            '|' => {
                if (n == '|') {
                    kind = .oror;
                    l = 2;
                }
            },
            else => {},
        }
        tokv.push(.{ .kind = kind, .line = line, .val = 0 });
        if (kind == .invalid) break;
        i += l;
    }
    tokv.push(.{ .kind = .eof, .line = last_line, .val = 0 });
}

// ---------------- AST ----------------
const EK = enum { int, vr, call, arr_new, len, arr_lit, index, unary, binary };
const Expr = struct {
    kind: EK,
    line: u32,
    val: i64 = 0,
    op: Tk = .eof,
    a: *Expr = undefined,
    b: *Expr = undefined,
    list: []const *Expr = &.{},
    paren: bool = false,
};
const SK = enum { let, assign, expr, print, if_, while_, brk, cont, ret, block };
const Stmt = struct {
    kind: SK,
    line: u32,
    name: u32 = 0,
    e: ?*Expr = null,
    idx: []const *Expr = &.{},
    idx_lines: []const u32 = &.{},
    body: []const *Stmt = &.{},
    els: ?[]const *Stmt = null,
};
const Func = struct { name: u32, params: []const u32, body: []const *Stmt };

fn newExpr(e: Expr) *Expr {
    const p = alloc.create(Expr) catch oom();
    p.* = e;
    return p;
}
fn newStmt(s: Stmt) *Stmt {
    const p = alloc.create(Stmt) catch oom();
    p.* = s;
    return p;
}

// ---------------- Parser ----------------
const PErr = error{Syntax};
var toks: []Token = undefined;
var pos: usize = 0;
var err_line: u32 = 0;
var in_func = false;
var loop_depth: u32 = 0;
var decls: Vec(u32) = undefined;
var block_starts: Vec(usize) = undefined;
var funcs: Vec(Func) = undefined;
var func_names: Vec(u32) = undefined;
var top_stmts: Vec(*Stmt) = undefined;

fn fail() PErr {
    err_line = toks[pos].line;
    return error.Syntax;
}
fn expect(k: Tk) PErr!Token {
    if (toks[pos].kind != k) return fail();
    pos += 1;
    return toks[pos - 1];
}
fn openScope() void {
    block_starts.push(decls.len);
}
fn closeScope() void {
    block_starts.len -= 1;
    decls.len = block_starts.buf[block_starts.len];
}
fn declare(name: u32) PErr!void {
    const st = block_starts.buf[block_starts.len - 1];
    for (decls.buf[st..decls.len]) |d| {
        if (d == name) return fail();
    }
    decls.push(name);
}

fn parseProgram() PErr!void {
    openScope();
    while (toks[pos].kind != .eof) {
        if (toks[pos].kind == .kw_fn) {
            try parseFunc();
        } else {
            const s = try parseStmt();
            top_stmts.push(s);
        }
    }
}

fn parseFunc() PErr!void {
    pos += 1;
    if (toks[pos].kind != .ident) return fail();
    const name: u32 = @intCast(toks[pos].val);
    for (func_names.items()) |f| {
        if (f == name) return fail();
    }
    func_names.push(name);
    pos += 1;
    _ = try expect(.lparen);
    openScope();
    var params = Vec(u32).init();
    if (toks[pos].kind != .rparen) {
        while (true) {
            if (toks[pos].kind != .ident) return fail();
            const p: u32 = @intCast(toks[pos].val);
            try declare(p);
            params.push(p);
            pos += 1;
            if (toks[pos].kind == .comma) {
                pos += 1;
                continue;
            }
            break;
        }
    }
    _ = try expect(.rparen);
    _ = try expect(.lbrace);
    in_func = true;
    const body = try parseBody();
    in_func = false;
    closeScope();
    funcs.push(.{ .name = name, .params = params.items(), .body = body });
}

fn parseBody() PErr![]const *Stmt {
    var v = Vec(*Stmt).init();
    while (toks[pos].kind != .rbrace) {
        if (toks[pos].kind == .eof) return fail();
        v.push(try parseStmt());
    }
    pos += 1;
    return v.items();
}

fn parseBlock() PErr![]const *Stmt {
    _ = try expect(.lbrace);
    openScope();
    const b = try parseBody();
    closeScope();
    return b;
}

fn isTarget(e: *Expr) bool {
    if (e.paren) return false;
    if (e.kind == .vr) return true;
    if (e.kind == .index) return isTarget(e.a);
    return false;
}

fn parseIf() PErr!*Stmt {
    const line = toks[pos].line;
    pos += 1;
    _ = try expect(.lparen);
    const c = try parseExpr();
    _ = try expect(.rparen);
    const then = try parseBlock();
    var els: ?[]const *Stmt = null;
    if (toks[pos].kind == .kw_else) {
        pos += 1;
        if (toks[pos].kind == .kw_if) {
            const s = try parseIf();
            const arr = alloc.alloc(*Stmt, 1) catch oom();
            arr[0] = s;
            els = arr;
        } else if (toks[pos].kind == .lbrace) {
            els = try parseBlock();
        } else return fail();
    }
    return newStmt(.{ .kind = .if_, .line = line, .e = c, .body = then, .els = els });
}

fn parseStmt() PErr!*Stmt {
    const t = toks[pos];
    switch (t.kind) {
        .kw_let => {
            pos += 1;
            if (toks[pos].kind != .ident) return fail();
            const name: u32 = @intCast(toks[pos].val);
            try declare(name);
            pos += 1;
            _ = try expect(.assign);
            const e = try parseExpr();
            _ = try expect(.semi);
            return newStmt(.{ .kind = .let, .line = t.line, .name = name, .e = e });
        },
        .kw_print => {
            pos += 1;
            const e = try parseExpr();
            _ = try expect(.semi);
            return newStmt(.{ .kind = .print, .line = t.line, .e = e });
        },
        .kw_if => return parseIf(),
        .kw_while => {
            pos += 1;
            _ = try expect(.lparen);
            const c = try parseExpr();
            _ = try expect(.rparen);
            loop_depth += 1;
            const b = try parseBlock();
            loop_depth -= 1;
            return newStmt(.{ .kind = .while_, .line = t.line, .e = c, .body = b });
        },
        .kw_break, .kw_continue => {
            if (loop_depth == 0) return fail();
            pos += 1;
            _ = try expect(.semi);
            return newStmt(.{ .kind = if (t.kind == .kw_break) .brk else .cont, .line = t.line });
        },
        .kw_return => {
            if (!in_func) return fail();
            pos += 1;
            var e: ?*Expr = null;
            if (toks[pos].kind == .semi) {
                pos += 1;
            } else {
                e = try parseExpr();
                _ = try expect(.semi);
            }
            return newStmt(.{ .kind = .ret, .line = t.line, .e = e });
        },
        .lbrace => {
            const b = try parseBlock();
            return newStmt(.{ .kind = .block, .line = t.line, .body = b });
        },
        else => {
            const e = try parseExpr();
            if (toks[pos].kind == .assign) {
                if (!isTarget(e)) return fail();
                pos += 1;
                const v = try parseExpr();
                _ = try expect(.semi);
                var n: usize = 0;
                var p: *Expr = e;
                while (p.kind == .index) {
                    n += 1;
                    p = p.a;
                }
                const idx = alloc.alloc(*Expr, n) catch oom();
                const lines = alloc.alloc(u32, n) catch oom();
                p = e;
                var i = n;
                while (p.kind == .index) {
                    i -= 1;
                    idx[i] = p.b;
                    lines[i] = p.line;
                    p = p.a;
                }
                return newStmt(.{ .kind = .assign, .line = p.line, .name = @intCast(p.val), .e = v, .idx = idx, .idx_lines = lines });
            }
            _ = try expect(.semi);
            return newStmt(.{ .kind = .expr, .line = t.line, .e = e });
        },
    }
}

fn bin(op: Tk, line: u32, a: *Expr, b: *Expr) *Expr {
    return newExpr(.{ .kind = .binary, .line = line, .op = op, .a = a, .b = b });
}

fn parseExpr() PErr!*Expr {
    var l = try parseAnd();
    while (toks[pos].kind == .oror) {
        const t = toks[pos];
        pos += 1;
        const r = try parseAnd();
        l = bin(t.kind, t.line, l, r);
    }
    return l;
}
fn parseAnd() PErr!*Expr {
    var l = try parseEq();
    while (toks[pos].kind == .andand) {
        const t = toks[pos];
        pos += 1;
        const r = try parseEq();
        l = bin(t.kind, t.line, l, r);
    }
    return l;
}
fn parseEq() PErr!*Expr {
    const l = try parseRel();
    const k = toks[pos].kind;
    if (k == .eq or k == .ne) {
        const t = toks[pos];
        pos += 1;
        const r = try parseRel();
        return bin(t.kind, t.line, l, r);
    }
    return l;
}
fn parseRel() PErr!*Expr {
    const l = try parseSum();
    const k = toks[pos].kind;
    if (k == .lt or k == .le or k == .gt or k == .ge) {
        const t = toks[pos];
        pos += 1;
        const r = try parseSum();
        return bin(t.kind, t.line, l, r);
    }
    return l;
}
fn parseSum() PErr!*Expr {
    var l = try parseProd();
    while (toks[pos].kind == .plus or toks[pos].kind == .minus) {
        const t = toks[pos];
        pos += 1;
        const r = try parseProd();
        l = bin(t.kind, t.line, l, r);
    }
    return l;
}
fn parseProd() PErr!*Expr {
    var l = try parseUnary();
    while (toks[pos].kind == .star or toks[pos].kind == .slash or toks[pos].kind == .percent) {
        const t = toks[pos];
        pos += 1;
        const r = try parseUnary();
        l = bin(t.kind, t.line, l, r);
    }
    return l;
}
fn parseUnary() PErr!*Expr {
    const t = toks[pos];
    if (t.kind == .minus or t.kind == .bang) {
        pos += 1;
        const o = try parseUnary();
        return newExpr(.{ .kind = .unary, .line = t.line, .op = t.kind, .a = o });
    }
    return parsePostfix();
}
fn parsePostfix() PErr!*Expr {
    var p = try parsePrimary();
    while (toks[pos].kind == .lbrack) {
        const t = toks[pos];
        pos += 1;
        const i = try parseExpr();
        _ = try expect(.rbrack);
        p = newExpr(.{ .kind = .index, .line = t.line, .a = p, .b = i });
    }
    return p;
}
fn parseArgs(close: Tk) PErr![]const *Expr {
    var v = Vec(*Expr).init();
    if (toks[pos].kind == close) {
        pos += 1;
        return v.items();
    }
    while (true) {
        v.push(try parseExpr());
        if (toks[pos].kind == .comma) {
            pos += 1;
            continue;
        }
        _ = try expect(close);
        break;
    }
    return v.items();
}
fn parsePrimary() PErr!*Expr {
    const t = toks[pos];
    switch (t.kind) {
        .int => {
            pos += 1;
            return newExpr(.{ .kind = .int, .line = t.line, .val = t.val });
        },
        .ident => {
            if (toks[pos + 1].kind == .lparen) {
                pos += 2;
                const args = try parseArgs(.rparen);
                return newExpr(.{ .kind = .call, .line = t.line, .val = t.val, .list = args });
            }
            pos += 1;
            return newExpr(.{ .kind = .vr, .line = t.line, .val = t.val });
        },
        .kw_array, .kw_len => {
            pos += 1;
            _ = try expect(.lparen);
            const e = try parseExpr();
            _ = try expect(.rparen);
            return newExpr(.{ .kind = if (t.kind == .kw_array) .arr_new else .len, .line = t.line, .a = e });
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
            const args = try parseArgs(.rbrack);
            return newExpr(.{ .kind = .arr_lit, .line = t.line, .list = args });
        },
        else => return fail(),
    }
}

// ---------------- Runtime ----------------
const Arr = struct { items: []Value };
const Value = union(enum) { int: i64, arr: *Arr };
const VarE = struct { name: u32, val: Value };
const RErr = error{Runtime};
const Flow = enum { normal, brk, cont, ret };

var vars: Vec(VarE) = undefined;
var argstack: Vec(Value) = undefined;
var path: Vec(*Arr) = undefined;
var frame_base: usize = 0;
var depth: u32 = 0;
var ret_val: Value = Value{ .int = 0 };
var func_of: []i32 = undefined;
var rt_kind: []const u8 = "";
var rt_line: u32 = 0;

fn rtErr(kind: []const u8, line: u32) RErr {
    rt_kind = kind;
    rt_line = line;
    return error.Runtime;
}

fn lookup(name: u32, line: u32) RErr!usize {
    var i = vars.len;
    while (i > frame_base) {
        i -= 1;
        if (vars.buf[i].name == name) return i;
    }
    return rtErr("undefined variable", line);
}

fn newArr(items: []Value) Value {
    const a = alloc.create(Arr) catch oom();
    a.* = .{ .items = items };
    return Value{ .arr = a };
}

fn indexVal(b: Value, i: Value, line: u32) RErr!Value {
    const a = switch (b) {
        .arr => |x| x,
        .int => return rtErr("type error", line),
    };
    const k = switch (i) {
        .int => |x| x,
        .arr => return rtErr("type error", line),
    };
    if (k < 0 or k >= @as(i64, @intCast(a.items.len))) return rtErr("index out of range", line);
    return a.items[@intCast(k)];
}

fn eval(e: *Expr) RErr!Value {
    switch (e.kind) {
        .int => return Value{ .int = e.val },
        .vr => {
            const i = try lookup(@intCast(e.val), e.line);
            return vars.buf[i].val;
        },
        .call => return callFunc(e),
        .arr_new => {
            const v = try eval(e.a);
            switch (v) {
                .int => |n| {
                    if (n < 0) return rtErr("negative size", e.line);
                    const items = alloc.alloc(Value, @intCast(n)) catch oom();
                    for (items) |*it| it.* = Value{ .int = 0 };
                    return newArr(items);
                },
                .arr => return rtErr("type error", e.line),
            }
        },
        .len => {
            const v = try eval(e.a);
            switch (v) {
                .arr => |a| return Value{ .int = @intCast(a.items.len) },
                .int => return rtErr("type error", e.line),
            }
        },
        .arr_lit => {
            const items = alloc.alloc(Value, e.list.len) catch oom();
            for (e.list, 0..) |x, i| {
                items[i] = try eval(x);
            }
            return newArr(items);
        },
        .index => {
            const b = try eval(e.a);
            const i = try eval(e.b);
            return indexVal(b, i, e.line);
        },
        .unary => {
            const v = try eval(e.a);
            const x = switch (v) {
                .int => |q| q,
                .arr => return rtErr("type error", e.line),
            };
            if (e.op == .minus) {
                if (x == std.math.minInt(i64)) return rtErr("overflow", e.line);
                return Value{ .int = -x };
            }
            return Value{ .int = @intFromBool(x == 0) };
        },
        .binary => return evalBin(e),
    }
}

fn evalBin(e: *Expr) RErr!Value {
    const line = e.line;
    if (e.op == .andand or e.op == .oror) {
        const l = try eval(e.a);
        const x = switch (l) {
            .int => |v| v,
            .arr => return rtErr("type error", line),
        };
        if (e.op == .andand and x == 0) return Value{ .int = 0 };
        if (e.op == .oror and x != 0) return Value{ .int = 1 };
        const r = try eval(e.b);
        const y = switch (r) {
            .int => |v| v,
            .arr => return rtErr("type error", line),
        };
        return Value{ .int = @intFromBool(y != 0) };
    }
    const l = try eval(e.a);
    const r = try eval(e.b);
    if (e.op == .eq or e.op == .ne) {
        var same: bool = false;
        switch (l) {
            .int => |x| switch (r) {
                .int => |y| same = x == y,
                .arr => return rtErr("type error", line),
            },
            .arr => |x| switch (r) {
                .arr => |y| same = x == y,
                .int => return rtErr("type error", line),
            },
        }
        const res = if (e.op == .eq) same else !same;
        return Value{ .int = @intFromBool(res) };
    }
    const x = switch (l) {
        .int => |v| v,
        .arr => return rtErr("type error", line),
    };
    const y = switch (r) {
        .int => |v| v,
        .arr => return rtErr("type error", line),
    };
    switch (e.op) {
        .plus => {
            const res = @addWithOverflow(x, y);
            if (res[1] != 0) return rtErr("overflow", line);
            return Value{ .int = res[0] };
        },
        .minus => {
            const res = @subWithOverflow(x, y);
            if (res[1] != 0) return rtErr("overflow", line);
            return Value{ .int = res[0] };
        },
        .star => {
            const res = @mulWithOverflow(x, y);
            if (res[1] != 0) return rtErr("overflow", line);
            return Value{ .int = res[0] };
        },
        .slash => {
            if (y == 0) return rtErr("division by zero", line);
            if (x == std.math.minInt(i64) and y == -1) return rtErr("overflow", line);
            return Value{ .int = @divTrunc(x, y) };
        },
        .percent => {
            if (y == 0) return rtErr("division by zero", line);
            if (y == -1) return Value{ .int = 0 };
            return Value{ .int = @rem(x, y) };
        },
        .lt => return Value{ .int = @intFromBool(x < y) },
        .le => return Value{ .int = @intFromBool(x <= y) },
        .gt => return Value{ .int = @intFromBool(x > y) },
        .ge => return Value{ .int = @intFromBool(x >= y) },
        else => unreachable,
    }
}

fn callFunc(e: *Expr) RErr!Value {
    const fi = func_of[@intCast(e.val)];
    if (fi < 0) return rtErr("undefined function", e.line);
    const f = &funcs.buf[@intCast(fi)];
    if (f.params.len != e.list.len) return rtErr("wrong argument count", e.line);
    const abase = argstack.len;
    for (e.list) |a| {
        const v = try eval(a);
        argstack.push(v);
    }
    if (depth >= 1000) return rtErr("stack overflow", e.line);
    const save_base = frame_base;
    const save_len = vars.len;
    frame_base = vars.len;
    for (f.params, 0..) |p, i| {
        vars.push(.{ .name = p, .val = argstack.buf[abase + i] });
    }
    argstack.len = abase;
    depth += 1;
    const fl = try execStmts(f.body);
    depth -= 1;
    vars.len = save_len;
    frame_base = save_base;
    if (fl == .ret) return ret_val;
    return Value{ .int = 0 };
}

fn execStmts(stmts: []const *Stmt) RErr!Flow {
    for (stmts) |s| {
        const f = try exec(s);
        if (f != .normal) return f;
    }
    return .normal;
}

fn execBlock(stmts: []const *Stmt) RErr!Flow {
    const save = vars.len;
    const f = try execStmts(stmts);
    vars.len = save;
    return f;
}

fn condVal(e: *Expr, line: u32) RErr!i64 {
    const v = try eval(e);
    return switch (v) {
        .int => |x| x,
        .arr => rtErr("type error", line),
    };
}

fn exec(s: *Stmt) RErr!Flow {
    switch (s.kind) {
        .let => {
            const v = try eval(s.e.?);
            vars.push(.{ .name = s.name, .val = v });
        },
        .assign => {
            const vi = try lookup(s.name, s.line);
            const k = s.idx.len;
            if (k == 0) {
                const v = try eval(s.e.?);
                vars.buf[vi].val = v;
            } else {
                var cur = vars.buf[vi].val;
                var j: usize = 0;
                while (j + 1 < k) : (j += 1) {
                    const iv = try eval(s.idx[j]);
                    cur = try indexVal(cur, iv, s.idx_lines[j]);
                }
                const last = try eval(s.idx[k - 1]);
                const v = try eval(s.e.?);
                const ln = s.idx_lines[k - 1];
                const a = switch (cur) {
                    .arr => |x| x,
                    .int => return rtErr("type error", ln),
                };
                const ii = switch (last) {
                    .int => |x| x,
                    .arr => return rtErr("type error", ln),
                };
                if (ii < 0 or ii >= @as(i64, @intCast(a.items.len))) return rtErr("index out of range", ln);
                a.items[@intCast(ii)] = v;
            }
        },
        .expr => {
            _ = try eval(s.e.?);
        },
        .print => {
            const v = try eval(s.e.?);
            printVal(v);
            out.push('\n');
        },
        .if_ => {
            const c = try condVal(s.e.?, s.line);
            if (c != 0) return execBlock(s.body);
            if (s.els) |els| return execBlock(els);
        },
        .while_ => {
            while (true) {
                const c = try condVal(s.e.?, s.line);
                if (c == 0) break;
                const f = try execBlock(s.body);
                if (f == .brk) break;
                if (f == .ret) return .ret;
            }
        },
        .brk => return .brk,
        .cont => return .cont,
        .ret => {
            if (s.e) |e| {
                ret_val = try eval(e);
            } else {
                ret_val = Value{ .int = 0 };
            }
            return .ret;
        },
        .block => return execBlock(s.body),
    }
    return .normal;
}

// ---------------- Output ----------------
fn writeStr(s: []const u8) void {
    for (s) |c| out.push(c);
}
fn writeInt(x: i64) void {
    var buf: [24]u8 = undefined;
    var n: usize = 0;
    var u: u64 = if (x < 0) @as(u64, @intCast(-(x + 1))) + 1 else @intCast(x);
    if (u == 0) {
        buf[0] = '0';
        n = 1;
    }
    while (u > 0) {
        buf[n] = @intCast('0' + u % 10);
        u /= 10;
        n += 1;
    }
    if (x < 0) out.push('-');
    while (n > 0) {
        n -= 1;
        out.push(buf[n]);
    }
}
fn inPath(a: *Arr) bool {
    for (path.items()) |p| {
        if (p == a) return true;
    }
    return false;
}
fn printVal(v: Value) void {
    switch (v) {
        .int => |x| writeInt(x),
        .arr => |a| {
            out.push('[');
            path.push(a);
            for (a.items, 0..) |it, i| {
                if (i > 0) writeStr(", ");
                switch (it) {
                    .int => |x| writeInt(x),
                    .arr => |b| {
                        if (inPath(b)) writeStr("[...]") else printVal(it);
                    },
                }
            }
            path.len -= 1;
            out.push(']');
        },
    }
}

fn flush() void {
    var s = out.items();
    while (s.len > 0) {
        const r = linux.write(1, s.ptr, s.len);
        const ri: isize = @bitCast(r);
        if (ri <= 0) return;
        s = s[r..];
    }
}

fn run() void {
    var buf = alloc.alloc(u8, 1 << 16) catch oom();
    var n: usize = 0;
    while (true) {
        if (n == buf.len) {
            const nb = alloc.alloc(u8, buf.len * 2) catch oom();
            @memcpy(nb[0..n], buf[0..n]);
            buf = nb;
        }
        const r = linux.read(0, buf.ptr + n, buf.len - n);
        const ri: isize = @bitCast(r);
        if (ri <= 0) break;
        n += r;
    }
    const src = buf[0..n];
    lex(src);
    toks = tokv.items();
    pos = 0;
    parseProgram() catch {
        out.len = 0;
        writeStr("SYNTAX ERROR line ");
        writeInt(err_line);
        out.push('\n');
        return;
    };
    func_of = alloc.alloc(i32, names.len + 1) catch oom();
    for (func_of) |*f| f.* = -1;
    for (funcs.items(), 0..) |f, i| {
        func_of[f.name] = @intCast(i);
    }
    frame_base = 0;
    _ = execStmts(top_stmts.items()) catch {
        writeStr("RUNTIME ERROR line ");
        writeInt(rt_line);
        writeStr(": ");
        writeStr(rt_kind);
        out.push('\n');
        return;
    };
}

pub fn main() void {
    arena_state = std.heap.ArenaAllocator.init(std.heap.page_allocator);
    alloc = arena_state.allocator();
    names = Vec([]const u8).init();
    tokv = Vec(Token).init();
    out = Vec(u8).init();
    decls = Vec(u32).init();
    block_starts = Vec(usize).init();
    funcs = Vec(Func).init();
    func_names = Vec(u32).init();
    top_stmts = Vec(*Stmt).init();
    vars = Vec(VarE).init();
    argstack = Vec(Value).init();
    path = Vec(*Arr).init();
    const t = std.Thread.spawn(.{ .stack_size = 512 * 1024 * 1024 }, run, .{}) catch {
        run();
        flush();
        return;
    };
    t.join();
    flush();
}
```