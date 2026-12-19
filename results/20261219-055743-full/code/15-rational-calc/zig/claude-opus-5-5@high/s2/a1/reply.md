The program implements its own arbitrary-precision arithmetic with 32-bit limbs. It uses no `std.math.big` and no floating point.

**Arithmetic**
- Multiplication is schoolbook.
- Division is Knuth's Algorithm D.
- Fractions are reduced with Lehmer's GCD, ported from Go's `math/big`. This keeps reducing 2000-digit fractions roughly quadratic in time, as the limits require.

**Memory**
- Each line's temporaries come from a scratch region that is reset at the start of every line.
- The GCD resets its own temporaries after each step.
- Assigned variables are copied into a separate permanent region. They are looked up in a small hash table.

**Processing a line**
- The line is tokenized and parsed completely into a tree before anything is evaluated. Any grammar error therefore prints `ERROR syntax` and changes nothing.
- The tree is then evaluated left to right. The first error stops the line and is printed.
- The `^` checks run in the required order: non-integer, then too large, then division by zero.

**I/O**
- Input and output use raw Linux `read`/`write` calls (`std.os.linux`) to avoid depending on `std` I/O interfaces that change between Zig versions. As a result the program only builds for Linux.

```zig
const std = @import("std");
const linux = std.os.linux;

const one_arr = [_]u32{1};
const ten_arr = [_]u32{10};
const one: []const u32 = &one_arr;
const ten: []const u32 = &ten_arr;
const empty: []const u32 = &[_]u32{};

const Rat = struct { neg: bool, n: []const u32, d: []const u32 };
const zero_rat = Rat{ .neg = false, .n = empty, .d = one };
const one_rat = Rat{ .neg = false, .n = one, .d = one };

var scratch_buf: []u32 = undefined;
var scratch_pos: usize = 0;
var persist_buf: []u32 = undefined;
var persist_pos: usize = 0;

fn salloc(n: usize) []u32 {
    if (scratch_pos + n > scratch_buf.len) @panic("scratch oom");
    const s = scratch_buf[scratch_pos .. scratch_pos + n];
    scratch_pos += n;
    return s;
}

fn pcopy(a: []const u32) []const u32 {
    if (persist_pos + a.len > persist_buf.len) @panic("persist oom");
    const r = persist_buf[persist_pos .. persist_pos + a.len];
    @memcpy(r, a);
    persist_pos += a.len;
    return r;
}

fn normLen(a: []const u32) []const u32 {
    var n = a.len;
    while (n > 0 and a[n - 1] == 0) n -= 1;
    return a[0..n];
}

fn isOne(x: []const u32) bool {
    return x.len == 1 and x[0] == 1;
}

fn cmpNat(a: []const u32, b: []const u32) i32 {
    if (a.len != b.len) return if (a.len < b.len) -1 else 1;
    var i = a.len;
    while (i > 0) {
        i -= 1;
        if (a[i] != b[i]) return if (a[i] < b[i]) -1 else 1;
    }
    return 0;
}

fn addNat(a0: []const u32, b0: []const u32) []const u32 {
    var a = a0;
    var b = b0;
    if (a.len < b.len) {
        const t = a;
        a = b;
        b = t;
    }
    const r = salloc(a.len + 1);
    var carry: u64 = 0;
    for (0..a.len) |i| {
        var s: u64 = @as(u64, a[i]) + carry;
        if (i < b.len) s += b[i];
        r[i] = @truncate(s);
        carry = s >> 32;
    }
    r[a.len] = @truncate(carry);
    return normLen(r);
}

fn subNat(a: []const u32, b: []const u32) []const u32 {
    const r = salloc(a.len);
    var borrow: u64 = 0;
    for (0..a.len) |i| {
        const ai: u64 = a[i];
        const sb: u64 = (if (i < b.len) @as(u64, b[i]) else 0) + borrow;
        if (ai >= sb) {
            r[i] = @intCast(ai - sb);
            borrow = 0;
        } else {
            r[i] = @intCast(ai + (1 << 32) - sb);
            borrow = 1;
        }
    }
    return normLen(r);
}

fn mulNat(a: []const u32, b: []const u32) []const u32 {
    if (a.len == 0 or b.len == 0) return empty;
    const r = salloc(a.len + b.len);
    @memset(r, 0);
    for (0..a.len) |i| {
        const ai: u64 = a[i];
        if (ai == 0) continue;
        var carry: u64 = 0;
        for (0..b.len) |j| {
            const t = ai * b[j] + r[i + j] + carry;
            r[i + j] = @truncate(t);
            carry = t >> 32;
        }
        r[i + b.len] = @truncate(carry);
    }
    return normLen(r);
}

const QRS = struct { q: []const u32, r: u32 };
fn divmodSmall(a: []const u32, d: u32) QRS {
    const q = salloc(a.len);
    var rem: u64 = 0;
    var i = a.len;
    while (i > 0) {
        i -= 1;
        const cur = (rem << 32) | a[i];
        q[i] = @intCast(cur / d);
        rem = cur % d;
    }
    return .{ .q = normLen(q), .r = @intCast(rem) };
}

fn modSmall(a: []const u32, d: u32) u32 {
    var rem: u64 = 0;
    var i = a.len;
    while (i > 0) {
        i -= 1;
        rem = ((rem << 32) | a[i]) % d;
    }
    return @intCast(rem);
}

const QR = struct { q: []const u32, r: []const u32 };
fn divmod(u: []const u32, v: []const u32) QR {
    if (cmpNat(u, v) < 0) return .{ .q = empty, .r = u };
    if (v.len == 1) {
        const res = divmodSmall(u, v[0]);
        const rr = salloc(1);
        rr[0] = res.r;
        return .{ .q = res.q, .r = normLen(rr) };
    }
    const n = v.len;
    const m = u.len - n;
    const s: u5 = @intCast(@clz(v[n - 1]));
    const vn = salloc(n);
    const un = salloc(u.len + 1);
    var rs: u5 = 0;
    if (s == 0) {
        @memcpy(vn, v);
        @memcpy(un[0..u.len], u);
        un[u.len] = 0;
    } else {
        rs = @intCast(32 - @as(u32, s));
        var i: usize = n - 1;
        while (i > 0) : (i -= 1) vn[i] = (v[i] << s) | (v[i - 1] >> rs);
        vn[0] = v[0] << s;
        un[u.len] = u[u.len - 1] >> rs;
        i = u.len - 1;
        while (i > 0) : (i -= 1) un[i] = (u[i] << s) | (u[i - 1] >> rs);
        un[0] = u[0] << s;
    }
    const q = salloc(m + 1);
    const BB: u64 = 1 << 32;
    var j: usize = m + 1;
    while (j > 0) {
        j -= 1;
        const num = (@as(u64, un[j + n]) << 32) | un[j + n - 1];
        var qhat = num / vn[n - 1];
        var rhat = num % vn[n - 1];
        while (qhat >= BB or qhat * vn[n - 2] > ((rhat << 32) | un[j + n - 2])) {
            qhat -= 1;
            rhat += vn[n - 1];
            if (rhat >= BB) break;
        }
        var borrow: u64 = 0;
        var carry: u64 = 0;
        for (0..n) |i| {
            const p = qhat * vn[i] + carry;
            carry = p >> 32;
            const sb = (p & 0xffffffff) + borrow;
            const x: u64 = un[i + j];
            if (x >= sb) {
                un[i + j] = @intCast(x - sb);
                borrow = 0;
            } else {
                un[i + j] = @intCast(x + BB - sb);
                borrow = 1;
            }
        }
        const sb2 = carry + borrow;
        const x2: u64 = un[j + n];
        if (x2 >= sb2) {
            un[j + n] = @intCast(x2 - sb2);
        } else {
            un[j + n] = @truncate(x2 -% sb2);
            qhat -= 1;
            var c: u64 = 0;
            for (0..n) |i| {
                const t = @as(u64, un[i + j]) + vn[i] + c;
                un[i + j] = @truncate(t);
                c = t >> 32;
            }
            un[j + n] = @truncate(@as(u64, un[j + n]) + c);
        }
        q[j] = @intCast(qhat);
    }
    const r = salloc(n);
    if (s == 0) {
        @memcpy(r, un[0..n]);
    } else {
        for (0..n - 1) |i| r[i] = (un[i] >> s) | (un[i + 1] << rs);
        r[n - 1] = un[n - 1] >> s;
    }
    return .{ .q = normLen(q), .r = normLen(r) };
}

fn lincomb(dst: []u32, x: u64, X: []const u32, y: u64, Y: []const u32, len: usize) usize {
    var cx: u64 = 0;
    var cy: u64 = 0;
    var borrow: u64 = 0;
    var i: usize = 0;
    while (i < len) : (i += 1) {
        const xi: u64 = if (i < X.len) X[i] else 0;
        const yi: u64 = if (i < Y.len) Y[i] else 0;
        const p = x * xi + cx;
        cx = p >> 32;
        const q = y * yi + cy;
        cy = q >> 32;
        const lo_p = p & 0xffffffff;
        const sub_amt = (q & 0xffffffff) + borrow;
        if (lo_p >= sub_amt) {
            dst[i] = @intCast(lo_p - sub_amt);
            borrow = 0;
        } else {
            dst[i] = @intCast(lo_p + (1 << 32) - sub_amt);
            borrow = 1;
        }
    }
    var l = len;
    while (l > 0 and dst[l - 1] == 0) l -= 1;
    return l;
}

fn gcdNat(a: []const u32, b: []const u32) []const u32 {
    if (a.len == 0) return b;
    if (b.len == 0) return a;
    const mark = scratch_pos;
    const n = @max(a.len, b.len) + 1;
    var A = salloc(n);
    var B = salloc(n);
    var T1 = salloc(n);
    var T2 = salloc(n);
    var al: usize = 0;
    var bl: usize = 0;
    if (cmpNat(a, b) >= 0) {
        @memcpy(A[0..a.len], a);
        al = a.len;
        @memcpy(B[0..b.len], b);
        bl = b.len;
    } else {
        @memcpy(A[0..b.len], b);
        al = b.len;
        @memcpy(B[0..a.len], a);
        bl = a.len;
    }
    while (bl > 1) {
        const h: u6 = @clz(A[al - 1]);
        const topA: u64 = (@as(u64, A[al - 1]) << 32) | A[al - 2];
        var topB: u64 = 0;
        if (bl == al) {
            topB = (@as(u64, B[al - 1]) << 32) | B[al - 2];
        } else if (bl + 1 == al) {
            topB = B[al - 2];
        }
        var a1: u64 = (topA << h) >> 32;
        var a2: u64 = (topB << h) >> 32;
        var u0: u64 = 0;
        var u1: u64 = 1;
        var u2: u64 = 0;
        var v0: u64 = 0;
        var v1: u64 = 0;
        var v2: u64 = 1;
        var even = false;
        while (a2 >= v2 and a1 - a2 >= v1 + v2) {
            const qq = a1 / a2;
            const rr = a1 % a2;
            a1 = a2;
            a2 = rr;
            const nu2 = u1 + qq * u2;
            u0 = u1;
            u1 = u2;
            u2 = nu2;
            const nv2 = v1 + qq * v2;
            v0 = v1;
            v1 = v2;
            v2 = nv2;
            even = !even;
        }
        if (v0 != 0) {
            var l1: usize = 0;
            var l2: usize = 0;
            if (even) {
                l1 = lincomb(T1, u0, A[0..al], v0, B[0..bl], al);
                l2 = lincomb(T2, v1, B[0..bl], u1, A[0..al], al);
            } else {
                l1 = lincomb(T1, v0, B[0..bl], u0, A[0..al], al);
                l2 = lincomb(T2, u1, A[0..al], v1, B[0..bl], al);
            }
            const t1 = A;
            A = T1;
            T1 = t1;
            const t2 = B;
            B = T2;
            T2 = t2;
            al = l1;
            bl = l2;
        } else {
            const m2 = scratch_pos;
            const qr = divmod(A[0..al], B[0..bl]);
            @memcpy(A[0..bl], B[0..bl]);
            al = bl;
            @memcpy(B[0..qr.r.len], qr.r);
            bl = qr.r.len;
            scratch_pos = m2;
        }
    }
    var single: u32 = 0;
    var src: []const u32 = empty;
    if (bl == 0) {
        src = A[0..al];
    } else {
        var x: u64 = 0;
        var y: u64 = 0;
        if (al > 1) {
            x = B[0];
            y = modSmall(A[0..al], B[0]);
        } else {
            x = A[0];
            y = B[0];
        }
        while (y != 0) {
            const t = x % y;
            x = y;
            y = t;
        }
        single = @intCast(x);
    }
    scratch_pos = mark;
    if (bl != 0) {
        const r = salloc(1);
        r[0] = single;
        return r;
    }
    const r = salloc(src.len);
    for (0..src.len) |i| r[i] = src[i];
    return r;
}

fn makeRat(neg: bool, n: []const u32, d: []const u32) Rat {
    if (n.len == 0) return zero_rat;
    if (isOne(d)) return .{ .neg = neg, .n = n, .d = d };
    const g = gcdNat(n, d);
    if (isOne(g)) return .{ .neg = neg, .n = n, .d = d };
    return .{ .neg = neg, .n = divmod(n, g).q, .d = divmod(d, g).q };
}

fn natPow(base: []const u32, k: u32) []const u32 {
    var result: []const u32 = one;
    var b = base;
    var e = k;
    if (e == 0) return one;
    while (true) {
        if (e & 1 != 0) result = mulNat(result, b);
        e >>= 1;
        if (e == 0) break;
        b = mulNat(b, b);
    }
    return result;
}

fn intRat(neg: bool, n: []const u32) Rat {
    if (n.len == 0) return zero_rat;
    return .{ .neg = neg, .n = n, .d = one };
}

fn negRat(v: Rat) Rat {
    if (v.n.len == 0) return v;
    return .{ .neg = !v.neg, .n = v.n, .d = v.d };
}

fn ratAdd(a: Rat, b: Rat) Rat {
    if (a.n.len == 0) return b;
    if (b.n.len == 0) return a;
    const x = mulNat(a.n, b.d);
    const y = mulNat(b.n, a.d);
    const d = mulNat(a.d, b.d);
    if (a.neg == b.neg) return makeRat(a.neg, addNat(x, y), d);
    const c = cmpNat(x, y);
    if (c == 0) return zero_rat;
    if (c > 0) return makeRat(a.neg, subNat(x, y), d);
    return makeRat(b.neg, subNat(y, x), d);
}

fn ratMul(a: Rat, b: Rat) Rat {
    if (a.n.len == 0 or b.n.len == 0) return zero_rat;
    return makeRat(a.neg != b.neg, mulNat(a.n, b.n), mulNat(a.d, b.d));
}

const EvalError = error{ Undef, DivZero, NonInt, TooLarge };

fn ratDiv(a: Rat, b: Rat) EvalError!Rat {
    if (b.n.len == 0) return error.DivZero;
    if (a.n.len == 0) return zero_rat;
    return makeRat(a.neg != b.neg, mulNat(a.n, b.d), mulNat(a.d, b.n));
}

fn ratPow(a: Rat, e: Rat) EvalError!Rat {
    if (!isOne(e.d)) return error.NonInt;
    if (e.n.len > 1 or (e.n.len == 1 and e.n[0] > 1000)) return error.TooLarge;
    const k: u32 = if (e.n.len == 0) 0 else e.n[0];
    if (k == 0) return one_rat;
    if (a.n.len == 0) {
        if (e.neg) return error.DivZero;
        return zero_rat;
    }
    const n = natPow(a.n, k);
    const d = natPow(a.d, k);
    const neg = a.neg and (k & 1 == 1);
    if (e.neg) return .{ .neg = neg, .n = d, .d = n };
    return .{ .neg = neg, .n = n, .d = d };
}

fn ratFloor(v: Rat) Rat {
    if (isOne(v.d)) return v;
    const q = divmod(v.n, v.d).q;
    if (!v.neg) return intRat(false, q);
    return intRat(true, addNat(q, one));
}

fn ratCeil(v: Rat) Rat {
    if (isOne(v.d)) return v;
    const q = divmod(v.n, v.d).q;
    if (!v.neg) return intRat(false, addNat(q, one));
    return intRat(true, q);
}

fn ratRound(v: Rat) Rat {
    if (isOne(v.d)) return v;
    const num2 = addNat(addNat(v.n, v.n), v.d);
    const den2 = addNat(v.d, v.d);
    return intRat(v.neg, divmod(num2, den2).q);
}

// ---------------- output ----------------
var out_buf: [1 << 20]u8 = undefined;
var out_len: usize = 0;

fn flush() void {
    var off: usize = 0;
    while (off < out_len) {
        const rc = linux.write(1, out_buf[off..].ptr, out_len - off);
        const sr: isize = @bitCast(rc);
        if (sr <= 0) {
            if (sr == -4) continue;
            break;
        }
        off += rc;
    }
    out_len = 0;
}

fn outBytes(s: []const u8) void {
    for (s) |c| {
        if (out_len == out_buf.len) flush();
        out_buf[out_len] = c;
        out_len += 1;
    }
}

var dec_buf: [1 << 16]u8 = undefined;

fn toDecimal(a: []const u32) []const u8 {
    if (a.len == 0) {
        dec_buf[0] = '0';
        return dec_buf[0..1];
    }
    const mark = scratch_pos;
    defer scratch_pos = mark;
    const t = salloc(a.len);
    @memcpy(t, a);
    var len = a.len;
    const chunks = salloc(a.len * 2 + 2);
    var nc: usize = 0;
    while (len > 0) {
        var rem: u64 = 0;
        var i = len;
        while (i > 0) {
            i -= 1;
            const cur = (rem << 32) | t[i];
            t[i] = @intCast(cur / 1000000000);
            rem = cur % 1000000000;
        }
        chunks[nc] = @intCast(rem);
        nc += 1;
        while (len > 0 and t[len - 1] == 0) len -= 1;
    }
    var p: usize = 0;
    var c = chunks[nc - 1];
    var tmp: [12]u8 = undefined;
    var tl: usize = 0;
    while (c > 0) {
        tmp[tl] = '0' + @as(u8, @intCast(c % 10));
        c /= 10;
        tl += 1;
    }
    while (tl > 0) {
        tl -= 1;
        dec_buf[p] = tmp[tl];
        p += 1;
    }
    var k: usize = nc - 1;
    while (k > 0) {
        k -= 1;
        var cc = chunks[k];
        var z: usize = 9;
        while (z > 0) {
            z -= 1;
            dec_buf[p + z] = '0' + @as(u8, @intCast(cc % 10));
            cc /= 10;
        }
        p += 9;
    }
    return dec_buf[0..p];
}

fn printRat(v: Rat) void {
    if (v.neg) outBytes("-");
    outBytes(toDecimal(v.n));
    if (!isOne(v.d)) {
        outBytes("/");
        outBytes(toDecimal(v.d));
    }
}

fn printFixed(v: Rat, k: u32) void {
    const p = natPow(ten, k);
    const n2 = mulNat(v.n, p);
    const num2 = addNat(addNat(n2, n2), v.d);
    const den2 = addNat(v.d, v.d);
    const q = divmod(num2, den2).q;
    const ds = toDecimal(q);
    if (v.neg and q.len != 0) outBytes("-");
    if (k == 0) {
        outBytes(ds);
        return;
    }
    if (ds.len <= k) {
        outBytes("0.");
        var z: usize = k - ds.len;
        while (z > 0) : (z -= 1) outBytes("0");
        outBytes(ds);
    } else {
        outBytes(ds[0 .. ds.len - k]);
        outBytes(".");
        outBytes(ds[ds.len - k ..]);
    }
}

// ---------------- variables ----------------
const TSIZE: usize = 8192;
const Entry = struct { used: bool, name: []const u8, val: Rat };
var table: [TSIZE]Entry = undefined;

fn hashName(s: []const u8) usize {
    var h: u32 = 2166136261;
    for (s) |c| {
        h ^= c;
        h *%= 16777619;
    }
    return @as(usize, h) & (TSIZE - 1);
}

fn lookup(s: []const u8) ?Rat {
    var i = hashName(s);
    while (table[i].used) {
        if (std.mem.eql(u8, table[i].name, s)) return table[i].val;
        i = (i + 1) & (TSIZE - 1);
    }
    return null;
}

fn storeVar(s: []const u8, v: Rat) void {
    var i = hashName(s);
    while (table[i].used) {
        if (std.mem.eql(u8, table[i].name, s)) break;
        i = (i + 1) & (TSIZE - 1);
    }
    table[i].used = true;
    table[i].name = s;
    table[i].val = .{ .neg = v.neg, .n = pcopy(v.n), .d = pcopy(v.d) };
}

// ---------------- tokenizer ----------------
const TK = enum { num, name, plus, minus, star, slash, caret, lp, rp, eq, colon, end };
const Tok = struct { kind: TK, s: usize = 0, e: usize = 0, dot: bool = false };
var toks: [1100]Tok = undefined;
var ntoks: usize = 0;
var cur_line: []const u8 = "";

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}
fn isAlpha(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z') or c == '_';
}

fn tokenize(line: []const u8) bool {
    ntoks = 0;
    var i: usize = 0;
    while (i < line.len) {
        const c = line[i];
        if (c == ' ' or c == '\t') {
            i += 1;
            continue;
        }
        if (ntoks >= toks.len - 1) return false;
        if (isDigit(c)) {
            const s = i;
            while (i < line.len and isDigit(line[i])) i += 1;
            var dot = false;
            if (i + 1 < line.len and line[i] == '.' and isDigit(line[i + 1])) {
                dot = true;
                i += 1;
                while (i < line.len and isDigit(line[i])) i += 1;
            }
            toks[ntoks] = .{ .kind = .num, .s = s, .e = i, .dot = dot };
            ntoks += 1;
        } else if (isAlpha(c)) {
            const s = i;
            while (i < line.len and (isAlpha(line[i]) or isDigit(line[i]))) i += 1;
            toks[ntoks] = .{ .kind = .name, .s = s, .e = i };
            ntoks += 1;
        } else {
            const k: TK = switch (c) {
                '+' => .plus,
                '-' => .minus,
                '*' => .star,
                '/' => .slash,
                '^' => .caret,
                '(' => .lp,
                ')' => .rp,
                '=' => .eq,
                ':' => .colon,
                else => return false,
            };
            toks[ntoks] = .{ .kind = k, .s = i, .e = i + 1 };
            ntoks += 1;
            i += 1;
        }
    }
    toks[ntoks] = .{ .kind = .end };
    return true;
}

// ---------------- parser ----------------
const NK = enum { num, variable, neg, add, sub, mul, div, pow, func };
const Node = struct { kind: NK, a: usize = 0, b: usize = 0, val: Rat = zero_rat, name: []const u8 = "", f: u8 = 0 };
var nodes: [2048]Node = undefined;
var nnodes: usize = 0;
var tpos: usize = 0;

const SynErr = error{Syntax};

fn newNode(nd: Node) usize {
    nodes[nnodes] = nd;
    nnodes += 1;
    return nnodes - 1;
}

fn funcId(s: []const u8) ?u8 {
    const names = [_][]const u8{ "floor", "ceil", "round", "abs", "num", "den" };
    for (names, 0..) |nm, i| {
        if (std.mem.eql(u8, s, nm)) return @intCast(i);
    }
    return null;
}

fn natFromDigits(s: []const u8) []const u32 {
    const buf = salloc(s.len / 9 + 2);
    var used: usize = 0;
    for (s) |c| {
        if (c == '.') continue;
        var carry: u64 = c - '0';
        for (0..used) |i| {
            const t = @as(u64, buf[i]) * 10 + carry;
            buf[i] = @truncate(t);
            carry = t >> 32;
        }
        if (carry != 0) {
            buf[used] = @intCast(carry);
            used += 1;
        }
    }
    return buf[0..used];
}

fn parseNumber(s: []const u8) Rat {
    var frac: u32 = 0;
    var seen = false;
    for (s) |c| {
        if (c == '.') {
            seen = true;
        } else if (seen) {
            frac += 1;
        }
    }
    const n = natFromDigits(s);
    if (frac == 0) return intRat(false, n);
    return makeRat(false, n, natPow(ten, frac));
}

fn parseExpr() SynErr!usize {
    var l = try parseTerm();
    while (true) {
        const k = toks[tpos].kind;
        if (k == .plus or k == .minus) {
            tpos += 1;
            const r = try parseTerm();
            l = newNode(.{ .kind = if (k == .plus) .add else .sub, .a = l, .b = r });
        } else break;
    }
    return l;
}

fn parseTerm() SynErr!usize {
    var l = try parseFactor();
    while (true) {
        const k = toks[tpos].kind;
        if (k == .star or k == .slash) {
            tpos += 1;
            const r = try parseFactor();
            l = newNode(.{ .kind = if (k == .star) .mul else .div, .a = l, .b = r });
        } else break;
    }
    return l;
}

fn parseFactor() SynErr!usize {
    if (toks[tpos].kind == .minus) {
        tpos += 1;
        const f = try parseFactor();
        return newNode(.{ .kind = .neg, .a = f });
    }
    return parsePower();
}

fn parsePower() SynErr!usize {
    const a = try parseAtom();
    if (toks[tpos].kind == .caret) {
        tpos += 1;
        const e = try parseFactor();
        return newNode(.{ .kind = .pow, .a = a, .b = e });
    }
    return a;
}

fn parseAtom() SynErr!usize {
    const t = toks[tpos];
    switch (t.kind) {
        .num => {
            tpos += 1;
            return newNode(.{ .kind = .num, .val = parseNumber(cur_line[t.s..t.e]) });
        },
        .name => {
            const nm = cur_line[t.s..t.e];
            tpos += 1;
            if (funcId(nm)) |f| {
                if (toks[tpos].kind != .lp) return error.Syntax;
                tpos += 1;
                const e = try parseExpr();
                if (toks[tpos].kind != .rp) return error.Syntax;
                tpos += 1;
                return newNode(.{ .kind = .func, .a = e, .f = f });
            }
            return newNode(.{ .kind = .variable, .name = nm });
        },
        .lp => {
            tpos += 1;
            const e = try parseExpr();
            if (toks[tpos].kind != .rp) return error.Syntax;
            tpos += 1;
            return e;
        },
        else => return error.Syntax,
    }
}

const Stmt = struct { root: usize, target: ?[]const u8 = null, places: ?u32 = null };

fn parseStatement() SynErr!Stmt {
    tpos = 0;
    if (toks[0].kind == .name and toks[1].kind == .eq) {
        const nm = cur_line[toks[0].s..toks[0].e];
        if (funcId(nm) == null) {
            tpos = 2;
            const r = try parseExpr();
            if (toks[tpos].kind != .end) return error.Syntax;
            return .{ .root = r, .target = nm };
        }
    }
    const r = try parseExpr();
    if (toks[tpos].kind == .colon) {
        tpos += 1;
        const t = toks[tpos];
        if (t.kind != .num or t.dot) return error.Syntax;
        tpos += 1;
        if (toks[tpos].kind != .end) return error.Syntax;
        var s = cur_line[t.s..t.e];
        while (s.len > 1 and s[0] == '0') s = s[1..];
        if (s.len > 3) return error.Syntax;
        var val: u32 = 0;
        for (s) |c| val = val * 10 + (c - '0');
        if (val > 100) return error.Syntax;
        return .{ .root = r, .places = val };
    }
    if (toks[tpos].kind != .end) return error.Syntax;
    return .{ .root = r };
}

// ---------------- evaluation ----------------
var undef_name: []const u8 = "";

fn eval(i: usize) EvalError!Rat {
    const nd = nodes[i];
    switch (nd.kind) {
        .num => return nd.val,
        .variable => {
            if (lookup(nd.name)) |v| return v;
            undef_name = nd.name;
            return error.Undef;
        },
        .neg => {
            const v = try eval(nd.a);
            return negRat(v);
        },
        .func => {
            const v = try eval(nd.a);
            return switch (nd.f) {
                0 => ratFloor(v),
                1 => ratCeil(v),
                2 => ratRound(v),
                3 => Rat{ .neg = false, .n = v.n, .d = v.d },
                4 => intRat(v.neg, v.n),
                else => intRat(false, v.d),
            };
        },
        else => {
            const l = try eval(nd.a);
            const r = try eval(nd.b);
            return switch (nd.kind) {
                .add => ratAdd(l, r),
                .sub => ratAdd(l, negRat(r)),
                .mul => ratMul(l, r),
                .div => try ratDiv(l, r),
                .pow => try ratPow(l, r),
                else => unreachable,
            };
        },
    }
}

fn processLine(line: []const u8) void {
    scratch_pos = 0;
    cur_line = line;
    if (!tokenize(line)) {
        outBytes("ERROR syntax\n");
        return;
    }
    if (ntoks == 0) return;
    nnodes = 0;
    const st = parseStatement() catch {
        outBytes("ERROR syntax\n");
        return;
    };
    const v = eval(st.root) catch |err| {
        switch (err) {
            error.Undef => {
                outBytes("ERROR undefined variable ");
                outBytes(undef_name);
                outBytes("\n");
            },
            error.DivZero => outBytes("ERROR division by zero\n"),
            error.NonInt => outBytes("ERROR non-integer exponent\n"),
            error.TooLarge => outBytes("ERROR exponent too large\n"),
        }
        return;
    };
    if (st.target) |name| {
        storeVar(name, v);
        printRat(v);
    } else if (st.places) |k| {
        printFixed(v, k);
    } else {
        printRat(v);
    }
    outBytes("\n");
}

pub fn main() void {
    const pa = std.heap.page_allocator;
    scratch_buf = pa.alloc(u32, 1 << 24) catch @panic("oom");
    persist_buf = pa.alloc(u32, 1 << 22) catch @panic("oom");
    const in_buf = pa.alloc(u8, 16 << 20) catch @panic("oom");
    for (&table) |*e| {
        e.used = false;
        e.name = "";
        e.val = zero_rat;
    }
    var in_len: usize = 0;
    while (in_len < in_buf.len) {
        const rc = linux.read(0, in_buf[in_len..].ptr, in_buf.len - in_len);
        const sr: isize = @bitCast(rc);
        if (sr < 0) {
            if (sr == -4) continue;
            break;
        }
        if (rc == 0) break;
        in_len += rc;
    }
    var start: usize = 0;
    while (start < in_len) {
        var end = start;
        while (end < in_len and in_buf[end] != '\n') end += 1;
        processLine(in_buf[start..end]);
        start = end + 1;
    }
    flush();
}
```