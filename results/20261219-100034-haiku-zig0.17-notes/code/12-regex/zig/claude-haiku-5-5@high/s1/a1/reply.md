## Approach

- **Parsing:** a recursive-descent parser builds an AST in a fixed node pool, following the grammar and the validity rules. Any syntax or bound violation makes the pattern `INVALID`. Quantifiers are applied left to right, so stacked quantifiers nest.
- **Glushkov position automaton:** each atom occurrence becomes one position with its 256-bit character set. Bounded repetition is expanded by building fresh positions for each copy, following the spec's rewriting (`X{m,n}` = m copies plus n−m optional copies, `X{m,}` = m copies plus `X*`, `X+` = `X X*`). The number of positions therefore equals the pattern's size, which is at most 1000, so 16 `u64` words (1024 bits) per bitset is enough.
- **Matching:** the automaton is epsilon-free. The set of active positions is a bitset. Each subject character unions the follow sets of active positions, then keeps only positions whose class contains the character. The subject is accepted if the final set meets `last`, or if it is empty and the pattern is nullable. Early exit happens when the set becomes empty.
- **Input:** one trailing `\n` is stripped, then lines are read sequentially as pattern, count, and subjects. Invalid patterns skip their `k` subject lines. Valid patterns with `k = 0` print nothing and are not built.

I checked the logic by hand against the sample, including `a+?` with `""` and `aa`, and the empty pattern. I have not compiled or run the program.

```zig
const std = @import("std");

const W = 16;
const Bits = [W]u64;
const ZERO: Bits = [_]u64{0} ** W;
const FULL4: [4]u64 = [_]u64{std.math.maxInt(u64)} ** 4;
const MAXP = 1024;

const Info = struct {
    nullable: bool,
    first: Bits,
    last: Bits,
};

const Tag = enum { lit, concat, alt, rep };

const Node = struct {
    tag: Tag,
    set: [4]u64 = [_]u64{0} ** 4,
    child: u32 = 0,
    sib: u32 = 0,
    min: u32 = 0,
    max: i32 = 0,
};

const Quant = struct { min: u32, max: i32 };

const PErr = error{Invalid};

var nodes: [4096]Node = undefined;
var nn: u32 = 1;
var root_node: u32 = 0;

var pat: []const u8 = &.{};
var ppos: usize = 0;

var follow: [MAXP]Bits = undefined;
var pos_set: [MAXP][4]u64 = undefined;
var npos: usize = 0;

fn newNode(n: Node) u32 {
    nodes[nn] = n;
    nn += 1;
    return nn - 1;
}

fn isEsc(c: u8) bool {
    return std.mem.indexOfScalar(u8, "\\.[]()|*+?{}^-", c) != null;
}

fn setAdd(set: *[4]u64, c: u8) void {
    const idx: usize = c >> 6;
    const sh: u6 = @intCast(c & 63);
    set[idx] |= @as(u64, 1) << sh;
}

fn setHas(set: *const [4]u64, c: u8) bool {
    const idx: usize = c >> 6;
    const sh: u6 = @intCast(c & 63);
    return ((set[idx] >> sh) & 1) != 0;
}

fn setBit(b: *Bits, p: usize) void {
    const sh: u6 = @intCast(p & 63);
    b[p >> 6] |= @as(u64, 1) << sh;
}

fn bitsOr(a: *Bits, b: Bits) void {
    for (0..W) |i| a[i] |= b[i];
}

fn isZero(b: Bits) bool {
    for (b) |x| {
        if (x != 0) return false;
    }
    return true;
}

fn parseNum() PErr!u32 {
    var v: u32 = 0;
    var cnt: usize = 0;
    while (ppos < pat.len and pat[ppos] >= '0' and pat[ppos] <= '9') {
        if (v < 100000) v = v * 10 + (pat[ppos] - '0');
        cnt += 1;
        ppos += 1;
    }
    if (cnt == 0) return error.Invalid;
    return v;
}

fn parseBounds() PErr!Quant {
    ppos += 1; // skip '{'
    const m = try parseNum();
    if (ppos >= pat.len) return error.Invalid;
    if (pat[ppos] == '}') {
        ppos += 1;
        if (m > 100) return error.Invalid;
        return .{ .min = m, .max = @intCast(m) };
    }
    if (pat[ppos] != ',') return error.Invalid;
    ppos += 1;
    if (ppos >= pat.len) return error.Invalid;
    if (pat[ppos] == '}') {
        ppos += 1;
        if (m > 100) return error.Invalid;
        return .{ .min = m, .max = -1 };
    }
    const n = try parseNum();
    if (ppos >= pat.len or pat[ppos] != '}') return error.Invalid;
    ppos += 1;
    if (m > 100 or n > 100 or m > n) return error.Invalid;
    return .{ .min = m, .max = @intCast(n) };
}

fn parseQuant() PErr!?Quant {
    if (ppos >= pat.len) return null;
    switch (pat[ppos]) {
        '*' => {
            ppos += 1;
            return Quant{ .min = 0, .max = -1 };
        },
        '+' => {
            ppos += 1;
            return Quant{ .min = 1, .max = -1 };
        },
        '?' => {
            ppos += 1;
            return Quant{ .min = 0, .max = 1 };
        },
        '{' => return try parseBounds(),
        else => return null,
    }
}

fn classChar() PErr!u8 {
    if (ppos >= pat.len) return error.Invalid;
    const c = pat[ppos];
    if (c == '\\') {
        if (ppos + 1 >= pat.len or !isEsc(pat[ppos + 1])) return error.Invalid;
        const e = pat[ppos + 1];
        ppos += 2;
        return e;
    }
    ppos += 1;
    return c;
}

fn parseClass() PErr!u32 {
    ppos += 1; // skip '['
    var set: [4]u64 = [_]u64{0} ** 4;
    var neg = false;
    if (ppos < pat.len and pat[ppos] == '^') {
        neg = true;
        ppos += 1;
    }
    var count: usize = 0;
    while (true) {
        if (ppos >= pat.len) return error.Invalid;
        if (pat[ppos] == ']') {
            if (count == 0) return error.Invalid;
            ppos += 1;
            break;
        }
        const x = try classChar();
        count += 1;
        if (ppos + 1 < pat.len and pat[ppos] == '-' and pat[ppos + 1] != ']') {
            ppos += 1;
            const y = try classChar();
            if (x > y) return error.Invalid;
            var c: u16 = x;
            while (c <= y) : (c += 1) {
                setAdd(&set, @intCast(c));
            }
        } else {
            setAdd(&set, x);
        }
    }
    if (neg) {
        for (&set) |*w| {
            w.* = ~w.*;
        }
    }
    return newNode(.{ .tag = .lit, .set = set });
}

fn parseAtom() PErr!u32 {
    const c = pat[ppos];
    switch (c) {
        '(' => {
            ppos += 1;
            const r = try parseRegex();
            if (ppos >= pat.len or pat[ppos] != ')') return error.Invalid;
            ppos += 1;
            return r;
        },
        '.' => {
            ppos += 1;
            return newNode(.{ .tag = .lit, .set = FULL4 });
        },
        '\\' => {
            if (ppos + 1 >= pat.len or !isEsc(pat[ppos + 1])) return error.Invalid;
            var set: [4]u64 = [_]u64{0} ** 4;
            setAdd(&set, pat[ppos + 1]);
            ppos += 2;
            return newNode(.{ .tag = .lit, .set = set });
        },
        '[' => return parseClass(),
        ')', ']', '*', '+', '?', '{', '}', '|' => return error.Invalid,
        else => {
            ppos += 1;
            var set: [4]u64 = [_]u64{0} ** 4;
            setAdd(&set, c);
            return newNode(.{ .tag = .lit, .set = set });
        },
    }
}

fn parsePiece() PErr!u32 {
    var atom = try parseAtom();
    while (try parseQuant()) |q| {
        atom = newNode(.{ .tag = .rep, .child = atom, .min = q.min, .max = q.max });
    }
    return atom;
}

fn parseBranch() PErr!u32 {
    const cc = newNode(.{ .tag = .concat });
    var last: u32 = 0;
    while (ppos < pat.len and pat[ppos] != '|' and pat[ppos] != ')') {
        const pc = try parsePiece();
        if (last == 0) {
            nodes[cc].child = pc;
        } else {
            nodes[last].sib = pc;
        }
        last = pc;
    }
    return cc;
}

fn parseRegex() PErr!u32 {
    const first = try parseBranch();
    if (ppos >= pat.len or pat[ppos] != '|') return first;
    var last = first;
    while (ppos < pat.len and pat[ppos] == '|') {
        ppos += 1;
        const b = try parseBranch();
        nodes[last].sib = b;
        last = b;
    }
    return newNode(.{ .tag = .alt, .child = first });
}

// Compile: returns true if the pattern is valid; sets root_node.
fn compile(pattern: []const u8) bool {
    pat = pattern;
    ppos = 0;
    nn = 1;
    const r = parseRegex() catch return false;
    if (ppos != pat.len) return false;
    root_node = r;
    return true;
}

fn seq(a: Info, b: Info) Info {
    for (0..W) |w| {
        var x = a.last[w];
        while (x != 0) : (x &= x - 1) {
            const p: usize = w * 64 + @as(usize, @ctz(x));
            bitsOr(&follow[p], b.first);
        }
    }
    var r = Info{
        .nullable = a.nullable and b.nullable,
        .first = a.first,
        .last = b.last,
    };
    if (a.nullable) bitsOr(&r.first, b.first);
    if (b.nullable) bitsOr(&r.last, a.last);
    return r;
}

fn buildNode(idx: u32) Info {
    const nd = nodes[idx];
    switch (nd.tag) {
        .lit => {
            const p = npos;
            npos += 1;
            pos_set[p] = nd.set;
            follow[p] = ZERO;
            var f = ZERO;
            setBit(&f, p);
            return .{ .nullable = false, .first = f, .last = f };
        },
        .concat => {
            var acc = Info{ .nullable = true, .first = ZERO, .last = ZERO };
            var ch = nd.child;
            while (ch != 0) : (ch = nodes[ch].sib) {
                acc = seq(acc, buildNode(ch));
            }
            return acc;
        },
        .alt => {
            var acc = Info{ .nullable = false, .first = ZERO, .last = ZERO };
            var ch = nd.child;
            while (ch != 0) : (ch = nodes[ch].sib) {
                const y = buildNode(ch);
                acc.nullable = acc.nullable or y.nullable;
                bitsOr(&acc.first, y.first);
                bitsOr(&acc.last, y.last);
            }
            return acc;
        },
        .rep => {
            var acc = Info{ .nullable = true, .first = ZERO, .last = ZERO };
            var i: u32 = 0;
            while (i < nd.min) : (i += 1) {
                acc = seq(acc, buildNode(nd.child));
            }
            if (nd.max < 0) {
                var y = buildNode(nd.child);
                for (0..W) |w| {
                    var x = y.last[w];
                    while (x != 0) : (x &= x - 1) {
                        const p: usize = w * 64 + @as(usize, @ctz(x));
                        bitsOr(&follow[p], y.first);
                    }
                }
                y.nullable = true;
                acc = seq(acc, y);
            } else {
                const mx: u32 = @intCast(nd.max);
                const extra = mx - nd.min;
                var j: u32 = 0;
                while (j < extra) : (j += 1) {
                    var y = buildNode(nd.child);
                    y.nullable = true;
                    acc = seq(acc, y);
                }
            }
            return acc;
        },
    }
}

fn filter(b: Bits, c: u8) Bits {
    var r = ZERO;
    for (0..W) |w| {
        var x = b[w];
        while (x != 0) : (x &= x - 1) {
            const p: usize = w * 64 + @as(usize, @ctz(x));
            if (setHas(&pos_set[p], c)) setBit(&r, p);
        }
    }
    return r;
}

fn matchSubject(s: []const u8, root: Info) bool {
    if (s.len == 0) return root.nullable;
    var cur = filter(root.first, s[0]);
    if (isZero(cur)) return false;
    var i: usize = 1;
    while (i < s.len) : (i += 1) {
        var cand = ZERO;
        for (0..W) |w| {
            var x = cur[w];
            while (x != 0) : (x &= x - 1) {
                const p: usize = w * 64 + @as(usize, @ctz(x));
                bitsOr(&cand, follow[p]);
            }
        }
        cur = filter(cand, s[i]);
        if (isZero(cur)) return false;
    }
    for (0..W) |w| {
        if ((cur[w] & root.last[w]) != 0) return true;
    }
    return false;
}

fn trimCR(s: []const u8) []const u8 {
    return std.mem.trimEnd(u8, s, "\r");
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

    if (input.len == 0) {
        try out.flush();
        return;
    }

    var text = input;
    if (text[text.len - 1] == '\n') text = text[0 .. text.len - 1];

    var it = std.mem.splitScalar(u8, text, '\n');
    while (it.next()) |praw| {
        const pattern = trimCR(praw);
        const kline = it.next() orelse break;
        const k = std.fmt.parseInt(usize, std.mem.trim(u8, kline, " \r\t"), 10) catch break;

        const valid = compile(pattern);
        if (!valid) {
            try out.writeAll("INVALID\n");
            var i: usize = 0;
            while (i < k) : (i += 1) {
                _ = it.next();
            }
            continue;
        }
        if (k == 0) continue;

        npos = 0;
        const root = buildNode(root_node);
        var i: usize = 0;
        while (i < k) : (i += 1) {
            const s = trimCR(it.next() orelse "");
            if (matchSubject(s, root)) {
                try out.writeAll("YES\n");
            } else {
                try out.writeAll("NO\n");
            }
        }
    }

    try out.flush();
}
```