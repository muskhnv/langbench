The error comes from the `**` array-repetition operator in `var mark = [_]u32{0} ** MAXS;`. I replaced it with `std.mem.zeroes`, which gives the same zero-initialized array without that operator.

```zig
const std = @import("std");

const Err = error{Invalid};
const MAXN = 4096;
const MAXS = 65536;
const INF: u32 = 0xFFFF_FFFF;
const zero_set = [4]u64{ 0, 0, 0, 0 };
const all_set = [4]u64{ ~@as(u64, 0), ~@as(u64, 0), ~@as(u64, 0), ~@as(u64, 0) };

const KSET: u8 = 0;
const KEMPTY: u8 = 1;
const KCAT: u8 = 2;
const KALT: u8 = 3;
const KREP: u8 = 4;

const SCHAR: u8 = 0;
const SSPLIT: u8 = 1;
const SMATCH: u8 = 2;

const Node = struct { kind: u8, a: u32, b: u32, mn: u32, mx: u32, set: [4]u64 };

var nodes: [MAXN]Node = undefined;
var nnodes: u32 = 0;

fn mkNode(kind: u8, a: u32, b: u32, mn: u32, mx: u32, set: [4]u64) Err!u32 {
    if (nnodes >= MAXN) return error.Invalid;
    nodes[nnodes] = .{ .kind = kind, .a = a, .b = b, .mn = mn, .mx = mx, .set = set };
    nnodes += 1;
    return nnodes - 1;
}

var pat: []const u8 = "";
var ppos: usize = 0;

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}
fn isEscapable(c: u8) bool {
    return std.mem.indexOfScalar(u8, "\\.[]()|*+?{}^-", c) != null;
}
fn isSpecial(c: u8) bool {
    return std.mem.indexOfScalar(u8, "\\.[]()|*+?{}", c) != null;
}
fn setAdd(s: *[4]u64, c: u8) void {
    const sh: u6 = @intCast(c & 63);
    s[c >> 6] |= @as(u64, 1) << sh;
}
fn setHas(s: *const [4]u64, c: u8) bool {
    const sh: u6 = @intCast(c & 63);
    return ((s[c >> 6] >> sh) & 1) == 1;
}

fn parseNum() Err!u32 {
    if (ppos >= pat.len or !isDigit(pat[ppos])) return error.Invalid;
    var v: u64 = 0;
    while (ppos < pat.len and isDigit(pat[ppos])) : (ppos += 1) {
        v = v * 10 + (pat[ppos] - '0');
        if (v > 1000000) v = 1000000;
    }
    return @intCast(v);
}

fn classChar() Err!u8 {
    if (ppos >= pat.len) return error.Invalid;
    var c = pat[ppos];
    if (c == '\\') {
        ppos += 1;
        if (ppos >= pat.len or !isEscapable(pat[ppos])) return error.Invalid;
        c = pat[ppos];
        ppos += 1;
        return c;
    }
    ppos += 1;
    return c;
}

fn parseClass() Err![4]u64 {
    var s = zero_set;
    var neg = false;
    if (ppos < pat.len and pat[ppos] == '^') {
        neg = true;
        ppos += 1;
    }
    var count: u32 = 0;
    while (true) {
        if (ppos >= pat.len) return error.Invalid;
        if (pat[ppos] == ']') {
            if (count == 0) return error.Invalid;
            ppos += 1;
            break;
        }
        const x = try classChar();
        if (ppos < pat.len and pat[ppos] == '-' and (ppos + 1 >= pat.len or pat[ppos + 1] != ']')) {
            ppos += 1;
            const y = try classChar();
            if (y < x) return error.Invalid;
            var c: u16 = x;
            while (c <= y) : (c += 1) setAdd(&s, @intCast(c));
        } else {
            setAdd(&s, x);
        }
        count += 1;
    }
    if (neg) {
        var i: usize = 0;
        while (i < 4) : (i += 1) s[i] = ~s[i];
    }
    return s;
}

fn parseAtom() Err!u32 {
    if (ppos >= pat.len) return error.Invalid;
    const c = pat[ppos];
    if (c == '(') {
        ppos += 1;
        const inner = try parseRegex();
        if (ppos >= pat.len or pat[ppos] != ')') return error.Invalid;
        ppos += 1;
        return inner;
    }
    if (c == '.') {
        ppos += 1;
        return mkNode(KSET, 0, 0, 0, 0, all_set);
    }
    if (c == '\\') {
        ppos += 1;
        if (ppos >= pat.len or !isEscapable(pat[ppos])) return error.Invalid;
        var s = zero_set;
        setAdd(&s, pat[ppos]);
        ppos += 1;
        return mkNode(KSET, 0, 0, 0, 0, s);
    }
    if (c == '[') {
        ppos += 1;
        const s = try parseClass();
        return mkNode(KSET, 0, 0, 0, 0, s);
    }
    if (isSpecial(c)) return error.Invalid;
    var s = zero_set;
    setAdd(&s, c);
    ppos += 1;
    return mkNode(KSET, 0, 0, 0, 0, s);
}

fn parsePiece() Err!u32 {
    var node = try parseAtom();
    while (ppos < pat.len) {
        const c = pat[ppos];
        if (c == '*') {
            ppos += 1;
            node = try mkNode(KREP, node, 0, 0, INF, zero_set);
        } else if (c == '+') {
            ppos += 1;
            node = try mkNode(KREP, node, 0, 1, INF, zero_set);
        } else if (c == '?') {
            ppos += 1;
            node = try mkNode(KREP, node, 0, 0, 1, zero_set);
        } else if (c == '{') {
            ppos += 1;
            const m = try parseNum();
            var n: u32 = 0;
            if (ppos >= pat.len) return error.Invalid;
            if (pat[ppos] == '}') {
                n = m;
                ppos += 1;
            } else if (pat[ppos] == ',') {
                ppos += 1;
                if (ppos < pat.len and isDigit(pat[ppos])) {
                    n = try parseNum();
                } else {
                    n = INF;
                }
                if (ppos >= pat.len or pat[ppos] != '}') return error.Invalid;
                ppos += 1;
            } else {
                return error.Invalid;
            }
            if (m > 100) return error.Invalid;
            if (n != INF) {
                if (n > 100 or n < m) return error.Invalid;
            }
            node = try mkNode(KREP, node, 0, m, n, zero_set);
        } else {
            break;
        }
    }
    return node;
}

fn parseBranch() Err!u32 {
    if (ppos >= pat.len or pat[ppos] == '|' or pat[ppos] == ')') {
        return mkNode(KEMPTY, 0, 0, 0, 0, zero_set);
    }
    var left = try parsePiece();
    while (ppos < pat.len and pat[ppos] != '|' and pat[ppos] != ')') {
        const right = try parsePiece();
        left = try mkNode(KCAT, left, right, 0, 0, zero_set);
    }
    return left;
}

fn parseRegex() Err!u32 {
    var left = try parseBranch();
    while (ppos < pat.len and pat[ppos] == '|') {
        ppos += 1;
        const right = try parseBranch();
        left = try mkNode(KALT, left, right, 0, 0, zero_set);
    }
    return left;
}

// ---------- NFA ----------

const State = struct { kind: u8, out1: u32, out2: u32, set: [4]u64 };

var states: [MAXS]State = undefined;
var nst: u32 = 0;

fn newState(kind: u8, out1: u32, out2: u32, set: [4]u64) u32 {
    states[nst] = .{ .kind = kind, .out1 = out1, .out2 = out2, .set = set };
    nst += 1;
    return nst - 1;
}

fn compile(n: u32, next: u32) u32 {
    const nd = nodes[n];
    if (nd.kind == KSET) {
        return newState(SCHAR, next, 0, nd.set);
    } else if (nd.kind == KEMPTY) {
        return next;
    } else if (nd.kind == KCAT) {
        const cur = compile(nd.b, next);
        return compile(nd.a, cur);
    } else if (nd.kind == KALT) {
        const sa = compile(nd.a, next);
        const sb = compile(nd.b, next);
        return newState(SSPLIT, sa, sb, zero_set);
    } else {
        // KREP
        const child = nd.a;
        const mn = nd.mn;
        const mx = nd.mx;
        var cur = next;
        if (mx == INF) {
            const l = newState(SSPLIT, 0, next, zero_set);
            const body = compile(child, l);
            states[l].out1 = body;
            cur = l;
        } else {
            var i: u32 = 0;
            while (i < mx - mn) : (i += 1) {
                const body = compile(child, cur);
                cur = newState(SSPLIT, body, next, zero_set);
            }
        }
        var j: u32 = 0;
        while (j < mn) : (j += 1) {
            cur = compile(child, cur);
        }
        return cur;
    }
}

// ---------- simulation ----------

var clist: [MAXS]u32 = undefined;
var nlist: [MAXS]u32 = undefined;
var stk: [MAXS]u32 = undefined;
var mark: [MAXS]u32 = std.mem.zeroes([MAXS]u32);
var gen: u32 = 0;
var matched: bool = false;

fn addClosure(list: []u32, cnt: *usize, s0: u32) void {
    var sp: usize = 1;
    stk[0] = s0;
    while (sp > 0) {
        sp -= 1;
        const s = stk[sp];
        if (mark[s] == gen) continue;
        mark[s] = gen;
        const st = states[s];
        if (st.kind == SCHAR) {
            list[cnt.*] = s;
            cnt.* += 1;
        } else if (st.kind == SSPLIT) {
            stk[sp] = st.out2;
            sp += 1;
            stk[sp] = st.out1;
            sp += 1;
        } else if (st.kind == SMATCH) {
            matched = true;
        }
    }
}

fn matches(subj: []const u8, start: u32) bool {
    var cur: []u32 = clist[0..];
    var nxt: []u32 = nlist[0..];
    var cn: usize = 0;
    gen += 1;
    matched = false;
    addClosure(cur, &cn, start);
    var i: usize = 0;
    while (i < subj.len) : (i += 1) {
        if (cn == 0) return false;
        const c = subj[i];
        gen += 1;
        matched = false;
        var nn: usize = 0;
        for (cur[0..cn]) |s| {
            if (setHas(&states[s].set, c)) {
                addClosure(nxt, &nn, states[s].out1);
            }
        }
        const tmp = cur;
        cur = nxt;
        nxt = tmp;
        cn = nn;
    }
    return matched;
}

// ---------- IO ----------

var input: [1 << 23]u8 = undefined;
var ilen: usize = 0;
var ipos: usize = 0;

fn readAll() usize {
    var n: usize = 0;
    while (n < input.len) {
        const rc = std.os.linux.read(0, input[n..].ptr, input.len - n);
        const s: isize = @bitCast(rc);
        if (s < 0) {
            if (s == -4) continue;
            break;
        }
        if (rc == 0) break;
        n += rc;
    }
    return n;
}

fn readLine() []const u8 {
    if (ipos >= ilen) return input[0..0];
    const start = ipos;
    while (ipos < ilen and input[ipos] != '\n') ipos += 1;
    const line = input[start..ipos];
    if (ipos < ilen) ipos += 1;
    return line;
}

var obuf: [1 << 16]u8 = undefined;
var olen: usize = 0;

fn flushOut() void {
    var off: usize = 0;
    while (off < olen) {
        const rc = std.os.linux.write(1, obuf[off..].ptr, olen - off);
        const s: isize = @bitCast(rc);
        if (s < 0) {
            if (s == -4) continue;
            break;
        }
        if (rc == 0) break;
        off += rc;
    }
    olen = 0;
}

fn emit(s: []const u8) void {
    if (olen + s.len > obuf.len) flushOut();
    for (s) |ch| {
        obuf[olen] = ch;
        olen += 1;
    }
}

pub fn main() void {
    ilen = readAll();
    while (ipos < ilen) {
        const pline = readLine();
        const kline = readLine();
        var k: u32 = 0;
        for (kline) |ch| {
            if (isDigit(ch)) k = k * 10 + (ch - '0');
        }
        pat = pline;
        ppos = 0;
        nnodes = 0;
        var root: ?u32 = null;
        if (parseRegex()) |r| {
            if (ppos == pat.len) root = r;
        } else |_| {}

        if (root == null) {
            emit("INVALID\n");
            var i: u32 = 0;
            while (i < k) : (i += 1) {
                _ = readLine();
            }
            continue;
        }

        nst = 0;
        const match = newState(SMATCH, 0, 0, zero_set);
        const start = compile(root.?, match);
        var i: u32 = 0;
        while (i < k) : (i += 1) {
            const subj = readLine();
            if (matches(subj, start)) {
                emit("YES\n");
            } else {
                emit("NO\n");
            }
        }
    }
    flushOut();
}
```