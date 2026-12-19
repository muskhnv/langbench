```zig
const std = @import("std");

const Kind = enum { obj, arr, str, raw };
const Member = struct { key: []const u8, val: *Node };
const Node = struct {
    kind: Kind,
    text: []const u8,
    mem: std.ArrayList(Member),
    elems: std.ArrayList(*Node),
};

const PErr = error{ Syntax, OutOfMemory };

fn hexVal(c: u8) ?u32 {
    return switch (c) {
        '0'...'9' => @as(u32, c - '0'),
        'a'...'f' => @as(u32, c - 'a') + 10,
        'A'...'F' => @as(u32, c - 'A') + 10,
        else => null,
    };
}

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn encodeUtf8(buf: *std.ArrayList(u8), gpa: std.mem.Allocator, cp: u32) PErr!void {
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
    src: []const u8,
    pos: usize = 0,
    gpa: std.mem.Allocator,
    err_off: usize = 0,
    surr_pos: ?usize = null,
    dup_pos: ?usize = null,
    dup_key: []const u8 = "",

    fn fail(self: *Parser, at: usize) PErr {
        self.err_off = at;
        return error.Syntax;
    }

    fn skipWs(self: *Parser) void {
        while (self.pos < self.src.len) {
            const c = self.src[self.pos];
            if (c == ' ' or c == '\t' or c == '\n') {
                self.pos += 1;
            } else break;
        }
    }

    fn mkNode(self: *Parser, kind: Kind, text: []const u8) PErr!*Node {
        const n = try self.gpa.create(Node);
        n.* = .{ .kind = kind, .text = text, .mem = .empty, .elems = .empty };
        return n;
    }

    fn noteSurr(self: *Parser, at: usize) void {
        if (self.surr_pos == null or at < self.surr_pos.?) {
            self.surr_pos = at;
        }
    }

    fn lit(self: *Parser, word: []const u8) PErr!void {
        for (word) |ch| {
            if (self.pos >= self.src.len) return self.fail(self.src.len);
            if (self.src[self.pos] != ch) return self.fail(self.pos);
            self.pos += 1;
        }
    }

    fn readHex4(self: *Parser) PErr!u32 {
        var v: u32 = 0;
        var k: usize = 0;
        while (k < 4) : (k += 1) {
            if (self.pos >= self.src.len) return self.fail(self.src.len);
            const h = hexVal(self.src[self.pos]) orelse return self.fail(self.pos);
            v = v * 16 + h;
            self.pos += 1;
        }
        return v;
    }

    fn lowAfter(self: *Parser, p: usize) ?u32 {
        const s = self.src;
        if (p + 6 > s.len) return null;
        if (s[p] != '\\' or s[p + 1] != 'u') return null;
        var v: u32 = 0;
        var k: usize = 0;
        while (k < 4) : (k += 1) {
            const h = hexVal(s[p + 2 + k]) orelse return null;
            v = v * 16 + h;
        }
        if (v >= 0xDC00 and v <= 0xDFFF) return v;
        return null;
    }

    fn parseNumber(self: *Parser) PErr!*Node {
        const s = self.src;
        const start = self.pos;
        if (s[self.pos] == '-') self.pos += 1;
        if (self.pos >= s.len or !isDigit(s[self.pos])) return self.fail(self.pos);
        if (s[self.pos] == '0') {
            self.pos += 1;
        } else {
            while (self.pos < s.len and isDigit(s[self.pos])) self.pos += 1;
        }
        if (self.pos < s.len and s[self.pos] == '.') {
            self.pos += 1;
            if (self.pos >= s.len or !isDigit(s[self.pos])) return self.fail(self.pos);
            while (self.pos < s.len and isDigit(s[self.pos])) self.pos += 1;
        }
        if (self.pos < s.len and (s[self.pos] == 'e' or s[self.pos] == 'E')) {
            self.pos += 1;
            if (self.pos < s.len and (s[self.pos] == '+' or s[self.pos] == '-')) self.pos += 1;
            if (self.pos >= s.len or !isDigit(s[self.pos])) return self.fail(self.pos);
            while (self.pos < s.len and isDigit(s[self.pos])) self.pos += 1;
        }
        return self.mkNode(.raw, s[start..self.pos]);
    }

    fn parseString(self: *Parser) PErr![]const u8 {
        const src = self.src;
        self.pos += 1; // opening quote
        var buf: std.ArrayList(u8) = .empty;
        while (true) {
            if (self.pos >= src.len) return self.fail(src.len);
            const c = src[self.pos];
            if (c == '"') {
                self.pos += 1;
                break;
            }
            if (c < 0x20) return self.fail(self.pos);
            if (c != '\\') {
                try buf.append(self.gpa, c);
                self.pos += 1;
                continue;
            }
            const esc = self.pos;
            self.pos += 1;
            if (self.pos >= src.len) return self.fail(src.len);
            const e = src[self.pos];
            if (e == 'u') {
                self.pos += 1;
                const cp = try self.readHex4();
                if (cp >= 0xD800 and cp <= 0xDBFF) {
                    if (self.lowAfter(self.pos)) |lo| {
                        self.pos += 6;
                        const full: u32 = 0x10000 + (cp - 0xD800) * 0x400 + (lo - 0xDC00);
                        try encodeUtf8(&buf, self.gpa, full);
                    } else {
                        self.noteSurr(esc);
                        try encodeUtf8(&buf, self.gpa, cp);
                    }
                } else if (cp >= 0xDC00 and cp <= 0xDFFF) {
                    self.noteSurr(esc);
                    try encodeUtf8(&buf, self.gpa, cp);
                } else {
                    try encodeUtf8(&buf, self.gpa, cp);
                }
                continue;
            }
            const mapped: u8 = switch (e) {
                '"' => '"',
                '\\' => '\\',
                '/' => '/',
                'b' => 0x08,
                'f' => 0x0c,
                'n' => '\n',
                'r' => '\r',
                't' => '\t',
                else => return self.fail(self.pos),
            };
            try buf.append(self.gpa, mapped);
            self.pos += 1;
        }
        return buf.toOwnedSlice(self.gpa);
    }

    fn parseObject(self: *Parser) PErr!*Node {
        const node = try self.mkNode(.obj, "");
        self.pos += 1;
        self.skipWs();
        if (self.pos < self.src.len and self.src[self.pos] == '}') {
            self.pos += 1;
            return node;
        }
        var seen = std.StringHashMap(void).init(self.gpa);
        while (true) {
            if (self.pos >= self.src.len or self.src[self.pos] != '"') return self.fail(self.pos);
            const key_start = self.pos;
            const key = try self.parseString();
            self.skipWs();
            if (self.pos >= self.src.len or self.src[self.pos] != ':') return self.fail(self.pos);
            self.pos += 1;
            self.skipWs();
            const val = try self.parseValue();
            try node.mem.append(self.gpa, .{ .key = key, .val = val });
            const gop = try seen.getOrPut(key);
            if (gop.found_existing) {
                if (self.dup_pos == null or key_start < self.dup_pos.?) {
                    self.dup_pos = key_start;
                    self.dup_key = key;
                }
            }
            self.skipWs();
            if (self.pos >= self.src.len) return self.fail(self.src.len);
            if (self.src[self.pos] == ',') {
                self.pos += 1;
                self.skipWs();
                continue;
            }
            if (self.src[self.pos] == '}') {
                self.pos += 1;
                break;
            }
            return self.fail(self.pos);
        }
        return node;
    }

    fn parseArray(self: *Parser) PErr!*Node {
        const node = try self.mkNode(.arr, "");
        self.pos += 1;
        self.skipWs();
        if (self.pos < self.src.len and self.src[self.pos] == ']') {
            self.pos += 1;
            return node;
        }
        while (true) {
            const v = try self.parseValue();
            try node.elems.append(self.gpa, v);
            self.skipWs();
            if (self.pos >= self.src.len) return self.fail(self.src.len);
            if (self.src[self.pos] == ',') {
                self.pos += 1;
                self.skipWs();
                continue;
            }
            if (self.src[self.pos] == ']') {
                self.pos += 1;
                break;
            }
            return self.fail(self.pos);
        }
        return node;
    }

    fn parseValue(self: *Parser) PErr!*Node {
        if (self.pos >= self.src.len) return self.fail(self.pos);
        const c = self.src[self.pos];
        switch (c) {
            '{' => return self.parseObject(),
            '[' => return self.parseArray(),
            '"' => {
                const s = try self.parseString();
                return self.mkNode(.str, s);
            },
            '-', '0'...'9' => return self.parseNumber(),
            't' => {
                try self.lit("true");
                return self.mkNode(.raw, "true");
            },
            'f' => {
                try self.lit("false");
                return self.mkNode(.raw, "false");
            },
            'n' => {
                try self.lit("null");
                return self.mkNode(.raw, "null");
            },
            else => return self.fail(self.pos),
        }
    }
};

fn parseTop(p: *Parser) PErr!*Node {
    p.skipWs();
    const root = try p.parseValue();
    p.skipWs();
    if (p.pos != p.src.len) return p.fail(p.pos);
    return root;
}

fn lessMember(_: void, a: Member, b: Member) bool {
    return std.mem.lessThan(u8, a.key, b.key);
}

fn writeStr(out: *std.ArrayList(u8), gpa: std.mem.Allocator, s: []const u8) PErr!void {
    const hex = "0123456789abcdef";
    try out.append(gpa, '"');
    for (s) |c| {
        switch (c) {
            '"' => try out.appendSlice(gpa, "\\\""),
            '\\' => try out.appendSlice(gpa, "\\\\"),
            0x08 => try out.appendSlice(gpa, "\\b"),
            0x0c => try out.appendSlice(gpa, "\\f"),
            '\n' => try out.appendSlice(gpa, "\\n"),
            '\r' => try out.appendSlice(gpa, "\\r"),
            '\t' => try out.appendSlice(gpa, "\\t"),
            else => {
                if (c < 0x20) {
                    try out.appendSlice(gpa, "\\u00");
                    try out.append(gpa, hex[c >> 4]);
                    try out.append(gpa, hex[c & 15]);
                } else {
                    try out.append(gpa, c);
                }
            },
        }
    }
    try out.append(gpa, '"');
}

fn serialize(out: *std.ArrayList(u8), gpa: std.mem.Allocator, node: *Node) PErr!void {
    switch (node.kind) {
        .obj => {
            try out.append(gpa, '{');
            std.mem.sort(Member, node.mem.items, {}, lessMember);
            for (node.mem.items, 0..) |m, i| {
                if (i > 0) try out.append(gpa, ',');
                try writeStr(out, gpa, m.key);
                try out.append(gpa, ':');
                try serialize(out, gpa, m.val);
            }
            try out.append(gpa, '}');
        },
        .arr => {
            try out.append(gpa, '[');
            for (node.elems.items, 0..) |e, i| {
                if (i > 0) try out.append(gpa, ',');
                try serialize(out, gpa, e);
            }
            try out.append(gpa, ']');
        },
        .str => try writeStr(out, gpa, node.text),
        .raw => try out.appendSlice(gpa, node.text),
    }
}

pub fn main() !void {
    var arena = std.heap.ArenaAllocator.init(std.heap.page_allocator);
    defer arena.deinit();
    const gpa = arena.allocator();

    var input: std.ArrayList(u8) = .empty;
    const stdin = std.fs.File.stdin();
    var buf: [65536]u8 = undefined;
    while (true) {
        const n = try stdin.read(&buf);
        if (n == 0) break;
        try input.appendSlice(gpa, buf[0..n]);
    }

    var out: std.ArrayList(u8) = .empty;
    var p = Parser{ .src = input.items, .gpa = gpa };
    const root_opt: ?*Node = parseTop(&p) catch |err| blk: {
        if (err == error.Syntax) break :blk null;
        return err;
    };
    if (root_opt) |root| {
        if (p.surr_pos) |sp| {
            const s = try std.fmt.allocPrint(gpa, "SURROGATE {d}\n", .{sp});
            try out.appendSlice(gpa, s);
        } else if (p.dup_pos != null) {
            try out.appendSlice(gpa, "DUPLICATE ");
            try writeStr(&out, gpa, p.dup_key);
            try out.append(gpa, '\n');
        } else {
            try serialize(&out, gpa, root);
            try out.append(gpa, '\n');
        }
    } else {
        const s = try std.fmt.allocPrint(gpa, "ERROR {d}\n", .{p.err_off});
        try out.appendSlice(gpa, s);
    }
    try std.fs.File.stdout().writeAll(out.items);
}
```