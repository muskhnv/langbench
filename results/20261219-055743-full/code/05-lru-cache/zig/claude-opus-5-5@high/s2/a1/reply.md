The cache is a doubly linked list of node indices (most recent at the head, least recent at the tail) plus a hash table that maps each key to its node. Every operation is O(1) on average.

- **Hash table:** open addressing with linear probing over 2^19 slots. Each slot stores a node index plus one, with 0 meaning empty.
- **Deletion:** uses backward shifting instead of tombstones. A long run of evictions therefore cannot leave the table cluttered.
- **Eviction:** the tail node is unlinked and removed from the table. Its node index is then reused for the new key.
- **I/O:** goes straight through the `std.os.linux` `read` and `write` syscalls with fixed buffers. Zig's file and IO APIs have changed between recent versions, and the raw syscalls avoid depending on them. The trade-off is that the program only runs on Linux.
- **Integers:** parsing and printing use wrapping arithmetic, so the full signed 64-bit range is handled, including the minimum value.

```zig
const std = @import("std");
const linux = std.os.linux;

const MAXC: usize = 200001;
const TBITS: u6 = 19;
const TSIZE: usize = 1 << TBITS;
const MASK: usize = TSIZE - 1;
const NIL: u32 = 0xFFFFFFFF;

var keys: [MAXC]i64 = undefined;
var vals: [MAXC]i64 = undefined;
var prv: [MAXC]u32 = undefined;
var nxt: [MAXC]u32 = undefined;
var table: [TSIZE]u32 = [_]u32{0} ** TSIZE;
var head: u32 = NIL;
var tail: u32 = NIL;

var inbuf: [1 << 16]u8 = undefined;
var inlen: usize = 0;
var inpos: usize = 0;

fn getc() ?u8 {
    if (inpos == inlen) {
        const r = linux.read(0, &inbuf, inbuf.len);
        if (r == 0 or r > inbuf.len) return null;
        inlen = r;
        inpos = 0;
    }
    const c = inbuf[inpos];
    inpos += 1;
    return c;
}

fn skipWs() ?u8 {
    while (getc()) |c| {
        if (c != ' ' and c != '\n' and c != '\r' and c != '\t') return c;
    }
    return null;
}

fn readInt() i64 {
    var c = skipWs() orelse return 0;
    var neg = false;
    if (c == '-') {
        neg = true;
        c = getc() orelse return 0;
    } else if (c == '+') {
        c = getc() orelse return 0;
    }
    var v: i64 = 0;
    while (c >= '0' and c <= '9') {
        v = v *% 10 +% @as(i64, c - '0');
        c = getc() orelse break;
    }
    if (neg) v = -%v;
    return v;
}

fn readWord() u8 {
    const c = skipWs() orelse return 0;
    while (getc()) |d| {
        if (d == ' ' or d == '\n' or d == '\r' or d == '\t') break;
    }
    return c;
}

var outbuf: [1 << 16]u8 = undefined;
var outlen: usize = 0;

fn flush() void {
    var off: usize = 0;
    while (off < outlen) {
        const r = linux.write(1, outbuf[off..].ptr, outlen - off);
        if (r == 0 or r > outlen - off) break;
        off += r;
    }
    outlen = 0;
}

fn putStr(s: []const u8) void {
    if (outlen + s.len + 32 > outbuf.len) flush();
    @memcpy(outbuf[outlen .. outlen + s.len], s);
    outlen += s.len;
}

fn putInt(v: i64) void {
    if (outlen + 32 > outbuf.len) flush();
    var mag: u64 = undefined;
    if (v < 0) {
        outbuf[outlen] = '-';
        outlen += 1;
        mag = @bitCast(-%v);
    } else {
        mag = @bitCast(v);
    }
    var tmp: [24]u8 = undefined;
    var n: usize = 0;
    if (mag == 0) {
        tmp[0] = '0';
        n = 1;
    }
    while (mag > 0) {
        tmp[n] = @intCast('0' + mag % 10);
        mag /= 10;
        n += 1;
    }
    while (n > 0) {
        n -= 1;
        outbuf[outlen] = tmp[n];
        outlen += 1;
    }
}

fn hash(k: i64) usize {
    const u: u64 = @bitCast(k);
    const h = u *% 0x9E3779B97F4A7C15;
    return @intCast(h >> (64 - @as(u7, TBITS)));
}

fn find(k: i64) ?usize {
    var i = hash(k);
    while (true) {
        const s = table[i];
        if (s == 0) return null;
        if (keys[s - 1] == k) return i;
        i = (i + 1) & MASK;
    }
}

fn insertTable(node: u32) void {
    var i = hash(keys[node]);
    while (table[i] != 0) i = (i + 1) & MASK;
    table[i] = node + 1;
}

fn removeSlot(slot: usize) void {
    var i = slot;
    table[i] = 0;
    var j = (i + 1) & MASK;
    while (table[j] != 0) {
        const h = hash(keys[table[j] - 1]);
        if (((j -% h) & MASK) >= ((j -% i) & MASK)) {
            table[i] = table[j];
            table[j] = 0;
            i = j;
        }
        j = (j + 1) & MASK;
    }
}

fn unlink(n: u32) void {
    const p = prv[n];
    const q = nxt[n];
    if (p != NIL) nxt[p] = q else head = q;
    if (q != NIL) prv[q] = p else tail = p;
}

fn pushFront(n: u32) void {
    prv[n] = NIL;
    nxt[n] = head;
    if (head != NIL) prv[head] = n else tail = n;
    head = n;
}

pub fn main() void {
    const cap: usize = @intCast(readInt());
    const q: usize = @intCast(readInt());
    var count: usize = 0;
    var qi: usize = 0;
    while (qi < q) : (qi += 1) {
        const w = readWord();
        if (w == 'P') {
            const k = readInt();
            const v = readInt();
            if (find(k)) |slot| {
                const n = table[slot] - 1;
                vals[n] = v;
                unlink(n);
                pushFront(n);
            } else {
                var n: u32 = undefined;
                if (count >= cap) {
                    n = tail;
                    putStr("EVICT ");
                    putInt(keys[n]);
                    putStr("\n");
                    const s = find(keys[n]).?;
                    removeSlot(s);
                    unlink(n);
                } else {
                    n = @intCast(count);
                    count += 1;
                }
                keys[n] = k;
                vals[n] = v;
                insertTable(n);
                pushFront(n);
            }
        } else if (w == 'G') {
            const k = readInt();
            if (find(k)) |slot| {
                const n = table[slot] - 1;
                putInt(vals[n]);
                putStr("\n");
                unlink(n);
                pushFront(n);
            } else {
                putStr("NONE\n");
            }
        } else {
            break;
        }
    }
    putStr("STATE");
    var cur = head;
    while (cur != NIL) {
        putStr(" ");
        putInt(keys[cur]);
        cur = nxt[cur];
    }
    putStr("\n");
    flush();
}
```