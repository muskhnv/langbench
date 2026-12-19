The program checks syntax, surrogates and duplicate keys in a single left-to-right pass, building a tree as it goes. It then reports the first failing check in the required order, or prints the canonical form.

**Syntax.** The recursive-descent parser has no backtracking, so it fails at the first byte that cannot continue any valid JSON text. That byte's offset (or the input length, if the input ends early) is exactly the required `ERROR` offset.

**Surrogates.** Inside a string, a high-surrogate escape is held as pending. The next item in the same string decides its fate:
- A low-surrogate `\u` escape pairs with it.
- Anything else, including the closing quote, makes it unpaired.

A low surrogate that is not consumed by a pair is unpaired. Unpaired escapes are found in increasing offset order, so the first one recorded is the one reported.

**Duplicate keys.**
- Each object's members are sorted by (decoded UTF-8 key bytes, original position). Byte order on UTF-8 equals code-point order.
- Equal keys end up adjacent. The second member of each equal group is that key's second occurrence.
- The earliest such occurrence across all objects is the one reported.
- The same sorted order is reused when printing the canonical form.

**Output.** Numbers and keywords are copied from the input as written. Strings are re-escaped from their decoded bytes.

**I/O.** Input and output use Linux syscalls (`std.os.linux.read`/`write`) directly, to avoid depending on the standard library's reader/writer API.

```zig
const std = @import("std");
const linux = std.os.linux;

const Member = struct { key: u32, val: u32, ord: u32 };
const K_OBJ: u8 = 0;
const K_ARR: u8 = 1;
const K_STR: u8 = 2;
const K_NUM: u8 = 3;
const K_LIT: u8 = 4;

const PErr = error{Syntax};

var in: []const u8 = undefined;
var pos: usize = 0;
var err_pos: usize = 0;
var kind: []u8 = undefined;
var na: []u32 = undefined;
var nb: []u32 = undefined;
var noff: []u32 = undefined;
var nn: u32 = 0;
var pool: []u8 = undefined;
var pl: usize = 0;
var items: []Member = undefined;
var il: usize = 0;
var stk: []Member = undefined;
var sl: usize = 0;
var surr: ?usize = null;
var dup_node: ?u32 = null;
var dup_off: usize = std.math.maxInt(usize);

var out: []u8 = undefined;
var ol: usize = 0;

fn fail(p: usize) PErr {
    err_pos = p;
    return error.Syntax;
}

fn newNode(k: u8, a: u32, b: u32, off: u32) u32 {
    const i = nn;
    nn += 1;
    kind[i] = k;
    na[i] = a;
    nb[i] = b;
    noff[i] = off;
    return i;
}

fn skipWs() void {
    while (pos < in.len) {
        const c = in[pos];
        if (c == ' ' or c == '\t' or c == '\n') pos += 1 else break;
    }
}

fn mark(off: usize) void {
    if (surr == null) surr = off;
}

fn put(cp: u32) void {
    if (cp < 0x80) {
        pool[pl] = @intCast(cp);
        pl += 1;
    } else if (cp < 0x800) {
        pool[pl] = @intCast(0xC0 | (cp >> 6));
        pool[pl + 1] = @intCast(0x80 | (cp & 0x3F));
        pl += 2;
    } else if (cp < 0x10000) {
        pool[pl] = @intCast(0xE0 | (cp >> 12));
        pool[pl + 1] = @intCast(0x80 | ((cp >> 6) & 0x3F));
        pool[pl + 2] = @intCast(0x80 | (cp & 0x3F));
        pl += 3;
    } else {
        pool[pl] = @intCast(0xF0 | (cp >> 18));
        pool[pl + 1] = @intCast(0x80 | ((cp >> 12) & 0x3F));
        pool[pl + 2] = @intCast(0x80 | ((cp >> 6) & 0x3F));
        pool[pl + 3] = @intCast(0x80 | (cp & 0x3F));
        pl += 4;
    }
}

fn hexv(c: u8) ?u32 {
    if (c >= '0' and c <= '9') return c - '0';
    if (c >= 'a' and c <= 'f') return c - 'a' + 10;
    if (c >= 'A' and c <= 'F') return c - 'A' + 10;
    return null;
}

fn parseString() PErr!u32 {
    const start = pos;
    pos += 1;
    const ps = pl;
    var pending: ?usize = null;
    var hv: u32 = 0;
    while (true) {
        if (pos >= in.len) return fail(in.len);
        const c = in[pos];
        if (c == '"') {
            if (pending) |p| {
                mark(p);
                put(hv);
                pending = null;
            }
            pos += 1;
            break;
        }
        if (c < 0x20) return fail(pos);
        if (c == '\\') {
            const esc = pos;
            pos += 1;
            if (pos >= in.len) return fail(in.len);
            const e = in[pos];
            if (e == 'u') {
                pos += 1;
                var v: u32 = 0;
                var k: usize = 0;
                while (k < 4) : (k += 1) {
                    if (pos >= in.len) return fail(in.len);
                    const h = hexv(in[pos]) orelse return fail(pos);
                    v = v * 16 + h;
                    pos += 1;
                }
                if (pending) |p| {
                    if (v >= 0xDC00 and v <= 0xDFFF) {
                        put(0x10000 + ((hv - 0xD800) << 10) + (v - 0xDC00));
                        pending = null;
                        continue;
                    } else {
                        mark(p);
                        put(hv);
                        pending = null;
                    }
                }
                if (v >= 0xD800 and v <= 0xDBFF) {
                    pending = esc;
                    hv = v;
                } else if (v >= 0xDC00 and v <= 0xDFFF) {
                    mark(esc);
                    put(v);
                } else {
                    put(v);
                }
            } else {
                const d: u8 = switch (e) {
                    '"' => '"',
                    '\\' => '\\',
                    '/' => '/',
                    'b' => 8,
                    'f' => 12,
                    'n' => '\n',
                    'r' => '\r',
                    't' => '\t',
                    else => return fail(pos),
                };
                pos += 1;
                if (pending) |p| {
                    mark(p);
                    put(hv);
                    pending = null;
                }
                pool[pl] = d;
                pl += 1;
            }
        } else {
            if (pending) |p| {
                mark(p);
                put(hv);
                pending = null;
            }
            pool[pl] = c;
            pl += 1;
            pos += 1;
        }
    }
    return newNode(K_STR, @intCast(ps), @intCast(pl - ps), @intCast(start));
}

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn parseNumber() PErr!u32 {
    const start = pos;
    if (in[pos] == '-') pos += 1;
    if (pos >= in.len) return fail(in.len);
    if (in[pos] == '0') {
        pos += 1;
    } else if (in[pos] >= '1' and in[pos] <= '9') {
        while (pos < in.len and isDigit(in[pos])) pos += 1;
    } else return fail(pos);
    if (pos < in.len and in[pos] == '.') {
        pos += 1;
        if (pos >= in.len) return fail(in.len);
        if (!isDigit(in[pos])) return fail(pos);
        while (pos < in.len and isDigit(in[pos])) pos += 1;
    }
    if (pos < in.len and (in[pos] == 'e' or in[pos] == 'E')) {
        pos += 1;
        if (pos < in.len and (in[pos] == '+' or in[pos] == '-')) pos += 1;
        if (pos >= in.len) return fail(in.len);
        if (!isDigit(in[pos])) return fail(pos);
        while (pos < in.len and isDigit(in[pos])) pos += 1;
    }
    return newNode(K_NUM, @intCast(start), @intCast(pos - start), @intCast(start));
}

fn parseLit(word: []const u8) PErr!u32 {
    const start = pos;
    for (word) |c| {
        if (pos >= in.len) return fail(in.len);
        if (in[pos] != c) return fail(pos);
        pos += 1;
    }
    return newNode(K_LIT, @intCast(start), @intCast(word.len), @intCast(start));
}

fn keyOf(n: u32) []const u8 {
    return pool[na[n] .. na[n] + nb[n]];
}

fn lessMember(_: void, a: Member, b: Member) bool {
    switch (std.mem.order(u8, keyOf(a.key), keyOf(b.key))) {
        .lt => return true,
        .gt => return false,
        .eq => return a.ord < b.ord,
    }
}

fn parseArray() PErr!u32 {
    const start = pos;
    pos += 1;
    const s0 = sl;
    skipWs();
    if (pos >= in.len) return fail(in.len);
    if (in[pos] == ']') {
        pos += 1;
    } else {
        while (true) {
            const v = try parseValue();
            stk[sl] = .{ .key = 0, .val = v, .ord = 0 };
            sl += 1;
            skipWs();
            if (pos >= in.len) return fail(in.len);
            if (in[pos] == ',') {
                pos += 1;
                skipWs();
                continue;
            }
            if (in[pos] == ']') {
                pos += 1;
                break;
            }
            return fail(pos);
        }
    }
    const cnt = sl - s0;
    const base = il;
    @memcpy(items[il .. il + cnt], stk[s0..sl]);
    il += cnt;
    sl = s0;
    return newNode(K_ARR, @intCast(base), @intCast(cnt), @intCast(start));
}

fn parseObject() PErr!u32 {
    const start = pos;
    pos += 1;
    const s0 = sl;
    skipWs();
    if (pos >= in.len) return fail(in.len);
    if (in[pos] == '}') {
        pos += 1;
    } else {
        var ord: u32 = 0;
        while (true) {
            if (pos >= in.len) return fail(in.len);
            if (in[pos] != '"') return fail(pos);
            const k = try parseString();
            skipWs();
            if (pos >= in.len) return fail(in.len);
            if (in[pos] != ':') return fail(pos);
            pos += 1;
            skipWs();
            const v = try parseValue();
            stk[sl] = .{ .key = k, .val = v, .ord = ord };
            ord += 1;
            sl += 1;
            skipWs();
            if (pos >= in.len) return fail(in.len);
            if (in[pos] == ',') {
                pos += 1;
                skipWs();
                continue;
            }
            if (in[pos] == '}') {
                pos += 1;
                break;
            }
            return fail(pos);
        }
    }
    const cnt = sl - s0;
    const base = il;
    @memcpy(items[il .. il + cnt], stk[s0..sl]);
    il += cnt;
    sl = s0;
    const sl_items = items[base .. base + cnt];
    std.mem.sort(Member, sl_items, {}, lessMember);
    var i: usize = 1;
    while (i < cnt) : (i += 1) {
        if (std.mem.eql(u8, keyOf(sl_items[i - 1].key), keyOf(sl_items[i].key))) {
            if (i < 2 or !std.mem.eql(u8, keyOf(sl_items[i - 2].key), keyOf(sl_items[i - 1].key))) {
                const off: usize = noff[sl_items[i].key];
                if (off < dup_off) {
                    dup_off = off;
                    dup_node = sl_items[i].key;
                }
            }
        }
    }
    return newNode(K_OBJ, @intCast(base), @intCast(cnt), @intCast(start));
}

fn parseValue() PErr!u32 {
    if (pos >= in.len) return fail(in.len);
    const c = in[pos];
    switch (c) {
        '{' => return parseObject(),
        '[' => return parseArray(),
        '"' => return parseString(),
        '-', '0'...'9' => return parseNumber(),
        't' => return parseLit("true"),
        'f' => return parseLit("false"),
        'n' => return parseLit("null"),
        else => return fail(c_pos()),
    }
}

fn c_pos() usize {
    return pos;
}

fn ob(c: u8) void {
    out[ol] = c;
    ol += 1;
}

fn os(s: []const u8) void {
    @memcpy(out[ol .. ol + s.len], s);
    ol += s.len;
}

fn onum(v: usize) void {
    var buf: [24]u8 = undefined;
    var i: usize = buf.len;
    var x = v;
    if (x == 0) {
        ob('0');
        return;
    }
    while (x > 0) {
        i -= 1;
        buf[i] = @intCast('0' + x % 10);
        x /= 10;
    }
    os(buf[i..]);
}

fn emitStr(n: u32) void {
    const hex = "0123456789abcdef";
    ob('"');
    for (keyOf(n)) |c| {
        switch (c) {
            '"' => os("\\\""),
            '\\' => os("\\\\"),
            8 => os("\\b"),
            12 => os("\\f"),
            '\n' => os("\\n"),
            '\r' => os("\\r"),
            '\t' => os("\\t"),
            else => {
                if (c < 0x20) {
                    os("\\u00");
                    ob(hex[c >> 4]);
                    ob(hex[c & 15]);
                } else ob(c);
            },
        }
    }
    ob('"');
}

fn emit(n: u32) void {
    switch (kind[n]) {
        K_STR => emitStr(n),
        K_NUM, K_LIT => os(in[na[n] .. na[n] + nb[n]]),
        K_ARR => {
            ob('[');
            var i: u32 = 0;
            while (i < nb[n]) : (i += 1) {
                if (i > 0) ob(',');
                emit(items[na[n] + i].val);
            }
            ob(']');
        },
        else => {
            ob('{');
            var i: u32 = 0;
            while (i < nb[n]) : (i += 1) {
                if (i > 0) ob(',');
                const m = items[na[n] + i];
                emitStr(m.key);
                ob(':');
                emit(m.val);
            }
            ob('}');
        },
    }
}

fn flush() void {
    var off: usize = 0;
    while (off < ol) {
        const rc = linux.write(1, out[off..].ptr, ol - off);
        if (@as(isize, @bitCast(rc)) <= 0) break;
        off += rc;
    }
}

pub fn main() void {
    const alloc = std.heap.page_allocator;
    const cap: usize = (1 << 21) + 16;
    const buf = alloc.alloc(u8, cap) catch return;
    var len: usize = 0;
    while (len < cap) {
        const rc = linux.read(0, buf[len..].ptr, cap - len);
        if (rc == 0) break;
        if (@as(isize, @bitCast(rc)) < 0) break;
        len += rc;
    }
    in = buf[0..len];
    const n = len + 4;
    kind = alloc.alloc(u8, n) catch return;
    na = alloc.alloc(u32, n) catch return;
    nb = alloc.alloc(u32, n) catch return;
    noff = alloc.alloc(u32, n) catch return;
    pool = alloc.alloc(u8, n * 2) catch return;
    items = alloc.alloc(Member, n) catch return;
    stk = alloc.alloc(Member, n) catch return;
    out = alloc.alloc(u8, n * 2 + 64) catch return;

    var root: u32 = 0;
    const ok = blk: {
        skipWs();
        root = parseValue() catch break :blk false;
        skipWs();
        if (pos < in.len) {
            err_pos = pos;
            break :blk false;
        }
        break :blk true;
    };
    if (!ok) {
        os("ERROR ");
        onum(err_pos);
        ob('\n');
        flush();
        return;
    }
    if (surr) |s| {
        os("SURROGATE ");
        onum(s);
        ob('\n');
        flush();
        return;
    }
    if (dup_node) |d| {
        os("DUPLICATE ");
        emitStr(d);
        ob('\n');
        flush();
        return;
    }
    emit(root);
    ob('\n');
    flush();
}
```