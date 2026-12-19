```zig
const std = @import("std");

const B128: u128 = @as(u128, 1) << 64;
const MASK64: u128 = 0xFFFF_FFFF_FFFF_FFFF;
const CHUNK: usize = 1 << 20;
const MAXT: usize = 2048;
const MAXN: usize = 4096;
const MAXV: usize = 4096;
const P19: u64 = 10000000000000000000;

const ONE: []const u64 = &[_]u64{1};

// ---------- arena (reset per line) ----------
var chunks: [4096][]u64 = undefined;
var nchunks: usize = 0;
var cur_chunk: usize = 0;
var cur_off: usize = 0;

fn resetArena() void {
    cur_chunk = 0;
    cur_off = 0;
}

fn allocLimbs(n: usize) []u64 {
    while (true) {
        if (cur_chunk < nchunks) {
            const c = chunks[cur_chunk];
            if (cur_off + n <= c.len) {
                const s = c[cur_off .. cur_off + n];
                cur_off += n;
                return s;
            }
            cur_chunk += 1;
            cur_off = 0;
        } else {
            const size = @max(n, CHUNK);
            chunks[nchunks] = std.heap.page_allocator.alloc(u64, size) catch @panic("oom");
            nchunks += 1;
        }
    }
}

fn persist(comptime T: type, s: []const T) []const T {
    if (s.len == 0) return &.{};
    const m = std.heap.page_allocator.alloc(T, s.len) catch @panic("oom");
    @memcpy(m, s);
    return m;
}

// ---------- magnitude arithmetic ----------
fn trim(s: []const u64) []const u64 {
    var n = s.len;
    while (n > 0 and s[n - 1] == 0) n -= 1;
    return s[0..n];
}

fn cmpMag(a: []const u64, b: []const u64) i32 {
    if (a.len != b.len) return if (a.len < b.len) -1 else 1;
    var i = a.len;
    while (i > 0) {
        i -= 1;
        if (a[i] != b[i]) return if (a[i] < b[i]) -1 else 1;
    }
    return 0;
}

fn addMag(a: []const u64, b: []const u64) []const u64 {
    const n = @max(a.len, b.len);
    const r = allocLimbs(n + 1);
    var carry: u128 = 0;
    for (0..n) |i| {
        const x: u128 = if (i < a.len) a[i] else 0;
        const y: u128 = if (i < b.len) b[i] else 0;
        const s = x + y + carry;
        r[i] = @truncate(s);
        carry = s >> 64;
    }
    r[n] = @truncate(carry);
    return trim(r);
}

// requires a >= b
fn subMag(a: []const u64, b: []const u64) []const u64 {
    const r = allocLimbs(a.len);
    var borrow: u128 = 0;
    for (0..a.len) |i| {
        const y: u128 = if (i < b.len) b[i] else 0;
        const d: u128 = @as(u128, a[i]) -% y -% borrow;
        r[i] = @truncate(d);
        borrow = if ((d >> 64) != 0) 1 else 0;
    }
    return trim(r);
}

fn mulMag(a: []const u64, b: []const u64) []const u64 {
    if (a.len == 0 or b.len == 0) return &.{};
    const r = allocLimbs(a.len + b.len);
    @memset(r, 0);
    for (a, 0..) |ai, i| {
        var carry: u128 = 0;
        const x: u128 = ai;
        for (b, 0..) |bj, j| {
            const t: u128 = x * @as(u128, bj) + @as(u128, r[i + j]) + carry;
            r[i + j] = @truncate(t);
            carry = t >> 64;
        }
        r[i + b.len] = @truncate(carry);
    }
    return trim(r);
}

fn mulAddSmall(a: []const u64, m: u64, add: u64) []const u64 {
    const r = allocLimbs(a.len + 1);
    var carry: u128 = add;
    for (a, 0..) |ai, i| {
        const t: u128 = @as(u128, ai) * @as(u128, m) + carry;
        r[i] = @truncate(t);
        carry = t >> 64;
    }
    r[a.len] = @truncate(carry);
    return trim(r);
}

// q has length >= u.len; returns remainder
fn divSmallInto(q: []u64, u: []const u64, d: u64) u64 {
    const dd: u128 = d;
    var rem: u128 = 0;
    var i = u.len;
    while (i > 0) {
        i -= 1;
        const cur: u128 = (rem << 64) | @as(u128, u[i]);
        q[i] = @truncate(cur / dd);
        rem = cur % dd;
    }
    return @truncate(rem);
}

// Knuth algorithm D. u.len >= v.len >= 2, both trimmed.
// Writes quotient into q (if given, len >= m+1), remainder into r (len >= n).
// Returns normalized length of remainder.
fn knuthDiv(q: ?[]u64, r: []u64, u: []const u64, v: []const u64, vn: []u64, un: []u64) usize {
    const n = v.len;
    const m = u.len - n;
    const s: u32 = @clz(v[n - 1]);
    if (s == 0) {
        @memcpy(vn[0..n], v);
        @memcpy(un[0..u.len], u);
        un[u.len] = 0;
    } else {
        const sh: u6 = @intCast(s);
        const rs: u6 = @intCast(64 - s);
        var i: usize = n - 1;
        while (i > 0) : (i -= 1) {
            vn[i] = (v[i] << sh) | (v[i - 1] >> rs);
        }
        vn[0] = v[0] << sh;
        un[u.len] = u[u.len - 1] >> rs;
        i = u.len - 1;
        while (i > 0) : (i -= 1) {
            un[i] = (u[i] << sh) | (u[i - 1] >> rs);
        }
        un[0] = u[0] << sh;
    }
    const vtop: u128 = vn[n - 1];
    const vsec: u128 = vn[n - 2];
    var j: usize = m + 1;
    while (j > 0) {
        j -= 1;
        const top: u128 = (@as(u128, un[j + n]) << 64) | @as(u128, un[j + n - 1]);
        var qhat: u128 = top / vtop;
        var rhat: u128 = top % vtop;
        while (true) {
            if (qhat >= B128 or qhat * vsec > ((rhat << 64) | @as(u128, un[j + n - 2]))) {
                qhat -= 1;
                rhat += vtop;
                if (rhat < B128) continue;
            }
            break;
        }
        var carry: u128 = 0;
        var borrow: u128 = 0;
        var i: usize = 0;
        while (i < n) : (i += 1) {
            const p: u128 = qhat * @as(u128, vn[i]) + carry;
            carry = p >> 64;
            const plow: u128 = p & MASK64;
            const d: u128 = @as(u128, un[i + j]) -% plow -% borrow;
            un[i + j] = @truncate(d);
            borrow = if ((d >> 64) != 0) 1 else 0;
        }
        const d2: u128 = @as(u128, un[j + n]) -% carry -% borrow;
        un[j + n] = @truncate(d2);
        if ((d2 >> 64) != 0) {
            qhat -= 1;
            var c: u128 = 0;
            i = 0;
            while (i < n) : (i += 1) {
                const s2: u128 = @as(u128, un[i + j]) + @as(u128, vn[i]) + c;
                un[i + j] = @truncate(s2);
                c = s2 >> 64;
            }
            un[j + n] = un[j + n] +% @as(u64, @truncate(c));
        }
        if (q) |qq| qq[j] = @truncate(qhat);
    }
    // remainder = un[0..n] >> s
    if (s == 0) {
        @memcpy(r[0..n], un[0..n]);
    } else {
        const sh: u6 = @intCast(s);
        const rs: u6 = @intCast(64 - s);
        var k: usize = 0;
        while (k + 1 < n) : (k += 1) {
            r[k] = (un[k] >> sh) | (un[k + 1] << rs);
        }
        r[n - 1] = un[n - 1] >> sh;
    }
    var rl = n;
    while (rl > 0 and r[rl - 1] == 0) rl -= 1;
    return rl;
}

const DivRes = struct { q: []const u64, r: []const u64 };

fn divMod(u: []const u64, v: []const u64) DivRes {
    if (cmpMag(u, v) < 0) return .{ .q = &.{}, .r = u };
    if (v.len == 1) {
        const q = allocLimbs(u.len);
        const rem = divSmallInto(q, u, v[0]);
        const r = allocLimbs(1);
        r[0] = rem;
        return .{ .q = trim(q), .r = trim(r) };
    }
    const n = v.len;
    const m = u.len - n;
    const q = allocLimbs(m + 1);
    const r = allocLimbs(n);
    const vn = allocLimbs(n);
    const un = allocLimbs(u.len + 1);
    const rl = knuthDiv(q, r, u, v, vn, un);
    return .{ .q = trim(q), .r = r[0..rl] };
}

fn gcdU64(a0: u64, b0: u64) u64 {
    var a = a0;
    var b = b0;
    while (b != 0) {
        const t = a % b;
        a = b;
        b = t;
    }
    return a;
}

fn gcdMag(a0: []const u64, b0: []const u64) []const u64 {
    var a = a0;
    var b = b0;
    if (cmpMag(a, b) < 0) {
        const tmp = a;
        a = b;
        b = tmp;
    }
    if (b.len == 0) return a;
    const cap = a.len + 1;
    var x = allocLimbs(cap);
    @memcpy(x[0..a.len], a);
    var xl: usize = a.len;
    var y = allocLimbs(cap);
    @memcpy(y[0..b.len], b);
    var yl: usize = b.len;
    var t = allocLimbs(cap);
    const vn = allocLimbs(cap);
    const un = allocLimbs(cap + 1);
    while (yl > 0) {
        if (yl == 1) {
            const d = y[0];
            const dd: u128 = d;
            var rr: u128 = 0;
            var k = xl;
            while (k > 0) {
                k -= 1;
                rr = ((rr << 64) | @as(u128, x[k])) % dd;
            }
            const res = allocLimbs(1);
            res[0] = gcdU64(d, @truncate(rr));
            return res;
        }
        const tl = knuthDiv(null, t, x[0..xl], y[0..yl], vn, un[0 .. xl + 1]);
        const nx = y;
        const nxl = yl;
        const ny = t;
        const nyl = tl;
        t = x;
        x = nx;
        xl = nxl;
        y = ny;
        yl = nyl;
    }
    return x[0..xl];
}

// ---------- rationals ----------
const Rat = struct { neg: bool, num: []const u64, den: []const u64 };

fn isOne(s: []const u64) bool {
    return s.len == 1 and s[0] == 1;
}

fn mkRat(neg_in: bool, num_in: []const u64, den_in: []const u64) Rat {
    const num = trim(num_in);
    const den = trim(den_in);
    if (num.len == 0) return .{ .neg = false, .num = &.{}, .den = ONE };
    var n = num;
    var d = den;
    if (!isOne(d)) {
        const g = gcdMag(n, d);
        if (!isOne(g)) {
            n = divMod(n, g).q;
            d = divMod(d, g).q;
        }
    }
    return .{ .neg = neg_in, .num = n, .den = d };
}

fn ratAdd(a: Rat, b: Rat, negate_b: bool) Rat {
    const bneg = if (b.num.len == 0) false else (b.neg != negate_b);
    const n1 = mulMag(a.num, b.den);
    const n2 = mulMag(b.num, a.den);
    const d = mulMag(a.den, b.den);
    if (a.neg == bneg) return mkRat(a.neg, addMag(n1, n2), d);
    const c = cmpMag(n1, n2);
    if (c >= 0) return mkRat(a.neg, subMag(n1, n2), d);
    return mkRat(bneg, subMag(n2, n1), d);
}

fn ratMul(a: Rat, b: Rat) Rat {
    return mkRat(a.neg != b.neg, mulMag(a.num, b.num), mulMag(a.den, b.den));
}

fn ratDiv(a: Rat, b: Rat) Rat {
    return mkRat(a.neg != b.neg, mulMag(a.num, b.den), mulMag(a.den, b.num));
}

fn powMag(x: []const u64, k: usize) []const u64 {
    var r: []const u64 = ONE;
    var i: usize = 0;
    while (i < k) : (i += 1) r = mulMag(r, x);
    return r;
}

const EvalErr = error{ DivZero, NonInt, TooLarge, Undef };

fn ratPow(a: Rat, e: Rat) EvalErr!Rat {
    if (!isOne(e.den)) return error.NonInt;
    if (e.num.len > 1 or (e.num.len == 1 and e.num[0] > 1000)) return error.TooLarge;
    const k: usize = if (e.num.len == 0) 0 else @as(usize, @intCast(e.num[0]));
    if (e.neg and a.num.len == 0) return error.DivZero;
    const p = powMag(a.num, k);
    const q = powMag(a.den, k);
    const odd_neg = a.neg and (k % 2 == 1);
    if (e.neg) return mkRat(odd_neg, q, p);
    return mkRat(odd_neg, p, q);
}

fn ratFloor(a: Rat) Rat {
    const dm = divMod(a.num, a.den);
    if (!a.neg) return mkRat(false, dm.q, ONE);
    const up = if (dm.r.len > 0) addMag(dm.q, ONE) else dm.q;
    return mkRat(true, up, ONE);
}

fn ratCeil(a: Rat) Rat {
    const dm = divMod(a.num, a.den);
    if (a.neg) return mkRat(true, dm.q, ONE);
    const up = if (dm.r.len > 0) addMag(dm.q, ONE) else dm.q;
    return mkRat(false, up, ONE);
}

fn ratRound(a: Rat) Rat {
    const t = addMag(addMag(a.num, a.num), a.den);
    const d2 = addMag(a.den, a.den);
    const q = divMod(t, d2).q;
    return mkRat(a.neg, q, ONE);
}

fn litRat(t: Tok) Rat {
    const text = line[t.start .. t.start + t.len];
    var v: []const u64 = &.{};
    var frac: usize = 0;
    var seen_dot = false;
    for (text) |c| {
        if (c == '.') {
            seen_dot = true;
            continue;
        }
        v = mulAddSmall(v, 10, @as(u64, c - '0'));
        if (seen_dot) frac += 1;
    }
    var den: []const u64 = ONE;
    var i: usize = 0;
    while (i < frac) : (i += 1) den = mulAddSmall(den, 10, 0);
    return mkRat(false, v, den);
}

// ---------- output ----------
var out_buf: [1 << 20]u8 = undefined;
var out_len: usize = 0;
var dec_buf: [1 << 16]u8 = undefined;

fn writeAll(bytes: []const u8) void {
    var off: usize = 0;
    while (off < bytes.len) {
        const r = std.os.linux.write(1, bytes.ptr + off, bytes.len - off);
        const sr: isize = @bitCast(r);
        if (sr <= 0) return;
        off += @as(usize, @intCast(r));
    }
}

fn flush() void {
    writeAll(out_buf[0..out_len]);
    out_len = 0;
}

fn emit(s: []const u8) void {
    if (out_len + s.len > out_buf.len) flush();
    @memcpy(out_buf[out_len .. out_len + s.len], s);
    out_len += s.len;
}

fn emitByte(c: u8) void {
    emit(&[_]u8{c});
}

fn magToDec(mag: []const u64) []const u8 {
    if (mag.len == 0) return "0";
    var pos: usize = dec_buf.len;
    var cur: []const u64 = mag;
    while (cur.len > 0) {
        const q = allocLimbs(cur.len);
        var rem = divSmallInto(q, cur, P19);
        cur = trim(q);
        var k: usize = 0;
        while (k < 19) : (k += 1) {
            pos -= 1;
            dec_buf[pos] = @as(u8, @intCast(rem % 10)) + '0';
            rem /= 10;
        }
    }
    while (pos + 1 < dec_buf.len and dec_buf[pos] == '0') pos += 1;
    return dec_buf[pos..];
}

fn emitRat(v: Rat) void {
    if (v.neg) emitByte('-');
    emit(magToDec(v.num));
    if (!isOne(v.den)) {
        emitByte('/');
        emit(magToDec(v.den));
    }
}

fn emitRounded(v: Rat, k: usize) void {
    var p10: []const u64 = ONE;
    var i: usize = 0;
    while (i < k) : (i += 1) p10 = mulAddSmall(p10, 10, 0);
    const nn = mulMag(v.num, p10);
    const t = addMag(addMag(nn, nn), v.den);
    const d2 = addMag(v.den, v.den);
    const R = divMod(t, d2).q;
    if (v.neg and R.len > 0) emitByte('-');
    const ds = magToDec(R);
    if (k == 0) {
        emit(ds);
        return;
    }
    if (ds.len <= k) {
        emit("0.");
        var z: usize = k - ds.len;
        while (z > 0) : (z -= 1) emitByte('0');
        emit(ds);
    } else {
        emit(ds[0 .. ds.len - k]);
        emitByte('.');
        emit(ds[ds.len - k ..]);
    }
}

// ---------- tokens & parsing ----------
const TokKind = enum { num, name, op, eof };
const Tok = struct { kind: TokKind, start: usize = 0, len: usize = 0, ch: u8 = 0 };

const Tag = enum { lit, variable, neg, add, sub, mul, div, pow, floor, ceil, round, abs, num, den };
const Node = struct { tag: Tag, a: usize = 0, b: usize = 0 };

const SynErr = error{Syntax};

var line: []const u8 = "";
var toks: [MAXT]Tok = undefined;
var ntok: usize = 0;
var tpos: usize = 0;
var nodes: [MAXN]Node = undefined;
var nnodes: usize = 0;

const VarEnt = struct { name: []const u8, val: Rat };
var vars: [MAXV]VarEnt = undefined;
var nvars: usize = 0;
var err_name: []const u8 = "";

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') or c == '_';
}

fn pushTok(kind: TokKind, start: usize, len: usize, ch: u8) bool {
    if (ntok >= MAXT) return false;
    toks[ntok] = .{ .kind = kind, .start = start, .len = len, .ch = ch };
    ntok += 1;
    return true;
}

fn tokenize(s: []const u8) bool {
    ntok = 0;
    var i: usize = 0;
    while (i < s.len) {
        const c = s[i];
        if (c == ' ' or c == '\t') {
            i += 1;
            continue;
        }
        if (isDigit(c)) {
            const st = i;
            while (i < s.len and isDigit(s[i])) i += 1;
            if (i + 1 < s.len and s[i] == '.' and isDigit(s[i + 1])) {
                i += 1;
                while (i < s.len and isDigit(s[i])) i += 1;
            }
            if (!pushTok(.num, st, i - st, 0)) return false;
            continue;
        }
        if (isAlpha(c)) {
            const st = i;
            i += 1;
            while (i < s.len and (isAlpha(s[i]) or isDigit(s[i]))) i += 1;
            if (!pushTok(.name, st, i - st, 0)) return false;
            continue;
        }
        switch (c) {
            '+', '-', '*', '/', '^', '(', ')', '=', ':' => {
                if (!pushTok(.op, i, 1, c)) return false;
                i += 1;
            },
            else => return false,
        }
    }
    return pushTok(.eof, s.len, 0, 0);
}

fn nameOf(t: Tok) []const u8 {
    return line[t.start .. t.start + t.len];
}

fn funcTag(name: []const u8) ?Tag {
    if (std.mem.eql(u8, name, "floor")) return .floor;
    if (std.mem.eql(u8, name, "ceil")) return .ceil;
    if (std.mem.eql(u8, name, "round")) return .round;
    if (std.mem.eql(u8, name, "abs")) return .abs;
    if (std.mem.eql(u8, name, "num")) return .num;
    if (std.mem.eql(u8, name, "den")) return .den;
    return null;
}

fn isOp(c: u8) bool {
    return toks[tpos].kind == .op and toks[tpos].ch == c;
}

fn newNode(n: Node) SynErr!usize {
    if (nnodes >= MAXN) return error.Syntax;
    nodes[nnodes] = n;
    nnodes += 1;
    return nnodes - 1;
}

fn parseExpr() SynErr!usize {
    var l = try parseTerm();
    while (isOp('+') or isOp('-')) {
        const op = toks[tpos].ch;
        tpos += 1;
        const r = try parseTerm();
        const tag: Tag = if (op == '+') .add else .sub;
        l = try newNode(.{ .tag = tag, .a = l, .b = r });
    }
    return l;
}

fn parseTerm() SynErr!usize {
    var l = try parseFactor();
    while (isOp('*') or isOp('/')) {
        const op = toks[tpos].ch;
        tpos += 1;
        const r = try parseFactor();
        const tag: Tag = if (op == '*') .mul else .div;
        l = try newNode(.{ .tag = tag, .a = l, .b = r });
    }
    return l;
}

fn parseFactor() SynErr!usize {
    if (isOp('-')) {
        tpos += 1;
        const c = try parseFactor();
        return newNode(.{ .tag = .neg, .a = c });
    }
    return parsePower();
}

fn parsePower() SynErr!usize {
    const a = try parseAtom();
    if (isOp('^')) {
        tpos += 1;
        const b = try parseFactor();
        return newNode(.{ .tag = .pow, .a = a, .b = b });
    }
    return a;
}

fn parseAtom() SynErr!usize {
    const t = toks[tpos];
    switch (t.kind) {
        .num => {
            tpos += 1;
            return newNode(.{ .tag = .lit, .a = tpos - 1 });
        },
        .name => {
            const name = nameOf(t);
            if (funcTag(name)) |ft| {
                tpos += 1;
                if (!isOp('(')) return error.Syntax;
                tpos += 1;
                const e = try parseExpr();
                if (!isOp(')')) return error.Syntax;
                tpos += 1;
                return newNode(.{ .tag = ft, .a = e });
            }
            tpos += 1;
            return newNode(.{ .tag = .variable, .a = tpos - 1 });
        },
        .op => {
            if (t.ch == '(') {
                tpos += 1;
                const e = try parseExpr();
                if (!isOp(')')) return error.Syntax;
                tpos += 1;
                return e;
            }
            return error.Syntax;
        },
        .eof => return error.Syntax,
    }
}

fn parseLine(target: *?usize, places: *?usize) SynErr!usize {
    tpos = 0;
    nnodes = 0;
    if (toks[0].kind == .name and toks[1].kind == .op and toks[1].ch == '=' and funcTag(nameOf(toks[0])) == null) {
        target.* = 0;
        tpos = 2;
    }
    const root = try parseExpr();
    if (target.* == null and isOp(':')) {
        tpos += 1;
        const pt = toks[tpos];
        if (pt.kind != .num) return error.Syntax;
        const txt = line[pt.start .. pt.start + pt.len];
        if (std.mem.indexOfScalar(u8, txt, '.') != null) return error.Syntax;
        var v: usize = 0;
        for (txt) |c| {
            if (v <= 1000) v = v * 10 + @as(usize, c - '0');
        }
        if (v > 100) return error.Syntax;
        places.* = v;
        tpos += 1;
    }
    if (toks[tpos].kind != .eof) return error.Syntax;
    return root;
}

// ---------- evaluation ----------
fn eval(idx: usize) EvalErr!Rat {
    const n = nodes[idx];
    switch (n.tag) {
        .lit => return litRat(toks[n.a]),
        .variable => {
            const name = nameOf(toks[n.a]);
            for (vars[0..nvars]) |e| {
                if (std.mem.eql(u8, e.name, name)) return e.val;
            }
            err_name = name;
            return error.Undef;
        },
        .neg => {
            const v = try eval(n.a);
            return Rat{ .neg = (v.num.len > 0) and !v.neg, .num = v.num, .den = v.den };
        },
        .add => {
            const l = try eval(n.a);
            const r = try eval(n.b);
            return ratAdd(l, r, false);
        },
        .sub => {
            const l = try eval(n.a);
            const r = try eval(n.b);
            return ratAdd(l, r, true);
        },
        .mul => {
            const l = try eval(n.a);
            const r = try eval(n.b);
            return ratMul(l, r);
        },
        .div => {
            const l = try eval(n.a);
            const r = try eval(n.b);
            if (r.num.len == 0) return error.DivZero;
            return ratDiv(l, r);
        },
        .pow => {
            const b = try eval(n.a);
            const e = try eval(n.b);
            return ratPow(b, e);
        },
        .floor => {
            const v = try eval(n.a);
            return ratFloor(v);
        },
        .ceil => {
            const v = try eval(n.a);
            return ratCeil(v);
        },
        .round => {
            const v = try eval(n.a);
            return ratRound(v);
        },
        .abs => {
            const v = try eval(n.a);
            return Rat{ .neg = false, .num = v.num, .den = v.den };
        },
        .num => {
            const v = try eval(n.a);
            return Rat{ .neg = v.neg, .num = v.num, .den = ONE };
        },
        .den => {
            const v = try eval(n.a);
            return Rat{ .neg = false, .num = v.den, .den = ONE };
        },
    }
}

fn setVar(name: []const u8, v: Rat) void {
    const pv = Rat{ .neg = v.neg, .num = persist(u64, v.num), .den = persist(u64, v.den) };
    for (vars[0..nvars]) |*e| {
        if (std.mem.eql(u8, e.name, name)) {
            e.val = pv;
            return;
        }
    }
    vars[nvars] = .{ .name = persist(u8, name), .val = pv };
    nvars += 1;
}

// ---------- driver ----------
fn readAllStdin() []u8 {
    var cap: usize = 1 << 22;
    var buf = std.heap.page_allocator.alloc(u8, cap) catch @panic("oom");
    var len: usize = 0;
    while (true) {
        if (len == cap) {
            const nb = std.heap.page_allocator.alloc(u8, cap * 2) catch @panic("oom");
            @memcpy(nb[0..len], buf[0..len]);
            std.heap.page_allocator.free(buf);
            buf = nb;
            cap *= 2;
        }
        const r = std.os.linux.read(0, buf.ptr + len, cap - len);
        const sr: isize = @bitCast(r);
        if (sr <= 0) break;
        len += @as(usize, @intCast(r));
    }
    return buf[0..len];
}

fn processLine(raw: []const u8) void {
    resetArena();
    var s = raw;
    if (s.len > 0 and s[s.len - 1] == '\r') s = s[0 .. s.len - 1];
    var blank = true;
    for (s) |c| {
        if (c != ' ' and c != '\t') {
            blank = false;
            break;
        }
    }
    if (blank) return;
    line = s;
    if (!tokenize(s)) {
        emit("ERROR syntax\n");
        return;
    }
    var target: ?usize = null;
    var places: ?usize = null;
    const root = parseLine(&target, &places) catch {
        emit("ERROR syntax\n");
        return;
    };
    const val = eval(root) catch |e| {
        switch (e) {
            error.Undef => {
                emit("ERROR undefined variable ");
                emit(err_name);
                emit("\n");
            },
            error.DivZero => emit("ERROR division by zero\n"),
            error.NonInt => emit("ERROR non-integer exponent\n"),
            error.TooLarge => emit("ERROR exponent too large\n"),
        }
        return;
    };
    if (target) |ti| setVar(nameOf(toks[ti]), val);
    if (places) |k| {
        emitRounded(val, k);
    } else {
        emitRat(val);
    }
    emit("\n");
}

pub fn main() void {
    const data = readAllStdin();
    var start: usize = 0;
    while (start < data.len) {
        var end = start;
        while (end < data.len and data[end] != '\n') end += 1;
        processLine(data[start..end]);
        start = end + 1;
    }
    flush();
}
```