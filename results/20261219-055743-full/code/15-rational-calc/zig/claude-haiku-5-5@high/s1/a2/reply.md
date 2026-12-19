```zig
const std = @import("std");

const L: usize = 320;
const MAXVARS: usize = 4096;
const HT: usize = 8192;

const Nat = struct {
    len: usize,
    d: [L]u32,
};

fn natZero() Nat {
    return .{ .len = 0, .d = [_]u32{0} ** L };
}

fn trimN(n: *Nat) void {
    while (n.len > 0 and n.d[n.len - 1] == 0) n.len -= 1;
}

fn setU64(out: *Nat, x: u64) void {
    out.d[0] = @truncate(x);
    out.d[1] = @truncate(x >> 32);
    out.len = 2;
    trimN(out);
}

fn fromU64(x: u64) Nat {
    var r = natZero();
    setU64(&r, x);
    return r;
}

fn copyN(dst: *Nat, src: *const Nat) void {
    dst.len = src.len;
    var i: usize = 0;
    while (i < src.len) : (i += 1) dst.d[i] = src.d[i];
}

fn cmpN(a: *const Nat, b: *const Nat) i32 {
    if (a.len != b.len) return if (a.len < b.len) -1 else 1;
    var i = a.len;
    while (i > 0) {
        i -= 1;
        if (a.d[i] != b.d[i]) return if (a.d[i] < b.d[i]) -1 else 1;
    }
    return 0;
}

fn addN(a: *const Nat, b: *const Nat) Nat {
    var r = natZero();
    const n = @max(a.len, b.len);
    var carry: u64 = 0;
    var i: usize = 0;
    while (i < n) : (i += 1) {
        const x: u64 = if (i < a.len) a.d[i] else 0;
        const y: u64 = if (i < b.len) b.d[i] else 0;
        const s = x + y + carry;
        r.d[i] = @truncate(s);
        carry = s >> 32;
    }
    r.len = n;
    if (carry != 0) {
        r.d[n] = @truncate(carry);
        r.len = n + 1;
    }
    return r;
}

// requires a >= b
fn subN(a: *const Nat, b: *const Nat) Nat {
    var r = natZero();
    var borrow: i64 = 0;
    var i: usize = 0;
    while (i < a.len) : (i += 1) {
        const bv: i64 = if (i < b.len) @as(i64, b.d[i]) else 0;
        var t: i64 = @as(i64, a.d[i]) - bv - borrow;
        if (t < 0) {
            t += 0x100000000;
            borrow = 1;
        } else {
            borrow = 0;
        }
        r.d[i] = @as(u32, @intCast(t));
    }
    r.len = a.len;
    trimN(&r);
    return r;
}

fn mulN(a: *const Nat, b: *const Nat) Nat {
    var r = natZero();
    if (a.len == 0 or b.len == 0) return r;
    var i: usize = 0;
    while (i < a.len) : (i += 1) {
        var carry: u64 = 0;
        var j: usize = 0;
        while (j < b.len) : (j += 1) {
            const t: u64 = @as(u64, a.d[i]) * @as(u64, b.d[j]) + @as(u64, r.d[i + j]) + carry;
            r.d[i + j] = @truncate(t);
            carry = t >> 32;
        }
        r.d[i + b.len] = @truncate(carry);
    }
    r.len = a.len + b.len;
    trimN(&r);
    return r;
}

fn mulSmallN(a: *const Nat, m: u64) Nat {
    var r = natZero();
    if (a.len == 0 or m == 0) return r;
    var carry: u128 = 0;
    var i: usize = 0;
    while (i < a.len) : (i += 1) {
        const t: u128 = @as(u128, a.d[i]) * @as(u128, m) + carry;
        r.d[i] = @truncate(t);
        carry = t >> 32;
    }
    var n = a.len;
    while (carry != 0) {
        r.d[n] = @truncate(carry);
        carry >>= 32;
        n += 1;
    }
    r.len = n;
    trimN(&r);
    return r;
}

fn mulAddSmall(a: *Nat, m: u32, add: u32) void {
    var carry: u64 = add;
    var i: usize = 0;
    while (i < a.len) : (i += 1) {
        const t = @as(u64, a.d[i]) * @as(u64, m) + carry;
        a.d[i] = @truncate(t);
        carry = t >> 32;
    }
    if (carry != 0) {
        a.d[a.len] = @truncate(carry);
        a.len += 1;
    }
}

fn divSmallInPlace(a: *Nat, m: u64) u64 {
    var rem: u64 = 0;
    var i = a.len;
    while (i > 0) {
        i -= 1;
        const cur = (rem << 32) | @as(u64, a.d[i]);
        a.d[i] = @truncate(cur / m);
        rem = cur % m;
    }
    trimN(a);
    return rem;
}

var g_u: [L + 2]u32 = undefined;
var g_v: [L + 2]u32 = undefined;

// q and r must not alias a or b; b nonzero
fn divmodN(q: *Nat, r: *Nat, a: *const Nat, b: *const Nat) void {
    if (cmpN(a, b) < 0) {
        q.len = 0;
        copyN(r, a);
        return;
    }
    if (b.len == 1) {
        const dv: u64 = b.d[0];
        var rem: u64 = 0;
        var ii = a.len;
        while (ii > 0) {
            ii -= 1;
            const cur = (rem << 32) | @as(u64, a.d[ii]);
            q.d[ii] = @truncate(cur / dv);
            rem = cur % dv;
        }
        q.len = a.len;
        trimN(q);
        r.len = 0;
        if (rem != 0) {
            r.d[0] = @truncate(rem);
            r.len = 1;
        }
        return;
    }
    const n = b.len;
    const m = a.len - n;
    const sh: u6 = @clz(b.d[n - 1]);
    const sh2: u6 = 32 - sh;
    var i: usize = 0;
    while (i < n) : (i += 1) {
        const prev: u64 = if (i > 0) @as(u64, b.d[i - 1]) else 0;
        g_v[i] = @truncate((@as(u64, b.d[i]) << sh) | (prev >> sh2));
    }
    i = 0;
    while (i <= a.len) : (i += 1) {
        const cur: u64 = if (i < a.len) @as(u64, a.d[i]) else 0;
        const prev: u64 = if (i > 0) @as(u64, a.d[i - 1]) else 0;
        g_u[i] = @truncate((cur << sh) | (prev >> sh2));
    }
    const vtop: u64 = g_v[n - 1];
    const vsec: u64 = g_v[n - 2];
    const B32: u64 = 0x100000000;
    var j: usize = m + 1;
    while (j > 0) {
        j -= 1;
        const top: u64 = (@as(u64, g_u[j + n]) << 32) | @as(u64, g_u[j + n - 1]);
        var qhat: u64 = top / vtop;
        var rhat: u64 = top % vtop;
        while (qhat >= B32 or qhat * vsec > ((rhat << 32) | @as(u64, g_u[j + n - 2]))) {
            qhat -= 1;
            rhat += vtop;
            if (rhat >= B32) break;
        }
        var k: i64 = 0;
        var t: i64 = 0;
        i = 0;
        while (i < n) : (i += 1) {
            const p: u64 = qhat * @as(u64, g_v[i]);
            t = @as(i64, g_u[i + j]) - k - @as(i64, @intCast(p & 0xFFFFFFFF));
            g_u[i + j] = @truncate(@as(u64, @bitCast(t)));
            k = @as(i64, @intCast(p >> 32)) - (t >> 32);
        }
        t = @as(i64, g_u[j + n]) - k;
        g_u[j + n] = @truncate(@as(u64, @bitCast(t)));
        var qd: u64 = qhat;
        if (t < 0) {
            qd -= 1;
            var c: u64 = 0;
            i = 0;
            while (i < n) : (i += 1) {
                const s2: u64 = @as(u64, g_u[i + j]) + @as(u64, g_v[i]) + c;
                g_u[i + j] = @truncate(s2);
                c = s2 >> 32;
            }
            g_u[j + n] = @truncate(@as(u64, g_u[j + n]) + c);
        }
        q.d[j] = @truncate(qd);
    }
    q.len = m + 1;
    trimN(q);
    var idx: usize = 0;
    while (idx < n) : (idx += 1) {
        const lo: u64 = @as(u64, g_u[idx]) >> sh;
        const hi: u64 = @as(u64, g_u[idx + 1]) << sh2;
        r.d[idx] = @truncate(lo | hi);
    }
    r.len = n;
    trimN(r);
}

var gbuf: [6]Nat = undefined;

fn toU64(x: *const Nat) u64 {
    var v: u64 = 0;
    if (x.len > 0) v = x.d[0];
    if (x.len > 1) v |= @as(u64, x.d[1]) << 32;
    return v;
}

// out = p*x + q*y where the result is known to be nonnegative
fn lincomb(out: *Nat, p: i64, x: *const Nat, q: i64, y: *const Nat) void {
    const P = mulSmallN(x, @abs(p));
    const Q = mulSmallN(y, @abs(q));
    if (p >= 0 and q >= 0) {
        const r = addN(&P, &Q);
        copyN(out, &r);
    } else if (p >= 0) {
        const r = subN(&P, &Q);
        copyN(out, &r);
    } else {
        const r = subN(&Q, &P);
        copyN(out, &r);
    }
}

// Lehmer's gcd. out must not alias a, b or gbuf.
fn gcdN(out: *Nat, a: *const Nat, b: *const Nat) void {
    if (a.len == 0) {
        copyN(out, b);
        return;
    }
    if (b.len == 0) {
        copyN(out, a);
        return;
    }
    var u: *Nat = &gbuf[0];
    var v: *Nat = &gbuf[1];
    var t1: *Nat = &gbuf[2];
    var t2: *Nat = &gbuf[3];
    const qq: *Nat = &gbuf[4];
    if (cmpN(a, b) >= 0) {
        copyN(u, a);
        copyN(v, b);
    } else {
        copyN(u, b);
        copyN(v, a);
    }
    while (true) {
        if (v.len == 0) {
            copyN(out, u);
            return;
        }
        if (u.len <= 2) {
            var xa = toU64(u);
            var ya = toU64(v);
            while (ya != 0) {
                const tt = xa % ya;
                xa = ya;
                ya = tt;
            }
            setU64(out, xa);
            return;
        }
        const n = u.len;
        var A: i64 = 1;
        var B: i64 = 0;
        var C: i64 = 0;
        var D: i64 = 1;
        var xl: i64 = @intCast(u.d[n - 1]);
        var yl: i64 = if (v.len == n) @as(i64, @intCast(v.d[n - 1])) else 0;
        while (true) {
            const yc = yl + C;
            const yd = yl + D;
            if (yc == 0 or yd == 0) break;
            const q1 = @divFloor(xl + A, yc);
            const q2 = @divFloor(xl + B, yd);
            if (q1 != q2) break;
            const T1 = A - q1 * C;
            A = C;
            C = T1;
            const T2 = B - q1 * D;
            B = D;
            D = T2;
            const T3 = xl - q1 * yl;
            xl = yl;
            yl = T3;
        }
        if (B == 0) {
            divmodN(qq, t1, u, v);
            const old = u;
            u = v;
            v = t1;
            t1 = old;
        } else {
            lincomb(t2, A, u, B, v);
            lincomb(t1, C, u, D, v);
            const ou = u;
            const ov = v;
            u = t2;
            v = t1;
            t1 = ou;
            t2 = ov;
        }
    }
}

const Rat = struct {
    neg: bool,
    num: Nat,
    den: Nat,
};

const EvalError = error{ DivZero, NonInt, TooLarge, Undef };

fn isOne(n: *const Nat) bool {
    return n.len == 1 and n.d[0] == 1;
}

fn intRat(neg: bool, mag: Nat) Rat {
    return .{ .neg = neg and mag.len != 0, .num = mag, .den = fromU64(1) };
}

fn mkRat(neg: bool, num: Nat, den: Nat) Rat {
    var nm = num;
    var dn = den;
    if (nm.len == 0) return .{ .neg = false, .num = natZero(), .den = fromU64(1) };
    if (!isOne(&dn)) {
        var g: Nat = undefined;
        gcdN(&g, &nm, &dn);
        if (!isOne(&g)) {
            var q1: Nat = undefined;
            var r1: Nat = undefined;
            divmodN(&q1, &r1, &nm, &g);
            nm = q1;
            divmodN(&q1, &r1, &dn, &g);
            dn = q1;
        }
    }
    return .{ .neg = neg, .num = nm, .den = dn };
}

fn ratAdd(a: *const Rat, b: *const Rat) Rat {
    const p1 = mulN(&a.num, &b.den);
    const p2 = mulN(&b.num, &a.den);
    const den = mulN(&a.den, &b.den);
    if (a.neg == b.neg) {
        const s = addN(&p1, &p2);
        return mkRat(a.neg, s, den);
    }
    if (cmpN(&p1, &p2) >= 0) {
        const s = subN(&p1, &p2);
        return mkRat(a.neg, s, den);
    }
    const s = subN(&p2, &p1);
    return mkRat(b.neg, s, den);
}

fn ratSub(a: *const Rat, b: *const Rat) Rat {
    var nb = b.*;
    if (nb.num.len != 0) nb.neg = !nb.neg;
    return ratAdd(a, &nb);
}

fn ratMul(a: *const Rat, b: *const Rat) Rat {
    const n = mulN(&a.num, &b.num);
    const d = mulN(&a.den, &b.den);
    return mkRat(a.neg != b.neg, n, d);
}

// b nonzero
fn ratDiv(a: *const Rat, b: *const Rat) Rat {
    const n = mulN(&a.num, &b.den);
    const d = mulN(&a.den, &b.num);
    return mkRat(a.neg != b.neg, n, d);
}

fn powN(a: *const Nat, k: usize) Nat {
    var r = fromU64(1);
    var i: usize = 0;
    while (i < k) : (i += 1) {
        const t = mulN(&r, a);
        r = t;
    }
    return r;
}

fn ratPow(base: *const Rat, ex: *const Rat) EvalError!Rat {
    if (!isOne(&ex.den)) return error.NonInt;
    if (ex.num.len > 1 or (ex.num.len == 1 and ex.num.d[0] > 1000)) return error.TooLarge;
    const k: usize = if (ex.num.len == 0) 0 else @as(usize, ex.num.d[0]);
    if (k == 0) return intRat(false, fromU64(1));
    if (base.num.len == 0 and ex.neg) return error.DivZero;
    const pn = powN(&base.num, k);
    const pd = powN(&base.den, k);
    const neg = base.neg and ((k & 1) == 1);
    if (!ex.neg) return .{ .neg = neg, .num = pn, .den = pd };
    return .{ .neg = neg, .num = pd, .den = pn };
}

fn ratFloor(a: *const Rat) Rat {
    var q: Nat = undefined;
    var r: Nat = undefined;
    divmodN(&q, &r, &a.num, &a.den);
    if (!a.neg) return intRat(false, q);
    if (r.len == 0) return intRat(true, q);
    const one = fromU64(1);
    const q1 = addN(&q, &one);
    return intRat(true, q1);
}

fn ratCeil(a: *const Rat) Rat {
    var q: Nat = undefined;
    var r: Nat = undefined;
    divmodN(&q, &r, &a.num, &a.den);
    if (a.neg) return intRat(true, q);
    if (r.len == 0) return intRat(false, q);
    const one = fromU64(1);
    const q1 = addN(&q, &one);
    return intRat(false, q1);
}

fn ratRound(a: *const Rat) Rat {
    const n2 = mulSmallN(&a.num, 2);
    const sum = addN(&n2, &a.den);
    const d2 = mulSmallN(&a.den, 2);
    var q: Nat = undefined;
    var r: Nat = undefined;
    divmodN(&q, &r, &sum, &d2);
    return intRat(a.neg, q);
}

fn applyFunc(fid: u8, a: *const Rat) Rat {
    return switch (fid) {
        0 => ratFloor(a),
        1 => ratCeil(a),
        2 => ratRound(a),
        3 => .{ .neg = false, .num = a.num, .den = a.den },
        4 => intRat(a.neg, a.num),
        else => intRat(false, a.den),
    };
}

// ---------- output ----------

var obuf: [1 << 16]u8 = undefined;
var olen: usize = 0;

fn flush() void {
    var off: usize = 0;
    while (off < olen) {
        const n = std.posix.write(std.posix.STDOUT_FILENO, obuf[off..olen]) catch {
            olen = 0;
            return;
        };
        if (n == 0) break;
        off += n;
    }
    olen = 0;
}

fn emit(s: []const u8) void {
    if (olen + s.len > obuf.len) flush();
    for (s, 0..) |c, i| obuf[olen + i] = c;
    olen += s.len;
}

fn natToDec(a: *const Nat, buf: []u8) usize {
    if (a.len == 0) {
        buf[0] = '0';
        return 1;
    }
    var t = a.*;
    var chunks: [512]u64 = undefined;
    var nc: usize = 0;
    while (t.len > 0) {
        chunks[nc] = divSmallInPlace(&t, 1000000000);
        nc += 1;
    }
    var pos: usize = 0;
    var ci = nc;
    var first = true;
    while (ci > 0) {
        ci -= 1;
        var c = chunks[ci];
        var digs: [9]u8 = undefined;
        var k: usize = 9;
        while (k > 0) {
            k -= 1;
            digs[k] = @as(u8, @intCast(c % 10)) + '0';
            c /= 10;
        }
        var st: usize = 0;
        if (first) {
            while (st < 8 and digs[st] == '0') st += 1;
            first = false;
        }
        var m = st;
        while (m < 9) : (m += 1) {
            buf[pos] = digs[m];
            pos += 1;
        }
    }
    return pos;
}

fn printRat(a: *const Rat) void {
    var buf: [8192]u8 = undefined;
    var n: usize = 0;
    if (a.neg) {
        buf[n] = '-';
        n += 1;
    }
    n += natToDec(&a.num, buf[n..]);
    if (!isOne(&a.den)) {
        buf[n] = '/';
        n += 1;
        n += natToDec(&a.den, buf[n..]);
    }
    buf[n] = '\n';
    n += 1;
    emit(buf[0..n]);
}

fn printRounded(a: *const Rat, k: usize) void {
    var m0 = a.num;
    var i: usize = 0;
    while (i < k) : (i += 1) {
        const tm = mulSmallN(&m0, 10);
        m0 = tm;
    }
    const m2 = mulSmallN(&m0, 2);
    const sum = addN(&m2, &a.den);
    const d2 = mulSmallN(&a.den, 2);
    var q: Nat = undefined;
    var r: Nat = undefined;
    divmodN(&q, &r, &sum, &d2);
    var dbuf: [8192]u8 = undefined;
    const nd = natToDec(&q, &dbuf);
    const sign = a.neg and q.len != 0;
    var pb: [8192]u8 = undefined;
    const total = @max(nd, k + 1);
    const pad = total - nd;
    var z: usize = 0;
    while (z < pad) : (z += 1) pb[z] = '0';
    var c: usize = 0;
    while (c < nd) : (c += 1) pb[pad + c] = dbuf[c];
    if (sign) emit("-");
    if (k == 0) {
        emit(pb[0..total]);
    } else {
        emit(pb[0 .. total - k]);
        emit(".");
        emit(pb[total - k .. total]);
    }
    emit("\n");
}

// ---------- tokenizer ----------

const TK = enum { num, name, lp, rp, plus, minus, star, slash, caret, eq, colon, end };
const Tok = struct { k: TK, s: usize, e: usize };
var toks: [1200]Tok = undefined;
var ntok: usize = 0;
var tp: usize = 0;
var gline: []const u8 = "";

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') or c == '_';
}

fn pushTok(k: TK, s: usize, e: usize) bool {
    if (ntok >= toks.len) return false;
    toks[ntok] = .{ .k = k, .s = s, .e = e };
    ntok += 1;
    return true;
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
            const s = i;
            while (i < line.len and isDigit(line[i])) i += 1;
            if (i + 1 < line.len and line[i] == '.' and isDigit(line[i + 1])) {
                i += 1;
                while (i < line.len and isDigit(line[i])) i += 1;
            }
            if (!pushTok(.num, s, i)) return false;
        } else if (isAlpha(c)) {
            const s = i;
            while (i < line.len and (isAlpha(line[i]) or isDigit(line[i]))) i += 1;
            if (!pushTok(.name, s, i)) return false;
        } else {
            const k: TK = switch (c) {
                '(' => .lp,
                ')' => .rp,
                '+' => .plus,
                '-' => .minus,
                '*' => .star,
                '/' => .slash,
                '^' => .caret,
                '=' => .eq,
                ':' => .colon,
                else => return false,
            };
            if (!pushTok(k, i, i + 1)) return false;
            i += 1;
        }
    }
    return pushTok(.end, line.len, line.len);
}

// ---------- AST ----------

const NK = enum { lit, var_, func, neg, add, sub, mul, div, pow };
const Node = struct {
    kind: NK,
    a: u16,
    b: u16,
    lit: u16,
    fid: u8,
    name: []const u8,
};

var nodes: [1200]Node = undefined;
var nnodes: usize = 0;
var lits: [1200]Rat = undefined;
var nlits: usize = 0;

const PErr = error{Syntax};

fn newNode(kind: NK, a: u16, b: u16) PErr!u16 {
    if (nnodes >= nodes.len) return error.Syntax;
    nodes[nnodes] = .{ .kind = kind, .a = a, .b = b, .lit = 0, .fid = 0, .name = "" };
    nnodes += 1;
    return @intCast(nnodes - 1);
}

fn litFromText(s: []const u8) Rat {
    var num = natZero();
    var den = fromU64(1);
    var frac: usize = 0;
    var seen = false;
    for (s) |c| {
        if (c == '.') {
            seen = true;
            continue;
        }
        if (seen) frac += 1;
        mulAddSmall(&num, 10, @as(u32, c - '0'));
    }
    var k: usize = 0;
    while (k < frac) : (k += 1) mulAddSmall(&den, 10, 0);
    return mkRat(false, num, den);
}

fn newLit(text: []const u8) PErr!u16 {
    if (nlits >= lits.len) return error.Syntax;
    lits[nlits] = litFromText(text);
    const nd = try newNode(.lit, 0, 0);
    nodes[nd].lit = @intCast(nlits);
    nlits += 1;
    return nd;
}

fn funcId(name: []const u8) ?u8 {
    const names = [_][]const u8{ "floor", "ceil", "round", "abs", "num", "den" };
    for (names, 0..) |nm, i| {
        if (std.mem.eql(u8, nm, name)) return @intCast(i);
    }
    return null;
}

fn parseExpr() PErr!u16 {
    var left = try parseTerm();
    while (true) {
        const k = toks[tp].k;
        if (k == .plus) {
            tp += 1;
            const r = try parseTerm();
            left = try newNode(.add, left, r);
        } else if (k == .minus) {
            tp += 1;
            const r = try parseTerm();
            left = try newNode(.sub, left, r);
        } else break;
    }
    return left;
}

fn parseTerm() PErr!u16 {
    var left = try parseFactor();
    while (true) {
        const k = toks[tp].k;
        if (k == .star) {
            tp += 1;
            const r = try parseFactor();
            left = try newNode(.mul, left, r);
        } else if (k == .slash) {
            tp += 1;
            const r = try parseFactor();
            left = try newNode(.div, left, r);
        } else break;
    }
    return left;
}

fn parseFactor() PErr!u16 {
    if (toks[tp].k == .minus) {
        tp += 1;
        const c = try parseFactor();
        return newNode(.neg, c, 0);
    }
    return parsePower();
}

fn parsePower() PErr!u16 {
    const a = try parseAtom();
    if (toks[tp].k == .caret) {
        tp += 1;
        const b = try parseFactor();
        return newNode(.pow, a, b);
    }
    return a;
}

fn parseAtom() PErr!u16 {
    const t = toks[tp];
    switch (t.k) {
        .num => {
            tp += 1;
            return newLit(gline[t.s..t.e]);
        },
        .name => {
            tp += 1;
            const name = gline[t.s..t.e];
            if (funcId(name)) |fid| {
                if (toks[tp].k != .lp) return error.Syntax;
                tp += 1;
                const e = try parseExpr();
                if (toks[tp].k != .rp) return error.Syntax;
                tp += 1;
                const fnode = try newNode(.func, e, 0);
                nodes[fnode].fid = fid;
                return fnode;
            }
            const vnode = try newNode(.var_, 0, 0);
            nodes[vnode].name = name;
            return vnode;
        },
        .lp => {
            tp += 1;
            const e = try parseExpr();
            if (toks[tp].k != .rp) return error.Syntax;
            tp += 1;
            return e;
        },
        else => return error.Syntax,
    }
}

const SK = enum { expr, assign, places };
const Stmt = struct { kind: SK, root: u16, name: []const u8, places: usize };

fn parseStmt() PErr!Stmt {
    var st: Stmt = .{ .kind = .expr, .root = 0, .name = "", .places = 0 };
    if (toks[0].k == .name and toks[1].k == .eq and funcId(gline[toks[0].s..toks[0].e]) == null) {
        st.kind = .assign;
        st.name = gline[toks[0].s..toks[0].e];
        tp = 2;
        st.root = try parseExpr();
        if (toks[tp].k != .end) return error.Syntax;
        return st;
    }
    tp = 0;
    st.root = try parseExpr();
    if (toks[tp].k == .colon) {
        tp += 1;
        if (toks[tp].k != .num) return error.Syntax;
        const t = toks[tp];
        const txt = gline[t.s..t.e];
        var v: usize = 0;
        for (txt) |c| {
            if (c == '.') return error.Syntax;
            v = v * 10 + @as(usize, c - '0');
            if (v > 100) return error.Syntax;
        }
        st.places = v;
        st.kind = .places;
        tp += 1;
    }
    if (toks[tp].k != .end) return error.Syntax;
    return st;
}

// ---------- variables ----------

var vals: [MAXVARS]Rat = undefined;
var defined: [MAXVARS]bool = [_]bool{false} ** MAXVARS;
var var_names: [MAXVARS][]const u8 = undefined;
var nvars: usize = 0;
var htab: [HT]u32 = [_]u32{0} ** HT;
var undef_name: []const u8 = "";

fn hashName(s: []const u8) usize {
    var h: u32 = 2166136261;
    for (s) |c| {
        h = (h ^ @as(u32, c)) *% 16777619;
    }
    return @as(usize, h & (HT - 1));
}

fn findVar(name: []const u8, create: bool) ?usize {
    var h = hashName(name);
    while (true) {
        const e = htab[h];
        if (e == 0) {
            if (!create) return null;
            const nidx = nvars;
            nvars += 1;
            var_names[nidx] = name;
            htab[h] = @intCast(nidx + 1);
            return nidx;
        }
        const eidx = e - 1;
        if (std.mem.eql(u8, var_names[eidx], name)) return eidx;
        h = (h + 1) & (HT - 1);
    }
}

// ---------- evaluation ----------

fn eval(idx: u16) EvalError!Rat {
    const nd = nodes[idx];
    switch (nd.kind) {
        .lit => return lits[nd.lit],
        .var_ => {
            if (findVar(nd.name, false)) |vi| {
                if (defined[vi]) return vals[vi];
            }
            undef_name = nd.name;
            return error.Undef;
        },
        .func => {
            const a = try eval(nd.a);
            return applyFunc(nd.fid, &a);
        },
        .neg => {
            var a = try eval(nd.a);
            if (a.num.len != 0) a.neg = !a.neg;
            return a;
        },
        .add => {
            const a = try eval(nd.a);
            const b = try eval(nd.b);
            return ratAdd(&a, &b);
        },
        .sub => {
            const a = try eval(nd.a);
            const b = try eval(nd.b);
            return ratSub(&a, &b);
        },
        .mul => {
            const a = try eval(nd.a);
            const b = try eval(nd.b);
            return ratMul(&a, &b);
        },
        .div => {
            const a = try eval(nd.a);
            const b = try eval(nd.b);
            if (b.num.len == 0) return error.DivZero;
            return ratDiv(&a, &b);
        },
        .pow => {
            const a = try eval(nd.a);
            const b = try eval(nd.b);
            return ratPow(&a, &b);
        },
    }
}

fn emitErr(e: EvalError) void {
    switch (e) {
        error.DivZero => emit("ERROR division by zero\n"),
        error.NonInt => emit("ERROR non-integer exponent\n"),
        error.TooLarge => emit("ERROR exponent too large\n"),
        error.Undef => {
            emit("ERROR undefined variable ");
            emit(undef_name);
            emit("\n");
        },
    }
}

fn processLine(raw_in: []const u8) void {
    var raw = raw_in;
    if (raw.len > 0 and raw[raw.len - 1] == '\r') raw = raw[0 .. raw.len - 1];
    var blank = true;
    for (raw) |c| {
        if (c != ' ' and c != '\t') {
            blank = false;
            break;
        }
    }
    if (blank) return;
    gline = raw;
    nnodes = 0;
    nlits = 0;
    if (!tokenize(raw)) {
        emit("ERROR syntax\n");
        return;
    }
    const st = parseStmt() catch {
        emit("ERROR syntax\n");
        return;
    };
    const val = eval(st.root) catch |err| {
        emitErr(err);
        return;
    };
    switch (st.kind) {
        .expr => printRat(&val),
        .assign => {
            const vi = findVar(st.name, true).?;
            vals[vi] = val;
            defined[vi] = true;
            printRat(&vals[vi]);
        },
        .places => printRounded(&val, st.places),
    }
}

var ibuf: [4 << 20]u8 = undefined;

pub fn main() void {
    var total: usize = 0;
    while (total < ibuf.len) {
        const n = std.posix.read(std.posix.STDIN_FILENO, ibuf[total..]) catch break;
        if (n == 0) break;
        total += n;
    }
    var start: usize = 0;
    var i: usize = 0;
    while (i < total) : (i += 1) {
        if (ibuf[i] == '\n') {
            processLine(ibuf[start..i]);
            start = i + 1;
        }
    }
    if (start < total) processLine(ibuf[start..total]);
    flush();
}
```