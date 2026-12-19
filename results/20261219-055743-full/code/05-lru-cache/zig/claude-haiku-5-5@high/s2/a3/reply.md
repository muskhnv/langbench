The crash comes from `readInt`. It accumulated the digits as a positive `i64` and only negated at the end, so the magnitude of `-9223372036854775808` (which is 2^63) overflowed before the sign was applied. The fix is to accumulate the value as a negative number (`v = v*10 - digit`), which can represent the full range, and then negate only when the input was positive. Positive inputs up to 2^63−1 negate safely, and the most negative value is reached without overflow.

```zig
const std = @import("std");
const linux = std.os.linux;

const SZ: usize = 1 << 20;
const MASK: usize = SZ - 1;
const MAXC: usize = 200000;

var hkeys: [SZ]i64 = undefined;
var hvals: [SZ]i32 = undefined;

var nprev: [MAXC]i32 = undefined;
var nnext: [MAXC]i32 = undefined;
var nkey: [MAXC]i64 = undefined;
var nval: [MAXC]i64 = undefined;
var head: i32 = -1;
var tail: i32 = -1;
var count: usize = 0;
var cap: usize = 0;

var ibuf: [1 << 16]u8 = undefined;
var ilen: usize = 0;
var ipos: usize = 0;

var obuf: [1 << 16]u8 = undefined;
var olen: usize = 0;

fn sysRead(buf: []u8) ?usize {
    const r = linux.read(0, buf.ptr, buf.len);
    const sr: isize = @bitCast(r);
    if (sr <= 0) return null;
    return @as(usize, @intCast(sr));
}

fn sysWrite(buf: []const u8) ?usize {
    const r = linux.write(1, buf.ptr, buf.len);
    const sr: isize = @bitCast(r);
    if (sr <= 0) return null;
    return @as(usize, @intCast(sr));
}

fn readByte() ?u8 {
    if (ipos == ilen) {
        const n = sysRead(&ibuf) orelse return null;
        ilen = n;
        ipos = 0;
    }
    const c = ibuf[ipos];
    ipos += 1;
    return c;
}

fn skipWs() ?u8 {
    while (true) {
        const c = readByte() orelse return null;
        if (c > ' ') return c;
    }
}

fn readInt() i64 {
    var c = skipWs() orelse return 0;
    var neg = false;
    if (c == '-') {
        neg = true;
        c = readByte() orelse return 0;
    }
    // Accumulate as a non-positive value so that the most negative
    // i64 (-9223372036854775808) can be represented without overflow.
    var v: i64 = 0;
    while (c >= '0' and c <= '9') {
        const d: i64 = @as(i64, c - '0');
        v = v * 10 - d;
        c = readByte() orelse break;
    }
    // v is <= 0 here; for negative inputs it is the answer, for
    // positive inputs its negation is the answer (fits since |v| <= 2^63-1).
    return if (neg) v else -v;
}

fn readOp() u8 {
    const c = skipWs() orelse return 0;
    while (true) {
        const x = readByte() orelse break;
        if (x <= ' ') break;
    }
    return c;
}

fn flush() void {
    var off: usize = 0;
    while (off < olen) {
        const n = sysWrite(obuf[off..olen]) orelse return;
        off += n;
    }
    olen = 0;
}

fn writeBytes(s: []const u8) void {
    if (olen + s.len > obuf.len) flush();
    if (s.len > obuf.len) {
        var off: usize = 0;
        while (off < s.len) {
            const n = sysWrite(s[off..]) orelse return;
            off += n;
        }
        return;
    }
    @memcpy(obuf[olen .. olen + s.len], s);
    olen += s.len;
}

fn writeByte(c: u8) void {
    if (olen + 1 > obuf.len) flush();
    obuf[olen] = c;
    olen += 1;
}

fn writeInt(v: i64) void {
    var tmp: [32]u8 = undefined;
    const s = std.fmt.bufPrint(&tmp, "{d}", .{v}) catch return;
    writeBytes(s);
}

fn hashOf(k: i64) usize {
    const u: u64 = @bitCast(k);
    const h: u64 = (u *% 0x9E3779B97F4A7C15) >> 44;
    return @as(usize, @intCast(h)) & MASK;
}

fn hfind(k: i64) usize {
    var i = hashOf(k);
    while (hvals[i] != -1) {
        if (hkeys[i] == k) return i;
        i = (i + 1) & MASK;
    }
    return SZ;
}

fn hinsert(k: i64, node: i32) void {
    var i = hashOf(k);
    while (hvals[i] != -1) i = (i + 1) & MASK;
    hkeys[i] = k;
    hvals[i] = node;
}

fn hremove(idx: usize) void {
    var i = idx;
    var j = idx;
    while (true) {
        j = (j + 1) & MASK;
        if (hvals[j] == -1) break;
        const h = hashOf(hkeys[j]);
        const inRange = if (i <= j) (i < h and h <= j) else (i < h or h <= j);
        if (inRange) continue;
        hkeys[i] = hkeys[j];
        hvals[i] = hvals[j];
        i = j;
    }
    hvals[i] = -1;
}

fn unlink(n: i32) void {
    const p = nprev[@intCast(n)];
    const q = nnext[@intCast(n)];
    if (p != -1) {
        nnext[@intCast(p)] = q;
    } else {
        head = q;
    }
    if (q != -1) {
        nprev[@intCast(q)] = p;
    } else {
        tail = p;
    }
}

fn pushFront(n: i32) void {
    const un: usize = @intCast(n);
    nprev[un] = -1;
    nnext[un] = head;
    if (head != -1) {
        nprev[@intCast(head)] = n;
    } else {
        tail = n;
    }
    head = n;
}

fn moveToFront(n: i32) void {
    if (head == n) return;
    unlink(n);
    pushFront(n);
}

fn doPut(k: i64, v: i64) void {
    const idx = hfind(k);
    if (idx != SZ) {
        const node = hvals[idx];
        nval[@intCast(node)] = v;
        moveToFront(node);
        return;
    }
    var node: i32 = undefined;
    if (count == cap) {
        const t = tail;
        const ut: usize = @intCast(t);
        writeBytes("EVICT ");
        writeInt(nkey[ut]);
        writeByte('\n');
        const ridx = hfind(nkey[ut]);
        if (ridx != SZ) hremove(ridx);
        unlink(t);
        node = t;
    } else {
        node = @intCast(count);
        count += 1;
    }
    const un: usize = @intCast(node);
    nkey[un] = k;
    nval[un] = v;
    hinsert(k, node);
    pushFront(node);
}

fn doGet(k: i64) void {
    const idx = hfind(k);
    if (idx == SZ) {
        writeBytes("NONE\n");
        return;
    }
    const node = hvals[idx];
    writeInt(nval[@intCast(node)]);
    writeByte('\n');
    moveToFront(node);
}

pub fn main() void {
    for (&hvals) |*x| x.* = -1;

    const C = readInt();
    const Q = readInt();
    cap = @intCast(C);
    if (cap > MAXC) cap = MAXC;
    if (cap < 1) cap = 1;

    var i: i64 = 0;
    while (i < Q) : (i += 1) {
        const op = readOp();
        if (op == 'P') {
            const k = readInt();
            const v = readInt();
            doPut(k, v);
        } else if (op == 'G') {
            const k = readInt();
            doGet(k);
        } else {
            break;
        }
    }

    writeBytes("STATE");
    var n = head;
    while (n != -1) {
        writeByte(' ');
        writeInt(nkey[@intCast(n)]);
        n = nnext[@intCast(n)];
    }
    writeByte('\n');
    flush();
}
```