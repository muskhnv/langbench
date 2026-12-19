```zig
const std = @import("std");

const INF: u32 = std.math.maxInt(u32);

const Kind = enum { empty, set, concat, alt, rep };

const Node = struct {
    kind: Kind,
    set: u256 = 0,
    a: ?*Node = null,
    b: ?*Node = null,
    min: u32 = 0,
    max: u32 = 0,
};

const PErr = error{ Invalid, OutOfMemory };

fn isEsc(c: u8) bool {
    return std.mem.indexOfScalar(u8, "\\.[]()|*+?{}^-", c) != null;
}

const Parser = struct {
    s: []const u8,
    pos: usize = 0,
    alloc: std.mem.Allocator,

    fn mk(self: *Parser, n: Node) PErr!*Node {
        const p = try self.alloc.create(Node);
        p.* = n;
        return p;
    }

    fn peekIs(self: *Parser, c: u8) bool {
        return self.pos < self.s.len and self.s[self.pos] == c;
    }

    fn parseNum(self: *Parser) ?u32 {
        const start = self.pos;
        var val: u32 = 0;
        while (self.pos < self.s.len and self.s[self.pos] >= '0' and self.s[self.pos] <= '9') {
            const d: u32 = self.s[self.pos] - '0';
            val = @min(val * 10 + d, 100000);
            self.pos += 1;
        }
        if (self.pos == start) return null;
        return val;
    }

    fn parseRegex(self: *Parser) PErr!*Node {
        var left = try self.parseBranch();
        while (self.peekIs('|')) {
            self.pos += 1;
            const right = try self.parseBranch();
            left = try self.mk(.{ .kind = .alt, .a = left, .b = right });
        }
        return left;
    }

    fn parseBranch(self: *Parser) PErr!*Node {
        var cur: ?*Node = null;
        while (self.pos < self.s.len and self.s[self.pos] != '|' and self.s[self.pos] != ')') {
            const p = try self.parsePiece();
            if (cur) |c| {
                cur = try self.mk(.{ .kind = .concat, .a = c, .b = p });
            } else {
                cur = p;
            }
        }
        if (cur) |c| return c;
        return self.mk(.{ .kind = .empty });
    }

    fn parsePiece(self: *Parser) PErr!*Node {
        var atom = try self.parseAtom();
        q: while (self.pos < self.s.len) {
            const c = self.s[self.pos];
            switch (c) {
                '*' => {
                    self.pos += 1;
                    atom = try self.mk(.{ .kind = .rep, .a = atom, .min = 0, .max = INF });
                },
                '+' => {
                    self.pos += 1;
                    atom = try self.mk(.{ .kind = .rep, .a = atom, .min = 1, .max = INF });
                },
                '?' => {
                    self.pos += 1;
                    atom = try self.mk(.{ .kind = .rep, .a = atom, .min = 0, .max = 1 });
                },
                '{' => {
                    self.pos += 1;
                    const mn = self.parseNum() orelse return error.Invalid;
                    var mx: u32 = 0;
                    if (self.peekIs('}')) {
                        self.pos += 1;
                        mx = mn;
                    } else if (self.peekIs(',')) {
                        self.pos += 1;
                        if (self.peekIs('}')) {
                            self.pos += 1;
                            mx = INF;
                        } else {
                            mx = self.parseNum() orelse return error.Invalid;
                            if (!self.peekIs('}')) return error.Invalid;
                            self.pos += 1;
                            if (mx < mn) return error.Invalid;
                        }
                    } else {
                        return error.Invalid;
                    }
                    if (mn > 100) return error.Invalid;
                    if (mx != INF and mx > 100) return error.Invalid;
                    atom = try self.mk(.{ .kind = .rep, .a = atom, .min = mn, .max = mx });
                },
                else => break :q,
            }
        }
        return atom;
    }

    fn parseAtom(self: *Parser) PErr!*Node {
        const c = self.s[self.pos];
        switch (c) {
            '(' => {
                self.pos += 1;
                const r = try self.parseRegex();
                if (!self.peekIs(')')) return error.Invalid;
                self.pos += 1;
                return r;
            },
            '.' => {
                self.pos += 1;
                return self.mk(.{ .kind = .set, .set = ~@as(u256, 0) });
            },
            '\\' => {
                if (self.pos + 1 >= self.s.len or !isEsc(self.s[self.pos + 1])) return error.Invalid;
                const ch = self.s[self.pos + 1];
                self.pos += 2;
                return self.mk(.{ .kind = .set, .set = @as(u256, 1) << @as(u8, ch) });
            },
            '[' => return self.parseClass(),
            '*', '+', '?', '{', '}', ']' => return error.Invalid,
            else => {
                self.pos += 1;
                return self.mk(.{ .kind = .set, .set = @as(u256, 1) << @as(u8, c) });
            },
        }
    }

    fn parseClass(self: *Parser) PErr!*Node {
        const s = self.s;
        self.pos += 1;
        var neg = false;
        if (self.peekIs('^')) {
            neg = true;
            self.pos += 1;
        }
        var mask: u256 = 0;
        var count: usize = 0;
        while (true) {
            if (self.pos >= s.len) return error.Invalid;
            const c = s[self.pos];
            if (c == ']') {
                self.pos += 1;
                break;
            }
            var x: u8 = undefined;
            if (c == '\\') {
                if (self.pos + 1 >= s.len or !isEsc(s[self.pos + 1])) return error.Invalid;
                x = s[self.pos + 1];
                self.pos += 2;
            } else {
                x = c;
                self.pos += 1;
            }
            var y: u8 = x;
            if (self.pos + 1 < s.len and s[self.pos] == '-' and s[self.pos + 1] != ']') {
                self.pos += 1;
                const c2 = s[self.pos];
                if (c2 == '\\') {
                    if (self.pos + 1 >= s.len or !isEsc(s[self.pos + 1])) return error.Invalid;
                    y = s[self.pos + 1];
                    self.pos += 2;
                } else {
                    y = c2;
                    self.pos += 1;
                }
                if (x > y) return error.Invalid;
            }
            var ch: u16 = x;
            while (ch <= y) : (ch += 1) {
                mask |= @as(u256, 1) << @as(u8, @intCast(ch));
            }
            count += 1;
        }
        if (count == 0) return error.Invalid;
        if (neg) mask = ~mask;
        return self.mk(.{ .kind = .set, .set = mask });
    }
};

const Inst = struct {
    kind: u8, // 0 CHAR, 1 SPLIT, 2 JMP, 3 MATCH
    set: u256 = 0,
    x: u32 = 0,
    y: u32 = 0,
};

const Comp = struct {
    prog: std.ArrayList(Inst) = .empty,
    alloc: std.mem.Allocator,

    fn add(self: *Comp, inst: Inst) !u32 {
        try self.prog.append(self.alloc, inst);
        return @intCast(self.prog.items.len - 1);
    }

    fn emit(self: *Comp, n: *Node) error{OutOfMemory}!void {
        switch (n.kind) {
            .empty => {},
            .set => {
                _ = try self.add(.{ .kind = 0, .set = n.set });
            },
            .concat => {
                try self.emit(n.a.?);
                try self.emit(n.b.?);
            },
            .alt => {
                const s = try self.add(.{ .kind = 1 });
                try self.emit(n.a.?);
                const j = try self.add(.{ .kind = 2 });
                self.prog.items[s].x = s + 1;
                self.prog.items[s].y = @intCast(self.prog.items.len);
                try self.emit(n.b.?);
                self.prog.items[j].x = @intCast(self.prog.items.len);
            },
            .rep => {
                const child = n.a.?;
                var i: u32 = 0;
                while (i < n.min) : (i += 1) {
                    try self.emit(child);
                }
                if (n.max == INF) {
                    const l1 = try self.add(.{ .kind = 1 });
                    try self.emit(child);
                    _ = try self.add(.{ .kind = 2, .x = l1 });
                    self.prog.items[l1].x = l1 + 1;
                    self.prog.items[l1].y = @intCast(self.prog.items.len);
                } else {
                    var k: u32 = n.min;
                    while (k < n.max) : (k += 1) {
                        const s = try self.add(.{ .kind = 1 });
                        try self.emit(child);
                        self.prog.items[s].x = s + 1;
                        self.prog.items[s].y = @intCast(self.prog.items.len);
                    }
                }
            },
        }
    }
};

fn closure(prog: []const Inst, marks: []u32, gen: u32, stack: []u32, start: u32, list: []u32, n0: usize) usize {
    var n = n0;
    var sp: usize = 0;
    if (marks[start] != gen) {
        marks[start] = gen;
        stack[sp] = start;
        sp += 1;
    }
    while (sp > 0) {
        sp -= 1;
        const pc = stack[sp];
        const ins = prog[pc];
        switch (ins.kind) {
            1 => {
                const t1 = ins.x;
                const t2 = ins.y;
                if (marks[t1] != gen) {
                    marks[t1] = gen;
                    stack[sp] = t1;
                    sp += 1;
                }
                if (marks[t2] != gen) {
                    marks[t2] = gen;
                    stack[sp] = t2;
                    sp += 1;
                }
            },
            2 => {
                const t = ins.x;
                if (marks[t] != gen) {
                    marks[t] = gen;
                    stack[sp] = t;
                    sp += 1;
                }
            },
            else => {
                list[n] = pc;
                n += 1;
            },
        }
    }
    return n;
}

fn nextLine(input: []const u8, pos: *usize) ?[]const u8 {
    if (pos.* >= input.len) return null;
    const start = pos.*;
    var end = start;
    while (end < input.len and input[end] != '\n') end += 1;
    var line = input[start..end];
    pos.* = if (end < input.len) end + 1 else end;
    if (line.len > 0 and line[line.len - 1] == '\r') line = line[0 .. line.len - 1];
    return line;
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;
    const input = try std.fs.File.stdin().readToEndAlloc(gpa, 1 << 28);
    var out: std.ArrayList(u8) = .empty;

    var pos: usize = 0;
    while (true) {
        const pat = nextLine(input, &pos) orelse break;
        const kl = nextLine(input, &pos) orelse break;
        const k = std.fmt.parseInt(usize, kl, 10) catch 0;

        var arena = std.heap.ArenaAllocator.init(gpa);
        defer arena.deinit();
        const alloc = arena.allocator();

        var parser = Parser{ .s = pat, .alloc = alloc };
        const root: ?*Node = parser.parseRegex() catch null;
        if (root == null or parser.pos != pat.len) {
            try out.appendSlice(gpa, "INVALID\n");
            var i: usize = 0;
            while (i < k) : (i += 1) {
                _ = nextLine(input, &pos);
            }
            continue;
        }

        var comp = Comp{ .alloc = alloc };
        try comp.emit(root.?);
        _ = try comp.add(.{ .kind = 3 });
        const prog = comp.prog.items;
        const P = prog.len;

        const marks = try alloc.alloc(u32, P);
        @memset(marks, 0);
        const stack = try alloc.alloc(u32, P);
        var bufA = try alloc.alloc(u32, P);
        var bufB = try alloc.alloc(u32, P);
        var gen: u32 = 0;

        var i: usize = 0;
        while (i < k) : (i += 1) {
            const subj = nextLine(input, &pos) orelse "";
            gen += 1;
            var cur = bufA;
            var nxt = bufB;
            var cn = closure(prog, marks, gen, stack, 0, cur, 0);
            for (subj) |c| {
                if (cn == 0) break;
                gen += 1;
                var nn: usize = 0;
                for (cur[0..cn]) |pc| {
                    const ins = prog[pc];
                    if (ins.kind == 0 and ((ins.set >> @as(u8, c)) & 1) == 1) {
                        nn = closure(prog, marks, gen, stack, pc + 1, nxt, nn);
                    }
                }
                const tmp = cur;
                cur = nxt;
                nxt = tmp;
                cn = nn;
            }
            var acc = false;
            for (cur[0..cn]) |pc| {
                if (prog[pc].kind == 3) {
                    acc = true;
                }
            }
            if (acc) {
                try out.appendSlice(gpa, "YES\n");
            } else {
                try out.appendSlice(gpa, "NO\n");
            }
        }
        bufA = cur_dummy_fix(bufA);
        bufB = bufB;
    }

    try std.fs.File.stdout().writeAll(out.items);
}

fn cur_dummy_fix(x: []u32) []u32 {
    return x;
}
```