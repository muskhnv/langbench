```zig
const std = @import("std");
const Alloc = std.mem.Allocator;

const ONE: []const u32 = &[_]u32{1};
const EMPTY: []const u32 = &[_]u32{};
const TEN: []const u32 = &[_]u32{10};
const BASE: u64 = 1 << 32;

const Rat = struct {
    neg: bool,
    num: []const u32,
    den: []const u32,
};

const ZERO: Rat = .{ .neg = false, .num = EMPTY, .den = ONE };
const ONE_RAT: Rat = .{ .neg = false, .num = ONE, .den = ONE };

fn isOne(m: []const u32) bool {
    return m.len == 1 and m[0] == 1;
}

fn normC(s: []const u32) []const u32 {
    var n = s.len;
    while (n > 0 and s[n - 1] == 0) n -= 1;
    return s[0..n];
}

fn normLen(s: []const u32) usize {
    var n = s.len;
    while (n > 0 and s[n - 1] == 0) n -= 1;
    return n;
}

fn cmpMag(a: []const u32, b: []const u32) i32 {
    if (a.len != b.len) return if (a.len < b.len) -1 else 1;
    var i = a.len;
    while (i > 0) {
        i -= 1;
        if (a[i] != b[i]) return if (a[i] < b[i]) -1 else 1;
    }
    return 0;
}

fn addMag(al: Alloc, a: []const u32, b: []const u32) Alloc.Error![]const u32 {
    const big = if (a.len >= b.len) a else b;
    const small = if (a.len >= b.len) b else a;
    const r = try al.alloc(u32, big.len + 1);
    var carry: u64 = 0;
    for (0..big.len) |i| {
        const sm: u64 = if (i < small.len) @as(u64, small[i]) else 0;
        const s: u64 = @as(u64, big[i]) + carry + sm;
        r[i] = @truncate(s);
        carry = s >> 32;
    }
    r[big.len] = @truncate(carry);
    return normC(r);
}

fn subMag(al: Alloc, a: []const u32, b: []const u32) Alloc.Error![]const u32 {
    const r = try al.alloc(u32, a.len);
    var borrow: i64 = 0;
    for (0..a.len) |i| {
        const bv: i64 = if (i < b.len) @as(i64, b[i]) else 0;
        var t: i64 = @as(i64, a[i]) - borrow - bv;
        if (t < 0) {
            t += @as(i64, 1) << 32;
            borrow = 1;
        } else {
            borrow = 0;
        }
        r[i] = @intCast(t);
    }
    return normC(r);
}

fn mulMag(al: Alloc, a: []const u32, b: []const u32) Alloc.Error![]const u32 {
    if (a.len == 0 or b.len == 0) return try al.alloc(u32, 0);
    const r = try al.alloc(u32, a.len + b.len);
    @memset(r, 0);
    for (a, 0..) |x, i| {
        var carry: u64 = 0;
        const xv: u64 = x;
        for (b, 0..) |y, j| {
            const t: u64 = xv * @as(u64, y) + @as(u64, r[i + j]) + carry;
            r[i + j] = @truncate(t);
            carry = t >> 32;
        }
        r[i + b.len] = @truncate(carry);
    }
    return normC(r);
}

fn mulSmallAdd(al: Alloc, a: []const u32, m: u32, add: u32) Alloc.Error![]const u32 {
    const out = try al.alloc(u32, a.len + 1);
    var carry: u64 = add;
    for (a, 0..) |x, i| {
        const t: u64 = @as(u64, x) * @as(u64, m) + carry;
        out[i] = @truncate(t);
        carry = t >> 32;
    }
    out[a.len] = @truncate(carry);
    return normC(out);
}

fn shlInto(dst: []u32, src: []const u32, s: u32) void {
    const sh: u6 = @intCast(s);
    var carry: u32 = 0;
    for (src, 0..) |x, i| {
        const t: u64 = @as(u64, x) << sh;
        dst[i] = @as(u32, @truncate(t)) | carry;
        carry = @truncate(t >> 32);
    }
    dst[src.len] = carry;
}

const DivOut = struct { ql: usize, rl: usize };

// u, v normalized, v nonempty.
fn divCore(u: []const u32, v: []const u32, q: []u32, r: []u32, un: []u32, vn: []u32) DivOut {
    if (cmpMag(u, v) < 0) {
        @memcpy(r[0..u.len], u);
        return .{ .ql = 0, .rl = u.len };
    }
    if (v.len == 1) {
        const d: u64 = v[0];
        var rem: u64 = 0;
        var i: usize = u.len;
        while (i > 0) {
            i -= 1;
            const cur: u64 = (rem << 32) | @as(u64, u[i]);
            q[i] = @truncate(cur / d);
            rem = cur % d;
        }
        r[0] = @truncate(rem);
        return .{ .ql = normLen(q[0..u.len]), .rl = if (rem == 0) 0 else 1 };
    }
    const n = v.len;
    const m = u.len - n;
    const s: u32 = @clz(v[n - 1]);
    shlInto(vn[0 .. n + 1], v, s);
    shlInto(un[0 .. u.len + 1], u, s);
    const vtop: u64 = vn[n - 1];
    const vsec: u64 = vn[n - 2];
    var j: usize = m + 1;
    while (j > 0) {
        j -= 1;
        const top: u64 = (@as(u64, un[j + n]) << 32) | @as(u64, un[j + n - 1]);
        var qhat: u64 = top / vtop;
        var rhat: u64 = top % vtop;
        while (true) {
            if (qhat >= BASE or @as(u128, qhat) * @as(u128, vsec) > ((@as(u128, rhat) << 32) | @as(u128, un[j + n - 2]))) {
                qhat -= 1;
                rhat += vtop;
                if (rhat < BASE) continue;
            }
            break;
        }
        var k: i64 = 0;
        var t: i64 = 0;
        for (0..n) |i| {
            const p: u64 = qhat * @as(u64, vn[i]);
            t = @as(i64, un[i + j]) - k - @as(i64, @intCast(p & 0xFFFFFFFF));
            un[i + j] = @truncate(@as(u64, @bitCast(t)));
            k = @as(i64, @intCast(p >> 32)) - (t >> 32);
        }
        t = @as(i64, un[j + n]) - k;
        un[j + n] = @truncate(@as(u64, @bitCast(t)));
        var qd: u64 = qhat;
        if (t < 0) {
            qd -= 1;
            var c: u64 = 0;
            for (0..n) |i| {
                const sum: u64 = @as(u64, un[i + j]) + @as(u64, vn[i]) + c;
                un[i + j] = @truncate(sum);
                c = sum >> 32;
            }
            un[j + n] = @truncate(@as(u64, un[j + n]) + c);
        }
        q[j] = @truncate(qd);
    }
    const sh: u6 = @intCast(s);
    for (0..n) |i| {
        const combined: u64 = (@as(u64, un[i + 1]) << 32) | @as(u64, un[i]);
        r[i] = @truncate(combined >> sh);
    }
    return .{ .ql = normLen(q[0 .. m + 1]), .rl = normLen(r[0..n]) };
}

const DivRes = struct { q: []const u32, r: []const u32 };

fn divRem(al: Alloc, u: []const u32, v: []const u32) Alloc.Error!DivRes {
    const q = try al.alloc(u32, u.len + 1);
    const r = try al.alloc(u32, @max(u.len, v.len) + 1);
    const un = try al.alloc(u32, u.len + 2);
    const vn = try al.alloc(u32, v.len + 2);
    const o = divCore(u, v, q, r, un, vn);
    return .{ .q = q[0..o.ql], .r = r[0..o.rl] };
}

fn gcdMag(al: Alloc, a: []const u32, b: []const u32) Alloc.Error![]const u32 {
    const L = @max(a.len, b.len) + 2;
    var xs = try al.alloc(u32, L);
    var ys = try al.alloc(u32, L);
    var rs = try al.alloc(u32, L);
    const q = try al.alloc(u32, L);
    const un = try al.alloc(u32, L);
    const vn = try al.alloc(u32, L);
    @memcpy(xs[0..a.len], a);
    @memcpy(ys[0..b.len], b);
    var xl = a.len;
    var yl = b.len;
    while (yl > 0) {
        const o = divCore(xs[0..xl], ys[0..yl], q, rs, un, vn);
        const tmp = xs;
        xs = ys;
        ys = rs;
        rs = tmp;
        xl = yl;
        yl = o.rl;
    }
    return xs[0..xl];
}

fn powMag(al: Alloc, m: []const u32, k: u32) Alloc.Error![]const u32 {
    var result: []const u32 = ONE;
    var base: []const u32 = m;
    var e = k;
    while (e > 0) {
        if (e & 1 == 1) result = try mulMag(al, result, base);
        e >>= 1;
        if (e > 0) base = try mulMag(al, base, base);
    }
    return result;
}

fn toDecimal(al: Alloc, m: []const u32) Alloc.Error![]u8 {
    if (m.len == 0) return try al.dupe(u8, "0");
    const work = try al.dupe(u32, m);
    var len: usize = m.len;
    const chunks = try al.alloc(u32, m.len * 2 + 2);
    var nch: usize = 0;
    while (len > 0) {
        var rem: u64 = 0;
        var i: usize = len;
        while (i > 0) {
            i -= 1;
            const cur: u64 = (rem << 32) | @as(u64, work[i]);
            work[i] = @truncate(cur / 1_000_000_000);
            rem = cur % 1_000_000_000;
        }
        chunks[nch] = @truncate(rem);
        nch += 1;
        len = normLen(work[0..len]);
    }
    const buf = try al.alloc(u8, nch * 9);
    var k: usize = 0;
    while (k < nch) : (k += 1) {
        var c: u32 = chunks[nch - 1 - k];
        const off = k * 9;
        var d: usize = 9;
        while (d > 0) {
            d -= 1;
            buf[off + d] = '0' + @as(u8, @intCast(c % 10));
            c /= 10;
        }
    }
    var start: usize = 0;
    while (start + 1 < buf.len and buf[start] == '0') start += 1;
    return buf[start..];
}

fn parseDecMag(al: Alloc, s: []const u8) Alloc.Error![]const u32 {
    var r: []const u32 = EMPTY;
    for (s) |ch| r = try mulSmallAdd(al, r, 10, @as(u32, ch - '0'));
    return r;
}

fn reduce(al: Alloc, neg: bool, n: []const u32, d: []const u32) Alloc.Error!Rat {
    if (n.len == 0) return ZERO;
    const g = try gcdMag(al, n, d);
    if (isOne(g)) return .{ .neg = neg, .num = n, .den = d };
    const nn = try divRem(al, n, g);
    const dd = try divRem(al, d, g);
    return .{ .neg = neg, .num = nn.q, .den = dd.q };
}

fn negRat(r: Rat) Rat {
    if (r.num.len == 0) return r;
    return .{ .neg = !r.neg, .num = r.num, .den = r.den };
}

fn ratAdd(al: Alloc, a: Rat, b: Rat) Alloc.Error!Rat {
    if (a.num.len == 0) return b;
    if (b.num.len == 0) return a;
    const p = try mulMag(al, a.num, b.den);
    const q = try mulMag(al, b.num, a.den);
    const den = try mulMag(al, a.den, b.den);
    var neg: bool = a.neg;
    var sum: []const u32 = EMPTY;
    if (a.neg == b.neg) {
        sum = try addMag(al, p, q);
    } else {
        const c = cmpMag(p, q);
        if (c == 0) return ZERO;
        if (c > 0) {
            sum = try subMag(al, p, q);
            neg = a.neg;
        } else {
            sum = try subMag(al, q, p);
            neg = b.neg;
        }
    }
    return reduce(al, neg, sum, den);
}

fn ratMul(al: Alloc, a: Rat, b: Rat) Alloc.Error!Rat {
    if (a.num.len == 0 or b.num.len == 0) return ZERO;
    const g1 = try gcdMag(al, a.num, b.den);
    const g2 = try gcdMag(al, b.num, a.den);
    var an: []const u32 = a.num;
    var bd: []const u32 = b.den;
    if (!isOne(g1)) {
        an = (try divRem(al, a.num, g1)).q;
        bd = (try divRem(al, b.den, g1)).q;
    }
    var bn: []const u32 = b.num;
    var ad: []const u32 = a.den;
    if (!isOne(g2)) {
        bn = (try divRem(al, b.num, g2)).q;
        ad = (try divRem(al, a.den, g2)).q;
    }
    const n = try mulMag(al, an, bn);
    const d = try mulMag(al, ad, bd);
    return .{ .neg = a.neg != b.neg, .num = n, .den = d };
}

fn ratDiv(al: Alloc, a: Rat, b: Rat) Alloc.Error!Rat {
    const inv = Rat{ .neg = b.neg, .num = b.den, .den = b.num };
    return ratMul(al, a, inv);
}

const EvalErr = error{ DivZero, NonInt, TooLarge, Undef, OutOfMemory };

fn powEval(al: Alloc, base: Rat, e: Rat) EvalErr!Rat {
    if (!isOne(e.den)) return error.NonInt;
    if (e.num.len > 2) return error.TooLarge;
    var v: u64 = 0;
    var i = e.num.len;
    while (i > 0) {
        i -= 1;
        v = (v << 32) | @as(u64, e.num[i]);
    }
    if (v > 1000) return error.TooLarge;
    if (v == 0) return ONE_RAT;
    if (base.num.len == 0) {
        if (e.neg) return error.DivZero;
        return ZERO;
    }
    const k: u32 = @intCast(v);
    const nm = try powMag(al, base.num, k);
    const dm = try powMag(al, base.den, k);
    const neg = base.neg and (k % 2 == 1);
    if (e.neg) return .{ .neg = neg, .num = dm, .den = nm };
    return .{ .neg = neg, .num = nm, .den = dm };
}

fn mkInt(neg: bool, m: []const u32) Rat {
    return .{ .neg = neg and m.len > 0, .num = m, .den = ONE };
}

fn ratFloor(al: Alloc, a: Rat) Alloc.Error!Rat {
    if (isOne(a.den)) return a;
    const dv = try divRem(al, a.num, a.den);
    if (!a.neg) return mkInt(false, dv.q);
    if (dv.r.len == 0) return mkInt(true, dv.q);
    return mkInt(true, try addMag(al, dv.q, ONE));
}

fn ratCeil(al: Alloc, a: Rat) Alloc.Error!Rat {
    if (isOne(a.den)) return a;
    const dv = try divRem(al, a.num, a.den);
    if (a.neg) return mkInt(true, dv.q);
    if (dv.r.len == 0) return mkInt(false, dv.q);
    return mkInt(false, try addMag(al, dv.q, ONE));
}

fn ratRound(al: Alloc, a: Rat) Alloc.Error!Rat {
    if (isOne(a.den)) return a;
    const dv = try divRem(al, a.num, a.den);
    const twice = try addMag(al, dv.r, dv.r);
    var q: []const u32 = dv.q;
    if (cmpMag(twice, a.den) >= 0) q = try addMag(al, q, ONE);
    return mkInt(a.neg, q);
}

fn writeRat(out: *std.Io.Writer, al: Alloc, r: Rat) !void {
    if (r.neg and r.num.len > 0) try out.writeByte('-');
    try out.writeAll(try toDecimal(al, r.num));
    if (!isOne(r.den)) {
        try out.writeByte('/');
        try out.writeAll(try toDecimal(al, r.den));
    }
}

fn formatPlaces(al: Alloc, r: Rat, k: u32) Alloc.Error![]u8 {
    const p = try powMag(al, TEN, k);
    const scaled = try mulMag(al, r.num, p);
    const dv = try divRem(al, scaled, r.den);
    var q: []const u32 = dv.q;
    const twice = try addMag(al, dv.r, dv.r);
    if (cmpMag(twice, r.den) >= 0) q = try addMag(al, q, ONE);
    const d = try toDecimal(al, q);
    const total = @max(d.len, @as(usize, k) + 1);
    const pad = try al.alloc(u8, total);
    @memset(pad, '0');
    @memcpy(pad[total - d.len ..], d);
    const neg = r.neg and q.len > 0;
    const extra: usize = (if (neg) @as(usize, 1) else 0) + (if (k > 0) @as(usize, 1) else 0);
    const out = try al.alloc(u8, total + extra);
    var o: usize = 0;
    if (neg) {
        out[0] = '-';
        o = 1;
    }
    if (k == 0) {
        @memcpy(out[o..], pad);
    } else {
        const ip = total - k;
        @memcpy(out[o .. o + ip], pad[0..ip]);
        o += ip;
        out[o] = '.';
        o += 1;
        @memcpy(out[o..], pad[ip..]);
    }
    return out;
}

// ---------- Tokenizer / parser ----------

const TokKind = enum { num, name, op, end };
const Tok = struct { kind: TokKind, text: []const u8 };

const Func = enum { floor, ceil, round, abs, num, den };

const Node = union(enum) {
    lit: Rat,
    ref: []const u8,
    neg: *Node,
    bin: struct { op: u8, l: *Node, r: *Node },
    call: struct { f: Func, arg: *Node },
};

const Var = struct { name: []const u8, val: Rat };

const PErr = error{ Syntax, OutOfMemory };

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') or c == '_';
}

fn tokenize(al: Alloc, line: []const u8) PErr![]const Tok {
    var toks: std.ArrayList(Tok) = .empty;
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
            try toks.append(al, .{ .kind = .num, .text = line[start..i] });
        } else if (isAlpha(c)) {
            const start = i;
            while (i < line.len and (isAlpha(line[i]) or isDigit(line[i]))) i += 1;
            try toks.append(al, .{ .kind = .name, .text = line[start..i] });
        } else if (std.mem.indexOfScalar(u8, "+-*/^()=:", c) != null) {
            try toks.append(al, .{ .kind = .op, .text = line[i .. i + 1] });
            i += 1;
        } else {
            return error.Syntax;
        }
    }
    try toks.append(al, .{ .kind = .end, .text = "" });
    return toks.items;
}

fn isOp(t: Tok, c: u8) bool {
    return t.kind == .op and t.text[0] == c;
}

fn parseLiteral(al: Alloc, text: []const u8) Alloc.Error!Rat {
    const buf = try al.alloc(u8, text.len);
    var n: usize = 0;
    var frac: usize = 0;
    var seen_dot = false;
    for (text) |ch| {
        if (ch == '.') {
            seen_dot = true;
            continue;
        }
        buf[n] = ch;
        n += 1;
        if (seen_dot) frac += 1;
    }
    const num = try parseDecMag(al, buf[0..n]);
    const tp = try al.alloc(u8, frac + 1);
    @memset(tp, '0');
    tp[0] = '1';
    const den = try parseDecMag(al, tp);
    return reduce(al, false, num, den);
}

const Parser = struct {
    toks: []const Tok,
    pos: usize = 0,
    al: Alloc,

    fn peek(self: *Parser) Tok {
        return self.toks[self.pos];
    }

    fn advance(self: *Parser) void {
        self.pos += 1;
    }

    fn mk(self: *Parser, n: Node) PErr!*Node {
        const p = try self.al.create(Node);
        p.* = n;
        return p;
    }

    fn parseExpr(self: *Parser) PErr!*Node {
        var left = try self.parseTerm();
        while (true) {
            const t = self.peek();
            if (!(isOp(t, '+') or isOp(t, '-'))) break;
            self.advance();
            const right = try self.parseTerm();
            left = try self.mk(.{ .bin = .{ .op = t.text[0], .l = left, .r = right } });
        }
        return left;
    }

    fn parseTerm(self: *Parser) PErr!*Node {
        var left = try self.parseFactor();
        while (true) {
            const t = self.peek();
            if (!(isOp(t, '*') or isOp(t, '/'))) break;
            self.advance();
            const right = try self.parseFactor();
            left = try self.mk(.{ .bin = .{ .op = t.text[0], .l = left, .r = right } });
        }
        return left;
    }

    fn parseFactor(self: *Parser) PErr!*Node {
        if (isOp(self.peek(), '-')) {
            self.advance();
            const c = try self.parseFactor();
            return self.mk(.{ .neg = c });
        }
        return self.parsePower();
    }

    fn parsePower(self: *Parser) PErr!*Node {
        const base = try self.parseAtom();
        if (isOp(self.peek(), '^')) {
            self.advance();
            const e = try self.parseFactor();
            return self.mk(.{ .bin = .{ .op = '^', .l = base, .r = e } });
        }
        return base;
    }

    fn parseAtom(self: *Parser) PErr!*Node {
        const t = self.peek();
        switch (t.kind) {
            .num => {
                self.advance();
                const r = try parseLiteral(self.al, t.text);
                return self.mk(.{ .lit = r });
            },
            .name => {
                self.advance();
                if (std.meta.stringToEnum(Func, t.text)) |f| {
                    if (!isOp(self.peek(), '(')) return error.Syntax;
                    self.advance();
                    const arg = try self.parseExpr();
                    if (!isOp(self.peek(), ')')) return error.Syntax;
                    self.advance();
                    return self.mk(.{ .call = .{ .f = f, .arg = arg } });
                }
                return self.mk(.{ .ref = t.text });
            },
            .op => {
                if (isOp(t, '(')) {
                    self.advance();
                    const e = try self.parseExpr();
                    if (!isOp(self.peek(), ')')) return error.Syntax;
                    self.advance();
                    return e;
                }
                return error.Syntax;
            },
            .end => return error.Syntax,
        }
    }
};

const Stmt = struct {
    name: ?[]const u8,
    e: *Node,
    places: ?u32,
};

fn parseStatement(p: *Parser) PErr!Stmt {
    var name: ?[]const u8 = null;
    if (p.toks[0].kind == .name and isOp(p.toks[1], '=') and std.meta.stringToEnum(Func, p.toks[0].text) == null) {
        name = p.toks[0].text;
        p.pos = 2;
    }
    const e = try p.parseExpr();
    var places: ?u32 = null;
    if (name == null and isOp(p.peek(), ':')) {
        p.advance();
        const t = p.peek();
        if (t.kind != .num or std.mem.indexOfScalar(u8, t.text, '.') != null) return error.Syntax;
        var v: u32 = 0;
        for (t.text) |ch| {
            v = @min(v * 10 + @as(u32, ch - '0'), 1000);
        }
        if (v > 100) return error.Syntax;
        places = v;
        p.advance();
    }
    if (p.peek().kind != .end) return error.Syntax;
    return .{ .name = name, .e = e, .places = places };
}

// ---------- Evaluation ----------

var undef_name: []const u8 = "";

fn lookup(vars: []const Var, name: []const u8) ?Rat {
    for (vars) |v| {
        if (std.mem.eql(u8, v.name, name)) return v.val;
    }
    return null;
}

fn eval(al: Alloc, vars: []const Var, n: *const Node) EvalErr!Rat {
    switch (n.*) {
        .lit => |r| return r,
        .ref => |name| {
            if (lookup(vars, name)) |v| return v;
            undef_name = name;
            return error.Undef;
        },
        .neg => |c| {
            const v = try eval(al, vars, c);
            return negRat(v);
        },
        .bin => |b| {
            const l = try eval(al, vars, b.l);
            const r = try eval(al, vars, b.r);
            switch (b.op) {
                '+' => return ratAdd(al, l, r),
                '-' => return ratAdd(al, l, negRat(r)),
                '*' => return ratMul(al, l, r),
                '/' => {
                    if (r.num.len == 0) return error.DivZero;
                    return ratDiv(al, l, r);
                },
                else => return powEval(al, l, r),
            }
        },
        .call => |c| {
            const v = try eval(al, vars, c.arg);
            switch (c.f) {
                .floor => return ratFloor(al, v),
                .ceil => return ratCeil(al, v),
                .round => return ratRound(al, v),
                .abs => return Rat{ .neg = false, .num = v.num, .den = v.den },
                .num => return Rat{ .neg = v.neg, .num = v.num, .den = ONE },
                .den => return Rat{ .neg = false, .num = v.den, .den = ONE },
            }
        },
    }
}

fn printEvalErr(out: *std.Io.Writer, err: EvalErr) !void {
    switch (err) {
        error.Undef => try out.print("ERROR undefined variable {s}\n", .{undef_name}),
        error.DivZero => try out.writeAll("ERROR division by zero\n"),
        error.NonInt => try out.writeAll("ERROR non-integer exponent\n"),
        error.TooLarge => try out.writeAll("ERROR exponent too large\n"),
        error.OutOfMemory => return error.OutOfMemory,
    }
}

fn processLine(al: Alloc, persist: Alloc, vars: *std.ArrayList(Var), line: []const u8, out: *std.Io.Writer) !void {
    const toks = tokenize(al, line) catch |err| {
        if (err == error.OutOfMemory) return error.OutOfMemory;
        try out.writeAll("ERROR syntax\n");
        return;
    };
    if (toks.len == 1) return;
    var p = Parser{ .toks = toks, .al = al };
    const st = parseStatement(&p) catch |err| {
        if (err == error.OutOfMemory) return error.OutOfMemory;
        try out.writeAll("ERROR syntax\n");
        return;
    };
    const v = eval(al, vars.items, st.e) catch |err| {
        try printEvalErr(out, err);
        return;
    };
    if (st.name) |name| {
        const pn = try persist.dupe(u32, v.num);
        const pd = try persist.dupe(u32, v.den);
        const val = Rat{ .neg = v.neg, .num = pn, .den = pd };
        var found = false;
        for (vars.items) |*it| {
            if (std.mem.eql(u8, it.name, name)) {
                it.val = val;
                found = true;
                break;
            }
        }
        if (!found) {
            const pname = try persist.dupe(u8, name);
            try vars.append(persist, .{ .name = pname, .val = val });
        }
        try writeRat(out, al, v);
        try out.writeByte('\n');
    } else if (st.places) |k| {
        const s = try formatPlaces(al, v, k);
        try out.writeAll(s);
        try out.writeByte('\n');
    } else {
        try writeRat(out, al, v);
        try out.writeByte('\n');
    }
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

    var vars: std.ArrayList(Var) = .empty;
    var it = std.mem.splitScalar(u8, input, '\n');
    while (it.next()) |raw| {
        var line = raw;
        if (line.len > 0 and line[line.len - 1] == '\r') line = line[0 .. line.len - 1];
        var arena = std.heap.ArenaAllocator.init(std.heap.page_allocator);
        defer arena.deinit();
        try processLine(arena.allocator(), gpa, &vars, line, out);
    }
    try out.flush();
}
```