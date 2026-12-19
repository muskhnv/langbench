const std = @import("std");

// Whole-string regex matcher: recursive-descent parser -> syntax tree -> Thompson NFA
// (bounded repetition expanded into copies) -> Pike-style simulation that tracks the set
// of live character states. O(states * length) per subject, no backtracking.

const max_count = 100;
const escapable = "\\.[]()|*+?{}^-";

/// A set of ASCII characters as a bitmask; bit c stands for character code c.
const CharSet = u128;

fn bit(c: u8) CharSet {
    return @as(CharSet, 1) << @intCast(c);
}

/// Every character a subject can contain (codes 32..126).
const printable: CharSet = blk: {
    var s: CharSet = 0;
    for (32..127) |c| s |= bit(c);
    break :blk s;
};

const Node = union(enum) {
    set: CharSet,
    cat: []const Node,
    alt: []const Node,
    rep: Rep,

    const Rep = struct { sub: *const Node, lo: u32, hi: ?u32 }; // hi null: no upper limit

    const empty: Node = .{ .cat = &.{} };

    /// Whether the node contains a character set; one without can only match "".
    fn hasChar(n: Node) bool {
        return switch (n) {
            .set => true,
            .cat, .alt => |kids| for (kids) |k| {
                if (k.hasChar()) break true;
            } else false,
            .rep => |r| r.sub.hasChar(),
        };
    }
};

const Error = error{ Invalid, OutOfMemory };

/// Builds the tree in an arena that the caller frees after the group.
const Parser = struct {
    p: []const u8,
    i: usize = 0,
    arena: std.mem.Allocator,

    fn peek(ps: *Parser) ?u8 {
        return if (ps.i < ps.p.len) ps.p[ps.i] else null;
    }

    fn eat(ps: *Parser, c: u8) bool {
        if (ps.peek() != c) return false;
        ps.i += 1;
        return true;
    }

    fn parse(ps: *Parser) Error!Node {
        const tree = try ps.alt();
        // Only an unmatched ')' stops alt() early.
        if (ps.i != ps.p.len) return error.Invalid;
        return tree;
    }

    fn alt(ps: *Parser) Error!Node {
        var branches: std.ArrayList(Node) = .empty;
        try branches.append(ps.arena, try ps.branch());
        while (ps.eat('|')) try branches.append(ps.arena, try ps.branch());
        return .{ .alt = branches.items };
    }

    fn branch(ps: *Parser) Error!Node {
        var pieces: std.ArrayList(Node) = .empty;
        while (ps.peek()) |c| {
            if (c == '|' or c == ')') break;
            try pieces.append(ps.arena, try ps.piece());
        }
        return .{ .cat = pieces.items };
    }

    fn piece(ps: *Parser) Error!Node {
        var node = try ps.atom();
        while (ps.peek()) |c| {
            if (std.mem.indexOfScalar(u8, "*+?{", c) == null) break;
            ps.i += 1;
            var lo: u32 = 0;
            var hi: ?u32 = null;
            switch (c) {
                '+' => lo = 1,
                '?' => hi = 1,
                '{' => try ps.bounds(&lo, &hi),
                else => {},
            }
            if (hi == 0 or !node.hasChar()) {
                node = Node.empty; // matches only the empty string
            } else {
                const sub = try ps.arena.create(Node);
                sub.* = node;
                node = .{ .rep = .{ .sub = sub, .lo = lo, .hi = hi } };
            }
        }
        return node;
    }

    /// Parses the rest of "{m}", "{m,}" or "{m,n}" after the '{'.
    fn bounds(ps: *Parser, lo: *u32, hi: *?u32) Error!void {
        lo.* = try ps.number();
        hi.* = lo.*;
        if (ps.eat(',')) {
            hi.* = if (ps.peek() == '}') null else try ps.number();
        }
        if (!ps.eat('}')) return error.Invalid;
        if (hi.*) |h| if (lo.* > h) return error.Invalid;
    }

    fn number(ps: *Parser) Error!u32 {
        const start = ps.i;
        var v: u32 = 0;
        while (ps.peek()) |c| {
            if (!std.ascii.isDigit(c)) break;
            // Clamp so that arbitrarily long numbers cannot overflow.
            v = @min(v * 10 + (c - '0'), max_count + 1);
            ps.i += 1;
        }
        if (ps.i == start or v > max_count) return error.Invalid;
        return v;
    }

    fn atom(ps: *Parser) Error!Node {
        // branch() only calls piece() when a character is left.
        const c = ps.p[ps.i];
        if (std.mem.indexOfScalar(u8, "*+?{}]", c) != null) {
            return error.Invalid; // nothing to repeat, or a stray closer
        }
        ps.i += 1;
        return switch (c) {
            '(' => {
                const node = try ps.alt();
                if (!ps.eat(')')) return error.Invalid;
                return node;
            },
            '.' => .{ .set = printable },
            '[' => ps.class(),
            '\\' => .{ .set = bit(try ps.escape()) },
            else => .{ .set = bit(c) },
        };
    }

    /// Reads the character after a backslash.
    fn escape(ps: *Parser) Error!u8 {
        const c = ps.peek() orelse return error.Invalid;
        if (std.mem.indexOfScalar(u8, escapable, c) == null) return error.Invalid;
        ps.i += 1;
        return c;
    }

    fn classChar(ps: *Parser) Error!u8 {
        const c = ps.p[ps.i];
        ps.i += 1;
        return if (c == '\\') ps.escape() else c;
    }

    fn class(ps: *Parser) Error!Node {
        const negated = ps.eat('^');
        var set: CharSet = 0;
        var items: usize = 0;
        while (true) : (items += 1) {
            const c = ps.peek() orelse return error.Invalid; // unterminated class
            if (c == ']') {
                ps.i += 1;
                break;
            }
            const lo = try ps.classChar();
            var hi = lo;
            if (ps.i + 1 < ps.p.len and ps.p[ps.i] == '-' and ps.p[ps.i + 1] != ']') {
                ps.i += 1;
                hi = try ps.classChar();
                if (lo > hi) return error.Invalid;
            }
            for (lo..@as(usize, hi) + 1) |x| set |= bit(@intCast(x));
        }
        if (items == 0) return error.Invalid;
        return .{ .set = if (negated) printable & ~set else set };
    }
};

// ---- NFA ----

const State = union(enum) {
    match,
    /// Consume one character of the set, then continue at `to`.
    char: struct { set: CharSet, to: u32 },
    /// Continue at both targets without consuming input.
    split: [2]u32,
};

const match_state: u32 = 0;

const Nfa = struct {
    states: std.ArrayList(State) = .empty,
    arena: std.mem.Allocator,

    fn add(a: *Nfa, s: State) !u32 {
        try a.states.append(a.arena, s);
        return @intCast(a.states.items.len - 1);
    }

    /// Builds the states for `node`, continuing at `next`; returns its entry state.
    fn comp(a: *Nfa, node: Node, next: u32) !u32 {
        switch (node) {
            .set => |set| return a.add(.{ .char = .{ .set = set, .to = next } }),
            .cat => |kids| {
                var s = next;
                var i = kids.len;
                while (i > 0) {
                    i -= 1;
                    s = try a.comp(kids[i], s);
                }
                return s;
            },
            .alt => |kids| {
                var s = try a.comp(kids[kids.len - 1], next);
                var i = kids.len - 1;
                while (i > 0) {
                    i -= 1;
                    const first = try a.comp(kids[i], next);
                    s = try a.add(.{ .split = .{ first, s } });
                }
                return s;
            },
            .rep => |r| {
                var s = next;
                if (r.hi) |hi| {
                    // hi - lo optional copies: X? X? ... X?
                    for (r.lo..hi) |_| {
                        const body = try a.comp(r.sub.*, s);
                        s = try a.add(.{ .split = .{ body, s } });
                    }
                } else {
                    const loop = try a.add(.{ .split = .{ match_state, next } }); // patched below
                    const body = try a.comp(r.sub.*, loop);
                    a.states.items[loop] = .{ .split = .{ body, next } };
                    s = loop;
                }
                for (0..r.lo) |_| s = try a.comp(r.sub.*, s);
                return s;
            },
        }
    }
};

/// Simulates the NFA, keeping the live character states for each position.
const Matcher = struct {
    states: []const State,
    start: u32,
    /// mark[s] == generation: s was already reached at the current position.
    mark: []u64,
    generation: u64 = 0,
    cur: std.ArrayList(u32) = .empty,
    next: std.ArrayList(u32) = .empty,
    stack: std.ArrayList(u32) = .empty,
    arena: std.mem.Allocator,

    /// Adds every character or match state reachable from `start` without consuming input.
    fn closure(m: *Matcher, start: u32, list: *std.ArrayList(u32)) !void {
        try m.stack.append(m.arena, start);
        while (m.stack.pop()) |s| {
            if (m.mark[s] == m.generation) continue;
            m.mark[s] = m.generation;
            switch (m.states[s]) {
                .split => |t| try m.stack.appendSlice(m.arena, &.{ t[1], t[0] }),
                else => try list.append(m.arena, s),
            }
        }
    }

    fn matches(m: *Matcher, subject: []const u8) !bool {
        m.generation += 1;
        m.cur.clearRetainingCapacity();
        try m.closure(m.start, &m.cur);
        for (subject) |c| {
            if (m.cur.items.len == 0) break;
            m.generation += 1;
            m.next.clearRetainingCapacity();
            for (m.cur.items) |s| switch (m.states[s]) {
                .char => |ch| if (ch.set & bit(c) != 0) try m.closure(ch.to, &m.next),
                else => {},
            };
            std.mem.swap(std.ArrayList(u32), &m.cur, &m.next);
        }
        return std.mem.indexOfScalar(u32, m.cur.items, match_state) != null;
    }
};

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.gpa;

    var in_buf: [64 * 1024]u8 = undefined;
    var stdin = std.Io.File.stdin().reader(io, &in_buf);
    const data = try stdin.interface.allocRemaining(gpa, .unlimited);
    defer gpa.free(data);

    var out_buf: [64 * 1024]u8 = undefined;
    var stdout = std.Io.File.stdout().writer(io, &out_buf);
    const w = &stdout.interface;

    // Everything built for one group lives in this arena and is dropped afterwards.
    var arena_state = std.heap.ArenaAllocator.init(gpa);
    defer arena_state.deinit();

    const body = if (data.len > 0 and data[data.len - 1] == '\n') data[0 .. data.len - 1] else data;
    var lines = std.mem.splitScalar(u8, body, '\n');
    while (lines.next()) |pattern| {
        _ = arena_state.reset(.retain_capacity);
        const arena = arena_state.allocator();
        const k_line = lines.next() orelse break; // empty input: no groups
        const k = try std.fmt.parseInt(usize, k_line, 10);

        var parser: Parser = .{ .p = pattern, .arena = arena };
        const tree = parser.parse() catch |err| switch (err) {
            error.Invalid => {
                for (0..k) |_| _ = lines.next();
                try w.writeAll("INVALID\n");
                continue;
            },
            else => return err,
        };

        var nfa: Nfa = .{ .arena = arena };
        try nfa.states.append(arena, .match);
        const start = try nfa.comp(tree, match_state);

        const mark = try arena.alloc(u64, nfa.states.items.len);
        @memset(mark, 0);
        var m: Matcher = .{ .states = nfa.states.items, .start = start, .mark = mark, .arena = arena };
        for (0..k) |_| {
            const ok = try m.matches(lines.next().?);
            try w.writeAll(if (ok) "YES\n" else "NO\n");
        }
    }
    try w.flush();
}
