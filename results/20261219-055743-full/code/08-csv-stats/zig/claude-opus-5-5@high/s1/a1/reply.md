The program reads all of stdin into a static buffer, then walks the CSV once with a small state machine.

**Reading and writing.** It uses raw Linux syscalls (`std.os.linux.read` and `write`) instead of the higher-level std I/O. I'm not certain how that API looks in Zig 0.17.1, and the syscalls stay the same across versions. The trade-off is that the program only runs on Linux.

**Column count.** The first line is pre-scanned to count header columns, toggling a "quoted" flag on every `"`. Escaped `""` toggles twice, so it cancels out. Per-column stats and header storage are then allocated with `page_allocator`.

**Per-field tracking.** Each field is unquoted on the fly (`""` becomes `"`). While reading it, the program tracks:
- the byte length;
- whether it still matches `^-?[0-9]+$` (a `-` is allowed only at position 0, and at least one digit is required);
- its numeric value, accumulated with wrapping arithmetic so long runs of leading zeros can't overflow.

**Per-column stats.** For each column the program keeps the non-empty count, an "all ints so far" flag, min, max, sum, and max length. Header fields from the first record are copied into separate storage.

```zig
const std = @import("std");
const linux = std.os.linux;

var inbuf: [8 * 1024 * 1024]u8 = undefined;
var outbuf: [1 << 16]u8 = undefined;
var outlen: usize = 0;

fn flush() void {
    var off: usize = 0;
    while (off < outlen) {
        const rc = linux.write(1, outbuf[off..].ptr, outlen - off);
        if (rc > (1 << 60) or rc == 0) break;
        off += rc;
    }
    outlen = 0;
}

fn put(s: []const u8) void {
    for (s) |c| {
        if (outlen == outbuf.len) flush();
        outbuf[outlen] = c;
        outlen += 1;
    }
}

fn putInt(v: i64) void {
    var tmp: [32]u8 = undefined;
    const s = std.fmt.bufPrint(&tmp, "{d}", .{v}) catch return;
    put(s);
}

const Col = struct {
    count: u64 = 0,
    allInt: bool = true,
    min: i64 = 0,
    max: i64 = 0,
    sum: i64 = 0,
    maxlen: usize = 0,
    hstart: usize = 0,
    hend: usize = 0,
};

pub fn main() !void {
    var n: usize = 0;
    while (n < inbuf.len) {
        const rc = linux.read(0, inbuf[n..].ptr, inbuf.len - n);
        if (rc == 0 or rc > (1 << 60)) break;
        n += rc;
    }
    const buf = inbuf[0..n];

    // count columns from header line
    var ncols: usize = 1;
    var firstLen: usize = 0;
    {
        var inq = false;
        var i: usize = 0;
        while (i < n) : (i += 1) {
            const c = buf[i];
            if (c == '"') {
                inq = !inq;
            } else if (c == ',' and !inq) {
                ncols += 1;
            } else if (c == '\n' and !inq) {
                break;
            }
        }
        firstLen = i;
    }

    const alloc = std.heap.page_allocator;
    const cols = try alloc.alloc(Col, ncols);
    for (cols) |*c| c.* = Col{};
    const hdr = try alloc.alloc(u8, firstLen + 1);
    var hlen: usize = 0;

    var p: usize = 0;
    var rec: usize = 0;
    while (p < n) {
        var col: usize = 0;
        while (true) {
            // parse field
            var len: usize = 0;
            var neg = false;
            var digits: usize = 0;
            var bad = false;
            var val: i64 = 0;
            const isHeader = rec == 0;
            if (isHeader and col < ncols) cols[col].hstart = hlen;

            if (p < n and buf[p] == '"') {
                p += 1;
                while (p < n) {
                    var c = buf[p];
                    if (c == '"') {
                        if (p + 1 < n and buf[p + 1] == '"') {
                            p += 2;
                            c = '"';
                        } else {
                            p += 1;
                            break;
                        }
                    } else {
                        p += 1;
                    }
                    // emit c
                    if (isHeader) {
                        if (hlen < hdr.len) {
                            hdr[hlen] = c;
                            hlen += 1;
                        }
                    } else {
                        if (len == 0 and c == '-') {
                            neg = true;
                        } else if (c >= '0' and c <= '9') {
                            val = val *% 10 +% @as(i64, c - '0');
                            digits += 1;
                        } else {
                            bad = true;
                        }
                    }
                    len += 1;
                }
            } else {
                while (p < n and buf[p] != ',' and buf[p] != '\n') {
                    const c = buf[p];
                    p += 1;
                    if (isHeader) {
                        if (hlen < hdr.len) {
                            hdr[hlen] = c;
                            hlen += 1;
                        }
                    } else {
                        if (len == 0 and c == '-') {
                            neg = true;
                        } else if (c >= '0' and c <= '9') {
                            val = val *% 10 +% @as(i64, c - '0');
                            digits += 1;
                        } else {
                            bad = true;
                        }
                    }
                    len += 1;
                }
            }

            if (col < ncols) {
                const cs = &cols[col];
                if (isHeader) {
                    cs.hend = hlen;
                } else {
                    if (len > cs.maxlen) cs.maxlen = len;
                    if (len > 0) {
                        const isInt = !bad and digits > 0;
                        if (!isInt) {
                            cs.allInt = false;
                        } else {
                            const v: i64 = if (neg) -%val else val;
                            if (cs.count == 0) {
                                cs.min = v;
                                cs.max = v;
                            } else {
                                if (v < cs.min) cs.min = v;
                                if (v > cs.max) cs.max = v;
                            }
                            cs.sum +%= v;
                        }
                        cs.count += 1;
                    }
                }
            }

            col += 1;
            if (p < n and buf[p] == ',') {
                p += 1;
                continue;
            }
            if (p < n and buf[p] == '\n') p += 1;
            break;
        }
        rec += 1;
    }

    for (cols) |*cs| {
        put(hdr[cs.hstart..cs.hend]);
        if (cs.count == 0) {
            put(": empty\n");
        } else if (cs.allInt) {
            put(": int count=");
            putInt(@intCast(cs.count));
            put(" min=");
            putInt(cs.min);
            put(" max=");
            putInt(cs.max);
            put(" sum=");
            putInt(cs.sum);
            put("\n");
        } else {
            put(": text count=");
            putInt(@intCast(cs.count));
            put(" maxlen=");
            putInt(@intCast(cs.maxlen));
            put("\n");
        }
    }
    flush();
}
```