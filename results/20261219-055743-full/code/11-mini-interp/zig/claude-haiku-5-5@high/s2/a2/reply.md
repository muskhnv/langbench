```zig
const std = @import("std");

const NONE: u32 = std.math.maxInt(u32);
const MAXT = 1 << 17;
const MAXN = 1 << 17;
const MAXI = 1 << 17;
const MAXF = 1 << 14;
const VCAP = 1 << 20;
const ACAP = 1 << 17;
const ACTIVE = 1 << 16;
const MAXARR = 1 << 21;
const MAXVAL = 1 << 21;
const IBUF = 1 << 17;
const OBUF = 1 << 16;

const TK = enum(u8) {
    int, ident, invalid,
    kw_fn, kw_let, kw_if, kw_else, kw_while, kw_break, kw_continue, kw_return, kw_print, kw_array, kw_len,
    plus, minus, star, slash, percent, eqeq, ne, lt, le, gt, ge, andand, oror, bang, assign,
    lp, rp, lb, rb, lc, rc, comma, semi,
    eof,
};

const Tok = struct { kind: TK, start: u32, len: u32, line: u32, val: i64 };

var toks: [MAXT]Tok = undefined;
var nt: usize = 0;
var src: []const u8 = "";
var ibuf: [IBUF]u8 = undefined;
var obuf: [OBUF]u8 = undefined;
var opos: usize = 0;

fn flush() void {
    var off: usize = 0;
    while (off < opos) {
        const rc = std.os.linux.write(1, obuf[off..opos].ptr, opos - off);
        const sr: isize = @bitCast(rc);
        if (sr <= 0) break;
        off += @as(usize, @intCast(sr));
    }
    opos = 0;
}

fn outc(c: u8) void {
    if (opos == obuf.len) flush();
    obuf[opos] = c;
    opos += 1;
}

fn outs(s: []const u8) void {
    for (s) |c| outc(c);
}

fn outU64(x: u64) void {
    var buf: [32]u8 = undefined;
    var n: usize = 0;
    var m = x;
    if (m == 0) {
        outc('0');
        return;
    }
    while (m > 0) {
        buf[n] = '0' + @as(u8, @intCast(m % 10));
        n += 1;
        m /= 10;
    }
    while (n > 0) {
        n -= 1;
        outc(buf[n]);
    }
}

fn writeInt(v: i64) void {
    var m: u64 = undefined;
    if (v < 0) {
        outc('-');
        m = @as(u64, @intCast(-(v + 1))) + 1;
    } else {
        m = @as(u64, @intCast(v));
    }
    outU64(m);
}

fn readInput() []const u8 {
    var len: usize = 0;
    while (len < ibuf.len) {
        const rc = std.os.linux.read(0, ibuf[len..].ptr, ibuf.len - len);
        const sr: isize = @bitCast(rc);
        if (sr <= 0) break;
        len += @as(usize, @intCast(sr));
    }
    return ibuf[0..len];
}

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') or c == '_';
}

const KW = struct { name: []const u8, kind: TK };
const keywords = [_]KW{
    .{ .name = "fn", .kind = .kw_fn },
    .{ .name = "let", .kind = .kw_let },
    .{ .name = "if", .kind = .kw_if },
    .{ .name = "else", .kind = .kw_else },
    .{ .name = "while", .kind = .kw_while },
    .{ .name = "break", .kind = .kw_break },
    .{ .name = "continue", .kind = .kw_continue },
    .{ .name = "return", .kind = .kw_return },
    .{ .name = "print", .kind = .kw_print },
    .{ .name = "array", .kind = .kw_array },
    .{ .name = "len", .kind = .kw_len },
};

fn addTok(kind: TK, start: usize, len: usize, line: u32, val: i64) void {
    toks[nt] = .{ .kind = kind, .start = @intCast(start), .len = @intCast(len), .line = line, .val = val };
    nt += 1;
}

fn lex() void {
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
            var v: i64 = 0;
            var ok = true;
            for (src[start..i]) |d| {
                const dig: i64 = d - '0';
                if (v > @divTrunc(std.math.maxInt(i64) - dig, 10)) {
                    ok = false;
                    break;
                }
                v = v * 10 + dig;
            }
            addTok(if (ok) TK.int else TK.invalid, start, i - start, line, v);
            continue;
        }
        if (isAlpha(c)) {
            while (i < src.len and (isAlpha(src[i]) or isDigit(src[i]))) i += 1;
            const text = src[start..i];
            var kind: TK = .ident;
            for (keywords) |kw| {
                if (std.mem.eql(u8, kw.name, text)) {
                    kind = kw.kind;
                    break;
                }
            }
            addTok(kind, start, i - start, line, 0);
            continue;
        }
        if (i + 1 < src.len) {
            const c2 = src[i + 1];
            var two: ?TK = null;
            if (c == '=' and c2 == '=') two = .eqeq;
            if (c == '!' and c2 == '=') two = .ne;
            if (c == '<' and c2 == '=') two = .le;
            if (c == '>' and c2 == '=') two = .ge;
            if (c == '&' and c2 == '&') two = .andand;
            if (c == '|' and c2 == '|') two = .oror;
            if (two) |tk2| {
                addTok(tk2, start, 2, line, 0);
                i += 2;
                continue;
            }
        }
        const single: TK = switch (c) {
            '+' => .plus,
            '-' => .minus,
            '*' => .star,
            '/' => .slash,
            '%' => .percent,
            '<' => .lt,
            '>' => .gt,
            '!' => .bang,
            '=' => .assign,
            '(' => .lp,
            ')' => .rp,
            '[' => .lb,
            ']' => .rb,
            '{' => .lc,
            '}' => .rc,
            ',' => .comma,
            ';' => .semi,
            else => .invalid,
        };
        addTok(single, start, 1, line, 0);
        i += 1;
    }
}

// ---------------- AST ----------------

const NK = enum(u8) {
    e_int, e_var, e_index, e_call, e_arr, e_arrnew, e_len, e_neg, e_not,
    e_add, e_sub, e_mul, e_div, e_mod, e_eq, e_ne, e_lt, e_le, e_gt, e_ge, e_and, e_or,
    s_let, s_assign, s_expr, s_print, s_if, s_while, s_break, s_continue, s_return, s_block,
};

const Node = struct { k: NK, tok: u32, a: u32, b: u32, c: u32, d: u32, v: i64 };
const Item = struct { e: u32, t: u32 };
const Span = struct { start: u32, count: u32 };
const FuncDef = struct { name: u32, pstart: u32, pcount: u32, body: u32 };

var nd: [MAXN]Node = undefined;
var nn: usize = 0;
var it: [MAXI]Item = undefined;
var ni: usize = 0;
var stk: [MAXI]Item = undefined;
var stk_len: usize = 0;
var fns: [MAXF]FuncDef = undefined;
var nf: usize = 0;
var decl: [MAXI]u32 = undefined;
var decl_len: usize = 0;
var block_mark: usize = 0;
var loop_depth: u32 = 0;
var in_func: bool = false;

const SynError = error{Syntax};
var syn_line: u32 = 0;
var p: usize = 0;

fn mk(k: NK, tok: usize, a: u32, b: u32, c: u32, d: u32, v: i64) u32 {
    nd[nn] = .{ .k = k, .tok = @intCast(tok), .a = a, .b = b, .c = c, .d = d, .v = v };
    nn += 1;
    return @intCast(nn - 1);
}

fn cur() TK {
    return if (p < nt) toks[p].kind else .eof;
}

fn failAt(idx: usize) SynError {
    syn_line = if (idx < nt) toks[idx].line else if (nt > 0) toks[nt - 1].line else 1;
    return error.Syntax;
}

fn expect(k: TK) SynError!void {
    if (cur() != k) return failAt(p);
    p += 1;
}

fn tokText(i: u32) []const u8 {
    return src[toks[i].start .. toks[i].start + toks[i].len];
}

fn sameName(a: u32, b: u32) bool {
    return std.mem.eql(u8, tokText(a), tokText(b));
}

fn declaredHere(name: u32) bool {
    var i = block_mark;
    while (i < decl_len) : (i += 1) {
        if (sameName(decl[i], name)) return true;
    }
    return false;
}

fn commitStk(base: usize) Span {
    const start = ni;
    var j = base;
    while (j < stk_len) : (j += 1) {
        it[ni] = stk[j];
        ni += 1;
    }
    const sp = Span{ .start = @intCast(start), .count = @intCast(stk_len - base) };
    stk_len = base;
    return sp;
}

fn parseList(closer: TK) SynError!Span {
    const base = stk_len;
    if (cur() != closer) {
        while (true) {
            const e = try parseExpr();
            stk[stk_len] = .{ .e = e, .t = 0 };
            stk_len += 1;
            if (cur() == .comma) {
                p += 1;
            } else {
                break;
            }
        }
    }
    try expect(closer);
    return commitStk(base);
}

fn parseExpr() SynError!u32 {
    var l = try parseAnd();
    while (cur() == .oror) {
        const t = p;
        p += 1;
        const r = try parseAnd();
        l = mk(.e_or, t, l, r, 0, 0, 0);
    }
    return l;
}

fn parseAnd() SynError!u32 {
    var l = try parseEq();
    while (cur() == .andand) {
        const t = p;
        p += 1;
        const r = try parseEq();
        l = mk(.e_and, t, l, r, 0, 0, 0);
    }
    return l;
}

fn parseEq() SynError!u32 {
    const l = try parseRel();
    if (cur() == .eqeq or cur() == .ne) {
        const t = p;
        const k: NK = if (cur() == .eqeq) .e_eq else .e_ne;
        p += 1;
        const r = try parseRel();
        return mk(k, t, l, r, 0, 0, 0);
    }
    return l;
}

fn parseRel() SynError!u32 {
    const l = try parseSum();
    const c = cur();
    if (c == .lt or c == .le or c == .gt or c == .ge) {
        const t = p;
        const k: NK = switch (c) {
            .lt => .e_lt,
            .le => .e_le,
            .gt => .e_gt,
            else => .e_ge,
        };
        p += 1;
        const r = try parseSum();
        return mk(k, t, l, r, 0, 0, 0);
    }
    return l;
}

fn parseSum() SynError!u32 {
    var l = try parseProd();
    while (cur() == .plus or cur() == .minus) {
        const t = p;
        const k: NK = if (cur() == .plus) .e_add else .e_sub;
        p += 1;
        const r = try parseProd();
        l = mk(k, t, l, r, 0, 0, 0);
    }
    return l;
}

fn parseProd() SynError!u32 {
    var l = try parseUnary();
    while (cur() == .star or cur() == .slash or cur() == .percent) {
        const t = p;
        const c = cur();
        const k: NK = switch (c) {
            .star => .e_mul,
            .slash => .e_div,
            else => .e_mod,
        };
        p += 1;
        const r = try parseUnary();
        l = mk(k, t, l, r, 0, 0, 0);
    }
    return l;
}

fn parseUnary() SynError!u32 {
    if (cur() == .minus or cur() == .bang) {
        const t = p;
        const k: NK = if (cur() == .minus) .e_neg else .e_not;
        p += 1;
        const o = try parseUnary();
        return mk(k, t, o, 0, 0, 0, 0);
    }
    return parsePostfix();
}

fn parsePostfix() SynError!u32 {
    var e = try parsePrimary();
    while (cur() == .lb) {
        const t = p;
        p += 1;
        const idx = try parseExpr();
        try expect(.rb);
        e = mk(.e_index, t, e, idx, 0, 0, 0);
    }
    return e;
}

fn parsePrimary() SynError!u32 {
    switch (cur()) {
        .int => {
            const t = p;
            p += 1;
            return mk(.e_int, t, 0, 0, 0, 0, toks[t].val);
        },
        .ident => {
            const t = p;
            p += 1;
            if (cur() == .lp) {
                p += 1;
                const sp = try parseList(.rp);
                return mk(.e_call, t, 0, 0, sp.start, sp.count, 0);
            }
            return mk(.e_var, t, 0, 0, 0, 0, 0);
        },
        .kw_array => {
            const t = p;
            p += 1;
            try expect(.lp);
            const e = try parseExpr();
            try expect(.rp);
            return mk(.e_arrnew, t, e, 0, 0, 0, 0);
        },
        .kw_len => {
            const t = p;
            p += 1;
            try expect(.lp);
            const e = try parseExpr();
            try expect(.rp);
            return mk(.e_len, t, e, 0, 0, 0, 0);
        },
        .lp => {
            p += 1;
            const e = try parseExpr();
            try expect(.rp);
            return e;
        },
        .lb => {
            const t = p;
            p += 1;
            const sp = try parseList(.rb);
            return mk(.e_arr, t, 0, 0, sp.start, sp.count, 0);
        },
        else => return failAt(p),
    }
}

fn parseExprStmt() SynError!u32 {
    const start = p;
    const e = try parseExpr();
    if (cur() == .assign) {
        if (toks[start].kind != .ident) return failAt(p);
        var root = e;
        var cnt: u32 = 0;
        while (nd[root].k == .e_index) {
            cnt += 1;
            root = nd[root].a;
        }
        if (nd[root].k != .e_var) return failAt(p);
        p += 1;
        const val = try parseExpr();
        try expect(.semi);
        const st = ni;
        ni += cnt;
        var cn = e;
        var j: u32 = cnt;
        while (nd[cn].k == .e_index) {
            j -= 1;
            it[st + j] = .{ .e = nd[cn].b, .t = nd[cn].tok };
            cn = nd[cn].a;
        }
        return mk(.s_assign, start, nd[root].tok, val, @intCast(st), cnt, 0);
    }
    try expect(.semi);
    return mk(.s_expr, start, e, 0, 0, 0, 0);
}

fn parseBlockBody() SynError!u32 {
    if (cur() != .lc) return failAt(p);
    const t = p;
    p += 1;
    const base = stk_len;
    while (cur() != .rc) {
        const s = try parseStatement();
        stk[stk_len] = .{ .e = s, .t = 0 };
        stk_len += 1;
    }
    p += 1;
    const sp = commitStk(base);
    return mk(.s_block, t, 0, 0, sp.start, sp.count, 0);
}

fn parseBlock() SynError!u32 {
    const saved_mark = block_mark;
    const saved_decl = decl_len;
    block_mark = decl_len;
    const r = try parseBlockBody();
    block_mark = saved_mark;
    decl_len = saved_decl;
    return r;
}

fn parseIf() SynError!u32 {
    const t = p;
    p += 1;
    try expect(.lp);
    const c = try parseExpr();
    try expect(.rp);
    const th = try parseBlock();
    var els: u32 = NONE;
    if (cur() == .kw_else) {
        p += 1;
        if (cur() == .lc) {
            els = try parseBlock();
        } else if (cur() == .kw_if) {
            els = try parseIf();
        } else {
            return failAt(p);
        }
    }
    return mk(.s_if, t, c, th, els, 0, 0);
}

fn parseStatement() SynError!u32 {
    switch (cur()) {
        .kw_let => {
            const t = p;
            p += 1;
            if (cur() != .ident) return failAt(p);
            const name = p;
            if (declaredHere(@intCast(name))) return failAt(p);
            p += 1;
            try expect(.assign);
            const e = try parseExpr();
            try expect(.semi);
            decl[decl_len] = @intCast(name);
            decl_len += 1;
            return mk(.s_let, t, @intCast(name), 0, e, 0, 0);
        },
        .kw_print => {
            const t = p;
            p += 1;
            const e = try parseExpr();
            try expect(.semi);
            return mk(.s_print, t, e, 0, 0, 0, 0);
        },
        .kw_if => return parseIf(),
        .kw_while => {
            const t = p;
            p += 1;
            try expect(.lp);
            const c = try parseExpr();
            try expect(.rp);
            loop_depth += 1;
            const body = try parseBlock();
            loop_depth -= 1;
            return mk(.s_while, t, c, body, 0, 0, 0);
        },
        .kw_break, .kw_continue => {
            const t = p;
            if (loop_depth == 0) return failAt(p);
            p += 1;
            try expect(.semi);
            const k: NK = if (toks[t].kind == .kw_break) .s_break else .s_continue;
            return mk(k, t, 0, 0, 0, 0, 0);
        },
        .kw_return => {
            const t = p;
            if (!in_func) return failAt(p);
            p += 1;
            var e: u32 = NONE;
            if (cur() != .semi) e = try parseExpr();
            try expect(.semi);
            return mk(.s_return, t, e, 0, 0, 0, 0);
        },
        .lc => return parseBlock(),
        else => return parseExprStmt(),
    }
}

fn parseFuncDef() SynError!void {
    p += 1;
    if (cur() != .ident) return failAt(p);
    const name = p;
    for (fns[0..nf]) |f| {
        if (sameName(f.name, @intCast(name))) return failAt(p);
    }
    p += 1;
    try expect(.lp);
    const saved_mark = block_mark;
    const saved_decl = decl_len;
    block_mark = decl_len;
    const base = stk_len;
    if (cur() != .rp) {
        while (true) {
            if (cur() != .ident) return failAt(p);
            const pn = p;
            if (declaredHere(@intCast(pn))) return failAt(p);
            decl[decl_len] = @intCast(pn);
            decl_len += 1;
            stk[stk_len] = .{ .e = @intCast(pn), .t = 0 };
            stk_len += 1;
            p += 1;
            if (cur() == .comma) {
                p += 1;
            } else {
                break;
            }
        }
    }
    try expect(.rp);
    const sp = commitStk(base);
    const saved_loop = loop_depth;
    const saved_in = in_func;
    loop_depth = 0;
    in_func = true;
    const body = try parseBlockBody();
    loop_depth = saved_loop;
    in_func = saved_in;
    block_mark = saved_mark;
    decl_len = saved_decl;
    fns[nf] = .{ .name = @intCast(name), .pstart = sp.start, .pcount = sp.count, .body = body };
    nf += 1;
}

fn parseProgram() SynError!u32 {
    block_mark = 0;
    decl_len = 0;
    const base = stk_len;
    while (p < nt) {
        if (cur() == .kw_fn) {
            try parseFuncDef();
        } else {
            const s = try parseStatement();
            stk[stk_len] = .{ .e = s, .t = 0 };
            stk_len += 1;
        }
    }
    const sp = commitStk(base);
    return mk(.s_block, 0, 0, 0, sp.start, sp.count, 0);
}

// ---------------- Runtime ----------------

const RtError = error{Runtime};
var rt_line: u32 = 0;
var rt_kind: []const u8 = "";

fn rtErr(tok: u32, kind: []const u8) RtError {
    rt_line = toks[tok].line;
    rt_kind = kind;
    return error.Runtime;
}

const ArrInfo = struct { start: u32, len: u32 };
const Value = union(enum) { int: i64, arr: u32 };
const Flow = enum { normal, brk, cont, ret };
const VarEnt = struct { name: u32, val: Value };

var arrs: [MAXARR]ArrInfo = undefined;
var narr: usize = 0;
var vals: [MAXVAL]Value = undefined;
var nvals: usize = 0;
var vstack: [VCAP]VarEnt = undefined;
var vtop: usize = 0;
var frame_base: usize = 0;
var astk: [ACAP]Value = undefined;
var atop: usize = 0;
var depth: u32 = 0;
var ret_val: Value = .{ .int = 0 };
var active: [ACTIVE]u32 = undefined;
var nact: usize = 0;

fn newArr(n: usize) u32 {
    if (nvals + n > MAXVAL or narr >= MAXARR) @panic("out of memory");
    const id = narr;
    narr += 1;
    arrs[id] = .{ .start = @intCast(nvals), .len = @intCast(n) };
    var j: usize = 0;
    while (j < n) : (j += 1) {
        vals[nvals + j] = .{ .int = 0 };
    }
    nvals += n;
    return @intCast(id);
}

fn intOf(v: Value, tok: u32) RtError!i64 {
    switch (v) {
        .int => |x| return x,
        .arr => return rtErr(tok, "type error"),
    }
}

fn arrOf(v: Value, tok: u32) RtError!u32 {
    switch (v) {
        .arr => |a| return a,
        .int => return rtErr(tok, "type error"),
    }
}

fn elemIndex(id: u32, i: i64) usize {
    return @as(usize, arrs[id].start) + @as(usize, @intCast(i));
}

fn indexGet(base: Value, idx: Value, tok: u32) RtError!Value {
    const id = try arrOf(base, tok);
    const i = try intOf(idx, tok);
    if (i < 0 or i >= @as(i64, arrs[id].len)) return rtErr(tok, "index out of range");
    return vals[elemIndex(id, i)];
}

fn findVar(name: u32) ?usize {
    var i = vtop;
    while (i > frame_base) {
        i -= 1;
        if (sameName(vstack[i].name, name)) return i;
    }
    return null;
}

fn findFunc(name: u32) ?usize {
    for (fns[0..nf], 0..) |f, i| {
        if (sameName(f.name, name)) return i;
    }
    return null;
}

fn binop(k: NK, l: Value, r: Value, tok: u32) RtError!Value {
    if (k == .e_eq or k == .e_ne) {
        var same = false;
        switch (l) {
            .int => |a| {
                same = a == (try intOf(r, tok));
            },
            .arr => |a| {
                same = a == (try arrOf(r, tok));
            },
        }
        const res = if (k == .e_eq) same else !same;
        return .{ .int = if (res) 1 else 0 };
    }
    const a = try intOf(l, tok);
    const b = try intOf(r, tok);
    const mn = std.math.minInt(i64);
    switch (k) {
        .e_add => {
            const s = a +% b;
            if (((a ^ s) & (b ^ s)) < 0) return rtErr(tok, "overflow");
            return .{ .int = s };
        },
        .e_sub => {
            const s = a -% b;
            if (((a ^ b) & (a ^ s)) < 0) return rtErr(tok, "overflow");
            return .{ .int = s };
        },
        .e_mul => {
            if (a == 0 or b == 0) return .{ .int = 0 };
            if ((a == -1 and b == mn) or (b == -1 and a == mn)) return rtErr(tok, "overflow");
            const pr = a *% b;
            if (@divTrunc(pr, b) != a) return rtErr(tok, "overflow");
            return .{ .int = pr };
        },
        .e_div => {
            if (b == 0) return rtErr(tok, "division by zero");
            if (a == mn and b == -1) return rtErr(tok, "overflow");
            return .{ .int = @divTrunc(a, b) };
        },
        .e_mod => {
            if (b == 0) return rtErr(tok, "division by zero");
            if (b == -1) return .{ .int = 0 };
            return .{ .int = @rem(a, b) };
        },
        .e_lt => return .{ .int = if (a < b) 1 else 0 },
        .e_le => return .{ .int = if (a <= b) 1 else 0 },
        .e_gt => return .{ .int = if (a > b) 1 else 0 },
        .e_ge => return .{ .int = if (a >= b) 1 else 0 },
        else => unreachable,
    }
}

fn eval(e: u32) RtError!Value {
    const n = nd[e];
    switch (n.k) {
        .e_int => return .{ .int = n.v },
        .e_var => {
            if (findVar(n.tok)) |i| return vstack[i].val;
            return rtErr(n.tok, "undefined variable");
        },
        .e_index => {
            const b = try eval(n.a);
            const i = try eval(n.b);
            return indexGet(b, i, n.tok);
        },
        .e_call => return evalCall(e),
        .e_arr => {
            const id = newArr(n.d);
            var j: u32 = 0;
            while (j < n.d) : (j += 1) {
                const v = try eval(it[n.c + j].e);
                vals[@as(usize, arrs[id].start) + j] = v;
            }
            return .{ .arr = id };
        },
        .e_arrnew => {
            const v = try eval(n.a);
            const k = try intOf(v, n.tok);
            if (k < 0) return rtErr(n.tok, "negative size");
            return .{ .arr = newArr(@intCast(k)) };
        },
        .e_len => {
            const v = try eval(n.a);
            const id = try arrOf(v, n.tok);
            return .{ .int = @as(i64, arrs[id].len) };
        },
        .e_neg => {
            const x = try intOf(try eval(n.a), n.tok);
            if (x == std.math.minInt(i64)) return rtErr(n.tok, "overflow");
            return .{ .int = -x };
        },
        .e_not => {
            const x = try intOf(try eval(n.a), n.tok);
            return .{ .int = if (x == 0) 1 else 0 };
        },
        .e_and => {
            const l = try intOf(try eval(n.a), n.tok);
            if (l == 0) return .{ .int = 0 };
            const r = try intOf(try eval(n.b), n.tok);
            return .{ .int = if (r != 0) 1 else 0 };
        },
        .e_or => {
            const l = try intOf(try eval(n.a), n.tok);
            if (l != 0) return .{ .int = 1 };
            const r = try intOf(try eval(n.b), n.tok);
            return .{ .int = if (r != 0) 1 else 0 };
        },
        else => {
            const l = try eval(n.a);
            const r = try eval(n.b);
            return binop(n.k, l, r, n.tok);
        },
    }
}

fn evalCall(e: u32) RtError!Value {
    const n = nd[e];
    const name = n.tok;
    const fi = findFunc(name) orelse return rtErr(name, "undefined function");
    const f = fns[fi];
    if (n.d != f.pcount) return rtErr(name, "wrong argument count");
    const abase = atop;
    var j: u32 = 0;
    while (j < n.d) : (j += 1) {
        const v = try eval(it[n.c + j].e);
        astk[atop] = v;
        atop += 1;
    }
    if (depth >= 1000) return rtErr(name, "stack overflow");
    depth += 1;
    const saved_fb = frame_base;
    const saved_vt = vtop;
    frame_base = vtop;
    var k: u32 = 0;
    while (k < f.pcount) : (k += 1) {
        vstack[vtop] = .{ .name = it[f.pstart + k].e, .val = astk[abase + k] };
        vtop += 1;
    }
    atop = abase;
    const fl = try exec(f.body);
    var result: Value = .{ .int = 0 };
    if (fl == .ret) result = ret_val;
    vtop = saved_vt;
    frame_base = saved_fb;
    depth -= 1;
    return result;
}

fn isActive(id: u32) bool {
    for (active[0..nact]) |x| {
        if (x == id) return true;
    }
    return false;
}

fn printArr(id: u32) void {
    active[nact] = id;
    nact += 1;
    outc('[');
    var j: u32 = 0;
    while (j < arrs[id].len) : (j += 1) {
        if (j > 0) outs(", ");
        const v = vals[@as(usize, arrs[id].start) + j];
        switch (v) {
            .int => |x| writeInt(x),
            .arr => |b| {
                if (isActive(b)) {
                    outs("[...]");
                } else {
                    printArr(b);
                }
            },
        }
    }
    outc(']');
    nact -= 1;
}

fn printVal(v: Value) void {
    switch (v) {
        .int => |x| writeInt(x),
        .arr => |a| printArr(a),
    }
}

fn exec(s: u32) RtError!Flow {
    const n = nd[s];
    switch (n.k) {
        .s_let => {
            const v = try eval(n.c);
            vstack[vtop] = .{ .name = n.a, .val = v };
            vtop += 1;
            return .normal;
        },
        .s_assign => {
            const vi = findVar(n.a) orelse return rtErr(n.a, "undefined variable");
            if (n.d == 0) {
                const v = try eval(n.b);
                vstack[vi].val = v;
                return .normal;
            }
            var cur_v = vstack[vi].val;
            var j: u32 = 0;
            while (j + 1 < n.d) : (j += 1) {
                const item = it[n.c + j];
                const idx = try eval(item.e);
                cur_v = try indexGet(cur_v, idx, item.t);
            }
            const last = it[n.c + n.d - 1];
            const idx = try eval(last.e);
            const v = try eval(n.b);
            const id = try arrOf(cur_v, last.t);
            const i = try intOf(idx, last.t);
            if (i < 0 or i >= @as(i64, arrs[id].len)) return rtErr(last.t, "index out of range");
            vals[elemIndex(id, i)] = v;
            return .normal;
        },
        .s_expr => {
            _ = try eval(n.a);
            return .normal;
        },
        .s_print => {
            const v = try eval(n.a);
            printVal(v);
            outc('\n');
            return .normal;
        },
        .s_if => {
            const c = try eval(n.a);
            const ci = switch (c) {
                .int => |x| x,
                .arr => return rtErr(n.tok, "type error"),
            };
            if (ci != 0) {
                return exec(n.b);
            } else if (n.c != NONE) {
                return exec(n.c);
            }
            return .normal;
        },
        .s_while => {
            while (true) {
                const c = try eval(n.a);
                const ci = switch (c) {
                    .int => |x| x,
                    .arr => return rtErr(n.tok, "type error"),
                };
                if (ci == 0) break;
                const fl = try exec(n.b);
                if (fl == .ret) return .ret;
                if (fl == .brk) break;
            }
            return .normal;
        },
        .s_break => return .brk,
        .s_continue => return .cont,
        .s_return => {
            if (n.a == NONE) {
                ret_val = .{ .int = 0 };
            } else {
                ret_val = try eval(n.a);
            }
            return .ret;
        },
        .s_block => {
            const mark = vtop;
            var flow: Flow = .normal;
            var j: u32 = 0;
            while (j < n.d) : (j += 1) {
                const fl = try exec(it[n.c + j].e);
                if (fl != .normal) {
                    flow = fl;
                    break;
                }
            }
            vtop = mark;
            return flow;
        },
        else => unreachable,
    }
}

pub fn main() void {
    src = readInput();
    lex();
    const top = parseProgram() catch {
        outs("SYNTAX ERROR line ");
        outU64(syn_line);
        outs("\n");
        flush();
        return;
    };
    _ = exec(top) catch {
        outs("RUNTIME ERROR line ");
        outU64(rt_line);
        outs(": ");
        outs(rt_kind);
        outs("\n");
        flush();
        return;
    };
    flush();
}
```