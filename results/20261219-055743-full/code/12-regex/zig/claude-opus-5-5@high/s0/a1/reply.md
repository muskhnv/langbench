The approach is to parse each pattern with a recursive-descent parser, then match with an NFA that has no backtracking, so patterns like `(a*)*b` cannot blow up.

**Parsing and validation**
- The parser follows the grammar exactly and rejects anything the statement calls invalid.
- That covers unbalanced parentheses, a quantifier with nothing before it, malformed `{...}` and bounds over 100 or with `m > n`.
- It also covers stray `}` or `]`, bad or trailing escapes, empty or unterminated classes, and reversed ranges.
- Bound values are capped while reading digits, so huge numbers cannot overflow.

**Building the automaton**
- I use a Glushkov construction: each character-matching atom becomes one position, and each step computes first, last, nullable and follow sets as 1024-bit bitsets.
- Counted quantifiers are expanded implicitly by building the sub-expression once per required copy. `X{m,n}` becomes m copies of `X` followed by n−m optional copies, and `X{m,}` becomes m copies followed by `X*`. The limits guarantee at most 1000 positions.
- For each character I precompute a mask of the positions that match it.

**Matching**
- A subject is tracked as a set of active positions.
- Each step ORs the follow sets of the active positions, then ANDs the result with the mask of the next character. The run stops early if the set becomes empty.
- The subject matches if the final set intersects the last set, or, for an empty subject, if the pattern is nullable.
- The cost is about size × (size/64) × length, which fits the stated limits.

**Input and output**
- I/O goes through raw Linux `read`/`write` syscalls with fixed buffers. This sidesteps differences in the standard library's I/O API between Zig versions, and assumes the program runs on Linux.

```zig
const std = @import("std");
const linux = std.os.linux;

const INF: u32 = 0xffffffff;
const MAXN = 4096;
const Kind = enum(u8) { chr, cat, alt, rep };
const Node = struct {
    kind: Kind,
    set: [4]u64 = .{ 0, 0, 0, 0 },
    ks: u32 = 0,
    kn: u32 = 0,
    child: u32 = 0,
    m: u32 = 0,
    n: u32 = 0,
};

var nodes: [MAXN]Node = undefined;
var nn: u32 = 0;
var kids: [MAXN]u32 = undefined;
var nk: u32 = 0;

var pat: []const u8 = undefined;
var pi: usize = 0;

const PErr = error{Invalid};

fn addNode(n: Node) u32 {
    nodes[nn] = n;
    nn += 1;
    return nn - 1;
}

fn addKids(b: []const u32) u32 {
    const s = nk;
    for (b) |x| {
        kids[nk] = x;
        nk += 1;
    }
    return s;
}

fn isEsc(c: u8) bool {
    return std.mem.indexOfScalar(u8, "\\.[]()|*+?{}^-", c) != null;
}

fn setBit(s: *[4]u64, c: u8) void {
    s[c >> 6] |= @as(u64, 1) << @intCast(c & 63);
}

fn parseRegex() PErr!u32 {
    var buf: [256]u32 = undefined;
    var cnt: usize = 0;
    buf[cnt] = try parseBranch();
    cnt += 1;
    while (pi < pat.len and pat[pi] == '|') {
        pi += 1;
        buf[cnt] = try parseBranch();
        cnt += 1;
    }
    if (cnt == 1) return buf[0];
    const ks = addKids(buf[0..cnt]);
    return addNode(.{ .kind = .alt, .ks = ks, .kn = @intCast(cnt) });
}

fn parseBranch() PErr!u32 {
    var buf: [256]u32 = undefined;
    var cnt: usize = 0;
    while (pi < pat.len and pat[pi] != '|' and pat[pi] != ')') {
        buf[cnt] = try parsePiece();
        cnt += 1;
    }
    if (cnt == 1) return buf[0];
    const ks = addKids(buf[0..cnt]);
    return addNode(.{ .kind = .cat, .ks = ks, .kn = @intCast(cnt) });
}

fn parseNum() PErr!u32 {
    if (pi >= pat.len or pat[pi] < '0' or pat[pi] > '9') return error.Invalid;
    var v: u32 = 0;
    while (pi < pat.len and pat[pi] >= '0' and pat[pi] <= '9') {
        if (v <= 1000) v = v * 10 + (pat[pi] - '0');
        if (v > 1000) v = 1001;
        pi += 1;
    }
    return v;
}

fn parsePiece() PErr!u32 {
    var a = try parseAtom();
    while (pi < pat.len) {
        const c = pat[pi];
        var m: u32 = 0;
        var n: u32 = 0;
        if (c == '*') {
            pi += 1;
            m = 0;
            n = INF;
        } else if (c == '+') {
            pi += 1;
            m = 1;
            n = INF;
        } else if (c == '?') {
            pi += 1;
            m = 0;
            n = 1;
        } else if (c == '{') {
            pi += 1;
            m = try parseNum();
            if (pi >= pat.len) return error.Invalid;
            if (pat[pi] == '}') {
                pi += 1;
                n = m;
            } else if (pat[pi] == ',') {
                pi += 1;
                if (pi < pat.len and pat[pi] == '}') {
                    pi += 1;
                    n = INF;
                } else {
                    n = try parseNum();
                    if (pi >= pat.len or pat[pi] != '}') return error.Invalid;
                    pi += 1;
                    if (m > n) return error.Invalid;
                }
            } else return error.Invalid;
            if (m > 100) return error.Invalid;
            if (n != INF and n > 100) return error.Invalid;
        } else break;
        a = addNode(.{ .kind = .rep, .child = a, .m = m, .n = n });
    }
    return a;
}

fn readCC() PErr!u8 {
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
            const all: u64 = 0xffffffffffffffff;
            return addNode(.{ .kind = .chr, .set = .{ all, all, all, all } });
        },
        '\\' => {
            if (pi + 1 >= pat.len or !isEsc(pat[pi + 1])) return error.Invalid;
            var s: [4]u64 = .{ 0, 0, 0, 0 };
            setBit(&s, pat[pi + 1]);
            pi += 2;
            return addNode(.{ .kind = .chr, .set = s });
        },
        '[' => {
            pi += 1;
            var neg = false;
            if (pi < pat.len and pat[pi] == '^') {
                neg = true;
                pi += 1;
            }
            var s: [4]u64 = .{ 0, 0, 0, 0 };
            var count: usize = 0;
            while (true) {
                if (pi >= pat.len) return error.Invalid;
                if (pat[pi] == ']') {
                    pi += 1;
                    break;
                }
                const x = try readCC();
                if (pi + 1 < pat.len and pat[pi] == '-' and pat[pi + 1] != ']') {
                    pi += 1;
                    const y = try readCC();
                    if (x > y) return error.Invalid;
                    var ch: u32 = x;
                    while (ch <= y) : (ch += 1) setBit(&s, @intCast(ch));
                } else {
                    setBit(&s, x);
                }
                count += 1;
            }
            if (count == 0) return error.Invalid;
            if (neg) {
                for (&s) |*w| w.* = ~w.*;
            }
            return addNode(.{ .kind = .chr, .set = s });
        },
        '*', '+', '?', '{', '}', ']', ')', '|' => return error.Invalid,
        else => {
            pi += 1;
            var s: [4]u64 = .{ 0, 0, 0, 0 };
            setBit(&s, c);
            return addNode(.{ .kind = .chr, .set = s });
        },
    }
}

// Glushkov
const W = 16;
var follow: [1024][W]u64 = undefined;
var mask: [128][W]u64 = undefined;
var np: usize = 0;

const Frag = struct {
    first: [W]u64,
    last: [W]u64,
    nul: bool,
};

fn emptyFrag() Frag {
    return .{ .first = [_]u64{0} ** W, .last = [_]u64{0} ** W, .nul = true };
}

fn catInto(a: *Frag, b: *const Frag) void {
    for (0..W) |wi| {
        var w = a.last[wi];
        while (w != 0) {
            const bt = @ctz(w);
            w &= w - 1;
            const p = wi * 64 + bt;
            for (0..W) |k| follow[p][k] |= b.first[k];
        }
    }
    if (a.nul) {
        for (0..W) |k| a.first[k] |= b.first[k];
    }
    if (b.nul) {
        for (0..W) |k| a.last[k] |= b.last[k];
    } else {
        a.last = b.last;
    }
    a.nul = a.nul and b.nul;
}

fn starF(f: *Frag) void {
    for (0..W) |wi| {
        var w = f.last[wi];
        while (w != 0) {
            const bt = @ctz(w);
            w &= w - 1;
            const p = wi * 64 + bt;
            for (0..W) |k| follow[p][k] |= f.first[k];
        }
    }
    f.nul = true;
}

fn build(idx: u32) Frag {
    const nd = &nodes[idx];
    switch (nd.kind) {
        .chr => {
            const p = np;
            np += 1;
            for (0..W) |k| follow[p][k] = 0;
            const bit = @as(u64, 1) << @intCast(p & 63);
            for (0..128) |c| {
                if ((nd.set[c >> 6] >> @intCast(c & 63)) & 1 != 0) mask[c][p >> 6] |= bit;
            }
            var f = emptyFrag();
            f.first[p >> 6] |= bit;
            f.last[p >> 6] |= bit;
            f.nul = false;
            return f;
        },
        .cat => {
            var f = emptyFrag();
            var i: u32 = 0;
            while (i < nd.kn) : (i += 1) {
                const g = build(kids[nd.ks + i]);
                catInto(&f, &g);
            }
            return f;
        },
        .alt => {
            var f = emptyFrag();
            f.nul = false;
            var i: u32 = 0;
            while (i < nd.kn) : (i += 1) {
                const g = build(kids[nd.ks + i]);
                for (0..W) |k| {
                    f.first[k] |= g.first[k];
                    f.last[k] |= g.last[k];
                }
                f.nul = f.nul or g.nul;
            }
            return f;
        },
        .rep => {
            var f = emptyFrag();
            const m = nd.m;
            const n = nd.n;
            const ch = nd.child;
            var i: u32 = 0;
            while (i < m) : (i += 1) {
                const g = build(ch);
                catInto(&f, &g);
            }
            if (n == INF) {
                var g = build(ch);
                starF(&g);
                catInto(&f, &g);
            } else {
                i = m;
                while (i < n) : (i += 1) {
                    var g = build(ch);
                    g.nul = true;
                    catInto(&f, &g);
                }
            }
            return f;
        },
    }
}

fn matches(fr: *const Frag, s: []const u8) bool {
    if (s.len == 0) return fr.nul;
    const nw = (np + 63) / 64;
    var cur: [W]u64 = undefined;
    var nxt: [W]u64 = undefined;
    const c0 = s[0] & 127;
    var any: u64 = 0;
    for (0..nw) |k| {
        cur[k] = fr.first[k] & mask[c0][k];
        any |= cur[k];
    }
    if (any == 0) return false;
    var j: usize = 1;
    while (j < s.len) : (j += 1) {
        for (0..nw) |k| nxt[k] = 0;
        for (0..nw) |wi| {
            var w = cur[wi];
            while (w != 0) {
                const bt = @ctz(w);
                w &= w - 1;
                const p = wi * 64 + bt;
                for (0..nw) |k| nxt[k] |= follow[p][k];
            }
        }
        const c = s[j] & 127;
        any = 0;
        for (0..nw) |k| {
            cur[k] = nxt[k] & mask[c][k];
            any |= cur[k];
        }
        if (any == 0) return false;
    }
    for (0..nw) |k| {
        if (cur[k] & fr.last[k] != 0) return true;
    }
    return false;
}

var inbuf: [5 << 20]u8 = undefined;
var inlen: usize = 0;
var pos: usize = 0;
var outbuf: [1 << 16]u8 = undefined;
var outlen: usize = 0;

fn flush() void {
    var off: usize = 0;
    while (off < outlen) {
        const rc = linux.write(1, outbuf[off..].ptr, outlen - off);
        const s: isize = @bitCast(rc);
        if (s <= 0) break;
        off += @intCast(s);
    }
    outlen = 0;
}

fn out(s: []const u8) void {
    if (outlen + s.len > outbuf.len) flush();
    @memcpy(outbuf[outlen .. outlen + s.len], s);
    outlen += s.len;
}

fn nextLine() ?[]const u8 {
    if (pos >= inlen) return null;
    var e = pos;
    while (e < inlen and inbuf[e] != '\n') e += 1;
    const l = inbuf[pos..e];
    pos = e + 1;
    return l;
}

pub fn main() void {
    while (inlen < inbuf.len) {
        const rc = linux.read(0, inbuf[inlen..].ptr, inbuf.len - inlen);
        const s: isize = @bitCast(rc);
        if (s <= 0) break;
        inlen += @intCast(s);
    }
    while (nextLine()) |pline| {
        const kline = nextLine() orelse "0";
        var k: usize = 0;
        for (kline) |c| {
            if (c >= '0' and c <= '9') k = k * 10 + (c - '0');
        }
        pat = pline;
        pi = 0;
        nn = 0;
        nk = 0;
        var valid = true;
        var root: u32 = 0;
        if (parseRegex()) |r| {
            root = r;
            if (pi < pat.len) valid = false;
        } else |_| {
            valid = false;
        }
        if (!valid) {
            out("INVALID\n");
            var i: usize = 0;
            while (i < k) : (i += 1) _ = nextLine();
            continue;
        }
        np = 0;
        for (0..128) |c| {
            for (0..W) |w| mask[c][w] = 0;
        }
        const fr = build(root);
        var i: usize = 0;
        while (i < k) : (i += 1) {
            const sl = nextLine() orelse "";
            if (matches(&fr, sl)) out("YES\n") else out("NO\n");
        }
    }
    flush();
}
```