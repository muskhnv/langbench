The program reads all of standard input, processes each line, then prints the sorted balances.

**Amounts.** Money is kept as an integer number of cents in a `u64`, so no floating point is used.
- An amount must have 1–15 integer digits. It may be followed by `.` and 1–2 fractional digits.
- A single fractional digit counts as tens of cents (`7.5` is 750).
- Zero is rejected.
- Balances stay below 10^15, so the largest value is under 10^17 cents, which fits easily.

**Checks.** Each line is split on spaces, tabs and `\r`. The checks then run in the required order:
1. bad command
2. account exists
3. invalid amount
4. no such account (`from` before `to`)
5. same account
6. insufficient funds

**Lookup.** Accounts are found through a small open-addressing hash table using FNV-1a. Account names are slices into the input buffer, which stays alive for the whole run.

**Portability.** Zig's I/O and container APIs have changed between versions. To avoid depending on them, the program uses raw Linux `read`/`write` calls and `page_allocator`, with its own buffered output.

```zig
const std = @import("std");
const linux = std.os.linux;

var obuf: [65536]u8 = undefined;
var olen: usize = 0;

fn flush() void {
    var off: usize = 0;
    while (off < olen) {
        const r = linux.write(1, obuf[off..].ptr, olen - off);
        if (@as(isize, @bitCast(r)) <= 0) break;
        off += r;
    }
    olen = 0;
}
fn putc(c: u8) void {
    if (olen == obuf.len) flush();
    obuf[olen] = c;
    olen += 1;
}
fn puts(s: []const u8) void {
    for (s) |c| putc(c);
}

var names: [][]const u8 = undefined;
var bal: []u64 = undefined;
var nacc: usize = 0;
var table: []i32 = undefined;
var mask: usize = 0;

fn hash(s: []const u8) u64 {
    var h: u64 = 14695981039346656037;
    for (s) |c| {
        h ^= c;
        h *%= 1099511628211;
    }
    return h;
}

fn find(s: []const u8) ?usize {
    var p: usize = @intCast(hash(s) & mask);
    while (true) {
        const v = table[p];
        if (v < 0) return null;
        const i: usize = @intCast(v);
        if (std.mem.eql(u8, names[i], s)) return i;
        p = (p + 1) & mask;
    }
}

fn insert(s: []const u8) void {
    var p: usize = @intCast(hash(s) & mask);
    while (table[p] >= 0) p = (p + 1) & mask;
    table[p] = @intCast(nacc);
    names[nacc] = s;
    bal[nacc] = 0;
    nacc += 1;
}

fn parseAmount(s: []const u8) ?u64 {
    var i: usize = 0;
    var v: u64 = 0;
    while (i < s.len and s[i] >= '0' and s[i] <= '9') : (i += 1) {
        v = v * 10 + (s[i] - '0');
    }
    if (i == 0 or i > 15) return null;
    var cents: u64 = v * 100;
    if (i < s.len) {
        if (s[i] != '.') return null;
        const fs = s[i + 1 ..];
        if (fs.len < 1 or fs.len > 2) return null;
        for (fs) |c| if (c < '0' or c > '9') return null;
        if (fs.len == 1) {
            cents += @as(u64, fs[0] - '0') * 10;
        } else {
            cents += @as(u64, fs[0] - '0') * 10 + (fs[1] - '0');
        }
    }
    if (cents == 0) return null;
    return cents;
}

fn lessFn(ctx: [][]const u8, a: u32, b: u32) bool {
    return std.mem.order(u8, ctx[a], ctx[b]) == .lt;
}

fn isWs(c: u8) bool {
    return c == ' ' or c == '\t' or c == '\r';
}

pub fn main() void {
    const alloc = std.heap.page_allocator;
    var cap: usize = 1 << 20;
    var buf = alloc.alloc(u8, cap) catch return;
    var len: usize = 0;
    while (true) {
        if (len == cap) {
            const nc = cap * 2;
            buf = alloc.realloc(buf, nc) catch return;
            cap = nc;
        }
        const r = linux.read(0, buf[len..cap].ptr, cap - len);
        if (@as(isize, @bitCast(r)) <= 0) break;
        len += r;
    }
    const data = buf[0..len];
    var lines: usize = 1;
    for (data) |c| {
        if (c == '\n') lines += 1;
    }
    names = alloc.alloc([]const u8, lines + 1) catch return;
    bal = alloc.alloc(u64, lines + 1) catch return;
    var tsz: usize = 16;
    while (tsz < 2 * (lines + 1)) tsz *= 2;
    table = alloc.alloc(i32, tsz) catch return;
    @memset(table, -1);
    mask = tsz - 1;

    var pos: usize = 0;
    while (pos < data.len) {
        var end = pos;
        while (end < data.len and data[end] != '\n') end += 1;
        const line = data[pos..end];
        pos = end + 1;

        var toks: [4][]const u8 = undefined;
        var nt: usize = 0;
        var i: usize = 0;
        while (i < line.len) {
            while (i < line.len and isWs(line[i])) i += 1;
            if (i >= line.len) break;
            const st = i;
            while (i < line.len and !isWs(line[i])) i += 1;
            if (nt < 4) toks[nt] = line[st..i];
            nt += 1;
        }
        if (nt == 0) continue;
        const cmd = toks[0];
        if (std.mem.eql(u8, cmd, "OPEN") and nt == 2) {
            if (find(toks[1]) != null) {
                puts("ERR account exists\n");
            } else {
                insert(toks[1]);
                puts("OK\n");
            }
        } else if (std.mem.eql(u8, cmd, "DEPOSIT") and nt == 3) {
            const amt = parseAmount(toks[2]) orelse {
                puts("ERR invalid amount\n");
                continue;
            };
            const a = find(toks[1]) orelse {
                puts("ERR no such account\n");
                continue;
            };
            bal[a] += amt;
            puts("OK\n");
        } else if (std.mem.eql(u8, cmd, "WITHDRAW") and nt == 3) {
            const amt = parseAmount(toks[2]) orelse {
                puts("ERR invalid amount\n");
                continue;
            };
            const a = find(toks[1]) orelse {
                puts("ERR no such account\n");
                continue;
            };
            if (amt > bal[a]) {
                puts("ERR insufficient funds\n");
                continue;
            }
            bal[a] -= amt;
            puts("OK\n");
        } else if (std.mem.eql(u8, cmd, "TRANSFER") and nt == 4) {
            const amt = parseAmount(toks[3]) orelse {
                puts("ERR invalid amount\n");
                continue;
            };
            const a = find(toks[1]) orelse {
                puts("ERR no such account\n");
                continue;
            };
            const b = find(toks[2]) orelse {
                puts("ERR no such account\n");
                continue;
            };
            if (a == b) {
                puts("ERR same account\n");
                continue;
            }
            if (amt > bal[a]) {
                puts("ERR insufficient funds\n");
                continue;
            }
            bal[a] -= amt;
            bal[b] += amt;
            puts("OK\n");
        } else {
            puts("ERR bad command\n");
        }
    }

    puts("BALANCES\n");
    const idx = alloc.alloc(u32, nacc) catch return;
    for (idx, 0..) |*p, k| p.* = @intCast(k);
    std.mem.sort(u32, idx, names[0..nacc], lessFn);
    for (idx) |k| {
        puts(names[k]);
        putc(' ');
        const b = bal[k];
        var d = b / 100;
        const c = b % 100;
        var tmp: [24]u8 = undefined;
        var tl: usize = 0;
        if (d == 0) {
            tmp[0] = '0';
            tl = 1;
        } else {
            while (d > 0) {
                tmp[tl] = @intCast('0' + d % 10);
                tl += 1;
                d /= 10;
            }
        }
        while (tl > 0) {
            tl -= 1;
            putc(tmp[tl]);
        }
        putc('.');
        putc(@intCast('0' + c / 10));
        putc(@intCast('0' + c % 10));
        putc('\n');
    }
    flush();
}
```