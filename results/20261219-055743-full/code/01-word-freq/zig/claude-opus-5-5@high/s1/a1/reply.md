The program uses raw Linux syscalls and its own hash table, because the std I/O and container APIs have changed a lot in recent Zig versions.

1. **Reading input.** All of stdin is read into a buffer that doubles in size as needed. The first line is parsed as `K`, and a trailing `\r` before the newline is tolerated.
2. **First pass: lowercase and count.** Letters in the text are lowercased in place, and the number of words is counted. That count is an upper bound on the number of distinct words.
3. **Sizing the table.** The hash table size is set to a power of two of at least twice that bound, so it never needs to grow.
4. **Second pass: hash.** Each word is hashed with FNV-1a and inserted into an open-addressing table with linear probing. A slot stores the word's start offset, length and count. A length of 0 marks an empty slot.
5. **Sorting.** The filled slots are compacted into one array. That array is sorted by count descending, then by word in byte order.
6. **Output.** The first `K` entries are formatted into an output buffer, with numbers converted by hand. The buffer is written to stdout in a loop.

```zig
const std = @import("std");
const linux = std.os.linux;

const Entry = struct {
    start: u32,
    len: u32,
    count: u32,
};

var gbuf: []u8 = undefined;

fn isLetter(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z');
}

fn lessThan(ctx: void, a: Entry, b: Entry) bool {
    _ = ctx;
    if (a.count != b.count) return a.count > b.count;
    const sa = gbuf[a.start .. a.start + a.len];
    const sb = gbuf[b.start .. b.start + b.len];
    return std.mem.order(u8, sa, sb) == .lt;
}

fn writeAll(data: []const u8) void {
    var off: usize = 0;
    while (off < data.len) {
        const r = linux.write(1, data.ptr + off, data.len - off);
        const s: isize = @bitCast(r);
        if (s <= 0) return;
        off += r;
    }
}

pub fn main() void {
    const alloc = std.heap.page_allocator;
    var cap: usize = 1 << 20;
    var buf = alloc.alloc(u8, cap) catch return;
    var n: usize = 0;
    while (true) {
        if (n == cap) {
            buf = alloc.realloc(buf, cap * 2) catch return;
            cap *= 2;
        }
        const r = linux.read(0, buf.ptr + n, cap - n);
        const s: isize = @bitCast(r);
        if (s <= 0) break;
        n += r;
    }
    gbuf = buf;
    const data = buf[0..n];

    // parse K
    var i: usize = 0;
    var k: usize = 0;
    while (i < n and data[i] != '\n') : (i += 1) {
        const c = data[i];
        if (c >= '0' and c <= '9') k = k * 10 + (c - '0');
    }
    if (i < n) i += 1;
    const textStart = i;

    // lowercase and count words
    var words: usize = 0;
    var j: usize = textStart;
    var inWord = false;
    while (j < n) : (j += 1) {
        const c = data[j];
        if (isLetter(c)) {
            if (c <= 'Z') data[j] = c + 32;
            if (!inWord) {
                words += 1;
                inWord = true;
            }
        } else inWord = false;
    }

    var tsize: usize = 16;
    while (tsize < words * 2) tsize *= 2;
    const mask = tsize - 1;
    const table = alloc.alloc(Entry, tsize) catch return;
    for (table) |*e| e.* = Entry{ .start = 0, .len = 0, .count = 0 };

    var distinct: usize = 0;
    j = textStart;
    while (j < n) {
        if (!isLetter(data[j])) {
            j += 1;
            continue;
        }
        const st = j;
        var h: u64 = 14695981039346656037;
        while (j < n and isLetter(data[j])) : (j += 1) {
            h ^= data[j];
            h *%= 1099511628211;
        }
        const w = data[st..j];
        var p: usize = @intCast(h & mask);
        while (true) {
            const e = &table[p];
            if (e.len == 0) {
                e.* = Entry{ .start = @intCast(st), .len = @intCast(w.len), .count = 1 };
                distinct += 1;
                break;
            }
            if (e.len == w.len and std.mem.eql(u8, data[e.start .. e.start + e.len], w)) {
                e.count += 1;
                break;
            }
            p = (p + 1) & mask;
        }
    }

    const arr = alloc.alloc(Entry, distinct) catch return;
    var m: usize = 0;
    for (table) |e| {
        if (e.len != 0) {
            arr[m] = e;
            m += 1;
        }
    }
    std.mem.sort(Entry, arr, {}, lessThan);

    const outn = if (k < distinct) k else distinct;
    var outLen: usize = 0;
    for (arr[0..outn]) |e| outLen += e.len + 13;
    const out = alloc.alloc(u8, outLen + 16) catch return;
    var o: usize = 0;
    for (arr[0..outn]) |e| {
        @memcpy(out[o .. o + e.len], data[e.start .. e.start + e.len]);
        o += e.len;
        out[o] = ' ';
        o += 1;
        var tmp: [12]u8 = undefined;
        var tl: usize = 0;
        var c = e.count;
        while (true) {
            tmp[tl] = @intCast('0' + c % 10);
            tl += 1;
            c /= 10;
            if (c == 0) break;
        }
        while (tl > 0) {
            tl -= 1;
            out[o] = tmp[tl];
            o += 1;
        }
        out[o] = '\n';
        o += 1;
    }
    writeAll(out[0..o]);
}
```