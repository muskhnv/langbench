```zig
const std = @import("std");

const PErr = error{ Syntax, OutOfMemory };
const AErr = std.mem.Allocator.Error;

const Node = union(enum) {
    obj: []Member,
    arr: []Node,
    str: []const u8,
    num: []const u8,
    t,
    f,
    n,
};

const Member = struct {
    key: []const u8,
    pos: usize,
    val: Node,
};

var s: []const u8 = &.{};
var pos: usize = 0;
var err_pos: usize = 0;
var surr: ?usize = null;
var dup_pos: ?usize = null;
var dup_key: []const u8 = &.{};
var gal: std.mem.Allocator = undefined;
var nstk: std.ArrayList(Node) = .empty;
var mstk: std.ArrayList(Member) = .empty;
var sbuf: std.ArrayList(u8) = .empty;
var out: std.ArrayList(u8) = .empty;

fn fail() PErr {
    err_pos = pos;
    return error.Syntax;
}

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn hexval(c: u8) ?u32 {
    return switch (c) {
        '0'...'9' => @as(u32, c - '0'),
        'a'...'f' => @as(u32, c - 'a') + 10,
        'A'...'F' => @as(u32, c - 'A') + 10,
        else => null,
    };
}

fn skipWs() void {
    while (pos < s.len and (s[pos] == ' ' or s[pos] == '\t' or s[pos] == '\n')) pos += 1;
}

fn recordSurr(p: usize) void {
    if (surr == null or p < surr.?) surr = p;
}

fn appendCp(cp: u32) AErr!void {
    if (cp < 0x80) {
        try sbuf.append(gal, @intCast(cp));
    } else if (cp < 0x800) {
        try sbuf.append(gal, @intCast(0xC0 | (cp >> 6)));
        try sbuf.append(gal, @intCast(0x80 | (cp & 0x3F)));
    } else if (cp < 0x10000) {
        try sbuf.append(gal, @intCast(0xE0 | (cp >> 12)));
        try sbuf.append(gal, @intCast(0x80 | ((cp >> 6) & 0x3F)));
        try sbuf.append(gal, @intCast(0x80 | (cp & 0x3F)));
    } else {
        try sbuf.append(gal, @intCast(0xF0 | (cp >> 18)));
        try sbuf.append(gal, @intCast(0x80 | ((cp >> 12) & 0x3F)));
        try sbuf.append(gal, @intCast(0x80 | ((cp >> 6) & 0x3F)));
        try sbuf.append(gal, @intCast(0x80 | (cp & 0x3F)));
    }
}

fn hex4() PErr!u32 {
    var v: u32 = 0;
    var i: usize = 0;
    while (i < 4) : (i += 1) {
        if (pos >= s.len) return fail();
        const h = hexval(s[pos]) orelse return fail();
        v = v * 16 + h;
        pos += 1;
    }
    return v;
}

fn peekLow() ?u32 {
    if (pos + 6 > s.len) return null;
    if (s[pos] != '\\' or s[pos + 1] != 'u') return null;
    var v: u32 = 0;
    var i: usize = 0;
    while (i < 4) : (i += 1) {
        const h = hexval(s[pos + 2 + i]) orelse return null;
        v = v * 16 + h;
    }
    if (v >= 0xDC00 and v <= 0xDFFF) return v;
    return null;
}

fn parseString() PErr![]const u8 {
    pos += 1;
    sbuf.clearRetainingCapacity();
    while (true) {
        if (pos >= s.len) return fail();
        const c = s[pos];
        if (c == '"') {
            pos += 1;
            break;
        }
        if (c < 0x20) return fail();
        if (c != '\\') {
            try sbuf.append(gal, c);
            pos += 1;
            continue;
        }
        const bs = pos;
        pos += 1;
        if (pos >= s.len) return fail();
        const e = s[pos];
        switch (e) {
            '"', '\\', '/' => {
                try sbuf.append(gal, e);
                pos += 1;
            },
            'b' => {
                try sbuf.append(gal, 8);
                pos += 1;
            },
            'f' => {
                try sbuf.append(gal, 12);
                pos += 1;
            },
            'n' => {
                try sbuf.append(gal, 10);
                pos += 1;
            },
            'r' => {
                try sbuf.append(gal, 13);
                pos += 1;
            },
            't' => {
                try sbuf.append(gal, 9);
                pos += 1;
            },
            'u' => {
                pos += 1;
                const cp = try hex4();
                if (cp >= 0xD800 and cp <= 0xDBFF) {
                    if (peekLow()) |lo| {
                        pos += 6;
                        try appendCp(0x10000 + (cp - 0xD800) * 0x400 + (lo - 0xDC00));
                    } else {
                        recordSurr(bs);
                    }
                } else if (cp >= 0xDC00 and cp <= 0xDFFF) {
                    recordSurr(bs);
                } else {
                    try appendCp(cp);
                }
            },
            else => return fail(),
        }
    }
    return gal.dupe(u8, sbuf.items);
}

fn expectLit(lit: []const u8) PErr!void {
    for (lit) |ch| {
        if (pos >= s.len or s[pos] != ch) return fail();
        pos += 1;
    }
}

fn parseNumber() PErr!Node {
    const start = pos;
    if (s[pos] == '-') pos += 1;
    if (pos >= s.len) return fail();
    if (s[pos] == '0') {
        pos += 1;
    } else if (s[pos] >= '1' and s[pos] <= '9') {
        pos += 1;
        while (pos < s.len and isDigit(s[pos])) pos += 1;
    } else {
        return fail();
    }
    if (pos < s.len and s[pos] == '.') {
        pos += 1;
        if (pos >= s.len or !isDigit(s[pos])) return fail();
        while (pos < s.len and isDigit(s[pos])) pos += 1;
    }
    if (pos < s.len and (s[pos] == 'e' or s[pos] == 'E')) {
        pos += 1;
        if (pos < s.len and (s[pos] == '+' or s[pos] == '-')) pos += 1;
        if (pos >= s.len or !isDigit(s[pos])) return fail();
        while (pos < s.len and isDigit(s[pos])) pos += 1;
    }
    return .{ .num = s[start..pos] };
}

fn memberLess(ctx: void, a: Member, b: Member) bool {
    _ = ctx;
    const o = std.mem.order(u8, a.key, b.key);
    if (o != .eq) return o == .lt;
    return a.pos < b.pos;
}

fn parseObject() PErr!Node {
    pos += 1;
    skipWs();
    const base = mstk.items.len;
    if (pos < s.len and s[pos] == '}') {
        pos += 1;
        return .{ .obj = try gal.dupe(Member, mstk.items[base..base]) };
    }
    while (true) {
        if (pos >= s.len or s[pos] != '"') return fail();
        const kp = pos;
        const key = try parseString();
        skipWs();
        if (pos >= s.len or s[pos] != ':') return fail();
        pos += 1;
        skipWs();
        const v = try parseValue();
        try mstk.append(gal, .{ .key = key, .pos = kp, .val = v });
        skipWs();
        if (pos >= s.len) return fail();
        if (s[pos] == ',') {
            pos += 1;
            skipWs();
            continue;
        }
        if (s[pos] == '}') {
            pos += 1;
            break;
        }
        return fail();
    }
    const ms = try gal.dupe(Member, mstk.items[base..]);
    mstk.shrinkRetainingCapacity(base);
    std.mem.sort(Member, ms, {}, memberLess);
    var i: usize = 1;
    while (i < ms.len) : (i += 1) {
        if (std.mem.eql(u8, ms[i - 1].key, ms[i].key)) {
            const p = ms[i].pos;
            if (dup_pos == null or p < dup_pos.?) {
                dup_pos = p;
                dup_key = ms[i].key;
            }
        }
    }
    return .{ .obj = ms };
}

fn parseArray() PErr!Node {
    pos += 1;
    skipWs();
    const base = nstk.items.len;
    if (pos < s.len and s[pos] == ']') {
        pos += 1;
        return .{ .arr = try gal.dupe(Node, nstk.items[base..base]) };
    }
    while (true) {
        const v = try parseValue();
        try nstk.append(gal, v);
        skipWs();
        if (pos >= s.len) return fail();
        if (s[pos] == ',') {
            pos += 1;
            skipWs();
            continue;
        }
        if (s[pos] == ']') {
            pos += 1;
            break;
        }
        return fail();
    }
    const arr = try gal.dupe(Node, nstk.items[base..]);
    nstk.shrinkRetainingCapacity(base);
    return .{ .arr = arr };
}

fn parseValue() PErr!Node {
    if (pos >= s.len) return fail();
    switch (s[pos]) {
        '{' => return parseObject(),
        '[' => return parseArray(),
        '"' => {
            const str = try parseString();
            return .{ .str = str };
        },
        '-', '0'...'9' => return parseNumber(),
        't' => {
            try expectLit("true");
            return .t;
        },
        'f' => {
            try expectLit("false");
            return .f;
        },
        'n' => {
            try expectLit("null");
            return .n;
        },
        else => return fail(),
    }
}

fn parseTop() PErr!Node {
    skipWs();
    const v = try parseValue();
    skipWs();
    if (pos != s.len) return fail();
    return v;
}

fn writeStr(b: []const u8) AErr!void {
    const hexd = "0123456789abcdef";
    try out.append(gal, '"');
    for (b) |c| {
        switch (c) {
            '"' => try out.appendSlice(gal, "\\\""),
            '\\' => try out.appendSlice(gal, "\\\\"),
            8 => try out.appendSlice(gal, "\\b"),
            12 => try out.appendSlice(gal, "\\f"),
            10 => try out.appendSlice(gal, "\\n"),
            13 => try out.appendSlice(gal, "\\r"),
            9 => try out.appendSlice(gal, "\\t"),
            else => {
                if (c < 0x20) {
                    try out.appendSlice(gal, "\\u00");
                    try out.append(gal, hexd[c >> 4]);
                    try out.append(gal, hexd[c & 15]);
                } else {
                    try out.append(gal, c);
                }
            },
        }
    }
    try out.append(gal, '"');
}

fn emit(n: Node) AErr!void {
    switch (n) {
        .obj => |ms| {
            try out.append(gal, '{');
            for (ms, 0..) |m, i| {
                if (i > 0) try out.append(gal, ',');
                try writeStr(m.key);
                try out.append(gal, ':');
                try emit(m.val);
            }
            try out.append(gal, '}');
        },
        .arr => |xs| {
            try out.append(gal, '[');
            for (xs, 0..) |x, i| {
                if (i > 0) try out.append(gal, ',');
                try emit(x);
            }
            try out.append(gal, ']');
        },
        .str => |b| try writeStr(b),
        .num => |b| try out.appendSlice(gal, b),
        .t => try out.appendSlice(gal, "true"),
        .f => try out.appendSlice(gal, "false"),
        .n => try out.appendSlice(gal, "null"),
    }
}

pub fn main() !void {
    var arena = std.heap.ArenaAllocator.init(std.heap.page_allocator);
    defer arena.deinit();
    gal = arena.allocator();

    const stdin = std.fs.File.stdin();
    var input: std.ArrayList(u8) = .empty;
    var chunk: [65536]u8 = undefined;
    while (true) {
        const n = try stdin.read(&chunk);
        if (n == 0) break;
        try input.appendSlice(gal, chunk[0..n]);
    }
    s = input.items;

    const stdout = std.fs.File.stdout();

    const root = parseTop() catch |e| switch (e) {
        error.Syntax => {
            const msg = try std.fmt.allocPrint(gal, "ERROR {d}\n", .{err_pos});
            try stdout.writeAll(msg);
            return;
        },
        error.OutOfMemory => return e,
    };

    if (surr) |sp| {
        const msg = try std.fmt.allocPrint(gal, "SURROGATE {d}\n", .{sp});
        try stdout.writeAll(msg);
        return;
    }
    if (dup_pos != null) {
        try out.appendSlice(gal, "DUPLICATE ");
        try writeStr(dup_key);
        try out.append(gal, '\n');
        try stdout.writeAll(out.items);
        return;
    }
    try emit(root);
    try out.append(gal, '\n');
    try stdout.writeAll(out.items);
}
```