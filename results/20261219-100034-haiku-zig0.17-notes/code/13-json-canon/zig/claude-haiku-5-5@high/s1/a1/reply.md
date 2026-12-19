This is a single-file Zig program. It parses the input recursively into a tree, reports the first syntax error, then the first unpaired surrogate, then the earliest duplicate key, and otherwise prints the canonical form. I have not compiled or run it.

```zig
const std = @import("std");

const Kind = enum { object, array, string, number, lit };

const Node = struct {
    kind: Kind,
    text: []const u8 = "",
    members: []Member = &.{},
    elems: []*Node = &.{},
};

const Member = struct {
    key: []const u8,
    key_off: usize,
    val: *Node,
};

const PErr = error{ Syntax, OutOfMemory };

const Best = struct {
    off: usize,
    key: []const u8,
};

fn hexVal(c: u8) ?u32 {
    if (c >= '0' and c <= '9') return @as(u32, c - '0');
    if (c >= 'a' and c <= 'f') return @as(u32, c - 'a') + 10;
    if (c >= 'A' and c <= 'F') return @as(u32, c - 'A') + 10;
    return null;
}

fn lookHex4(input: []const u8, q: usize) ?u32 {
    if (q + 4 > input.len) return null;
    var v: u32 = 0;
    for (input[q .. q + 4]) |ch| {
        const h = hexVal(ch) orelse return null;
        v = v * 16 + h;
    }
    return v;
}

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

const Parser = struct {
    input: []const u8,
    gpa: std.mem.Allocator,
    pos: usize = 0,
    surr: ?usize = null,
    err_off: usize = 0,

    fn fail(self: *Parser) PErr {
        self.err_off = self.pos;
        return error.Syntax;
    }

    fn failAt(self: *Parser, q: usize) PErr {
        self.pos = q;
        return self.fail();
    }

    fn isAt(self: *const Parser, c: u8) bool {
        return self.pos < self.input.len and self.input[self.pos] == c;
    }

    fn skipWs(self: *Parser) void {
        while (self.pos < self.input.len) {
            switch (self.input[self.pos]) {
                ' ', '\t', '\n' => self.pos += 1,
                else => break,
            }
        }
    }

    fn mkNode(self: *Parser, n: Node) PErr!*Node {
        const p = try self.gpa.create(Node);
        p.* = n;
        return p;
    }

    fn parseText(self: *Parser) PErr!*Node {
        self.skipWs();
        const root = try self.parseValue();
        self.skipWs();
        if (self.pos != self.input.len) return self.fail();
        return root;
    }

    fn parseValue(self: *Parser) PErr!*Node {
        if (self.pos >= self.input.len) return self.fail();
        const c = self.input[self.pos];
        switch (c) {
            '{' => return self.parseObject(),
            '[' => return self.parseArray(),
            '"' => {
                const s = try self.parseString();
                return self.mkNode(.{ .kind = .string, .text = s });
            },
            '-', '0'...'9' => return self.parseNumber(),
            't' => return self.parseLit("true"),
            'f' => return self.parseLit("false"),
            'n' => return self.parseLit("null"),
            else => return self.fail(),
        }
    }

    fn parseLit(self: *Parser, word: []const u8) PErr!*Node {
        const start = self.pos;
        for (word) |ch| {
            if (self.pos >= self.input.len or self.input[self.pos] != ch) return self.fail();
            self.pos += 1;
        }
        return self.mkNode(.{ .kind = .lit, .text = self.input[start..self.pos] });
    }

    fn parseNumber(self: *Parser) PErr!*Node {
        const inp = self.input;
        const start = self.pos;
        if (self.pos < inp.len and inp[self.pos] == '-') self.pos += 1;
        if (self.pos < inp.len and inp[self.pos] == '0') {
            self.pos += 1;
        } else if (self.pos < inp.len and inp[self.pos] >= '1' and inp[self.pos] <= '9') {
            while (self.pos < inp.len and isDigit(inp[self.pos])) self.pos += 1;
        } else {
            return self.fail();
        }
        if (self.pos < inp.len and inp[self.pos] == '.') {
            self.pos += 1;
            if (!(self.pos < inp.len and isDigit(inp[self.pos]))) return self.fail();
            while (self.pos < inp.len and isDigit(inp[self.pos])) self.pos += 1;
        }
        if (self.pos < inp.len and (inp[self.pos] == 'e' or inp[self.pos] == 'E')) {
            self.pos += 1;
            if (self.pos < inp.len and (inp[self.pos] == '+' or inp[self.pos] == '-')) self.pos += 1;
            if (!(self.pos < inp.len and isDigit(inp[self.pos]))) return self.fail();
            while (self.pos < inp.len and isDigit(inp[self.pos])) self.pos += 1;
        }
        return self.mkNode(.{ .kind = .number, .text = inp[start..self.pos] });
    }

    fn markSurr(self: *Parser, off: usize) void {
        if (self.surr == null) self.surr = off;
    }

    fn lookLow(self: *const Parser) ?u32 {
        const q = self.pos;
        if (q + 1 < self.input.len and self.input[q] == '\\' and self.input[q + 1] == 'u') {
            const v = lookHex4(self.input, q + 2) orelse return null;
            if (v >= 0xDC00 and v <= 0xDFFF) return v;
        }
        return null;
    }

    fn appendCp(self: *Parser, buf: *std.ArrayList(u8), cp: u32) PErr!void {
        if (cp < 0x80) {
            try buf.append(self.gpa, @as(u8, @truncate(cp)));
        } else if (cp < 0x800) {
            try buf.append(self.gpa, @as(u8, @truncate(0xC0 | (cp >> 6))));
            try buf.append(self.gpa, @as(u8, @truncate(0x80 | (cp & 0x3F))));
        } else if (cp < 0x10000) {
            try buf.append(self.gpa, @as(u8, @truncate(0xE0 | (cp >> 12))));
            try buf.append(self.gpa, @as(u8, @truncate(0x80 | ((cp >> 6) & 0x3F))));
            try buf.append(self.gpa, @as(u8, @truncate(0x80 | (cp & 0x3F))));
        } else {
            try buf.append(self.gpa, @as(u8, @truncate(0xF0 | (cp >> 18))));
            try buf.append(self.gpa, @as(u8, @truncate(0x80 | ((cp >> 12) & 0x3F))));
            try buf.append(self.gpa, @as(u8, @truncate(0x80 | ((cp >> 6) & 0x3F))));
            try buf.append(self.gpa, @as(u8, @truncate(0x80 | (cp & 0x3F))));
        }
    }

    fn parseString(self: *Parser) PErr![]const u8 {
        // pos is at the opening quote
        self.pos += 1;
        var buf: std.ArrayList(u8) = .empty;
        while (true) {
            if (self.pos >= self.input.len) return self.fail();
            const c = self.input[self.pos];
            if (c == '"') {
                self.pos += 1;
                break;
            }
            if (c < 0x20) return self.fail();
            if (c != '\\') {
                try buf.append(self.gpa, c);
                self.pos += 1;
                continue;
            }
            const bs = self.pos;
            self.pos += 1;
            if (self.pos >= self.input.len) return self.fail();
            const e = self.input[self.pos];
            switch (e) {
                '"', '\\', '/' => {
                    try buf.append(self.gpa, e);
                    self.pos += 1;
                },
                'b' => {
                    try buf.append(self.gpa, 8);
                    self.pos += 1;
                },
                'f' => {
                    try buf.append(self.gpa, 12);
                    self.pos += 1;
                },
                'n' => {
                    try buf.append(self.gpa, 10);
                    self.pos += 1;
                },
                'r' => {
                    try buf.append(self.gpa, 13);
                    self.pos += 1;
                },
                't' => {
                    try buf.append(self.gpa, 9);
                    self.pos += 1;
                },
                'u' => {
                    var cp: u32 = 0;
                    for (0..4) |i| {
                        const q = self.pos + 1 + i;
                        if (q >= self.input.len) return self.failAt(q);
                        const h = hexVal(self.input[q]) orelse return self.failAt(q);
                        cp = cp * 16 + h;
                    }
                    self.pos += 5;
                    if (cp >= 0xD800 and cp <= 0xDBFF) {
                        if (self.lookLow()) |lo| {
                            const full: u32 = 0x10000 + (cp - 0xD800) * 0x400 + (lo - 0xDC00);
                            try self.appendCp(&buf, full);
                            self.pos += 6;
                        } else {
                            self.markSurr(bs);
                            try self.appendCp(&buf, cp);
                        }
                    } else if (cp >= 0xDC00 and cp <= 0xDFFF) {
                        self.markSurr(bs);
                        try self.appendCp(&buf, cp);
                    } else {
                        try self.appendCp(&buf, cp);
                    }
                },
                else => return self.fail(),
            }
        }
        return buf.items;
    }

    fn parseObject(self: *Parser) PErr!*Node {
        self.pos += 1; // '{'
        var members: std.ArrayList(Member) = .empty;
        self.skipWs();
        if (self.isAt('}')) {
            self.pos += 1;
            return self.mkNode(.{ .kind = .object, .members = members.items });
        }
        while (true) {
            if (!self.isAt('"')) return self.fail();
            const key_off = self.pos;
            const key = try self.parseString();
            self.skipWs();
            if (!self.isAt(':')) return self.fail();
            self.pos += 1;
            self.skipWs();
            const v = try self.parseValue();
            try members.append(self.gpa, .{ .key = key, .key_off = key_off, .val = v });
            self.skipWs();
            if (self.isAt(',')) {
                self.pos += 1;
                self.skipWs();
                continue;
            }
            if (self.isAt('}')) {
                self.pos += 1;
                break;
            }
            return self.fail();
        }
        return self.mkNode(.{ .kind = .object, .members = members.items });
    }

    fn parseArray(self: *Parser) PErr!*Node {
        self.pos += 1; // '['
        var elems: std.ArrayList(*Node) = .empty;
        self.skipWs();
        if (self.isAt(']')) {
            self.pos += 1;
            return self.mkNode(.{ .kind = .array, .elems = elems.items });
        }
        while (true) {
            self.skipWs();
            const v = try self.parseValue();
            try elems.append(self.gpa, v);
            self.skipWs();
            if (self.isAt(',')) {
                self.pos += 1;
                continue;
            }
            if (self.isAt(']')) {
                self.pos += 1;
                break;
            }
            return self.fail();
        }
        return self.mkNode(.{ .kind = .array, .elems = elems.items });
    }
};

fn memberLess(_: void, a: Member, b: Member) bool {
    return std.mem.order(u8, a.key, b.key) == .lt;
}

fn findDup(node: *Node, best: *?Best) void {
    switch (node.kind) {
        .object => {
            const ms = node.members;
            std.mem.sort(Member, ms, {}, memberLess);
            var i: usize = 1;
            while (i < ms.len) : (i += 1) {
                if (std.mem.eql(u8, ms[i].key, ms[i - 1].key)) {
                    const cand = Best{ .off = ms[i].key_off, .key = ms[i].key };
                    if (best.*) |b| {
                        if (cand.off < b.off) best.* = cand;
                    } else {
                        best.* = cand;
                    }
                }
            }
            for (ms) |m| {
                findDup(m.val, best);
            }
        },
        .array => {
            for (node.elems) |el| {
                findDup(el, best);
            }
        },
        else => {},
    }
}

fn writeStr(w: *std.Io.Writer, s: []const u8) std.Io.Writer.Error!void {
    const hex = "0123456789abcdef";
    try w.writeByte('"');
    for (s) |c| {
        switch (c) {
            '"' => try w.writeAll("\\\""),
            '\\' => try w.writeAll("\\\\"),
            8 => try w.writeAll("\\b"),
            12 => try w.writeAll("\\f"),
            '\n' => try w.writeAll("\\n"),
            '\r' => try w.writeAll("\\r"),
            '\t' => try w.writeAll("\\t"),
            else => {
                if (c < 0x20) {
                    try w.writeAll("\\u00");
                    try w.writeByte(hex[c >> 4]);
                    try w.writeByte(hex[c & 15]);
                } else {
                    try w.writeByte(c);
                }
            },
        }
    }
    try w.writeByte('"');
}

fn emit(w: *std.Io.Writer, node: *const Node) std.Io.Writer.Error!void {
    switch (node.kind) {
        .object => {
            try w.writeByte('{');
            for (node.members, 0..) |m, i| {
                if (i > 0) try w.writeByte(',');
                try writeStr(w, m.key);
                try w.writeByte(':');
                try emit(w, m.val);
            }
            try w.writeByte('}');
        },
        .array => {
            try w.writeByte('[');
            for (node.elems, 0..) |el, i| {
                if (i > 0) try w.writeByte(',');
                try emit(w, el);
            }
            try w.writeByte(']');
        },
        .string => try writeStr(w, node.text),
        .number, .lit => try w.writeAll(node.text),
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

    var p = Parser{ .input = input, .gpa = gpa };
    const root = p.parseText() catch |err| switch (err) {
        error.Syntax => {
            try out.print("ERROR {d}\n", .{p.err_off});
            try out.flush();
            return;
        },
        error.OutOfMemory => return err,
    };

    if (p.surr) |off| {
        try out.print("SURROGATE {d}\n", .{off});
        try out.flush();
        return;
    }

    var best: ?Best = null;
    findDup(root, &best);
    if (best) |b| {
        try out.writeAll("DUPLICATE ");
        try writeStr(out, b.key);
        try out.writeByte('\n');
        try out.flush();
        return;
    }

    try emit(out, root);
    try out.writeByte('\n');
    try out.flush();
}
```