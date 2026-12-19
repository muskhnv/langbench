```zig
const std = @import("std");
const Allocator = std.mem.Allocator;

const Mag = []const u32;
const EMPTY: Mag = &[_]u32{};
const ONE_ARR = [_]u32{1};
const ONE: Mag = &ONE_ARR;
const TEN_ARR = [_]u32{10};
const TEN: Mag = &TEN_ARR;
const TWO_ARR = [_]u32{2};
const TWO: Mag = &TWO_ARR;

const Val = struct { neg: bool, num: Mag, den: Mag };

fn trim(s: []const u32) Mag {
    var n = s.len;
    while (n > 0 and s[n - 1] == 0) n -= 1;
    return s[0..n];
}

fn cmpMag(a: Mag, b: Mag) i32 {
    if (a.len != b.len) return if (a.len < b.len) -1 else 1;
    var i = a.len;
    while (i > 0) {
        i -= 1;
        if (a[i] != b[i]) return if (a[i] < b[i]) -1 else 1;
    }
    return 0;
}

fn addMag(alloc: Allocator, a: Mag, b: Mag) !Mag {
    const n = @max(a.len, b.len);
    const r = try alloc.alloc(u32, n + 1);
    var carry: u64 = 0;
    for (0..n) |i| {
        const x: u64 = if (i < a.len) a[i] else 0;
        const y: u64 = if (i < b.len) b[i] else 0;
        const s = x + y + carry;
        r[i] = @truncate(s);
        carry = s >> 32;
    }
    r[n] = @truncate(carry);
    return trim(r);
}

fn subMag(alloc: Allocator, a: Mag, b: Mag) !Mag {
    const r = try alloc.alloc(u32, a.len);
    var borrow: i64 = 0;
    for (0..a.len) |i| {
        const y: i64 = if (i < b.len) b[i] else 0;
        var d: i64 = @as(i64, a[i]) - y - borrow;
        if (d < 0) {
            d += 1 << 32;
            borrow = 1;
        } else {
            borrow = 0;
        }
        r[i] = @intCast(d);
    }
    return trim(r);
}

fn mulMag(alloc: Allocator, a: Mag, b: Mag) !Mag {
    if (a.len == 0 or b.len == 0) return EMPTY;
    const r = try alloc.alloc(u32, a.len + b.len);
    @memset(r, 0);
    for (a, 0..) |ai, i| {
        var carry: u64 = 0;
        for (b, 0..) |bj, j| {
            const t: u64 = @as(u64, ai) * @as(u64, bj) + @as(u64, r[i + j]) + carry;
            r[i + j] = @truncate(t);
            carry = t >> 32;
        }
        r[i + b.len] = @truncate(carry);
    }
    return trim(r);
}

fn mulAddSmall(alloc: Allocator, a: Mag, m: u32, c: u32) !Mag {
    const r = try alloc.alloc(u32, a.len + 1);
    var carry: u64 = c;
    for (a, 0..) |ai, i| {
        const t: u64 = @as(u64, ai) * @as(u64, m) + carry;
        r[i] = @truncate(t);
        carry = t >> 32;
    }
    r[a.len] = @truncate(carry);
    return trim(r);
}

const SmallDiv = struct { q: Mag, r: u32 };

fn divSmall(alloc: Allocator, u: Mag, d: u32) !SmallDiv {
    const q = try alloc.alloc(u32, u.len);
    var rem: u64 = 0;
    var i = u.len;
    while (i > 0) {
        i -= 1;
        const cur: u64 = (rem << 32) | @as(u64, u[i]);
        q[i] = @intCast(cur / @as(u64, d));
        rem = cur % @as(u64, d);
    }
    return .{ .q = trim(q), .r = @intCast(rem) };
}

const DM = struct { q: Mag, r: Mag };

fn divmod(alloc: Allocator, u: Mag, v: Mag) !DM {
    if (cmpMag(u, v) < 0) return .{ .q = EMPTY, .r = u };
    if (v.len == 1) {
        const d = try divSmall(alloc, u, v[0]);
        const r = try alloc.alloc(u32, 1);
        r[0] = d.r;
        return .{ .q = d.q, .r = trim(r) };
    }
    const n = v.len;
    const m = u.len - n;
    const s: usize = @clz(v[n - 1]);
    const vn = try alloc.alloc(u32, n);
    const un = try alloc.alloc(u32, u.len + 1);
    if (s == 0) {
        @memcpy(vn, v);
        @memcpy(un[0..u.len], u);
        un[u.len] = 0;
    } else {
        const sh: u5 = @intCast(s);
        const rs: u5 = @intCast(32 - s);
        var k: usize = n - 1;
        while (k > 0) : (k -= 1) {
            vn[k] = (v[k] << sh) | (v[k - 1] >> rs);
        }
        vn[0] = v[0] << sh;
        un[u.len] = u[u.len - 1] >> rs;
        k = u.len - 1;
        while (k > 0) : (k -= 1) {
            un[k] = (u[k] << sh) | (u[k - 1] >> rs);
        }
        un[0] = u[0] << sh;
    }
    const q = try alloc.alloc(u32, m + 1);
    const BASE: u64 = 1 << 32;
    const vtop: u64 = vn[n - 1];
    const v2: u64 = vn[n - 2];
    var j: usize = m + 1;
    while (j > 0) {
        j -= 1;
        const num: u64 = (@as(u64, un[j + n]) << 32) | @as(u64, un[j + n - 1]);
        var qhat: u64 = num / vtop;
        var rhat: u64 = num % vtop;
        while (qhat >= BASE or qhat * v2 > ((rhat << 32) | @as(u64, un[j + n - 2]))) {
            qhat -= 1;
            rhat += vtop;
            if (rhat >= BASE) break;
        }
        var k: i64 = 0;
        var t: i64 = 0;
        var i: usize = 0;
        while (i < n) : (i += 1) {
            const p: u64 = qhat * @as(u64, vn[i]);
            t = @as(i64, un[i + j]) - k - @as(i64, @intCast(p & 0xFFFFFFFF));
            un[i + j] = @truncate(@as(u64, @bitCast(t)));
            k = @as(i64, @intCast(p >> 32)) - (t >> 32);
        }
        t = @as(i64, un[j + n]) - k;
        un[j + n] = @truncate(@as(u64, @bitCast(t)));
        q[j] = @truncate(qhat);
        if (t < 0) {
            q[j] -%= 1;
            var c: u64 = 0;
            i = 0;
            while (i < n) : (i += 1) {
                const s2: u64 = @as(u64, un[i + j]) + @as(u64, vn[i]) + c;
                un[i + j] = @truncate(s2);
                c = s2 >> 32;
            }
            un[j + n] +%= @as(u32, @truncate(c));
        }
    }
    const r = try alloc.alloc(u32, n);
    if (s == 0) {
        @memcpy(r, un[0..n]);
    } else {
        const sh: u5 = @intCast(s);
        const rs: u5 = @intCast(32 - s);
        var idx: usize = 0;
        while (idx < n - 1) : (idx += 1) {
            r[idx] = (un[idx] >> sh) | (un[idx + 1] << rs);
        }
        r[n - 1] = un[n - 1] >> sh;
    }
    return .{ .q = trim(q), .r = trim(r) };
}

fn modMag(alloc: Allocator, u: Mag, v: Mag) !Mag {
    return (try divmod(alloc, u, v)).r;
}

fn bitLen(a: Mag) usize {
    if (a.len == 0) return 0;
    const c: usize = @clz(a[a.len - 1]);
    return 32 * (a.len - 1) + (32 - c);
}

fn window(a: Mag, pos: usize) u64 {
    const li = pos / 32;
    const off: u7 = @intCast(pos % 32);
    var r: u128 = 0;
    var k: usize = 0;
    while (k < 3) : (k += 1) {
        const idx = li + k;
        if (idx < a.len) {
            r |= @as(u128, a[idx]) << @as(u7, @intCast(32 * k));
        }
    }
    return @truncate(r >> off);
}

fn comb(out: []u32, A: i64, a: Mag, B: i64, b: Mag) usize {
    const L = @max(a.len, b.len) + 2;
    var carry: i128 = 0;
    const A128: i128 = A;
    const B128: i128 = B;
    var i: usize = 0;
    while (i < L) : (i += 1) {
        const ai: i128 = if (i < a.len) @as(i128, a[i]) else 0;
        const bi: i128 = if (i < b.len) @as(i128, b[i]) else 0;
        const t: i128 = A128 * ai + B128 * bi + carry;
        out[i] = @truncate(t);
        carry = t >> 32;
    }
    return trim(out[0..L]).len;
}

fn gcdMag(alloc: Allocator, x: Mag, y: Mag) !Mag {
    const cap = @max(x.len, y.len) + 3;
    var a_buf = try alloc.alloc(u32, cap);
    var b_buf = try alloc.alloc(u32, cap);
    const t1 = try alloc.alloc(u32, cap);
    const t2 = try alloc.alloc(u32, cap);
    @memcpy(a_buf[0..x.len], x);
    @memcpy(b_buf[0..y.len], y);
    var la: usize = x.len;
    var lb: usize = y.len;
    if (cmpMag(a_buf[0..la], b_buf[0..lb]) < 0) {
        std.mem.swap([]u32, &a_buf, &b_buf);
        std.mem.swap(usize, &la, &lb);
    }
    while (lb > 0) {
        const a: Mag = a_buf[0..la];
        const b: Mag = b_buf[0..lb];
        const bl = bitLen(a);
        const shift: usize = if (bl > 31) bl - 31 else 0;
        var x0: i64 = @intCast(window(a, shift) & 0x7fffffff);
        var y0: i64 = @intCast(window(b, shift) & 0x7fffffff);
        var A: i64 = 1;
        var B: i64 = 0;
        var C: i64 = 0;
        var D: i64 = 1;
        while (true) {
            if (y0 + C <= 0 or y0 + D <= 0 or x0 + A < 0 or x0 + B < 0) break;
            const q1 = @divFloor(x0 + A, y0 + C);
            const q2 = @divFloor(x0 + B, y0 + D);
            if (q1 != q2) break;
            const T1 = A - q1 * C;
            A = C;
            C = T1;
            const T2 = B - q1 * D;
            B = D;
            D = T2;
            const T3 = x0 - q1 * y0;
            x0 = y0;
            y0 = T3;
        }
        if (B == 0) {
            const r = try modMag(alloc, a, b);
            @memcpy(a_buf[0..lb], b);
            la = lb;
            @memcpy(b_buf[0..r.len], r);
            lb = r.len;
        } else {
            const l1 = comb(t1, A, a, B, b);
            const l2 = comb(t2, C, a, D, b);
            @memcpy(a_buf[0..l1], t1[0..l1]);
            la = l1;
            @memcpy(b_buf[0..l2], t2[0..l2]);
            lb = l2;
        }
        if (cmpMag(a_buf[0..la], b_buf[0..lb]) < 0) {
            std.mem.swap([]u32, &a_buf, &b_buf);
            std.mem.swap(usize, &la, &lb);
        }
    }
    return a_buf[0..la];
}

fn makeVal(alloc: Allocator, neg: bool, n: Mag, d: Mag) !Val {
    if (n.len == 0) return .{ .neg = false, .num = EMPTY, .den = ONE };
    const g = try gcdMag(alloc, n, d);
    if (g.len == 1 and g[0] == 1) return .{ .neg = neg, .num = n, .den = d };
    const nq = (try divmod(alloc, n, g)).q;
    const dq = (try divmod(alloc, d, g)).q;
    return .{ .neg = neg, .num = nq, .den = dq };
}

fn intVal(neg: bool, m: Mag) Val {
    return .{ .neg = neg and m.len > 0, .num = m, .den = ONE };
}

fn isInt(v: Val) bool {
    return v.den.len == 1 and v.den[0] == 1;
}

fn addVal(alloc: Allocator, a: Val, b: Val, negb: bool) !Val {
    const bneg = if (negb) !b.neg else b.neg;
    const t1 = try mulMag(alloc, a.num, b.den);
    const t2 = try mulMag(alloc, b.num, a.den);
    const d = try mulMag(alloc, a.den, b.den);
    var n: Mag = EMPTY;
    var neg: bool = false;
    if (a.neg == bneg) {
        n = try addMag(alloc, t1, t2);
        neg = a.neg;
    } else if (cmpMag(t1, t2) >= 0) {
        n = try subMag(alloc, t1, t2);
        neg = a.neg;
    } else {
        n = try subMag(alloc, t2, t1);
        neg = bneg;
    }
    return makeVal(alloc, neg, n, d);
}

fn mulVal(alloc: Allocator, a: Val, b: Val) !Val {
    const n = try mulMag(alloc, a.num, b.num);
    const d = try mulMag(alloc, a.den, b.den);
    return makeVal(alloc, a.neg != b.neg, n, d);
}

fn divVal(alloc: Allocator, a: Val, b: Val) !Val {
    const n = try mulMag(alloc, a.num, b.den);
    const d = try mulMag(alloc, a.den, b.num);
    return makeVal(alloc, a.neg != b.neg, n, d);
}

fn powMag(alloc: Allocator, base: Mag, e: u32) !Mag {
    if (e == 0) return ONE;
    var res: Mag = ONE;
    var b: Mag = base;
    var k = e;
    while (true) {
        if ((k & 1) == 1) res = try mulMag(alloc, res, b);
        k >>= 1;
        if (k == 0) break;
        b = try mulMag(alloc, b, b);
    }
    return res;
}

fn toDec(alloc: Allocator, m: Mag) ![]u8 {
    if (m.len == 0) return alloc.dupe(u8, "0");
    const chunks = try alloc.alloc(u32, m.len + 1);
    var cnt: usize = 0;
    var cur: Mag = m;
    while (cur.len > 0) {
        const d = try divSmall(alloc, cur, 1_000_000_000);
        chunks[cnt] = d.r;
        cnt += 1;
        cur = d.q;
    }
    const top = try std.fmt.allocPrint(alloc, "{d}", .{chunks[cnt - 1]});
    const total = top.len + (cnt - 1) * 9;
    const out = try alloc.alloc(u8, total);
    @memcpy(out[0..top.len], top);
    var p: usize = top.len;
    var k: usize = cnt - 1;
    while (k > 0) {
        k -= 1;
        _ = try std.fmt.bufPrint(out[p .. p + 9], "{d:0>9}", .{chunks[k]});
        p += 9;
    }
    return out;
}

fn fmtFrac(alloc: Allocator, v: Val) ![]u8 {
    const sign: []const u8 = if (v.neg) "-" else "";
    const ns = try toDec(alloc, v.num);
    if (isInt(v)) return std.mem.concat(alloc, u8, &.{ sign, ns });
    const ds = try toDec(alloc, v.den);
    return std.mem.concat(alloc, u8, &.{ sign, ns, "/", ds });
}

fn fmtPlaces(alloc: Allocator, v: Val, K: u32) ![]u8 {
    const p10 = try powMag(alloc, TEN, K);
    const N = try mulMag(alloc, v.num, p10);
    const N2 = try addMag(alloc, try mulMag(alloc, N, TWO), v.den);
    const D2 = try mulMag(alloc, v.den, TWO);
    const m = (try divmod(alloc, N2, D2)).q;
    const neg = v.neg and m.len > 0;
    const s = try toDec(alloc, m);
    const sign: []const u8 = if (neg) "-" else "";
    if (K == 0) return std.mem.concat(alloc, u8, &.{ sign, s });
    var s2: []const u8 = s;
    if (s.len <= K) {
        const padded = try alloc.alloc(u8, K + 1);
        const z = K + 1 - s.len;
        @memset(padded[0..z], '0');
        @memcpy(padded[z..], s);
        s2 = padded;
    }
    const ip = s2[0 .. s2.len - K];
    const fp = s2[s2.len - K ..];
    return std.mem.concat(alloc, u8, &.{ sign, ip, ".", fp });
}

fn parseNumber(alloc: Allocator, text: []const u8) !Val {
    var mag: Mag = EMPTY;
    var frac: u32 = 0;
    var dot = false;
    for (text) |c| {
        if (c == '.') {
            dot = true;
            continue;
        }
        mag = try mulAddSmall(alloc, mag, 10, @as(u32, c - '0'));
        if (dot) frac += 1;
    }
    if (frac == 0) return .{ .neg = false, .num = mag, .den = ONE };
    const den = try powMag(alloc, TEN, frac);
    return makeVal(alloc, false, mag, den);
}

// ---------- tokenizer ----------

const Kind = enum { num, name, plus, minus, star, slash, caret, lparen, rparen, eq, colon };
const Tok = struct { kind: Kind, start: usize, end: usize };

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') or c == '_';
}

fn tokenize(line: []const u8, buf: []Tok) ?[]Tok {
    var n: usize = 0;
    var i: usize = 0;
    while (i < line.len) {
        const c = line[i];
        if (c == ' ' or c == '\t') {
            i += 1;
            continue;
        }
        var kind: Kind = .num;
        var j: usize = i;
        if (isDigit(c)) {
            while (j < line.len and isDigit(line[j])) j += 1;
            if (j + 1 < line.len and line[j] == '.' and isDigit(line[j + 1])) {
                j += 1;
                while (j < line.len and isDigit(line[j])) j += 1;
            }
            kind = .num;
        } else if (isAlpha(c)) {
            while (j < line.len and (isAlpha(line[j]) or isDigit(line[j]))) j += 1;
            kind = .name;
        } else {
            kind = switch (c) {
                '+' => .plus,
                '-' => .minus,
                '*' => .star,
                '/' => .slash,
                '^' => .caret,
                '(' => .lparen,
                ')' => .rparen,
                '=' => .eq,
                ':' => .colon,
                else => return null,
            };
            j = i + 1;
        }
        if (n >= buf.len) return null;
        buf[n] = .{ .kind = kind, .start = i, .end = j };
        n += 1;
        i = j;
    }
    return buf[0..n];
}

// ---------- parser ----------

const FuncId = enum { floor, ceil, round, abs, num, den };
const NK = enum { lit, var_, func, neg, add, sub, mul, div, pow };
const Node = struct {
    k: NK,
    l: ?*Node = null,
    r: ?*Node = null,
    tok: usize = 0,
    f: FuncId = .floor,
};

const SynErr = error{ Syntax, OutOfMemory };

const Parser = struct {
    toks: []const Tok,
    pos: usize,
    alloc: Allocator,
};

var g_line: []const u8 = "";
var g_toks: []const Tok = &.{};
var g_alloc: Allocator = undefined;
var g_gpa: Allocator = undefined;
var g_vars: std.StringHashMap(Val) = undefined;
var g_undef: []const u8 = "";

fn peekKind(p: *Parser) ?Kind {
    if (p.pos < p.toks.len) return p.toks[p.pos].kind;
    return null;
}

fn mkNode(p: *Parser, k: NK, l: ?*Node, r: ?*Node) SynErr!*Node {
    const n = try p.alloc.create(Node);
    n.* = .{ .k = k, .l = l, .r = r };
    return n;
}

fn parseExpr(p: *Parser) SynErr!*Node {
    var left = try parseTerm(p);
    while (peekKind(p)) |k| {
        if (k != .plus and k != .minus) break;
        p.pos += 1;
        const right = try parseTerm(p);
        left = try mkNode(p, if (k == .plus) .add else .sub, left, right);
    }
    return left;
}

fn parseTerm(p: *Parser) SynErr!*Node {
    var left = try parseFactor(p);
    while (peekKind(p)) |k| {
        if (k != .star and k != .slash) break;
        p.pos += 1;
        const right = try parseFactor(p);
        left = try mkNode(p, if (k == .star) .mul else .div, left, right);
    }
    return left;
}

fn parseFactor(p: *Parser) SynErr!*Node {
    if (peekKind(p) == .minus) {
        p.pos += 1;
        const c = try parseFactor(p);
        return mkNode(p, .neg, c, null);
    }
    return parsePower(p);
}

fn parsePower(p: *Parser) SynErr!*Node {
    const base = try parseAtom(p);
    if (peekKind(p) == .caret) {
        p.pos += 1;
        const ex = try parseFactor(p);
        return mkNode(p, .pow, base, ex);
    }
    return base;
}

fn parseAtom(p: *Parser) SynErr!*Node {
    const k = peekKind(p) orelse return error.Syntax;
    switch (k) {
        .num => {
            p.pos += 1;
            const n = try mkNode(p, .lit, null, null);
            n.tok = p.pos - 1;
            return n;
        },
        .name => {
            const ti = p.pos;
            p.pos += 1;
            const text = g_line[p.toks[ti].start..p.toks[ti].end];
            if (std.meta.stringToEnum(FuncId, text)) |fid| {
                if (peekKind(p) != .lparen) return error.Syntax;
                p.pos += 1;
                const e = try parseExpr(p);
                if (peekKind(p) != .rparen) return error.Syntax;
                p.pos += 1;
                const n = try mkNode(p, .func, e, null);
                n.f = fid;
                return n;
            }
            const n = try mkNode(p, .var_, null, null);
            n.tok = ti;
            return n;
        },
        .lparen => {
            p.pos += 1;
            const e = try parseExpr(p);
            if (peekKind(p) != .rparen) return error.Syntax;
            p.pos += 1;
            return e;
        },
        else => return error.Syntax,
    }
}

const StmtKind = enum { assign, expr, places };
const Stmt = struct { kind: StmtKind, root: *Node, places: u32, target: []const u8 };

fn parseStmt(alloc: Allocator, toks: []const Tok) SynErr!Stmt {
    var p = Parser{ .toks = toks, .pos = 0, .alloc = alloc };
    if (toks.len >= 2 and toks[0].kind == .name and toks[1].kind == .eq) {
        const text = g_line[toks[0].start..toks[0].end];
        if (std.meta.stringToEnum(FuncId, text) == null) {
            p.pos = 2;
            const root = try parseExpr(&p);
            if (p.pos != toks.len) return error.Syntax;
            return .{ .kind = .assign, .root = root, .places = 0, .target = text };
        }
    }
    const root = try parseExpr(&p);
    var places: u32 = 0;
    var kind: StmtKind = .expr;
    if (p.pos < toks.len and toks[p.pos].kind == .colon) {
        p.pos += 1;
        if (p.pos >= toks.len or toks[p.pos].kind != .num) return error.Syntax;
        const t = toks[p.pos];
        const text = g_line[t.start..t.end];
        var v: u32 = 0;
        for (text) |c| {
            if (c == '.') return error.Syntax;
            v = v * 10 + @as(u32, c - '0');
            if (v > 1000) v = 1000;
        }
        if (v > 100) return error.Syntax;
        places = v;
        kind = .places;
        p.pos += 1;
    }
    if (p.pos != toks.len) return error.Syntax;
    return .{ .kind = kind, .root = root, .places = places, .target = "" };
}

// ---------- evaluation ----------

const EvalErr = error{ Undefined, DivZero, NonInt, TooLarge, OutOfMemory };

fn applyFunc(f: FuncId, v: Val) !Val {
    switch (f) {
        .abs => return .{ .neg = false, .num = v.num, .den = v.den },
        .num => return intVal(v.neg, v.num),
        .den => return intVal(false, v.den),
        .floor => {
            if (isInt(v)) return v;
            const dm = try divmod(g_alloc, v.num, v.den);
            if (!v.neg) return intVal(false, dm.q);
            if (dm.r.len == 0) return intVal(true, dm.q);
            return intVal(true, try addMag(g_alloc, dm.q, ONE));
        },
        .ceil => {
            if (isInt(v)) return v;
            const dm = try divmod(g_alloc, v.num, v.den);
            if (v.neg) return intVal(true, dm.q);
            if (dm.r.len == 0) return intVal(false, dm.q);
            return intVal(false, try addMag(g_alloc, dm.q, ONE));
        },
        .round => {
            if (isInt(v)) return v;
            const nn = try addMag(g_alloc, try mulMag(g_alloc, v.num, TWO), v.den);
            const dd = try mulMag(g_alloc, v.den, TWO);
            const m = (try divmod(g_alloc, nn, dd)).q;
            return intVal(v.neg, m);
        },
    }
}

fn powVal(base: Val, ex: Val) EvalErr!Val {
    if (!isInt(ex)) return error.NonInt;
    if (ex.num.len > 1 or (ex.num.len == 1 and ex.num[0] > 1000)) return error.TooLarge;
    const n: u32 = if (ex.num.len == 0) 0 else ex.num[0];
    if (base.num.len == 0 and ex.neg) return error.DivZero;
    const sgn = base.neg and ((n & 1) == 1);
    if (!ex.neg) {
        const num = try powMag(g_alloc, base.num, n);
        const den = try powMag(g_alloc, base.den, n);
        return .{ .neg = sgn and num.len > 0, .num = num, .den = den };
    }
    const num = try powMag(g_alloc, base.den, n);
    const den = try powMag(g_alloc, base.num, n);
    return .{ .neg = sgn and num.len > 0, .num = num, .den = den };
}

fn eval(n: *Node) EvalErr!Val {
    switch (n.k) {
        .lit => {
            const t = g_toks[n.tok];
            return parseNumber(g_alloc, g_line[t.start..t.end]);
        },
        .var_ => {
            const t = g_toks[n.tok];
            const name = g_line[t.start..t.end];
            if (g_vars.get(name)) |v| return v;
            g_undef = name;
            return error.Undefined;
        },
        .func => {
            const v = try eval(n.l.?);
            return applyFunc(n.f, v);
        },
        .neg => {
            var v = try eval(n.l.?);
            if (v.num.len > 0) v.neg = !v.neg;
            return v;
        },
        .add => {
            const a = try eval(n.l.?);
            const b = try eval(n.r.?);
            return addVal(g_alloc, a, b, false);
        },
        .sub => {
            const a = try eval(n.l.?);
            const b = try eval(n.r.?);
            return addVal(g_alloc, a, b, true);
        },
        .mul => {
            const a = try eval(n.l.?);
            const b = try eval(n.r.?);
            return mulVal(g_alloc, a, b);
        },
        .div => {
            const a = try eval(n.l.?);
            const b = try eval(n.r.?);
            if (b.num.len == 0) return error.DivZero;
            return divVal(g_alloc, a, b);
        },
        .pow => {
            const base = try eval(n.l.?);
            const ex = try eval(n.r.?);
            return powVal(base, ex);
        },
    }
}

fn errMsg(a: Allocator, e: EvalErr) ![]u8 {
    switch (e) {
        error.Undefined => return std.fmt.allocPrint(a, "ERROR undefined variable {s}", .{g_undef}),
        error.DivZero => return a.dupe(u8, "ERROR division by zero"),
        error.NonInt => return a.dupe(u8, "ERROR non-integer exponent"),
        error.TooLarge => return a.dupe(u8, "ERROR exponent too large"),
        error.OutOfMemory => return error.OutOfMemory,
    }
}

fn cloneVal(v: Val) !Val {
    return .{
        .neg = v.neg,
        .num = try g_gpa.dupe(u32, v.num),
        .den = try g_gpa.dupe(u32, v.den),
    };
}

fn processLine(line: []const u8, tbuf: []Tok) !?[]u8 {
    const a = g_alloc;
    var blank = true;
    for (line) |c| {
        if (c != ' ' and c != '\t') {
            blank = false;
            break;
        }
    }
    if (blank) return null;
    g_line = line;
    const toks = tokenize(line, tbuf) orelse return try a.dupe(u8, "ERROR syntax");
    const st = parseStmt(a, toks) catch |e| switch (e) {
        error.Syntax => return try a.dupe(u8, "ERROR syntax"),
        error.OutOfMemory => return error.OutOfMemory,
    };
    g_toks = toks;
    const v = eval(st.root) catch |e| {
        return try errMsg(a, e);
    };
    switch (st.kind) {
        .assign => {
            const cv = try cloneVal(v);
            const key = try g_gpa.dupe(u8, st.target);
            try g_vars.put(key, cv);
            return try fmtFrac(a, v);
        },
        .expr => return try fmtFrac(a, v),
        .places => return try fmtPlaces(a, v, st.places),
    }
}

fn readAll(alloc: Allocator) ![]u8 {
    var buf = try alloc.alloc(u8, 1 << 16);
    var len: usize = 0;
    const stdin = std.fs.File.stdin();
    while (true) {
        if (len == buf.len) {
            const nb = try alloc.alloc(u8, buf.len * 2);
            @memcpy(nb[0..len], buf[0..len]);
            buf = nb;
        }
        const n = try stdin.read(buf[len..]);
        if (n == 0) break;
        len += n;
    }
    return buf[0..len];
}

pub fn main() !void {
    var gpa_state = std.heap.GeneralPurposeAllocator(.{}){};
    const gpa = gpa_state.allocator();
    g_gpa = gpa;
    var arena = std.heap.ArenaAllocator.init(std.heap.page_allocator);
    defer arena.deinit();
    g_alloc = arena.allocator();
    g_vars = std.StringHashMap(Val).init(gpa);

    const data = try readAll(gpa);
    const stdout = std.fs.File.stdout();

    var toks_buf: [1100]Tok = undefined;
    var start: usize = 0;
    var i: usize = 0;
    while (i <= data.len) : (i += 1) {
        if (i == data.len or data[i] == '\n') {
            if (i == data.len and start == data.len) break;
            var line = data[start..i];
            start = i + 1;
            if (line.len > 0 and line[line.len - 1] == '\r') line = line[0 .. line.len - 1];
            _ = arena.reset(.retain_capacity);
            const out = try processLine(line, &toks_buf);
            if (out) |s| {
                try stdout.writeAll(s);
                try stdout.writeAll("\n");
            }
        }
    }
}
```