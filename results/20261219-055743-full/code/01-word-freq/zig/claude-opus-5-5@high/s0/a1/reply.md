The program reads the whole input into one buffer, skips the first line to get `K`, then scans the text:

- **Splitting words:** Words are runs of ASCII letters. They are lowercased in place inside the input buffer, so each word is just a slice of that buffer.
- **Counting:** Counts go into a hand-written open-addressing hash table. It uses FNV-1a hashing and doubles its capacity when it becomes half full.
- **Ordering:** The distinct words are sorted by count descending, then by word in byte order. The first `K` are printed.

The standard library's file, I/O and hash-map APIs have changed a lot across recent Zig releases. To avoid depending on them, I/O goes through raw Linux syscalls (`std.os.linux.read` / `write`). Memory comes from `std.heap.page_allocator`. The only other standard-library calls are `std.mem.sort` and `std.mem.order`. I have not compiled or run it against Zig 0.17.1, and the raw-syscall approach means it only runs on Linux.

```zig
const std = @import("std");
const linux = std.os.linux;

const Entry = struct {
    word: []const u8,
    count: u32,
};

fn isErr(rc: usize) bool {
    return rc > std.math.maxInt(usize) - 4096;
}

fn hashBytes(s: []const u8) u64 {
    var h: u64 = 0xcbf29ce484222325;
    for (s) |c| {
        h ^= c;
        h *%= 0x100000001b3;
    }
    return h;
}

fn lessThan(_: void, a: Entry, b: Entry) bool {
    if (a.count != b.count) return a.count > b.count;
    return std.mem.order(u8, a.word, b.word) == .lt;
}

fn eql(a: []const u8, b: []const u8) bool {
    if (a.len != b.len) return false;
    var i: usize = 0;
    while (i < a.len) : (i += 1) {
        if (a[i] != b[i]) return false;
    }
    return true;
}

pub fn main() void {
    const alloc = std.heap.page_allocator;

    // Read all of stdin
    var cap: usize = 8 * 1024 * 1024;
    var buf: []u8 = alloc.alloc(u8, cap) catch @panic("oom");
    var len: usize = 0;
    while (true) {
        if (len == cap) {
            const ncap = cap * 2;
            const nb = alloc.alloc(u8, ncap) catch @panic("oom");
            @memcpy(nb[0..len], buf[0..len]);
            alloc.free(buf);
            buf = nb;
            cap = ncap;
        }
        const rc = linux.read(0, buf.ptr + len, cap - len);
        if (isErr(rc)) {
            const e: isize = @bitCast(rc);
            if (-e == 4) continue; // EINTR
            break;
        }
        if (rc == 0) break;
        len += rc;
    }
    const data = buf[0..len];

    // Parse K
    var i: usize = 0;
    var k: usize = 0;
    while (i < data.len and data[i] != '\n') : (i += 1) {
        const c = data[i];
        if (c >= '0' and c <= '9') k = k * 10 + (c - '0');
    }
    if (i < data.len) i += 1;

    // Hash table
    var tcap: usize = 1024;
    var table: []Entry = alloc.alloc(Entry, tcap) catch @panic("oom");
    for (table) |*t| t.* = .{ .word = &[_]u8{}, .count = 0 };
    var used: usize = 0;

    while (i < data.len) {
        const c = data[i];
        const isLetter = (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z');
        if (!isLetter) {
            i += 1;
            continue;
        }
        const start = i;
        while (i < data.len) : (i += 1) {
            const d = data[i];
            if (d >= 'A' and d <= 'Z') {
                data[i] = d + 32;
            } else if (!(d >= 'a' and d <= 'z')) break;
        }
        const w = data[start..i];

        if ((used + 1) * 2 > tcap) {
            const ncap = tcap * 2;
            const nt = alloc.alloc(Entry, ncap) catch @panic("oom");
            for (nt) |*t| t.* = .{ .word = &[_]u8{}, .count = 0 };
            for (table) |t| {
                if (t.count == 0) continue;
                var p: usize = @intCast(hashBytes(t.word) & (ncap - 1));
                while (nt[p].count != 0) p = (p + 1) & (ncap - 1);
                nt[p] = t;
            }
            alloc.free(table);
            table = nt;
            tcap = ncap;
        }
        var p: usize = @intCast(hashBytes(w) & (tcap - 1));
        while (true) {
            if (table[p].count == 0) {
                table[p] = .{ .word = w, .count = 1 };
                used += 1;
                break;
            }
            if (eql(table[p].word, w)) {
                table[p].count += 1;
                break;
            }
            p = (p + 1) & (tcap - 1);
        }
    }

    // Collect
    var entries = alloc.alloc(Entry, used) catch @panic("oom");
    var n: usize = 0;
    for (table) |t| {
        if (t.count != 0) {
            entries[n] = t;
            n += 1;
        }
    }
    entries = entries[0..n];
    std.mem.sort(Entry, entries, {}, lessThan);

    const outN = if (k < n) k else n;
    var out_len: usize = 0;
    for (entries[0..outN]) |e| out_len += e.word.len + 12;
    const out = alloc.alloc(u8, out_len + 16) catch @panic("oom");
    var o: usize = 0;
    for (entries[0..outN]) |e| {
        @memcpy(out[o .. o + e.word.len], e.word);
        o += e.word.len;
        out[o] = ' ';
        o += 1;
        var tmp: [16]u8 = undefined;
        var tl: usize = 0;
        var v = e.count;
        while (true) {
            tmp[tl] = @intCast('0' + v % 10);
            tl += 1;
            v /= 10;
            if (v == 0) break;
        }
        while (tl > 0) {
            tl -= 1;
            out[o] = tmp[tl];
            o += 1;
        }
        out[o] = '\n';
        o += 1;
    }

    var w: usize = 0;
    while (w < o) {
        const rc = linux.write(1, out.ptr + w, o - w);
        if (isErr(rc)) {
            const e: isize = @bitCast(rc);
            if (-e == 4) continue;
            break;
        }
        w += rc;
    }
}
```