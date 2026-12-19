## Approach

Each number has at most 20,000 digits, so schoolbook multiplication is fast enough. I store numbers in base 10^9 limbs, which keeps each limb product within a `u64`.

- **Parsing:** Read stdin into a fixed buffer, split on whitespace, strip the optional `-`, and split the digits into 9-digit limbs from the least significant end.
- **Multiplication:** For each row, propagate the carry immediately. The running value `res[i+j] + a[i]*b[j] + carry` stays below about 10^18 + 2·10^9, so it never overflows.
- **Sign and zero:** The result is negative only if the signs differ and the product is nonzero. Zero is printed as `0`.
- **Output:** Print the most significant limb without padding and the rest zero-padded to 9 digits, then write the buffer to stdout.

I/O uses `std.posix` calls, which avoids the reader/writer API changes in Zig 0.15. I have not compiled or run this.

```zig
const std = @import("std");

const BASE: u64 = 1_000_000_000;

const Num = struct {
    neg: bool,
    limbs: []u64,
};

fn parse(gpa: std.mem.Allocator, s: []const u8) !Num {
    var neg = false;
    var digits = s;
    if (digits.len > 0 and digits[0] == '-') {
        neg = true;
        digits = digits[1..];
    }
    const n = digits.len;
    const count = (n + 8) / 9;
    const limbs = try gpa.alloc(u64, count);
    var k: usize = 0;
    while (k < count) : (k += 1) {
        const end = n - k * 9;
        const start = if (end >= 9) end - 9 else 0;
        var v: u64 = 0;
        for (digits[start..end]) |c| {
            v = v * 10 + @as(u64, c - '0');
        }
        limbs[k] = v;
    }
    return Num{ .neg = neg, .limbs = limbs };
}

fn writeAll(fd: std.posix.fd_t, buf: []const u8) !void {
    var off: usize = 0;
    while (off < buf.len) {
        off += try std.posix.write(fd, buf[off..]);
    }
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;

    var inbuf: [1 << 17]u8 = undefined;
    var len: usize = 0;
    while (true) {
        const n = try std.posix.read(std.posix.STDIN_FILENO, inbuf[len..]);
        if (n == 0) break;
        len += n;
    }

    var it = std.mem.tokenizeAny(u8, inbuf[0..len], " \r\n\t");
    const sa = it.next() orelse return;
    const sb = it.next() orelse return;

    const a = try parse(gpa, sa);
    const b = try parse(gpa, sb);
    const la = a.limbs.len;
    const lb = b.limbs.len;

    const res = try gpa.alloc(u64, la + lb);
    @memset(res, 0);

    var i: usize = 0;
    while (i < la) : (i += 1) {
        var carry: u64 = 0;
        const ai = a.limbs[i];
        var j: usize = 0;
        while (j < lb) : (j += 1) {
            const cur = res[i + j] + ai * b.limbs[j] + carry;
            res[i + j] = cur % BASE;
            carry = cur / BASE;
        }
        res[i + lb] = carry;
    }

    // Trim leading (most significant) zero limbs.
    var top: usize = la + lb;
    while (top > 1 and res[top - 1] == 0) : (top -= 1) {}

    const is_zero = (top == 1 and res[0] == 0);
    const out_neg = (a.neg != b.neg) and !is_zero;

    const out = try gpa.alloc(u8, top * 9 + 4);
    var pos: usize = 0;
    if (is_zero) {
        out[0] = '0';
        pos = 1;
    } else {
        if (out_neg) {
            out[0] = '-';
            pos = 1;
        }
        const first = try std.fmt.bufPrint(out[pos..], "{d}", .{res[top - 1]});
        pos += first.len;
        var idx: usize = top - 1;
        while (idx > 0) {
            idx -= 1;
            const part = try std.fmt.bufPrint(out[pos..], "{d:0>9}", .{res[idx]});
            pos += part.len;
        }
    }
    out[pos] = '\n';
    pos += 1;

    try writeAll(std.posix.STDOUT_FILENO, out[0..pos]);
}
```