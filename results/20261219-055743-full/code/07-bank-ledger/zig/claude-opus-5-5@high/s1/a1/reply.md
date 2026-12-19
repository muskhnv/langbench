The program reads all of stdin, handles each line in turn and builds the output in one buffer.

**Approach**
- **Version safety:** Standard-library I/O and container APIs have changed a lot in recent Zig releases. To stay safe on 0.17, the program avoids them. It reads and writes through raw Linux syscalls and uses `page_allocator` with its own growable buffers. It also uses a small hand-written hash table instead of `std` containers.
- **Money as cents:** Amounts are parsed by hand into integer cents (`u64`), so no floating point is involved. The maximum is 10^15 units, which is 10^17 cents and fits easily.
- **Order of checks:** Each line is split into tokens on spaces, tabs and `\r`. The checks then run in the required order:
  1. Command name and token count.
  2. For `OPEN`, whether the account already exists.
  3. Whether the amount is valid.
  4. Whether the account(s) exist.
  5. For `TRANSFER`, whether both names are the same account.
  6. Whether the balance covers the withdrawal or transfer.
- **Account lookup:** Account names point into the input buffer, which stays alive for the whole run. They are found with an open-addressing hash table (FNV-1a hash). The table is sized from the line count, which caps how many accounts can exist.
- **Final listing:** Account indices are sorted with `std.mem.sort` using byte order on the names. Each balance is printed as whole units and two cents digits.

```zig
const std = @import("std");
const linux = std.os.linux;
const alloc = std.heap.page_allocator;

var out: []u8 = &[_]u8{};
var outLen: usize = 0;

fn put(s: []const u8) void {
    if (outLen + s.len > out.len) {
        var nc: usize = if (out.len == 0) 1 << 20 else out.len * 2;
        while (nc < outLen + s.len) nc *= 2;
        if (out.len == 0) {
            out = alloc.alloc(u8, nc) catch unreachable;
        } else {
            out = alloc.realloc(out, nc) catch unreachable;
        }
    }
    @memcpy(out[outLen..][0..s.len], s);
    outLen += s.len;
}

fn putNum(v: u64) void {
    var tmp: [24]u8 = undefined;
    var i: usize = tmp.len;
    var x = v;
    if (x == 0) {
        i -= 1;
        tmp[i] = '0';
    }
    while (x > 0) {
        i -= 1;
        tmp[i] = @intCast('0' + x % 10);
        x /= 10;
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
        const start = i;
        while (i < s.len and s[i] >= '0' and s[i] <= '9') : (i += 1) {
            frac = frac * 10 + (s[i] - '0');
        }
        const nd = i - start;
        if (nd < 1 or nd > 2 or i != s.len) return null;
        if (nd == 1) frac *= 10;
    }
    const v = ip * 100 + frac;
    if (v == 0) return null;
    return v;
}

var names: [][]const u8 = undefined;
var bal: []u64 = undefined;
var nAcc: usize = 0;
var table: []u32 = undefined; // 0 = empty, else index+1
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
        const e = table[p];
        if (e == 0) return null;
        if (std.mem.eql(u8, names[e - 1], s)) return e - 1;
        p = (p + 1) & mask;
    }
}

fn insert(s: []const u8) void {
    var p: usize = @intCast(hash(s) & mask);
    while (table[p] != 0) p = (p + 1) & mask;
    names[nAcc] = s;
    bal[nAcc] = 0;
    nAcc += 1;
    table[p] = @intCast(nAcc);
}

fn lessFn(ctx: [][]const u8, a: u32, b: u32) bool {
    return std.mem.order(u8, ctx[a], ctx[b]) == .lt;
}

fn isWs(c: u8) bool {
    return c == ' ' or c == '\t' or c == '\r' or c == '\n' or c == 11 or c == 12;
}

pub fn main() !void {
    var buf = try alloc.alloc(u8, 1 << 20);
    var len: usize = 0;
    while (true) {
        if (len == buf.len) buf = try alloc.realloc(buf, buf.len * 2);
        const rc = linux.read(0, buf[len..].ptr, buf.len - len);
        const sr: isize = @bitCast(rc);
        if (sr <= 0) break;
        len += rc;
    }
    const data = buf[0..len];
    var lines: usize = 1;
    for (data) |c| {
        if (c == '\n') lines += 1;
    }
    names = try alloc.alloc([]const u8, lines + 1);
    bal = try alloc.alloc(u64, lines + 1);
    var tsize: usize = 16;
    while (tsize < 2 * lines + 2) tsize *= 2;
    table = try alloc.alloc(u32, tsize);
    @memset(table, 0);
    mask = tsize - 1;

    var pos: usize = 0;
    while (pos < data.len) {
        var end = pos;
        while (end < data.len and data[end] != '\n') end += 1;
        const line = data[pos..end];
        pos = end + 1;

        var toks: [5][]const u8 = undefined;
        var nt: usize = 0;
        var i: usize = 0;
        while (i < line.len) {
            while (i < line.len and isWs(line[i])) i += 1;
            if (i >= line.len) break;
            const st = i;
            while (i < line.len and !isWs(line[i])) i += 1;
            if (nt < 5) toks[nt] = line[st..i];
            nt += 1;
        }
        if (nt == 0) continue;
        const cmd = toks[0];
        if (std.mem.eql(u8, cmd, "OPEN") and nt == 2) {
            if (find(toks[1]) != null) {
                put("ERR account exists\n");
            } else {
                insert(toks[1]);
                put("OK\n");
            }
        } else if ((std.mem.eql(u8, cmd, "DEPOSIT") or std.mem.eql(u8, cmd, "WITHDRAW")) and nt == 3) {
            const amt = parseAmount(toks[2]) orelse {
                put("ERR invalid amount\n");
                continue;
            };
            const a = find(toks[1]) orelse {
                put("ERR no such account\n");
                continue;
            };
            if (cmd[0] == 'D') {
                bal[a] += amt;
                put("OK\n");
            } else {
                if (amt > bal[a]) {
                    put("ERR insufficient funds\n");
                } else {
                    bal[a] -= amt;
                    put("OK\n");
                }
            }
        } else if (std.mem.eql(u8, cmd, "TRANSFER") and nt == 4) {
            const amt = parseAmount(toks[3]) orelse {
                put("ERR invalid amount\n");
                continue;
            };
            const a = find(toks[1]) orelse {
                put("ERR no such account\n");
                continue;
            };
            const b = find(toks[2]) orelse {
                put("ERR no such account\n");
                continue;
            };
            if (a == b) {
                put("ERR same account\n");
            } else if (amt > bal[a]) {
                put("ERR insufficient funds\n");
            } else {
                bal[a] -= amt;
                bal[b] += amt;
                put("OK\n");
            }
        } else {
            put("ERR bad command\n");
        }
    }

    put("BALANCES\n");
    const idx = try alloc.alloc(u32, nAcc);
    for (idx, 0..) |*p, k| p.* = @intCast(k);
    std.mem.sort(u32, idx, names[0..nAcc], lessFn);
    for (idx) |k| {
        put(names[k]);
        put(" ");
        putNum(bal[k] / 100);
        const c = bal[k] % 100;
        var two: [2]u8 = undefined;
        two[0] = @intCast('0' + c / 10);
        two[1] = @intCast('0' + c % 10);
        put(".");
        put(&two);
        put("\n");
    }

    var off: usize = 0;
    while (off < outLen) {
        const rc = linux.write(1, out[off..].ptr, outLen - off);
        const sr: isize = @bitCast(rc);
        if (sr <= 0) break;
        off += rc;
    }
}
```