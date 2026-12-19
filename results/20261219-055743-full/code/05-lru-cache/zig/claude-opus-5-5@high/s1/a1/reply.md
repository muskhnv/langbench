The program keeps the cache as a hash table plus a doubly linked list, so each operation runs in O(1) expected time.

**Data structures**
- **Nodes:** each cached key/value pair is a node with `prev`/`next` links in a recency list. The head is the most recently used key and the tail is the least recently used.
- **Hash table:** the table maps a key to its node index. It uses open addressing with 2^19 slots, which is more than twice the maximum `C`. Linear probing handles collisions, and deletion uses backward-shift, so no tombstones are needed.

**Operations**
- **`GET`:** looks up the key. On a hit it prints the value and moves the node to the head. On a miss it prints `NONE`.
- **`PUT` on an existing key:** updates the value and moves the node to the head.
- **`PUT` on a new key when the cache is full:** the tail node is evicted and `EVICT <key>` is printed. The key is removed from the hash table and the node slot is reused for the new key.
- **`STATE`:** at the end, the list is walked from head to tail.

**I/O and portability**
- The standard library's I/O API changes between Zig versions. To stay robust, the program reads and writes through raw Linux syscalls (`std.os.linux.read` / `write`), so it assumes a Linux target.
- Input is read into memory in one pass, numbers are parsed by hand, and output is buffered.
- Signed parsing and printing go through `u64` with wrapping arithmetic, so the minimum 64-bit value is handled correctly.

```zig
const std = @import("std");
const linux = std.os.linux;

const NIL: u32 = 0xFFFFFFFF;

var out_buf: [1 << 16]u8 = undefined;
var out_len: usize = 0;

fn flush() void {
    var off: usize = 0;
    while (off < out_len) {
        const n = linux.write(1, out_buf[off..].ptr, out_len - off);
        const s: isize = @bitCast(n);
        if (s <= 0) break;
        off += n;
    }
    out_len = 0;
}

fn putByte(c: u8) void {
    if (out_len == out_buf.len) flush();
    out_buf[out_len] = c;
    out_len += 1;
}

fn putStr(s: []const u8) void {
    for (s) |c| putByte(c);
}

fn putInt(v: i64) void {
    var mag: u64 = undefined;
    if (v < 0) {
        putByte('-');
        mag = @bitCast(0 -% v);
    } else {
        mag = @bitCast(v);
    }
    var tmp: [24]u8 = undefined;
    var i: usize = 0;
    if (mag == 0) {
        tmp[0] = '0';
        i = 1;
    }
    while (mag > 0) {
        tmp[i] = @intCast('0' + (mag % 10));
        mag /= 10;
        i += 1;
    }
    while (i > 0) {
        i -= 1;
        putByte(tmp[i]);
    }
}

var input: []u8 = undefined;
var pos: usize = 0;

fn skipWs() void {
    while (pos < input.len and (input[pos] == ' ' or input[pos] == '\n' or input[pos] == '\r' or input[pos] == '\t')) pos += 1;
}

fn readWordFirst() u8 {
    skipWs();
    if (pos >= input.len) return 0;
    const c = input[pos];
    while (pos < input.len and input[pos] > ' ') pos += 1;
    return c;
}

fn readInt() i64 {
    skipWs();
    var neg = false;
    if (pos < input.len and (input[pos] == '-' or input[pos] == '+')) {
        neg = input[pos] == '-';
        pos += 1;
    }
    var v: u64 = 0;
    while (pos < input.len and input[pos] >= '0' and input[pos] <= '9') {
        v = v *% 10 +% @as(u64, input[pos] - '0');
        pos += 1;
    }
    const r: i64 = @bitCast(v);
    return if (neg) 0 -% r else r;
}

const HBITS = 19;
const HSIZE: usize = 1 << HBITS;
const HMASK: usize = HSIZE - 1;

var slots: []u32 = undefined;
var keys: []i64 = undefined;
var vals: []i64 = undefined;
var prevs: []u32 = undefined;
var nexts: []u32 = undefined;
var head: u32 = NIL;
var tail: u32 = NIL;

fn home(k: i64) usize {
    const u: u64 = @bitCast(k);
    const h = (u ^ (u >> 29)) *% 0x9E3779B97F4A7C15;
    return @intCast(h >> (64 - HBITS));
}

fn find(k: i64) usize {
    var i = home(k);
    while (true) {
        const s = slots[i];
        if (s == NIL or keys[s] == k) return i;
        i = (i + 1) & HMASK;
    }
}

fn removeSlot(start: usize) void {
    var i = start;
    var j = start;
    while (true) {
        j = (j + 1) & HMASK;
        const s = slots[j];
        if (s == NIL) break;
        const k = home(keys[s]);
        const move = if (j > i) (k <= i or k > j) else (k <= i and k > j);
        if (move) {
            slots[i] = s;
            i = j;
        }
    }
    slots[i] = NIL;
}

fn unlink(n: u32) void {
    const p = prevs[n];
    const q = nexts[n];
    if (p != NIL) nexts[p] = q else head = q;
    if (q != NIL) prevs[q] = p else tail = p;
}

fn pushFront(n: u32) void {
    prevs[n] = NIL;
    nexts[n] = head;
    if (head != NIL) prevs[head] = n;
    head = n;
    if (tail == NIL) tail = n;
}

pub fn main() !void {
    const alloc = std.heap.page_allocator;
    var cap: usize = 1 << 20;
    var buf = try alloc.alloc(u8, cap);
    var len: usize = 0;
    while (true) {
        if (len == cap) {
            buf = try alloc.realloc(buf, cap * 2);
            cap *= 2;
        }
        const n = linux.read(0, buf[len..].ptr, cap - len);
        const s: isize = @bitCast(n);
        if (s <= 0) break;
        len += n;
    }
    input = buf[0..len];

    const C: usize = @intCast(readInt());
    const Q: usize = @intCast(readInt());

    slots = try alloc.alloc(u32, HSIZE);
    @memset(slots, NIL);
    keys = try alloc.alloc(i64, C);
    vals = try alloc.alloc(i64, C);
    prevs = try alloc.alloc(u32, C);
    nexts = try alloc.alloc(u32, C);
    var count: usize = 0;

    var q: usize = 0;
    while (q < Q) : (q += 1) {
        const op = readWordFirst();
        if (op == 'P') {
            const k = readInt();
            const v = readInt();
            const si = find(k);
            if (slots[si] != NIL) {
                const n = slots[si];
                vals[n] = v;
                unlink(n);
                pushFront(n);
            } else {
                var n: u32 = undefined;
                if (count == C) {
                    n = tail;
                    putStr("EVICT ");
                    putInt(keys[n]);
                    putByte('\n');
                    removeSlot(find(keys[n]));
                    unlink(n);
                } else {
                    n = @intCast(count);
                    count += 1;
                }
                keys[n] = k;
                vals[n] = v;
                slots[find(k)] = n;
                pushFront(n);
            }
        } else if (op == 'G') {
            const k = readInt();
            const si = find(k);
            if (slots[si] != NIL) {
                const n = slots[si];
                putInt(vals[n]);
                putByte('\n');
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
    while (cur != NIL) : (cur = nexts[cur]) {
        putByte(' ');
        putInt(keys[cur]);
    }
    putByte('\n');
    flush();
}
```