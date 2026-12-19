The solution validates each pattern with a recursive-descent parser, builds a position (Glushkov) automaton over bitsets, and simulates it on each subject.

**Parsing.** The parser builds an AST of empty, character-set, concatenation, alternation and repeat nodes. Every rule in the statement becomes an `Invalid` error:
- `*`, `+`, `?` and `{` count as quantifiers. The parser treats them as invalid whenever one appears where an atom is expected; the same applies to a stray `}` or `]`.
- Escapes must be one of the 14 escapable characters.
- Inside a class, a `-` starts a range unless the next character is `]`, and a reversed range is rejected.
- Bounds may have leading zeros. Values are capped while reading, so very long numbers cannot overflow, and anything above 100 is rejected.

**Automaton.** Each node's *size* (the number of literals, escapes, dots and classes after the rewriting) is computed while parsing. Compilation expands the quantifiers:
- `X{m}`, `X{m,n}` and `X{m,}` follow the rewriting rules from the statement.
- `+` is treated as `{1,}`, `*` as `{0,}` and `?` as `{0,1}`.
- A sub-pattern of size 0 can only match the empty string, so it is replaced by an empty node. This avoids blow-ups like `(){0,100}{0,100}`.

For each node, compilation computes whether it can match the empty string, plus its first and last positions as bitsets. It also adds the follow-sets: last-of-X to first-of-Y for concatenation, and last-of-X to first-of-X for repetition. There are at most 1000 positions, so a bitset is at most 16 machine words.

**Matching.** Matching keeps the set of positions that may match the next character:
1. For each input character, intersect the active set with a precomputed mask of positions that match that character.
2. If the intersection is empty, the answer is `NO` immediately.
3. Otherwise, OR together the follow-sets of the matched positions to get the next active set.
4. At the end, the subject is accepted if the last matched set meets the pattern's last positions. An empty subject is accepted if the pattern can match the empty string.

Each character costs about (size × words) operations, so total work stays within the stated limit.

**I/O.** Input and output use raw Linux `read`/`write` system calls rather than the higher-level file API, to stay robust against standard-library changes.

```zig
const std = @import("std");
const linux = std.os.linux;

const INF: u32 = 0xFFFF_FFFF;
const CAP: u64 = 1 << 40;
const Kind = enum { eps, chr, cat, alt, rep };
const Node = struct { kind: Kind, a: u32 = 0, b: u32 = 0, lo: u32 = 0, hi: u32 = 0, mask: [2]u64 = .{ 0, 0 }, size: u64 = 0 };

var nodes: [4096]Node = undefined;
var nn: u32 = 0;
var pat: []const u8 = "";
var pi: usize = 0;

const PErr = error{Invalid};

fn add(n: Node) PErr!u32 {
    if (nn >= nodes.len) return error.Invalid;
    nodes[nn] = n;
    nn += 1;
    return nn - 1;
}
fn mkEps() PErr!u32 {
    return add(.{ .kind = .eps });
}
fn mkChr(m: [2]u64) PErr!u32 {
    return add(.{ .kind = .chr, .mask = m, .size = 1 });
}
fn mkBin(k: Kind, a: u32, b: u32) PErr!u32 {
    const s = @min(CAP, nodes[a].size + nodes[b].size);
    return add(.{ .kind = k, .a = a, .b = b, .size = s });
}
fn mkRep(a: u32, lo: u32, hi: u32) PErr!u32 {
    const s = nodes[a].size;
    const mult: u64 = if (hi == INF) @as(u64, lo) + 1 else hi;
    return add(.{ .kind = .rep, .a = a, .lo = lo, .hi = hi, .size = @min(CAP, s * mult) });
}
fn single(c: u8) [2]u64 {
    var m: [2]u64 = .{ 0, 0 };
    m[c >> 6] |= @as(u64, 1) << @intCast(c & 63);
    return m;
}
fn isEsc(c: u8) bool {
    return switch (c) {
        '\\', '.', '[', ']', '(', ')', '|', '*', '+', '?', '{', '}', '^', '-' => true,
        else => false,
    };
}

fn parseRegex() PErr!u32 {
    var left = try parseBranch();
    while (pi < pat.len and pat[pi] == '|') {
        pi += 1;
        const r = try parseBranch();
        left = try mkBin(.alt, left, r);
    }
    return left;
}

fn num() PErr!u32 {
    var v: u32 = 0;
    var cnt: usize = 0;
    while (pi < pat.len and pat[pi] >= '0' and pat[pi] <= '9') {
        v = v * 10 + (pat[pi] - '0');
        if (v > 1000) v = 1001;
        pi += 1;
        cnt += 1;
    }
    if (cnt == 0 or v > 100) return error.Invalid;
    return v;
}

fn parseBranch() PErr!u32 {
    var res: ?u32 = null;
    while (pi < pat.len) {
        const c = pat[pi];
        if (c == '|' or c == ')') break;
        var a = try parseAtom();
        while (pi < pat.len) {
            const q = pat[pi];
            var lo: u32 = 0;
            var hi: u32 = 0;
            if (q == '*') {
                lo = 0;
                hi = INF;
                pi += 1;
            } else if (q == '+') {
                lo = 1;
                hi = INF;
                pi += 1;
            } else if (q == '?') {
                lo = 0;
                hi = 1;
                pi += 1;
            } else if (q == '{') {
                pi += 1;
                lo = try num();
                if (pi >= pat.len) return error.Invalid;
                if (pat[pi] == '}') {
                    hi = lo;
                    pi += 1;
                } else if (pat[pi] == ',') {
                    pi += 1;
                    if (pi >= pat.len) return error.Invalid;
                    if (pat[pi] == '}') {
                        hi = INF;
                        pi += 1;
                    } else {
                        hi = try num();
                        if (pi >= pat.len or pat[pi] != '}') return error.Invalid;
                        pi += 1;
                        if (lo > hi) return error.Invalid;
                    }
                } else return error.Invalid;
            } else break;
            a = try mkRep(a, lo, hi);
        }
        if (res) |r| {
            res = try mkBin(.cat, r, a);
        } else res = a;
    }
    if (res) |r| return r;
    return mkEps();
}

fn classChar() PErr!u8 {
    if (pat[pi] == '\\') {
        if (pi + 1 >= pat.len or !isEsc(pat[pi + 1])) return error.Invalid;
        const c = pat[pi + 1];
        pi += 2;
        return c;
    }
    const c = pat[pi];
    pi += 1;
    return c;
}

fn parseClass() PErr!u32 {
    pi += 1;
    var neg = false;
    if (pi < pat.len and pat[pi] == '^') {
        neg = true;
        pi += 1;
    }
    var m: [2]u64 = .{ 0, 0 };
    var count: usize = 0;
    while (true) {
        if (pi >= pat.len) return error.Invalid;
        if (pat[pi] == ']') {
            pi += 1;
            break;
        }
        const x = try classChar();
        if (pi + 1 < pat.len and pat[pi] == '-' and pat[pi + 1] != ']') {
            pi += 1;
            const y = try classChar();
            if (x > y) return error.Invalid;
            var c: u32 = x;
            while (c <= y) : (c += 1) {
                m[c >> 6] |= @as(u64, 1) << @intCast(c & 63);
            }
        } else {
            m[x >> 6] |= @as(u64, 1) << @intCast(x & 63);
        }
        count += 1;
    }
    if (count == 0) return error.Invalid;
    if (neg) {
        m[0] = ~m[0];
        m[1] = ~m[1];
    }
    return mkChr(m);
}

fn parseAtom() PErr!u32 {
    const c = pat[pi];
    switch (c) {
        '(' => {
            pi += 1;
            const r = try parseRegex();
            if (pi >= pat.len or pat[pi] != ')') return error.Invalid;
            pi += 1;
            return r;
        },
        '.' => {
            pi += 1;
            return mkChr(.{ ~@as(u64, 0), ~@as(u64, 0) });
        },
        '\\' => {
            pi += 1;
            if (pi >= pat.len or !isEsc(pat[pi])) return error.Invalid;
            const ch = pat[pi];
            pi += 1;
            return mkChr(single(ch));
        },
        '[' => return parseClass(),
        '*', '+', '?', '{', '}', ']', ')', '|' => return error.Invalid,
        else => {
            pi += 1;
            return mkChr(single(c));
        },
    }
}

// ---------- compile ----------
var pool: []u64 = &.{};
var pused: usize = 0;
const AErr = error{OutOfMemory};

fn palloc(n: usize) AErr![]u64 {
    if (pused + n > pool.len) {
        const newlen = @max(n, pool.len * 2, @as(usize, 1 << 20));
        pool = try std.heap.page_allocator.alloc(u64, newlen);
        pused = 0;
    }
    const s = pool[pused .. pused + n];
    pused += n;
    @memset(s, 0);
    return s;
}

var W: usize = 1;
var follow: []u64 = &.{};
var matchMask: []u64 = &.{};
var npos: usize = 0;

const Res = struct { n: bool, f: []u64, l: []u64 };

fn epsRes() AErr!Res {
    return .{ .n = true, .f = try palloc(W), .l = try palloc(W) };
}

fn orFollowFrom(src: []u64, add_set: []u64) void {
    for (0..W) |wi| {
        var w = src[wi];
        while (w != 0) {
            const b = @ctz(w);
            w &= w - 1;
            const p = wi * 64 + b;
            const fs = follow[p * W .. p * W + W];
            for (0..W) |j| fs[j] |= add_set[j];
        }
    }
}

fn catRes(A: Res, B: Res) Res {
    orFollowFrom(A.l, B.f);
    if (A.n) {
        for (0..W) |j| A.f[j] |= B.f[j];
    }
    if (B.n) {
        for (0..W) |j| B.l[j] |= A.l[j];
    }
    return .{ .n = A.n and B.n, .f = A.f, .l = B.l };
}

fn compile(id: u32) AErr!Res {
    const nd = nodes[id];
    switch (nd.kind) {
        .eps => return epsRes(),
        .chr => {
            const p = npos;
            npos += 1;
            const bit = @as(u64, 1) << @intCast(p & 63);
            for (0..128) |c| {
                if ((nd.mask[c >> 6] >> @intCast(c & 63)) & 1 != 0) {
                    matchMask[c * W + (p >> 6)] |= bit;
                }
            }
            const f = try palloc(W);
            const l = try palloc(W);
            f[p >> 6] |= bit;
            l[p >> 6] |= bit;
            return .{ .n = false, .f = f, .l = l };
        },
        .cat => {
            const A = try compile(nd.a);
            const B = try compile(nd.b);
            return catRes(A, B);
        },
        .alt => {
            const A = try compile(nd.a);
            const B = try compile(nd.b);
            for (0..W) |j| {
                A.f[j] |= B.f[j];
                A.l[j] |= B.l[j];
            }
            return .{ .n = A.n or B.n, .f = A.f, .l = A.l };
        },
        .rep => {
            if (nd.size == 0) return epsRes();
            var res = try epsRes();
            var i: u32 = 0;
            while (i < nd.lo) : (i += 1) {
                const X = try compile(nd.a);
                res = catRes(res, X);
            }
            if (nd.hi == INF) {
                var X = try compile(nd.a);
                orFollowFrom(X.l, X.f);
                X.n = true;
                res = catRes(res, X);
            } else {
                i = nd.lo;
                while (i < nd.hi) : (i += 1) {
                    var X = try compile(nd.a);
                    X.n = true;
                    res = catRes(res, X);
                }
            }
            return res;
        },
    }
}

pub fn main() !void {
    const pa = std.heap.page_allocator;
    var cap: usize = 1 << 22;
    var buf = try pa.alloc(u8, cap);
    var len: usize = 0;
    while (true) {
        if (len == cap) {
            buf = try pa.realloc(buf, cap * 2);
            cap *= 2;
        }
        const rc = linux.read(0, buf.ptr + len, cap - len);
        if (@as(isize, @bitCast(rc)) <= 0) break;
        len += rc;
    }
    const data = buf[0..len];
    var nlines: usize = 0;
    for (data) |c| {
        if (c == '\n') nlines += 1;
    }
    if (len > 0 and data[len - 1] != '\n') nlines += 1;
    const lines = try pa.alloc([]const u8, nlines + 1);
    {
        var li: usize = 0;
        var st: usize = 0;
        for (data, 0..) |c, idx| {
            if (c == '\n') {
                lines[li] = data[st..idx];
                li += 1;
                st = idx + 1;
            }
        }
        if (st < len) {
            lines[li] = data[st..len];
            li += 1;
        }
    }
    const out = try pa.alloc(u8, 8 * (nlines + 2));
    var ol: usize = 0;

    var li: usize = 0;
    while (li < nlines) {
        pat = lines[li];
        li += 1;
        if (li >= nlines) break;
        var k: usize = 0;
        for (lines[li]) |c| {
            if (c >= '0' and c <= '9') k = k * 10 + (c - '0');
        }
        li += 1;
        nn = 0;
        pi = 0;
        var valid = true;
        var root: u32 = 0;
        if (parseRegex()) |r| {
            root = r;
            if (pi != pat.len) valid = false;
        } else |_| {
            valid = false;
        }
        if (!valid) {
            @memcpy(out[ol .. ol + 8], "INVALID\n");
            ol += 8;
            li += k;
            continue;
        }
        const size: usize = @intCast(nodes[root].size);
        W = @max(@as(usize, 1), (size + 63) / 64);
        pused = 0;
        follow = try palloc(@max(size, 1) * W);
        matchMask = try palloc(128 * W);
        npos = 0;
        const R = try compile(root);
        var cur = try palloc(W);
        var nxt = try palloc(W);
        const matched = try palloc(W);
        var si: usize = 0;
        while (si < k and li < nlines) : (si += 1) {
            const s = lines[li];
            li += 1;
            var ok: bool = undefined;
            if (s.len == 0) {
                ok = R.n;
            } else {
                ok = true;
                @memcpy(cur, R.f);
                for (s, 0..) |ch, idx| {
                    if (ch >= 128) {
                        ok = false;
                        break;
                    }
                    const mm = matchMask[@as(usize, ch) * W ..][0..W];
                    var any: u64 = 0;
                    for (0..W) |j| {
                        matched[j] = cur[j] & mm[j];
                        any |= matched[j];
                    }
                    if (any == 0) {
                        ok = false;
                        break;
                    }
                    if (idx + 1 < s.len) {
                        @memset(nxt, 0);
                        orFollowInto(matched, nxt);
                        const t = cur;
                        cur = nxt;
                        nxt = t;
                    }
                }
                if (ok) {
                    var hit: u64 = 0;
                    for (0..W) |j| hit |= matched[j] & R.l[j];
                    ok = hit != 0;
                }
            }
            if (ok) {
                @memcpy(out[ol .. ol + 4], "YES\n");
                ol += 4;
            } else {
                @memcpy(out[ol .. ol + 3], "NO\n");
                ol += 3;
            }
        }
    }
    var wr: usize = 0;
    while (wr < ol) {
        const rc = linux.write(1, out.ptr + wr, ol - wr);
        if (@as(isize, @bitCast(rc)) <= 0) break;
        wr += rc;
    }
}

fn orFollowInto(src: []u64, dst: []u64) void {
    for (0..W) |wi| {
        var w = src[wi];
        while (w != 0) {
            const b = @ctz(w);
            w &= w - 1;
            const p = wi * 64 + b;
            const fs = follow[p * W .. p * W + W];
            for (0..W) |j| dst[j] |= fs[j];
        }
    }
}
```