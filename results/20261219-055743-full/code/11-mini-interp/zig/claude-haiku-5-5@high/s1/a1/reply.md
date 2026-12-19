This is a complete Mini interpreter in one file. I haven't compiled or run it, so treat it as untested. It uses `std.posix.read`/`std.posix.write` for I/O, which I'm assuming still exist in Zig 0.17.

The design:
- **Lexer** produces tokens with line numbers. Out-of-range literals and unknown characters become `invalid` tokens.
- **Parser** is recursive descent that reports the first unexpected token. Static rules (break/continue placement, return placement, duplicate functions, parameters, and same-block lets) are checked at the token where they break, in source order. EOF reports the last token's line.
- **Interpreter** is a tree walker. Variables live on one stack with a per-call base index. Arguments are staged on a separate value stack so a callee's parameter names can't capture names in argument expressions. Break, continue and return propagate as statuses, and runtime errors use a Zig error plus a global line and kind.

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
        const n = std.posix.write(1, obuf[off..olen]) catch break;
        off += n;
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
