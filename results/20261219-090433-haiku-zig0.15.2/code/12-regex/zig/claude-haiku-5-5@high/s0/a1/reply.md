## Approach

The program parses each pattern into an AST, compiles it to a small Pike-style instruction program, and simulates the program on each subject as a set of active states.

- **Parsing**: a recursive-descent parser follows the grammar (alternation, concatenation, stacked quantifiers, groups, classes, escapes). Any syntax or bound violation returns `Invalid`, which prints `INVALID` and skips the group's subject lines.
- **Compiling**: counted repetition is expanded inline. `X{m,n}` emits `m` required copies followed by `n-m` optional copies, all of whose skip-jumps go to the common end. `X*` becomes a split/jump loop, and `X+` is one copy followed by a star. Empty bodies are safe because the closure computation tracks visited states.
- **Matching**: a generation-stamped mark array makes each epsilon-closure step linear in the number of active states. A subject matches if a `MATCH` instruction is active after consuming all of its characters.
- **Cost**: each subject costs roughly `length × active states`, which the stated size bound keeps within limits.
- **Memory**: each group uses its own arena, freed after the group is processed.

I checked the parser against the sample input by hand (the `a+?`, `[^a-c]x{2,3}` and `a(b|c)*d` groups). I have not compiled or run the program.

```zig
const std = @import("std");

const PErr = error{ Invalid, OutOfMemory };

const K_SET: u8 = 0;
const K_EMPTY: u8 = 1;
const K_CONCAT: u8 = 2;
const K_ALT: u8 = 3;
const K_REP: u8 = 4;

const OP_CHAR: u8 = 0;
const OP_SPLIT: u8 = 1;
const OP_JMP: u8 = 2;
const OP_MATCH: u8 = 3;

const Node = struct {
    kind: u8,
    a: u32 = 0,
    b: u32 = 0,
    mn: u32 = 0,
    mx: i32 = 0,
    set: [4]u64 = .{ 0, 0, 0, 0 },
};

const Inst = struct {
    op: u8,
    x: u32 = 0,
    y: u32 = 0,
    set: [4]u64 = .{ 0, 0, 0, 0 },
};

fn isSpecial(c: u8) bool {
    return switch (c) {
        '\\', '.', '[', ']', '(', ')', '|', '*', '+', '?', '{', '}' => true,
        else => false,
    };
}

fn isEscapable(c: u8) bool {
    return isSpecial(c) or c == '^' or c == '-';
}

fn setBit(set: *[4]u64, c: u8) void {
    set[c >> 6] |= @as(u64, 1) << @as(u6, @intCast(c & 63));
}

fn hasBit(set: *const [4]u64, c: u8) bool {
    return ((set[c >> 6] >> @as(u6, @intCast(c & 63))) & 1) == 1;
}

const Parser = struct {
    alloc: std.mem.Allocator,
    src: []const u8,
    pos: usize = 0,
    nodes: std.ArrayList(Node) = .empty,

    fn add(self: *Parser, n: Node) PErr!u32 {
        try self.nodes.append(self.alloc, n);
        return @intCast(self.nodes.items.len - 1);
    }

    fn singleNode(self: *Parser, c: u8) PErr!u32 {
        var s = [4]u64{ 0, 0, 0, 0 };
        setBit(&s, c);
        return try self.add(.{ .kind = K_SET, .set = s });
    }

    fn parseRegex(self: *Parser) PErr!u32 {
        var left = try self.parseBranch();
        while (self.pos < self.src.len and self.src[self.pos] == '|') {
            self.pos += 1;
            const right = try self.parseBranch();
            left = try self.add(.{ .kind = K_ALT, .a = left, .b = right });
        }
        return left;
    }

    fn parseBranch(self: *Parser) PErr!u32 {
        var result: ?u32 = null;
        while (self.pos < self.src.len) {
            const c = self.src[self.pos];
            if (c == '|' or c == ')') break;
            var atom = try self.parseAtom();
            atom = try self.parseQuants(atom);
            if (result) |r| {
                result = try self.add(.{ .kind = K_CONCAT, .a = r, .b = atom });
            } else {
                result = atom;
            }
        }
        if (result) |r| return r;
        return try self.add(.{ .kind = K_EMPTY });
    }

    fn parseEscape(self: *Parser) PErr!u8 {
        // self.pos points at '\\'
        self.pos += 1;
        if (self.pos >= self.src.len) return error.Invalid;
        const e = self.src[self.pos];
        if (!isEscapable(e)) return error.Invalid;
        self.pos += 1;
        return e;
    }

    fn parseAtom(self: *Parser) PErr!u32 {
        const c = self.src[self.pos];
        if (c == '(') {
            self.pos += 1;
            const r = try self.parseRegex();
            if (self.pos >= self.src.len or self.src[self.pos] != ')') return error.Invalid;
            self.pos += 1;
            return r;
        }
        if (c == '.') {
            self.pos += 1;
            return try self.add(.{ .kind = K_SET, .set = .{ ~@as(u64, 0), ~@as(u64, 0), ~@as(u64, 0), ~@as(u64, 0) } });
        }
        if (c == '\\') {
            const e = try self.parseEscape();
            return try self.singleNode(e);
        }
        if (c == '[') return try self.parseClass();
        if (isSpecial(c)) return error.Invalid;
        self.pos += 1;
        return try self.singleNode(c);
    }

    fn parseNum(self: *Parser) PErr!u32 {
        var v: u32 = 0;
        var any = false;
        while (self.pos < self.src.len and self.src[self.pos] >= '0' and self.src[self.pos] <= '9') {
            const d: u32 = self.src[self.pos] - '0';
            v = @min(v * 10 + d, 1000);
            any = true;
            self.pos += 1;
        }
        if (!any) return error.Invalid;
        return v;
    }

    fn parseBrace(self: *Parser, mn: *u32, mx: *i32) PErr!void {
        self.pos += 1; // skip '{'
        const m = try self.parseNum();
        if (self.pos >= self.src.len) return error.Invalid;
        if (self.src[self.pos] == '}') {
            self.pos += 1;
            mn.* = m;
            mx.* = @intCast(m);
        } else if (self.src[self.pos] == ',') {
            self.pos += 1;
            if (self.pos >= self.src.len) return error.Invalid;
            if (self.src[self.pos] == '}') {
                self.pos += 1;
                mn.* = m;
                mx.* = -1;
            } else {
                const n = try self.parseNum();
                if (self.pos >= self.src.len or self.src[self.pos] != '}') return error.Invalid;
                self.pos += 1;
                if (m > n) return error.Invalid;
                mn.* = m;
                mx.* = @intCast(n);
            }
        } else {
            return error.Invalid;
        }
        if (mn.* > 100) return error.Invalid;
        if (mx.* > 100) return error.Invalid;
    }

    fn parseQuants(self: *Parser, atom: u32) PErr!u32 {
        var node = atom;
        while (self.pos < self.src.len) {
            const c = self.src[self.pos];
            var mn: u32 = 0;
            var mx: i32 = -1;
            if (c == '*') {
                self.pos += 1;
            } else if (c == '+') {
                mn = 1;
                self.pos += 1;
            } else if (c == '?') {
                mx = 1;
                self.pos += 1;
            } else if (c == '{') {
                try self.parseBrace(&mn, &mx);
            } else {
                break;
            }
            node = try self.add(.{ .kind = K_REP, .a = node, .mn = mn, .mx = mx });
        }
        return node;
    }

    fn classChar(self: *Parser) PErr!u8 {
        if (self.src[self.pos] == '\\') {
            return try self.parseEscape();
        }
        const c = self.src[self.pos];
        self.pos += 1;
        return c;
    }

    fn parseClass(self: *Parser) PErr!u32 {
        self.pos += 1; // skip '['
        var negate = false;
        if (self.pos < self.src.len and self.src[self.pos] == '^') {
            negate = true;
            self.pos += 1;
        }
        var set = [4]u64{ 0, 0, 0, 0 };
        var count: usize = 0;
        while (true) {
            if (self.pos >= self.src.len) return error.Invalid;
            if (self.src[self.pos] == ']') {
                self.pos += 1;
                break;
            }
            const x = try self.classChar();
            if (self.pos + 1 < self.src.len and self.src[self.pos] == '-' and self.src[self.pos + 1] != ']') {
                self.pos += 1;
                const y = try self.classChar();
                if (y < x) return error.Invalid;
                var c: u16 = x;
                while (c <= y) : (c += 1) {
                    setBit(&set, @intCast(c));
                }
            } else {
                setBit(&set, x);
            }
            count += 1;
        }
        if (count == 0) return error.Invalid;
        if (negate) {
            for (&set) |*w| w.* = ~w.*;
        }
        return try self.add(.{ .kind = K_SET, .set = set });
    }
};

const Gen = struct {
    alloc: std.mem.Allocator,
    nodes: []const Node,
    insts: std.ArrayList(Inst) = .empty,

    fn emit(self: *Gen, inst: Inst) PErr!u32 {
        try self.insts.append(self.alloc, inst);
        return @intCast(self.insts.items.len - 1);
    }

    fn len(self: *Gen) u32 {
        return @intCast(self.insts.items.len);
    }

    fn gen(self: *Gen, n: u32) PErr!void {
        const node = self.nodes[n];
        switch (node.kind) {
            K_SET => {
                _ = try self.emit(.{ .op = OP_CHAR, .set = node.set });
            },
            K_EMPTY => {},
            K_CONCAT => {
                try self.gen(node.a);
                try self.gen(node.b);
            },
            K_ALT => {
                const s = try self.emit(.{ .op = OP_SPLIT });
                try self.gen(node.a);
                const j = try self.emit(.{ .op = OP_JMP });
                const y = self.len();
                try self.gen(node.b);
                const end = self.len();
                self.insts.items[s].x = s + 1;
                self.insts.items[s].y = y;
                self.insts.items[j].x = end;
            },
            K_REP => {
                var i: u32 = 0;
                while (i < node.mn) : (i += 1) {
                    try self.gen(node.a);
                }
                if (node.mx < 0) {
                    const s = try self.emit(.{ .op = OP_SPLIT });
                    try self.gen(node.a);
                    _ = try self.emit(.{ .op = OP_JMP, .x = s });
                    const end = self.len();
                    self.insts.items[s].x = s + 1;
                    self.insts.items[s].y = end;
                } else {
                    const extra: u32 = @intCast(node.mx - @as(i32, @intCast(node.mn)));
                    var splits: std.ArrayList(u32) = .empty;
                    defer splits.deinit(self.alloc);
                    i = 0;
                    while (i < extra) : (i += 1) {
                        const s = try self.emit(.{ .op = OP_SPLIT });
                        try splits.append(self.alloc, s);
                        try self.gen(node.a);
                    }
                    const end = self.len();
                    for (splits.items) |s| {
                        self.insts.items[s].x = s + 1;
                        self.insts.items[s].y = end;
                    }
                }
            },
            else => unreachable,
        }
    }
};

const Matcher = struct {
    alloc: std.mem.Allocator,
    insts: []const Inst,
    mark: []u32,
    gen: u32 = 0,
    cur: std.ArrayList(u32) = .empty,
    nxt: std.ArrayList(u32) = .empty,
    stack: std.ArrayList(u32) = .empty,

    fn addThread(self: *Matcher, list: *std.ArrayList(u32), start: u32) PErr!void {
        self.stack.clearRetainingCapacity();
        try self.stack.append(self.alloc, start);
        while (self.stack.pop()) |pc| {
            if (self.mark[pc] == self.gen) continue;
            self.mark[pc] = self.gen;
            const ins = self.insts[pc];
            switch (ins.op) {
                OP_CHAR, OP_MATCH => try list.append(self.alloc, pc),
                OP_SPLIT => {
                    try self.stack.append(self.alloc, ins.y);
                    try self.stack.append(self.alloc, ins.x);
                },
                OP_JMP => try self.stack.append(self.alloc, ins.x),
                else => unreachable,
            }
        }
    }

    fn run(self: *Matcher, s: []const u8) PErr!bool {
        self.gen += 1;
        self.cur.clearRetainingCapacity();
        try self.addThread(&self.cur, 0);
        for (s) |c| {
            if (self.cur.items.len == 0) return false;
            self.gen += 1;
            self.nxt.clearRetainingCapacity();
            for (self.cur.items) |pc| {
                const ins = self.insts[pc];
                if (ins.op == OP_CHAR and hasBit(&ins.set, c)) {
                    try self.addThread(&self.nxt, pc + 1);
                }
            }
            std.mem.swap(std.ArrayList(u32), &self.cur, &self.nxt);
        }
        for (self.cur.items) |pc| {
            if (self.insts[pc].op == OP_MATCH) return true;
        }
        return false;
    }
};

fn nextLine(d: []const u8, pos: *usize) []const u8 {
    const start = pos.*;
    var end = start;
    while (end < d.len and d[end] != '\n') end += 1;
    pos.* = if (end < d.len) end + 1 else end;
    return d[start..end];
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;

    var data: std.ArrayList(u8) = .empty;
    var buf: [65536]u8 = undefined;
    const stdin = std.fs.File.stdin();
    while (true) {
        const n = try stdin.read(&buf);
        if (n == 0) break;
        try data.appendSlice(gpa, buf[0..n]);
    }
    const d = data.items;

    var out: std.ArrayList(u8) = .empty;

    var pos: usize = 0;
    while (pos < d.len) {
        var arena = std.heap.ArenaAllocator.init(gpa);
        defer arena.deinit();
        const alloc = arena.allocator();

        const pat = nextLine(d, &pos);
        const kl = nextLine(d, &pos);
        const k = std.fmt.parseInt(usize, kl, 10) catch 0;

        var parser = Parser{ .alloc = alloc, .src = pat };
        const root_opt: ?u32 = parser.parseRegex() catch null;
        var valid = false;
        var root: u32 = 0;
        if (root_opt) |r| {
            if (parser.pos == pat.len) {
                valid = true;
                root = r;
            }
        }

        if (!valid) {
            try out.appendSlice(gpa, "INVALID\n");
            var i: usize = 0;
            while (i < k) : (i += 1) {
                _ = nextLine(d, &pos);
            }
        } else {
            var g = Gen{ .alloc = alloc, .nodes = parser.nodes.items };
            try g.gen(root);
            _ = try g.emit(.{ .op = OP_MATCH });
            const insts = g.insts.items;
            const mark = try alloc.alloc(u32, insts.len);
            @memset(mark, 0);
            var m = Matcher{ .alloc = alloc, .insts = insts, .mark = mark };
            var i: usize = 0;
            while (i < k) : (i += 1) {
                const s = nextLine(d, &pos);
                const ok = try m.run(s);
                if (ok) {
                    try out.appendSlice(gpa, "YES\n");
                } else {
                    try out.appendSlice(gpa, "NO\n");
                }
            }
        }
    }

    try std.fs.File.stdout().writeAll(out.items);
}
```