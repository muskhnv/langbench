The bug is in the balance formatting. The `{d:0>2}` spec on a signed `i64` produced `+25`, so the fraction digits are wrong. I'm now casting to unsigned and printing the two fraction digits separately, which avoids that format path entirely.

```zig
const std = @import("std");

var out_buf: [65536]u8 = undefined;
var out_len: usize = 0;

fn flushOut() void {
    defer out_len = 0;
    var off: usize = 0;
    while (off < out_len) {
        const rc = std.os.linux.write(1, out_buf[off..out_len].ptr, out_len - off);
        const signed: isize = @bitCast(rc);
        if (signed <= 0) return;
        off += @as(usize, @intCast(signed));
    }
}

fn emit(s: []const u8) void {
    var i: usize = 0;
    while (i < s.len) {
        if (out_len == out_buf.len) flushOut();
        const k = @min(out_buf.len - out_len, s.len - i);
        @memcpy(out_buf[out_len..][0..k], s[i..][0..k]);
        out_len += k;
        i += k;
    }
}

const Account = struct {
    name: []const u8,
    bal: i64,
};

fn lessThan(_: void, a: Account, b: Account) bool {
    return std.mem.lessThan(u8, a.name, b.name);
}

const Ledger = struct {
    accounts: []Account,
    n: usize,
    table: []i32,

    fn hashName(name: []const u8) u64 {
        var h: u64 = 14695981039346656037;
        for (name) |c| {
            h = (h ^ @as(u64, c)) *% 1099511628211;
        }
        return h;
    }

    fn find(self: *Ledger, name: []const u8) ?usize {
        const mask: usize = self.table.len - 1;
        var idx: usize = @as(usize, @truncate(hashName(name))) & mask;
        while (true) {
            const t = self.table[idx];
            if (t < 0) return null;
            const ai: usize = @intCast(t);
            if (std.mem.eql(u8, self.accounts[ai].name, name)) return ai;
            idx = (idx + 1) & mask;
        }
    }

    fn add(self: *Ledger, name: []const u8) void {
        const mask: usize = self.table.len - 1;
        var idx: usize = @as(usize, @truncate(hashName(name))) & mask;
        while (self.table[idx] >= 0) {
            idx = (idx + 1) & mask;
        }
        self.accounts[self.n] = Account{ .name = name, .bal = 0 };
        self.table[idx] = @intCast(self.n);
        self.n += 1;
    }
};

fn isWs(c: u8) bool {
    return c == ' ' or c == '\t' or c == '\r' or c == 0x0b or c == 0x0c;
}

fn isDigit(c: u8) bool {
    return c >= '0' and c <= '9';
}

// Returns amount in cents if valid and > 0, else null.
fn parseAmount(s: []const u8) ?i64 {
    var i: usize = 0;
    var ip: i64 = 0;
    var digits: usize = 0;
    while (i < s.len and isDigit(s[i])) {
        digits += 1;
        if (digits > 15) return null;
        ip = ip * 10 + @as(i64, s[i] - '0');
        i += 1;
    }
    if (digits == 0) return null;
    var frac: i64 = 0;
    if (i < s.len and s[i] == '.') {
        i += 1;
        var fd: usize = 0;
        while (i < s.len and isDigit(s[i])) {
            if (fd >= 2) return null;
            frac = frac * 10 + @as(i64, s[i] - '0');
            fd += 1;
            i += 1;
        }
        if (fd == 0) return null;
        if (fd == 1) frac *= 10;
    }
    if (i != s.len) return null;
    const cents = ip * 100 + frac;
    if (cents <= 0) return null;
    return cents;
}

fn process(ld: *Ledger, line: []const u8) void {
    var toks: [5][]const u8 = undefined;
    var nt: usize = 0;
    var i: usize = 0;
    while (true) {
        while (i < line.len and isWs(line[i])) i += 1;
        if (i >= line.len) break;
        const st = i;
        while (i < line.len and !isWs(line[i])) i += 1;
        if (nt < 5) {
            toks[nt] = line[st..i];
        }
        nt += 1;
    }
    if (nt == 0) return;
    const cmd = toks[0];

    if (std.mem.eql(u8, cmd, "OPEN")) {
        if (nt != 2) {
            emit("ERR bad command\n");
            return;
        }
        if (ld.find(toks[1]) != null) {
            emit("ERR account exists\n");
            return;
        }
        ld.add(toks[1]);
        emit("OK\n");
    } else if (std.mem.eql(u8, cmd, "DEPOSIT")) {
        if (nt != 3) {
            emit("ERR bad command\n");
            return;
        }
        const amt = parseAmount(toks[2]) orelse {
            emit("ERR invalid amount\n");
            return;
        };
        const acc = ld.find(toks[1]) orelse {
            emit("ERR no such account\n");
            return;
        };
        ld.accounts[acc].bal += amt;
        emit("OK\n");
    } else if (std.mem.eql(u8, cmd, "WITHDRAW")) {
        if (nt != 3) {
            emit("ERR bad command\n");
            return;
        }
        const amt = parseAmount(toks[2]) orelse {
            emit("ERR invalid amount\n");
            return;
        };
        const acc = ld.find(toks[1]) orelse {
            emit("ERR no such account\n");
            return;
        };
        if (ld.accounts[acc].bal < amt) {
            emit("ERR insufficient funds\n");
            return;
        }
        ld.accounts[acc].bal -= amt;
        emit("OK\n");
    } else if (std.mem.eql(u8, cmd, "TRANSFER")) {
        if (nt != 4) {
            emit("ERR bad command\n");
            return;
        }
        const amt = parseAmount(toks[3]) orelse {
            emit("ERR invalid amount\n");
            return;
        };
        const from = ld.find(toks[1]) orelse {
            emit("ERR no such account\n");
            return;
        };
        const to = ld.find(toks[2]) orelse {
            emit("ERR no such account\n");
            return;
        };
        if (from == to) {
            emit("ERR same account\n");
            return;
        }
        if (ld.accounts[from].bal < amt) {
            emit("ERR insufficient funds\n");
            return;
        }
        ld.accounts[from].bal -= amt;
        ld.accounts[to].bal += amt;
        emit("OK\n");
    } else {
        emit("ERR bad command\n");
    }
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;

    var cap: usize = 1 << 22;
    var buf = try gpa.alloc(u8, cap);
    var len: usize = 0;
    while (true) {
        if (len == cap) {
            const nb = try gpa.alloc(u8, cap * 2);
            @memcpy(nb[0..len], buf[0..len]);
            gpa.free(buf);
            buf = nb;
            cap *= 2;
        }
        const rc = std.os.linux.read(0, buf[len..cap].ptr, cap - len);
        const signed: isize = @bitCast(rc);
        if (signed <= 0) break;
        len += @as(usize, @intCast(signed));
    }

    const accounts = try gpa.alloc(Account, 200005);
    const table = try gpa.alloc(i32, 1 << 19);
    @memset(table, -1);
    var ledger = Ledger{
        .accounts = accounts,
        .n = 0,
        .table = table,
    };

    var pos: usize = 0;
    while (pos < len) {
        var e = pos;
        while (e < len and buf[e] != '\n') e += 1;
        process(&ledger, buf[pos..e]);
        pos = e + 1;
    }

    emit("BALANCES\n");
    const accs = ledger.accounts[0..ledger.n];
    std.mem.sort(Account, accs, {}, lessThan);
    var tmp: [64]u8 = undefined;
    for (accs) |a| {
        emit(a.name);
        emit(" ");
        const ipu: u64 = @intCast(@divTrunc(a.bal, 100));
        const fpu: u64 = @intCast(@mod(a.bal, 100));
        const s = std.fmt.bufPrint(&tmp, "{d}.{d}{d}", .{ ipu, fpu / 10, fpu % 10 }) catch unreachable;
        emit(s);
        emit("\n");
    }
    flushOut();
}
```