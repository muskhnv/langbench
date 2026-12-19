The program implements its own bignum arithmetic rather than using `std.math.big`. I/O goes through raw Linux `read`/`write` syscalls. Both choices avoid standard-library APIs that change between Zig versions. The program has not been compiled or run here. The main risk is the toolchain: it assumes a Linux target and that `pub fn main() void`, `std.heap.ArenaAllocator` and `std.os.linux.read`/`write` still have these signatures in Zig 0.17.1.

- **Numbers:** magnitudes are arrays of 32-bit limbs, least significant first. A value is a sign plus numerator and denominator, always in lowest terms.
- **Arithmetic:**
  - Multiplication is schoolbook.
  - Division uses the standard long-division algorithm (Knuth's Algorithm D).
  - GCD uses Lehmer's method on the top 60 bits, which keeps the cost quadratic in the number of digits.
- **Lines:** each line is tokenized and parsed by recursive descent into a syntax tree. The tree is then evaluated depth-first, left to right, so the first error is the one reported.
- **Variables:** stored in a hash table and copied into long-lived memory. Each line's temporary memory is freed after the line.

```zig
const std = @import("std");
const linux = std.os.linux;

var ga: std.mem.Allocator = undefined;
var pa: std.mem.Allocator = undefined;

fn alloc(n: usize) []u32 {
    return ga.alloc(u32, n) catch @panic("oom");
}
const EMPTY = [_]u32{};
const ONE_A = [_]u32{1};
const TEN_A = [_]u32{10};
const Mag = []const u32;
const one: Mag = &ONE_A;

const Rat = struct { neg: bool, n: Mag, d: Mag };
const ZERO = Rat{ .neg = false, .n = &EMPTY, .d = &ONE_A };
const RONE = Rat{ .neg = false, .n = &ONE_A, .d = &ONE_A };

fn normalize(x: []u32) []u32 {
    var n = x.len;
    while (n > 0 and x[n - 1] == 0) n -= 1;
    return x[0..n];
}
fn isOne(m: Mag) bool {
    return m.len == 1 and m[0] == 1;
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
fn addMag(a0: Mag, b0: Mag) Mag {
    var a = a0;
    var b = b0;
    if (a.len < b.len) {
        const t = a;
        a = b;
        b = t;
    }
    const r = alloc(a.len + 1);
    var carry: u64 = 0;
    for (0..a.len) |i| {
        var s: u64 = @as(u64, a[i]) + carry;
        if (i < b.len) s += b[i];
        r[i] = @truncate(s);
        carry = s >> 32;
    }
    r[a.len] = @truncate(carry);
    return normalize(r);
}
fn subMag(a: Mag, b: Mag) Mag {
    const r = alloc(a.len);
    var borrow: u64 = 0;
    for (0..a.len) |i| {
        const bi: u64 = if (i < b.len) b[i] else 0;
        const s: u64 = (@as(u64, a[i]) | (@as(u64, 1) << 32)) - bi - borrow;
        r[i] = @truncate(s);
        borrow = if ((s >> 32) == 0) 1 else 0;
    }
    return normalize(r);
}
fn mulMag(a: Mag, b: Mag) Mag {
    if (a.len == 0 or b.len == 0) return &EMPTY;
    const r = alloc(a.len + b.len);
    @memset(r, 0);
    for (a, 0..) |ai, i| {
        if (ai == 0) continue;
        var carry: u64 = 0;
        const x: u64 = ai;
        for (b, 0..) |bj, j| {
            const t = x * bj + r[i + j] + carry;
            r[i + j] = @truncate(t);
            carry = t >> 32;
        }
        r[i + b.len] = @truncate(carry);
    }
    return normalize(r);
}
fn divSmall(a: Mag, d: u32, q: []u32) u32 {
    var rem: u64 = 0;
    var i = a.len;
    while (i > 0) {
        i -= 1;
        const cur = (rem << 32) | a[i];
        q[i] = @truncate(cur / d);
        rem = cur % d;
    }
    return @truncate(rem);
}
const QR = struct { q: Mag, r: Mag };
fn divmod(u: Mag, v: Mag) QR {
    if (cmpMag(u, v) < 0) return .{ .q = &EMPTY, .r = u };
    if (v.len == 1) {
        const q = alloc(u.len);
        const rem = divSmall(u, v[0], q);
        const r = alloc(1);
        r[0] = rem;
        return .{ .q = normalize(q), .r = normalize(r) };
    }
    const n = v.len;
    const m = u.len;
    const s: u5 = @intCast(@clz(v[n - 1]));
    const rs: u5 = if (s == 0) 0 else @intCast(32 - @as(u32, s));
    const vn = alloc(n);
    const un = alloc(m + 1);
    if (s == 0) {
        @memcpy(vn, v);
        @memcpy(un[0..m], u);
        un[m] = 0;
    } else {
        var i: usize = n - 1;
        while (i > 0) : (i -= 1) vn[i] = (v[i] << s) | (v[i - 1] >> rs);
        vn[0] = v[0] << s;
        un[m] = u[m - 1] >> rs;
        i = m - 1;
        while (i > 0) : (i -= 1) un[i] = (u[i] << s) | (u[i - 1] >> rs);
        un[0] = u[0] << s;
    }
    const q = alloc(m - n + 1);
    const b: u64 = @as(u64, 1) << 32;
    var jj: usize = m - n + 1;
    while (jj > 0) {
        jj -= 1;
        const j = jj;
        const num = (@as(u64, un[j + n]) << 32) | un[j + n - 1];
        var qhat: u64 = num / vn[n - 1];
        var rhat: u64 = num - qhat * vn[n - 1];
        while (qhat >= b or qhat * vn[n - 2] > ((rhat << 32) | un[j + n - 2])) {
            qhat -= 1;
            rhat += vn[n - 1];
            if (rhat >= b) break;
        }
        var k: i64 = 0;
        var t: i64 = 0;
        for (0..n) |i| {
            const p: u64 = qhat * vn[i];
            t = @as(i64, un[i + j]) - k - @as(i64, @intCast(p & 0xFFFFFFFF));
            un[i + j] = @truncate(@as(u64, @bitCast(t)));
            k = @as(i64, @intCast(p >> 32)) - (t >> 32);
        }
        t = @as(i64, un[j + n]) - k;
        un[j + n] = @truncate(@as(u64, @bitCast(t)));
        if (t < 0) {
            qhat -= 1;
            var c: u64 = 0;
            for (0..n) |i| {
                const tt: u64 = @as(u64, un[i + j]) + vn[i] + c;
                un[i + j] = @truncate(tt);
                c = tt >> 32;
            }
            un[j + n] = un[j + n] +% @as(u32, @truncate(c));
        }
        q[j] = @truncate(qhat);
    }
    const r = alloc(n);
    if (s == 0) {
        @memcpy(r, un[0..n]);
    } else {
        for (0..n) |i| r[i] = (un[i] >> s) | (un[i + 1] << rs);
    }
    return .{ .q = normalize(q), .r = normalize(r) };
}

fn toU64(a: Mag) u64 {
    var r: u64 = 0;
    if (a.len > 0) r = a[0];
    if (a.len > 1) r |= @as(u64, a[1]) << 32;
    return r;
}
fn fromU64(x: u64) Mag {
    const r = alloc(2);
    r[0] = @truncate(x);
    r[1] = @truncate(x >> 32);
    return normalize(r);
}
fn extract(a: Mag, sh: usize) u64 {
    const li = sh / 32;
    const off: u7 = @intCast(sh % 32);
    var v: u128 = 0;
    var k: usize = 0;
    while (k < 3) : (k += 1) {
        const idx = li + k;
        if (idx < a.len) v |= @as(u128, a[idx]) << @intCast(32 * k);
    }
    return @truncate((v >> off) & ((@as(u128, 1) << 60) - 1));
}
fn lin(out: []u32, a: Mag, b: Mag, X: i64, Y: i64) Mag {
    var acc: i128 = 0;
    for (0..a.len) |i| {
        acc += @as(i128, X) * @as(i128, a[i]);
        if (i < b.len) acc += @as(i128, Y) * @as(i128, b[i]);
        out[i] = @truncate(@as(u128, @bitCast(acc)));
        acc >>= 32;
    }
    return normalize(out[0..a.len]);
}
fn gcdMag(x: Mag, y: Mag) Mag {
    var a = x;
    var b = y;
    if (cmpMag(a, b) < 0) {
        const t = a;
        a = b;
        b = t;
    }
    if (b.len == 0) return a;
    const cap = a.len + 1;
    var p0 = alloc(cap);
    var p1 = alloc(cap);
    var q0 = alloc(cap);
    var q1 = alloc(cap);
    while (true) {
        if (b.len == 0) return a;
        if (a.len <= 2) {
            var ua: u64 = toU64(a);
            var ub: u64 = toU64(b);
            while (ub != 0) {
                const t = ua % ub;
                ua = ub;
                ub = t;
            }
            return fromU64(ua);
        }
        const nbits: usize = a.len * 32 - @as(usize, @clz(a[a.len - 1]));
        const sh = nbits - 60;
        var ah: i64 = @intCast(extract(a, sh));
        var bh: i64 = @intCast(extract(b, sh));
        var A1: i64 = 1;
        var B1: i64 = 0;
        var C1: i64 = 0;
        var D1: i64 = 1;
        while (true) {
            const den1 = bh + C1;
            const den2 = bh + D1;
            if (den1 <= 0 or den2 <= 0) break;
            const n1 = ah + A1;
            const n2 = ah + B1;
            if (n1 < 0 or n2 < 0) break;
            const qa = @divFloor(n1, den1);
            const qb = @divFloor(n2, den2);
            if (qa != qb) break;
            const t1 = A1 - qa * C1;
            A1 = C1;
            C1 = t1;
            const t2 = B1 - qa * D1;
            B1 = D1;
            D1 = t2;
            const t3 = ah - qa * bh;
            ah = bh;
            bh = t3;
        }
        if (B1 == 0) {
            const r = divmod(a, b).r;
            @memcpy(q0[0..b.len], b);
            @memcpy(q1[0..r.len], r);
            a = q0[0..b.len];
            b = q1[0..r.len];
        } else {
            const t = lin(q0, a, b, A1, B1);
            const u = lin(q1, a, b, C1, D1);
            a = t;
            b = u;
        }
        const s0 = p0;
        p0 = q0;
        q0 = s0;
        const s1 = p1;
        p1 = q1;
        q1 = s1;
    }
}

fn mk(neg: bool, n: Mag, d: Mag) Rat {
    if (n.len == 0) return ZERO;
    if (isOne(d)) return .{ .neg = neg, .n = n, .d = d };
    const g = gcdMag(n, d);
    if (isOne(g)) return .{ .neg = neg, .n = n, .d = d };
    return .{ .neg = neg, .n = divmod(n, g).q, .d = divmod(d, g).q };
}
fn intR(neg: bool, m: Mag) Rat {
    return .{ .neg = neg and m.len != 0, .n = m, .d = one };
}
fn addR(x: Rat, y: Rat, sub: bool) Rat {
    const yneg = if (sub) !y.neg else y.neg;
    const n1 = if (isOne(y.d)) x.n else mulMag(x.n, y.d);
    const n2 = if (isOne(x.d)) y.n else mulMag(y.n, x.d);
    const d = if (isOne(x.d)) y.d else if (isOne(y.d)) x.d else mulMag(x.d, y.d);
    var n: Mag = undefined;
    var neg: bool = undefined;
    if (x.neg == yneg) {
        n = addMag(n1, n2);
        neg = x.neg;
    } else {
        if (cmpMag(n1, n2) >= 0) {
            n = subMag(n1, n2);
            neg = x.neg;
        } else {
            n = subMag(n2, n1);
            neg = yneg;
        }
    }
    return mk(neg, n, d);
}
fn powMag(base: Mag, k0: u32) Mag {
    var r: Mag = one;
    var b = base;
    var k = k0;
    while (true) {
        if ((k & 1) == 1) r = mulMag(r, b);
        k >>= 1;
        if (k == 0) break;
        b = mulMag(b, b);
    }
    return r;
}
const EvalErr = error{ Undef, DivZero, NonInt, TooLarge };
var undef_name: []const u8 = "";

fn powR(b: Rat, e: Rat) EvalErr!Rat {
    if (!isOne(e.d)) return error.NonInt;
    if (e.n.len > 1 or (e.n.len == 1 and e.n[0] > 1000)) return error.TooLarge;
    const k: u32 = if (e.n.len == 0) 0 else e.n[0];
    if (k == 0) return RONE;
    if (e.neg and b.n.len == 0) return error.DivZero;
    if (b.n.len == 0) return ZERO;
    const pn = powMag(b.n, k);
    const pd = powMag(b.d, k);
    const neg = b.neg and (k & 1) == 1;
    if (e.neg) return .{ .neg = neg, .n = pd, .d = pn };
    return .{ .neg = neg, .n = pn, .d = pd };
}
fn applyFunc(f: u8, x: Rat) Rat {
    switch (f) {
        0 => {
            if (isOne(x.d)) return x;
            const q = divmod(x.n, x.d).q;
            return if (!x.neg) intR(false, q) else intR(true, addMag(q, one));
        },
        1 => {
            if (isOne(x.d)) return x;
            const q = divmod(x.n, x.d).q;
            return if (!x.neg) intR(false, addMag(q, one)) else intR(true, q);
        },
        2 => {
            if (isOne(x.d)) return x;
            const m = divmod(addMag(addMag(x.n, x.n), x.d), addMag(x.d, x.d)).q;
            return intR(x.neg, m);
        },
        3 => return .{ .neg = false, .n = x.n, .d = x.d },
        4 => return intR(x.neg, x.n),
        else => return intR(false, x.d),
    }
}

// ---------- output ----------
var obuf: [1 << 16]u8 = undefined;
var olen: usize = 0;
fn flush() void {
    var off: usize = 0;
    while (off < olen) {
        const rc = linux.write(1, obuf[off..].ptr, olen - off);
        const sr: isize = @bitCast(rc);
        if (sr <= 0) break;
        off += rc;
    }
    olen = 0;
}
fn outS(s: []const u8) void {
    var rest = s;
    while (rest.len > 0) {
        if (olen == obuf.len) flush();
        const k = @min(rest.len, obuf.len - olen);
        @memcpy(obuf[olen .. olen + k], rest[0..k]);
        olen += k;
        rest = rest[k..];
    }
}
fn magToStr(m: Mag) []const u8 {
    if (m.len == 0) return "0";
    const tmp = alloc(m.len);
    @memcpy(tmp, m);
    var cur: []u32 = tmp;
    const chunks = alloc(m.len * 2 + 1);
    var nc: usize = 0;
    while (cur.len > 0) {
        chunks[nc] = divSmall(cur, 1000000000, cur);
        nc += 1;
        cur = normalize(cur);
    }
    const s = ga.alloc(u8, nc * 9 + 1) catch @panic("oom");
    var pos: usize = 0;
    var top = chunks[nc - 1];
    var tb: [12]u8 = undefined;
    var tl: usize = 0;
    while (top > 0) {
        tb[tl] = '0' + @as(u8, @intCast(top % 10));
        top /= 10;
        tl += 1;
    }
    while (tl > 0) {
        tl -= 1;
        s[pos] = tb[tl];
        pos += 1;
    }
    var ci = nc - 1;
    while (ci > 0) {
        ci -= 1;
        var c = chunks[ci];
        var k: usize = 9;
        while (k > 0) {
            k -= 1;
            s[pos + k] = '0' + @as(u8, @intCast(c % 10));
            c /= 10;
        }
        pos += 9;
    }
    return s[0..pos];
}
fn writeRat(v: Rat) void {
    if (v.neg) outS("-");
    outS(magToStr(v.n));
    if (!isOne(v.d)) {
        outS("/");
        outS(magToStr(v.d));
    }
}
fn fmtPlaces(v: Rat, K: u32) void {
    const p10 = powMag(&TEN_A, K);
    const num2 = addMag(mulMag(addMag(v.n, v.n), p10), v.d);
    const den2 = addMag(v.d, v.d);
    const m = divmod(num2, den2).q;
    const s = magToStr(m);
    if (m.len != 0 and v.neg) outS("-");
    if (K == 0) {
        outS(s);
        return;
    }
    if (s.len <= K) {
        outS("0.");
        var z = K - s.len;
        while (z > 0) : (z -= 1) outS("0");
        outS(s);
    } else {
        outS(s[0 .. s.len - K]);
        outS(".");
        outS(s[s.len - K ..]);
    }
}

// ---------- variables ----------
const Var = struct { used: bool, name: []const u8, val: Rat };
const VCAP: usize = 8192;
var vars: []Var = undefined;
fn hashName(s: []const u8) usize {
    var h: u64 = 1469598103934665603;
    for (s) |c| {
        h ^= c;
        h *%= 1099511628211;
    }
    return @truncate(h);
}
fn findSlot(name: []const u8) usize {
    var i = hashName(name) & (VCAP - 1);
    while (vars[i].used and !std.mem.eql(u8, vars[i].name, name)) i = (i + 1) & (VCAP - 1);
    return i;
}

// ---------- tokens / parser ----------
const TK = enum { num, name, op };
const Tok = struct { kind: TK, s: []const u8 = "", c: u8 = 0, dot: bool = false };
fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}
fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') or c == '_';
}
fn tokenize(line: []const u8, toks: []Tok) ?usize {
    var i: usize = 0;
    var n: usize = 0;
    while (i < line.len) {
        const c = line[i];
        if (c == ' ' or c == '\t') {
            i += 1;
            continue;
        }
        if (isDigit(c)) {
            const st = i;
            while (i < line.len and isDigit(line[i])) i += 1;
            var dot = false;
            if (i + 1 < line.len and line[i] == '.' and isDigit(line[i + 1])) {
                dot = true;
                i += 1;
                while (i < line.len and isDigit(line[i])) i += 1;
            }
            toks[n] = .{ .kind = .num, .s = line[st..i], .dot = dot };
            n += 1;
        } else if (isAlpha(c)) {
            const st = i;
            while (i < line.len and (isAlpha(line[i]) or isDigit(line[i]))) i += 1;
            toks[n] = .{ .kind = .name, .s = line[st..i] };
            n += 1;
        } else if (std.mem.indexOfScalar(u8, "+-*/^()=:", c) != null) {
            toks[n] = .{ .kind = .op, .c = c };
            n += 1;
            i += 1;
        } else return null;
    }
    return n;
}
const FNAMES = [_][]const u8{ "floor", "ceil", "round", "abs", "num", "den" };
fn funcId(s: []const u8) ?u8 {
    for (FNAMES, 0..) |f, i| {
        if (std.mem.eql(u8, f, s)) return @intCast(i);
    }
    return null;
}
fn mulAddSmall(buf: []u32, m: u32, d: u32) void {
    var carry: u64 = d;
    for (buf) |*x| {
        const t = @as(u64, x.*) * m + carry;
        x.* = @truncate(t);
        carry = t >> 32;
    }
}
fn parseNumber(s: []const u8) Rat {
    const L = s.len / 9 + 2;
    const nb = alloc(L);
    @memset(nb, 0);
    const db = alloc(L);
    @memset(db, 0);
    db[0] = 1;
    var after = false;
    for (s) |c| {
        if (c == '.') {
            after = true;
            continue;
        }
        if (after) mulAddSmall(db, 10, 0);
        mulAddSmall(nb, 10, c - '0');
    }
    return mk(false, normalize(nb), normalize(db));
}

const NK = enum { num, vr, neg, add, sub, mul, div, pow, func };
const Node = struct { kind: NK, val: Rat = ZERO, name: []const u8 = "", l: ?*Node = null, r: ?*Node = null, f: u8 = 0 };
fn newNode(n: Node) *Node {
    const p = ga.create(Node) catch @panic("oom");
    p.* = n;
    return p;
}
const SynErr = error{Syntax};
const Parser = struct {
    toks: []const Tok,
    pos: usize = 0,
    fn isOp(self: *Parser, c: u8) bool {
        return self.pos < self.toks.len and self.toks[self.pos].kind == .op and self.toks[self.pos].c == c;
    }
    fn expr(self: *Parser) SynErr!*Node {
        var l = try self.term();
        while (self.isOp('+') or self.isOp('-')) {
            const c = self.toks[self.pos].c;
            self.pos += 1;
            const r = try self.term();
            l = newNode(.{ .kind = if (c == '+') .add else .sub, .l = l, .r = r });
        }
        return l;
    }
    fn term(self: *Parser) SynErr!*Node {
        var l = try self.factor();
        while (self.isOp('*') or self.isOp('/')) {
            const c = self.toks[self.pos].c;
            self.pos += 1;
            const r = try self.factor();
            l = newNode(.{ .kind = if (c == '*') .mul else .div, .l = l, .r = r });
        }
        return l;
    }
    fn factor(self: *Parser) SynErr!*Node {
        if (self.isOp('-')) {
            self.pos += 1;
            const c = try self.factor();
            return newNode(.{ .kind = .neg, .l = c });
        }
        return self.power();
    }
    fn power(self: *Parser) SynErr!*Node {
        const a = try self.atom();
        if (self.isOp('^')) {
            self.pos += 1;
            const e = try self.factor();
            return newNode(.{ .kind = .pow, .l = a, .r = e });
        }
        return a;
    }
    fn atom(self: *Parser) SynErr!*Node {
        if (self.pos >= self.toks.len) return error.Syntax;
        const t = self.toks[self.pos];
        switch (t.kind) {
            .num => {
                self.pos += 1;
                return newNode(.{ .kind = .num, .val = parseNumber(t.s) });
            },
            .name => {
                if (funcId(t.s)) |fid| {
                    self.pos += 1;
                    if (!self.isOp('(')) return error.Syntax;
                    self.pos += 1;
                    const e = try self.expr();
                    if (!self.isOp(')')) return error.Syntax;
                    self.pos += 1;
                    return newNode(.{ .kind = .func, .l = e, .f = fid });
                }
                self.pos += 1;
                return newNode(.{ .kind = .vr, .name = t.s });
            },
            .op => {
                if (t.c != '(') return error.Syntax;
                self.pos += 1;
                const e = try self.expr();
                if (!self.isOp(')')) return error.Syntax;
                self.pos += 1;
                return e;
            },
        }
    }
};

fn eval(nd: *const Node) EvalErr!Rat {
    switch (nd.kind) {
        .num => return nd.val,
        .vr => {
            const i = findSlot(nd.name);
            if (!vars[i].used) {
                undef_name = nd.name;
                return error.Undef;
            }
            return vars[i].val;
        },
        .neg => {
            const v = try eval(nd.l.?);
            if (v.n.len == 0) return v;
            return .{ .neg = !v.neg, .n = v.n, .d = v.d };
        },
        .func => {
            const v = try eval(nd.l.?);
            return applyFunc(nd.f, v);
        },
        else => {
            const a = try eval(nd.l.?);
            const b = try eval(nd.r.?);
            switch (nd.kind) {
                .add => return addR(a, b, false),
                .sub => return addR(a, b, true),
                .mul => return mk(a.neg != b.neg, mulMag(a.n, b.n), mulMag(a.d, b.d)),
                .div => {
                    if (b.n.len == 0) return error.DivZero;
                    return mk(a.neg != b.neg, mulMag(a.n, b.d), mulMag(a.d, b.n));
                },
                else => return powR(a, b),
            }
        },
    }
}

fn placesVal(s: []const u8) ?u32 {
    var i: usize = 0;
    while (i < s.len and s[i] == '0') i += 1;
    const r = s[i..];
    if (r.len > 3) return null;
    var v: u32 = 0;
    for (r) |c| v = v * 10 + (c - '0');
    if (v > 100) return null;
    return v;
}

fn processLine(line: []const u8) void {
    const toks = ga.alloc(Tok, line.len + 1) catch @panic("oom");
    const nt = tokenize(line, toks) orelse {
        outS("ERROR syntax\n");
        return;
    };
    if (nt == 0) return;
    const ts = toks[0..nt];
    var p = Parser{ .toks = ts };
    var assign: ?[]const u8 = null;
    var places: ?u32 = null;
    if (nt >= 2 and ts[0].kind == .name and funcId(ts[0].s) == null and ts[1].kind == .op and ts[1].c == '=') {
        assign = ts[0].s;
        p.pos = 2;
    }
    const root = p.expr() catch {
        outS("ERROR syntax\n");
        return;
    };
    if (assign == null and p.isOp(':')) {
        p.pos += 1;
        if (p.pos >= nt or ts[p.pos].kind != .num or ts[p.pos].dot) {
            outS("ERROR syntax\n");
            return;
        }
        const pv = placesVal(ts[p.pos].s) orelse {
            outS("ERROR syntax\n");
            return;
        };
        places = pv;
        p.pos += 1;
    }
    if (p.pos != nt) {
        outS("ERROR syntax\n");
        return;
    }
    const v = eval(root) catch |e| {
        switch (e) {
            error.Undef => {
                outS("ERROR undefined variable ");
                outS(undef_name);
                outS("\n");
            },
            error.DivZero => outS("ERROR division by zero\n"),
            error.NonInt => outS("ERROR non-integer exponent\n"),
            error.TooLarge => outS("ERROR exponent too large\n"),
        }
        return;
    };
    if (assign) |name| {
        const i = findSlot(name);
        if (!vars[i].used) {
            vars[i].used = true;
            vars[i].name = pa.dupe(u8, name) catch @panic("oom");
        }
        vars[i].val = .{
            .neg = v.neg,
            .n = pa.dupe(u32, v.n) catch @panic("oom"),
            .d = pa.dupe(u32, v.d) catch @panic("oom"),
        };
    }
    if (places) |k| fmtPlaces(v, k) else writeRat(v);
    outS("\n");
}

fn readAll(page: std.mem.Allocator) []u8 {
    var cap: usize = 1 << 22;
    var buf = page.alloc(u8, cap) catch @panic("oom");
    var len: usize = 0;
    while (true) {
        if (len == cap) {
            const nb = page.alloc(u8, cap * 2) catch @panic("oom");
            @memcpy(nb[0..len], buf[0..len]);
            page.free(buf);
            buf = nb;
            cap *= 2;
        }
        const rc = linux.read(0, buf.ptr + len, cap - len);
        const sr: isize = @bitCast(rc);
        if (sr <= 0) break;
        len += rc;
    }
    return buf[0..len];
}

pub fn main() void {
    const page = std.heap.page_allocator;
    var arena = std.heap.ArenaAllocator.init(page);
    var parena = std.heap.ArenaAllocator.init(page);
    pa = parena.allocator();
    ga = arena.allocator();
    vars = page.alloc(Var, VCAP) catch @panic("oom");
    for (vars) |*v| v.used = false;
    const input = readAll(page);
    var start: usize = 0;
    while (start < input.len) {
        var end = start;
        while (end < input.len and input[end] != '\n') end += 1;
        const line = input[start..end];
        processLine(line);
        _ = arena.reset(.retain_capacity);
        start = end + 1;
    }
    flush();
}
```