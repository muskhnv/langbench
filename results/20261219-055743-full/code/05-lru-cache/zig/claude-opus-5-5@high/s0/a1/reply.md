The cache uses a doubly linked recency list plus a hash table, so each operation runs in expected O(1) time.

- **Recency list:** a circular list over preallocated node arrays. Node 0 is the sentinel. Its `next` is the most recently used key and its `prev` is the least recently used key.
- **Hash table:** open addressing with linear probing maps each key to its node index. The table has 2^19 slots, more than twice the maximum `C`. Deletion uses backward shifting, so no tombstones are needed.
- **Eviction:** take the node at `prev[0]`, print its key, delete it from the table, unlink it, and reuse the node for the new key.
- **I/O:** the whole input is read into a static buffer and output goes through a buffered writer. Both use raw Linux syscalls (`std.os.linux.read`/`write`) to avoid the standard library's changing I/O APIs. This makes the program Linux-only.

```zig
const std = @import("std");
const linux = std.os.linux;

var inbuf: [128 << 20]u8 = undefined;
var outbuf: [1 << 16]u8 = undefined;
var outlen: usize = 0;

const MAXN = 200001;
var nkey: [MAXN]i64 = undefined;
var nval: [MAXN]i64 = undefined;
var prv: [MAXN]u32 = undefined;
var nxt: [MAXN]u32 = undefined;

const TBITS = 19;
const TSIZE: usize = 1 << TBITS;
const MASK: usize = TSIZE - 1;
const EMPTY: u32 = 0xFFFFFFFF;
var tbl: [TSIZE]u32 = undefined;

fn flush() void {
    var off: usize = 0;
    while (off < outlen) {
        const r = linux.write(1, outbuf[off..].ptr, outlen - off);
        if (@as(isize, @bitCast(r)) <= 0) break;
        off += r;
    }
    outlen = 0;
}

fn putByte(c: u8) void {
    if (outlen >= outbuf.len) flush();
    outbuf[outlen] = c;
    outlen += 1;
}

fn putStr(s: []const u8) void {
    for (s) |c| putByte(c);
}

fn putInt(v: i64) void {
    var mag: u64 = @bitCast(v);
    if (v < 0) {
        putByte('-');
        mag = 0 -% mag;
    }
    var tmp: [24]u8 = undefined;
    var n: usize = 0;
    if (mag == 0) {
        tmp[0] = '0';
        n = 1;
    }
    while (mag > 0) {
        tmp[n] = @intCast('0' + (mag % 10));
        n += 1;
        mag /= 10;
    }
    while (n > 0) {
        n -= 1;
        putByte(tmp[n]);
    }
}

fn hash(k: i64) usize {
    var x: u64 = @bitCast(k);
    x +%= 0x9E3779B97F4A7C15;
    x = (x ^ (x >> 30)) *% 0xBF58476D1CE4E5B9;
    x = (x ^ (x >> 27)) *% 0x94D049BB133111EB;
    x = x ^ (x >> 31);
    return @intCast(x & MASK);
}

fn findSlot(k: i64) usize {
    var h = hash(k);
    while (tbl[h] != EMPTY) {
        if (nkey[tbl[h]] == k) return h;
        h = (h + 1) & MASK;
    }
    return h;
}

fn deleteSlot(slot: usize) void {
    var i = slot;
    var j = slot;
    while (true) {
        j = (j + 1) & MASK;
        if (tbl[j] == EMPTY) break;
        const k = hash(nkey[tbl[j]]);
        const skip = if (i <= j) (i < k and k <= j) else (i < k or k <= j);
        if (skip) continue;
        tbl[i] = tbl[j];
        i = j;
    }
    tbl[i] = EMPTY;
}

fn unlink(n: u32) void {
    nxt[prv[n]] = nxt[n];
    prv[nxt[n]] = prv[n];
}

fn pushFront(n: u32) void {
    const f = nxt[0];
    nxt[n] = f;
    prv[n] = 0;
    prv[f] = n;
    nxt[0] = n;
}

var pos: usize = 0;
var inlen: usize = 0;

fn skipWs() void {
    while (pos < inlen and (inbuf[pos] == ' ' or inbuf[pos] == '\n' or inbuf[pos] == '\r' or inbuf[pos] == '\t')) pos += 1;
}

fn readWord() []const u8 {
    skipWs();
    const s = pos;
    while (pos < inlen and !(inbuf[pos] == ' ' or inbuf[pos] == '\n' or inbuf[pos] == '\r' or inbuf[pos] == '\t')) pos += 1;
    return inbuf[s..pos];
}

fn readInt() i64 {
    skipWs();
    var neg = false;
    if (pos < inlen and (inbuf[pos] == '-' or inbuf[pos] == '+')) {
        neg = inbuf[pos] == '-';
        pos += 1;
    }
    var x: i64 = 0;
    while (pos < inlen and inbuf[pos] >= '0' and inbuf[pos] <= '9') {
        x = x *% 10 +% @as(i64, inbuf[pos] - '0');
        pos += 1;
    }
    if (neg) x = 0 -% x;
    return x;
}

pub fn main() void {
    while (inlen < inbuf.len) {
        const r = linux.read(0, inbuf[inlen..].ptr, inbuf.len - inlen);
        if (@as(isize, @bitCast(r)) <= 0) break;
        inlen += r;
    }
    for (&tbl) |*t| t.* = EMPTY;
    const cap: u32 = @intCast(readInt());
    const q: usize = @intCast(readInt());
    nxt[0] = 0;
    prv[0] = 0;
    var count: u32 = 0;

    var qi: usize = 0;
    while (qi < q) : (qi += 1) {
        const w = readWord();
        if (w.len == 0) break;
        if (w[0] == 'P') {
            const k = readInt();
            const v = readInt();
            const s = findSlot(k);
            if (tbl[s] != EMPTY) {
                const n = tbl[s];
                nval[n] = v;
                unlink(n);
                pushFront(n);
            } else {
                var n: u32 = undefined;
                if (count == cap) {
                    n = prv[0];
                    putStr("EVICT ");
                    putInt(nkey[n]);
                    putByte('\n');
                    deleteSlot(findSlot(nkey[n]));
                    unlink(n);
                } else {
                    count += 1;
                    n = count;
                }
                nkey[n] = k;
                nval[n] = v;
                const s2 = findSlot(k);
                tbl[s2] = n;
                pushFront(n);
            }
        } else {
            const k = readInt();
            const s = findSlot(k);
            if (tbl[s] != EMPTY) {
                const n = tbl[s];
                putInt(nval[n]);
                putByte('\n');
                unlink(n);
                pushFront(n);
            } else {
                putStr("NONE\n");
            }
        }
    }
    putStr("STATE");
    var cur = nxt[0];
    while (cur != 0) {
        putByte(' ');
        putInt(nkey[cur]);
        cur = nxt[cur];
    }
    putByte('\n');
    flush();
}
```