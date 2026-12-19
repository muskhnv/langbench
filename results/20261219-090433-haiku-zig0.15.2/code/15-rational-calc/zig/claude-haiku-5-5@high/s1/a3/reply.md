The bug was in `abs`. It went through `intRat`, which forces the denominator to 1, so `abs(-3/4)` printed `3` instead of `3/4`. It now keeps the value's denominator. The rest of the file is unchanged.

```zig
const std = @import("std");
const Allocator = std.mem.Allocator;
const Order = std.math.Order;

const ONE_ARR = [_]u32{1};
const TEN_ARR = [_]u32{10};
const B32: u64 = 0x1_0000_0000;

fn trimc(s: []const u32) []const u32 {
    var n = s.len;
    while (n > 0 and s[n - 1] == 0) n -= 1;
    return s[0..n];
}

fn magCmp(a: []const u32, b: []const u32) Order {
    if (a.len != b.len) return if (a.len < b.len) .lt else .gt;
    var i = a.len;
    while (i > 0) {
        i -= 1;
        if (a[i] != b[i]) return if (a[i] < b[i]) .lt else .gt;
    }
    return .eq;
}

fn magAdd(al: Allocator, a: []const u32, b: []const u32) Allocator.Error![]const u32 {
    const n = @max(a.len, b.len);
    const r = try al.alloc(u32, n + 1);
    var carry: u64 = 0;
    for (0..n) |i| {
        const ai: u64 = if (i < a.len) a[i] else 0;
        const bi: u64 = if (i < b.len) b[i] else 0;
        const s = ai + bi + carry;
        r[i] = @truncate(s);
        carry = s >> 32;
    }
    r[n] = @truncate(carry);
    return trimc(r);
}

fn magSub(al: Allocator, a: []const u32, b: []const u32) Allocator.Error![]const u32 {
    const r = try al.alloc(u32, a.len);
    var borrow: i64 = 0;
    for (0..a.len) |i| {
        const bi: i64 = if (i < b.len) b[i] else 0;
        var d: i64 = @as(i64, a[i]) - bi - borrow;
        if (d < 0) {
            d += @as(i64, 1) << 32;
            borrow = 1;
        } else {
            borrow = 0;
        }
        r[i] = @intCast(d);
    }
    return trimc(r);
}

fn magMul(al: Allocator, a: []const u32, b: []const u32) Allocator.Error![]const u32 {
    if (a.len == 0 or b.len == 0) return &[_]u32{};
    const r = try al.alloc(u32, a.len + b.len);
    @memset(r, 0);
    for (a, 0..) |ai, i| {
        var carry: u64 = 0;
        const aw: u64 = ai;
        for (b, 0..) |bj, j| {
            const t: u64 = @as(u64, r[i + j]) + aw * @as(u64, bj) + carry;
            r[i + j] = @truncate(t);
            carry = t >> 32;
        }
        r[i + b.len] = @truncate(carry);
    }
    return trimc(r);
}

fn mulSmallAdd(al: Allocator, a: []const u32, m: u32, add: u32) Allocator.Error![]const u32 {
    const r = try al.alloc(u32, a.len + 1);
    var carry: u64 = add;
    for (a, 0..) |ai, i| {
        const t: u64 = @as(u64, ai) * @as(u64, m) + carry;
        r[i] = @truncate(t);
        carry = t >> 32;
    }
    r[a.len] = @truncate(carry);
    return trimc(r);
}

fn magPow(al: Allocator, base: []const u32, e: u32) Allocator.Error![]const u32 {
    var result: []const u32 = &ONE_ARR;
    var b: []const u32 = base;
    var ee = e;
    while (ee > 0) {
        if ((ee & 1) == 1) result = try magMul(al, result, b);
        ee >>= 1;
        if (ee > 0) b = try magMul(al, b, b);
    }
    return result;
}

fn toDecimal(al: Allocator, mag: []const u32) Allocator.Error![]const u8 {
    if (mag.len == 0) return "0";
    const buf = try al.dupe(u32, mag);
    var len: usize = buf.len;
    const chunks = try al.alloc(u32, buf.len * 2 + 2);
    var nch: usize = 0;
    while (len > 0) {
        var rem: u64 = 0;
        var i: usize = len;
        while (i > 0) {
            i -= 1;
            const cur: u64 = (rem << 32) | buf[i];
            buf[i] = @intCast(cur / 1_000_000_000);
            rem = cur % 1_000_000_000;
        }
        chunks[nch] = @intCast(rem);
        nch += 1;
        while (len > 0 and buf[len - 1] == 0) len -= 1;
    }
    const out = try al.alloc(u8, nch * 9);
    var b: usize = 0;
    while (b < nch) : (b += 1) {
        var c: u32 = chunks[nch - 1 - b];
        var t: usize = 9;
        while (t > 0) {
            t -= 1;
            out[b * 9 + t] = '0' + @as(u8, @intCast(c % 10));
            c /= 10;
        }
    }
    var start: usize = 0;
    while (start + 1 < out.len and out[start] == '0') start += 1;
    return out[start..];
}

/// Divides u[0..ulen] by v (normalized, nonempty) in place.
/// Remainder is left in u[0..ret]; quotient (if q given) has length ulen-v.len+1.
/// u must have length >= ulen+1, vn length >= v.len.
fn divRemInPlace(u: []u32, ulen: usize, v: []const u32, vn: []u32, q: ?[]u32) usize {
    const n = v.len;
    if (ulen < n) return ulen;
    if (n == 1) {
        const d: u64 = v[0];
        var rem: u64 = 0;
        var i = ulen;
        while (i > 0) {
            i -= 1;
            const cur: u64 = (rem << 32) | u[i];
            if (q) |qq| qq[i] = @intCast(cur / d);
            rem = cur % d;
        }
        u[0] = @intCast(rem);
        return if (rem == 0) 0 else 1;
    }
    const L = ulen;
    const m = L - n;
    const s: u6 = @clz(v[n - 1]);
    const sh: u6 = 32 - s;
    var i: usize = n - 1;
    while (i > 0) : (i -= 1) {
        vn[i] = @truncate(((@as(u64, v[i]) << 32) | v[i - 1]) >> sh);
    }
    vn[0] = @truncate(@as(u64, v[0]) << s);

    u[L] = @truncate(@as(u64, u[L - 1]) >> sh);
    i = L - 1;
    while (i > 0) : (i -= 1) {
        u[i] = @truncate(((@as(u64, u[i]) << 32) | u[i - 1]) >> sh);
    }
    u[0] = @truncate(@as(u64, u[0]) << s);

    const vtop: u64 = vn[n - 1];
    const vsec: u64 = vn[n - 2];
    var j: usize = m + 1;
    while (j > 0) {
        j -= 1;
        const num: u64 = (@as(u64, u[j + n]) << 32) | u[j + n - 1];
        var qhat: u64 = num / vtop;
        var rhat: u64 = num % vtop;
        while (qhat >= B32 or qhat * vsec > ((rhat << 32) | u[j + n - 2])) {
            qhat -= 1;
            rhat += vtop;
            if (rhat >= B32) break;
        }
        var k: i64 = 0;
        var t: i64 = 0;
        for (0..n) |idx| {
            const p: u64 = qhat * vn[idx];
            const plo: i64 = @as(u32, @truncate(p));
            const phi: i64 = @intCast(p >> 32);
            t = @as(i64, u[idx + j]) - k - plo;
            u[idx + j] = @truncate(@as(u64, @bitCast(t)));
            k = phi - (t >> 32);
        }
        t = @as(i64, u[j + n]) - k;
        u[j + n] = @truncate(@as(u64, @bitCast(t)));
        if (t < 0) {
            qhat -= 1;
            var c: u64 = 0;
            for (0..n) |idx| {
                const sm: u64 = @as(u64, u[idx + j]) + vn[idx] + c;
                u[idx + j] = @truncate(sm);
                c = sm >> 32;
            }
            const cu: u32 = @truncate(c);
            u[j + n] +%= cu;
        }
        if (q) |qq| qq[j] = @intCast(qhat);
    }
    for (0..n) |idx| {
        u[idx] = @truncate(((@as(u64, u[idx + 1]) << 32) | u[idx]) >> s);
    }
    var rl: usize = n;
    while (rl > 0 and u[rl - 1] == 0) rl -= 1;
    return rl;
}

const DivRes = struct { q: []const u32, r: []const u32 };

fn magDivRem(al: Allocator, a: []const u32, b: []const u32) Allocator.Error!DivRes {
    if (magCmp(a, b) == .lt) return .{ .q = &[_]u32{}, .r = a };
    const buf = try al.alloc(u32, a.len + 1);
    @memcpy(buf[0..a.len], a);
    buf[a.len] = 0;
    const vn = try al.alloc(u32, b.len);
    const q = try al.alloc(u32, a.len - b.len + 1);
    const rl = divRemInPlace(buf, a.len, b, vn, q);
    return .{ .q = trimc(q), .r = buf[0..rl] };
}

fn magGcd(al: Allocator, a: []const u32, b: []const u32) Allocator.Error![]const u32 {
    if (a.len == 0) return b;
    if (b.len == 0) return a;
    const cap = @max(a.len, b.len) + 1;
    var x = try al.alloc(u32, cap);
    var y = try al.alloc(u32, cap);
    const vn = try al.alloc(u32, cap);
    @memcpy(x[0..a.len], a);
    @memcpy(y[0..b.len], b);
    var xl: usize = a.len;
    var yl: usize = b.len;
    while (yl > 0) {
        xl = divRemInPlace(x, xl, y[0..yl], vn, null);
        const tb = x;
        x = y;
        y = tb;
        const tl = xl;
        xl = yl;
        yl = tl;
    }
    return x[0..xl];
}

const Rat = struct { neg: bool, num: []const u32, den: []const u32 };

fn makeRat(al: Allocator, neg: bool, num: []const u32, den: []const u32) Allocator.Error!Rat {
    if (num.len == 0) return .{ .neg = false, .num = num, .den = &ONE_ARR };
    if (den.len == 1 and den[0] == 1) return .{ .neg = neg, .num = num, .den = den };
    const g = try magGcd(al, num, den);
    if (g.len == 1 and g[0] == 1) return .{ .neg = neg, .num = num, .den = den };
    const n2 = (try magDivRem(al, num, g)).q;
    const d2 = (try magDivRem(al, den, g)).q;
    return .{ .neg = neg, .num = n2, .den = d2 };
}

fn intRat(neg: bool, mag: []const u32) Rat {
    return .{ .neg = neg and mag.len > 0, .num = mag, .den = &ONE_ARR };
}

fn negRat(v: Rat) Rat {
    return .{ .neg = v.num.len > 0 and !v.neg, .num = v.num, .den = v.den };
}

fn ratAdd(al: Allocator, x: Rat, y: Rat) Allocator.Error!Rat {
    const p1 = try magMul(al, x.num, y.den);
    const p2 = try magMul(al, y.num, x.den);
    const d = try magMul(al, x.den, y.den);
    if (x.neg == y.neg) {
        return makeRat(al, x.neg, try magAdd(al, p1, p2), d);
    }
    return switch (magCmp(p1, p2)) {
        .lt => try makeRat(al, y.neg, try magSub(al, p2, p1), d),
        .eq => try makeRat(al, false, &[_]u32{}, d),
        .gt => try makeRat(al, x.neg, try magSub(al, p1, p2), d),
    };
}

fn ratMul(al: Allocator, x: Rat, y: Rat) Allocator.Error!Rat {
    const n = try magMul(al, x.num, y.num);
    const d = try magMul(al, x.den, y.den);
    return makeRat(al, x.neg != y.neg, n, d);
}

fn ratDiv(al: Allocator, x: Rat, y: Rat) Allocator.Error!Rat {
    const n = try magMul(al, x.num, y.den);
    const d = try magMul(al, x.den, y.num);
    return makeRat(al, x.neg != y.neg, n, d);
}

fn ratPow(al: Allocator, base: Rat, k: u32, neg_exp: bool) Allocator.Error!Rat {
    const pn = try magPow(al, base.num, k);
    const pd = try magPow(al, base.den, k);
    const sign = base.neg and (k & 1) == 1;
    if (!neg_exp) return .{ .neg = sign and pn.len > 0, .num = pn, .den = pd };
    return .{ .neg = sign, .num = pd, .den = pn };
}

fn ratFromDecimal(al: Allocator, txt: []const u8) Allocator.Error!Rat {
    var mag: []const u32 = &[_]u32{};
    var frac: u32 = 0;
    var after = false;
    for (txt) |c| {
        if (c == '.') {
            after = true;
            continue;
        }
        mag = try mulSmallAdd(al, mag, 10, c - '0');
        if (after) frac += 1;
    }
    const den = try magPow(al, &TEN_ARR, frac);
    return makeRat(al, false, mag, den);
}

// ---------- Tokens and parsing ----------

const TokKind = enum { num, name, op };
const Tok = struct { kind: TokKind, text: []const u8, ch: u8 };

const ParseErr = error{Syntax} || Allocator.Error;

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z');
}

fn tokenize(al: Allocator, line: []const u8) ParseErr![]Tok {
    const toks = try al.alloc(Tok, line.len);
    var n: usize = 0;
    var i: usize = 0;
    while (i < line.len) {
        const c = line[i];
        if (c == ' ' or c == '\t') {
            i += 1;
            continue;
        }
        if (isDigit(c)) {
            const start = i;
            while (i < line.len and isDigit(line[i])) i += 1;
            if (i + 1 < line.len and line[i] == '.' and isDigit(line[i + 1])) {
                i += 1;
                while (i < line.len and isDigit(line[i])) i += 1;
            }
            toks[n] = .{ .kind = .num, .text = line[start..i], .ch = 0 };
            n += 1;
        } else if (isAlpha(c) or c == '_') {
            const start = i;
            while (i < line.len and (isAlpha(line[i]) or isDigit(line[i]) or line[i] == '_')) i += 1;
            toks[n] = .{ .kind = .name, .text = line[start..i], .ch = 0 };
            n += 1;
        } else if (std.mem.indexOfScalar(u8, "+-*/^()=:", c) != null) {
            toks[n] = .{ .kind = .op, .text = line[i .. i + 1], .ch = c };
            n += 1;
            i += 1;
        } else {
            return error.Syntax;
        }
    }
    return toks[0..n];
}

const Op = enum { add, sub, mul, div };
const Func = enum { floor, ceil, round, abs, num, den };

const Node = union(enum) {
    lit: []const u8,
    variable: []const u8,
    func: struct { f: Func, arg: *const Node },
    neg: *const Node,
    bin: struct { op: Op, l: *const Node, r: *const Node },
    pow: struct { l: *const Node, r: *const Node },
};

const Parser = struct {
    toks: []const Tok,
    pos: usize,
    al: Allocator,
};

fn mk(al: Allocator, n: Node) Allocator.Error!*const Node {
    const p = try al.create(Node);
    p.* = n;
    return p;
}

fn isOp(p: *const Parser, c: u8) bool {
    return p.pos < p.toks.len and p.toks[p.pos].kind == .op and p.toks[p.pos].ch == c;
}

fn expectOp(p: *Parser, c: u8) ParseErr!void {
    if (!isOp(p, c)) return error.Syntax;
    p.pos += 1;
}

fn parseExpr(p: *Parser) ParseErr!*const Node {
    var l = try parseTerm(p);
    while (true) {
        if (isOp(p, '+')) {
            p.pos += 1;
            const r = try parseTerm(p);
            l = try mk(p.al, .{ .bin = .{ .op = .add, .l = l, .r = r } });
        } else if (isOp(p, '-')) {
            p.pos += 1;
            const r = try parseTerm(p);
            l = try mk(p.al, .{ .bin = .{ .op = .sub, .l = l, .r = r } });
        } else break;
    }
    return l;
}

fn parseTerm(p: *Parser) ParseErr!*const Node {
    var l = try parseFactor(p);
    while (true) {
        if (isOp(p, '*')) {
            p.pos += 1;
            const r = try parseFactor(p);
            l = try mk(p.al, .{ .bin = .{ .op = .mul, .l = l, .r = r } });
        } else if (isOp(p, '/')) {
            p.pos += 1;
            const r = try parseFactor(p);
            l = try mk(p.al, .{ .bin = .{ .op = .div, .l = l, .r = r } });
        } else break;
    }
    return l;
}

fn parseFactor(p: *Parser) ParseErr!*const Node {
    if (isOp(p, '-')) {
        p.pos += 1;
        const c = try parseFactor(p);
        return mk(p.al, .{ .neg = c });
    }
    return parsePower(p);
}

fn parsePower(p: *Parser) ParseErr!*const Node {
    const a = try parseAtom(p);
    if (isOp(p, '^')) {
        p.pos += 1;
        const e = try parseFactor(p);
        return mk(p.al, .{ .pow = .{ .l = a, .r = e } });
    }
    return a;
}

fn parseAtom(p: *Parser) ParseErr!*const Node {
    if (p.pos >= p.toks.len) return error.Syntax;
    const t = p.toks[p.pos];
    p.pos += 1;
    switch (t.kind) {
        .num => return mk(p.al, .{ .lit = t.text }),
        .name => {
            if (std.meta.stringToEnum(Func, t.text)) |f| {
                try expectOp(p, '(');
                const e = try parseExpr(p);
                try expectOp(p, ')');
                return mk(p.al, .{ .func = .{ .f = f, .arg = e } });
            }
            return mk(p.al, .{ .variable = t.text });
        },
        .op => {
            if (t.ch != '(') return error.Syntax;
            const e = try parseExpr(p);
            try expectOp(p, ')');
            return e;
        },
    }
}

const StmtKind = enum { assign, expr, places };
const Stmt = struct {
    kind: StmtKind,
    name: []const u8,
    expr: *const Node,
    places: u32,
};

fn parseStatement(al: Allocator, toks: []const Tok) ParseErr!Stmt {
    var p = Parser{ .toks = toks, .pos = 0, .al = al };
    if (toks.len >= 2 and toks[0].kind == .name and toks[1].kind == .op and toks[1].ch == '=' and
        std.meta.stringToEnum(Func, toks[0].text) == null)
    {
        p.pos = 2;
        const e = try parseExpr(&p);
        if (p.pos != toks.len) return error.Syntax;
        return .{ .kind = .assign, .name = toks[0].text, .expr = e, .places = 0 };
    }
    const e = try parseExpr(&p);
    if (isOp(&p, ':')) {
        p.pos += 1;
        if (p.pos >= toks.len or toks[p.pos].kind != .num) return error.Syntax;
        const t = toks[p.pos];
        if (std.mem.indexOfScalar(u8, t.text, '.') != null) return error.Syntax;
        p.pos += 1;
        if (p.pos != toks.len) return error.Syntax;
        var v: u32 = 0;
        for (t.text) |c| {
            v = v * 10 + (c - '0');
            if (v > 1000) v = 1001;
        }
        if (v > 100) return error.Syntax;
        return .{ .kind = .places, .name = "", .expr = e, .places = v };
    }
    if (p.pos != toks.len) return error.Syntax;
    return .{ .kind = .expr, .name = "", .expr = e, .places = 0 };
}

// ---------- Evaluation ----------

const EvalError = error{ Undefined, DivZero, NonInt, TooLarge } || Allocator.Error;

var vars: std.StringHashMap(Rat) = undefined;
var perm: std.heap.ArenaAllocator = undefined;
var tmp: std.heap.ArenaAllocator = undefined;
var undef_name: []const u8 = "";

fn applyFunc(al: Allocator, f: Func, v: Rat) Allocator.Error!Rat {
    switch (f) {
        .num => return intRat(v.neg, v.num),
        .den => return intRat(false, v.den),
        .abs => return .{ .neg = false, .num = v.num, .den = v.den },
        .floor => {
            const dr = try magDivRem(al, v.num, v.den);
            const hasR = dr.r.len > 0;
            if (v.neg) {
                const q = if (hasR) try magAdd(al, dr.q, &ONE_ARR) else dr.q;
                return intRat(true, q);
            }
            return intRat(false, dr.q);
        },
        .ceil => {
            const dr = try magDivRem(al, v.num, v.den);
            const hasR = dr.r.len > 0;
            if (v.neg) return intRat(true, dr.q);
            const q = if (hasR) try magAdd(al, dr.q, &ONE_ARR) else dr.q;
            return intRat(false, q);
        },
        .round => {
            const dr = try magDivRem(al, v.num, v.den);
            const twice = try magAdd(al, dr.r, dr.r);
            const q = if (magCmp(twice, v.den) != .lt) try magAdd(al, dr.q, &ONE_ARR) else dr.q;
            return intRat(v.neg, q);
        },
    }
}

fn eval(al: Allocator, node: *const Node) EvalError!Rat {
    switch (node.*) {
        .lit => |txt| return ratFromDecimal(al, txt),
        .variable => |name| {
            if (vars.get(name)) |v| return v;
            undef_name = name;
            return error.Undefined;
        },
        .neg => |c| return negRat(try eval(al, c)),
        .func => |f| {
            const v = try eval(al, f.arg);
            return applyFunc(al, f.f, v);
        },
        .pow => |b| {
            const base = try eval(al, b.l);
            const ex = try eval(al, b.r);
            if (!(ex.den.len == 1 and ex.den[0] == 1)) return error.NonInt;
            if (ex.num.len > 1) return error.TooLarge;
            const k: u32 = if (ex.num.len == 0) 0 else ex.num[0];
            if (k > 1000) return error.TooLarge;
            if (base.num.len == 0 and ex.neg and k > 0) return error.DivZero;
            return ratPow(al, base, k, ex.neg);
        },
        .bin => |b| {
            const l = try eval(al, b.l);
            const r = try eval(al, b.r);
            switch (b.op) {
                .add => return ratAdd(al, l, r),
                .sub => return ratAdd(al, l, negRat(r)),
                .mul => return ratMul(al, l, r),
                .div => {
                    if (r.num.len == 0) return error.DivZero;
                    return ratDiv(al, l, r);
                },
            }
        },
    }
}

// ---------- Formatting ----------

fn fmtRat(al: Allocator, r: Rat) Allocator.Error![]const u8 {
    const ns = try toDecimal(al, r.num);
    const sign: []const u8 = if (r.neg) "-" else "";
    if (r.den.len == 1 and r.den[0] == 1) return std.fmt.allocPrint(al, "{s}{s}", .{ sign, ns });
    const ds = try toDecimal(al, r.den);
    return std.fmt.allocPrint(al, "{s}{s}/{s}", .{ sign, ns, ds });
}

fn fmtPlaces(al: Allocator, r: Rat, k: u32) Allocator.Error![]const u8 {
    const scale = try magPow(al, &TEN_ARR, k);
    const m = try magMul(al, r.num, scale);
    const dr = try magDivRem(al, m, r.den);
    var q = dr.q;
    const twice = try magAdd(al, dr.r, dr.r);
    if (magCmp(twice, r.den) != .lt) q = try magAdd(al, q, &ONE_ARR);
    const neg = r.neg and q.len > 0;
    const ds0 = try toDecimal(al, q);
    const sign: []const u8 = if (neg) "-" else "";
    if (k == 0) return std.fmt.allocPrint(al, "{s}{s}", .{ sign, ds0 });
    var ds = ds0;
    if (ds.len < k + 1) {
        const pad = try al.alloc(u8, k + 1);
        @memset(pad[0 .. k + 1 - ds.len], '0');
        @memcpy(pad[k + 1 - ds.len ..], ds);
        ds = pad;
    }
    const ip = ds[0 .. ds.len - k];
    const fp = ds[ds.len - k ..];
    return std.fmt.allocPrint(al, "{s}{s}.{s}", .{ sign, ip, fp });
}

fn evalErrMsg(al: Allocator, e: EvalError) ![]const u8 {
    switch (e) {
        error.Undefined => return std.fmt.allocPrint(al, "ERROR undefined variable {s}", .{undef_name}),
        error.DivZero => return "ERROR division by zero",
        error.NonInt => return "ERROR non-integer exponent",
        error.TooLarge => return "ERROR exponent too large",
        error.OutOfMemory => return error.OutOfMemory,
    }
}

fn persistRat(r: Rat) Allocator.Error!Rat {
    const pa = perm.allocator();
    return .{
        .neg = r.neg,
        .num = try pa.dupe(u32, r.num),
        .den = try pa.dupe(u32, r.den),
    };
}

fn process(al: Allocator, line: []const u8) ![]const u8 {
    const toks = tokenize(al, line) catch return "ERROR syntax";
    if (toks.len == 0) return "";
    const st = parseStatement(al, toks) catch return "ERROR syntax";
    switch (st.kind) {
        .expr => {
            const v = eval(al, st.expr) catch |e| return evalErrMsg(al, e);
            return fmtRat(al, v);
        },
        .places => {
            const v = eval(al, st.expr) catch |e| return evalErrMsg(al, e);
            return fmtPlaces(al, v, st.places);
        },
        .assign => {
            const v = eval(al, st.expr) catch |e| return evalErrMsg(al, e);
            const pv = try persistRat(v);
            const pa = perm.allocator();
            const gop = try vars.getOrPut(st.name);
            if (!gop.found_existing) gop.key_ptr.* = try pa.dupe(u8, st.name);
            gop.value_ptr.* = pv;
            return fmtRat(al, v);
        },
    }
}

// ---------- I/O ----------

var in_buf: [8 << 20]u8 = undefined;
var out_buf: [1 << 16]u8 = undefined;
var out_len: usize = 0;

fn writeAll(bytes: []const u8) void {
    var off: usize = 0;
    while (off < bytes.len) {
        const w = std.posix.write(std.posix.STDOUT_FILENO, bytes[off..]) catch return;
        if (w == 0) return;
        off += w;
    }
}

fn emit(s: []const u8) void {
    if (out_len + s.len > out_buf.len) {
        writeAll(out_buf[0..out_len]);
        out_len = 0;
    }
    if (s.len > out_buf.len) {
        writeAll(s);
        return;
    }
    @memcpy(out_buf[out_len .. out_len + s.len], s);
    out_len += s.len;
}

pub fn main() !void {
    perm = std.heap.ArenaAllocator.init(std.heap.page_allocator);
    tmp = std.heap.ArenaAllocator.init(std.heap.page_allocator);
    vars = std.StringHashMap(Rat).init(perm.allocator());

    var in_len: usize = 0;
    while (in_len < in_buf.len) {
        const n = std.posix.read(std.posix.STDIN_FILENO, in_buf[in_len..]) catch break;
        if (n == 0) break;
        in_len += n;
    }

    var pos: usize = 0;
    while (pos < in_len) {
        var end = pos;
        while (end < in_len and in_buf[end] != '\n') end += 1;
        var line = in_buf[pos..end];
        if (line.len > 0 and line[line.len - 1] == '\r') line = line[0 .. line.len - 1];
        pos = end + 1;
        _ = tmp.reset(.retain_capacity);
        const out = process(tmp.allocator(), line) catch "ERROR syntax";
        if (out.len > 0) {
            emit(out);
            emit("\n");
        }
    }
    writeAll(out_buf[0..out_len]);
    out_len = 0;
}
```