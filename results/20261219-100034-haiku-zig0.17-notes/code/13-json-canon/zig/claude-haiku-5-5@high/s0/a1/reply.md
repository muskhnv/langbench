```zig
const std = @import("std");

const Err = error{ Syntax, OutOfMemory };

const Node = union(enum) {
    object: []Member,
    array: []Node,
    string: []const u8,
    atom: []const u8,
};

const Member = struct {
    key: []const u8,
    value: Node,
};

fn hexVal(c: u8) ?u32 {
    if (c >= '0' and c <= '9') return @as(u32, c - '0');
    if (c >= 'a' and c <= 'f') return @as(u32, c - 'a') + 10;
    if (c >= 'A' and c <= 'F') return @as(u32, c - 'A') + 10;
    return null;
}

fn lowAt(s: []const u8, p: usize) ?u32 {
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

fn appendUtf8(gpa: std.mem.Allocator, buf: *std.ArrayList(u8), cp: u32) Err!void {
    if (cp < 0x80) {
        try buf.append(gpa, @as(u8, @truncate(cp)));
    } else if (cp < 0x800) {
        try buf.append(gpa, @as(u8, @truncate(0xC0 | (cp >> 6))));
        try buf.append(gpa, @as(u8, @truncate(0x80 | (cp & 0x3F))));
    } else if (cp < 0x10000) {
        try buf.append(gpa, @as(u8, @truncate(0xE0 | (cp >> 12))));
        try buf.append(gpa, @as(u8, @truncate(0x80 | ((cp >> 6) & 0x3F))));
        try buf.append(gpa, @as(u8, @truncate(0x80 | (cp & 0x3F))));
    } else {
        try buf.append(gpa, @as(u8, @truncate(0xF0 | (cp >> 18))));
        try buf.append(gpa, @as(u8, @truncate(0x80 | ((cp >> 12) & 0x3F))));
        try buf.append(gpa, @as(u8, @truncate(0x80 | ((cp >> 6) & 0x3F))));
        try buf.append(gpa, @as(u8, @truncate(0x80 | (cp & 0x3F))));
    }
}

const Parser = struct {
    s: []const u8,
    pos: usize = 0,
    gpa: std.mem.Allocator,
    errpos: usize = 0,
    surr: ?usize = null,
    dup_off: ?usize = null,
    dup_key: []const u8 = "",

    fn peek(self: *Parser) ?u8 {
        return if (self.pos < self.s.len) self.s[self.pos] else null;
    }

    fn peekIs(self: *Parser, c: u8) bool {
        return self.pos < self.s.len and self.s[self.pos] == c;
    }

    fn isDigit(self: *Parser) bool {
        return self.pos < self.s.len and self.s[self.pos] >= '0' and self.s[self.pos] <= '9';
    }

    fn skipWs(self: *Parser) void {
        while (self.pos < self.s.len) {
            const c = self.s[self.pos];
            if (c == ' ' or c == '\t' or c == '\n') {
                self.pos += 1;
            } else {
                break;
            }
        }
    }

    fn fail(self: *Parser) Err {
        self.errpos = self.pos;
        return error.Syntax;
    }

    fn readHex4(self: *Parser) Err!u32 {
        var v: u32 = 0;
        var i: usize = 0;
        while (i < 4) : (i += 1) {
            const c = self.peek() orelse return self.fail();
            const h = hexVal(c) orelse return self.fail();
            v = v * 16 + h;
            self.pos += 1;
        }
        return v;
    }

    fn expectLit(self: *Parser, lit: []const u8) Err!void {
        for (lit) |c| {
            if (!self.peekIs(c)) return self.fail();
            self.pos += 1;
        }
    }

    fn parseTop(self: *Parser) Err!Node {
        self.skipWs();
        const root = try self.parseValue();
        self.skipWs();
        if (self.pos != self.s.len) return self.fail();
        return root;
    }

    fn parseValue(self: *Parser) Err!Node {
        const c = self.peek() orelse return self.fail();
        switch (c) {
            '{' => return self.parseObject(),
            '[' => return self.parseArray(),
            '"' => return .{ .string = try self.parseString() },
            '-', '0'...'9' => return self.parseNumber(),
            't' => {
                try self.expectLit("true");
                return .{ .atom = "true" };
            },
            'f' => {
                try self.expectLit("false");
                return .{ .atom = "false" };
            },
            'n' => {
                try self.expectLit("null");
                return .{ .atom = "null" };
            },
            else => return self.fail(),
        }
    }

    fn parseNumber(self: *Parser) Err!Node {
        const start = self.pos;
        if (self.peekIs('-')) self.pos += 1;
        const d = self.peek() orelse return self.fail();
        if (d == '0') {
            self.pos += 1;
        } else if (d >= '1' and d <= '9') {
            self.pos += 1;
            while (self.isDigit()) self.pos += 1;
        } else {
            return self.fail();
        }
        if (self.peekIs('.')) {
            self.pos += 1;
            if (!self.isDigit()) return self.fail();
            while (self.isDigit()) self.pos += 1;
        }
        if (self.peekIs('e') or self.peekIs('E')) {
            self.pos += 1;
            if (self.peekIs('+') or self.peekIs('-')) self.pos += 1;
            if (!self.isDigit()) return self.fail();
            while (self.isDigit()) self.pos += 1;
        }
        return .{ .atom = self.s[start..self.pos] };
    }

    fn parseString(self: *Parser) Err![]const u8 {
        const gpa = self.gpa;
        var buf: std.ArrayList(u8) = .empty;
        self.pos += 1; // opening quote
        while (true) {
            if (self.pos >= self.s.len) return self.fail();
            const c = self.s[self.pos];
            if (c == '"') {
                self.pos += 1;
                break;
            }
            if (c < 0x20) return self.fail();
            if (c != '\\') {
                try buf.append(gpa, c);
                self.pos += 1;
                continue;
            }
            const bs = self.pos;
            self.pos += 1;
            const e = self.peek() orelse return self.fail();
            const simple: ?u8 = switch (e) {
                '"' => '"',
                '\\' => '\\',
                '/' => '/',
                'b' => 0x08,
                'f' => 0x0c,
                'n' => '\n',
                'r' => '\r',
                't' => '\t',
                else => null,
            };
            if (simple) |b| {
                try buf.append(gpa, b);
                self.pos += 1;
                continue;
            }
            if (e != 'u') return self.fail();
            self.pos += 1;
            const v = try self.readHex4();
            if (v >= 0xD800 and v <= 0xDBFF) {
                if (lowAt(self.s, self.pos)) |lo| {
                    self.pos += 6;
                    try appendUtf8(gpa, &buf, 0x10000 + (v - 0xD800) * 0x400 + (lo - 0xDC00));
                    continue;
                }
            }
            if (v >= 0xD800 and v <= 0xDFFF) {
                if (self.surr == null) self.surr = bs;
            }
            try appendUtf8(gpa, &buf, v);
        }
        return buf.toOwnedSlice(gpa);
    }

    fn parseObject(self: *Parser) Err!Node {
        const gpa = self.gpa;
        self.pos += 1; // '{'
        self.skipWs();
        var members: std.ArrayList(Member) = .empty;
        var seen: std.StringHashMapUnmanaged(void) = .empty;
        if (self.peekIs('}')) {
            self.pos += 1;
            return .{ .object = try members.toOwnedSlice(gpa) };
        }
        while (true) {
            if (!self.peekIs('"')) return self.fail();
            const key_start = self.pos;
            const key = try self.parseString();
            self.skipWs();
            if (!self.peekIs(':')) return self.fail();
            self.pos += 1;
            self.skipWs();
            const val = try self.parseValue();
            self.skipWs();
            const gop = try seen.getOrPut(gpa, key);
            if (gop.found_existing) {
                if (self.dup_off == null or key_start < self.dup_off.?) {
                    self.dup_off = key_start;
                    self.dup_key = key;
                }
            }
            try members.append(gpa, .{ .key = key, .value = val });
            if (self.peekIs(',')) {
                self.pos += 1;
                self.skipWs();
                continue;
            }
            if (self.peekIs('}')) {
                self.pos += 1;
                break;
            }
            return self.fail();
        }
        return .{ .object = try members.toOwnedSlice(gpa) };
    }

    fn parseArray(self: *Parser) Err!Node {
        const gpa = self.gpa;
        self.pos += 1; // '['
        self.skipWs();
        var items: std.ArrayList(Node) = .empty;
        if (self.peekIs(']')) {
            self.pos += 1;
            return .{ .array = try items.toOwnedSlice(gpa) };
        }
        while (true) {
            const v = try self.parseValue();
            try items.append(gpa, v);
            self.skipWs();
            if (self.peekIs(',')) {
                self.pos += 1;
                self.skipWs();
                continue;
            }
            if (self.peekIs(']')) {
                self.pos += 1;
                break;
            }
            return self.fail();
        }
        return .{ .array = try items.toOwnedSlice(gpa) };
    }
};

fn lessMember(_: void, a: Member, b: Member) bool {
    return std.mem.lessThan(u8, a.key, b.key);
}

fn writeStr(gpa: std.mem.Allocator, out: *std.ArrayList(u8), bytes: []const u8) Err!void {
    const hex = "0123456789abcdef";
    try out.append(gpa, '"');
    for (bytes) |b| {
        switch (b) {
            '"' => try out.appendSlice(gpa, "\\\""),
            '\\' => try out.appendSlice(gpa, "\\\\"),
            0x08 => try out.appendSlice(gpa, "\\b"),
            0x0c => try out.appendSlice(gpa, "\\f"),
            '\n' => try out.appendSlice(gpa, "\\n"),
            '\r' => try out.appendSlice(gpa, "\\r"),
            '\t' => try out.appendSlice(gpa, "\\t"),
            else => {
                if (b < 0x20) {
                    try out.appendSlice(gpa, "\\u00");
                    try out.append(gpa, hex[b >> 4]);
                    try out.append(gpa, hex[b & 15]);
                } else {
                    try out.append(gpa, b);
                }
            },
        }
    }
    try out.append(gpa, '"');
}

fn emit(gpa: std.mem.Allocator, out: *std.ArrayList(u8), node: Node) Err!void {
    switch (node) {
        .object => |members| {
            std.mem.sort(Member, members, {}, lessMember);
            try out.append(gpa, '{');
            for (members, 0..) |m, i| {
                if (i > 0) try out.append(gpa, ',');
                try writeStr(gpa, out, m.key);
                try out.append(gpa, ':');
                try emit(gpa, out, m.value);
            }
            try out.append(gpa, '}');
        },
        .array => |items| {
            try out.append(gpa, '[');
            for (items, 0..) |it, i| {
                if (i > 0) try out.append(gpa, ',');
                try emit(gpa, out, it);
            }
            try out.append(gpa, ']');
        },
        .string => |str| try writeStr(gpa, out, str),
        .atom => |t| try out.appendSlice(gpa, t),
    }
}

fn writeOut(io: std.Io, bytes: []const u8) !void {
    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    const w = &fw.interface;
    try w.writeAll(bytes);
    try w.flush();
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.arena.allocator();

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(gpa, .unlimited);

    var out: std.ArrayList(u8) = .empty;
    var p = Parser{ .s = input, .gpa = gpa };
    const root = p.parseTop() catch |err| switch (err) {
        error.Syntax => {
            try out.print(gpa, "ERROR {d}\n", .{p.errpos});
            return writeOut(io, out.items);
        },
        error.OutOfMemory => return err,
    };

    if (p.surr) |off| {
        try out.print(gpa, "SURROGATE {d}\n", .{off});
    } else if (p.dup_off != null) {
        try out.appendSlice(gpa, "DUPLICATE ");
        try writeStr(gpa, &out, p.dup_key);
        try out.append(gpa, '\n');
    } else {
        try emit(gpa, &out, root);
        try out.append(gpa, '\n');
    }
    return writeOut(io, out.items);
}
```