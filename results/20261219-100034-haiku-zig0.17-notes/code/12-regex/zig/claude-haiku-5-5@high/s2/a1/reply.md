## Approach

The solution parses each pattern into an AST, then builds a Glushkov (position) automaton and simulates it with bitsets.

- **Parsing:** a recursive-descent parser follows the grammar. It enforces the rules for bounds (≤ 100, `m ≤ n`), classes (leading `^`, `]` closing, ranges with escapes), escapes, and unbalanced parentheses. Any violation produces `INVALID`.
- **Positions:** `X{m,n}` is expanded into copies as the spec describes, and each leaf occurrence becomes a position. The count of positions is computed first so bitsets can be sized exactly. `X+` is handled directly as a plus node, which uses fewer positions than the size definition.
- **Glushkov construction:** each subexpression yields `nullable`, `first` and `last` bitsets, plus follow sets stored per position. This needs no epsilon transitions.
- **Matching:** for each subject, the active set is advanced one character at a time. The subject matches if it is empty and the root is nullable, or if the final active set intersects `last(root)`. Each step costs roughly `positions × words`, which fits the stated limits.
- **Memory:** each group gets its own arena, freed after the group, so memory does not accumulate across the 2000 groups.

I have not compiled or run this file, so treat it as untested.

```zig
const std = @import("std");

const INF: u32 = std.math.maxInt(u32);
const ALL: [4]u64 = .{ std.math.maxInt(u64), std.math.maxInt(u64), std.math.maxInt(u64), std.math.maxInt(u64) };

const PErr = error{ Invalid, OutOfMemory };
const BErr = error{OutOfMemory};

const Kind = enum { leaf, empty, concat, alt, star, plus, opt, rep };

const Node = struct {
    kind: Kind,
    left: u32 = 0,
    right: u32 = 0,
    min: u32 = 0,
    max: u32 = 0,
    set: [4]u64 = .{ 0, 0, 0, 0 },
};

fn isEscapable(c: u8) bool {
    return switch (c) {
        '\\', '.', '[', ']', '(', ')', '|', '*', '+', '?', '{', '}', '^', '-' => true,
        else => false,
    };
}

fn addRange(set: *[4]u64, lo: u8, hi: u8) void {
    var c: u16 = lo;
    while (c <= hi) : (c += 1) {
        const ci: usize = @intCast(c);
        set[ci >> 6] |= @as(u64, 1) << @as(u6, @intCast(ci & 63));
    }
}

fn singleSet(c: u8) [4]u64 {
    var s: [4]u64 = .{ 0, 0, 0, 0 };
    addRange(&s, c, c);
    return s;
}

const Parser = struct {
    s: []const u8,
    i: usize,
    nodes: std.ArrayList(Node),
    alloc: std.mem.Allocator,

    fn add(self: *Parser, n: Node) PErr!u32 {
        try self.nodes.append(self.alloc, n);
        return @as(u32, @intCast(self.nodes.items.len - 1));
    }

    fn readNum(self: *Parser) PErr!u32 {
        var v: u32 = 0;
        var cnt: usize = 0;
        while (self.i < self.s.len and self.s[self.i] >= '0' and self.s[self.i] <= '9') : (self.i += 1) {
            v = @min(v * 10 + @as(u32, self.s[self.i] - '0'), 1_000_000);
            cnt += 1;
        }
        if (cnt == 0) return error.Invalid;
        return v;
    }

    fn readClassChar(self: *Parser) PErr!u8 {
        if (self.i >= self.s.len) return error.Invalid;
        if (self.s[self.i] == '\\') {
            if (self.i + 1 >= self.s.len) return error.Invalid;
            const e = self.s[self.i + 1];
            if (!isEscapable(e)) return error.Invalid;
            self.i += 2;
            return e;
        }
        const c = self.s[self.i];
        self.i += 1;
        return c;
    }

    fn parseClass(self: *Parser) PErr!u32 {
        self.i += 1; // skip '['
        var neg = false;
        if (self.i < self.s.len and self.s[self.i] == '^') {
            neg = true;
            self.i += 1;
        }
        var set: [4]u64 = .{ 0, 0, 0, 0 };
        var count: usize = 0;
        while (true) {
            if (self.i >= self.s.len) return error.Invalid;
            if (self.s[self.i] == ']') {
                if (count == 0) return error.Invalid;
                self.i += 1;
                break;
            }
            const x = try self.readClassChar();
            if (self.i + 1 < self.s.len and self.s[self.i] == '-' and self.s[self.i + 1] != ']') {
                self.i += 1;
                const y = try self.readClassChar();
                if (y < x) return error.Invalid;
                addRange(&set, x, y);
            } else {
                addRange(&set, x, x);
            }
            count += 1;
        }
        if (neg) {
            for (&set) |*w| w.* = ~w.*;
        }
        return self.add(.{ .kind = .leaf, .set = set });
    }

    fn parseAtom(self: *Parser) PErr!u32 {
        const c = self.s[self.i];
        switch (c) {
            '(' => {
                self.i += 1;
                const inner = try self.parseRegex();
                if (self.i >= self.s.len or self.s[self.i] != ')') return error.Invalid;
                self.i += 1;
                return inner;
            },
            '.' => {
                self.i += 1;
                return self.add(.{ .kind = .leaf, .set = ALL });
            },
            '\\' => {
                if (self.i + 1 >= self.s.len) return error.Invalid;
                const e = self.s[self.i + 1];
                if (!isEscapable(e)) return error.Invalid;
                self.i += 2;
                return self.add(.{ .kind = .leaf, .set = singleSet(e) });
            },
            '[' => return self.parseClass(),
            '*', '+', '?', '{', '}', ']' => return error.Invalid,
            else => {
                self.i += 1;
                return self.add(.{ .kind = .leaf, .set = singleSet(c) });
            },
        }
    }

    fn parseQuants(self: *Parser, start: u32) PErr!u32 {
        var node = start;
        while (self.i < self.s.len) {
            const c = self.s[self.i];
            if (c == '*') {
                self.i += 1;
                node = try self.add(.{ .kind = .star, .left = node });
            } else if (c == '+') {
                self.i += 1;
                node = try self.add(.{ .kind = .plus, .left = node });
            } else if (c == '?') {
                self.i += 1;
                node = try self.add(.{ .kind = .opt, .left = node });
            } else if (c == '{') {
                self.i += 1;
                const m = try self.readNum();
                var mx: u32 = m;
                if (self.i >= self.s.len) return error.Invalid;
                if (self.s[self.i] == '}') {
                    self.i += 1;
                } else if (self.s[self.i] == ',') {
                    self.i += 1;
                    if (self.i >= self.s.len) return error.Invalid;
                    if (self.s[self.i] == '}') {
                        self.i += 1;
                        mx = INF;
                    } else {
                        mx = try self.readNum();
                        if (self.i >= self.s.len or self.s[self.i] != '}') return error.Invalid;
                        self.i += 1;
                        if (mx < m) return error.Invalid;
                    }
                } else {
                    return error.Invalid;
                }
                if (m > 100) return error.Invalid;
                if (mx != INF and mx > 100) return error.Invalid;
                node = try self.add(.{ .kind = .rep, .left = node, .min = m, .max = mx });
            } else {
                break;
            }
        }
        return node;
    }

    fn parseBranch(self: *Parser) PErr!u32 {
        var acc: ?u32 = null;
        while (self.i < self.s.len) {
            const c = self.s[self.i];
            if (c == '|' or c == ')') break;
            var node = try self.parseAtom();
            node = try self.parseQuants(node);
            if (acc) |a| {
                acc = try self.add(.{ .kind = .concat, .left = a, .right = node });
            } else {
                acc = node;
            }
        }
        if (acc) |a| return a;
        return self.add(.{ .kind = .empty });
    }

    fn parseRegex(self: *Parser) PErr!u32 {
        var left = try self.parseBranch();
        while (self.i < self.s.len and self.s[self.i] == '|') {
            self.i += 1;
            const right = try self.parseBranch();
            left = try self.add(.{ .kind = .alt, .left = left, .right = right });
        }
        return left;
    }
};

fn countPos(nodes: []const Node, idx: u32) u64 {
    const nd = nodes[idx];
    return switch (nd.kind) {
        .leaf => 1,
        .empty => 0,
        .concat, .alt => countPos(nodes, nd.left) + countPos(nodes, nd.right),
        .star, .plus, .opt => countPos(nodes, nd.left),
        .rep => blk: {
            const copies: u64 = if (nd.max == INF) @as(u64, nd.min) + 1 else @as(u64, nd.max);
            break :blk copies * countPos(nodes, nd.left);
        },
    };
}

const Info = struct {
    n: bool,
    first: []u64,
    last: []u64,
};

const Builder = struct {
    nodes: []const Node,
    W: usize,
    follow: []u64,
    charset: [][4]u64,
    next: usize,
    alloc: std.mem.Allocator,
};

fn newSet(b: *Builder) BErr![]u64 {
    const s = try b.alloc.alloc(u64, b.W);
    @memset(s, 0);
    return s;
}

fn rowOf(b: *Builder, p: usize) []u64 {
    return b.follow[p * b.W .. (p + 1) * b.W];
}

fn orInto(dst: []u64, src: []const u64) void {
    for (dst, src) |*d, sv| d.* |= sv;
}

fn setBit(s: []u64, p: usize) void {
    s[p >> 6] |= @as(u64, 1) << @as(u6, @intCast(p & 63));
}

fn linkFollow(b: *Builder, from: []const u64, to: []const u64) void {
    for (0..b.W) |wi| {
        var x = from[wi];
        while (x != 0) {
            const bit = @ctz(x);
            const p = wi * 64 + @as(usize, bit);
            orInto(rowOf(b, p), to);
            x &= x - 1;
        }
    }
}

fn concatInfo(b: *Builder, a: Info, c: Info) BErr!Info {
    linkFollow(b, a.last, c.first);
    const f = try newSet(b);
    @memcpy(f, a.first);
    if (a.n) orInto(f, c.first);
    const l = try newSet(b);
    @memcpy(l, c.last);
    if (c.n) orInto(l, a.last);
    return .{ .n = a.n and c.n, .first = f, .last = l };
}

fn build(b: *Builder, idx: u32) BErr!Info {
    const nd = b.nodes[idx];
    switch (nd.kind) {
        .leaf => {
            const pos: usize = b.next;
            b.next += 1;
            b.charset[pos] = nd.set;
            const f = try newSet(b);
            const l = try newSet(b);
            setBit(f, pos);
            setBit(l, pos);
            return .{ .n = false, .first = f, .last = l };
        },
        .empty => {
            const f = try newSet(b);
            const l = try newSet(b);
            return .{ .n = true, .first = f, .last = l };
        },
        .concat => {
            const a = try build(b, nd.left);
            const c = try build(b, nd.right);
            return concatInfo(b, a, c);
        },
        .alt => {
            const a = try build(b, nd.left);
            const c = try build(b, nd.right);
            const f = try newSet(b);
            const l = try newSet(b);
            for (0..b.W) |i| {
                f[i] = a.first[i] | c.first[i];
                l[i] = a.last[i] | c.last[i];
            }
            return .{ .n = a.n or c.n, .first = f, .last = l };
        },
        .star => {
            const a = try build(b, nd.left);
            linkFollow(b, a.last, a.first);
            return .{ .n = true, .first = a.first, .last = a.last };
        },
        .plus => {
            const a = try build(b, nd.left);
            linkFollow(b, a.last, a.first);
            return .{ .n = a.n, .first = a.first, .last = a.last };
        },
        .opt => {
            const a = try build(b, nd.left);
            return .{ .n = true, .first = a.first, .last = a.last };
        },
        .rep => {
            const f0 = try newSet(b);
            const l0 = try newSet(b);
            var res = Info{ .n = true, .first = f0, .last = l0 };
            var i: u32 = 0;
            while (i < nd.min) : (i += 1) {
                const x = try build(b, nd.left);
                res = try concatInfo(b, res, x);
            }
            if (nd.max == INF) {
                const x = try build(b, nd.left);
                linkFollow(b, x.last, x.first);
                res = try concatInfo(b, res, .{ .n = true, .first = x.first, .last = x.last });
            } else {
                var j: u32 = nd.min;
                while (j < nd.max) : (j += 1) {
                    const x = try build(b, nd.left);
                    res = try concatInfo(b, res, .{ .n = true, .first = x.first, .last = x.last });
                }
            }
            return res;
        },
    }
}

fn runSubject(
    s: []const u8,
    info: Info,
    W: usize,
    follow: []const u64,
    charset: []const [4]u64,
    A: []u64,
    NA: []u64,
    tmp: []u64,
) bool {
    if (s.len == 0) return info.n;
    @memset(A, 0);
    for (s, 0..) |c, t| {
        var cand: []const u64 = info.first;
        if (t > 0) {
            @memset(tmp, 0);
            for (0..W) |wi| {
                var x = A[wi];
                while (x != 0) {
                    const bit = @ctz(x);
                    const p = wi * 64 + @as(usize, bit);
                    orInto(tmp, follow[p * W .. (p + 1) * W]);
                    x &= x - 1;
                }
            }
            cand = tmp;
        }
        @memset(NA, 0);
        const ci: usize = c;
        const sh: u6 = @intCast(ci & 63);
        const wsel = ci >> 6;
        for (0..W) |wi| {
            var x = cand[wi];
            while (x != 0) {
                const bit = @ctz(x);
                const p = wi * 64 + @as(usize, bit);
                if (((charset[p][wsel] >> sh) & 1) != 0) {
                    NA[wi] |= @as(u64, 1) << @as(u6, @intCast(bit));
                }
                x &= x - 1;
            }
        }
        var any: u64 = 0;
        for (NA) |w| any |= w;
        if (any == 0) return false;
        @memcpy(A, NA);
    }
    for (0..W) |wi| {
        if ((A[wi] & info.last[wi]) != 0) return true;
    }
    return false;
}

fn solveGroup(gpa: std.mem.Allocator, pat: []const u8, subs: []const []const u8, out: *std.Io.Writer) !void {
    var p = Parser{ .s = pat, .i = 0, .nodes = .empty, .alloc = gpa };
    var valid = true;
    const root: u32 = p.parseRegex() catch |err| blk: {
        if (err == error.Invalid) {
            valid = false;
            break :blk 0;
        }
        return err;
    };
    if (valid and p.i != pat.len) valid = false;
    if (!valid) {
        try out.writeAll("INVALID\n");
        return;
    }
    if (subs.len == 0) return;

    const nodes = p.nodes.items;
    const P: usize = @intCast(countPos(nodes, root));
    const W: usize = @max(1, (P + 63) / 64);
    const follow = try gpa.alloc(u64, P * W);
    @memset(follow, 0);
    const charset = try gpa.alloc([4]u64, P);
    var b = Builder{
        .nodes = nodes,
        .W = W,
        .follow = follow,
        .charset = charset,
        .next = 0,
        .alloc = gpa,
    };
    const info = try build(&b, root);
    const A = try gpa.alloc(u64, W);
    const NA = try gpa.alloc(u64, W);
    const tmp = try gpa.alloc(u64, W);
    for (subs) |s| {
        const ok = runSubject(s, info, W, follow, charset, A, NA, tmp);
        try out.writeAll(if (ok) "YES\n" else "NO\n");
    }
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

    var lines: std.ArrayList([]const u8) = .empty;
    var content: []const u8 = input;
    if (content.len > 0 and content[content.len - 1] == '\n') {
        content = content[0 .. content.len - 1];
    }
    if (input.len > 0) {
        var it = std.mem.splitScalar(u8, content, '\n');
        while (it.next()) |raw| {
            const line = if (raw.len > 0 and raw[raw.len - 1] == '\r') raw[0 .. raw.len - 1] else raw;
            try lines.append(gpa, line);
        }
    }

    var idx: usize = 0;
    while (idx < lines.items.len) {
        const pat = lines.items[idx];
        idx += 1;
        if (idx >= lines.items.len) break;
        const kline = std.mem.trim(u8, lines.items[idx], " \t");
        idx += 1;
        const k = std.fmt.parseInt(usize, kline, 10) catch 0;
        const end = @min(lines.items.len, idx + k);
        const subs = lines.items[idx..end];
        idx = end;

        var arena = std.heap.ArenaAllocator.init(std.heap.page_allocator);
        defer arena.deinit();
        try solveGroup(arena.allocator(), pat, subs, out);
    }
    try out.flush();
}
```