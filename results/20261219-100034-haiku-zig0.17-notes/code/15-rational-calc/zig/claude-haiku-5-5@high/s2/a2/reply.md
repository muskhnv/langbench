```zig
const std = @import("std");

const Err = error{ Syntax, DivZero, NonInt, TooLarge, Undef, OutOfMemory };

const B: u128 = 1 << 64;
const ONE_S = [_]u64{1};
const ONE: []const u64 = &ONE_S;

const Rat = struct { neg: bool, num: []const u64, den: []const u64 };
const DM = struct { q: []const u64, r: []const u64 };

const Func = enum { floor, ceil, round, abs, num, den };

const Node = union(enum) {
    lit: Rat,
    v: []const u8,
    neg: *Node,
    bin: struct { op: u8, l: *Node, r: *Node },
    call: struct { f: Func, arg: *Node },
};

const TK = enum { num, name, op, eof };
const Tok = struct { k: TK, s: []const u8 = "", ch: u8 = 0 };

const Line = struct { name: ?[]const u8, e: *Node, places: ?usize };

var gA: std.mem.Allocator = undefined;
var toks: [1100]Tok = undefined;
var ntok: usize = 0;
var pos: usize = 0;
var undef_name: []const u8 = "";
var vnames: [4096][]const u8 = undefined;
var vvals: [4096]Rat = undefined;
var nvars: usize = 0;

// ---------- natural number arithmetic (little-endian u64 limbs) ----------

fn norm(s: []const u64) []const u64 {
    var n = s.len;
    while (n > 0 and s[n - 1] == 0) n -= 1;
    return s[0..n];
}

fn cmpN(x: []const u64, y: []const u64) i32 {
    if (x.len != y.len) return if (x.len < y.len) -1 else 1;
    var i = x.len;
    while (i > 0) {
        i -= 1;
        if (x[i] != y[i]) return if (x[i] < y[i]) -1 else 1;
    }
    return 0;
}

fn addN(A: std.mem.Allocator, x: []const u64, y: []const u64) Err![]const u64 {
    const n = @max(x.len, y.len);
    const r = try A.alloc(u64, n + 1);
    var carry: u64 = 0;
    for (0..n) |i| {
        const xi: u64 = if (i < x.len) x[i] else 0;
        const yi: u64 = if (i < y.len) y[i] else 0;
        const s: u128 = @as(u128, xi) + yi + carry;
        r[i] = @truncate(s);
        carry = @truncate(s >> 64);
    }
    r[n] = carry;
    return norm(r);
}

fn subN(A: std.mem.Allocator, x: []const u64, y: []const u64) Err![]const u64 {
    const r = try A.alloc(u64, x.len);
    var borrow: u64 = 0;
    for (0..x.len) |i| {
        const yi: u64 = if (i < y.len) y[i] else 0;
        const d1 = @subWithOverflow(x[i], yi);
        const d2 = @subWithOverflow(d1[0], borrow);
        r[i] = d2[0];
        borrow = @as(u64, d1[1] | d2[1]);
    }
    return norm(r);
}

fn mulN(A: std.mem.Allocator, x: []const u64, y: []const u64) Err![]const u64 {
    if (x.len == 0 or y.len == 0) return &.{};
    const r = try A.alloc(u64, x.len + y.len);
    @memset(r, 0);
    for (0..x.len) |i| {
        var carry: u64 = 0;
        for (0..y.len) |j| {
            const t: u128 = @as(u128, x[i]) * y[j] + r[i + j] + carry;
            r[i + j] = @truncate(t);
            carry = @truncate(t >> 64);
        }
        r[i + y.len] = carry;
    }
    return norm(r);
}

fn mulSmallAdd(A: std.mem.Allocator, x: []const u64, m: u64, a: u64) Err![]const u64 {
    const r = try A.alloc(u64, x.len + 1);
    var carry: u64 = a;
    for (0..x.len) |i| {
        const t: u128 = @as(u128, x[i]) * m + carry;
        r[i] = @truncate(t);
        carry = @truncate(t >> 64);
    }
    r[x.len] = carry;
    return norm(r);
}

fn shlInto(dst: []u64, src: []const u64, sh: u6) void {
    if (sh == 0) {
        @memcpy(dst[0..src.len], src);
        dst[src.len] = 0;
        return;
    }
    const rsh: u6 = @intCast(@as(u7, 64) - sh);
    dst[src.len] = src[src.len - 1] >> rsh;
    var i: usize = src.len - 1;
    while (i > 0) : (i -= 1) {
        dst[i] = (src[i] << sh) | (src[i - 1] >> rsh);
    }
    dst[0] = src[0] << sh;
}

fn unshiftRem(dst: []u64, un: []const u64, sh: u6) void {
    const n = dst.len;
    if (sh == 0) {
        @memcpy(dst, un[0..n]);
        return;
    }
    const rsh: u6 = @intCast(@as(u7, 64) - sh);
    for (0..n - 1) |i| {
        dst[i] = (un[i] >> sh) | (un[i + 1] << rsh);
    }
    dst[n - 1] = un[n - 1] >> sh;
}

// Knuth algorithm D core. un has length m+n+1 (normalized), vn length n
// (normalized), q length m+1. Leaves remainder (shifted) in un[0..n].
fn knuthCore(un: []u64, vn: []const u64, q: []u64) void {
    const n = vn.len;
    const m = q.len - 1;
    const vtop = vn[n - 1];
    const v2 = vn[n - 2];
    var j: usize = m + 1;
    while (j > 0) {
        j -= 1;
        const num: u128 = (@as(u128, un[j + n]) << 64) | un[j + n - 1];
        var qhat: u128 = num / vtop;
        var rhat: u128 = num % vtop;
        while (true) {
            if (qhat >= B or qhat * v2 > (rhat << 64) + un[j + n - 2]) {
                qhat -= 1;
                rhat += vtop;
                if (rhat < B) continue;
            }
            break;
        }
        var qh: u64 = @intCast(qhat);
        var mulc: u64 = 0;
        var borrow: u64 = 0;
        for (0..n) |i| {
            const p: u128 = @as(u128, qh) * vn[i] + mulc;
            mulc = @truncate(p >> 64);
            const lo: u64 = @as(u64, @truncate(p));
            const e1 = @subWithOverflow(un[i + j], lo);
            const e2 = @subWithOverflow(e1[0], borrow);
            un[i + j] = e2[0];
            borrow = @as(u64, e1[1] | e2[1]);
        }
        const f1 = @subWithOverflow(un[j + n], mulc);
        const f2 = @subWithOverflow(f1[0], borrow);
        un[j + n] = f2[0];
        if ((f1[1] | f2[1]) == 1) {
            qh -= 1;
            var carry: u64 = 0;
            for (0..n) |i| {
                const s: u128 = @as(u128, un[i + j]) + vn[i] + carry;
                un[i + j] = @truncate(s);
                carry = @truncate(s >> 64);
            }
            un[j + n] +%= carry;
        }
        q[j] = qh;
    }
}

fn divmod(A: std.mem.Allocator, u: []const u64, v: []const u64) Err!DM {
    if (cmpN(u, v) < 0) return .{ .q = &.{}, .r = u };
    if (v.len == 1) {
        const d: u128 = v[0];
        const q = try A.alloc(u64, u.len);
        var rem: u128 = 0;
        var i = u.len;
        while (i > 0) {
            i -= 1;
            const cur: u128 = (rem << 64) | u[i];
            q[i] = @truncate(cur / d);
            rem = cur % d;
        }
        const r = try A.alloc(u64, 1);
        r[0] = @truncate(rem);
        return .{ .q = norm(q), .r = norm(r) };
    }
    const n = v.len;
    const m = u.len - n;
    const sh: u6 = @intCast(@clz(v[n - 1]));
    const vn = try A.alloc(u64, n + 1);
    shlInto(vn, v, sh);
    const un = try A.alloc(u64, u.len + 1);
    shlInto(un, u, sh);
    const q = try A.alloc(u64, m + 1);
    knuthCore(un, vn[0..n], q);
    const r = try A.alloc(u64, n);
    unshiftRem(r, un, sh);
    return .{ .q = norm(q), .r = norm(r) };
}

// One Euclid step on buffers: X := X mod Y. Returns new length of X.
fn remStep(X: []u64, lx: usize, Y: []const u64, un: []u64, vn: []u64, q: []u64) usize {
    const ly = Y.len;
    if (ly == 1) {
        var rem: u128 = 0;
        const d: u128 = Y[0];
        var i = lx;
        while (i > 0) {
            i -= 1;
            rem = ((rem << 64) | X[i]) % d;
        }
        X[0] = @truncate(rem);
        return if (rem == 0) 0 else 1;
    }
    const n = ly;
    const m = lx - n;
    const sh: u6 = @intCast(@clz(Y[n - 1]));
    shlInto(vn[0 .. n + 1], Y, sh);
    shlInto(un[0 .. lx + 1], X[0..lx], sh);
    knuthCore(un[0 .. lx + 1], vn[0..n], q[0 .. m + 1]);
    unshiftRem(X[0..n], un, sh);
    var r = n;
    while (r > 0 and X[r - 1] == 0) r -= 1;
    return r;
}

fn gcdN(A: std.mem.Allocator, a: []const u64, b: []const u64) Err![]const u64 {
    if (a.len == 0) return b;
    if (b.len == 0) return a;
    const cap = @max(a.len, b.len) + 2;
    var X = try A.alloc(u64, cap);
    var Y = try A.alloc(u64, cap);
    const un = try A.alloc(u64, cap);
    const vn = try A.alloc(u64, cap);
    const q = try A.alloc(u64, cap);
    @memcpy(X[0..a.len], a);
    @memcpy(Y[0..b.len], b);
    var lx: usize = a.len;
    var ly: usize = b.len;
    while (ly > 0) {
        if (cmpN(X[0..lx], Y[0..ly]) >= 0) {
            lx = remStep(X, lx, Y[0..ly], un, vn, q);
        }
        const tmp = X;
        X = Y;
        Y = tmp;
        const tl = lx;
        lx = ly;
        ly = tl;
    }
    return X[0..lx];
}

fn powN(A: std.mem.Allocator, x: []const u64, e: u64) Err![]const u64 {
    var r: []const u64 = ONE;
    var b: []const u64 = x;
    var ee = e;
    while (true) {
        if ((ee & 1) == 1) r = try mulN(A, r, b);
        ee >>= 1;
        if (ee == 0) break;
        b = try mulN(A, b, b);
    }
    return r;
}

fn toDec(A: std.mem.Allocator, n: []const u64) Err![]const u8 {
    if (n.len == 0) return "0";
    const BASE: u64 = 10_000_000_000_000_000_000;
    const t = try A.dupe(u64, n);
    const chunks = try A.alloc(u64, n.len + 2);
    var cnt: usize = 0;
    var len: usize = t.len;
    while (len > 0) {
        var rem: u128 = 0;
        var i = len;
        while (i > 0) {
            i -= 1;
            const cur: u128 = (rem << 64) | t[i];
            t[i] = @truncate(cur / BASE);
            rem = cur % BASE;
        }
        chunks[cnt] = @truncate(rem);
        cnt += 1;
        while (len > 0 and t[len - 1] == 0) len -= 1;
    }
    const top = chunks[cnt - 1];
    var d: usize = 1;
    var tmp = top;
    while (tmp >= 10) {
        tmp /= 10;
        d += 1;
    }
    const total = d + 19 * (cnt - 1);
    const out = try A.alloc(u8, total);
    putDigits(out[0..d], top);
    var p: usize = d;
    var k: usize = cnt - 1;
    while (k > 0) {
        k -= 1;
        putDigits(out[p .. p + 19], chunks[k]);
        p += 19;
    }
    return out;
}

fn putDigits(buf: []u8, v0: u64) void {
    var v = v0;
    var i = buf.len;
    while (i > 0) {
        i -= 1;
        buf[i] = @as(u8, @intCast(v % 10)) + '0';
        v /= 10;
    }
}

// ---------- rationals ----------

fn mkRat(A: std.mem.Allocator, neg: bool, num: []const u64, den: []const u64) Err!Rat {
    if (num.len == 0) return .{ .neg = false, .num = num, .den = ONE };
    if (den.len == 1 and den[0] == 1) return .{ .neg = neg, .num = num, .den = den };
    const g = try gcdN(A, num, den);
    if (g.len == 1 and g[0] == 1) return .{ .neg = neg, .num = num, .den = den };
    const n2 = (try divmod(A, num, g)).q;
    const d2 = (try divmod(A, den, g)).q;
    return .{ .neg = neg, .num = n2, .den = d2 };
}

fn negR(a: Rat) Rat {
    return .{ .neg = a.num.len > 0 and !a.neg, .num = a.num, .den = a.den };
}

fn addR(A: std.mem.Allocator, a: Rat, c: Rat) Err!Rat {
    const p = try mulN(A, a.num, c.den);
    const q = try mulN(A, c.num, a.den);
    var mag: []const u64 = undefined;
    var neg: bool = undefined;
    if (a.neg == c.neg) {
        mag = try addN(A, p, q);
        neg = a.neg;
    } else if (cmpN(p, q) >= 0) {
        mag = try subN(A, p, q);
        neg = a.neg;
    } else {
        mag = try subN(A, q, p);
        neg = c.neg;
    }
    const den = try mulN(A, a.den, c.den);
    return mkRat(A, neg, mag, den);
}

fn mulR(A: std.mem.Allocator, a: Rat, c: Rat) Err!Rat {
    const n = try mulN(A, a.num, c.num);
    const d = try mulN(A, a.den, c.den);
    return mkRat(A, a.neg != c.neg, n, d);
}

fn divR(A: std.mem.Allocator, a: Rat, c: Rat) Err!Rat {
    if (c.num.len == 0) return Err.DivZero;
    const n = try mulN(A, a.num, c.den);
    const d = try mulN(A, a.den, c.num);
    return mkRat(A, a.neg != c.neg, n, d);
}

fn powR(A: std.mem.Allocator, a: Rat, k: u64, kneg: bool) Err!Rat {
    if (k == 0) return .{ .neg = false, .num = ONE, .den = ONE };
    if (kneg and a.num.len == 0) return Err.DivZero;
    const bn = if (kneg) a.den else a.num;
    const bd = if (kneg) a.num else a.den;
    const pn = try powN(A, bn, k);
    const pd = try powN(A, bd, k);
    const negv = a.neg and (k & 1) == 1;
    return .{ .neg = negv and pn.len > 0, .num = pn, .den = pd };
}

fn powChk(a: Rat, e: Rat) Err!Rat {
    if (e.den.len != 1 or e.den[0] != 1) return Err.NonInt;
    if (e.num.len > 1 or (e.num.len == 1 and e.num[0] > 1000)) return Err.TooLarge;
    const k: u64 = if (e.num.len == 0) 0 else e.num[0];
    return powR(gA, a, k, e.neg);
}

fn intR(neg: bool, mag: []const u64) Rat {
    return .{ .neg = neg and mag.len > 0, .num = mag, .den = ONE };
}

fn floorR(A: std.mem.Allocator, a: Rat) Err!Rat {
    if (a.num.len == 0) return intR(false, a.num);
    const dm = try divmod(A, a.num, a.den);
    if (!a.neg) return intR(false, dm.q);
    if (dm.r.len == 0) return intR(true, dm.q);
    return intR(true, try addN(A, dm.q, ONE));
}

fn ceilR(A: std.mem.Allocator, a: Rat) Err!Rat {
    if (a.num.len == 0) return intR(false, a.num);
    const dm = try divmod(A, a.num, a.den);
    if (!a.neg) {
        if (dm.r.len == 0) return intR(false, dm.q);
        return intR(false, try addN(A, dm.q, ONE));
    }
    return intR(true, dm.q);
}

fn roundR(A: std.mem.Allocator, a: Rat) Err!Rat {
    if (a.num.len == 0) return intR(false, a.num);
    const t = try addN(A, try addN(A, a.num, a.num), a.den);
    const d = try addN(A, a.den, a.den);
    const q = (try divmod(A, t, d)).q;
    return intR(a.neg, q);
}

fn absR(a: Rat) Err!Rat {
    return .{ .neg = false, .num = a.num, .den = a.den };
}

fn numR(a: Rat) Err!Rat {
    return intR(a.neg, a.num);
}

fn denR(a: Rat) Err!Rat {
    return intR(false, a.den);
}

// ---------- tokenizer ----------

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z');
}

fn push(t: Tok) void {
    toks[ntok] = t;
    ntok += 1;
}

fn tokenize(line: []const u8) bool {
    ntok = 0;
    var i: usize = 0;
    while (i < line.len) {
        const c = line[i];
        if (c == ' ' or c == '\t') {
            i += 1;
            continue;
        }
        if (isDigit(c)) {
            const st = i;
            while (i < line.len and isDigit(line[i])) i += 1;
            if (i + 1 < line.len and line[i] == '.' and isDigit(line[i + 1])) {
                i += 1;
                while (i < line.len and isDigit(line[i])) i += 1;
            }
            push(.{ .k = .num, .s = line[st..i] });
        } else if (isAlpha(c) or c == '_') {
            const st = i;
            while (i < line.len and (isAlpha(line[i]) or isDigit(line[i]) or line[i] == '_')) i += 1;
            push(.{ .k = .name, .s = line[st..i] });
        } else if (std.mem.indexOfScalar(u8, "+-*/^()=:", c) != null) {
            push(.{ .k = .op, .ch = c });
            i += 1;
        } else {
            return false;
        }
    }
    push(.{ .k = .eof });
    return true;
}

fn funcOf(s: []const u8) ?Func {
    if (std.mem.eql(u8, s, "floor")) return .floor;
    if (std.mem.eql(u8, s, "ceil")) return .ceil;
    if (std.mem.eql(u8, s, "round")) return .round;
    if (std.mem.eql(u8, s, "abs")) return .abs;
    if (std.mem.eql(u8, s, "num")) return .num;
    if (std.mem.eql(u8, s, "den")) return .den;
    return null;
}

// ---------- parser ----------

fn isOp(c: u8) bool {
    return toks[pos].k == .op and toks[pos].ch == c;
}

fn newNode(n: Node) Err!*Node {
    const p = try gA.create(Node);
    p.* = n;
    return p;
}

fn parseNumber(s: []const u8) Err!Rat {
    var n: []const u64 = &.{};
    var frac: usize = 0;
    var seen = false;
    for (s) |c| {
        if (c == '.') {
            seen = true;
            continue;
        }
        n = try mulSmallAdd(gA, n, 10, c - '0');
        if (seen) frac += 1;
    }
    var den: []const u64 = ONE;
    for (0..frac) |_| den = try mulSmallAdd(gA, den, 10, 0);
    return mkRat(gA, false, n, den);
}

fn parseExpr() Err!*Node {
    var l = try parseTerm();
    while (isOp('+') or isOp('-')) {
        const op = toks[pos].ch;
        pos += 1;
        const r = try parseTerm();
        l = try newNode(.{ .bin = .{ .op = op, .l = l, .r = r } });
    }
    return l;
}

fn parseTerm() Err!*Node {
    var l = try parseFactor();
    while (isOp('*') or isOp('/')) {
        const op = toks[pos].ch;
        pos += 1;
        const r = try parseFactor();
        l = try newNode(.{ .bin = .{ .op = op, .l = l, .r = r } });
    }
    return l;
}

fn parseFactor() Err!*Node {
    if (isOp('-')) {
        pos += 1;
        const f = try parseFactor();
        return newNode(.{ .neg = f });
    }
    return parsePower();
}

fn parsePower() Err!*Node {
    const a = try parseAtom();
    if (isOp('^')) {
        pos += 1;
        const e = try parseFactor();
        return newNode(.{ .bin = .{ .op = '^', .l = a, .r = e } });
    }
    return a;
}

fn parseAtom() Err!*Node {
    const t = toks[pos];
    switch (t.k) {
        .num => {
            pos += 1;
            return newNode(.{ .lit = try parseNumber(t.s) });
        },
        .name => {
            if (funcOf(t.s)) |f| {
                pos += 1;
                if (!isOp('(')) return Err.Syntax;
                pos += 1;
                const e = try parseExpr();
                if (!isOp(')')) return Err.Syntax;
                pos += 1;
                return newNode(.{ .call = .{ .f = f, .arg = e } });
            }
            pos += 1;
            return newNode(.{ .v = t.s });
        },
        .op => {
            if (t.ch != '(') return Err.Syntax;
            pos += 1;
            const e = try parseExpr();
            if (!isOp(')')) return Err.Syntax;
            pos += 1;
            return e;
        },
        .eof => return Err.Syntax,
    }
}

fn parseLine() Err!Line {
    if (toks[0].k == .name and funcOf(toks[0].s) == null and toks[1].k == .op and toks[1].ch == '=') {
        const name = toks[0].s;
        pos = 2;
        const e = try parseExpr();
        if (toks[pos].k != .eof) return Err.Syntax;
        return .{ .name = name, .e = e, .places = null };
    }
    const e = try parseExpr();
    var places: ?usize = null;
    if (isOp(':')) {
        pos += 1;
        const t = toks[pos];
        if (t.k != .num) return Err.Syntax;
        var v: usize = 0;
        for (t.s) |c| {
            if (c == '.') return Err.Syntax;
            if (v <= 100) v = v * 10 + (c - '0');
        }
        if (v > 100) return Err.Syntax;
        places = v;
        pos += 1;
    }
    if (toks[pos].k != .eof) return Err.Syntax;
    return .{ .name = null, .e = e, .places = places };
}

// ---------- evaluation ----------

fn lookup(name: []const u8) ?Rat {
    for (0..nvars) |i| {
        if (std.mem.eql(u8, vnames[i], name)) return vvals[i];
    }
    return null;
}

fn eval(n: *Node) Err!Rat {
    switch (n.*) {
        .lit => |r| return r,
        .v => |name| {
            if (lookup(name)) |r| return r;
            undef_name = name;
            return Err.Undef;
        },
        .neg => |c| return negR(try eval(c)),
        .bin => |b| {
            const l = try eval(b.l);
            const r = try eval(b.r);
            return switch (b.op) {
                '+' => addR(gA, l, r),
                '-' => addR(gA, l, negR(r)),
                '*' => mulR(gA, l, r),
                '/' => divR(gA, l, r),
                else => powChk(l, r),
            };
        },
        .call => |c| {
            const v = try eval(c.arg);
            return switch (c.f) {
                .floor => floorR(gA, v),
                .ceil => ceilR(gA, v),
                .round => roundR(gA, v),
                .abs => absR(v),
                .num => numR(v),
                .den => denR(v),
            };
        },
    }
}

// ---------- output ----------

fn writeErr(out: *std.Io.Writer, e: Err) !void {
    switch (e) {
        Err.Undef => {
            try out.writeAll("ERROR undefined variable ");
            try out.writeAll(undef_name);
            try out.writeAll("\n");
        },
        Err.DivZero => try out.writeAll("ERROR division by zero\n"),
        Err.NonInt => try out.writeAll("ERROR non-integer exponent\n"),
        Err.TooLarge => try out.writeAll("ERROR exponent too large\n"),
        Err.Syntax => try out.writeAll("ERROR syntax\n"),
        Err.OutOfMemory => try out.writeAll("ERROR out of memory\n"),
    }
}

fn pow10(k: usize) Err![]const u64 {
    var p: []const u64 = ONE;
    for (0..k) |_| p = try mulSmallAdd(gA, p, 10, 0);
    return p;
}

fn printPlaces(out: *std.Io.Writer, r: Rat, k: usize) !void {
    const pw = try pow10(k);
    const m = try mulN(gA, r.num, pw);
    const t = try addN(gA, try addN(gA, m, m), r.den);
    const d = try addN(gA, r.den, r.den);
    const rr = (try divmod(gA, t, d)).q;
    var s: []const u8 = try toDec(gA, rr);
    const neg = r.neg and rr.len > 0;
    if (neg) try out.writeAll("-");
    if (s.len < k + 1) {
        const pb = try gA.alloc(u8, k + 1);
        @memset(pb, '0');
        @memcpy(pb[k + 1 - s.len ..], s);
        s = pb;
    }
    try out.writeAll(s[0 .. s.len - k]);
    if (k > 0) {
        try out.writeAll(".");
        try out.writeAll(s[s.len - k ..]);
    }
    try out.writeAll("\n");
}

fn printResult(out: *std.Io.Writer, r: Rat, places: ?usize) !void {
    if (places) |k| {
        try printPlaces(out, r, k);
        return;
    }
    if (r.neg) try out.writeAll("-");
    try out.writeAll(try toDec(gA, r.num));
    if (!(r.den.len == 1 and r.den[0] == 1)) {
        try out.writeAll("/");
        try out.writeAll(try toDec(gA, r.den));
    }
    try out.writeAll("\n");
}

fn storeVar(name: []const u8, r: Rat) !void {
    const pa = std.heap.page_allocator;
    const cp = Rat{
        .neg = r.neg,
        .num = try pa.dupe(u64, r.num),
        .den = try pa.dupe(u64, r.den),
    };
    for (0..nvars) |i| {
        if (std.mem.eql(u8, vnames[i], name)) {
            vvals[i] = cp;
            return;
        }
    }
    vnames[nvars] = try pa.dupe(u8, name);
    vvals[nvars] = cp;
    nvars += 1;
}

fn processLine(out: *std.Io.Writer, line: []const u8) !void {
    if (!tokenize(line)) {
        try out.writeAll("ERROR syntax\n");
        return;
    }
    pos = 0;
    const ln = parseLine() catch {
        try out.writeAll("ERROR syntax\n");
        return;
    };
    const r = eval(ln.e) catch |e| {
        try writeErr(out, e);
        return;
    };
    if (ln.name) |nm| try storeVar(nm, r);
    try printResult(out, r, ln.places);
}

fn isBlank(s: []const u8) bool {
    for (s) |c| {
        if (c != ' ' and c != '\t') return false;
    }
    return true;
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.arena.allocator();

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(gpa, .unlimited);

    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    const out = &fw.interface;

    var it = std.mem.splitScalar(u8, input, '\n');
    while (it.next()) |raw| {
        var line = raw;
        if (line.len > 0 and line[line.len - 1] == '\r') line = line[0 .. line.len - 1];
        if (isBlank(line)) continue;
        var arena = std.heap.ArenaAllocator.init(std.heap.page_allocator);
        defer arena.deinit();
        gA = arena.allocator();
        try processLine(out, line);
    }
    try out.flush();
}
```