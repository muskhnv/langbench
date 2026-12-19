```zig
const std = @import("std");
const Alloc = std.mem.Allocator;
const Err = error{ Syntax, OutOfMemory };

const Node = union(enum) {
    object: []Member,
    array: []Node,
    string: []const u8,
    number: []const u8,
    lit: []const u8,
};

const Member = struct {
    key: []const u8,
    off: usize,
    val: Node,
};

fn hexVal(c: u8) ?u32 {
    if (c >= '0' and c <= '9') return @as(u32, c - '0');
    if (c >= 'a' and c <= 'f') return @as(u32, c - 'a') + 10;
    if (c >= 'A' and c <= 'F') return @as(u32, c - 'A') + 10;
    return null;
}

fn lessMember(_: void, a: Member, b: Member) bool {
    const o = std.mem.order(u8, a.key, b.key);
    if (o != .eq) return o == .lt;
    return a.off < b.off;
}

const Parser = struct {
    s: []const u8,
    pos: usize = 0,
    err_pos: usize = 0,
    alloc: Alloc,
    min_surr: ?usize = null,
    dup_off: ?usize = null,
    dup_key: []const u8 = "",

    fn fail(self: *Parser) error{Syntax} {
        self.err_pos = self.pos;
        return error.Syntax;
    }

    fn skipWs(self: *Parser) void {
        while (self.pos < self.s.len) {
            const c = self.s[self.pos];
            if (c == ' ' or c == '\t' or c == '\n') {
                self.pos += 1;
            } else break;
        }
    }

    fn parseTop(self: *Parser) Err!Node {
        self.skipWs();
        const v = try self.parseValue();
        self.skipWs();
        if (self.pos != self.s.len) return self.fail();
        return v;
    }

    fn parseValue(self: *Parser) Err!Node {
        if (self.pos >= self.s.len) return self.fail();
        const c = self.s[self.pos];
        switch (c) {
            '{' => return self.parseObject(),
            '[' => return self.parseArray(),
            '"' => return .{ .string = try self.parseString() },
            '-', '0'...'9' => return self.parseNumber(),
            't' => return self.parseLit("true"),
            'f' => return self.parseLit("false"),
            'n' => return self.parseLit("null"),
            else => return self.fail(),
        }
    }

    fn parseLit(self: *Parser, word: []const u8) Err!Node {
        for (word) |w| {
            if (self.pos >= self.s.len or self.s[self.pos] != w) return self.fail();
            self.pos += 1;
        }
        return .{ .lit = word };
    }

    fn parseNumber(self: *Parser) Err!Node {
        const s = self.s;
        const start = self.pos;
        if (s[self.pos] == '-') self.pos += 1;
        if (self.pos >= s.len) return self.fail();
        if (s[self.pos] == '0') {
            self.pos += 1;
        } else if (s[self.pos] >= '1' and s[self.pos] <= '9') {
            while (self.pos < s.len and s[self.pos] >= '0' and s[self.pos] <= '9') self.pos += 1;
        } else {
            return self.fail();
        }
        if (self.pos < s.len and s[self.pos] == '.') {
            self.pos += 1;
            if (!(self.pos < s.len and s[self.pos] >= '0' and s[self.pos] <= '9')) return self.fail();
            while (self.pos < s.len and s[self.pos] >= '0' and s[self.pos] <= '9') self.pos += 1;
        }
        if (self.pos < s.len and (s[self.pos] == 'e' or s[self.pos] == 'E')) {
            self.pos += 1;
            if (self.pos < s.len and (s[self.pos] == '+' or s[self.pos] == '-')) self.pos += 1;
            if (!(self.pos < s.len and s[self.pos] >= '0' and s[self.pos] <= '9')) return self.fail();
            while (self.pos < s.len and s[self.pos] >= '0' and s[self.pos] <= '9') self.pos += 1;
        }
        return .{ .number = s[start..self.pos] };
    }

    fn hex4(self: *Parser) Err!u32 {
        var v: u32 = 0;
        var i: usize = 0;
        while (i < 4) : (i += 1) {
            if (self.pos >= self.s.len) return self.fail();
            const h = hexVal(self.s[self.pos]) orelse return self.fail();
            v = v * 16 + h;
            self.pos += 1;
        }
        return v;
    }

    fn peekLowEscape(self: *Parser) ?u32 {
        const s = self.s;
        const p = self.pos;
        if (p + 6 > s.len) return null;
        if (s[p] != '\\' or s[p + 1] != 'u') return null;
        var v: u32 = 0;
        for (s[p + 2 .. p + 6]) |c| {
            const h = hexVal(c) orelse return null;
            v = v * 16 + h;
        }
        if (v >= 0xDC00 and v <= 0xDFFF) return v;
        return null;
    }

    fn noteSurr(self: *Parser, off: usize) void {
        if (self.min_surr == null or off < self.min_surr.?) self.min_surr = off;
    }

    fn encodeCp(self: *Parser, buf: *std.ArrayList(u8), cp: u32) Err!void {
        const a = self.alloc;
        if (cp < 0x80) {
            try buf.append(a, @intCast(cp));
        } else if (cp < 0x800) {
            try buf.append(a, @intCast(0xC0 | (cp >> 6)));
            try buf.append(a, @intCast(0x80 | (cp & 0x3F)));
        } else if (cp < 0x10000) {
            try buf.append(a, @intCast(0xE0 | (cp >> 12)));
            try buf.append(a, @intCast(0x80 | ((cp >> 6) & 0x3F)));
            try buf.append(a, @intCast(0x80 | (cp & 0x3F)));
        } else {
            try buf.append(a, @intCast(0xF0 | (cp >> 18)));
            try buf.append(a, @intCast(0x80 | ((cp >> 12) & 0x3F)));
            try buf.append(a, @intCast(0x80 | ((cp >> 6) & 0x3F)));
            try buf.append(a, @intCast(0x80 | (cp & 0x3F)));
        }
    }

    // assumes s[pos] == '"'
    fn parseString(self: *Parser) Err![]const u8 {
        self.pos += 1;
        var buf: std.ArrayList(u8) = .empty;
        const a = self.alloc;
        while (true) {
            if (self.pos >= self.s.len) return self.fail();
            const c = self.s[self.pos];
            if (c == '"') {
                self.pos += 1;
                break;
            }
            if (c == '\\') {
                const bs = self.pos;
                self.pos += 1;
                if (self.pos >= self.s.len) return self.fail();
                const e = self.s[self.pos];
                const simple: ?u8 = switch (e) {
                    '"' => '"',
                    '\\' => '\\',
                    '/' => '/',
                    'b' => 0x08,
                    'f' => 0x0c,
                    'n' => 0x0a,
                    'r' => 0x0d,
                    't' => 0x09,
                    'u' => null,
                    else => return self.fail(),
                };
                if (simple) |sc| {
                    try buf.append(a, sc);
                    self.pos += 1;
                } else {
                    self.pos += 1;
                    const cp = try self.hex4();
                    var full: u32 = cp;
                    if (cp >= 0xD800 and cp <= 0xDBFF) {
                        if (self.peekLowEscape()) |lo| {
                            full = 0x10000 + (cp - 0xD800) * 0x400 + (lo - 0xDC00);
                            self.pos += 6;
                        } else {
                            self.noteSurr(bs);
                        }
                    } else if (cp >= 0xDC00 and cp <= 0xDFFF) {
                        self.noteSurr(bs);
                    }
                    try self.encodeCp(&buf, full);
                }
            } else if (c < 0x20) {
                return self.fail();
            } else {
                try buf.append(a, c);
                self.pos += 1;
            }
        }
        return try buf.toOwnedSlice(a);
    }

    fn parseArray(self: *Parser) Err!Node {
        self.pos += 1;
        self.skipWs();
        if (self.pos < self.s.len and self.s[self.pos] == ']') {
            self.pos += 1;
            return .{ .array = try self.alloc.alloc(Node, 0) };
        }
        var list: std.ArrayList(Node) = .empty;
        while (true) {
            self.skipWs();
            const v = try self.parseValue();
            try list.append(self.alloc, v);
            self.skipWs();
            if (self.pos >= self.s.len) return self.fail();
            if (self.s[self.pos] == ',') {
                self.pos += 1;
                continue;
            }
            if (self.s[self.pos] == ']') {
                self.pos += 1;
                break;
            }
            return self.fail();
        }
        return .{ .array = try list.toOwnedSlice(self.alloc) };
    }

    fn parseObject(self: *Parser) Err!Node {
        self.pos += 1;
        self.skipWs();
        if (self.pos < self.s.len and self.s[self.pos] == '}') {
            self.pos += 1;
            return .{ .object = try self.alloc.alloc(Member, 0) };
        }
        var list: std.ArrayList(Member) = .empty;
        while (true) {
            self.skipWs();
            if (self.pos >= self.s.len or self.s[self.pos] != '"') return self.fail();
            const koff = self.pos;
            const key = try self.parseString();
            self.skipWs();
            if (self.pos >= self.s.len or self.s[self.pos] != ':') return self.fail();
            self.pos += 1;
            self.skipWs();
            const v = try self.parseValue();
            try list.append(self.alloc, .{ .key = key, .off = koff, .val = v });
            self.skipWs();
            if (self.pos >= self.s.len) return self.fail();
            if (self.s[self.pos] == ',') {
                self.pos += 1;
                continue;
            }
            if (self.s[self.pos] == '}') {
                self.pos += 1;
                break;
            }
            return self.fail();
        }
        const members = try list.toOwnedSlice(self.alloc);
        std.mem.sort(Member, members, {}, lessMember);
        var i: usize = 1;
        while (i < members.len) : (i += 1) {
            if (std.mem.eql(u8, members[i - 1].key, members[i].key)) {
                const off = members[i].off;
                if (self.dup_off == null or off < self.dup_off.?) {
                    self.dup_off = off;
                    self.dup_key = members[i].key;
                }
            }
        }
        return .{ .object = members };
    }
};

fn emitString(out: *std.ArrayList(u8), a: Alloc, s: []const u8) Err!void {
    const hex = "0123456789abcdef";
    try out.append(a, '"');
    for (s) |c| {
        switch (c) {
            '"' => try out.appendSlice(a, "\\\""),
            '\\' => try out.appendSlice(a, "\\\\"),
            0x08 => try out.appendSlice(a, "\\b"),
            0x0c => try out.appendSlice(a, "\\f"),
            0x0a => try out.appendSlice(a, "\\n"),
            0x0d => try out.appendSlice(a, "\\r"),
            0x09 => try out.appendSlice(a, "\\t"),
            else => {
                if (c < 0x20) {
                    try out.appendSlice(a, "\\u00");
                    try out.append(a, hex[c >> 4]);
                    try out.append(a, hex[c & 15]);
                } else {
                    try out.append(a, c);
                }
            },
        }
    }
    try out.append(a, '"');
}

fn emitNode(out: *std.ArrayList(u8), node: Node, a: Alloc) Err!void {
    switch (node) {
        .object => |members| {
            try out.append(a, '{');
            for (members, 0..) |m, i| {
                if (i > 0) try out.append(a, ',');
                try emitString(out, a, m.key);
                try out.append(a, ':');
                try emitNode(out, m.val, a);
            }
            try out.append(a, '}');
        },
        .array => |items| {
            try out.append(a, '[');
            for (items, 0..) |it, i| {
                if (i > 0) try out.append(a, ',');
                try emitNode(out, it, a);
            }
            try out.append(a, ']');
        },
        .string => |str| try emitString(out, a, str),
        .number => |t| try out.appendSlice(a, t),
        .lit => |t| try out.appendSlice(a, t),
    }
}

pub fn main() !void {
    var arena = std.heap.ArenaAllocator.init(std.heap.page_allocator);
    defer arena.deinit();
    const a = arena.allocator();

    var input: std.ArrayList(u8) = .empty;
    const stdin = std.fs.File.stdin();
    var chunk: [65536]u8 = undefined;
    while (true) {
        const n = try stdin.read(&chunk);
        if (n == 0) break;
        try input.appendSlice(a, chunk[0..n]);
    }

    const stdout = std.fs.File.stdout();
    var p = Parser{ .s = input.items, .alloc = a };

    const root = p.parseTop() catch |e| {
        if (e == error.Syntax) {
            const msg = try std.fmt.allocPrint(a, "ERROR {d}\n", .{p.err_pos});
            try stdout.writeAll(msg);
            return;
        }
        return e;
    };

    if (p.min_surr) |o| {
        const msg = try std.fmt.allocPrint(a, "SURROGATE {d}\n", .{o});
        try stdout.writeAll(msg);
        return;
    }

    if (p.dup_off != null) {
        var o: std.ArrayList(u8) = .empty;
        try o.appendSlice(a, "DUPLICATE ");
        try emitString(&o, a, p.dup_key);
        try o.append(a, '\n');
        try stdout.writeAll(o.items);
        return;
    }

    var out: std.ArrayList(u8) = .empty;
    try emitNode(&out, root, a);
    try out.append(a, '\n');
    try stdout.writeAll(out.items);
}
```