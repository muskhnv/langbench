The build failed because `std.posix.write` is not present in Zig 0.17.1. I switched the stdin and stdout calls to the raw Linux syscall wrappers in `std.os.linux`, which return an error-encoded `usize`. The rest of the program is unchanged.

```zig
const std = @import("std");
const Allocator = std.mem.Allocator;

const Nat = []const u32;
const ONE_NAT: Nat = &[_]u32{1};
const ZERO_NAT: Nat = &[_]u32{};

const Int = struct { neg: bool, mag: Nat };
const Rat = struct { num: Int, den: Nat };
const ZERO_RAT: Rat = .{ .num = .{ .neg = false, .mag = ZERO_NAT }, .den = ONE_NAT };

const ParseErr = error{ Syntax, OutOfMemory };
const EvalErr = error{ Undefined, DivZero, NonInt, TooLarge, OutOfMemory };

const FuncKind = enum { floor, ceil, round, abs, num, den };

fn funcKind(s: []const u8) ?FuncKind {
    if (std.mem.eql(u8, s, "floor")) return .floor;
    if (std.mem.eql(u8, s, "ceil")) return .ceil;
    if (std.mem.eql(u8, s, "round")) return .round;
    if (std.mem.eql(u8, s, "abs")) return .abs;
    if (std.mem.eql(u8, s, "num")) return .num;
    if (std.mem.eql(u8, s, "den")) return .den;
    return null;
}

fn mkInt(neg: bool, mag: Nat) Int {
    return .{ .neg = neg and mag.len > 0, .mag = mag };
}

fn intRat(neg: bool, mag: Nat) Rat {
    return .{ .num = mkInt(neg, mag), .den = ONE_NAT };
}

fn isOne(a: Nat) bool {
    return a.len == 1 and a[0] == 1;
}

fn trimLen(s: []const u32) usize {
    var l = s.len;
    while (l > 0 and s[l - 1] == 0) l -= 1;
    return l;
}

fn normSlice(s: []u32) Nat {
    return s[0..trimLen(s)];
}

fn cmpNat(a: Nat, b: Nat) std.math.Order {
    if (a.len != b.len) return if (a.len < b.len) .lt else .gt;
    var i = a.len;
    while (i > 0) {
        i -= 1;
        if (a[i] != b[i]) return if (a[i] < b[i]) .lt else .gt;
    }
    return .eq;
}

fn addNat(al: Allocator, a: Nat, b: Nat) !Nat {
    const n = @max(a.len, b.len);
    const r = try al.alloc(u32, n + 1);
    var c: u64 = 0;
    for (0..n) |i| {
        const x: u64 = if (i < a.len) @as(u64, a[i]) else 0;
        const y: u64 = if (i < b.len) @as(u64, b[i]) else 0;
        const s = x + y + c;
        r[i] = @truncate(s);
        c = s >> 32;
    }
    r[n] = @truncate(c);
    return normSlice(r);
}

fn subNat(al: Allocator, a: Nat, b: Nat) !Nat {
    const r = try al.alloc(u32, a.len);
    var borrow: i64 = 0;
    for (0..a.len) |i| {
        const y: i64 = if (i < b.len) @as(i64, b[i]) else 0;
        var d: i64 = @as(i64, a[i]) - y - borrow;
        if (d < 0) {
            d += 0x1_0000_0000;
            borrow = 1;
        } else {
            borrow = 0;
        }
        r[i] = @intCast(d);
    }
    return normSlice(r);
}

fn mulNat(al: Allocator, a: Nat, b: Nat) !Nat {
    if (a.len == 0 or b.len == 0) return ZERO_NAT;
    const r = try al.alloc(u32, a.len + b.len);
    @memset(r, 0);
    for (a, 0..) |ai, i| {
        var c: u64 = 0;
        const x: u64 = @as(u64, ai);
        for (b, 0..) |bj, j| {
            const t = @as(u64, r[i + j]) + x * @as(u64, bj) + c;
            r[i + j] = @truncate(t);
            c = t >> 32;
        }
        r[i + b.len] = @truncate(c);
    }
    return normSlice(r);
}

fn mulSmallAdd(al: Allocator, a: Nat, m: u32, c: u32) !Nat {
    const r = try al.alloc(u32, a.len + 1);
    var carry: u64 = c;
    for (a, 0..) |ai, i| {
        const t = @as(u64, ai) * @as(u64, m) + carry;
        r[i] = @truncate(t);
        carry = t >> 32;
    }
    r[a.len] = @truncate(carry);
    return normSlice(r);
}

fn natFromDec(al: Allocator, digits: []const u8) !Nat {
    var r: Nat = ZERO_NAT;
    var i: usize = 0;
    while (i < digits.len) {
        const take = @min(9, digits.len - i);
        var v: u32 = 0;
        var mul: u32 = 1;
        var k: usize = 0;
        while (k < take) : (k += 1) {
            v = v * 10 + @as(u32, digits[i + k] - '0');
            mul *= 10;
        }
        r = try mulSmallAdd(al, r, mul, v);
        i += take;
    }
    return r;
}

fn pow10Nat(al: Allocator, k: usize) !Nat {
    var r: Nat = ONE_NAT;
    var i: usize = 0;
    while (i < k) : (i += 1) {
        r = try mulSmallAdd(al, r, 10, 0);
    }
    return r;
}

fn natToDec(al: Allocator, a: Nat) ![]u8 {
    if (a.len == 0) return al.dupe(u8, "0");
    const tmp = try al.dupe(u32, a);
    var len = a.len;
    const buf = try al.alloc(u8, a.len * 10 + 20);
    var pos: usize = buf.len;
    while (len > 0) {
        var r: u64 = 0;
        var i = len;
        while (i > 0) {
            i -= 1;
            const cur = (r << 32) | @as(u64, tmp[i]);
            tmp[i] = @truncate(cur / 1000000000);
            r = cur % 1000000000;
        }
        while (len > 0 and tmp[len - 1] == 0) len -= 1;
        const last = len == 0;
        var chunk = r;
        var k: usize = 0;
        while (true) {
            pos -= 1;
            buf[pos] = @as(u8, @intCast(chunk % 10)) + '0';
            chunk /= 10;
            k += 1;
            if (last) {
                if (chunk == 0) break;
            } else if (k == 9) {
                break;
            }
        }
    }
    return buf[pos..];
}

const DivLens = struct { q_len: usize, r_len: usize };

// a, b normalized; b nonzero. Buffers: q, rem, un have len >= a.len+1; vn has len >= b.len.
fn divCore(q: []u32, rem: []u32, vn: []u32, un: []u32, a: Nat, b: Nat) DivLens {
    const m = a.len;
    const n = b.len;
    if (cmpNat(a, b) == .lt) {
        @memcpy(rem[0..m], a);
        return .{ .q_len = 0, .r_len = m };
    }
    if (n == 1) {
        const d: u64 = @as(u64, b[0]);
        var r: u64 = 0;
        var i = m;
        while (i > 0) {
            i -= 1;
            const cur = (r << 32) | @as(u64, a[i]);
            q[i] = @truncate(cur / d);
            r = cur % d;
        }
        rem[0] = @truncate(r);
        return .{ .q_len = trimLen(q[0..m]), .r_len = if (r == 0) 0 else 1 };
    }
    const s: u6 = @intCast(@clz(b[n - 1]));
    var i: usize = n - 1;
    while (i > 0) : (i -= 1) {
        vn[i] = @truncate((@as(u64, b[i]) << s) | (@as(u64, b[i - 1]) >> (32 - s)));
    }
    vn[0] = @truncate(@as(u64, b[0]) << s);

    un[m] = @truncate(@as(u64, a[m - 1]) >> (32 - s));
    i = m - 1;
    while (i > 0) : (i -= 1) {
        un[i] = @truncate((@as(u64, a[i]) << s) | (@as(u64, a[i - 1]) >> (32 - s)));
    }
    un[0] = @truncate(@as(u64, a[0]) << s);

    const B: u64 = @as(u64, 1) << 32;
    const vtop: u64 = @as(u64, vn[n - 1]);
    const vsec: u64 = @as(u64, vn[n - 2]);
    var j: usize = m - n + 1;
    while (j > 0) {
        j -= 1;
        const top: u64 = (@as(u64, un[j + n]) << 32) | @as(u64, un[j + n - 1]);
        var qhat: u64 = top / vtop;
        var rhat: u64 = top % vtop;
        while (qhat >= B or qhat * vsec > ((rhat << 32) | @as(u64, un[j + n - 2]))) {
            qhat -= 1;
            rhat += vtop;
            if (rhat >= B) break;
        }
        var k: i64 = 0;
        var t: i64 = 0;
        for (0..n) |ii| {
            const p: u64 = qhat * @as(u64, vn[ii]);
            t = @as(i64, un[ii + j]) - k - @as(i64, @intCast(p & 0xFFFFFFFF));
            un[ii + j] = @truncate(@as(u64, @bitCast(t)));
            k = @as(i64, @intCast(p >> 32)) - (t >> 32);
        }
        t = @as(i64, un[j + n]) - k;
        un[j + n] = @truncate(@as(u64, @bitCast(t)));
        q[j] = @truncate(qhat);
        if (t < 0) {
            q[j] = @truncate(qhat -% 1);
            var c: u64 = 0;
            for (0..n) |ii| {
                const s2: u64 = @as(u64, un[ii + j]) + @as(u64, vn[ii]) + c;
                un[ii + j] = @truncate(s2);
                c = s2 >> 32;
            }
            un[j + n] = @truncate(@as(u64, un[j + n]) + c);
        }
    }
    for (0..n - 1) |ii| {
        rem[ii] = @truncate((@as(u64, un[ii]) >> s) | (@as(u64, un[ii + 1]) << (32 - s)));
    }
    rem[n - 1] = @truncate(@as(u64, un[n - 1]) >> s);
    return .{ .q_len = trimLen(q[0 .. m - n + 1]), .r_len = trimLen(rem[0..n]) };
}

const QR = struct { q: Nat, r: Nat };

fn divRem(al: Allocator, a: Nat, b: Nat) !QR {
    const q = try al.alloc(u32, a.len + 1);
    const r = try al.alloc(u32, a.len + 1);
    const vn = try al.alloc(u32, b.len);
    const un = try al.alloc(u32, a.len + 1);
    const res = divCore(q, r, vn, un, a, b);
    return .{ .q = q[0..res.q_len], .r = r[0..res.r_len] };
}

fn gcdNat(al: Allocator, a: Nat, b: Nat) !Nat {
    if (a.len == 0) return al.dupe(u32, b);
    if (b.len == 0) return al.dupe(u32, a);
    const cap = @max(a.len, b.len) + 1;
    const b0 = try al.alloc(u32, cap);
    const b1 = try al.alloc(u32, cap);
    const b2 = try al.alloc(u32, cap);
    var bufs: [3][]u32 = .{ b0, b1, b2 };
    const q = try al.alloc(u32, cap);
    const vn = try al.alloc(u32, cap);
    const un = try al.alloc(u32, cap);
    var xi: usize = 0;
    var yi: usize = 1;
    var ri: usize = 2;
    @memcpy(bufs[0][0..a.len], a);
    @memcpy(bufs[1][0..b.len], b);
    var xl = a.len;
    var yl = b.len;
    while (yl > 0) {
        const res = divCore(q, bufs[ri], vn, un, bufs[xi][0..xl], bufs[yi][0..yl]);
        const old = xi;
        xi = yi;
        xl = yl;
        yi = ri;
        yl = res.r_len;
        ri = old;
    }
    return al.dupe(u32, bufs[xi][0..xl]);
}

fn ratNorm(al: Allocator, neg: bool, num: Nat, den: Nat) !Rat {
    const g = try gcdNat(al, num, den);
    if (isOne(g)) return .{ .num = mkInt(neg, num), .den = den };
    const nq = (try divRem(al, num, g)).q;
    const dq = (try divRem(al, den, g)).q;
    return .{ .num = mkInt(neg, nq), .den = dq };
}

fn ratFromLiteral(al: Allocator, text: []const u8) !Rat {
    const buf = try al.alloc(u8, text.len);
    var k: usize = 0;
    var frac: usize = 0;
    var dot = false;
    for (text) |c| {
        if (c == '.') {
            dot = true;
            continue;
        }
        buf[k] = c;
        k += 1;
        if (dot) frac += 1;
    }
    const num = try natFromDec(al, buf[0..k]);
    var den: Nat = ONE_NAT;
    var f: usize = 0;
    while (f < frac) : (f += 1) {
        den = try mulSmallAdd(al, den, 10, 0);
    }
    return ratNorm(al, false, num, den);
}

fn intAdd(al: Allocator, a: Int, b: Int) !Int {
    if (a.neg == b.neg) return mkInt(a.neg, try addNat(al, a.mag, b.mag));
    switch (cmpNat(a.mag, b.mag)) {
        .eq => return mkInt(false, ZERO_NAT),
        .gt => return mkInt(a.neg, try subNat(al, a.mag, b.mag)),
        .lt => return mkInt(b.neg, try subNat(al, b.mag, a.mag)),
    }
}

fn intMul(al: Allocator, a: Int, b: Int) !Int {
    return mkInt(a.neg != b.neg, try mulNat(al, a.mag, b.mag));
}

fn ratAdd(al: Allocator, a: Rat, b: Rat) !Rat {
    const g = try gcdNat(al, a.den, b.den);
    const d1 = (try divRem(al, a.den, g)).q;
    const d2 = (try divRem(al, b.den, g)).q;
    const p1 = try intMul(al, a.num, mkInt(false, d2));
    const p2 = try intMul(al, b.num, mkInt(false, d1));
    const t = try intAdd(al, p1, p2);
    if (t.mag.len == 0) return ZERO_RAT;
    const g2 = try gcdNat(al, t.mag, g);
    const num = (try divRem(al, t.mag, g2)).q;
    const gg = (try divRem(al, g, g2)).q;
    const den = try mulNat(al, try mulNat(al, gg, d1), d2);
    return .{ .num = mkInt(t.neg, num), .den = den };
}

fn ratSub(al: Allocator, a: Rat, b: Rat) !Rat {
    const nb = Rat{ .num = mkInt(!b.num.neg, b.num.mag), .den = b.den };
    return ratAdd(al, a, nb);
}

fn ratMul(al: Allocator, a: Rat, b: Rat) !Rat {
    if (a.num.mag.len == 0 or b.num.mag.len == 0) return ZERO_RAT;
    const g1 = try gcdNat(al, a.num.mag, b.den);
    const g2 = try gcdNat(al, b.num.mag, a.den);
    const an = (try divRem(al, a.num.mag, g1)).q;
    const bn = (try divRem(al, b.num.mag, g2)).q;
    const ad = (try divRem(al, a.den, g2)).q;
    const bd = (try divRem(al, b.den, g1)).q;
    return .{ .num = mkInt(a.num.neg != b.num.neg, try mulNat(al, an, bn)), .den = try mulNat(al, ad, bd) };
}

fn ratDiv(al: Allocator, a: Rat, b: Rat) !Rat {
    const recip = Rat{ .num = mkInt(b.num.neg, b.den), .den = b.num.mag };
    return ratMul(al, a, recip);
}

fn natPow(al: Allocator, base: Nat, n: u32) !Nat {
    var result: Nat = ONE_NAT;
    var b = base;
    var k = n;
    while (k > 0) {
        if (k & 1 == 1) result = try mulNat(al, result, b);
        k >>= 1;
        if (k > 0) b = try mulNat(al, b, b);
    }
    return result;
}

fn ratPow(al: Allocator, base: Rat, n: u32, neg_exp: bool) !Rat {
    const p = try natPow(al, base.num.mag, n);
    const q = try natPow(al, base.den, n);
    const s = base.num.neg and (n & 1 == 1);
    if (!neg_exp) return .{ .num = mkInt(s, p), .den = q };
    return .{ .num = mkInt(s, q), .den = p };
}

fn powOp(al: Allocator, base: Rat, ex: Rat) EvalErr!Rat {
    if (!isOne(ex.den)) return error.NonInt;
    const mag = ex.num.mag;
    if (mag.len > 1 or (mag.len == 1 and mag[0] > 1000)) return error.TooLarge;
    const n: u32 = if (mag.len == 0) 0 else mag[0];
    if (base.num.mag.len == 0) {
        if (ex.num.neg) return error.DivZero;
        return if (n == 0) intRat(false, ONE_NAT) else ZERO_RAT;
    }
    return ratPow(al, base, n, ex.num.neg);
}

fn ratFloor(al: Allocator, a: Rat) !Rat {
    if (isOne(a.den)) return a;
    const qr = try divRem(al, a.num.mag, a.den);
    if (!a.num.neg) return intRat(false, qr.q);
    if (qr.r.len == 0) return intRat(true, qr.q);
    return intRat(true, try addNat(al, qr.q, ONE_NAT));
}

fn ratCeil(al: Allocator, a: Rat) !Rat {
    if (isOne(a.den)) return a;
    const qr = try divRem(al, a.num.mag, a.den);
    if (a.num.neg) return intRat(true, qr.q);
    if (qr.r.len == 0) return intRat(false, qr.q);
    return intRat(false, try addNat(al, qr.q, ONE_NAT));
}

fn ratRound(al: Allocator, a: Rat) !Rat {
    if (isOne(a.den)) return a;
    const qr = try divRem(al, a.num.mag, a.den);
    const r2 = try addNat(al, qr.r, qr.r);
    var q = qr.q;
    if (cmpNat(r2, a.den) != .lt) q = try addNat(al, q, ONE_NAT);
    return intRat(a.num.neg, q);
}

fn applyFunc(al: Allocator, fk: FuncKind, a: Rat) !Rat {
    switch (fk) {
        .floor => return ratFloor(al, a),
        .ceil => return ratCeil(al, a),
        .round => return ratRound(al, a),
        .abs => return Rat{ .num = mkInt(false, a.num.mag), .den = a.den },
        .num => return Rat{ .num = a.num, .den = ONE_NAT },
        .den => return intRat(false, a.den),
    }
}

fn fmtRat(al: Allocator, a: Rat) ![]u8 {
    const sign: []const u8 = if (a.num.neg) "-" else "";
    const ns = try natToDec(al, a.num.mag);
    if (isOne(a.den)) return std.fmt.allocPrint(al, "{s}{s}", .{ sign, ns });
    const ds = try natToDec(al, a.den);
    return std.fmt.allocPrint(al, "{s}{s}/{s}", .{ sign, ns, ds });
}

fn fmtPlaces(al: Allocator, a: Rat, k: usize) ![]u8 {
    const scale = try pow10Nat(al, k);
    const m = try mulNat(al, a.num.mag, scale);
    const qr = try divRem(al, m, a.den);
    var q = qr.q;
    const r2 = try addNat(al, qr.r, qr.r);
    if (cmpNat(r2, a.den) != .lt) q = try addNat(al, q, ONE_NAT);
    const neg = a.num.neg and q.len > 0;
    const ds = try natToDec(al, q);
    const sign: []const u8 = if (neg) "-" else "";
    if (k == 0) return std.fmt.allocPrint(al, "{s}{s}", .{ sign, ds });
    const width = @max(ds.len, k + 1);
    const pd = try al.alloc(u8, width);
    @memset(pd[0 .. width - ds.len], '0');
    @memcpy(pd[width - ds.len ..], ds);
    const ip = pd[0 .. width - k];
    const fp = pd[width - k ..];
    return std.fmt.allocPrint(al, "{s}{s}.{s}", .{ sign, ip, fp });
}

// ---------- Tokenizer ----------

const TokKind = enum { number, name, op };
const Token = struct { kind: TokKind, text: []const u8, ch: u8 };
const MAX_TOK = 1024;

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') or c == '_';
}

fn isOpChar(c: u8) bool {
    return switch (c) {
        '+', '-', '*', '/', '^', '(', ')', '=', ':' => true,
        else => false,
    };
}

fn tokenize(line: []const u8, buf: []Token) error{Syntax}![]Token {
    var n: usize = 0;
    var i: usize = 0;
    while (i < line.len) {
        const c = line[i];
        if (c == ' ' or c == '\t' or c == '\r') {
            i += 1;
            continue;
        }
        if (n >= buf.len) return error.Syntax;
        if (isDigit(c)) {
            var j = i;
            while (j < line.len and isDigit(line[j])) j += 1;
            if (j + 1 < line.len and line[j] == '.' and isDigit(line[j + 1])) {
                j += 1;
                while (j < line.len and isDigit(line[j])) j += 1;
            }
            buf[n] = .{ .kind = .number, .text = line[i..j], .ch = 0 };
            n += 1;
            i = j;
        } else if (isAlpha(c)) {
            var j = i;
            while (j < line.len and (isAlpha(line[j]) or isDigit(line[j]))) j += 1;
            buf[n] = .{ .kind = .name, .text = line[i..j], .ch = 0 };
            n += 1;
            i = j;
        } else if (isOpChar(c)) {
            buf[n] = .{ .kind = .op, .text = line[i .. i + 1], .ch = c };
            n += 1;
            i += 1;
        } else {
            return error.Syntax;
        }
    }
    return buf[0..n];
}

// ---------- AST & parser ----------

const NodeKind = enum { lit, var_ref, neg, bin, func };

const Node = struct {
    kind: NodeKind,
    lit: Rat = ZERO_RAT,
    name: []const u8 = "",
    op: u8 = 0,
    fk: FuncKind = .floor,
    left: ?*Node = null,
    right: ?*Node = null,
};

fn newNode(al: Allocator, nd: Node) ParseErr!*Node {
    const p = try al.create(Node);
    p.* = nd;
    return p;
}

const Stmt = struct { expr: *Node, assign: ?[]const u8, places: ?usize };

const Parser = struct {
    toks: []const Token,
    pos: usize,
    al: Allocator,

    fn atOp(self: *Parser, c: u8) bool {
        return self.pos < self.toks.len and self.toks[self.pos].kind == .op and self.toks[self.pos].ch == c;
    }

    fn expectOp(self: *Parser, c: u8) ParseErr!void {
        if (!self.atOp(c)) return error.Syntax;
        self.pos += 1;
    }

    fn parseExpr(self: *Parser) ParseErr!*Node {
        var left = try self.parseTerm();
        while (self.atOp('+') or self.atOp('-')) {
            const op = self.toks[self.pos].ch;
            self.pos += 1;
            const right = try self.parseTerm();
            left = try newNode(self.al, .{ .kind = .bin, .op = op, .left = left, .right = right });
        }
        return left;
    }

    fn parseTerm(self: *Parser) ParseErr!*Node {
        var left = try self.parseFactor();
        while (self.atOp('*') or self.atOp('/')) {
            const op = self.toks[self.pos].ch;
            self.pos += 1;
            const right = try self.parseFactor();
            left = try newNode(self.al, .{ .kind = .bin, .op = op, .left = left, .right = right });
        }
        return left;
    }

    fn parseFactor(self: *Parser) ParseErr!*Node {
        if (self.atOp('-')) {
            self.pos += 1;
            const f = try self.parseFactor();
            return newNode(self.al, .{ .kind = .neg, .left = f });
        }
        return self.parsePower();
    }

    fn parsePower(self: *Parser) ParseErr!*Node {
        const a = try self.parseAtom();
        if (self.atOp('^')) {
            self.pos += 1;
            const f = try self.parseFactor();
            return newNode(self.al, .{ .kind = .bin, .op = '^', .left = a, .right = f });
        }
        return a;
    }

    fn parseAtom(self: *Parser) ParseErr!*Node {
        if (self.pos >= self.toks.len) return error.Syntax;
        const t = self.toks[self.pos];
        switch (t.kind) {
            .number => {
                self.pos += 1;
                const v = try ratFromLiteral(self.al, t.text);
                return newNode(self.al, .{ .kind = .lit, .lit = v });
            },
            .name => {
                if (funcKind(t.text)) |fk| {
                    self.pos += 1;
                    try self.expectOp('(');
                    const e = try self.parseExpr();
                    try self.expectOp(')');
                    return newNode(self.al, .{ .kind = .func, .fk = fk, .left = e });
                }
                self.pos += 1;
                return newNode(self.al, .{ .kind = .var_ref, .name = t.text });
            },
            .op => {
                if (t.ch != '(') return error.Syntax;
                self.pos += 1;
                const e = try self.parseExpr();
                try self.expectOp(')');
                return e;
            },
        }
    }

    fn parseStatement(self: *Parser) ParseErr!Stmt {
        var assign: ?[]const u8 = null;
        if (self.toks.len >= 2 and self.toks[0].kind == .name and self.toks[1].kind == .op and
            self.toks[1].ch == '=' and funcKind(self.toks[0].text) == null)
        {
            assign = self.toks[0].text;
            self.pos = 2;
        }
        const e = try self.parseExpr();
        var places: ?usize = null;
        if (assign == null and self.atOp(':')) {
            self.pos += 1;
            if (self.pos >= self.toks.len) return error.Syntax;
            const t = self.toks[self.pos];
            if (t.kind != .number) return error.Syntax;
            if (std.mem.indexOfScalar(u8, t.text, '.') != null) return error.Syntax;
            var v: usize = 0;
            for (t.text) |d| {
                v = @min(v * 10 + @as(usize, d - '0'), 1000);
            }
            if (v > 100) return error.Syntax;
            places = v;
            self.pos += 1;
        }
        if (self.pos != self.toks.len) return error.Syntax;
        return .{ .expr = e, .assign = assign, .places = places };
    }
};

// ---------- Evaluation ----------

var undef_name: []const u8 = "";
var var_names: [4096][]const u8 = undefined;
var var_vals: [4096]Rat = undefined;
var var_count: usize = 0;
var persist: std.heap.ArenaAllocator = undefined;

fn eval(al: Allocator, n: *const Node) EvalErr!Rat {
    switch (n.kind) {
        .lit => return n.lit,
        .var_ref => {
            var i: usize = 0;
            while (i < var_count) : (i += 1) {
                if (std.mem.eql(u8, var_names[i], n.name)) return var_vals[i];
            }
            undef_name = n.name;
            return error.Undefined;
        },
        .neg => {
            const v = try eval(al, n.left.?);
            return Rat{ .num = mkInt(!v.num.neg, v.num.mag), .den = v.den };
        },
        .bin => {
            const a = try eval(al, n.left.?);
            const b = try eval(al, n.right.?);
            switch (n.op) {
                '+' => return ratAdd(al, a, b),
                '-' => return ratSub(al, a, b),
                '*' => return ratMul(al, a, b),
                '/' => {
                    if (b.num.mag.len == 0) return error.DivZero;
                    return ratDiv(al, a, b);
                },
                else => return powOp(al, a, b),
            }
        },
        .func => {
            const v = try eval(al, n.left.?);
            return applyFunc(al, n.fk, v);
        },
    }
}

fn storeVar(name: []const u8, v: Rat) !void {
    const pa = persist.allocator();
    var idx: usize = var_count;
    var i: usize = 0;
    while (i < var_count) : (i += 1) {
        if (std.mem.eql(u8, var_names[i], name)) {
            idx = i;
            break;
        }
    }
    if (idx == var_count) {
        var_names[idx] = try pa.dupe(u8, name);
        var_count += 1;
    }
    const nm = try pa.dupe(u32, v.num.mag);
    const dn = try pa.dupe(u32, v.den);
    var_vals[idx] = Rat{ .num = mkInt(v.num.neg, nm), .den = dn };
}

// ---------- Output ----------

var obuf: [65536]u8 = undefined;
var olen: usize = 0;

fn writeAll(s: []const u8) void {
    var off: usize = 0;
    while (off < s.len) {
        const r = std.os.linux.write(1, s[off..].ptr, s.len - off);
        const sr: isize = @bitCast(r);
        if (sr <= 0) return;
        off += @intCast(sr);
    }
}

fn flushOut() void {
    writeAll(obuf[0..olen]);
    olen = 0;
}

fn emit(s: []const u8) void {
    if (olen + s.len > obuf.len) flushOut();
    if (s.len > obuf.len) {
        writeAll(s);
        return;
    }
    @memcpy(obuf[olen .. olen + s.len], s);
    olen += s.len;
}

// ---------- Line processing ----------

fn runLine(al: Allocator, line: []const u8, toks: []const Token) !void {
    var p = Parser{ .toks = toks, .pos = 0, .al = al };
    const st = p.parseStatement() catch {
        emit("ERROR syntax\n");
        return;
    };
    const v = eval(al, st.expr) catch |e| {
        switch (e) {
            error.Undefined => {
                emit("ERROR undefined variable ");
                emit(undef_name);
                emit("\n");
            },
            error.DivZero => emit("ERROR division by zero\n"),
            error.NonInt => emit("ERROR non-integer exponent\n"),
            error.TooLarge => emit("ERROR exponent too large\n"),
            error.OutOfMemory => return error.OutOfMemory,
        }
        return;
    };
    _ = line;
    if (st.assign) |name| {
        try storeVar(name, v);
    }
    if (st.places) |k| {
        const s = try fmtPlaces(al, v, k);
        emit(s);
        emit("\n");
    } else {
        const s = try fmtRat(al, v);
        emit(s);
        emit("\n");
    }
}

fn processLine(raw: []const u8) void {
    var line = raw;
    if (line.len > 0 and line[line.len - 1] == '\r') line = line[0 .. line.len - 1];
    var arena = std.heap.ArenaAllocator.init(std.heap.page_allocator);
    defer arena.deinit();
    const al = arena.allocator();
    var tok_buf: [MAX_TOK]Token = undefined;
    const toks = tokenize(line, &tok_buf) catch {
        emit("ERROR syntax\n");
        return;
    };
    if (toks.len == 0) return;
    runLine(al, line, toks) catch {};
}

pub fn main() void {
    persist = std.heap.ArenaAllocator.init(std.heap.page_allocator);
    const input_buf = std.heap.page_allocator.alloc(u8, 1 << 23) catch return;
    var total: usize = 0;
    while (total < input_buf.len) {
        const r = std.os.linux.read(0, input_buf[total..].ptr, input_buf.len - total);
        const sr: isize = @bitCast(r);
        if (sr <= 0) break;
        total += @intCast(sr);
    }
    var start: usize = 0;
    var i: usize = 0;
    while (i < total) : (i += 1) {
        if (input_buf[i] == '\n') {
            processLine(input_buf[start..i]);
            start = i + 1;
        }
    }
    if (start < total) processLine(input_buf[start..total]);
    flushOut();
}
```