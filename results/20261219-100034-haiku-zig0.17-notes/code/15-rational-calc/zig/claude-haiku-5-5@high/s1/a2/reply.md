```zig
const std = @import("std");

const Nat = []u32;

var ga: std.mem.Allocator = undefined;

fn newNat(n: usize) Nat {
    return ga.alloc(u32, n) catch @panic("out of memory");
}

fn trimLen(s: []const u32) usize {
    var n = s.len;
    while (n > 0 and s[n - 1] == 0) n -= 1;
    return n;
}

fn trimN(s: []u32) Nat {
    return s[0..trimLen(s)];
}

fn natFromU64(x: u64) Nat {
    const r = newNat(2);
    r[0] = @truncate(x);
    r[1] = @truncate(x >> 32);
    return trimN(r);
}

fn natIsOne(a: Nat) bool {
    return a.len == 1 and a[0] == 1;
}

fn natCmp(a: Nat, b: Nat) i32 {
    if (a.len != b.len) return if (a.len < b.len) -1 else 1;
    var i = a.len;
    while (i > 0) {
        i -= 1;
        if (a[i] != b[i]) return if (a[i] < b[i]) -1 else 1;
    }
    return 0;
}

fn natAdd(a: Nat, b: Nat) Nat {
    const n = @max(a.len, b.len) + 1;
    const r = newNat(n);
    var carry: u64 = 0;
    var i: usize = 0;
    while (i < n) : (i += 1) {
        const x: u64 = if (i < a.len) a[i] else 0;
        const y: u64 = if (i < b.len) b[i] else 0;
        const s = x + y + carry;
        r[i] = @truncate(s);
        carry = s >> 32;
    }
    return trimN(r);
}

// requires a >= b
fn natSub(a: Nat, b: Nat) Nat {
    const r = newNat(a.len);
    var borrow: i64 = 0;
    var i: usize = 0;
    while (i < a.len) : (i += 1) {
        const y: i64 = if (i < b.len) @as(i64, b[i]) else 0;
        var t: i64 = @as(i64, a[i]) - y - borrow;
        if (t < 0) {
            t += (1 << 32);
            borrow = 1;
        } else {
            borrow = 0;
        }
        r[i] = @as(u32, @intCast(t));
    }
    return trimN(r);
}

fn natMul(a: Nat, b: Nat) Nat {
    if (a.len == 0 or b.len == 0) return newNat(0);
    const r = newNat(a.len + b.len);
    @memset(r, 0);
    for (a, 0..) |ai, i| {
        if (ai == 0) continue;
        const av: u64 = ai;
        var carry: u64 = 0;
        for (b, 0..) |bj, j| {
            const t = av * @as(u64, bj) + @as(u64, r[i + j]) + carry;
            r[i + j] = @truncate(t);
            carry = t >> 32;
        }
        r[i + b.len] = @truncate(carry);
    }
    return trimN(r);
}

fn natMulSmallAdd(a: Nat, m: u32, add: u32) Nat {
    const r = newNat(a.len + 1);
    var carry: u64 = add;
    for (a, 0..) |x, i| {
        const t = @as(u64, x) * @as(u64, m) + carry;
        r[i] = @truncate(t);
        carry = t >> 32;
    }
    r[a.len] = @truncate(carry);
    return trimN(r);
}

const DS = struct { q: Nat, r: u32 };

fn divSmall(a: Nat, d: u32) DS {
    const q = newNat(a.len);
    var rem: u64 = 0;
    var i = a.len;
    while (i > 0) {
        i -= 1;
        const cur = (rem << 32) | @as(u64, a[i]);
        q[i] = @truncate(cur / @as(u64, d));
        rem = cur % @as(u64, d);
    }
    return .{ .q = trimN(q), .r = @as(u32, @truncate(rem)) };
}

const DM = struct { q: Nat, r: Nat };

fn natDivmod(u: Nat, v: Nat) DM {
    if (natCmp(u, v) < 0) return .{ .q = newNat(0), .r = u };
    const m = u.len;
    const n = v.len;
    if (n == 1) {
        const dr = divSmall(u, v[0]);
        return .{ .q = dr.q, .r = natFromU64(dr.r) };
    }
    const s: usize = @clz(v[n - 1]);
    const sh: u6 = @intCast(s);
    const sh2: u6 = @intCast(32 - s);
    const vn = newNat(n);
    var i: usize = n - 1;
    while (i > 0) : (i -= 1) {
        vn[i] = @truncate((@as(u64, v[i]) << sh) | (@as(u64, v[i - 1]) >> sh2));
    }
    vn[0] = @truncate(@as(u64, v[0]) << sh);
    const un = newNat(m + 1);
    un[m] = @truncate(@as(u64, u[m - 1]) >> sh2);
    i = m - 1;
    while (i > 0) : (i -= 1) {
        un[i] = @truncate((@as(u64, u[i]) << sh) | (@as(u64, u[i - 1]) >> sh2));
    }
    un[0] = @truncate(@as(u64, u[0]) << sh);
    const qlen = m - n + 1;
    const q = newNat(qlen);
    @memset(q, 0);
    const base: u64 = @as(u64, 1) << 32;
    const vtop: u64 = vn[n - 1];
    const vsec: u64 = vn[n - 2];
    var j: usize = qlen;
    while (j > 0) {
        j -= 1;
        const num: u64 = (@as(u64, un[j + n]) << 32) | @as(u64, un[j + n - 1]);
        var qhat: u64 = num / vtop;
        var rhat: u64 = num - qhat * vtop;
        while (qhat >= base or qhat * vsec > ((rhat << 32) | @as(u64, un[j + n - 2]))) {
            qhat -= 1;
            rhat += vtop;
            if (rhat >= base) break;
        }
        var k: i64 = 0;
        var tt: i64 = 0;
        var idx: usize = 0;
        while (idx < n) : (idx += 1) {
            const p: u64 = qhat * @as(u64, vn[idx]);
            tt = @as(i64, un[idx + j]) - k - @as(i64, @intCast(p & 0xFFFFFFFF));
            un[idx + j] = @truncate(@as(u64, @bitCast(tt)));
            k = @as(i64, @intCast(p >> 32)) - (tt >> 32);
        }
        tt = @as(i64, un[j + n]) - k;
        un[j + n] = @truncate(@as(u64, @bitCast(tt)));
        q[j] = @truncate(qhat);
        if (tt < 0) {
            q[j] -%= 1;
            var c: u64 = 0;
            idx = 0;
            while (idx < n) : (idx += 1) {
                const s2: u64 = @as(u64, un[idx + j]) + @as(u64, vn[idx]) + c;
                un[idx + j] = @truncate(s2);
                c = s2 >> 32;
            }
            un[j + n] +%= @as(u32, @truncate(c));
        }
    }
    const r = newNat(n);
    var ii: usize = 0;
    while (ii < n) : (ii += 1) {
        r[ii] = @truncate((@as(u64, un[ii]) >> sh) | (@as(u64, un[ii + 1]) << sh2));
    }
    return .{ .q = trimN(q), .r = trimN(r) };
}

fn gcd64(a0: u64, b0: u64) u64 {
    var a = a0;
    var b = b0;
    while (b != 0) {
        const t = a % b;
        a = b;
        b = t;
    }
    return a;
}

fn toU64(x: []const u32) u64 {
    if (x.len == 0) return 0;
    if (x.len == 1) return @as(u64, x[0]);
    return @as(u64, x[0]) | (@as(u64, x[1]) << 32);
}

fn bitLen(x: []const u32) usize {
    if (x.len == 0) return 0;
    const top: usize = @clz(x[x.len - 1]);
    return (x.len - 1) * 32 + (32 - top);
}

fn getBits(x: []const u32, k: usize) i128 {
    const li = k / 32;
    const bo: u7 = @intCast(k % 32);
    var w: u128 = 0;
    var t: usize = 0;
    while (t < 4) : (t += 1) {
        const idx = li + t;
        if (idx < x.len) {
            const sh: u7 = @intCast(32 * t);
            w |= @as(u128, x[idx]) << sh;
        }
    }
    return @as(i128, @intCast(@as(u64, @truncate(w >> bo))));
}

fn lincombInto(dst: []u32, u: []const u32, v: []const u32, p: i128, q: i128) usize {
    const n = @max(u.len, v.len) + 3;
    var carry: i128 = 0;
    var i: usize = 0;
    while (i < n) : (i += 1) {
        const ui: i128 = if (i < u.len) @as(i128, u[i]) else 0;
        const vi: i128 = if (i < v.len) @as(i128, v[i]) else 0;
        const t: i128 = p * ui + q * vi + carry;
        dst[i] = @truncate(@as(u128, @bitCast(t)));
        carry = t >> 32;
    }
    return trimLen(dst[0..n]);
}

fn natGcd(a: Nat, b: Nat) Nat {
    var x = a;
    var y = b;
    if (natCmp(x, y) < 0) {
        const t = x;
        x = y;
        y = t;
    }
    if (y.len == 0) return x;
    if (x.len <= 2) return natFromU64(gcd64(toU64(x), toU64(y)));
    const cap = x.len + 4;
    var uu = newNat(cap);
    var vv = newNat(cap);
    var t1 = newNat(cap);
    var t2 = newNat(cap);
    @memcpy(uu[0..x.len], x);
    @memcpy(vv[0..y.len], y);
    var lu: usize = x.len;
    var lv: usize = y.len;
    while (true) {
        if (lv == 0) return uu[0..lu];
        if (lu <= 2) return natFromU64(gcd64(toU64(uu[0..lu]), toU64(vv[0..lv])));
        const bl = bitLen(uu[0..lu]);
        const k: usize = bl - 64;
        var xh: i128 = getBits(uu[0..lu], k);
        var yh: i128 = getBits(vv[0..lv], k);
        var A: i128 = 1;
        var B: i128 = 0;
        var C: i128 = 0;
        var D: i128 = 1;
        while (true) {
            if (yh + C == 0 or yh + D == 0) break;
            const q1 = @divFloor(xh + A, yh + C);
            const q2 = @divFloor(xh + B, yh + D);
            if (q1 != q2) break;
            const tA = A - q1 * C;
            A = C;
            C = tA;
            const tB = B - q1 * D;
            B = D;
            D = tB;
            const tX = xh - q1 * yh;
            xh = yh;
            yh = tX;
        }
        var nlu: usize = 0;
        var nlv: usize = 0;
        if (B == 0) {
            const r = natDivmod(uu[0..lu], vv[0..lv]).r;
            @memcpy(t1[0..lv], vv[0..lv]);
            @memcpy(t2[0..r.len], r);
            nlu = lv;
            nlv = r.len;
        } else {
            nlu = lincombInto(t1, uu[0..lu], vv[0..lv], A, B);
            nlv = lincombInto(t2, uu[0..lu], vv[0..lv], C, D);
        }
        const ou = uu;
        const ov = vv;
        uu = t1;
        vv = t2;
        t1 = ou;
        t2 = ov;
        lu = nlu;
        lv = nlv;
        if (natCmp(uu[0..lu], vv[0..lv]) < 0) {
            const tt = uu;
            uu = vv;
            vv = tt;
            const tl = lu;
            lu = lv;
            lv = tl;
        }
    }
}

const Int = struct { neg: bool, mag: Nat };
const Rat = struct { n: Int, d: Nat };

fn mkInt(neg: bool, mag: Nat) Int {
    return .{ .neg = neg and mag.len > 0, .mag = mag };
}

fn ratInt(i: Int) Rat {
    return .{ .n = i, .d = natFromU64(1) };
}

fn ratZero() Rat {
    return .{ .n = .{ .neg = false, .mag = newNat(0) }, .d = natFromU64(1) };
}

fn ratMake(neg: bool, n: Nat, d: Nat) Rat {
    if (n.len == 0) return ratZero();
    const g = natGcd(n, d);
    if (natIsOne(g)) return .{ .n = mkInt(neg, n), .d = d };
    return .{ .n = mkInt(neg, natDivmod(n, g).q), .d = natDivmod(d, g).q };
}

fn intAdd(x: Int, y: Int) Int {
    if (x.neg == y.neg) return mkInt(x.neg, natAdd(x.mag, y.mag));
    if (natCmp(x.mag, y.mag) >= 0) return mkInt(x.neg, natSub(x.mag, y.mag));
    return mkInt(y.neg, natSub(y.mag, x.mag));
}

fn intMul(x: Int, y: Int) Int {
    return mkInt(x.neg != y.neg, natMul(x.mag, y.mag));
}

fn ratAdd(a: Rat, b: Rat) Rat {
    if (a.n.mag.len == 0) return b;
    if (b.n.mag.len == 0) return a;
    const g = natGcd(a.d, b.d);
    var d1 = a.d;
    var d2 = b.d;
    const trivial = natIsOne(g);
    if (!trivial) {
        d1 = natDivmod(a.d, g).q;
        d2 = natDivmod(b.d, g).q;
    }
    const x = intMul(a.n, mkInt(false, d2));
    const y = intMul(b.n, mkInt(false, d1));
    const num = intAdd(x, y);
    const den = natMul(d1, b.d);
    if (num.mag.len == 0) return ratZero();
    if (trivial) return .{ .n = num, .d = den };
    return ratMake(num.neg, num.mag, den);
}

fn ratNeg(a: Rat) Rat {
    return .{ .n = mkInt(!a.n.neg, a.n.mag), .d = a.d };
}

fn ratMul(a: Rat, b: Rat) Rat {
    if (a.n.mag.len == 0 or b.n.mag.len == 0) return ratZero();
    const g1 = natGcd(a.n.mag, b.d);
    const g2 = natGcd(b.n.mag, a.d);
    var an = a.n.mag;
    var bn = b.n.mag;
    var ad = a.d;
    var bd = b.d;
    if (!natIsOne(g1)) {
        an = natDivmod(an, g1).q;
        bd = natDivmod(bd, g1).q;
    }
    if (!natIsOne(g2)) {
        bn = natDivmod(bn, g2).q;
        ad = natDivmod(ad, g2).q;
    }
    return .{ .n = mkInt(a.n.neg != b.n.neg, natMul(an, bn)), .d = natMul(ad, bd) };
}

fn ratRecip(b: Rat) Rat {
    return .{ .n = mkInt(b.n.neg, b.d), .d = b.n.mag };
}

fn natPow(a: Nat, e0: u32) Nat {
    var r = natFromU64(1);
    var base = a;
    var e = e0;
    while (true) {
        if ((e & 1) == 1) r = natMul(r, base);
        e >>= 1;
        if (e == 0) break;
        base = natMul(base, base);
    }
    return r;
}

fn ratPow(a: Rat, eneg: bool, e: u32) Rat {
    if (e == 0) return ratInt(mkInt(false, natFromU64(1)));
    const pn = natPow(a.n.mag, e);
    const pd = natPow(a.d, e);
    const sign = a.n.neg and (e & 1) == 1;
    if (!eneg) return .{ .n = mkInt(sign, pn), .d = pd };
    return .{ .n = mkInt(sign, pd), .d = pn };
}

fn ratFloor(a: Rat) Rat {
    if (natIsOne(a.d)) return a;
    const dm = natDivmod(a.n.mag, a.d);
    if (!a.n.neg) return ratInt(mkInt(false, dm.q));
    const q = if (dm.r.len == 0) dm.q else natAdd(dm.q, natFromU64(1));
    return ratInt(mkInt(true, q));
}

fn ratCeil(a: Rat) Rat {
    if (natIsOne(a.d)) return a;
    const dm = natDivmod(a.n.mag, a.d);
    if (a.n.neg) return ratInt(mkInt(true, dm.q));
    const q = if (dm.r.len == 0) dm.q else natAdd(dm.q, natFromU64(1));
    return ratInt(mkInt(false, q));
}

fn ratRound(a: Rat) Rat {
    if (natIsOne(a.d)) return a;
    const dm = natDivmod(a.n.mag, a.d);
    const twice = natAdd(dm.r, dm.r);
    var q = dm.q;
    if (natCmp(twice, a.d) >= 0) q = natAdd(q, natFromU64(1));
    return ratInt(mkInt(a.n.neg, q));
}

fn parseNumber(text: []const u8) Rat {
    var n = newNat(0);
    var frac: usize = 0;
    var seenDot = false;
    for (text) |c| {
        if (c == '.') {
            seenDot = true;
            continue;
        }
        n = natMulSmallAdd(n, 10, @as(u32, c - '0'));
        if (seenDot) frac += 1;
    }
    if (frac == 0) return ratMake(false, n, natFromU64(1));
    const den = natPow(natFromU64(10), @as(u32, @intCast(frac)));
    return ratMake(false, n, den);
}

fn natToDec(a: Nat) []const u8 {
    if (a.len == 0) return "0";
    const buf = ga.alloc(u8, a.len * 10 + 12) catch @panic("out of memory");
    var pos: usize = buf.len;
    var cur: Nat = a;
    while (cur.len > 0) {
        const dr = divSmall(cur, 1000000000);
        cur = dr.q;
        var rr: u32 = dr.r;
        if (cur.len > 0) {
            var k: usize = 0;
            while (k < 9) : (k += 1) {
                pos -= 1;
                buf[pos] = '0' + @as(u8, @intCast(rr % 10));
                rr /= 10;
            }
        } else {
            while (true) {
                pos -= 1;
                buf[pos] = '0' + @as(u8, @intCast(rr % 10));
                rr /= 10;
                if (rr == 0) break;
            }
        }
    }
    return buf[pos..];
}

fn printRat(out: *std.Io.Writer, r: Rat) !void {
    if (r.n.neg) try out.writeAll("-");
    try out.writeAll(natToDec(r.n.mag));
    if (!natIsOne(r.d)) {
        try out.writeAll("/");
        try out.writeAll(natToDec(r.d));
    }
}

fn printRounded(out: *std.Io.Writer, r: Rat, k: u32) !void {
    const scale = natPow(natFromU64(10), k);
    const m = natMul(r.n.mag, scale);
    const twice_m = natAdd(m, m);
    const numer = natAdd(twice_m, r.d);
    const denom = natAdd(r.d, r.d);
    const q = natDivmod(numer, denom).q;
    const s = natToDec(q);
    if (r.n.neg and q.len > 0) try out.writeAll("-");
    if (k == 0) {
        try out.writeAll(s);
        return;
    }
    var digits: []const u8 = s;
    if (s.len < k + 1) {
        const padded = ga.alloc(u8, k + 1) catch @panic("out of memory");
        @memset(padded, '0');
        @memcpy(padded[k + 1 - s.len ..], s);
        digits = padded;
    }
    const ip = digits.len - k;
    try out.writeAll(digits[0..ip]);
    try out.writeAll(".");
    try out.writeAll(digits[ip..]);
}

const EvalErr = error{ UndefinedVar, DivZero, NonInt, TooLarge };

var err_name: []const u8 = "";

const TK = enum { num, name, op, end };
const Tok = struct { kind: TK, text: []const u8 };

const NK = enum { num, var_, neg, add, sub, mul, div, pow, fl, ce, rd, ab, nu, de };
const Node = struct { kind: NK, l: u32, r: u32, text: []const u8 };

var toks: [1100]Tok = undefined;
var ntok: usize = 0;
var tp: usize = 0;
var nodes: [1100]Node = undefined;
var nnodes: usize = 0;

const Var = struct { name: []const u8, val: Rat };
var vars: std.ArrayList(Var) = .empty;

const ParseError = error{Syntax};

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z');
}

fn pushTok(kind: TK, text: []const u8) void {
    toks[ntok] = .{ .kind = kind, .text = text };
    ntok += 1;
}

fn tokenize(line: []const u8) ParseError!void {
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
            pushTok(.num, line[st..i]);
        } else if (isAlpha(c) or c == '_') {
            const st = i;
            while (i < line.len and (isAlpha(line[i]) or isDigit(line[i]) or line[i] == '_')) i += 1;
            pushTok(.name, line[st..i]);
        } else {
            switch (c) {
                '+', '-', '*', '/', '^', '(', ')', '=', ':' => {
                    pushTok(.op, line[i .. i + 1]);
                    i += 1;
                },
                else => return error.Syntax,
            }
        }
    }
    pushTok(.end, line[line.len..]);
}

fn funcKind(s: []const u8) ?NK {
    if (std.mem.eql(u8, s, "floor")) return .fl;
    if (std.mem.eql(u8, s, "ceil")) return .ce;
    if (std.mem.eql(u8, s, "round")) return .rd;
    if (std.mem.eql(u8, s, "abs")) return .ab;
    if (std.mem.eql(u8, s, "num")) return .nu;
    if (std.mem.eql(u8, s, "den")) return .de;
    return null;
}

fn newNode(k: NK, l: u32, r: u32, text: []const u8) u32 {
    nodes[nnodes] = .{ .kind = k, .l = l, .r = r, .text = text };
    nnodes += 1;
    return @as(u32, @intCast(nnodes - 1));
}

fn isOpc(c: u8) bool {
    return toks[tp].kind == .op and toks[tp].text[0] == c;
}

fn parseExpr() ParseError!u32 {
    var left = try parseTerm();
    while (isOpc('+') or isOpc('-')) {
        const k: NK = if (isOpc('+')) .add else .sub;
        tp += 1;
        const right = try parseTerm();
        left = newNode(k, left, right, "");
    }
    return left;
}

fn parseTerm() ParseError!u32 {
    var left = try parseFactor();
    while (isOpc('*') or isOpc('/')) {
        const k: NK = if (isOpc('*')) .mul else .div;
        tp += 1;
        const right = try parseFactor();
        left = newNode(k, left, right, "");
    }
    return left;
}

fn parseFactor() ParseError!u32 {
    if (isOpc('-')) {
        tp += 1;
        const c = try parseFactor();
        return newNode(.neg, c, 0, "");
    }
    return parsePower();
}

fn parsePower() ParseError!u32 {
    const a = try parseAtom();
    if (isOpc('^')) {
        tp += 1;
        const b = try parseFactor();
        return newNode(.pow, a, b, "");
    }
    return a;
}

fn parseAtom() ParseError!u32 {
    const t = toks[tp];
    if (t.kind == .num) {
        tp += 1;
        return newNode(.num, 0, 0, t.text);
    }
    if (t.kind == .name) {
        if (funcKind(t.text)) |fk| {
            tp += 1;
            if (!isOpc('(')) return error.Syntax;
            tp += 1;
            const e = try parseExpr();
            if (!isOpc(')')) return error.Syntax;
            tp += 1;
            return newNode(fk, e, 0, t.text);
        }
        tp += 1;
        return newNode(.var_, 0, 0, t.text);
    }
    if (t.kind == .op and t.text[0] == '(') {
        tp += 1;
        const e = try parseExpr();
        if (!isOpc(')')) return error.Syntax;
        tp += 1;
        return e;
    }
    return error.Syntax;
}

fn parsePlaces() ParseError!u32 {
    const t = toks[tp];
    if (t.kind != .num) return error.Syntax;
    for (t.text) |c| {
        if (c == '.') return error.Syntax;
    }
    var v: u32 = 0;
    for (t.text) |c| {
        v = v * 10 + @as(u32, c - '0');
        if (v > 100) return error.Syntax;
    }
    tp += 1;
    return v;
}

const Stmt = struct { root: u32, assign: ?[]const u8, places: ?u32 };

fn parseLine(line: []const u8) ParseError!Stmt {
    try tokenize(line);
    tp = 0;
    var assign: ?[]const u8 = null;
    if (toks[0].kind == .name and funcKind(toks[0].text) == null and ntok > 1 and toks[1].kind == .op and toks[1].text[0] == '=') {
        assign = toks[0].text;
        tp = 2;
    }
    const root = try parseExpr();
    var places: ?u32 = null;
    if (assign == null and isOpc(':')) {
        tp += 1;
        places = try parsePlaces();
    }
    if (toks[tp].kind != .end) return error.Syntax;
    return .{ .root = root, .assign = assign, .places = places };
}

fn eval(i: u32) EvalErr!Rat {
    const nd = nodes[i];
    switch (nd.kind) {
        .num => return parseNumber(nd.text),
        .var_ => {
            for (vars.items) |v| {
                if (std.mem.eql(u8, v.name, nd.text)) return v.val;
            }
            err_name = nd.text;
            return error.UndefinedVar;
        },
        .neg => {
            const a = try eval(nd.l);
            return ratNeg(a);
        },
        .add => {
            const a = try eval(nd.l);
            const b = try eval(nd.r);
            return ratAdd(a, b);
        },
        .sub => {
            const a = try eval(nd.l);
            const b = try eval(nd.r);
            return ratAdd(a, ratNeg(b));
        },
        .mul => {
            const a = try eval(nd.l);
            const b = try eval(nd.r);
            return ratMul(a, b);
        },
        .div => {
            const a = try eval(nd.l);
            const b = try eval(nd.r);
            if (b.n.mag.len == 0) return error.DivZero;
            return ratMul(a, ratRecip(b));
        },
        .pow => {
            const a = try eval(nd.l);
            const b = try eval(nd.r);
            if (!natIsOne(b.d)) return error.NonInt;
            if (b.n.mag.len > 1 or (b.n.mag.len == 1 and b.n.mag[0] > 1000)) return error.TooLarge;
            const e: u32 = if (b.n.mag.len == 0) 0 else b.n.mag[0];
            if (b.n.neg and a.n.mag.len == 0) return error.DivZero;
            return ratPow(a, b.n.neg, e);
        },
        .fl => {
            const a = try eval(nd.l);
            return ratFloor(a);
        },
        .ce => {
            const a = try eval(nd.l);
            return ratCeil(a);
        },
        .rd => {
            const a = try eval(nd.l);
            return ratRound(a);
        },
        .ab => {
            const a = try eval(nd.l);
            return .{ .n = mkInt(false, a.n.mag), .d = a.d };
        },
        .nu => {
            const a = try eval(nd.l);
            return ratInt(a.n);
        },
        .de => {
            const a = try eval(nd.l);
            return ratInt(mkInt(false, a.d));
        },
    }
}

fn storeVar(name: []const u8, val: Rat) !void {
    for (vars.items) |*v| {
        if (std.mem.eql(u8, v.name, name)) {
            v.val = val;
            return;
        }
    }
    try vars.append(ga, .{ .name = name, .val = val });
}

fn processLine(line: []const u8, out: *std.Io.Writer) !void {
    var blank = true;
    for (line) |c| {
        if (c != ' ' and c != '\t') {
            blank = false;
            break;
        }
    }
    if (blank) return;
    nnodes = 0;
    const st = parseLine(line) catch {
        try out.writeAll("ERROR syntax\n");
        return;
    };
    const val = eval(st.root) catch |e| {
        switch (e) {
            error.UndefinedVar => try out.print("ERROR undefined variable {s}\n", .{err_name}),
            error.DivZero => try out.writeAll("ERROR division by zero\n"),
            error.NonInt => try out.writeAll("ERROR non-integer exponent\n"),
            error.TooLarge => try out.writeAll("ERROR exponent too large\n"),
        }
        return;
    };
    if (st.assign) |name| {
        try storeVar(name, val);
        try printRat(out, val);
        try out.writeAll("\n");
    } else if (st.places) |k| {
        try printRounded(out, val, k);
        try out.writeAll("\n");
    } else {
        try printRat(out, val);
        try out.writeAll("\n");
    }
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    ga = init.arena.allocator();

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(ga, .unlimited);

    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    const out = &fw.interface;

    var it = std.mem.splitScalar(u8, input, '\n');
    while (it.next()) |raw| {
        var line = raw;
        if (line.len > 0 and line[line.len - 1] == '\r') line = line[0 .. line.len - 1];
        try processLine(line, out);
    }
    try out.flush();
}
```