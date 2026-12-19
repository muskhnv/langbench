const std = @import("std");

// One pass of recursive descent validates the input, decodes strings and
// builds a flat tree. Every object's members are sorted by decoded key when
// the object closes, which also brings duplicate keys next to each other.

const Kind = enum { string, raw, array, object };

const Span = struct {
    start: usize = 0,
    len: usize = 0,

    fn of(sp: Span, s: []const u8) []const u8 {
        return s[sp.start..][0..sp.len];
    }
};

const Value = struct {
    kind: Kind,
    // string: span in `dec`; raw (number or literal): span in the input;
    // array/object: span in `kids`.
    span: Span = .{},
    key: Span = .{}, // object members: decoded key in `dec`
    key_pos: usize = 0, // object members: input offset of the key
};

const Error = error{ Syntax, OutOfMemory };

const Parser = struct {
    gpa: std.mem.Allocator,
    s: []const u8,
    pos: usize = 0,
    err_off: usize = 0, // set when error.Syntax is returned
    dec: []u8, // decoded strings; never longer than the input
    dec_len: usize = 0,
    stack: std.ArrayList(Value) = .empty, // children of the open containers
    kids: std.ArrayList(Value) = .empty, // children of the closed ones
    first_surrogate: ?usize = null, // backslash of the first unpaired surrogate escape
    dup: ?Value = null, // the member whose key repeats earliest in the input

    fn fail(p: *Parser, off: usize) error{Syntax} {
        p.err_off = off;
        return error.Syntax;
    }

    fn peek(p: *Parser) error{Syntax}!u8 {
        if (p.pos >= p.s.len) return p.fail(p.s.len);
        return p.s[p.pos];
    }

    fn at(p: *const Parser, i: usize) ?u8 {
        return if (i < p.s.len) p.s[i] else null;
    }

    fn expect(p: *Parser, c: u8) error{Syntax}!void {
        if (try p.peek() != c) return p.fail(p.pos);
        p.pos += 1;
    }

    fn skipWs(p: *Parser) void {
        while (p.at(p.pos)) |c| : (p.pos += 1) {
            if (c != ' ' and c != '\t' and c != '\n') break;
        }
    }

    fn skipDigits(p: *Parser) void {
        while (p.at(p.pos)) |c| : (p.pos += 1) {
            if (!std.ascii.isDigit(c)) break;
        }
    }

    /// Reads up to four hex digits at s[i..]; `count` says how many there were.
    fn hex4(p: *const Parser, i: usize) struct { value: u21, count: usize } {
        var v: u21 = 0;
        for (0..4) |k| {
            const c = p.at(i + k) orelse return .{ .value = v, .count = k };
            const d = std.fmt.charToDigit(c, 16) catch return .{ .value = v, .count = k };
            v = v * 16 + d;
        }
        return .{ .value = v, .count = 4 };
    }

    fn putUtf8(p: *Parser, cp: u21) void {
        // Lone surrogates are encoded too; such documents are rejected anyway.
        const b = p.dec[p.dec_len..];
        if (cp < 0x80) {
            b[0] = @intCast(cp);
            p.dec_len += 1;
        } else if (cp < 0x800) {
            b[0] = @intCast(0xC0 | (cp >> 6));
            b[1] = @intCast(0x80 | (cp & 0x3F));
            p.dec_len += 2;
        } else if (cp < 0x10000) {
            b[0] = @intCast(0xE0 | (cp >> 12));
            b[1] = @intCast(0x80 | ((cp >> 6) & 0x3F));
            b[2] = @intCast(0x80 | (cp & 0x3F));
            p.dec_len += 3;
        } else {
            b[0] = @intCast(0xF0 | (cp >> 18));
            b[1] = @intCast(0x80 | ((cp >> 12) & 0x3F));
            b[2] = @intCast(0x80 | ((cp >> 6) & 0x3F));
            b[3] = @intCast(0x80 | (cp & 0x3F));
            p.dec_len += 4;
        }
    }

    /// s[pos] == '"'. Decodes the string into `dec` and returns its span there.
    fn string(p: *Parser) error{Syntax}!Span {
        const start = p.dec_len;
        p.pos += 1;
        while (true) {
            const c = try p.peek();
            if (c == '"') break;
            if (c < 0x20) return p.fail(p.pos);
            if (c != '\\') {
                p.dec[p.dec_len] = c;
                p.dec_len += 1;
                p.pos += 1;
                continue;
            }
            const backslash = p.pos;
            p.pos += 1;
            const e = try p.peek();
            p.pos += 1;
            const short: u8 = switch (e) {
                '"', '\\', '/' => e,
                'b' => 0x08,
                'f' => 0x0C,
                'n' => '\n',
                'r' => '\r',
                't' => '\t',
                'u' => {
                    const h = p.hex4(p.pos);
                    if (h.count < 4) return p.fail(p.pos + h.count);
                    p.pos += 4;
                    p.putUtf8(p.escape(h.value, backslash));
                    continue;
                },
                else => return p.fail(p.pos - 1),
            };
            p.dec[p.dec_len] = short;
            p.dec_len += 1;
        }
        p.pos += 1;
        return .{ .start = start, .len = p.dec_len - start };
    }

    /// Resolves the code unit `v` of a `\u` escape that ends at `pos`,
    /// consuming a following low-surrogate escape when they form a pair.
    fn escape(p: *Parser, v: u21, backslash: usize) u21 {
        if (v >= 0xD800 and v <= 0xDBFF and p.at(p.pos) == '\\' and p.at(p.pos + 1) == 'u') {
            const low = p.hex4(p.pos + 2);
            if (low.count == 4 and low.value >= 0xDC00 and low.value <= 0xDFFF) {
                p.pos += 6;
                return 0x10000 + ((v - 0xD800) << 10) + (low.value - 0xDC00);
            }
        }
        if (v >= 0xD800 and v <= 0xDFFF and p.first_surrogate == null) p.first_surrogate = backslash;
        return v;
    }

    fn number(p: *Parser) error{Syntax}!void {
        if (try p.peek() == '-') p.pos += 1;
        switch (try p.peek()) {
            '0' => p.pos += 1,
            '1'...'9' => p.skipDigits(),
            else => return p.fail(p.pos),
        }
        if (p.at(p.pos) == '.') {
            p.pos += 1;
            if (!std.ascii.isDigit(try p.peek())) return p.fail(p.pos);
            p.skipDigits();
        }
        if (p.at(p.pos) == 'e' or p.at(p.pos) == 'E') {
            p.pos += 1;
            if (p.at(p.pos) == '+' or p.at(p.pos) == '-') p.pos += 1;
            if (!std.ascii.isDigit(try p.peek())) return p.fail(p.pos);
            p.skipDigits();
        }
    }

    fn keyLess(p: *const Parser, a: Value, b: Value) bool {
        return switch (std.mem.order(u8, a.key.of(p.dec), b.key.of(p.dec))) {
            .lt => true,
            .gt => false,
            .eq => a.key_pos < b.key_pos,
        };
    }

    /// Moves the children pushed since `base` from the stack into `kids`.
    fn close(p: *Parser, v: *Value, base: usize) Error!void {
        const children = p.stack.items[base..];
        if (v.kind == .object) {
            // Byte order of UTF-8 is code point order; ties keep input order,
            // so equal keys end up adjacent with the first repeat second.
            std.mem.sort(Value, children, p, keyLess);
            var i: usize = 1;
            while (i < children.len) : (i += 1) {
                const m = children[i];
                if (std.mem.eql(u8, m.key.of(p.dec), children[i - 1].key.of(p.dec)) and
                    (p.dup == null or m.key_pos < p.dup.?.key_pos)) p.dup = m;
            }
        }
        v.span = .{ .start = p.kids.items.len, .len = children.len };
        try p.kids.appendSlice(p.gpa, children);
        p.stack.shrinkRetainingCapacity(base);
    }

    fn value(p: *Parser) Error!Value {
        const start = p.pos;
        switch (try p.peek()) {
            '[', '{' => |c| {
                const is_obj = c == '{';
                const closer: u8 = if (is_obj) '}' else ']';
                var v: Value = .{ .kind = if (is_obj) .object else .array };
                const base = p.stack.items.len;
                p.pos += 1;
                p.skipWs();
                if (try p.peek() != closer) {
                    while (true) {
                        var key: Span = .{};
                        var key_pos: usize = 0;
                        if (is_obj) {
                            if (try p.peek() != '"') return p.fail(p.pos);
                            key_pos = p.pos;
                            key = try p.string();
                            p.skipWs();
                            try p.expect(':');
                            p.skipWs();
                        }
                        var item = try p.value();
                        item.key = key;
                        item.key_pos = key_pos;
                        try p.stack.append(p.gpa, item);
                        p.skipWs();
                        if (try p.peek() == closer) break;
                        try p.expect(',');
                        p.skipWs();
                    }
                }
                p.pos += 1;
                try p.close(&v, base);
                return v;
            },
            '"' => return .{ .kind = .string, .span = try p.string() },
            '-', '0'...'9' => try p.number(),
            't', 'f', 'n' => |c| {
                const lit = switch (c) {
                    't' => "true",
                    'f' => "false",
                    else => "null",
                };
                for (lit) |b| try p.expect(b);
            },
            else => return p.fail(p.pos),
        }
        return .{ .kind = .raw, .span = .{ .start = start, .len = p.pos - start } };
    }

    fn document(p: *Parser) Error!Value {
        p.skipWs();
        const root = try p.value();
        p.skipWs();
        if (p.pos < p.s.len) return p.fail(p.pos);
        return root;
    }
};

fn writeString(w: *std.Io.Writer, s: []const u8) std.Io.Writer.Error!void {
    const hex = "0123456789abcdef";
    try w.writeByte('"');
    for (s) |c| {
        switch (c) {
            '"' => try w.writeAll("\\\""),
            '\\' => try w.writeAll("\\\\"),
            0x08 => try w.writeAll("\\b"),
            0x0C => try w.writeAll("\\f"),
            '\n' => try w.writeAll("\\n"),
            '\r' => try w.writeAll("\\r"),
            '\t' => try w.writeAll("\\t"),
            0...0x07, 0x0B, 0x0E...0x1F => try w.writeAll(&.{ '\\', 'u', '0', '0', hex[c >> 4], hex[c & 15] }),
            else => try w.writeByte(c),
        }
    }
    try w.writeByte('"');
}

fn emit(w: *std.Io.Writer, p: *const Parser, v: Value) std.Io.Writer.Error!void {
    switch (v.kind) {
        .string => try writeString(w, v.span.of(p.dec)),
        .raw => try w.writeAll(v.span.of(p.s)),
        .array, .object => {
            const is_obj = v.kind == .object;
            try w.writeByte(if (is_obj) '{' else '[');
            for (p.kids.items[v.span.start..][0..v.span.len], 0..) |item, i| {
                if (i > 0) try w.writeByte(',');
                if (is_obj) {
                    try writeString(w, item.key.of(p.dec));
                    try w.writeByte(':');
                }
                try emit(w, p, item);
            }
            try w.writeByte(if (is_obj) '}' else ']');
        },
    }
}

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

    const dec = try gpa.alloc(u8, data.len);
    defer gpa.free(dec);
    var p: Parser = .{ .gpa = gpa, .s = data, .dec = dec };
    defer p.stack.deinit(gpa);
    defer p.kids.deinit(gpa);

    if (p.document()) |root| {
        if (p.first_surrogate) |off| {
            try w.print("SURROGATE {d}\n", .{off});
        } else if (p.dup) |m| {
            try w.writeAll("DUPLICATE ");
            try writeString(w, m.key.of(dec));
            try w.writeByte('\n');
        } else {
            try emit(w, &p, root);
            try w.writeByte('\n');
        }
    } else |err| switch (err) {
        error.Syntax => try w.print("ERROR {d}\n", .{p.err_off}),
        else => |e| return e,
    }
    try w.flush();
}
