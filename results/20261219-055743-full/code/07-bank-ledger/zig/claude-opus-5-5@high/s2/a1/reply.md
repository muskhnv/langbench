The program reads all of standard input, handles each line in order, and keeps balances as whole cents in `u64`, so no floating point is used.

- **Amounts:** each amount is checked against the exact `digits[.d or .dd]` form and must be greater than zero.
- **Account lookup:** accounts live in a hand-written open-addressing hash table.
- **Final listing:** a sort by byte order produces the `BALANCES` listing.
- **I/O:** input and output go through raw Linux `read`/`write` syscalls. This avoids depending on the standard-library I/O interfaces, which have changed between Zig releases.
- **Line endings:** `\r` is treated as a separator, so Windows-style line endings also work.

```zig
const std = @import("std");
const linux = std.os.linux;

var out_buf: [1 << 16]u8 = undefined;
var out_len: usize = 0;

fn rawWrite(s: []const u8) void {
    var off: usize = 0;
    while (off < s.len) {
        const rc = linux.write(1, s[off..].ptr, s.len - off);
        const n: isize = @bitCast(rc);
        if (n <= 0) return;
        off += @intCast(n);
    }
}

fn flush() void {
    rawWrite(out_buf[0..out_len]);
    out_len = 0;
}

fn put(s: []const u8) void {
    if (out_len + s.len > out_buf.len) flush();
    if (s.len > out_buf.len) {
        rawWrite(s);
        return;
    }
    @memcpy(out_buf[out_len .. out_len + s.len], s);
    out_len += s.len;
}

fn putMoney(c: u64) void {
    var tmp: [32]u8 = undefined;
    var i: usize = tmp.len;
    const frac = c % 100;
    var ip = c / 100;
    i -= 1;
    tmp[i] = @intCast('0' + frac % 10);
    i -= 1;
    tmp[i] = @intCast('0' + frac / 10);
    i -= 1;
    tmp[i] = '.';
    if (ip == 0) {
        i -= 1;
        tmp[i] = '0';
    }
    while (ip > 0) {
        i -= 1;
        tmp[i] = @intCast('0' + ip % 10);
        ip /= 10;
    }
    put(tmp[i..]);
}

fn parseAmount(s: []const u8) ?u64 {
    var i: usize = 0;
    var ip: u64 = 0;
    while (i < s.len and s[i] >= '0' and s[i] <= '9') : (i += 1) {
        ip = ip * 10 + (s[i] - '0');
    }
    if (i == 0 or i > 15) return null;
    var frac: u64 = 0;
    if (i < s.len) {
        if (s[i] != '.') return null;
        i += 1;
        const st = i;
        while (i < s.len and s[i] >= '0' and s[i] <= '9') : (i += 1) {
            frac = frac * 10 + (s[i] - '0');
        }
        const nd = i - st;
        if (nd < 1 or nd > 2) return null;
        if (i != s.len) return null;
        if (nd == 1) frac *= 10;
    }
    const v = ip * 100 + frac;
    if (v == 0) return null;
    return v;
}

const EMPTY: u32 = 0xFFFFFFFF;
var table: []u32 = undefined;
var mask: usize = 0;
var names: [][]const u8 = undefined;
var bals: []u64 = undefined;
var count: usize = 0;

fn hashOf(s: []const u8) u64 {
    var h: u64 = 0xcbf29ce484222325;
    for (s) |b| {
        h ^= b;
        h *%= 0x100000001b3;
    }
    return h;
}

// returns slot index
fn findSlot(s: []const u8) usize {
    var p: usize = @intCast(hashOf(s) & mask);
    while (true) {
        const v = table[p];
        if (v == EMPTY) return p;
        if (std.mem.eql(u8, names[v], s)) return p;
        p = (p + 1) & mask;
    }
}

fn lookup(s: []const u8) ?u32 {
    const p = findSlot(s);
    if (table[p] == EMPTY) return null;
    return table[p];
}

fn isSep(c: u8) bool {
    return c == ' ' or c == '\t' or c == '\r';
}

fn lessThan(ctx: [][]const u8, a: u32, b: u32) bool {
    return std.mem.order(u8, ctx[a], ctx[b]) == .lt;
}

pub fn main() !void {
    const alloc = std.heap.page_allocator;
    var cap: usize = 1 << 20;
    var data = try alloc.alloc(u8, cap);
    var len: usize = 0;
    while (true) {
        if (len == cap) {
            const nc = cap * 2;
            data = try alloc.realloc(data, nc);
            cap = nc;
        }
        const rc = linux.read(0, data[len..].ptr, cap - len);
        const n: isize = @bitCast(rc);
        if (n <= 0) break;
        len += @intCast(n);
    }
    const input = data[0..len];

    var lines: usize = 1;
    for (input) |c| {
        if (c == '\n') lines += 1;
    }
    var tsize: usize = 16;
    while (tsize < lines * 2) tsize *= 2;
    table = try alloc.alloc(u32, tsize);
    @memset(table, EMPTY);
    mask = tsize - 1;
    names = try alloc.alloc([]const u8, lines + 1);
    bals = try alloc.alloc(u64, lines + 1);

    var pos: usize = 0;
    while (pos < input.len) {
        var e = pos;
        while (e < input.len and input[e] != '\n') e += 1;
        const line = input[pos..e];
        pos = e + 1;

        var toks: [5][]const u8 = undefined;
        var nt: usize = 0;
        var i: usize = 0;
        while (i < line.len) {
            while (i < line.len and isSep(line[i])) i += 1;
            if (i >= line.len) break;
            const st = i;
            while (i < line.len and !isSep(line[i])) i += 1;
            if (nt < 5) toks[nt] = line[st..i];
            nt += 1;
        }
        if (nt == 0) continue;
        const cmd = toks[0];
        if (std.mem.eql(u8, cmd, "OPEN")) {
            if (nt != 2) {
                put("ERR bad command\n");
                continue;
            }
            const p = findSlot(toks[1]);
            if (table[p] != EMPTY) {
                put("ERR account exists\n");
                continue;
            }
            names[count] = toks[1];
            bals[count] = 0;
            table[p] = @intCast(count);
            count += 1;
            put("OK\n");
        } else if (std.mem.eql(u8, cmd, "DEPOSIT") or std.mem.eql(u8, cmd, "WITHDRAW")) {
            if (nt != 3) {
                put("ERR bad command\n");
                continue;
            }
            const amt = parseAmount(toks[2]) orelse {
                put("ERR invalid amount\n");
                continue;
            };
            const a = lookup(toks[1]) orelse {
                put("ERR no such account\n");
                continue;
            };
            if (cmd[0] == 'D') {
                bals[a] += amt;
            } else {
                if (amt > bals[a]) {
                    put("ERR insufficient funds\n");
                    continue;
                }
                bals[a] -= amt;
            }
            put("OK\n");
        } else if (std.mem.eql(u8, cmd, "TRANSFER")) {
            if (nt != 4) {
                put("ERR bad command\n");
                continue;
            }
            const amt = parseAmount(toks[3]) orelse {
                put("ERR invalid amount\n");
                continue;
            };
            const a = lookup(toks[1]) orelse {
                put("ERR no such account\n");
                continue;
            };
            const b = lookup(toks[2]) orelse {
                put("ERR no such account\n");
                continue;
            };
            if (a == b) {
                put("ERR same account\n");
                continue;
            }
            if (amt > bals[a]) {
                put("ERR insufficient funds\n");
                continue;
            }
            bals[a] -= amt;
            bals[b] += amt;
            put("OK\n");
        } else {
            put("ERR bad command\n");
        }
    }

    put("BALANCES\n");
    const idx = try alloc.alloc(u32, count);
    for (idx, 0..) |*x, k| x.* = @intCast(k);
    std.mem.sort(u32, idx, names, lessThan);
    for (idx) |k| {
        put(names[k]);
        put(" ");
        putMoney(bals[k]);
        put("\n");
    }
    flush();
}
```