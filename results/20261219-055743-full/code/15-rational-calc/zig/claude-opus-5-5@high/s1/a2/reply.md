```zig
const std = @import("std");
const linux = std.os.linux;

const N = []const u64;
const MAX64: u128 = 0xFFFF_FFFF_FFFF_FFFF;
const one_arr = [_]u64{1};
const ten_arr = [_]u64{10};
const ONE: N = &one_arr;
const TEN: N = &ten_arr;
const EMPTY: N = &[_]u64{};

const Rat = struct { neg: bool, n: N, d: N };
const ZERO = Rat{ .neg = false, .n = EMPTY, .d = ONE };

var arena: [8 << 20]u64 = undefined;
var arena_top: usize = 0;
var perm: [4 << 20]u64 = undefined;
var perm_top: usize = 0;
var perm_bytes: [4 << 20]u8 = undefined;
var permb_top: usize = 0;
var inbuf: [8 << 20]u8 = undefined;
var outbuf: [1 << 20]u8 = undefined;
var outlen: usize = 0;
var decbuf: [1 << 20]u8 = undefined;

fn alloc(n: usize) []u64 {
    if (arena_top + n > arena.len) @panic("oom");
    const s = arena[arena_top .. arena_top + n];
    arena_top += n;
    return s;
}

fn permCopy(a: N) N {
    if (a.len == 0) return EMPTY;
    const s = perm[perm_top .. perm_top + a.len];
    @memcpy(s, a);
    perm_top += a.len;
    return s;
}

fn trim(s: []u64) []u64 {
    var l = s.len;
    while (l > 0 and s[l - 1] == 0) l -= 1;
    return s[0..l];
}

fn cmpN(a: N, b: N) i32 {
    if (a.len != b.len) return if (a.len < b.len) -1 else 1;
    var i = a.len;
    while (i > 0) {
        i -= 1;
        if (a[i] != b[i]) return if (a[i] < b[i]) -1 else 1;
    }
    return 0;
}

fn isOne(a: N) bool {
    return a.len == 1 and a[0] == 1;
}

fn addN(a: N, b: N) N {
    const x = if (a.len >= b.len) a else b;
    const y = if (a.len >= b.len) b else a;
    const r = alloc(x.len + 1);
    var c: u1 = 0;
    for (0..x.len) |i| {
        const yi: u64 = if (i < y.len) y[i] else 0;
        const s1 = @addWithOverflow(x[i], yi);
        const s2 = @addWithOverflow(s1[0], @as(u64, c));
        r[i] = s2[0];
        c = s1[1] | s2[1];
    }
    r[x.len] = c;
    return trim(r);
}

fn subN(a: N, b: N) N {
    const r = alloc(a.len);
    var br: u1 = 0;
    for (0..a.len) |i| {
        const bi: u64 = if (i < b.len) b[i] else 0;
        const s1 = @subWithOverflow(a[i], bi);
        const s2 = @subWithOverflow(s1[0], @as(u64, br));
        r[i] = s2[0];
        br = s1[1] | s2[1];
    }
    return trim(r);
}

fn mulN(a: N, b: N) N {
    if (a.len == 0 or b.len == 0) return EMPTY;
    if (isOne(a)) return b;
    if (isOne(b)) return a;
    const r = alloc(a.len + b.len);
    @memset(r, 0);
    for (0..a.len) |i| {
        var carry: u64 = 0;
        const ai: u128 = a[i];
        const row = r[i .. i + b.len];
        for (b, 0..) |bj, j| {
            const t: u128 = ai * bj + row[j] + carry;
            row[j] = @truncate(t);
            carry = @truncate(t >> 64);
        }
        r[i + b.len] = carry;
    }
    return trim(r);
}

fn shlInto(src: N, s: u6, dst: []u64) void {
    if (s == 0) {
        @memcpy(dst[0..src.len], src);
        if (dst.len > src.len) @memset(dst[src.len..], 0);
        return;
    }
    const rs: u6 = @intCast(64 - @as(u7, s));
    var carry: u64 = 0;
    for (0..src.len) |i| {
        dst[i] = (src[i] << s) | carry;
        carry = src[i] >> rs;
    }
    if (dst.len > src.len) {
        dst[src.len] = carry;
        if (dst.len > src.len + 1) @memset(dst[src.len + 1 ..], 0);
    }
}

const QR = struct { q: N, r: N };

fn divmod(a: N, b: N) QR {
    if (cmpN(a, b) < 0) return .{ .q = EMPTY, .r = a };
    if (b.len == 1) {
        const q = alloc(a.len);
        const d: u128 = b[0];
        var rem: u64 = 0;
        var i = a.len;
        while (i > 0) {
            i -= 1;
            const cur = (@as(u128, rem) << 64) | a[i];
            const qq: u128 = cur / d;
            q[i] = @intCast(qq);
            rem = @intCast(cur - qq * d);
        }
        if (rem == 0) return .{ .q = trim(q), .r = EMPTY };
        const r = alloc(1);
        r[0] = rem;
        return .{ .q = trim(q), .r = r };
    }
    const n = b.len;
    const m = a.len - n;
    const s: u6 = @intCast(@clz(b[n - 1]));
    const bn = alloc(n);
    shlInto(b, s, bn);
    const an = alloc(a.len + 1);
    shlInto(a, s, an);
    const q = alloc(m + 1);
    const btop: u128 = bn[n - 1];
    const bsec: u128 = bn[n - 2];
    var j: usize = m + 1;
    while (j > 0) {
        j -= 1;
        const top = (@as(u128, an[j + n]) << 64) | an[j + n - 1];
        var qhat = top / btop;
        var rhat = top - qhat * btop;
        while (qhat > MAX64 or qhat * bsec > ((rhat << 64) | an[j + n - 2])) {
            qhat -= 1;
            rhat += btop;
            if (rhat > MAX64) break;
        }
        var qd: u64 = @intCast(qhat);
        var k: u64 = 0;
        var br: u1 = 0;
        for (0..n) |i| {
            const p: u128 = @as(u128, qd) * bn[i] + k;
            k = @truncate(p >> 64);
            const s1 = @subWithOverflow(an[i + j], @as(u64, @truncate(p)));
            const s2 = @subWithOverflow(s1[0], @as(u64, br));
            an[i + j] = s2[0];
            br = s1[1] | s2[1];
        }
        const t1 = @subWithOverflow(an[j + n], k);
        const t2 = @subWithOverflow(t1[0], @as(u64, br));
        an[j + n] = t2[0];
        if ((t1[1] | t2[1]) != 0) {
            qd -= 1;
            var c: u1 = 0;
            for (0..n) |i| {
                const a1 = @addWithOverflow(an[i + j], bn[i]);
                const a2 = @addWithOverflow(a1[0], @as(u64, c));
                an[i + j] = a2[0];
                c = a1[1] | a2[1];
            }
            an[j + n] +%= c;
        }
        q[j] = qd;
    }
    const r = alloc(n);
    if (s == 0) {
        @memcpy(r, an[0..n]);
    } else {
        const rs: u6 = @intCast(64 - @as(u7, s));
        for (0..n) |i| {
            r[i] = (an[i] >> s) | (an[i + 1] << rs);
        }
    }
    return .{ .q = trim(q), .r = trim(r) };
}

fn bitlen(a: N) usize {
    if (a.len == 0) return 0;
    return a.len * 64 - @as(usize, @clz(a[a.len - 1]));
}

fn limbAt(a: N, i: usize) u64 {
    return if (i < a.len) a[i] else 0;
}

fn extract(a: N, sh: usize) u128 {
    const li = sh / 64;
    const off: u7 = @intCast(sh % 64);
    const lo: u128 = @as(u128, limbAt(a, li)) | (@as(u128, limbAt(a, li + 1)) << 64);
    if (off == 0) return lo;
    const hi: u128 = limbAt(a, li + 2);
    const sh2: u7 = @intCast(128 - @as(u8, off));
    return (lo >> off) | (hi << sh2);
}

fn toU128(a: N) u128 {
    var r: u128 = 0;
    if (a.len > 0) r = a[0];
    if (a.len > 1) r |= @as(u128, a[1]) << 64;
    return r;
}

fn gcdN(a0: N, b0: N) N {
    if (a0.len == 0) return b0;
    if (b0.len == 0) return a0;
    if (isOne(a0) or isOne(b0)) return ONE;
    var a = a0;
    var b = b0;
    if (cmpN(a, b) < 0) {
        const t = a;
        a = b;
        b = t;
    }
    const cap = a.len;
    const bufs = [4][]u64{ alloc(cap), alloc(cap), alloc(cap), alloc(cap) };
    var which: usize = 0;
    while (a.len >= 3) {
        if (b.len == 0) return a;
        const sh = bitlen(a) - 120;
        var x: i128 = @intCast(extract(a, sh));
        var y: i128 = @intCast(extract(b, sh));
        var A: i128 = 1;
        var B: i128 = 0;
        var C: i128 = 0;
        var D: i128 = 1;
        var k: usize = 0;
        while (true) : (k += 1) {
            const den = y - C;
            if (den <= 0) break;
            const nm = x + (A - 1);
            var q: i128 = 0;
            if (nm < (den << 3)) {
                var rr = nm;
                while (rr >= den) {
                    rr -= den;
                    q += 1;
                }
            } else {
                q = @divTrunc(nm, den);
            }
            const s = B + q * D;
            const t = x - q * y;
            if (s > t) break;
            x = y;
            y = t;
            const t2 = A + q * C;
            A = D;
            B = C;
            C = s;
            D = t2;
        }
        const da = bufs[which * 2];
        const db = bufs[which * 2 + 1];
        which ^= 1;
        if (k == 0) {
            const r = divmod(a, b).r;
            @memcpy(da[0..b.len], b);
            @memcpy(db[0..r.len], r);
            a = da[0..b.len];
            b = db[0..r.len];
            continue;
        }
        if ((k & 1) == 1) {
            const t = -A;
            A = -B;
            B = t;
            const t3 = -C;
            C = -D;
            D = t3;
        }
        const la = a.len;
        const lb = b.len;
        var cc: i128 = 0;
        var dc: i128 = 0;
        for (0..la) |i| {
            const ai: i128 = a[i];
            const bi: i128 = if (i < lb) b[i] else 0;
            cc += A * ai - B * bi;
            dc += D * bi - C * ai;
            da[i] = @truncate(@as(u128, @bitCast(cc)));
            db[i] = @truncate(@as(u128, @bitCast(dc)));
            cc >>= 64;
            dc >>= 64;
        }
        a = trim(da[0..la]);
        b = trim(db[0..la]);
        if (cmpN(a, b) < 0) {
            const t = a;
            a = b;
            b = t;
        }
    }
    if (b.len == 0) return a;
    var fx = toU128(a);
    var fy = toU128(b);
    while (fy != 0) {
        const t = fx % fy;
        fx = fy;
        fy = t;
    }
    const r = alloc(2);
    r[0] = @truncate(fx);
    r[1] = @truncate(fx >> 64);
    return trim(r);
}

fn divExact(a: N, g: N) N {
    if (isOne(g)) return a;
    return divmod(a, g).q;
}

fn powN(a: N, e: u32) N {
    var result: N = ONE;
    var base = a;
    var ee = e;
    while (ee > 0) {
        if ((ee & 1) == 1) result = mulN(result, base);
        ee >>= 1;
        if (ee > 0) base = mulN(base, base);
    }
    return result;
}

const SM = struct { neg: bool, m: N };

fn signedAdd(an: bool, a: N, bneg: bool, b: N) SM {
    if (an == bneg) return .{ .neg = an, .m = addN(a, b) };
    const c = cmpN(a, b);
    if (c == 0) return .{ .neg = false, .m = EMPTY };
    if (c > 0) return .{ .neg = an, .m = subN(a, b) };
    return .{ .neg = bneg, .m = subN(b, a) };
}

fn ratAdd(x: Rat, y: Rat, negate: bool) Rat {
    if (y.n.len == 0) return x;
    const yneg = if (negate) !y.neg else y.neg;
    if (x.n.len == 0) return .{ .neg = yneg, .n = y.n, .d = y.d };
    const g = gcdN(x.d, y.d);
    if (isOne(g)) {
        const s = signedAdd(x.neg, mulN(x.n, y.d), yneg, mulN(y.n, x.d));
        if (s.m.len == 0) return ZERO;
        return .{ .neg = s.neg, .n = s.m, .d = mulN(x.d, y.d) };
    }
    const xd = divExact(x.d, g);
    const yd = divExact(y.d, g);
    const s = signedAdd(x.neg, mulN(x.n, yd), yneg, mulN(y.n, xd));
    if (s.m.len == 0) return ZERO;
    const g2 = gcdN(s.m, g);
    return .{ .neg = s.neg, .n = divExact(s.m, g2), .d = mulN(xd, divExact(y.d, g2)) };
}

fn ratMul(x: Rat, y: Rat) Rat {
    if (x.n.len == 0 or y.n.len == 0) return ZERO;
    const g1 = gcdN(x.n, y.d);
    const g2 = gcdN(y.n, x.d);
    const nn = mulN(divExact(x.n, g1), divExact(y.n, g2));
    const dd = mulN(divExact(x.d, g2), divExact(y.d, g1));
    return .{ .neg = x.neg != y.neg, .n = nn, .d = dd };
}

const EvalErr = error{ Undef, DivZero, NonInt, TooLarge };

fn ratPow(b: Rat, e: Rat) EvalErr!Rat {
    if (!isOne(e.d)) return error.NonInt;
    if (e.n.len > 1 or (e.n.len == 1 and e.n[0] > 1000)) return error.TooLarge;
    const ev: u32 = if (e.n.len == 0) 0 else @intCast(e.n[0]);
    if (ev == 0) return .{ .neg = false, .n = ONE, .d = ONE };
    if (b.n.len == 0) {
        if (e.neg) return error.DivZero;
        return ZERO;
    }
    const pn = powN(b.n, ev);
    const pd = powN(b.d, ev);
    const neg = b.neg and ((ev & 1) == 1);
    if (e.neg) return .{ .neg = neg, .n = pd, .d = pn };
    return .{ .neg = neg, .n = pn, .d = pd };
}

fn mkInt(neg: bool, m: N) Rat {
    return .{ .neg = neg and m.len > 0, .n = m, .d = ONE };
}

fn applyFunc(f: u8, x: Rat) Rat {
    switch (f) {
        0 => {
            if (isOne(x.d)) return x;
            const q = divmod(x.n, x.d).q;
            if (x.neg) return mkInt(true, addN(q, ONE));
            return mkInt(false, q);
        },
        1 => {
            if (isOne(x.d)) return x;
            const q = divmod(x.n, x.d).q;
            if (x.neg) return mkInt(true, q);
            return mkInt(false, addN(q, ONE));
        },
        2 => {
            if (isOne(x.d)) return x;
            const q = divmod(addN(addN(x.n, x.n), x.d), addN(x.d, x.d)).q;
            return mkInt(x.neg, q);
        },
        3 => return .{ .neg = false, .n = x.n, .d = x.d },
        4 => return mkInt(x.neg, x.n),
        else => return mkInt(false, x.d),
    }
}

fn parseNum(s: []const u8) Rat {
    const buf = alloc(s.len / 19 + 2);
    @memset(buf, 0);
    var len: usize = 0;
    var fr: u32 = 0;
    var after = false;
    for (s) |c| {
        if (c == '.') {
            after = true;
            continue;
        }
        var carry: u64 = c - '0';
        for (0..len) |k| {
            const t: u128 = @as(u128, buf[k]) * 10 + carry;
            buf[k] = @truncate(t);
            carry = @truncate(t >> 64);
        }
        if (carry != 0) {
            buf[len] = carry;
            len += 1;
        }
        if (after) fr += 1;
    }
    const n: N = buf[0..len];
    const d = powN(TEN, fr);
    const g = gcdN(n, d);
    return .{ .neg = false, .n = divExact(n, g), .d = divExact(d, g) };
}

// ---------------- output ----------------
fn flush() void {
    var off: usize = 0;
    while (off < outlen) {
        const rc = linux.write(1, outbuf[off..].ptr, outlen - off);
        const sr: isize = @bitCast(rc);
        if (sr <= 0) break;
        off += rc;
    }
    outlen = 0;
}

fn outStr(s: []const u8) void {
    var rest = s;
    while (rest.len > 0) {
        if (outlen == outbuf.len) flush();
        const k = @min(rest.len, outbuf.len - outlen);
        @memcpy(outbuf[outlen .. outlen + k], rest[0..k]);
        outlen += k;
        rest = rest[k..];
    }
}

fn outByte(c: u8) void {
    if (outlen == outbuf.len) flush();
    outbuf[outlen] = c;
    outlen += 1;
}

const P19: u64 = 10_000_000_000_000_000_000;

fn decStr(a: N) []const u8 {
    if (a.len == 0) return "0";
    const tmp = alloc(a.len);
    @memcpy(tmp, a);
    var len = a.len;
    var wp: usize = decbuf.len;
    while (len > 0) {
        var rem: u64 = 0;
        var i = len;
        while (i > 0) {
            i -= 1;
            const cur = (@as(u128, rem) << 64) | tmp[i];
            const qq: u64 = @intCast(cur / P19);
            tmp[i] = qq;
            rem = @intCast(cur - @as(u128, qq) * P19);
        }
        while (len > 0 and tmp[len - 1] == 0) len -= 1;
        if (len > 0) {
            for (0..19) |_| {
                wp -= 1;
                decbuf[wp] = @intCast('0' + rem % 10);
                rem /= 10;
            }
        } else {
            while (rem > 0) {
                wp -= 1;
                decbuf[wp] = @intCast('0' + rem % 10);
                rem /= 10;
            }
        }
    }
    return decbuf[wp..];
}

fn printRat(v: Rat) void {
    if (v.neg) outByte('-');
    outStr(decStr(v.n));
    if (!isOne(v.d)) {
        outByte('/');
        outStr(decStr(v.d));
    }
    outByte('\n');
}

fn printFixed(v: Rat, K: usize) void {
    const p = powN(TEN, @intCast(K));
    const sc = mulN(v.n, p);
    const num2 = addN(addN(sc, sc), v.d);
    const r = divmod(num2, addN(v.d, v.d)).q;
    if (v.neg and r.len > 0) outByte('-');
    const ds = decStr(r);
    if (K == 0) {
        outStr(ds);
    } else if (ds.len <= K) {
        outByte('0');
        outByte('.');
        for (0..K - ds.len) |_| outByte('0');
        outStr(ds);
    } else {
        outStr(ds[0 .. ds.len - K]);
        outByte('.');
        outStr(ds[ds.len - K ..]);
    }
    outByte('\n');
}

// ---------------- tokens / parser ----------------
const TokKind = enum { num, name, op };
const Tok = struct { kind: TokKind, s: usize, e: usize, c: u8, dot: bool };
var toks: [4096]Tok = undefined;
var ntok: usize = 0;
var pos: usize = 0;
var cur_line: []const u8 = "";

const NodeKind = enum { num, vr, neg, bin, func };
const Node = struct { kind: NodeKind, op: u8 = 0, a: usize = 0, b: usize = 0, tok: usize = 0, f: u8 = 0 };
var nodes: [4096]Node = undefined;
var nnode: usize = 0;

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}
fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') or c == '_';
}

fn addTok(t: Tok) bool {
    if (ntok >= toks.len) return false;
    toks[ntok] = t;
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
            var dot = false;
            if (i + 1 < line.len and line[i] == '.' and isDigit(line[i + 1])) {
                dot = true;
                i += 1;
                while (i < line.len and isDigit(line[i])) i += 1;
            }
            if (!addTok(.{ .kind = .num, .s = s, .e = i, .c = 0, .dot = dot })) return false;
        } else if (isAlpha(c)) {
            const s = i;
            while (i < line.len and (isAlpha(line[i]) or isDigit(line[i]))) i += 1;
            if (!addTok(.{ .kind = .name, .s = s, .e = i, .c = 0, .dot = false })) return false;
        } else if (c == '+' or c == '-' or c == '*' or c == '/' or c == '^' or c == '(' or c == ')' or c == '=' or c == ':') {
            if (!addTok(.{ .kind = .op, .s = i, .e = i + 1, .c = c, .dot = false })) return false;
            i += 1;
        } else {
            return false;
        }
    }
    return true;
}

const SynErr = error{Syntax};

fn newNode(n: Node) usize {
    nodes[nnode] = n;
    nnode += 1;
    return nnode - 1;
}

fn isOp(c: u8) bool {
    return pos < ntok and toks[pos].kind == .op and toks[pos].c == c;
}

fn funcId(name: []const u8) ?u8 {
    const names = [_][]const u8{ "floor", "ceil", "round", "abs", "num", "den" };
    for (names, 0..) |nm, i| {
        if (std.mem.eql(u8, nm, name)) return @intCast(i);
    }
    return null;
}

fn parseExpr() SynErr!usize {
    var l = try parseTerm();
    while (isOp('+') or isOp('-')) {
        const c = toks[pos].c;
        pos += 1;
        const r = try parseTerm();
        l = newNode(.{ .kind = .bin, .op = c, .a = l, .b = r });
    }
    return l;
}

fn parseTerm() SynErr!usize {
    var l = try parseFactor();
    while (isOp('*') or isOp('/')) {
        const c = toks[pos].c;
        pos += 1;
        const r = try parseFactor();
        l = newNode(.{ .kind = .bin, .op = c, .a = l, .b = r });
    }
    return l;
}

fn parseFactor() SynErr!usize {
    if (isOp('-')) {
        pos += 1;
        const a = try parseFactor();
        return newNode(.{ .kind = .neg, .a = a });
    }
    return parsePower();
}

fn parsePower() SynErr!usize {
    const a = try parseAtom();
    if (isOp('^')) {
        pos += 1;
        const b = try parseFactor();
        return newNode(.{ .kind = .bin, .op = '^', .a = a, .b = b });
    }
    return a;
}

fn parseAtom() SynErr!usize {
    if (pos >= ntok) return error.Syntax;
    const t = toks[pos];
    switch (t.kind) {
        .num => {
            pos += 1;
            return newNode(.{ .kind = .num, .tok = pos - 1 });
        },
        .name => {
            const nm = cur_line[t.s..t.e];
            if (funcId(nm)) |f| {
                pos += 1;
                if (!isOp('(')) return error.Syntax;
                pos += 1;
                const e = try parseExpr();
                if (!isOp(')')) return error.Syntax;
                pos += 1;
                return newNode(.{ .kind = .func, .f = f, .a = e });
            }
            pos += 1;
            return newNode(.{ .kind = .vr, .tok = pos - 1 });
        },
        .op => {
            if (t.c != '(') return error.Syntax;
            pos += 1;
            const e = try parseExpr();
            if (!isOp(')')) return error.Syntax;
            pos += 1;
            return e;
        },
    }
}

const Stmt = struct { assign: bool, target: []const u8, places: ?usize, root: usize };

fn parseStatement() SynErr!Stmt {
    var st = Stmt{ .assign = false, .target = "", .places = null, .root = 0 };
    if (ntok >= 2 and toks[0].kind == .name and toks[1].kind == .op and toks[1].c == '=') {
        const nm = cur_line[toks[0].s..toks[0].e];
        if (funcId(nm) != null) return error.Syntax;
        st.assign = true;
        st.target = nm;
        pos = 2;
        st.root = try parseExpr();
        if (pos != ntok) return error.Syntax;
        return st;
    }
    pos = 0;
    st.root = try parseExpr();
    if (pos == ntok) return st;
    if (isOp(':')) {
        pos += 1;
        if (pos >= ntok or toks[pos].kind != .num or toks[pos].dot) return error.Syntax;
        const digits = cur_line[toks[pos].s..toks[pos].e];
        var i: usize = 0;
        while (i < digits.len and digits[i] == '0') i += 1;
        const sig = digits[i..];
        if (sig.len > 3) return error.Syntax;
        var v: usize = 0;
        for (sig) |c| v = v * 10 + (c - '0');
        if (v > 100) return error.Syntax;
        pos += 1;
        if (pos != ntok) return error.Syntax;
        st.places = v;
        return st;
    }
    return error.Syntax;
}

// ---------------- variables ----------------
const Entry = struct { used: bool, name: []const u8, val: Rat };
var table: [8192]Entry = undefined;

fn findSlot(name: []const u8) usize {
    var h: u64 = 1469598103934665603;
    for (name) |c| {
        h ^= c;
        h *%= 1099511628211;
    }
    var i: usize = @intCast(h & 8191);
    while (table[i].used and !std.mem.eql(u8, table[i].name, name)) i = (i + 1) & 8191;
    return i;
}

var undef_name: []const u8 = "";

fn eval(i: usize) EvalErr!Rat {
    const nd = nodes[i];
    switch (nd.kind) {
        .num => return parseNum(cur_line[toks[nd.tok].s..toks[nd.tok].e]),
        .vr => {
            const nm = cur_line[toks[nd.tok].s..toks[nd.tok].e];
            const slot = findSlot(nm);
            if (!table[slot].used) {
                undef_name = nm;
                return error.Undef;
            }
            return table[slot].val;
        },
        .neg => {
            const v = try eval(nd.a);
            if (v.n.len == 0) return v;
            return .{ .neg = !v.neg, .n = v.n, .d = v.d };
        },
        .func => {
            const v = try eval(nd.a);
            return applyFunc(nd.f, v);
        },
        .bin => {
            const l = try eval(nd.a);
            const r = try eval(nd.b);
            switch (nd.op) {
                '+' => return ratAdd(l, r, false),
                '-' => return ratAdd(l, r, true),
                '*' => return ratMul(l, r),
                '/' => {
                    if (r.n.len == 0) return error.DivZero;
                    return ratMul(l, .{ .neg = r.neg, .n = r.d, .d = r.n });
                },
                '^' => return ratPow(l, r),
                else => unreachable,
            }
        },
    }
}

fn processLine(line: []const u8) void {
    arena_top = 0;
    cur_line = line;
    if (!tokenize(line)) {
        outStr("ERROR syntax\n");
        return;
    }
    if (ntok == 0) return;
    nnode = 0;
    const st = parseStatement() catch {
        outStr("ERROR syntax\n");
        return;
    };
    const v = eval(st.root) catch |err| {
        switch (err) {
            error.Undef => {
                outStr("ERROR undefined variable ");
                outStr(undef_name);
                outStr("\n");
            },
            error.DivZero => outStr("ERROR division by zero\n"),
            error.NonInt => outStr("ERROR non-integer exponent\n"),
            error.TooLarge => outStr("ERROR exponent too large\n"),
        }
        return;
    };
    if (st.assign) {
        const slot = findSlot(st.target);
        if (!table[slot].used) {
            const nb = perm_bytes[permb_top .. permb_top + st.target.len];
            @memcpy(nb, st.target);
            permb_top += st.target.len;
            table[slot].used = true;
            table[slot].name = nb;
        }
        table[slot].val = .{ .neg = v.neg, .n = permCopy(v.n), .d = permCopy(v.d) };
        printRat(v);
    } else if (st.places) |k| {
        printFixed(v, k);
    } else {
        printRat(v);
    }
}

pub fn main() void {
    for (&table) |*e| e.used = false;
    var total: usize = 0;
    while (total < inbuf.len) {
        const rc = linux.read(0, inbuf[total..].ptr, inbuf.len - total);
        const sr: isize = @bitCast(rc);
        if (sr <= 0) break;
        total += rc;
    }
    const input = inbuf[0..total];
    var start: usize = 0;
    while (start < total) {
        var end = start;
        while (end < total and input[end] != '\n') end += 1;
        processLine(input[start..end]);
        start = end + 1;
    }
    flush();
}
```