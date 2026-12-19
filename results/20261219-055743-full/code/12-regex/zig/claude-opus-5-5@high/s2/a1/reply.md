The approach is a Glushkov position automaton, which avoids backtracking entirely, so cases like `(a*)*b` take time linear in the subject.

**Parsing.** A recursive-descent parser follows the grammar exactly and rejects invalid patterns with a single error:
- It catches unbalanced parentheses and quantifiers with nothing to repeat.
- It catches malformed or out-of-range bounds and stray `]` or `}`.
- It catches bad or trailing escapes, and empty, unterminated or reversed classes.
- Every atom (literal, escape, `.`, class) becomes a 128-bit character mask.

**Expanding quantifiers.** `X{m,n}`, `X{m,}`, `X+` and similar are expanded while building the automaton, exactly as in the size rule:
- `X{m,n}` becomes m copies of `X`, then n−m copies of `X?`.
- `X{m,}` and `X+` become m copies (one for `+`), then `X*`.

Each copy gets fresh positions, so there are at most 1000 positions, held in bitsets of 16 × 64-bit words.

**Building the automaton.** For each sub-expression the builder computes three things: whether it can match the empty string, its set of possible first positions, and its set of possible last positions. Transitions between positions come from two rules:
- **Concatenation `XY`:** every last position of `X` can be followed by every first position of `Y`.
- **Star `X*`:** every last position of `X` can be followed by every first position of `X`.

To keep this cheap, each such update is stored row-wise or column-wise, whichever side has fewer bits. The column-wise part is transposed once at the end.

**Matching.** The matcher keeps the set of active positions as a bitset.
- For each character, the new set is the union of the follow sets of the active positions, intersected with the set of positions that accept that character.
- The subject is accepted if the final set meets the last-position set, or, for an empty subject, if the pattern can match the empty string.
- The cost per character is about (size + 1) × 16 word operations, which fits the stated limits.

**Input and output.** I/O uses raw Linux syscalls to avoid depending on the exact standard-library I/O API in this Zig version.

```zig
const std = @import("std");
const linux = std.os.linux;

const NW = 16;
const MAXP = NW * 64;
const Set = [NW]u64;
const ZERO: Set = [_]u64{0} ** NW;

const Kind = enum { empty, chr, concat, alt, rep };
const Node = struct {
    kind: Kind,
    mask: u128 = 0,
    first: i32 = -1,
    next: i32 = -1,
    min: u32 = 0,
    max: u32 = 0,
    inf: bool = false,
};

var nodes: [8192]Node = undefined;
var nn: usize = 0;

const PErr = error{Invalid};
var pat: []const u8 = &[_]u8{};
var pp: usize = 0;

fn newNode(n: Node) i32 {
    nodes[nn] = n;
    nn += 1;
    return @intCast(nn - 1);
}
fn N(i: i32) *Node {
    return &nodes[@intCast(i)];
}

fn isEsc(c: u8) bool {
    return switch (c) {
        '\\', '.', '[', ']', '(', ')', '|', '*', '+', '?', '{', '}', '^', '-' => true,
        else => false,
    };
}

fn bit(c: u8) u128 {
    return @as(u128, 1) << @as(u7, @truncate(c));
}

fn parseRegex() PErr!i32 {
    const a = newNode(.{ .kind = .alt });
    var last: i32 = -1;
    while (true) {
        const b = try parseBranch();
        if (last < 0) N(a).first = b else N(last).next = b;
        last = b;
        if (pp < pat.len and pat[pp] == '|') {
            pp += 1;
            continue;
        }
        break;
    }
    return a;
}

fn parseBranch() PErr!i32 {
    const c = newNode(.{ .kind = .concat });
    var last: i32 = -1;
    while (pp < pat.len and pat[pp] != '|' and pat[pp] != ')') {
        const p = try parsePiece();
        if (last < 0) N(c).first = p else N(last).next = p;
        last = p;
    }
    return c;
}

fn parseNum() PErr!u32 {
    var v: u32 = 0;
    var cnt: usize = 0;
    while (pp < pat.len and pat[pp] >= '0' and pat[pp] <= '9') {
        v = v * 10 + (pat[pp] - '0');
        if (v > 100) v = 101;
        pp += 1;
        cnt += 1;
    }
    if (cnt == 0) return error.Invalid;
    if (v > 100) return error.Invalid;
    return v;
}

fn classChar() PErr!u8 {
    if (pp >= pat.len) return error.Invalid;
    const c = pat[pp];
    if (c == '\\') {
        if (pp + 1 >= pat.len) return error.Invalid;
        const e = pat[pp + 1];
        if (!isEsc(e)) return error.Invalid;
        pp += 2;
        return e;
    }
    pp += 1;
    return c;
}

fn parseAtom() PErr!i32 {
    const c = pat[pp];
    switch (c) {
        '(' => {
            pp += 1;
            const r = try parseRegex();
            if (pp >= pat.len or pat[pp] != ')') return error.Invalid;
            pp += 1;
            return r;
        },
        '.' => {
            pp += 1;
            return newNode(.{ .kind = .chr, .mask = ~@as(u128, 0) });
        },
        '\\' => {
            if (pp + 1 >= pat.len) return error.Invalid;
            const e = pat[pp + 1];
            if (!isEsc(e)) return error.Invalid;
            pp += 2;
            return newNode(.{ .kind = .chr, .mask = bit(e) });
        },
        '[' => {
            pp += 1;
            var neg = false;
            if (pp < pat.len and pat[pp] == '^') {
                neg = true;
                pp += 1;
            }
            var mask: u128 = 0;
            var count: usize = 0;
            while (true) {
                if (pp >= pat.len) return error.Invalid;
                if (pat[pp] == ']') {
                    pp += 1;
                    break;
                }
                const x = try classChar();
                if (pp + 1 < pat.len and pat[pp] == '-' and pat[pp + 1] != ']') {
                    pp += 1;
                    const y = try classChar();
                    if (x > y) return error.Invalid;
                    var i: u32 = x;
                    while (i <= y) : (i += 1) mask |= bit(@intCast(i));
                } else {
                    mask |= bit(x);
                }
                count += 1;
            }
            if (count == 0) return error.Invalid;
            if (neg) mask = ~mask;
            return newNode(.{ .kind = .chr, .mask = mask });
        },
        ']', '}', '*', '+', '?', '{' => return error.Invalid,
        else => {
            pp += 1;
            return newNode(.{ .kind = .chr, .mask = bit(c) });
        },
    }
}

fn parsePiece() PErr!i32 {
    var node = try parseAtom();
    while (pp < pat.len) {
        const c = pat[pp];
        var mn: u32 = 0;
        var mx: u32 = 0;
        var inf = false;
        if (c == '*') {
            pp += 1;
            inf = true;
        } else if (c == '+') {
            pp += 1;
            mn = 1;
            inf = true;
        } else if (c == '?') {
            pp += 1;
            mx = 1;
        } else if (c == '{') {
            pp += 1;
            const m = try parseNum();
            if (pp >= pat.len) return error.Invalid;
            if (pat[pp] == '}') {
                pp += 1;
                mn = m;
                mx = m;
            } else if (pat[pp] == ',') {
                pp += 1;
                if (pp >= pat.len) return error.Invalid;
                if (pat[pp] == '}') {
                    pp += 1;
                    mn = m;
                    inf = true;
                } else {
                    const n = try parseNum();
                    if (pp >= pat.len or pat[pp] != '}') return error.Invalid;
                    pp += 1;
                    if (m > n) return error.Invalid;
                    mn = m;
                    mx = n;
                }
            } else return error.Invalid;
        } else break;
        node = newNode(.{ .kind = .rep, .first = node, .min = mn, .max = mx, .inf = inf });
    }
    return node;
}

// Glushkov
var npos: usize = 0;
var posMask: [MAXP]u128 = undefined;
var fol: [MAXP]Set = undefined;
var pre: [MAXP]Set = undefined;
var cm: [128]Set = undefined;

const R = struct { nul: bool, first: Set, last: Set };

fn popcnt(s: *const Set) u32 {
    var c: u32 = 0;
    for (s) |w| c += @popCount(w);
    return c;
}

fn orInto(d: *Set, s: *const Set) void {
    for (0..NW) |i| d[i] |= s[i];
}

fn link(L: *const Set, F: *const Set) void {
    const cl = popcnt(L);
    const cf = popcnt(F);
    if (cl == 0 or cf == 0) return;
    if (cl <= cf) {
        for (0..NW) |w| {
            var x = L[w];
            while (x != 0) {
                const p = w * 64 + @ctz(x);
                x &= x - 1;
                orInto(&fol[p], F);
            }
        }
    } else {
        for (0..NW) |w| {
            var x = F[w];
            while (x != 0) {
                const q = w * 64 + @ctz(x);
                x &= x - 1;
                orInto(&pre[q], L);
            }
        }
    }
}

fn seq(a: *R, b: *const R) void {
    link(&a.last, &b.first);
    if (a.nul) orInto(&a.first, &b.first);
    var nl = b.last;
    if (b.nul) orInto(&nl, &a.last);
    a.last = nl;
    a.nul = a.nul and b.nul;
}

fn build(id: i32) R {
    const nd = N(id).*;
    var r = R{ .nul = true, .first = ZERO, .last = ZERO };
    switch (nd.kind) {
        .empty => {},
        .chr => {
            if (npos >= MAXP) {
                r.nul = false;
                return r;
            }
            const p = npos;
            npos += 1;
            posMask[p] = nd.mask;
            fol[p] = ZERO;
            pre[p] = ZERO;
            r.nul = false;
            r.first[p >> 6] |= @as(u64, 1) << @as(u6, @truncate(p));
            r.last = r.first;
        },
        .concat => {
            var ch = nd.first;
            while (ch >= 0) {
                const c = build(ch);
                seq(&r, &c);
                ch = N(ch).next;
            }
        },
        .alt => {
            r.nul = false;
            var ch = nd.first;
            while (ch >= 0) {
                const c = build(ch);
                r.nul = r.nul or c.nul;
                orInto(&r.first, &c.first);
                orInto(&r.last, &c.last);
                ch = N(ch).next;
            }
        },
        .rep => {
            var i: u32 = 0;
            while (i < nd.min) : (i += 1) {
                const c = build(nd.first);
                seq(&r, &c);
            }
            if (nd.inf) {
                var c = build(nd.first);
                link(&c.last, &c.first);
                c.nul = true;
                seq(&r, &c);
            } else {
                i = nd.min;
                while (i < nd.max) : (i += 1) {
                    var c = build(nd.first);
                    c.nul = true;
                    seq(&r, &c);
                }
            }
        },
    }
    return r;
}

// IO
var inbuf: [16 << 20]u8 = undefined;
var inlen: usize = 0;
var inpos: usize = 0;
var outbuf: [1 << 16]u8 = undefined;
var outlen: usize = 0;

fn flush() void {
    var off: usize = 0;
    while (off < outlen) {
        const rc = linux.write(1, outbuf[off..].ptr, outlen - off);
        const s: isize = @bitCast(rc);
        if (s <= 0) break;
        off += rc;
    }
    outlen = 0;
}
fn out(s: []const u8) void {
    if (outlen + s.len + 1 > outbuf.len) flush();
    @memcpy(outbuf[outlen .. outlen + s.len], s);
    outlen += s.len;
    outbuf[outlen] = '\n';
    outlen += 1;
}

fn nextLine() ?[]const u8 {
    if (inpos >= inlen) return null;
    var e = inpos;
    while (e < inlen and inbuf[e] != '\n') e += 1;
    var line = inbuf[inpos..e];
    inpos = e + 1;
    if (line.len > 0 and line[line.len - 1] == '\r') line = line[0 .. line.len - 1];
    return line;
}

pub fn main() void {
    while (inlen < inbuf.len) {
        const rc = linux.read(0, inbuf[inlen..].ptr, inbuf.len - inlen);
        const s: isize = @bitCast(rc);
        if (s <= 0) break;
        inlen += rc;
    }
    while (nextLine()) |pl| {
        const kl = nextLine() orelse break;
        var k: usize = 0;
        for (kl) |ch| {
            if (ch >= '0' and ch <= '9') k = k * 10 + (ch - '0');
        }
        pat = pl;
        pp = 0;
        nn = 0;
        const root: ?i32 = blk: {
            const r = parseRegex() catch break :blk null;
            if (pp != pat.len) break :blk null;
            break :blk r;
        };
        if (root == null) {
            out("INVALID");
            var i: usize = 0;
            while (i < k) : (i += 1) _ = nextLine();
            continue;
        }
        if (k == 0) continue;
        npos = 0;
        const res = build(root.?);
        // finalize
        for (0..npos) |q| {
            for (0..NW) |w| {
                var x = pre[q][w];
                while (x != 0) {
                    const p = w * 64 + @ctz(x);
                    x &= x - 1;
                    fol[p][q >> 6] |= @as(u64, 1) << @as(u6, @truncate(q));
                }
            }
        }
        for (0..128) |c| {
            cm[c] = ZERO;
            for (0..npos) |p| {
                if ((posMask[p] >> @as(u7, @intCast(c))) & 1 != 0) {
                    cm[c][p >> 6] |= @as(u64, 1) << @as(u6, @truncate(p));
                }
            }
        }
        var i: usize = 0;
        while (i < k) : (i += 1) {
            const s = nextLine() orelse "";
            var ok: bool = false;
            if (s.len == 0) {
                ok = res.nul;
            } else {
                var cur: Set = undefined;
                const c0 = s[0] & 127;
                for (0..NW) |w| cur[w] = res.first[w] & cm[c0][w];
                var j: usize = 1;
                var alive = popcnt(&cur) != 0;
                while (alive and j < s.len) : (j += 1) {
                    var nxt: Set = ZERO;
                    for (0..NW) |w| {
                        var x = cur[w];
                        while (x != 0) {
                            const p = w * 64 + @ctz(x);
                            x &= x - 1;
                            orInto(&nxt, &fol[p]);
                        }
                    }
                    const cc = s[j] & 127;
                    var any: u64 = 0;
                    for (0..NW) |w| {
                        nxt[w] &= cm[cc][w];
                        any |= nxt[w];
                    }
                    cur = nxt;
                    alive = any != 0;
                }
                if (alive) {
                    for (0..NW) |w| {
                        if (cur[w] & res.last[w] != 0) ok = true;
                    }
                }
            }
            out(if (ok) "YES" else "NO");
        }
    }
    flush();
}
```