```zig
const std = @import("std");

const PErr = error{ Invalid, OutOfMemory };
const INF: u32 = std.math.maxInt(u32);
const ALL: [4]u64 = .{ std.math.maxInt(u64), std.math.maxInt(u64), std.math.maxInt(u64), std.math.maxInt(u64) };
const ESC = "\\.[]()|*+?{}^-";

const NK = enum { lit, empty, cat, alt, rep };

const Node = struct {
    kind: NK,
    a: u32 = 0,
    b: u32 = 0,
    min: u32 = 0,
    max: u32 = 0,
    set: [4]u64 = .{ 0, 0, 0, 0 },
};

const Op = enum { char, split, match };

const State = struct {
    op: Op,
    out1: u32 = 0,
    out2: u32 = 0,
    set: [4]u64 = .{ 0, 0, 0, 0 },
    mark: u32 = 0,
};

fn setBit(s: *[4]u64, c: u8) void {
    s[c >> 6] |= @as(u64, 1) << @as(u6, @intCast(c & 63));
}

const Ctx = struct {
    gpa: std.mem.Allocator,
    nodes: std.ArrayList(Node) = .empty,
    states: std.ArrayList(State) = .empty,
    clist: std.ArrayList(u32) = .empty,
    nlist: std.ArrayList(u32) = .empty,
    stack: std.ArrayList(u32) = .empty,
    gen: u32 = 0,
    p: []const u8 = &.{},
    pos: usize = 0,

    fn addNode(self: *Ctx, n: Node) PErr!u32 {
        try self.nodes.append(self.gpa, n);
        return @intCast(self.nodes.items.len - 1);
    }

    fn addState(self: *Ctx, s: State) PErr!u32 {
        try self.states.append(self.gpa, s);
        return @intCast(self.states.items.len - 1);
    }

    fn isAt(self: *Ctx, c: u8) bool {
        return self.pos < self.p.len and self.p[self.pos] == c;
    }

    fn litNode(self: *Ctx, c: u8) PErr!u32 {
        var s = [4]u64{ 0, 0, 0, 0 };
        setBit(&s, c);
        return self.addNode(.{ .kind = .lit, .set = s });
    }

    fn readEscape(self: *Ctx) PErr!u8 {
        if (self.pos + 1 >= self.p.len) return error.Invalid;
        const c2 = self.p[self.pos + 1];
        if (std.mem.indexOfScalar(u8, ESC, c2) == null) return error.Invalid;
        self.pos += 2;
        return c2;
    }

    fn classChar(self: *Ctx) PErr!u8 {
        if (self.pos >= self.p.len) return error.Invalid;
        if (self.p[self.pos] == '\\') return self.readEscape();
        const c = self.p[self.pos];
        self.pos += 1;
        return c;
    }

    fn parseClass(self: *Ctx) PErr!u32 {
        self.pos += 1;
        var negate = false;
        if (self.isAt('^')) {
            negate = true;
            self.pos += 1;
        }
        var set = [4]u64{ 0, 0, 0, 0 };
        var count: usize = 0;
        while (true) {
            if (self.pos >= self.p.len) return error.Invalid;
            if (self.p[self.pos] == ']') {
                if (count == 0) return error.Invalid;
                self.pos += 1;
                break;
            }
            const x = try self.classChar();
            if (self.pos + 1 < self.p.len and self.p[self.pos] == '-' and self.p[self.pos + 1] != ']') {
                self.pos += 1;
                const y = try self.classChar();
                if (x > y) return error.Invalid;
                var c: u16 = x;
                while (c <= y) : (c += 1) {
                    setBit(&set, @intCast(c));
                }
            } else {
                setBit(&set, x);
            }
            count += 1;
        }
        if (negate) {
            for (&set) |*w| w.* = ~w.*;
        }
        return self.addNode(.{ .kind = .lit, .set = set });
    }

    fn parseNum(self: *Ctx) PErr!u32 {
        var v: u32 = 0;
        var any = false;
        while (self.pos < self.p.len and self.p[self.pos] >= '0' and self.p[self.pos] <= '9') : (self.pos += 1) {
            any = true;
            if (v < 1_000_000) v = v * 10 + (self.p[self.pos] - '0');
        }
        if (!any) return error.Invalid;
        return v;
    }

    fn parseQuant(self: *Ctx) PErr![2]u32 {
        const c = self.p[self.pos];
        self.pos += 1;
        switch (c) {
            '*' => return .{ 0, INF },
            '+' => return .{ 1, INF },
            '?' => return .{ 0, 1 },
            else => {},
        }
        const m = try self.parseNum();
        if (m > 100) return error.Invalid;
        if (self.isAt('}')) {
            self.pos += 1;
            return .{ m, m };
        }
        if (!self.isAt(',')) return error.Invalid;
        self.pos += 1;
        if (self.isAt('}')) {
            self.pos += 1;
            return .{ m, INF };
        }
        const n = try self.parseNum();
        if (n > 100 or n < m) return error.Invalid;
        if (!self.isAt('}')) return error.Invalid;
        self.pos += 1;
        return .{ m, n };
    }

    fn parseAtom(self: *Ctx) PErr!u32 {
        const c = self.p[self.pos];
        switch (c) {
            '(' => {
                self.pos += 1;
                const r = try self.parseRegex();
                if (!self.isAt(')')) return error.Invalid;
                self.pos += 1;
                return r;
            },
            '.' => {
                self.pos += 1;
                return self.addNode(.{ .kind = .lit, .set = ALL });
            },
            '\\' => {
                const e = try self.readEscape();
                return self.litNode(e);
            },
            '[' => return self.parseClass(),
            '*', '+', '?', '{', '}', ']', ')', '|' => return error.Invalid,
            else => {
                self.pos += 1;
                return self.litNode(c);
            },
        }
    }

    fn parsePiece(self: *Ctx) PErr!u32 {
        var atom = try self.parseAtom();
        while (self.pos < self.p.len) {
            const c = self.p[self.pos];
            if (c != '*' and c != '+' and c != '?' and c != '{') break;
            const q = try self.parseQuant();
            atom = try self.addNode(.{ .kind = .rep, .a = atom, .min = q[0], .max = q[1] });
        }
        return atom;
    }

    fn parseBranch(self: *Ctx) PErr!u32 {
        var cur: ?u32 = null;
        while (self.pos < self.p.len) {
            const c = self.p[self.pos];
            if (c == '|' or c == ')') break;
            const piece = try self.parsePiece();
            if (cur) |l| {
                cur = try self.addNode(.{ .kind = .cat, .a = l, .b = piece });
            } else {
                cur = piece;
            }
        }
        if (cur) |l| return l;
        return self.addNode(.{ .kind = .empty });
    }

    fn parseRegex(self: *Ctx) PErr!u32 {
        var left = try self.parseBranch();
        while (self.isAt('|')) {
            self.pos += 1;
            const right = try self.parseBranch();
            left = try self.addNode(.{ .kind = .alt, .a = left, .b = right });
        }
        return left;
    }

    fn comp(self: *Ctx, n: u32, next: u32) PErr!u32 {
        const nd = self.nodes.items[n];
        switch (nd.kind) {
            .lit => return self.addState(.{ .op = .char, .out1 = next, .set = nd.set }),
            .empty => return next,
            .cat => {
                const s2 = try self.comp(nd.b, next);
                return self.comp(nd.a, s2);
            },
            .alt => {
                const sa = try self.comp(nd.a, next);
                const sb = try self.comp(nd.b, next);
                return self.addState(.{ .op = .split, .out1 = sa, .out2 = sb });
            },
            .rep => {
                var cur = next;
                if (nd.max == INF) {
                    const s = try self.addState(.{ .op = .split, .out1 = 0, .out2 = next });
                    const body = try self.comp(nd.a, s);
                    self.states.items[s].out1 = body;
                    cur = s;
                } else {
                    var i: u32 = 0;
                    while (i < nd.max - nd.min) : (i += 1) {
                        const body = try self.comp(nd.a, cur);
                        cur = try self.addState(.{ .op = .split, .out1 = body, .out2 = cur });
                    }
                }
                var j: u32 = 0;
                while (j < nd.min) : (j += 1) {
                    cur = try self.comp(nd.a, cur);
                }
                return cur;
            },
        }
    }
};

fn compilePattern(ctx: *Ctx, pat: []const u8) PErr!u32 {
    ctx.nodes.items.len = 0;
    ctx.states.items.len = 0;
    ctx.p = pat;
    ctx.pos = 0;
    const root = try ctx.parseRegex();
    if (ctx.pos != pat.len) return error.Invalid;
    const m = try ctx.addState(.{ .op = .match });
    return ctx.comp(root, m);
}

fn addClosure(ctx: *Ctx, start: u32, list: *std.ArrayList(u32)) PErr!void {
    try ctx.stack.append(ctx.gpa, start);
    while (ctx.stack.items.len > 0) {
        const s = ctx.stack.pop().?;
        const st = &ctx.states.items[s];
        if (st.mark == ctx.gen) continue;
        st.mark = ctx.gen;
        switch (st.op) {
            .split => {
                try ctx.stack.append(ctx.gpa, st.out2);
                try ctx.stack.append(ctx.gpa, st.out1);
            },
            .char, .match => try list.append(ctx.gpa, s),
        }
    }
}

fn matches(ctx: *Ctx, subj: []const u8, start: u32) PErr!bool {
    ctx.gen += 1;
    ctx.clist.items.len = 0;
    try addClosure(ctx, start, &ctx.clist);
    for (subj) |c| {
        ctx.gen += 1;
        ctx.nlist.items.len = 0;
        for (ctx.clist.items) |s| {
            const st = ctx.states.items[s];
            if (st.op == .char) {
                const sh: u6 = @intCast(c & 63);
                if (((st.set[c >> 6] >> sh) & 1) == 1) {
                    try addClosure(ctx, st.out1, &ctx.nlist);
                }
            }
        }
        std.mem.swap(std.ArrayList(u32), &ctx.clist, &ctx.nlist);
        if (ctx.clist.items.len == 0) return false;
    }
    for (ctx.clist.items) |s| {
        if (ctx.states.items[s].op == .match) return true;
    }
    return false;
}

fn nextLine(input: []const u8, lp: *usize) ?[]const u8 {
    if (lp.* >= input.len) return null;
    const start = lp.*;
    var end = start;
    while (end < input.len and input[end] != '\n') end += 1;
    lp.* = if (end < input.len) end + 1 else end;
    var line = input[start..end];
    if (line.len > 0 and line[line.len - 1] == '\r') line = line[0 .. line.len - 1];
    return line;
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

    var ctx: Ctx = .{ .gpa = gpa };
    var lp: usize = 0;
    while (true) {
        const pat = nextLine(input, &lp) orelse break;
        const kl = nextLine(input, &lp) orelse "0";
        const k = std.fmt.parseInt(usize, std.mem.trim(u8, kl, " \t\r"), 10) catch 0;

        const start_opt: ?u32 = compilePattern(&ctx, pat) catch |err| switch (err) {
            error.Invalid => null,
            error.OutOfMemory => return err,
        };

        if (start_opt) |start| {
            var i: usize = 0;
            while (i < k) : (i += 1) {
                const subj = nextLine(input, &lp) orelse "";
                const ok = try matches(&ctx, subj, start);
                try out.writeAll(if (ok) "YES\n" else "NO\n");
            }
        } else {
            try out.writeAll("INVALID\n");
            var i: usize = 0;
            while (i < k) : (i += 1) {
                _ = nextLine(input, &lp);
            }
        }
    }
    try out.flush();
}
```