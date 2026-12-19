```zig
const std = @import("std");

const Member = struct {
    key: []const u8,
    pos: usize,
    value: Value,
};

const Value = union(enum) {
    object: []Member,
    array: []Value,
    string: []const u8,
    raw: []const u8,
};

const PErr = error{ Syntax, OutOfMemory };
const MaxUsize = std.math.maxInt(usize);

fn hexVal(c: u8) ?u32 {
    return switch (c) {
        '0'...'9' => @as(u32, c - '0'),
        'a'...'f' => @as(u32, c - 'a') + 10,
        'A'...'F' => @as(u32, c - 'A') + 10,
        else => null,
    };
}

fn memberLess(_: void, a: Member, b: Member) bool {
    if (std.mem.eql(u8, a.key, b.key)) return a.pos < b.pos;
    return std.mem.lessThan(u8, a.key, b.key);
}

fn appendUtf8(gpa: std.mem.Allocator, buf: *std.ArrayList(u8), cp: u32) error{OutOfMemory}!void {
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
    err_pos: usize = 0,
    dup_pos: usize = MaxUsize,
    dup_key: []const u8 = "",
    surr_pos: usize = MaxUsize,

    fn failAt(self: *Parser, p: usize) PErr {
        self.err_pos = p;
        return error.Syntax;
    }

    fn fail(self: *Parser) PErr {
        return self.failAt(self.pos);
    }

    fn peekIs(self: *const Parser, c: u8) bool {
        return self.pos < self.src.len and self.src[self.pos] == c;
    }

    fn digitAt(self: *const Parser) bool {
        return self.pos < self.src.len and self.src[self.pos] >= '0' and self.src[self.pos] <= '9';
    }

    fn consumeDigits(self: *Parser) void {
        while (self.digitAt()) self.pos += 1;
    }

    fn skipWs(self: *Parser) void {
        while (self.pos < self.src.len) {
            switch (self.src[self.pos]) {
                ' ', '\t', '\n' => self.pos += 1,
                else => return,
            }
        }
    }

    fn readHex4At(self: *Parser, start: usize) PErr!u32 {
        var v: u32 = 0;
        var i: usize = 0;
        while (i < 4) : (i += 1) {
            const idx = start + i;
            if (idx >= self.src.len) return self.failAt(self.src.len);
            const h = hexVal(self.src[idx]) orelse return self.failAt(idx);
            v = v * 16 + h;
        }
        return v;
    }

    fn peekHex4(self: *const Parser, start: usize) ?u32 {
        if (start + 4 > self.src.len) return null;
        var v: u32 = 0;
        var i: usize = 0;
        while (i < 4) : (i += 1) {
            const h = hexVal(self.src[start + i]) orelse return null;
            v = v * 16 + h;
        }
        return v;
    }

    fn noteSurrogate(self: *Parser, p: usize) void {
        if (p < self.surr_pos) self.surr_pos = p;
    }

    fn parseString(self: *Parser) PErr![]const u8 {
        self.pos += 1; // opening quote
        var buf: std.ArrayList(u8) = .empty;
        while (true) {
            if (self.pos >= self.src.len) return self.fail();
            const c = self.src[self.pos];
            if (c == '"') {
                self.pos += 1;
                break;
            }
            if (c == '\\') {
                const esc_start = self.pos;
                self.pos += 1;
                if (self.pos >= self.src.len) return self.fail();
                const e = self.src[self.pos];
                const simple: ?u8 = switch (e) {
                    '"' => '"',
                    '\\' => '\\',
                    '/' => '/',
                    'b' => 8,
                    'f' => 12,
                    'n' => '\n',
                    'r' => '\r',
                    't' => '\t',
                    'u' => null,
                    else => return self.fail(),
                };
                if (simple) |s| {
                    try buf.append(self.gpa, s);
                    self.pos += 1;
                } else {
                    // pos is at 'u'
                    var cp: u32 = try self.readHex4At(self.pos + 1);
                    self.pos += 5;
                    if (cp >= 0xD800 and cp <= 0xDBFF) {
                        var paired = false;
                        if (self.peekIs('\\') and self.pos + 1 < self.src.len and self.src[self.pos + 1] == 'u') {
                            if (self.peekHex4(self.pos + 2)) |lo| {
                                if (lo >= 0xDC00 and lo <= 0xDFFF) {
                                    cp = 0x10000 + (cp - 0xD800) * 0x400 + (lo - 0xDC00);
                                    self.pos += 6;
                                    paired = true;
                                }
                            }
                        }
                        if (!paired) self.noteSurrogate(esc_start);
                    } else if (cp >= 0xDC00 and cp <= 0xDFFF) {
                        self.noteSurrogate(esc_start);
                    }
                    try appendUtf8(self.gpa, &buf, cp);
                }
            } else if (c < 0x20) {
                return self.fail();
            } else {
                try buf.append(self.gpa, c);
                self.pos += 1;
            }
        }
        return buf.items;
    }

    fn parseNumber(self: *Parser) PErr!Value {
        const start = self.pos;
        if (self.peekIs('-')) self.pos += 1;
        if (self.peekIs('0')) {
            self.pos += 1;
        } else if (self.digitAt()) {
            self.consumeDigits();
        } else {
            return self.fail();
        }
        if (self.peekIs('.')) {
            self.pos += 1;
            if (!self.digitAt()) return self.fail();
            self.consumeDigits();
        }
        if (self.peekIs('e') or self.peekIs('E')) {
            self.pos += 1;
            if (self.peekIs('+') or self.peekIs('-')) self.pos += 1;
            if (!self.digitAt()) return self.fail();
            self.consumeDigits();
        }
        return Value{ .raw = self.src[start..self.pos] };
    }

    fn parseLit(self: *Parser, lit: []const u8) PErr!Value {
        for (lit) |ch| {
            if (self.pos >= self.src.len or self.src[self.pos] != ch) return self.fail();
            self.pos += 1;
        }
        return Value{ .raw = lit };
    }

    fn parseObject(self: *Parser) PErr!Value {
        self.pos += 1; // '{'
        self.skipWs();
        var list: std.ArrayList(Member) = .empty;
        if (self.peekIs('}')) {
            self.pos += 1;
        } else {
            while (true) {
                if (!self.peekIs('"')) return self.fail();
                const kpos = self.pos;
                const key = try self.parseString();
                self.skipWs();
                if (!self.peekIs(':')) return self.fail();
                self.pos += 1;
                self.skipWs();
                const v = try self.parseValue();
                try list.append(self.gpa, Member{ .key = key, .pos = kpos, .value = v });
                self.skipWs();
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
        }
        const items = try list.toOwnedSlice(self.gpa);
        std.mem.sort(Member, items, {}, memberLess);
        var i: usize = 1;
        while (i < items.len) : (i += 1) {
            if (std.mem.eql(u8, items[i - 1].key, items[i].key)) {
                if (items[i].pos < self.dup_pos) {
                    self.dup_pos = items[i].pos;
                    self.dup_key = items[i].key;
                }
            }
        }
        return Value{ .object = items };
    }

    fn parseArray(self: *Parser) PErr!Value {
        self.pos += 1; // '['
        self.skipWs();
        var list: std.ArrayList(Value) = .empty;
        if (self.peekIs(']')) {
            self.pos += 1;
        } else {
            while (true) {
                const v = try self.parseValue();
                try list.append(self.gpa, v);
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
        }
        const items = try list.toOwnedSlice(self.gpa);
        return Value{ .array = items };
    }

    fn parseValue(self: *Parser) PErr!Value {
        if (self.pos >= self.src.len) return self.fail();
        const c = self.src[self.pos];
        switch (c) {
            '{' => return self.parseObject(),
            '[' => return self.parseArray(),
            '"' => {
                const s = try self.parseString();
                return Value{ .string = s };
            },
            '-', '0'...'9' => return self.parseNumber(),
            't' => return self.parseLit("true"),
            'f' => return self.parseLit("false"),
            'n' => return self.parseLit("null"),
            else => return self.fail(),
        }
    }

    fn parseDocument(self: *Parser) PErr!Value {
        self.skipWs();
        const v = try self.parseValue();
        self.skipWs();
        if (self.pos != self.src.len) return self.fail();
        return v;
    }
};

fn writeEscaped(gpa: std.mem.Allocator, out: *std.ArrayList(u8), s: []const u8) error{OutOfMemory}!void {
    const hex = "0123456789abcdef";
    try out.append(gpa, '"');
    for (s) |c| {
        if (c == '"') {
            try out.appendSlice(gpa, "\\\"");
        } else if (c == '\\') {
            try out.appendSlice(gpa, "\\\\");
        } else if (c == 8) {
            try out.appendSlice(gpa, "\\b");
        } else if (c == 12) {
            try out.appendSlice(gpa, "\\f");
        } else if (c == '\n') {
            try out.appendSlice(gpa, "\\n");
        } else if (c == '\r') {
            try out.appendSlice(gpa, "\\r");
        } else if (c == '\t') {
            try out.appendSlice(gpa, "\\t");
        } else if (c < 0x20) {
            try out.appendSlice(gpa, "\\u00");
            try out.append(gpa, hex[c >> 4]);
            try out.append(gpa, hex[c & 15]);
        } else {
            try out.append(gpa, c);
        }
    }
    try out.append(gpa, '"');
}

fn writeCanon(gpa: std.mem.Allocator, out: *std.ArrayList(u8), v: Value) error{OutOfMemory}!void {
    switch (v) {
        .object => |members| {
            try out.append(gpa, '{');
            for (members, 0..) |m, i| {
                if (i > 0) try out.append(gpa, ',');
                try writeEscaped(gpa, out, m.key);
                try out.append(gpa, ':');
                try writeCanon(gpa, out, m.value);
            }
            try out.append(gpa, '}');
        },
        .array => |items| {
            try out.append(gpa, '[');
            for (items, 0..) |it, i| {
                if (i > 0) try out.append(gpa, ',');
                try writeCanon(gpa, out, it);
            }
            try out.append(gpa, ']');
        },
        .string => |s| try writeEscaped(gpa, out, s),
        .raw => |r| try out.appendSlice(gpa, r),
    }
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.arena.allocator();

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(gpa, .unlimited);

    var out: std.ArrayList(u8) = .empty;
    var p = Parser{ .src = input, .gpa = gpa };
    if (p.parseDocument()) |root| {
        if (p.surr_pos != MaxUsize) {
            try out.print(gpa, "SURROGATE {d}\n", .{p.surr_pos});
        } else if (p.dup_pos != MaxUsize) {
            try out.appendSlice(gpa, "DUPLICATE ");
            try writeEscaped(gpa, &out, p.dup_key);
            try out.append(gpa, '\n');
        } else {
            try writeCanon(gpa, &out, root);
            try out.append(gpa, '\n');
        }
    } else |err| switch (err) {
        error.Syntax => try out.print(gpa, "ERROR {d}\n", .{p.err_pos}),
        error.OutOfMemory => return error.OutOfMemory,
    }

    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    const w = &fw.interface;
    try w.writeAll(out.items);
    try w.flush();
}
```