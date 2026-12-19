The program checks the whole input for syntax first and builds a tree as it goes. It then reports the first unpaired surrogate or the earliest duplicate key, and otherwise prints the canonical form.

- **Syntax errors.** JSON can be parsed one character at a time with no backtracking. So the first byte that the recursive-descent parser rejects is exactly the end of the longest valid prefix, and that offset is what `ERROR` prints. If the input runs out first, the offset is the input length.
- **Strings.** Escapes are decoded into a shared buffer as UTF-8. A high-surrogate escape is held as pending. It pairs only if the very next item is a low-surrogate escape. Anything else marks it unpaired, at the offset of its backslash.
- **Objects.** When an object closes, its members are sorted by decoded key bytes, with the input offset as tie-break. Byte order of UTF-8 is the same as code point order. Equal neighbours in that sorted list give the duplicate candidates. The smallest second-occurrence offset across all objects is the one reported. The same sorted order is reused for output.
- **Toolchain.** I/O goes through raw `std.os.linux` read/write calls rather than the `std.io` API, because that API has changed across recent Zig versions. This ties the program to Linux. It has not been compiled or run here.

```zig
const std = @import("std");
const linux = std.os.linux;

const Kind = enum(u8) { str, raw, arr, obj };
const Node = struct { kind: Kind, a: u32, b: u32 };
const Mem = struct { ks: u32, kl: u32, koff: u32, val: u32 };

var s: []const u8 = undefined;
var n: usize = 0;
var err_pos: usize = 0;
var nodes: []Node = undefined;
var nn: usize = 0;
var kids: []u32 = undefined;
var nk: usize = 0;
var tkids: []u32 = undefined;
var ntk: usize = 0;
var mems: []Mem = undefined;
var nm: usize = 0;
var tmems: []Mem = undefined;
var ntm: usize = 0;
var dec: []u8 = undefined;
var nd: usize = 0;
var sur_min: usize = std.math.maxInt(usize);
var dup_off: usize = std.math.maxInt(usize);
var dup_ks: usize = 0;
var dup_kl: usize = 0;
var last: u32 = 0;
var str_s: usize = 0;
var str_l: usize = 0;

var out: []u8 = undefined;
var ob: usize = 0;

const PErr = error{Syntax};

fn fail(p: usize) PErr {
    err_pos = p;
    return error.Syntax;
}

fn skipWs(start: usize) usize {
    var i = start;
    while (i < n and (s[i] == ' ' or s[i] == '\t' or s[i] == '\n')) i += 1;
    return i;
}

fn hexVal(c: u8) ?u32 {
    if (c >= '0' and c <= '9') return c - '0';
    if (c >= 'a' and c <= 'f') return c - 'a' + 10;
    if (c >= 'A' and c <= 'F') return c - 'A' + 10;
    return null;
}

fn emit(cp: u32) void {
    if (cp < 0x80) {
        dec[nd] = @intCast(cp);
        nd += 1;
    } else if (cp < 0x800) {
        dec[nd] = @intCast(0xC0 | (cp >> 6));
        dec[nd + 1] = @intCast(0x80 | (cp & 0x3F));
        nd += 2;
    } else if (cp < 0x10000) {
        dec[nd] = @intCast(0xE0 | (cp >> 12));
        dec[nd + 1] = @intCast(0x80 | ((cp >> 6) & 0x3F));
        dec[nd + 2] = @intCast(0x80 | (cp & 0x3F));
        nd += 3;
    } else {
        dec[nd] = @intCast(0xF0 | (cp >> 18));
        dec[nd + 1] = @intCast(0x80 | ((cp >> 12) & 0x3F));
        dec[nd + 2] = @intCast(0x80 | ((cp >> 6) & 0x3F));
        dec[nd + 3] = @intCast(0x80 | (cp & 0x3F));
        nd += 4;
    }
}

fn unpaired(off: usize) void {
    if (off < sur_min) sur_min = off;
}

const PH = struct {
    has: bool = false,
    v: u32 = 0,
    off: usize = 0,
    fn flush(self: *PH) void {
        if (self.has) {
            unpaired(self.off);
            emit(self.v);
            self.has = false;
        }
    }
};

fn parseString(start: usize) PErr!usize {
    var i = start + 1;
    const ds = nd;
    var ph = PH{};
    while (true) {
        if (i >= n) return fail(n);
        const c = s[i];
        if (c == '"') break;
        if (c < 0x20) return fail(i);
        if (c != '\\') {
            ph.flush();
            dec[nd] = c;
            nd += 1;
            i += 1;
            continue;
        }
        if (i + 1 >= n) return fail(n);
        const e = s[i + 1];
        if (e == 'u') {
            var v: u32 = 0;
            var k: usize = 0;
            while (k < 4) : (k += 1) {
                const p = i + 2 + k;
                if (p >= n) return fail(n);
                const h = hexVal(s[p]) orelse return fail(p);
                v = v * 16 + h;
            }
            if (ph.has and v >= 0xDC00 and v <= 0xDFFF) {
                const cp = 0x10000 + ((ph.v - 0xD800) << 10) + (v - 0xDC00);
                emit(cp);
                ph.has = false;
            } else {
                ph.flush();
                if (v >= 0xD800 and v <= 0xDBFF) {
                    ph.has = true;
                    ph.v = v;
                    ph.off = i;
                } else if (v >= 0xDC00 and v <= 0xDFFF) {
                    unpaired(i);
                    emit(v);
                } else {
                    emit(v);
                }
            }
            i += 6;
        } else {
            const ch: u8 = switch (e) {
                '"' => '"',
                '\\' => '\\',
                '/' => '/',
                'b' => 8,
                'f' => 12,
                'n' => 10,
                'r' => 13,
                't' => 9,
                else => return fail(i + 1),
            };
            ph.flush();
            dec[nd] = ch;
            nd += 1;
            i += 2;
        }
    }
    ph.flush();
    str_s = ds;
    str_l = nd - ds;
    return i + 1;
}

fn addNode(kind: Kind, a: usize, b: usize) void {
    nodes[nn] = .{ .kind = kind, .a = @intCast(a), .b = @intCast(b) };
    last = @intCast(nn);
    nn += 1;
}

fn lit(start: usize, word: []const u8) PErr!usize {
    for (word, 0..) |ch, k| {
        const p = start + k;
        if (p >= n) return fail(n);
        if (s[p] != ch) return fail(p);
    }
    return start + word.len;
}

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn keyOf(m: Mem) []const u8 {
    return dec[m.ks .. m.ks + m.kl];
}

fn memLess(_: void, a: Mem, b: Mem) bool {
    switch (std.mem.order(u8, keyOf(a), keyOf(b))) {
        .lt => return true,
        .gt => return false,
        .eq => return a.koff < b.koff,
    }
}

fn parseValue(start: usize) PErr!usize {
    if (start >= n) return fail(n);
    const c = s[start];
    switch (c) {
        '"' => {
            const e = try parseString(start);
            addNode(.str, str_s, str_l);
            return e;
        },
        '-', '0'...'9' => {
            var i = start;
            if (s[i] == '-') i += 1;
            if (i >= n) return fail(n);
            if (s[i] == '0') {
                i += 1;
            } else if (s[i] >= '1' and s[i] <= '9') {
                while (i < n and isDigit(s[i])) i += 1;
            } else return fail(i);
            if (i < n and s[i] == '.') {
                i += 1;
                if (i >= n) return fail(n);
                if (!isDigit(s[i])) return fail(i);
                while (i < n and isDigit(s[i])) i += 1;
            }
            if (i < n and (s[i] == 'e' or s[i] == 'E')) {
                i += 1;
                if (i < n and (s[i] == '+' or s[i] == '-')) i += 1;
                if (i >= n) return fail(n);
                if (!isDigit(s[i])) return fail(i);
                while (i < n and isDigit(s[i])) i += 1;
            }
            addNode(.raw, start, i - start);
            return i;
        },
        't' => {
            const e = try lit(start, "true");
            addNode(.raw, start, 4);
            return e;
        },
        'f' => {
            const e = try lit(start, "false");
            addNode(.raw, start, 5);
            return e;
        },
        'n' => {
            const e = try lit(start, "null");
            addNode(.raw, start, 4);
            return e;
        },
        '[' => {
            var i = skipWs(start + 1);
            const base = ntk;
            if (i < n and s[i] == ']') {
                i += 1;
            } else {
                while (true) {
                    i = try parseValue(i);
                    tkids[ntk] = last;
                    ntk += 1;
                    i = skipWs(i);
                    if (i >= n) return fail(n);
                    if (s[i] == ',') {
                        i = skipWs(i + 1);
                        continue;
                    }
                    if (s[i] == ']') {
                        i += 1;
                        break;
                    }
                    return fail(i);
                }
            }
            const cnt = ntk - base;
            const st = nk;
            var j: usize = 0;
            while (j < cnt) : (j += 1) kids[nk + j] = tkids[base + j];
            nk += cnt;
            ntk = base;
            addNode(.arr, st, cnt);
            return i;
        },
        '{' => {
            var i = skipWs(start + 1);
            const base = ntm;
            if (i < n and s[i] == '}') {
                i += 1;
            } else {
                while (true) {
                    if (i >= n) return fail(n);
                    if (s[i] != '"') return fail(i);
                    const koff = i;
                    i = try parseString(i);
                    const ks = str_s;
                    const kl = str_l;
                    i = skipWs(i);
                    if (i >= n) return fail(n);
                    if (s[i] != ':') return fail(i);
                    i = skipWs(i + 1);
                    i = try parseValue(i);
                    tmems[ntm] = .{ .ks = @intCast(ks), .kl = @intCast(kl), .koff = @intCast(koff), .val = last };
                    ntm += 1;
                    i = skipWs(i);
                    if (i >= n) return fail(n);
                    if (s[i] == ',') {
                        i = skipWs(i + 1);
                        continue;
                    }
                    if (s[i] == '}') {
                        i += 1;
                        break;
                    }
                    return fail(i);
                }
            }
            const cnt = ntm - base;
            const st = nm;
            var j: usize = 0;
            while (j < cnt) : (j += 1) mems[nm + j] = tmems[base + j];
            nm += cnt;
            ntm = base;
            const sl = mems[st .. st + cnt];
            std.mem.sort(Mem, sl, {}, memLess);
            j = 1;
            while (j < cnt) : (j += 1) {
                if (std.mem.eql(u8, keyOf(sl[j]), keyOf(sl[j - 1]))) {
                    if (sl[j].koff < dup_off) {
                        dup_off = sl[j].koff;
                        dup_ks = sl[j].ks;
                        dup_kl = sl[j].kl;
                    }
                }
            }
            addNode(.obj, st, cnt);
            return i;
        },
        else => return fail(start),
    }
}

fn put(c: u8) void {
    out[ob] = c;
    ob += 1;
}

fn putSlice(x: []const u8) void {
    for (x) |c| put(c);
}

fn putNum(v: usize) void {
    var buf: [32]u8 = undefined;
    var k: usize = 0;
    var x = v;
    if (x == 0) {
        put('0');
        return;
    }
    while (x > 0) {
        buf[k] = @intCast('0' + x % 10);
        x /= 10;
        k += 1;
    }
    while (k > 0) {
        k -= 1;
        put(buf[k]);
    }
}

fn writeStr(x: []const u8) void {
    const hx = "0123456789abcdef";
    put('"');
    for (x) |c| {
        switch (c) {
            '"' => putSlice("\\\""),
            '\\' => putSlice("\\\\"),
            8 => putSlice("\\b"),
            12 => putSlice("\\f"),
            10 => putSlice("\\n"),
            13 => putSlice("\\r"),
            9 => putSlice("\\t"),
            else => {
                if (c < 0x20) {
                    putSlice("\\u00");
                    put(hx[c >> 4]);
                    put(hx[c & 15]);
                } else put(c);
            },
        }
    }
    put('"');
}

fn writeNode(idx: u32) void {
    const nd_ = nodes[idx];
    switch (nd_.kind) {
        .str => writeStr(dec[nd_.a .. nd_.a + nd_.b]),
        .raw => putSlice(s[nd_.a .. nd_.a + nd_.b]),
        .arr => {
            put('[');
            var j: usize = 0;
            while (j < nd_.b) : (j += 1) {
                if (j > 0) put(',');
                writeNode(kids[nd_.a + j]);
            }
            put(']');
        },
        .obj => {
            put('{');
            var j: usize = 0;
            while (j < nd_.b) : (j += 1) {
                if (j > 0) put(',');
                const m = mems[nd_.a + j];
                writeStr(keyOf(m));
                put(':');
                writeNode(m.val);
            }
            put('}');
        },
    }
}

fn flushOut() void {
    var off: usize = 0;
    while (off < ob) {
        const r = linux.write(1, out.ptr + off, ob - off);
        const sr: isize = @bitCast(r);
        if (sr < 0) {
            if (sr == -4) continue;
            return;
        }
        off += r;
    }
}

pub fn main() void {
    const alloc = std.heap.page_allocator;
    const cap: usize = (1 << 21) + 16;
    const ibuf = alloc.alloc(u8, cap) catch return;
    var len: usize = 0;
    while (len < cap) {
        const r = linux.read(0, ibuf.ptr + len, cap - len);
        const sr: isize = @bitCast(r);
        if (sr < 0) {
            if (sr == -4) continue;
            break;
        }
        if (r == 0) break;
        len += r;
    }
    s = ibuf[0..len];
    n = len;
    nodes = alloc.alloc(Node, n + 4) catch return;
    kids = alloc.alloc(u32, n + 4) catch return;
    tkids = alloc.alloc(u32, n + 4) catch return;
    mems = alloc.alloc(Mem, n + 4) catch return;
    tmems = alloc.alloc(Mem, n + 4) catch return;
    dec = alloc.alloc(u8, n + 16) catch return;
    out = alloc.alloc(u8, 2 * n + 128) catch return;

    var ok = true;
    var root: u32 = 0;
    blk: {
        var i = skipWs(0);
        i = parseValue(i) catch {
            ok = false;
            break :blk;
        };
        root = last;
        i = skipWs(i);
        if (i < n) {
            err_pos = i;
            ok = false;
        }
    }
    if (!ok) {
        putSlice("ERROR ");
        putNum(err_pos);
    } else if (sur_min != std.math.maxInt(usize)) {
        putSlice("SURROGATE ");
        putNum(sur_min);
    } else if (dup_off != std.math.maxInt(usize)) {
        putSlice("DUPLICATE ");
        writeStr(dec[dup_ks .. dup_ks + dup_kl]);
    } else {
        writeNode(root);
    }
    put('\n');
    flushOut();
}
```