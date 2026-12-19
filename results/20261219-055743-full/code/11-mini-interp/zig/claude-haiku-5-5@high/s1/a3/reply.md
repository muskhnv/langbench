```zig
const std = @import("std");

var A: std.mem.Allocator = undefined;

const TK = enum {
    eof,
    invalid,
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
};

const Tok = struct {
    kind: TK,
    line: u32,
    start: u32,
    end: u32,
    val: i64,
};

const PErr = error{ Syntax, OutOfMemory };
const RtErr = error{ Runtime, OutOfMemory };

fn Vec(comptime T: type) type {
    return struct {
        items: []T = &.{},
        len: usize = 0,

        const Self = @This();

        fn push(self: *Self, v: T) std.mem.Allocator.Error!void {
            if (self.len == self.items.len) {
                const nc: usize = if (self.items.len == 0) 16 else self.items.len * 2;
                const ni = try A.alloc(T, nc);
                @memcpy(ni[0..self.len], self.items[0..self.len]);
                self.items = ni;
            }
            self.items[self.len] = v;
            self.len += 1;
        }

        fn slice(self: *Self) []T {
            return self.items[0..self.len];
        }
    };
}

const Value = union(enum) {
    int: i64,
    arr: *Arr,
};

const Arr = struct {
    items: []Value,
};

const Var = struct {
    name: []const u8,
    val: Value,
};

const Func = struct {
    name: []const u8,
    params: [][]const u8,
    body: []*Stmt,
};

const EK = enum { lit, var_, index, binop, neg, not, and_, or_, call, arr, newarr, len, paren };
const BO = enum { add, sub, mul, div, mod, eq, ne, lt, le, gt, ge };

const Expr = struct {
    kind: EK,
    line: u32 = 0,
    val: i64 = 0,
    name: []const u8 = "",
    op: BO = .add,
    a: ?*Expr = null,
    b: ?*Expr = null,
    args: []*Expr = &.{},
};

const SK = enum { let_, assign, expr_, print_, if_, while_, break_, continue_, return_, block };

const Stmt = struct {
    kind: SK,
    line: u32 = 0,
    name: []const u8 = "",
    name_line: u32 = 0,
    idx: []*Expr = &.{},
    idx_lines: []u32 = &.{},
    e: ?*Expr = null,
    body: []*Stmt = &.{},
    els: []*Stmt = &.{},
};

const St = enum { normal, brk, cont, ret };

// ---------- globals ----------

var src_g: []const u8 = "";
var toks: []Tok = &.{};
var tpos: usize = 0;
var syntax_line: u32 = 0;
var names: Vec([]const u8) = .{};
var scope_start: usize = 0;
var funcs_p: Vec(Func) = .{};
var in_func: bool = false;
var loop_depth: usize = 0;

var vars: Vec(Var) = .{};
var argv: Vec(Value) = .{};
var cur_base: usize = 0;
var depth: usize = 0;
var ret_val: Value = .{ .int = 0 };
var funcs: []Func = &.{};
var rt_line: u32 = 0;
var rt_kind: []const u8 = "";
var pstack: [4096]*Arr = undefined;
var pdepth: usize = 0;

var obuf: [65536]u8 = undefined;
var olen: usize = 0;

fn flushOut() void {
    var off: usize = 0;
    while (off < olen) {
        const r = std.os.linux.write(1, obuf[off..olen].ptr, olen - off);
        const n: isize = @bitCast(r);
        if (n <= 0) break;
        off += @intCast(n);
    }
    olen = 0;
}

fn emit(s: []const u8) void {
    var rest = s;
    while (rest.len > 0) {
        if (olen == obuf.len) flushOut();
        const n = @min(rest.len, obuf.len - olen);
        @memcpy(obuf[olen .. olen + n], rest[0..n]);
        olen += n;
        rest = rest[n..];
    }
}

// ---------- lexer ----------

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') or c == '_';
}

const KwEntry = struct { s: []const u8, k: TK };

const kw_table = [_]KwEntry{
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

fn lex(src: []const u8) PErr![]Tok {
    var list: Vec(Tok) = .{};
    var pos: usize = 0;
    var line: u32 = 1;
    while (pos < src.len) {
        const c = src[pos];
        if (c == '\n') {
            line += 1;
            pos += 1;
            continue;
        }
        if (c == ' ' or c == '\t' or c == '\r') {
            pos += 1;
            continue;
        }
        if (c == '#') {
            while (pos < src.len and src[pos] != '\n') : (pos += 1) {}
            continue;
        }
        const start = pos;
        if (isDigit(c)) {
            var v: i64 = 0;
            var bad = false;
            while (pos < src.len and isDigit(src[pos])) : (pos += 1) {
                if (!bad) {
                    const m = @mulWithOverflow(v, @as(i64, 10));
                    if (m[1] != 0) {
                        bad = true;
                    } else {
                        const d: i64 = @as(i64, src[pos] - '0');
                        const a = @addWithOverflow(m[0], d);
                        if (a[1] != 0) {
                            bad = true;
                        } else {
                            v = a[0];
                        }
                    }
                }
            }
            const kind: TK = if (bad) .invalid else .int;
            try list.push(.{ .kind = kind, .line = line, .start = @intCast(start), .end = @intCast(pos), .val = v });
            continue;
        }
        if (isAlpha(c)) {
            while (pos < src.len and (isAlpha(src[pos]) or isDigit(src[pos]))) : (pos += 1) {}
            const word = src[start..pos];
            var kind: TK = .ident;
            for (kw_table) |kw| {
                if (std.mem.eql(u8, kw.s, word)) {
                    kind = kw.k;
                    break;
                }
            }
            try list.push(.{ .kind = kind, .line = line, .start = @intCast(start), .end = @intCast(pos), .val = 0 });
            continue;
        }
        var kind: TK = .invalid;
        var len: usize = 1;
        if (pos + 1 < src.len) {
            const two = src[pos .. pos + 2];
            var found = true;
            if (std.mem.eql(u8, two, "==")) {
                kind = .eq;
            } else if (std.mem.eql(u8, two, "!=")) {
                kind = .ne;
            } else if (std.mem.eql(u8, two, "<=")) {
                kind = .le;
            } else if (std.mem.eql(u8, two, ">=")) {
                kind = .ge;
            } else if (std.mem.eql(u8, two, "&&")) {
                kind = .andand;
            } else if (std.mem.eql(u8, two, "||")) {
                kind = .oror;
            } else {
                found = false;
            }
            if (found) len = 2;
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
        pos += len;
        try list.push(.{ .kind = kind, .line = line, .start = @intCast(start), .end = @intCast(start + len), .val = 0 });
    }
    return list.slice();
}

// ---------- parser ----------

fn curLine() u32 {
    if (tpos < toks.len) return toks[tpos].line;
    return toks[toks.len - 1].line;
}

fn peekK() TK {
    if (tpos < toks.len) return toks[tpos].kind;
    return .eof;
}

fn fail() PErr {
    syntax_line = curLine();
    return error.Syntax;
}

fn expect(k: TK) PErr!void {
    if (peekK() != k) return fail();
    tpos += 1;
}

fn tokText(i: usize) []const u8 {
    return src_g[toks[i].start..toks[i].end];
}

fn newE(e: Expr) PErr!*Expr {
    const p = try A.create(Expr);
    p.* = e;
    return p;
}

fn newS(s: Stmt) PErr!*Stmt {
    const p = try A.create(Stmt);
    p.* = s;
    return p;
}

fn relOp(k: TK) ?BO {
    return switch (k) {
        .lt => BO.lt,
        .le => BO.le,
        .gt => BO.gt,
        .ge => BO.ge,
        else => null,
    };
}

fn declaredHere(name: []const u8) bool {
    for (names.items[scope_start..names.len]) |n| {
        if (std.mem.eql(u8, n, name)) return true;
    }
    return false;
}

fn parseExpr() PErr!*Expr {
    var l = try parseAnd();
    while (peekK() == .oror) {
        const line = curLine();
        tpos += 1;
        const r = try parseAnd();
        l = try newE(.{ .kind = .or_, .line = line, .a = l, .b = r });
    }
    return l;
}

fn parseAnd() PErr!*Expr {
    var l = try parseEq();
    while (peekK() == .andand) {
        const line = curLine();
        tpos += 1;
        const r = try parseEq();
        l = try newE(.{ .kind = .and_, .line = line, .a = l, .b = r });
    }
    return l;
}

fn parseEq() PErr!*Expr {
    const l = try parseRel();
    const k = peekK();
    if (k == .eq or k == .ne) {
        const line = curLine();
        tpos += 1;
        const r = try parseRel();
        const op: BO = if (k == .eq) .eq else .ne;
        return newE(.{ .kind = .binop, .op = op, .line = line, .a = l, .b = r });
    }
    return l;
}

fn parseRel() PErr!*Expr {
    const l = try parseSum();
    if (relOp(peekK())) |op| {
        const line = curLine();
        tpos += 1;
        const r = try parseSum();
        return newE(.{ .kind = .binop, .op = op, .line = line, .a = l, .b = r });
    }
    return l;
}

fn parseSum() PErr!*Expr {
    var l = try parseProduct();
    while (true) {
        const k = peekK();
        if (k != .plus and k != .minus) break;
        const line = curLine();
        tpos += 1;
        const r = try parseProduct();
        const op: BO = if (k == .plus) .add else .sub;
        l = try newE(.{ .kind = .binop, .op = op, .line = line, .a = l, .b = r });
    }
    return l;
}

fn parseProduct() PErr!*Expr {
    var l = try parseUnary();
    while (true) {
        const k = peekK();
        if (k != .star and k != .slash and k != .percent) break;
        const line = curLine();
        tpos += 1;
        const r = try parseUnary();
        const op: BO = if (k == .star) .mul else if (k == .slash) .div else .mod;
        l = try newE(.{ .kind = .binop, .op = op, .line = line, .a = l, .b = r });
    }
    return l;
}

fn parseUnary() PErr!*Expr {
    const k = peekK();
    if (k == .minus or k == .bang) {
        const line = curLine();
        tpos += 1;
        const e = try parseUnary();
        const ek: EK = if (k == .minus) .neg else .not;
        return newE(.{ .kind = ek, .line = line, .a = e });
    }
    return parsePostfix();
}

fn parsePostfix() PErr!*Expr {
    var e = try parsePrimary();
    while (peekK() == .lbrack) {
        const line = curLine();
        tpos += 1;
        const idx = try parseExpr();
        try expect(.rbrack);
        e = try newE(.{ .kind = .index, .line = line, .a = e, .b = idx });
    }
    return e;
}

fn parseList(close: TK) PErr![]*Expr {
    var v: Vec(*Expr) = .{};
    if (peekK() == close) {
        tpos += 1;
        return v.slice();
    }
    while (true) {
        const e = try parseExpr();
        try v.push(e);
        if (peekK() == .comma) {
            tpos += 1;
            continue;
        }
        try expect(close);
        break;
    }
    return v.slice();
}

fn parsePrimary() PErr!*Expr {
    const k = peekK();
    const line = curLine();
    switch (k) {
        .int => {
            const v = toks[tpos].val;
            tpos += 1;
            return newE(.{ .kind = .lit, .line = line, .val = v });
        },
        .ident => {
            const name = tokText(tpos);
            tpos += 1;
            if (peekK() == .lparen) {
                tpos += 1;
                const args = try parseList(.rparen);
                return newE(.{ .kind = .call, .line = line, .name = name, .args = args });
            }
            return newE(.{ .kind = .var_, .line = line, .name = name });
        },
        .kw_array => {
            tpos += 1;
            try expect(.lparen);
            const e = try parseExpr();
            try expect(.rparen);
            return newE(.{ .kind = .newarr, .line = line, .a = e });
        },
        .kw_len => {
            tpos += 1;
            try expect(.lparen);
            const e = try parseExpr();
            try expect(.rparen);
            return newE(.{ .kind = .len, .line = line, .a = e });
        },
        .lparen => {
            tpos += 1;
            const e = try parseExpr();
            try expect(.rparen);
            return newE(.{ .kind = .paren, .line = line, .a = e });
        },
        .lbrack => {
            tpos += 1;
            const args = try parseList(.rbrack);
            return newE(.{ .kind = .arr, .line = line, .args = args });
        },
        else => return fail(),
    }
}

fn parseStmtsToRbrace() PErr![]*Stmt {
    var v: Vec(*Stmt) = .{};
    while (peekK() != .rbrace) {
        const s = try parseStmt();
        try v.push(s);
    }
    tpos += 1;
    return v.slice();
}

fn parseBlock() PErr![]*Stmt {
    try expect(.lbrace);
    const saved = scope_start;
    scope_start = names.len;
    const stmts = try parseStmtsToRbrace();
    names.len = scope_start;
    scope_start = saved;
    return stmts;
}

fn parseIf() PErr!*Stmt {
    const line = curLine();
    tpos += 1;
    try expect(.lparen);
    const c = try parseExpr();
    try expect(.rparen);
    const body = try parseBlock();
    var els: []*Stmt = &.{};
    if (peekK() == .kw_else) {
        tpos += 1;
        if (peekK() == .kw_if) {
            const s = try parseIf();
            const arr = try A.alloc(*Stmt, 1);
            arr[0] = s;
            els = arr;
        } else {
            els = try parseBlock();
        }
    }
    return newS(.{ .kind = .if_, .line = line, .e = c, .body = body, .els = els });
}

fn parseStmt() PErr!*Stmt {
    const k = peekK();
    const line = curLine();
    switch (k) {
        .kw_let => {
            tpos += 1;
            if (peekK() != .ident) return fail();
            const name = tokText(tpos);
            if (declaredHere(name)) return fail();
            tpos += 1;
            try expect(.assign);
            const e = try parseExpr();
            try expect(.semi);
            try names.push(name);
            return newS(.{ .kind = .let_, .line = line, .name = name, .e = e });
        },
        .kw_print => {
            tpos += 1;
            const e = try parseExpr();
            try expect(.semi);
            return newS(.{ .kind = .print_, .line = line, .e = e });
        },
        .kw_if => return parseIf(),
        .kw_while => {
            tpos += 1;
            try expect(.lparen);
            const c = try parseExpr();
            try expect(.rparen);
            loop_depth += 1;
            const body = try parseBlock();
            loop_depth -= 1;
            return newS(.{ .kind = .while_, .line = line, .e = c, .body = body });
        },
        .kw_break => {
            if (loop_depth == 0) return fail();
            tpos += 1;
            try expect(.semi);
            return newS(.{ .kind = .break_, .line = line });
        },
        .kw_continue => {
            if (loop_depth == 0) return fail();
            tpos += 1;
            try expect(.semi);
            return newS(.{ .kind = .continue_, .line = line });
        },
        .kw_return => {
            if (!in_func) return fail();
            tpos += 1;
            var e: ?*Expr = null;
            if (peekK() != .semi) {
                e = try parseExpr();
            }
            try expect(.semi);
            return newS(.{ .kind = .return_, .line = line, .e = e });
        },
        .lbrace => {
            const body = try parseBlock();
            return newS(.{ .kind = .block, .line = line, .body = body });
        },
        else => {
            const e = try parseExpr();
            if (peekK() == .assign) {
                var base = e;
                var count: usize = 0;
                while (base.kind == .index) {
                    count += 1;
                    base = base.a.?;
                }
                if (base.kind != .var_) return fail();
                const idx = try A.alloc(*Expr, count);
                const idx_lines = try A.alloc(u32, count);
                var cur = e;
                var i = count;
                while (cur.kind == .index) {
                    i -= 1;
                    idx[i] = cur.b.?;
                    idx_lines[i] = cur.line;
                    cur = cur.a.?;
                }
                tpos += 1;
                const rhs = try parseExpr();
                try expect(.semi);
                return newS(.{
                    .kind = .assign,
                    .line = line,
                    .name = base.name,
                    .name_line = base.line,
                    .idx = idx,
                    .idx_lines = idx_lines,
                    .e = rhs,
                });
            }
            try expect(.semi);
            return newS(.{ .kind = .expr_, .line = line, .e = e });
        },
    }
}

fn parseFunc() PErr!void {
    tpos += 1;
    if (peekK() != .ident) return fail();
    const name = tokText(tpos);
    for (funcs_p.slice()) |f| {
        if (std.mem.eql(u8, f.name, name)) return fail();
    }
    tpos += 1;
    try expect(.lparen);
    const saved_start = scope_start;
    scope_start = names.len;
    var params: Vec([]const u8) = .{};
    if (peekK() != .rparen) {
        while (true) {
            if (peekK() != .ident) return fail();
            const pn = tokText(tpos);
            if (declaredHere(pn)) return fail();
            try names.push(pn);
            try params.push(pn);
            tpos += 1;
            if (peekK() == .comma) {
                tpos += 1;
                continue;
            }
            break;
        }
    }
    try expect(.rparen);
    try expect(.lbrace);
    const saved_in = in_func;
    const saved_loop = loop_depth;
    in_func = true;
    loop_depth = 0;
    const body = try parseStmtsToRbrace();
    in_func = saved_in;
    loop_depth = saved_loop;
    names.len = scope_start;
    scope_start = saved_start;
    try funcs_p.push(.{ .name = name, .params = params.slice(), .body = body });
}

fn parseProgram() PErr![]*Stmt {
    var top: Vec(*Stmt) = .{};
    while (tpos < toks.len) {
        if (peekK() == .kw_fn) {
            try parseFunc();
        } else {
            const s = try parseStmt();
            try top.push(s);
        }
    }
    return top.slice();
}

// ---------- runtime ----------

fn rtErr(line: u32, kind: []const u8) RtErr {
    rt_line = line;
    rt_kind = kind;
    return error.Runtime;
}

fn intOf(v: Value, line: u32) RtErr!i64 {
    return switch (v) {
        .int => |x| x,
        .arr => rtErr(line, "type error"),
    };
}

fn indexGet(b: Value, i: Value, line: u32) RtErr!Value {
    const arr = switch (b) {
        .arr => |p| p,
        .int => return rtErr(line, "type error"),
    };
    const idx = switch (i) {
        .int => |x| x,
        .arr => return rtErr(line, "type error"),
    };
    if (idx < 0) return rtErr(line, "index out of range");
    const u: usize = @intCast(idx);
    if (u >= arr.items.len) return rtErr(line, "index out of range");
    return arr.items[u];
}

fn findVar(name: []const u8) ?usize {
    var i = vars.len;
    while (i > cur_base) {
        i -= 1;
        if (std.mem.eql(u8, vars.items[i].name, name)) return i;
    }
    return null;
}

fn findFunc(name: []const u8) ?usize {
    for (funcs, 0..) |f, i| {
        if (std.mem.eql(u8, f.name, name)) return i;
    }
    return null;
}

fn evalBin(e: *Expr) RtErr!Value {
    const l = try eval(e.a.?);
    const r = try eval(e.b.?);
    if (e.op == .eq or e.op == .ne) {
        const same: bool = switch (l) {
            .int => |x| switch (r) {
                .int => |y| x == y,
                .arr => return rtErr(e.line, "type error"),
            },
            .arr => |p| switch (r) {
                .arr => |q| p == q,
                .int => return rtErr(e.line, "type error"),
            },
        };
        const res = if (e.op == .eq) same else !same;
        return .{ .int = if (res) 1 else 0 };
    }
    const x = try intOf(l, e.line);
    const y = try intOf(r, e.line);
    switch (e.op) {
        .add => {
            const t = @addWithOverflow(x, y);
            if (t[1] != 0) return rtErr(e.line, "overflow");
            return .{ .int = t[0] };
        },
        .sub => {
            const t = @subWithOverflow(x, y);
            if (t[1] != 0) return rtErr(e.line, "overflow");
            return .{ .int = t[0] };
        },
        .mul => {
            const t = @mulWithOverflow(x, y);
            if (t[1] != 0) return rtErr(e.line, "overflow");
            return .{ .int = t[0] };
        },
        .div => {
            if (y == 0) return rtErr(e.line, "division by zero");
            if (y == -1 and x == std.math.minInt(i64)) return rtErr(e.line, "overflow");
            return .{ .int = @divTrunc(x, y) };
        },
        .mod => {
            if (y == 0) return rtErr(e.line, "division by zero");
            if (y == -1) return .{ .int = 0 };
            return .{ .int = @rem(x, y) };
        },
        .lt => return .{ .int = if (x < y) 1 else 0 },
        .le => return .{ .int = if (x <= y) 1 else 0 },
        .gt => return .{ .int = if (x > y) 1 else 0 },
        .ge => return .{ .int = if (x >= y) 1 else 0 },
        .eq, .ne => unreachable,
    }
}

fn evalCall(e: *Expr) RtErr!Value {
    const fi = findFunc(e.name) orelse return rtErr(e.line, "undefined function");
    const f = funcs[fi];
    if (e.args.len != f.params.len) return rtErr(e.line, "wrong argument count");
    const base = argv.len;
    for (e.args) |a| {
        const v = try eval(a);
        try argv.push(v);
    }
    if (depth >= 1000) return rtErr(e.line, "stack overflow");
    const saved_len = vars.len;
    const saved_base = cur_base;
    cur_base = vars.len;
    for (f.params, 0..) |pn, i| {
        try vars.push(.{ .name = pn, .val = argv.items[base + i] });
    }
    argv.len = base;
    depth += 1;
    const st = try execBlock(f.body);
    depth -= 1;
    vars.len = saved_len;
    cur_base = saved_base;
    if (st == .ret) return ret_val;
    return .{ .int = 0 };
}

fn eval(e: *Expr) RtErr!Value {
    switch (e.kind) {
        .lit => return .{ .int = e.val },
        .paren => return eval(e.a.?),
        .var_ => {
            const i = findVar(e.name) orelse return rtErr(e.line, "undefined variable");
            return vars.items[i].val;
        },
        .index => {
            const b = try eval(e.a.?);
            const i = try eval(e.b.?);
            return indexGet(b, i, e.line);
        },
        .neg => {
            const x = try intOf(try eval(e.a.?), e.line);
            const t = @subWithOverflow(@as(i64, 0), x);
            if (t[1] != 0) return rtErr(e.line, "overflow");
            return .{ .int = t[0] };
        },
        .not => {
            const x = try intOf(try eval(e.a.?), e.line);
            return .{ .int = if (x == 0) 1 else 0 };
        },
        .and_ => {
            const l = try intOf(try eval(e.a.?), e.line);
            if (l == 0) return .{ .int = 0 };
            const r = try intOf(try eval(e.b.?), e.line);
            return .{ .int = if (r != 0) 1 else 0 };
        },
        .or_ => {
            const l = try intOf(try eval(e.a.?), e.line);
            if (l != 0) return .{ .int = 1 };
            const r = try intOf(try eval(e.b.?), e.line);
            return .{ .int = if (r != 0) 1 else 0 };
        },
        .binop => return evalBin(e),
        .call => return evalCall(e),
        .arr => {
            const base = argv.len;
            for (e.args) |a| {
                const v = try eval(a);
                try argv.push(v);
            }
            const items = try A.alloc(Value, e.args.len);
            @memcpy(items, argv.items[base .. base + e.args.len]);
            argv.len = base;
            const p = try A.create(Arr);
            p.* = .{ .items = items };
            return .{ .arr = p };
        },
        .newarr => {
            const n = try intOf(try eval(e.a.?), e.line);
            if (n < 0) return rtErr(e.line, "negative size");
            const cnt: usize = @intCast(n);
            const items = try A.alloc(Value, cnt);
            for (items) |*it| it.* = .{ .int = 0 };
            const p = try A.create(Arr);
            p.* = .{ .items = items };
            return .{ .arr = p };
        },
        .len => {
            const v = try eval(e.a.?);
            return switch (v) {
                .arr => |p| .{ .int = @intCast(p.items.len) },
                .int => rtErr(e.line, "type error"),
            };
        },
    }
}

fn execBlock(stmts: []*Stmt) RtErr!St {
    const saved = vars.len;
    for (stmts) |s| {
        const st = try execStmt(s);
        if (st != .normal) {
            vars.len = saved;
            return st;
        }
    }
    vars.len = saved;
    return .normal;
}

fn execStmt(s: *Stmt) RtErr!St {
    switch (s.kind) {
        .let_ => {
            const v = try eval(s.e.?);
            try vars.push(.{ .name = s.name, .val = v });
            return .normal;
        },
        .assign => {
            if (s.idx.len == 0) {
                const i = findVar(s.name) orelse return rtErr(s.name_line, "undefined variable");
                const v = try eval(s.e.?);
                vars.items[i].val = v;
                return .normal;
            }
            const vi = findVar(s.name) orelse return rtErr(s.name_line, "undefined variable");
            var cur = vars.items[vi].val;
            const k = s.idx.len;
            var j: usize = 0;
            while (j + 1 < k) : (j += 1) {
                const iv = try eval(s.idx[j]);
                cur = try indexGet(cur, iv, s.idx_lines[j]);
            }
            const ik = try eval(s.idx[k - 1]);
            const v = try eval(s.e.?);
            const last_line = s.idx_lines[k - 1];
            const arr = switch (cur) {
                .arr => |p| p,
                .int => return rtErr(last_line, "type error"),
            };
            const ii = switch (ik) {
                .int => |x| x,
                .arr => return rtErr(last_line, "type error"),
            };
            if (ii < 0) return rtErr(last_line, "index out of range");
            const u: usize = @intCast(ii);
            if (u >= arr.items.len) return rtErr(last_line, "index out of range");
            arr.items[u] = v;
            return .normal;
        },
        .expr_ => {
            _ = try eval(s.e.?);
            return .normal;
        },
        .print_ => {
            const v = try eval(s.e.?);
            printValue(v);
            emit("\n");
            return .normal;
        },
        .if_ => {
            const c = try intOf(try eval(s.e.?), s.line);
            if (c != 0) return execBlock(s.body);
            if (s.els.len > 0) return execBlock(s.els);
            return .normal;
        },
        .while_ => {
            while (true) {
                const c = try intOf(try eval(s.e.?), s.line);
                if (c == 0) break;
                const st = try execBlock(s.body);
                if (st == .brk) break;
                if (st == .ret) return .ret;
            }
            return .normal;
        },
        .break_ => return .brk,
        .continue_ => return .cont,
        .return_ => {
            if (s.e) |ex| {
                ret_val = try eval(ex);
            } else {
                ret_val = .{ .int = 0 };
            }
            return .ret;
        },
        .block => return execBlock(s.body),
    }
}

fn printValue(v: Value) void {
    switch (v) {
        .int => |x| {
            var buf: [32]u8 = undefined;
            const s = std.fmt.bufPrint(&buf, "{d}", .{x}) catch return;
            emit(s);
        },
        .arr => |p| printArr(p),
    }
}

fn printArr(p: *Arr) void {
    var i: usize = 0;
    while (i < pdepth) : (i += 1) {
        if (pstack[i] == p) {
            emit("[...]");
            return;
        }
    }
    emit("[");
    pstack[pdepth] = p;
    pdepth += 1;
    for (p.items, 0..) |it, idx| {
        if (idx > 0) emit(", ");
        printValue(it);
    }
    pdepth -= 1;
    emit("]");
}

pub fn main() void {
    var arena_state = std.heap.ArenaAllocator.init(std.heap.page_allocator);
    A = arena_state.allocator();

    var inbuf = A.alloc(u8, 1 << 16) catch return;
    var ilen: usize = 0;
    while (true) {
        if (ilen == inbuf.len) {
            const nb = A.alloc(u8, inbuf.len * 2) catch return;
            @memcpy(nb[0..ilen], inbuf[0..ilen]);
            inbuf = nb;
        }
        const r = std.os.linux.read(0, inbuf[ilen..].ptr, inbuf.len - ilen);
        const n: isize = @bitCast(r);
        if (n <= 0) break;
        ilen += @intCast(n);
    }

    src_g = inbuf[0..ilen];
    toks = lex(src_g) catch return;

    const top = parseProgram() catch |e| {
        if (e == error.Syntax) {
            var buf: [64]u8 = undefined;
            const msg = std.fmt.bufPrint(&buf, "SYNTAX ERROR line {d}\n", .{syntax_line}) catch "";
            emit(msg);
        }
        flushOut();
        return;
    };

    funcs = funcs_p.slice();

    _ = execBlock(top) catch |e| {
        if (e == error.Runtime) {
            var buf: [256]u8 = undefined;
            const msg = std.fmt.bufPrint(&buf, "RUNTIME ERROR line {d}: {s}\n", .{ rt_line, rt_kind }) catch "";
            emit(msg);
        }
        flushOut();
        return;
    };

    flushOut();
}
```