```zig
const std = @import("std");
const Allocator = std.mem.Allocator;
const Limb = u64;

const ONE_L = [_]Limb{1};
const TWO_L = [_]Limb{2};
const TEN_L = [_]Limb{10};

const Rat = struct {
    neg: bool,
    num: []const Limb,
    den: []const Limb,
};

const ZERO_R = Rat{ .neg = false, .num = &[_]Limb{}, .den = &ONE_L };
const ONE_R = Rat{ .neg = false, .num = &ONE_L, .den = &ONE_L };

fn trimLen(s: []const Limb) usize {
    var n = s.len;
    while (n > 0 and s[n - 1] == 0) n -= 1;
    return n;
}

fn cmpLimbs(a: []const Limb, b: []const Limb) i32 {
    if (a.len != b.len) return if (a.len < b.len) -1 else 1;
    var i = a.len;
    while (i > 0) {
        i -= 1;
        if (a[i] != b[i]) return if (a[i] < b[i]) -1 else 1;
    }
    return 0;
}

fn fromU64(al: Allocator, v: u64) ![]const Limb {
    if (v == 0) return &[_]Limb{};
    const r = try al.alloc(Limb, 1);
    r[0] = v;
    return r;
}

fn addLimbs(al: Allocator, a: []const Limb, b: []const Limb) ![]const Limb {
    const n = @max(a.len, b.len);
    const r = try al.alloc(Limb, n + 1);
    var carry: u64 = 0;
    for (0..n) |i| {
        const x: u128 = if (i < a.len) a[i] else 0;
        const y: u128 = if (i < b.len) b[i] else 0;
        const s = x + y + carry;
        r[i] = @truncate(s);
        carry = @truncate(s >> 64);
    }
    r[n] = carry;
    return r[0..trimLen(r)];
}

fn subLimbs(al: Allocator, a: []const Limb, b: []const Limb) ![]const Limb {
    const r = try al.alloc(Limb, a.len);
    var borrow: u128 = 0;
    for (0..a.len) |i| {
        const x: u128 = a[i];
        const y: u128 = if (i < b.len) b[i] else 0;
        const rhs = y + borrow;
        if (x >= rhs) {
            r[i] = @truncate(x - rhs);
            borrow = 0;
        } else {
            r[i] = @truncate(x + (@as(u128, 1) << 64) - rhs);
            borrow = 1;
        }
    }
    return r[0..trimLen(r)];
}

fn mulLimbs(al: Allocator, a: []const Limb, b: []const Limb) ![]const Limb {
    if (a.len == 0 or b.len == 0) return &[_]Limb{};
    const r = try al.alloc(Limb, a.len + b.len);
    @memset(r, 0);
    for (a, 0..) |ai, i| {
        var carry: u64 = 0;
        for (b, 0..) |bj, j| {
            const t: u128 = @as(u128, ai) * bj + r[i + j] + carry;
            r[i + j] = @truncate(t);
            carry = @truncate(t >> 64);
        }
        r[i + b.len] = carry;
    }
    return r[0..trimLen(r)];
}

fn mulAddSmall(al: Allocator, a: []const Limb, m: u64, add: u64) ![]const Limb {
    const r = try al.alloc(Limb, a.len + 1);
    var carry: u64 = add;
    for (a, 0..) |ai, i| {
        const t: u128 = @as(u128, ai) * m + carry;
        r[i] = @truncate(t);
        carry = @truncate(t >> 64);
    }
    r[a.len] = carry;
    return r[0..trimLen(r)];
}

fn divSmallInPlace(a: []Limb, d: u64) u64 {
    var rem: u64 = 0;
    var i = a.len;
    while (i > 0) {
        i -= 1;
        const t: u128 = (@as(u128, rem) << 64) | a[i];
        a[i] = @truncate(t / d);
        rem = @truncate(t % d);
    }
    return rem;
}

fn toDec(al: Allocator, a: []const Limb) ![]u8 {
    if (a.len == 0) return al.dupe(u8, "0");
    const tmp = try al.alloc(Limb, a.len);
    @memcpy(tmp, a);
    var cur: usize = a.len;
    const buf = try al.alloc(u8, a.len * 21 + 40);
    var pos: usize = buf.len;
    const CH: u64 = 10_000_000_000_000_000_000;
    while (cur > 0) {
        const rem = divSmallInPlace(tmp[0..cur], CH);
        cur = trimLen(tmp[0..cur]);
        var k: usize = 0;
        var r = rem;
        while (k < 19) : (k += 1) {
            pos -= 1;
            buf[pos] = @as(u8, @intCast(r % 10)) + '0';
            r /= 10;
        }
    }
    while (pos + 1 < buf.len and buf[pos] == '0') pos += 1;
    return buf[pos..];
}

fn shlInto(out: []Limb, src: []const Limb, s: u6) Limb {
    var carry: u64 = 0;
    for (src, 0..) |v, i| {
        const t: u128 = @as(u128, v) << s;
        out[i] = @as(u64, @truncate(t)) | carry;
        carry = @truncate(t >> 64);
    }
    return carry;
}

fn shrInto(out: []Limb, src: []const Limb, s: u6) void {
    for (out, 0..) |*o, i| {
        const lo: u128 = src[i];
        const hi: u128 = src[i + 1];
        o.* = @truncate(((hi << 64) | lo) >> s);
    }
}

fn knuthCore(un: []Limb, vn: []const Limb, q: []Limb) void {
    const n = vn.len;
    const m = un.len - n - 1;
    const vtop: u128 = vn[n - 1];
    const vsec: u128 = vn[n - 2];
    const B: u128 = @as(u128, 1) << 64;
    var j: usize = m + 1;
    while (j > 0) {
        j -= 1;
        const num: u128 = (@as(u128, un[j + n]) << 64) | un[j + n - 1];
        var qhat: u128 = num / vtop;
        var rhat: u128 = num % vtop;
        while (qhat >= B or qhat * vsec > ((rhat << 64) | un[j + n - 2])) {
            qhat -= 1;
            rhat += vtop;
            if (rhat >= B) break;
        }
        const qd: u64 = @truncate(qhat);
        var carry: u64 = 0;
        var borrow: u128 = 0;
        for (0..n) |i| {
            const p: u128 = @as(u128, qd) * vn[i] + carry;
            carry = @truncate(p >> 64);
            const lhs: u128 = un[i + j];
            const rhs: u128 = @as(u128, @as(u64, @truncate(p))) + borrow;
            if (lhs >= rhs) {
                un[i + j] = @truncate(lhs - rhs);
                borrow = 0;
            } else {
                un[i + j] = @truncate(lhs + B - rhs);
                borrow = 1;
            }
        }
        const lhs: u128 = un[j + n];
        const rhs: u128 = @as(u128, carry) + borrow;
        if (lhs >= rhs) {
            un[j + n] = @truncate(lhs - rhs);
            q[j] = qd;
        } else {
            un[j + n] = @truncate(lhs + B - rhs);
            const qd2 = qd - 1;
            var c: u128 = 0;
            for (0..n) |i| {
                const s: u128 = @as(u128, un[i + j]) + vn[i] + c;
                un[i + j] = @truncate(s);
                c = s >> 64;
            }
            un[j + n] +%= @as(u64, @truncate(c));
            q[j] = qd2;
        }
    }
}

const ModRes = struct { rl: usize, ql: usize };

fn modInPlace(x: []Limb, xl: usize, y: []const Limb, vn: []Limb, un: []Limb, q: []Limb) ModRes {
    const yl = y.len;
    if (cmpLimbs(x[0..xl], y) < 0) return .{ .rl = xl, .ql = 0 };
    if (yl == 1) {
        const d = y[0];
        var rem: u64 = 0;
        var i = xl;
        while (i > 0) {
            i -= 1;
            const t: u128 = (@as(u128, rem) << 64) | x[i];
            q[i] = @truncate(t / d);
            rem = @truncate(t % d);
        }
        x[0] = rem;
        return .{ .rl = if (rem == 0) 0 else 1, .ql = xl };
    }
    const n = yl;
    const s: u6 = @intCast(@clz(y[n - 1]));
    _ = shlInto(vn[0..n], y, s);
    un[xl] = shlInto(un[0..xl], x[0..xl], s);
    const m = xl - n;
    knuthCore(un[0 .. xl + 1], vn[0..n], q[0 .. m + 1]);
    shrInto(x[0..n], un[0 .. n + 1], s);
    return .{ .rl = trimLen(x[0..n]), .ql = m + 1 };
}

const DivRes = struct { q: []const Limb, r: []const Limb };

fn divmodBig(al: Allocator, a: []const Limb, b: []const Limb) !DivRes {
    if (cmpLimbs(a, b) < 0) return .{ .q = &[_]Limb{}, .r = a };
    const cap = a.len + 2;
    const x = try al.alloc(Limb, cap);
    @memcpy(x[0..a.len], a);
    const un = try al.alloc(Limb, cap);
    const vn = try al.alloc(Limb, cap);
    const q = try al.alloc(Limb, cap);
    const res = modInPlace(x, a.len, b, vn, un, q);
    const ql = trimLen(q[0..res.ql]);
    return .{ .q = q[0..ql], .r = x[0..res.rl] };
}

fn gcdBig(al: Allocator, a: []const Limb, b: []const Limb) ![]const Limb {
    if (a.len == 0) return b;
    if (b.len == 0) return a;
    if (a.len == 1 and b.len == 1) {
        var u = a[0];
        var v = b[0];
        while (v != 0) {
            const t = u % v;
            u = v;
            v = t;
        }
        return fromU64(al, u);
    }
    const cap = @max(a.len, b.len) + 2;
    const x0 = try al.alloc(Limb, cap);
    const y0 = try al.alloc(Limb, cap);
    const vn = try al.alloc(Limb, cap);
    const un = try al.alloc(Limb, cap);
    const q = try al.alloc(Limb, cap);
    @memcpy(x0[0..a.len], a);
    @memcpy(y0[0..b.len], b);
    var x = x0;
    var xl = a.len;
    var y = y0;
    var yl = b.len;
    while (yl > 0) {
        const r = modInPlace(x, xl, y[0..yl], vn, un, q);
        xl = r.rl;
        const tb = x;
        x = y;
        y = tb;
        const tl = xl;
        xl = yl;
        yl = tl;
    }
    return x[0..xl];
}

fn makeRat(al: Allocator, neg: bool, n: []const Limb, d: []const Limb) !Rat {
    if (n.len == 0) return ZERO_R;
    if (d.len == 1 and d[0] == 1) return .{ .neg = neg, .num = n, .den = d };
    const g = try gcdBig(al, n, d);
    if (g.len == 1 and g[0] == 1) return .{ .neg = neg, .num = n, .den = d };
    const nn = try divmodBig(al, n, g);
    const dd = try divmodBig(al, d, g);
    return .{ .neg = neg, .num = nn.q, .den = dd.q };
}

fn intRat(neg: bool, mag: []const Limb) Rat {
    return .{ .neg = neg and mag.len > 0, .num = mag, .den = &ONE_L };
}

fn ratNeg(a: Rat) Rat {
    var r = a;
    if (r.num.len > 0) r.neg = !r.neg;
    return r;
}

fn ratAdd(al: Allocator, a: Rat, b: Rat) !Rat {
    const p1 = try mulLimbs(al, a.num, b.den);
    const p2 = try mulLimbs(al, b.num, a.den);
    const d = try mulLimbs(al, a.den, b.den);
    var neg: bool = false;
    var n: []const Limb = undefined;
    if (a.neg == b.neg) {
        n = try addLimbs(al, p1, p2);
        neg = a.neg;
    } else {
        const c = cmpLimbs(p1, p2);
        if (c >= 0) {
            n = try subLimbs(al, p1, p2);
            neg = a.neg;
        } else {
            n = try subLimbs(al, p2, p1);
            neg = b.neg;
        }
    }
    return makeRat(al, neg, n, d);
}

fn ratMul(al: Allocator, a: Rat, b: Rat) !Rat {
    const n = try mulLimbs(al, a.num, b.num);
    const d = try mulLimbs(al, a.den, b.den);
    return makeRat(al, a.neg != b.neg, n, d);
}

fn ratDiv(al: Allocator, a: Rat, b: Rat) !Rat {
    const n = try mulLimbs(al, a.num, b.den);
    const d = try mulLimbs(al, a.den, b.num);
    return makeRat(al, a.neg != b.neg, n, d);
}

fn powBig(al: Allocator, base: []const Limb, k: u64) ![]const Limb {
    var result: []const Limb = &ONE_L;
    var b = base;
    var e = k;
    while (true) {
        if (e & 1 == 1) result = try mulLimbs(al, result, b);
        e >>= 1;
        if (e == 0) break;
        b = try mulLimbs(al, b, b);
    }
    return result;
}

const EvalErr = error{ UndefinedVar, DivZero, NonInteger, TooLarge, OutOfMemory };

fn evalPow(al: Allocator, base: Rat, ex: Rat) EvalErr!Rat {
    if (!(ex.den.len == 1 and ex.den[0] == 1)) return error.NonInteger;
    if (ex.num.len > 1) return error.TooLarge;
    const k: u64 = if (ex.num.len == 0) 0 else ex.num[0];
    if (k > 1000) return error.TooLarge;
    if (base.num.len == 0 and ex.neg and k > 0) return error.DivZero;
    if (k == 0) return ONE_R;
    if (base.num.len == 0) return ZERO_R;
    const pn = try powBig(al, base.num, k);
    const pd = try powBig(al, base.den, k);
    const neg = base.neg and (k % 2 == 1);
    if (ex.neg) return .{ .neg = neg, .num = pd, .den = pn };
    return .{ .neg = neg, .num = pn, .den = pd };
}

fn ratFloor(al: Allocator, a: Rat) !Rat {
    const dm = try divmodBig(al, a.num, a.den);
    const rnz = dm.r.len > 0;
    if (!a.neg) return intRat(false, dm.q);
    const m = if (rnz) try addLimbs(al, dm.q, &ONE_L) else dm.q;
    return intRat(true, m);
}

fn ratCeil(al: Allocator, a: Rat) !Rat {
    const dm = try divmodBig(al, a.num, a.den);
    const rnz = dm.r.len > 0;
    if (a.neg) return intRat(true, dm.q);
    const m = if (rnz) try addLimbs(al, dm.q, &ONE_L) else dm.q;
    return intRat(false, m);
}

fn ratRound(al: Allocator, a: Rat) !Rat {
    const p2 = try mulLimbs(al, a.num, &TWO_L);
    const t = try addLimbs(al, p2, a.den);
    const d2 = try mulLimbs(al, a.den, &TWO_L);
    const dm = try divmodBig(al, t, d2);
    return intRat(a.neg, dm.q);
}

fn roundScaled(al: Allocator, a: Rat, k: usize) !Rat {
    const sc = try powBig(al, &TEN_L, k);
    const p = try mulLimbs(al, a.num, sc);
    const t = try addLimbs(al, try mulLimbs(al, p, &TWO_L), a.den);
    const d2 = try mulLimbs(al, a.den, &TWO_L);
    const dm = try divmodBig(al, t, d2);
    return intRat(a.neg, dm.q);
}

fn parseNumber(al: Allocator, text: []const u8) !Rat {
    var n: []const Limb = &[_]Limb{};
    var frac: usize = 0;
    var after_dot = false;
    for (text) |c| {
        if (c == '.') {
            after_dot = true;
            continue;
        }
        n = try mulAddSmall(al, n, 10, c - '0');
        if (after_dot) frac += 1;
    }
    const d = try powBig(al, &TEN_L, frac);
    return makeRat(al, false, n, d);
}

fn fmtPlain(al: Allocator, r: Rat) ![]u8 {
    const ns = try toDec(al, r.num);
    const sign: []const u8 = if (r.neg) "-" else "";
    if (r.den.len == 1 and r.den[0] == 1) return std.fmt.allocPrint(al, "{s}{s}", .{ sign, ns });
    const ds = try toDec(al, r.den);
    return std.fmt.allocPrint(al, "{s}{s}/{s}", .{ sign, ns, ds });
}

fn fmtPlaces(al: Allocator, r: Rat, k: usize) ![]u8 {
    const ms = try toDec(al, r.num);
    const sign: []const u8 = if (r.neg) "-" else "";
    if (k == 0) return std.fmt.allocPrint(al, "{s}{s}", .{ sign, ms });
    const L = @max(ms.len, k + 1);
    const padded = try al.alloc(u8, L);
    @memset(padded, '0');
    @memcpy(padded[L - ms.len ..], ms);
    return std.fmt.allocPrint(al, "{s}{s}.{s}", .{ sign, padded[0 .. L - k], padded[L - k ..] });
}

fn cloneRat(pa: Allocator, r: Rat) !Rat {
    return .{
        .neg = r.neg,
        .num = try pa.dupe(Limb, r.num),
        .den = try pa.dupe(Limb, r.den),
    };
}

// ---------- Tokens and parsing ----------

const FuncKind = enum { floor, ceil, round, abs, num, den };
const TokKind = enum { num, name, func, plus, minus, star, slash, caret, lparen, rparen, eq, colon, eof };
const Tok = struct { kind: TokKind, text: []const u8, fk: FuncKind };

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') or c == '_';
}

fn funcOf(name: []const u8) ?FuncKind {
    if (std.mem.eql(u8, name, "floor")) return .floor;
    if (std.mem.eql(u8, name, "ceil")) return .ceil;
    if (std.mem.eql(u8, name, "round")) return .round;
    if (std.mem.eql(u8, name, "abs")) return .abs;
    if (std.mem.eql(u8, name, "num")) return .num;
    if (std.mem.eql(u8, name, "den")) return .den;
    return null;
}

fn tokenize(line: []const u8, toks: []Tok) ?usize {
    var n: usize = 0;
    var i: usize = 0;
    while (i < line.len) {
        const c = line[i];
        if (c == ' ' or c == '\t') {
            i += 1;
            continue;
        }
        if (n + 2 >= toks.len) return null;
        if (isDigit(c)) {
            const st = i;
            while (i < line.len and isDigit(line[i])) i += 1;
            if (i + 1 < line.len and line[i] == '.' and isDigit(line[i + 1])) {
                i += 1;
                while (i < line.len and isDigit(line[i])) i += 1;
            }
            toks[n] = .{ .kind = .num, .text = line[st..i], .fk = .floor };
            n += 1;
        } else if (isAlpha(c)) {
            const st = i;
            while (i < line.len and (isAlpha(line[i]) or isDigit(line[i]))) i += 1;
            const name = line[st..i];
            if (funcOf(name)) |f| {
                toks[n] = .{ .kind = .func, .text = name, .fk = f };
            } else {
                toks[n] = .{ .kind = .name, .text = name, .fk = .floor };
            }
            n += 1;
        } else {
            const k: TokKind = switch (c) {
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
            toks[n] = .{ .kind = k, .text = line[i .. i + 1], .fk = .floor };
            n += 1;
            i += 1;
        }
    }
    toks[n] = .{ .kind = .eof, .text = "", .fk = .floor };
    return n + 1;
}

const Node = union(enum) {
    lit: Rat,
    var_: []const u8,
    call: struct { f: FuncKind, arg: *Node },
    neg: *Node,
    bin: struct { op: TokKind, l: *Node, r: *Node },
};

const ParseErr = error{ Syntax, OutOfMemory };

const Parser = struct {
    al: Allocator,
    toks: []const Tok,
    pos: usize,

    fn kind(self: *Parser) TokKind {
        return self.toks[self.pos].kind;
    }

    fn mk(self: *Parser, n: Node) ParseErr!*Node {
        const p = try self.al.create(Node);
        p.* = n;
        return p;
    }

    fn expr(self: *Parser) ParseErr!*Node {
        var l = try self.term();
        while (true) {
            const k = self.kind();
            if (k != .plus and k != .minus) break;
            self.pos += 1;
            const r = try self.term();
            l = try self.mk(.{ .bin = .{ .op = k, .l = l, .r = r } });
        }
        return l;
    }

    fn term(self: *Parser) ParseErr!*Node {
        var l = try self.factor();
        while (true) {
            const k = self.kind();
            if (k != .star and k != .slash) break;
            self.pos += 1;
            const r = try self.factor();
            l = try self.mk(.{ .bin = .{ .op = k, .l = l, .r = r } });
        }
        return l;
    }

    fn factor(self: *Parser) ParseErr!*Node {
        if (self.kind() == .minus) {
            self.pos += 1;
            const c = try self.factor();
            return self.mk(.{ .neg = c });
        }
        return self.power();
    }

    fn power(self: *Parser) ParseErr!*Node {
        const a = try self.atom();
        if (self.kind() == .caret) {
            self.pos += 1;
            const e = try self.factor();
            return self.mk(.{ .bin = .{ .op = .caret, .l = a, .r = e } });
        }
        return a;
    }

    fn expect(self: *Parser, k: TokKind) ParseErr!void {
        if (self.kind() != k) return error.Syntax;
        self.pos += 1;
    }

    fn atom(self: *Parser) ParseErr!*Node {
        const t = self.toks[self.pos];
        switch (t.kind) {
            .num => {
                self.pos += 1;
                const v = try parseNumber(self.al, t.text);
                return self.mk(.{ .lit = v });
            },
            .name => {
                self.pos += 1;
                return self.mk(.{ .var_ = t.text });
            },
            .func => {
                self.pos += 1;
                try self.expect(.lparen);
                const e = try self.expr();
                try self.expect(.rparen);
                return self.mk(.{ .call = .{ .f = t.fk, .arg = e } });
            },
            .lparen => {
                self.pos += 1;
                const e = try self.expr();
                try self.expect(.rparen);
                return e;
            },
            else => return error.Syntax,
        }
    }
};

const Stmt = struct {
    kind: enum { assign, expr, places },
    name: []const u8,
    root: *Node,
    places: usize,
};

fn parseStatement(p: *Parser) ParseErr!Stmt {
    if (p.toks[0].kind == .name and p.toks[1].kind == .eq) {
        const name = p.toks[0].text;
        p.pos = 2;
        const root = try p.expr();
        if (p.kind() != .eof) return error.Syntax;
        return .{ .kind = .assign, .name = name, .root = root, .places = 0 };
    }
    const root = try p.expr();
    var st = Stmt{ .kind = .expr, .name = "", .root = root, .places = 0 };
    if (p.kind() == .colon) {
        p.pos += 1;
        const t = p.toks[p.pos];
        if (t.kind != .num) return error.Syntax;
        if (std.mem.indexOfScalar(u8, t.text, '.') != null) return error.Syntax;
        var v: usize = 0;
        for (t.text) |c| {
            v = v * 10 + (c - '0');
            if (v > 100) return error.Syntax;
        }
        p.pos += 1;
        st.kind = .places;
        st.places = v;
    }
    if (p.kind() != .eof) return error.Syntax;
    return st;
}

// ---------- Evaluation ----------

var g_vars: std.StringHashMap(Rat) = undefined;
var g_last_name: []const u8 = "";

fn eval(al: Allocator, n: *const Node) EvalErr!Rat {
    switch (n.*) {
        .lit => |r| return r,
        .var_ => |name| {
            if (g_vars.get(name)) |v| return v;
            g_last_name = name;
            return error.UndefinedVar;
        },
        .neg => |c| {
            const v = try eval(al, c);
            return ratNeg(v);
        },
        .call => |c| {
            const a = try eval(al, c.arg);
            switch (c.f) {
                .floor => return try ratFloor(al, a),
                .ceil => return try ratCeil(al, a),
                .round => return try ratRound(al, a),
                .abs => return Rat{ .neg = false, .num = a.num, .den = a.den },
                .num => return intRat(a.neg, a.num),
                .den => return intRat(false, a.den),
            }
        },
        .bin => |b| {
            const l = try eval(al, b.l);
            const r = try eval(al, b.r);
            switch (b.op) {
                .plus => return try ratAdd(al, l, r),
                .minus => return try ratAdd(al, l, ratNeg(r)),
                .star => return try ratMul(al, l, r),
                .slash => {
                    if (r.num.len == 0) return error.DivZero;
                    return try ratDiv(al, l, r);
                },
                .caret => return try evalPow(al, l, r),
                else => unreachable,
            }
        },
    }
}

// ---------- Driver ----------

fn emit(pa: Allocator, out: *std.ArrayList(u8), s: []const u8) !void {
    try out.appendSlice(pa, s);
}

fn isBlank(s: []const u8) bool {
    for (s) |c| {
        if (c != ' ' and c != '\t') return false;
    }
    return true;
}

fn processLine(al: Allocator, pa: Allocator, line: []const u8, out: *std.ArrayList(u8)) !void {
    var toks: [2048]Tok = undefined;
    const ntok = tokenize(line, &toks) orelse {
        try emit(pa, out, "ERROR syntax\n");
        return;
    };
    var p = Parser{ .al = al, .toks = toks[0..ntok], .pos = 0 };
    const st = parseStatement(&p) catch |e| {
        if (e == error.Syntax) {
            try emit(pa, out, "ERROR syntax\n");
            return;
        }
        return e;
    };
    const val = eval(al, st.root) catch |e| {
        const msg: []const u8 = switch (e) {
            error.UndefinedVar => try std.fmt.allocPrint(al, "ERROR undefined variable {s}\n", .{g_last_name}),
            error.DivZero => "ERROR division by zero\n",
            error.NonInteger => "ERROR non-integer exponent\n",
            error.TooLarge => "ERROR exponent too large\n",
            error.OutOfMemory => return error.OutOfMemory,
        };
        try emit(pa, out, msg);
        return;
    };
    switch (st.kind) {
        .assign => {
            const stored = try cloneRat(pa, val);
            try g_vars.put(st.name, stored);
            const s = try fmtPlain(al, val);
            try emit(pa, out, s);
            try emit(pa, out, "\n");
        },
        .expr => {
            const s = try fmtPlain(al, val);
            try emit(pa, out, s);
            try emit(pa, out, "\n");
        },
        .places => {
            const r = try roundScaled(al, val, st.places);
            const s = try fmtPlaces(al, r, st.places);
            try emit(pa, out, s);
            try emit(pa, out, "\n");
        },
    }
}

pub fn main() !void {
    const pa = std.heap.page_allocator;
    var input: std.ArrayList(u8) = .empty;
    const stdin = std.fs.File.stdin();
    var buf: [65536]u8 = undefined;
    while (true) {
        const n = try stdin.read(&buf);
        if (n == 0) break;
        try input.appendSlice(pa, buf[0..n]);
    }
    g_vars = std.StringHashMap(Rat).init(pa);
    var out: std.ArrayList(u8) = .empty;
    var arena = std.heap.ArenaAllocator.init(pa);
    var lines = std.mem.splitScalar(u8, input.items, '\n');
    while (lines.next()) |raw| {
        var line = raw;
        if (line.len > 0 and line[line.len - 1] == '\r') line = line[0 .. line.len - 1];
        if (isBlank(line)) continue;
        _ = arena.reset(.retain_capacity);
        try processLine(arena.allocator(), pa, line, &out);
    }
    try std.fs.File.stdout().writeAll(out.items);
}
```