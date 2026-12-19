The solution parses each pattern into an AST, compiles it to a Thompson NFA (bounded repeats are expanded by copying), and simulates the NFA on each subject with generation-marked epsilon closures. Invalid patterns print `INVALID` and skip their subjects. I have not compiled or run it.

```zig
const std = @import("std");
const Allocator = std.mem.Allocator;
const INF: u32 = std.math.maxInt(u32);
const zero4: [4]u64 = .{ 0, 0, 0, 0 };

const NodeKind = enum { chr, concat, alt, rep };

const Node = struct {
    kind: NodeKind,
    set: [4]u64 = .{ 0, 0, 0, 0 },
    child: ?*Node = null,
    min: u32 = 0,
    max: u32 = 0,
    first: ?*Node = null,
    sib: ?*Node = null,
};

const ParseError = error{ Invalid, OutOfMemory };

fn setBit(set: *[4]u64, c: u8) void {
    set[c >> 6] |= @as(u64, 1) << @as(u6, @intCast(c & 63));
}

fn inSet(set: [4]u64, c: u8) bool {
    return ((set[c >> 6] >> @as(u6, @intCast(c & 63))) & 1) == 1;
}

fn isEsc(c: u8) bool {
    return std.mem.indexOfScalar(u8, "\\.[]()|*+?{}^-", c) != null;
}

const Parser = struct {
    pat: []const u8,
    pos: usize,
    a: Allocator,

    fn newNode(self: *Parser, kind: NodeKind) ParseError!*Node {
        const n = try self.a.create(Node);
        n.* = .{ .kind = kind };
        return n;
    }

    fn charNode(self: *Parser, ch: u8) ParseError!*Node {
        const n = try self.newNode(.chr);
        setBit(&n.set, ch);
        return n;
    }

    fn parseAlt(self: *Parser) ParseError!*Node {
        const head = try self.parseBranch();
        if (self.pos >= self.pat.len or self.pat[self.pos] != '|') return head;
        var tail = head;
        while (self.pos < self.pat.len and self.pat[self.pos] == '|') {
            self.pos += 1;
            const b = try self.parseBranch();
            tail.sib = b;
            tail = b;
        }
        const alt = try self.newNode(.alt);
        alt.first = head;
        return alt;
    }

    fn parseBranch(self: *Parser) ParseError!*Node {
        const cat = try self.newNode(.concat);
        var tail: ?*Node = null;
        while (self.pos < self.pat.len) {
            const c = self.pat[self.pos];
            if (c == '|' or c == ')') break;
            const piece = try self.parsePiece();
            if (tail) |t| {
                t.sib = piece;
            } else {
                cat.first = piece;
            }
            tail = piece;
        }
        return cat;
    }

    fn parseNum(self: *Parser) ParseError!u32 {
        var v: u32 = 0;
        var any = false;
        while (self.pos < self.pat.len and self.pat[self.pos] >= '0' and self.pat[self.pos] <= '9') {
            const d: u32 = self.pat[self.pos] - '0';
            v = @min(v * 10 + d, 1000);
            any = true;
            self.pos += 1;
        }
        if (!any) return error.Invalid;
        return v;
    }

    fn parseBounds(self: *Parser) ParseError![2]u32 {
        self.pos += 1; // '{'
        const m = try self.parseNum();
        if (self.pos >= self.pat.len) return error.Invalid;
        var n: u32 = m;
        const c = self.pat[self.pos];
        if (c == '}') {
            self.pos += 1;
        } else if (c == ',') {
            self.pos += 1;
            if (self.pos < self.pat.len and self.pat[self.pos] == '}') {
                self.pos += 1;
                n = INF;
            } else {
                n = try self.parseNum();
                if (self.pos >= self.pat.len or self.pat[self.pos] != '}') return error.Invalid;
                self.pos += 1;
                if (n < m) return error.Invalid;
            }
        } else {
            return error.Invalid;
        }
        if (m > 100) return error.Invalid;
        if (n != INF and n > 100) return error.Invalid;
        return .{ m, n };
    }

    fn parsePiece(self: *Parser) ParseError!*Node {
        var node = try self.parseAtom();
        while (self.pos < self.pat.len) {
            const c = self.pat[self.pos];
            var mn: u32 = 0;
            var mx: u32 = 0;
            if (c == '*') {
                mn = 0;
                mx = INF;
                self.pos += 1;
            } else if (c == '+') {
                mn = 1;
                mx = INF;
                self.pos += 1;
            } else if (c == '?') {
                mn = 0;
                mx = 1;
                self.pos += 1;
            } else if (c == '{') {
                const bounds = try self.parseBounds();
                mn = bounds[0];
                mx = bounds[1];
            } else {
                break;
            }
            const rn = try self.newNode(.rep);
            rn.child = node;
            rn.min = mn;
            rn.max = mx;
            node = rn;
        }
        return node;
    }

    fn classChar(self: *Parser) ParseError!u8 {
        if (self.pos >= self.pat.len) return error.Invalid;
        if (self.pat[self.pos] == '\\') {
            if (self.pos + 1 >= self.pat.len or !isEsc(self.pat[self.pos + 1])) return error.Invalid;
            const c = self.pat[self.pos + 1];
            self.pos += 2;
            return c;
        }
        const c = self.pat[self.pos];
        self.pos += 1;
        return c;
    }

    fn parseClass(self: *Parser) ParseError!*Node {
        self.pos += 1; // '['
        var negate = false;
        if (self.pos < self.pat.len and self.pat[self.pos] == '^') {
            negate = true;
            self.pos += 1;
        }
        var set: [4]u64 = .{ 0, 0, 0, 0 };
        var count: usize = 0;
        while (true) {
            if (self.pos >= self.pat.len) return error.Invalid;
            if (self.pat[self.pos] == ']') {
                if (count == 0) return error.Invalid;
                self.pos += 1;
                break;
            }
            const x = try self.classChar();
            if (self.pos + 1 < self.pat.len and self.pat[self.pos] == '-' and self.pat[self.pos + 1] != ']') {
                self.pos += 1;
                const y = try self.classChar();
                if (x > y) return error.Invalid;
                var v: u16 = x;
                while (v <= y) : (v += 1) {
                    setBit(&set, @intCast(v));
                }
            } else {
                setBit(&set, x);
            }
            count += 1;
        }
        if (negate) {
            for (0..4) |i| set[i] = ~set[i];
        }
        const n = try self.newNode(.chr);
        n.set = set;
        return n;
    }

    fn parseAtom(self: *Parser) ParseError!*Node {
        const c = self.pat[self.pos];
        switch (c) {
            '(' => {
                self.pos += 1;
                const inner = try self.parseAlt();
                if (self.pos >= self.pat.len or self.pat[self.pos] != ')') return error.Invalid;
                self.pos += 1;
                return inner;
            },
            '.' => {
                self.pos += 1;
                const n = try self.newNode(.chr);
                n.set = .{ ~@as(u64, 0), ~@as(u64, 0), ~@as(u64, 0), ~@as(u64, 0) };
                return n;
            },
            '\\' => {
                if (self.pos + 1 >= self.pat.len or !isEsc(self.pat[self.pos + 1])) return error.Invalid;
                const ch = self.pat[self.pos + 1];
                self.pos += 2;
                return self.charNode(ch);
            },
            '[' => return self.parseClass(),
            '*', '+', '?', '{', '}', ']', ')', '|' => return error.Invalid,
            else => {
                self.pos += 1;
                return self.charNode(c);
            },
        }
    }
};

const State = struct {
    kind: u8, // 0 char, 1 split, 2 accept
    set: [4]u64,
    out1: u32,
    out2: u32,
};

const Nfa = struct {
    gpa: Allocator,
    states: std.ArrayList(State) = .empty,

    fn add(self: *Nfa, kind: u8, set: [4]u64, o1: u32, o2: u32) Allocator.Error!u32 {
        try self.states.append(self.gpa, .{ .kind = kind, .set = set, .out1 = o1, .out2 = o2 });
        return @intCast(self.states.items.len - 1);
    }

    fn compList(self: *Nfa, n: ?*Node, next: u32) Allocator.Error!u32 {
        const node = n orelse return next;
        const rest = try self.compList(node.sib, next);
        return self.comp(node, rest);
    }

    fn compAlt(self: *Nfa, n: *Node, next: u32) Allocator.Error!u32 {
        if (n.sib == null) return self.comp(n, next);
        const rest = try self.compAlt(n.sib.?, next);
        const a = try self.comp(n, next);
        return self.add(1, zero4, a, rest);
    }

    fn comp(self: *Nfa, n: *Node, next: u32) Allocator.Error!u32 {
        if (n.kind == .chr) {
            return self.add(0, n.set, next, 0);
        }
        if (n.kind == .concat) {
            return self.compList(n.first, next);
        }
        if (n.kind == .alt) {
            return self.compAlt(n.first.?, next);
        }
        // rep
        const child = n.child.?;
        var cur: u32 = next;
        if (n.max == INF) {
            const s = try self.add(1, zero4, 0, next);
            const body = try self.comp(child, s);
            self.states.items[s].out1 = body;
            cur = s;
        } else {
            var k: u32 = 0;
            while (k < n.max - n.min) : (k += 1) {
                const sp = try self.add(1, zero4, 0, next);
                const body = try self.comp(child, cur);
                self.states.items[sp].out1 = body;
                cur = sp;
            }
        }
        var i: u32 = 0;
        while (i < n.min) : (i += 1) {
            cur = try self.comp(child, cur);
        }
        return cur;
    }
};

fn pushS(mark: []u32, stack: []u32, sp: *usize, gen: u32, s: u32) void {
    if (mark[s] != gen) {
        mark[s] = gen;
        stack[sp.*] = s;
        sp.* += 1;
    }
}

fn expand(states: []const State, mark: []u32, gen: u32, stack: []u32, out: []u32, cnt: *usize, start: u32) void {
    if (mark[start] == gen) return;
    var sp: usize = 0;
    pushS(mark, stack, &sp, gen, start);
    while (sp > 0) {
        sp -= 1;
        const t = stack[sp];
        const st = states[t];
        if (st.kind == 1) {
            pushS(mark, stack, &sp, gen, st.out1);
            pushS(mark, stack, &sp, gen, st.out2);
        } else {
            out[cnt.*] = t;
            cnt.* += 1;
        }
    }
}

fn runSubject(states: []const State, start: u32, subj: []const u8, mark: []u32, gen: *u32, stack: []u32, a: []u32, b: []u32) bool {
    var ca = a;
    var cb = b;
    var na: usize = 0;
    gen.* += 1;
    expand(states, mark, gen.*, stack, ca, &na, start);
    for (subj) |c| {
        if (na == 0) return false;
        gen.* += 1;
        var nb: usize = 0;
        for (ca[0..na]) |s| {
            const st = states[s];
            if (st.kind == 0 and inSet(st.set, c)) {
                expand(states, mark, gen.*, stack, cb, &nb, st.out1);
            }
        }
        const tmp = ca;
        ca = cb;
        cb = tmp;
        na = nb;
    }
    for (ca[0..na]) |s| {
        if (states[s].kind == 2) return true;
    }
    return false;
}

fn nextLine(d: []const u8, pos: *usize) []const u8 {
    const start = pos.*;
    var p = start;
    while (p < d.len and d[p] != '\n') p += 1;
    const line = d[start..p];
    pos.* = if (p < d.len) p + 1 else p;
    return line;
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;

    var data: std.ArrayList(u8) = .empty;
    defer data.deinit(gpa);
    var buf: [1 << 16]u8 = undefined;
    while (true) {
        const n = try std.posix.read(std.posix.STDIN_FILENO, &buf);
        if (n == 0) break;
        try data.appendSlice(gpa, buf[0..n]);
    }

    var out: std.ArrayList(u8) = .empty;
    defer out.deinit(gpa);

    const d = data.items;
    var pos: usize = 0;
    while (pos < d.len) {
        const pat = nextLine(d, &pos);
        const kline = nextLine(d, &pos);
        const k = std.fmt.parseInt(usize, kline, 10) catch 0;

        var arena = std.heap.ArenaAllocator.init(gpa);
        defer arena.deinit();
        var parser = Parser{ .pat = pat, .pos = 0, .a = arena.allocator() };
        var root: *Node = undefined;
        var valid = false;
        if (parser.parseAlt()) |r| {
            if (parser.pos == pat.len) {
                valid = true;
                root = r;
            }
        } else |err| switch (err) {
            error.Invalid => {},
            error.OutOfMemory => return err,
        }

        if (!valid) {
            try out.appendSlice(gpa, "INVALID\n");
            var i: usize = 0;
            while (i < k) : (i += 1) {
                _ = nextLine(d, &pos);
            }
            continue;
        }

        var nfa = Nfa{ .gpa = gpa };
        defer nfa.states.deinit(gpa);
        _ = try nfa.add(2, zero4, 0, 0);
        const start = try nfa.comp(root, 0);
        const N = nfa.states.items.len;

        const mark = try gpa.alloc(u32, N);
        defer gpa.free(mark);
        @memset(mark, 0);
        const stack = try gpa.alloc(u32, N);
        defer gpa.free(stack);
        const bufa = try gpa.alloc(u32, N);
        defer gpa.free(bufa);
        const bufb = try gpa.alloc(u32, N);
        defer gpa.free(bufb);
        var gen: u32 = 0;

        var i: usize = 0;
        while (i < k) : (i += 1) {
            const subj = nextLine(d, &pos);
            const ok = runSubject(nfa.states.items, start, subj, mark, &gen, stack, bufa, bufb);
            try out.appendSlice(gpa, if (ok) "YES\n" else "NO\n");
        }
    }

    try std.fs.File.stdout().writeAll(out.items);
}
```