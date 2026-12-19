The program parses the input once, left to right. That single pass records the first syntax error, the first unpaired surrogate and a tree of the values. Then it applies the checks in the required order.

- **Syntax:** recursive descent. Each byte is tested against what may legally come next. On the first byte that cannot continue the text, it reports that offset. If the input ends while the text is still incomplete, it reports the input length.
- **Surrogates:** a pending high-surrogate escape is held until the next item in the string. It pairs only with an immediately following low-surrogate escape. A raw character, any other escape or the closing quote makes it unpaired. A lone low surrogate is unpaired too. Since strings are read in input order, the first unpaired escape recorded is the earliest.
- **Duplicates:** decoded keys are stored as UTF-8, so comparing bytes gives code point order. Each object's members are merge-sorted by key. The sort is stable and members start in input order, so equal keys stay in input order. The earliest second occurrence is then the smallest position among members whose key equals the previous member's key.
- **Output:** numbers and literals are copied as written. Strings are re-escaped with the canonical rules. Objects are printed in their sorted member order.
- **I/O:** reading and writing use the raw Linux `read`/`write` calls and fixed-size static buffers. This avoids depending on higher-level standard-library APIs that change between Zig versions.

```zig
const std = @import("std");
const linux = std.os.linux;

const MAXIN: usize = (1 << 20) + 64;

const K_RAW: u8 = 0;
const K_STR: u8 = 1;
const K_ARR: u8 = 2;
const K_OBJ: u8 = 3;

const Node = struct {
    kind: u8,
    a: u32,
    b: u32,
    kpos: u32,
    ka: u32,
    kb: u32,
    first: u32,
    count: u32,
};

var input: [MAXIN]u8 = undefined;
var n: usize = 0;
var p: usize = 0;
var dec: [MAXIN]u8 = undefined;
var dec_len: usize = 0;
var nodes: [MAXIN]Node = undefined;
var nn: usize = 0;
var stack: [MAXIN]u32 = undefined;
var sp: usize = 0;
var kids: [MAXIN]u32 = undefined;
var kl: usize = 0;
var tmpbuf: [MAXIN]u32 = undefined;
var out: [2 * MAXIN + 256]u8 = undefined;
var ol: usize = 0;

var err_pos: usize = 0;
var surr_found: bool = false;
var surr_pos: usize = 0;
var str_a: u32 = 0;
var str_b: u32 = 0;

fn fail(at: usize) error{Syntax} {
    err_pos = at;
    return error.Syntax;
}

fn unpaired(pos: usize) void {
    if (!surr_found) {
        surr_found = true;
        surr_pos = pos;
    }
}

fn putCp(cp: u32) void {
    if (cp < 0x80) {
        dec[dec_len] = @intCast(cp);
        dec_len += 1;
    } else if (cp < 0x800) {
        dec[dec_len] = @intCast(0xC0 | (cp >> 6));
        dec[dec_len + 1] = @intCast(0x80 | (cp & 0x3F));
        dec_len += 2;
    } else if (cp < 0x10000) {
        dec[dec_len] = @intCast(0xE0 | (cp >> 12));
        dec[dec_len + 1] = @intCast(0x80 | ((cp >> 6) & 0x3F));
        dec[dec_len + 2] = @intCast(0x80 | (cp & 0x3F));
        dec_len += 3;
    } else {
        dec[dec_len] = @intCast(0xF0 | (cp >> 18));
        dec[dec_len + 1] = @intCast(0x80 | ((cp >> 12) & 0x3F));
        dec[dec_len + 2] = @intCast(0x80 | ((cp >> 6) & 0x3F));
        dec[dec_len + 3] = @intCast(0x80 | (cp & 0x3F));
        dec_len += 4;
    }
}

fn hexv(c: u8) ?u32 {
    if (c >= '0' and c <= '9') return c - '0';
    if (c >= 'a' and c <= 'f') return c - 'a' + 10;
    if (c >= 'A' and c <= 'F') return c - 'A' + 10;
    return null;
}

fn skipWs() void {
    while (p < n) {
        const c = input[p];
        if (c == ' ' or c == '\t' or c == '\n') p += 1 else break;
    }
}

fn parseString() error{Syntax}!void {
    p += 1;
    const start = dec_len;
    var pend = false;
    var pend_pos: usize = 0;
    var pend_val: u32 = 0;
    while (true) {
        if (p >= n) return fail(p);
        const c = input[p];
        if (c == '"') {
            p += 1;
            break;
        }
        if (c < 0x20) return fail(p);
        if (c != '\\') {
            if (pend) {
                unpaired(pend_pos);
                putCp(pend_val);
                pend = false;
            }
            dec[dec_len] = c;
            dec_len += 1;
            p += 1;
            continue;
        }
        const bs = p;
        p += 1;
        if (p >= n) return fail(p);
        const e = input[p];
        var cp: u32 = 0;
        switch (e) {
            '"' => cp = '"',
            '\\' => cp = '\\',
            '/' => cp = '/',
            'b' => cp = 8,
            'f' => cp = 12,
            'n' => cp = 10,
            'r' => cp = 13,
            't' => cp = 9,
            'u' => {
                p += 1;
                var v: u32 = 0;
                for (0..4) |_| {
                    if (p >= n) return fail(p);
                    const h = hexv(input[p]) orelse return fail(p);
                    v = v * 16 + h;
                    p += 1;
                }
                if (pend) {
                    if (v >= 0xDC00 and v <= 0xDFFF) {
                        putCp(0x10000 + (pend_val - 0xD800) * 0x400 + (v - 0xDC00));
                        pend = false;
                        continue;
                    } else {
                        unpaired(pend_pos);
                        putCp(pend_val);
                        pend = false;
                    }
                }
                if (v >= 0xD800 and v <= 0xDBFF) {
                    pend = true;
                    pend_pos = bs;
                    pend_val = v;
                    continue;
                }
                if (v >= 0xDC00 and v <= 0xDFFF) unpaired(bs);
                putCp(v);
                continue;
            },
            else => return fail(p),
        }
        p += 1;
        if (pend) {
            unpaired(pend_pos);
            putCp(pend_val);
            pend = false;
        }
        putCp(cp);
    }
    if (pend) {
        unpaired(pend_pos);
        putCp(pend_val);
    }
    str_a = @intCast(start);
    str_b = @intCast(dec_len - start);
}

fn newNode(kind: u8) u32 {
    const i = nn;
    nn += 1;
    nodes[i] = Node{ .kind = kind, .a = 0, .b = 0, .kpos = 0, .ka = 0, .kb = 0, .first = 0, .count = 0 };
    return @intCast(i);
}

fn literal(word: []const u8) error{Syntax}!u32 {
    const start = p;
    for (word) |ch| {
        if (p >= n) return fail(p);
        if (input[p] != ch) return fail(p);
        p += 1;
    }
    const i = newNode(K_RAW);
    nodes[i].a = @intCast(start);
    nodes[i].b = @intCast(p - start);
    return i;
}

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

fn parseNumber() error{Syntax}!u32 {
    const start = p;
    if (input[p] == '-') p += 1;
    if (p >= n) return fail(p);
    if (input[p] == '0') {
        p += 1;
    } else if (input[p] >= '1' and input[p] <= '9') {
        p += 1;
        while (p < n and isDigit(input[p])) p += 1;
    } else return fail(p);
    if (p < n and input[p] == '.') {
        p += 1;
        if (p >= n or !isDigit(input[p])) return fail(p);
        while (p < n and isDigit(input[p])) p += 1;
    }
    if (p < n and (input[p] == 'e' or input[p] == 'E')) {
        p += 1;
        if (p < n and (input[p] == '+' or input[p] == '-')) p += 1;
        if (p >= n or !isDigit(input[p])) return fail(p);
        while (p < n and isDigit(input[p])) p += 1;
    }
    const i = newNode(K_RAW);
    nodes[i].a = @intCast(start);
    nodes[i].b = @intCast(p - start);
    return i;
}

fn finishContainer(kind: u8, base: usize) u32 {
    const i = newNode(kind);
    nodes[i].first = @intCast(kl);
    nodes[i].count = @intCast(sp - base);
    var j = base;
    while (j < sp) : (j += 1) {
        kids[kl] = stack[j];
        kl += 1;
    }
    sp = base;
    return i;
}

fn parseArray() error{Syntax}!u32 {
    p += 1;
    skipWs();
    const base = sp;
    if (p < n and input[p] == ']') {
        p += 1;
    } else {
        while (true) {
            const v = try parseValue();
            stack[sp] = v;
            sp += 1;
            skipWs();
            if (p >= n) return fail(p);
            if (input[p] == ',') {
                p += 1;
                skipWs();
                continue;
            }
            if (input[p] == ']') {
                p += 1;
                break;
            }
            return fail(p);
        }
    }
    return finishContainer(K_ARR, base);
}

fn parseObject() error{Syntax}!u32 {
    p += 1;
    skipWs();
    const base = sp;
    if (p < n and input[p] == '}') {
        p += 1;
    } else {
        while (true) {
            if (p >= n or input[p] != '"') return fail(p);
            const kpos = p;
            try parseString();
            const ka = str_a;
            const kb = str_b;
            skipWs();
            if (p >= n or input[p] != ':') return fail(p);
            p += 1;
            skipWs();
            const v = try parseValue();
            nodes[v].kpos = @intCast(kpos);
            nodes[v].ka = ka;
            nodes[v].kb = kb;
            stack[sp] = v;
            sp += 1;
            skipWs();
            if (p >= n) return fail(p);
            if (input[p] == ',') {
                p += 1;
                skipWs();
                continue;
            }
            if (input[p] == '}') {
                p += 1;
                break;
            }
            return fail(p);
        }
    }
    return finishContainer(K_OBJ, base);
}

fn parseValue() error{Syntax}!u32 {
    if (p >= n) return fail(p);
    const c = input[p];
    switch (c) {
        '{' => return parseObject(),
        '[' => return parseArray(),
        '"' => {
            try parseString();
            const i = newNode(K_STR);
            nodes[i].a = str_a;
            nodes[i].b = str_b;
            return i;
        },
        '-', '0'...'9' => return parseNumber(),
        't' => return literal("true"),
        'f' => return literal("false"),
        'n' => return literal("null"),
        else => return fail(p),
    }
}

fn keyCmp(x: u32, y: u32) i32 {
    const a = dec[nodes[x].ka .. nodes[x].ka + nodes[x].kb];
    const b = dec[nodes[y].ka .. nodes[y].ka + nodes[y].kb];
    const m = @min(a.len, b.len);
    var i: usize = 0;
    while (i < m) : (i += 1) {
        if (a[i] < b[i]) return -1;
        if (a[i] > b[i]) return 1;
    }
    if (a.len < b.len) return -1;
    if (a.len > b.len) return 1;
    return 0;
}

fn msort(arr: []u32, tmp: []u32) void {
    if (arr.len <= 1) return;
    const mid = arr.len / 2;
    msort(arr[0..mid], tmp[0..mid]);
    msort(arr[mid..], tmp[mid..]);
    var i: usize = 0;
    var j: usize = mid;
    var k: usize = 0;
    while (i < mid and j < arr.len) {
        if (keyCmp(arr[j], arr[i]) < 0) {
            tmp[k] = arr[j];
            j += 1;
        } else {
            tmp[k] = arr[i];
            i += 1;
        }
        k += 1;
    }
    while (i < mid) : (i += 1) {
        tmp[k] = arr[i];
        k += 1;
    }
    while (j < arr.len) : (j += 1) {
        tmp[k] = arr[j];
        k += 1;
    }
    @memcpy(arr, tmp[0..arr.len]);
}

fn emit(b: u8) void {
    out[ol] = b;
    ol += 1;
}

fn emitS(s: []const u8) void {
    @memcpy(out[ol .. ol + s.len], s);
    ol += s.len;
}

fn emitNum(v: usize) void {
    var buf: [32]u8 = undefined;
    var l: usize = 0;
    var x = v;
    if (x == 0) {
        emit('0');
        return;
    }
    while (x > 0) {
        buf[l] = @intCast('0' + x % 10);
        l += 1;
        x /= 10;
    }
    while (l > 0) {
        l -= 1;
        emit(buf[l]);
    }
}

fn emitStr(s: []const u8) void {
    const hx = "0123456789abcdef";
    emit('"');
    for (s) |c| {
        switch (c) {
            '"' => emitS("\\\""),
            '\\' => emitS("\\\\"),
            8 => emitS("\\b"),
            12 => emitS("\\f"),
            10 => emitS("\\n"),
            13 => emitS("\\r"),
            9 => emitS("\\t"),
            else => {
                if (c < 0x20) {
                    emitS("\\u00");
                    emit(hx[c >> 4]);
                    emit(hx[c & 15]);
                } else emit(c);
            },
        }
    }
    emit('"');
}

fn printValue(i: u32) void {
    const nd = nodes[i];
    switch (nd.kind) {
        K_RAW => emitS(input[nd.a .. nd.a + nd.b]),
        K_STR => emitStr(dec[nd.a .. nd.a + nd.b]),
        K_ARR => {
            emit('[');
            var j: u32 = 0;
            while (j < nd.count) : (j += 1) {
                if (j > 0) emit(',');
                printValue(kids[nd.first + j]);
            }
            emit(']');
        },
        else => {
            emit('{');
            var j: u32 = 0;
            while (j < nd.count) : (j += 1) {
                if (j > 0) emit(',');
                const c = kids[nd.first + j];
                emitStr(dec[nodes[c].ka .. nodes[c].ka + nodes[c].kb]);
                emit(':');
                printValue(c);
            }
            emit('}');
        },
    }
}

fn flush() void {
    var off: usize = 0;
    while (off < ol) {
        const rc = linux.write(1, out[off..].ptr, ol - off);
        const sr: isize = @bitCast(rc);
        if (sr <= 0) break;
        off += @intCast(sr);
    }
}

pub fn main() void {
    while (n < MAXIN) {
        const rc = linux.read(0, input[n..].ptr, MAXIN - n);
        const sr: isize = @bitCast(rc);
        if (sr <= 0) break;
        n += @intCast(sr);
    }
    p = 0;
    skipWs();
    var root: u32 = 0;
    var ok = true;
    if (parseValue()) |r| {
        root = r;
        skipWs();
        if (p < n) {
            err_pos = p;
            ok = false;
        }
    } else |_| {
        ok = false;
    }
    if (!ok) {
        emitS("ERROR ");
        emitNum(err_pos);
        emit('\n');
        flush();
        return;
    }
    if (surr_found) {
        emitS("SURROGATE ");
        emitNum(surr_pos);
        emit('\n');
        flush();
        return;
    }
    var best_found = false;
    var best_pos: u32 = 0;
    var best_node: u32 = 0;
    var i: usize = 0;
    while (i < nn) : (i += 1) {
        if (nodes[i].kind != K_OBJ) continue;
        const f = nodes[i].first;
        const c = nodes[i].count;
        const s = kids[f .. f + c];
        msort(s, tmpbuf[0..c]);
        var t: usize = 1;
        while (t < s.len) : (t += 1) {
            if (keyCmp(s[t - 1], s[t]) == 0) {
                const kp = nodes[s[t]].kpos;
                if (!best_found or kp < best_pos) {
                    best_found = true;
                    best_pos = kp;
                    best_node = s[t];
                }
            }
        }
    }
    if (best_found) {
        emitS("DUPLICATE ");
        emitStr(dec[nodes[best_node].ka .. nodes[best_node].ka + nodes[best_node].kb]);
        emit('\n');
        flush();
        return;
    }
    printValue(root);
    emit('\n');
    flush();
}
```