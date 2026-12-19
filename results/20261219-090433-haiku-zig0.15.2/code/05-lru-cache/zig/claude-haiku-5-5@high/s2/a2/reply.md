The likely cost was the general-purpose `std.AutoHashMap` plus per-operation `bufPrint` and many small appends. I haven't profiled this, so the fix is a rewrite that removes those overheads while keeping the same O(Q + C) logic:

- A custom open-addressing hash table (linear probing, backward-shift deletion) with a fixed power-of-two size.
- Integers are parsed directly from the input bytes, with no token slices.
- Output goes through a 64 KB buffer and is flushed in large writes, with manual integer formatting.

```zig
const std = @import("std");

var obuf: [1 << 16]u8 = undefined;
var olen: usize = 0;

fn flushOut() !void {
    if (olen > 0) {
        try std.fs.File.stdout().writeAll(obuf[0..olen]);
        olen = 0;
    }
}

fn putBytes(s: []const u8) !void {
    if (olen + s.len > obuf.len) try flushOut();
    @memcpy(obuf[olen .. olen + s.len], s);
    olen += s.len;
}

fn putByte(c: u8) !void {
    if (olen + 1 > obuf.len) try flushOut();
    obuf[olen] = c;
    olen += 1;
}

fn putInt(v: i64) !void {
    var tmp: [24]u8 = undefined;
    var i: usize = tmp.len;
    const neg = v < 0;
    var u: u64 = if (neg) (@as(u64, @bitCast(-%v))) else @as(u64, @intCast(v));
    if (u == 0) {
        i -= 1;
        tmp[i] = '0';
    } else {
        while (u > 0) {
            i -= 1;
            tmp[i] = @as(u8, @intCast(u % 10)) + '0';
            u /= 10;
        }
    }
    if (neg) {
        i -= 1;
        tmp[i] = '-';
    }
    try putBytes(tmp[i..]);
}

fn isWs(c: u8) bool {
    return c == ' ' or c == '\n' or c == '\r' or c == '\t';
}

fn readInt(d: []const u8, p: *usize) i64 {
    var i = p.*;
    while (i < d.len and isWs(d[i])) : (i += 1) {}
    var neg = false;
    if (i < d.len and d[i] == '-') {
        neg = true;
        i += 1;
    }
    var v: u64 = 0;
    while (i < d.len and d[i] >= '0' and d[i] <= '9') : (i += 1) {
        v = v *% 10 +% @as(u64, d[i] - '0');
    }
    p.* = i;
    if (neg) return @as(i64, @bitCast(0 -% v));
    return @as(i64, @bitCast(v));
}

fn readWordFirst(d: []const u8, p: *usize) u8 {
    var i = p.*;
    while (i < d.len and isWs(d[i])) : (i += 1) {}
    if (i >= d.len) {
        p.* = i;
        return 0;
    }
    const c = d[i];
    while (i < d.len and !isWs(d[i])) : (i += 1) {}
    p.* = i;
    return c;
}

// Hash table globals
var hkeys: []i64 = undefined;
var hnode: []u32 = undefined;
var hmask: usize = 0;
var hshift: u6 = 0;

inline fn hashIdx(k: i64) usize {
    const h: u64 = @as(u64, @bitCast(k)) *% 0x9E3779B97F4A7C15;
    return @as(usize, @intCast(h >> hshift));
}

fn htFind(k: i64) u32 {
    var i = hashIdx(k);
    while (hnode[i] != 0) {
        if (hkeys[i] == k) return hnode[i];
        i = (i + 1) & hmask;
    }
    return 0;
}

fn htInsert(k: i64, node: u32) void {
    var i = hashIdx(k);
    while (hnode[i] != 0) {
        i = (i + 1) & hmask;
    }
    hkeys[i] = k;
    hnode[i] = node;
}

fn htRemove(k: i64) void {
    var i = hashIdx(k);
    while (hnode[i] != 0) {
        if (hkeys[i] == k) break;
        i = (i + 1) & hmask;
    }
    if (hnode[i] == 0) return;
    var hole = i;
    var j = (i + 1) & hmask;
    while (hnode[j] != 0) {
        const ideal = hashIdx(hkeys[j]);
        const inRange = if (hole <= j)
            (ideal > hole and ideal <= j)
        else
            (ideal > hole or ideal <= j);
        if (!inRange) {
            hkeys[hole] = hkeys[j];
            hnode[hole] = hnode[j];
            hole = j;
        }
        j = (j + 1) & hmask;
    }
    hnode[hole] = 0;
}

pub fn main() !void {
    var gpa_state = std.heap.GeneralPurposeAllocator(.{}){};
    const gpa = gpa_state.allocator();

    const stdin = std.fs.File.stdin();
    var input = std.ArrayList(u8){};
    defer input.deinit(gpa);
    try input.ensureTotalCapacity(gpa, 1 << 22);
    var rbuf: [1 << 16]u8 = undefined;
    while (true) {
        const n = try stdin.read(&rbuf);
        if (n == 0) break;
        try input.appendSlice(gpa, rbuf[0..n]);
    }
    const data = input.items;
    var pos: usize = 0;

    const cap_i = readInt(data, &pos);
    const q_i = readInt(data, &pos);
    if (cap_i <= 0) {
        try putBytes("STATE\n");
        try flushOut();
        return;
    }
    const C: usize = @intCast(cap_i);
    const Q: usize = if (q_i < 0) 0 else @intCast(q_i);

    // Node arrays; index 0 is sentinel of circular doubly linked list
    const keys = try gpa.alloc(i64, C + 1);
    defer gpa.free(keys);
    const vals = try gpa.alloc(i64, C + 1);
    defer gpa.free(vals);
    const prv = try gpa.alloc(u32, C + 1);
    defer gpa.free(prv);
    const nxt = try gpa.alloc(u32, C + 1);
    defer gpa.free(nxt);
    prv[0] = 0;
    nxt[0] = 0;

    // Hash table: power of two >= 2*C + 2
    var M: usize = 1;
    var bits: u6 = 0;
    while (M < 2 * C + 2) {
        M <<= 1;
        bits += 1;
    }
    hmask = M - 1;
    hshift = @intCast(64 - @as(u32, bits));
    hkeys = try gpa.alloc(i64, M);
    defer gpa.free(hkeys);
    hnode = try gpa.alloc(u32, M);
    defer gpa.free(hnode);
    @memset(hnode, 0);

    var size: usize = 0;

    var op_i: usize = 0;
    while (op_i < Q) : (op_i += 1) {
        const c = readWordFirst(data, &pos);
        if (c == 0) break;
        if (c == 'P') {
            const k = readInt(data, &pos);
            const v = readInt(data, &pos);
            const found = htFind(k);
            if (found != 0) {
                const node = found;
                vals[node] = v;
                // move to front
                nxt[prv[node]] = nxt[node];
                prv[nxt[node]] = prv[node];
                const first = nxt[0];
                nxt[node] = first;
                prv[node] = 0;
                prv[first] = node;
                nxt[0] = node;
            } else {
                var node: u32 = undefined;
                if (size == C) {
                    const t: u32 = prv[0];
                    const ek = keys[t];
                    try putBytes("EVICT ");
                    try putInt(ek);
                    try putByte('\n');
                    htRemove(ek);
                    nxt[prv[t]] = nxt[t];
                    prv[nxt[t]] = prv[t];
                    node = t;
                } else {
                    size += 1;
                    node = @intCast(size);
                }
                keys[node] = k;
                vals[node] = v;
                htInsert(k, node);
                const first = nxt[0];
                nxt[node] = first;
                prv[node] = 0;
                prv[first] = node;
                nxt[0] = node;
            }
        } else {
            // GET
            const k = readInt(data, &pos);
            const found = htFind(k);
            if (found != 0) {
                const node = found;
                try putInt(vals[node]);
                try putByte('\n');
                nxt[prv[node]] = nxt[node];
                prv[nxt[node]] = prv[node];
                const first = nxt[0];
                nxt[node] = first;
                prv[node] = 0;
                prv[first] = node;
                nxt[0] = node;
            } else {
                try putBytes("NONE\n");
            }
        }
    }

    try putBytes("STATE");
    var cur: u32 = nxt[0];
    while (cur != 0) : (cur = nxt[cur]) {
        try putByte(' ');
        try putInt(keys[cur]);
    }
    try putByte('\n');
    try flushOut();
}
```