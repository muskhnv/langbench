The program reads all of standard input, then makes a single pass over each record with a small CSV state machine. It keeps running statistics for every column.

**Parsing**
- A quoted field is unescaped into a scratch buffer, with `""` turned into one `"`. Its length is measured after unquoting.
- A field ends at `,`, at `\n`, or at end of input.
- A final `\n` does not start a new record, because the record loop stops once the position reaches the end of input.

**Per-column statistics**
- `count`: the number of non-empty values.
- `maxlen`: the longest value in bytes.
- `allInt`: whether every non-empty value matched `^-?[0-9]+$`.
- `min`, `max` and `sum`: kept as 64-bit integers.
- Integer digits are accumulated with wrapping arithmetic. This keeps long runs of leading zeros (like `000…07`) from tripping overflow checks.

**Output**
- A column with no non-empty values prints `empty`. Otherwise it prints `int` if every non-empty value was an integer, and `text` if not.
- Numbers are formatted from the parsed values, so `007` prints as `7` and `-0` as `0`.
- Output is buffered and flushed in chunks, so very long headers are handled.

**I/O**
- The program reads and writes through raw Linux syscalls (`std.os.linux.read`/`write`). This avoids depending on the standard library's file and reader APIs, which have changed across Zig versions. It assumes a Linux target.

```zig
const std = @import("std");
const linux = std.os.linux;

var outbuf: [65536]u8 = undefined;
var outlen: usize = 0;

fn rawWrite(b: []const u8) void {
    var off: usize = 0;
    while (off < b.len) {
        const rc = linux.write(1, b[off..].ptr, b.len - off);
        const s: isize = @bitCast(rc);
        if (s <= 0) break;
        off += @intCast(s);
    }
}

fn flush() void {
    rawWrite(outbuf[0..outlen]);
    outlen = 0;
}

fn emit(b: []const u8) void {
    if (b.len > outbuf.len - outlen) flush();
    if (b.len > outbuf.len) {
        rawWrite(b);
        return;
    }
    @memcpy(outbuf[outlen .. outlen + b.len], b);
    outlen += b.len;
}

const Col = struct {
    count: u64 = 0,
    allInt: bool = true,
    min: i64 = 0,
    max: i64 = 0,
    sum: i64 = 0,
    maxlen: usize = 0,
};

const Term = enum { comma, newline, eof };

const FieldRes = struct { pos: usize, len: usize, term: Term };

fn parseField(in: []const u8, start: usize, scratch: []u8) FieldRes {
    var pos = start;
    var n: usize = 0;
    if (pos < in.len and in[pos] == '"') {
        pos += 1;
        while (pos < in.len) {
            const c = in[pos];
            if (c == '"') {
                if (pos + 1 < in.len and in[pos + 1] == '"') {
                    scratch[n] = '"';
                    n += 1;
                    pos += 2;
                } else {
                    pos += 1;
                    break;
                }
            } else {
                scratch[n] = c;
                n += 1;
                pos += 1;
            }
        }
    } else {
        while (pos < in.len and in[pos] != ',' and in[pos] != '\n') {
            scratch[n] = in[pos];
            n += 1;
            pos += 1;
        }
    }
    var term: Term = .eof;
    if (pos < in.len) {
        if (in[pos] == ',') {
            term = .comma;
        } else {
            term = .newline;
        }
        pos += 1;
    }
    return .{ .pos = pos, .len = n, .term = term };
}

pub fn main() !void {
    const alloc = std.heap.page_allocator;
    var buf = try alloc.alloc(u8, 8 * 1024 * 1024);
    var len: usize = 0;
    while (true) {
        if (len == buf.len) {
            buf = try alloc.realloc(buf, buf.len * 2);
        }
        const rc = linux.read(0, buf[len..].ptr, buf.len - len);
        const s: isize = @bitCast(rc);
        if (s <= 0) break;
        len += @intCast(s);
    }
    const in = buf[0..len];
    const scratch = try alloc.alloc(u8, len + 1);
    const hdrbuf = try alloc.alloc(u8, len + 1);

    // pass 1: count header fields
    var ncols: usize = 0;
    var pos: usize = 0;
    while (true) {
        const r = parseField(in, pos, scratch);
        pos = r.pos;
        ncols += 1;
        if (r.term != .comma) break;
    }
    const hoff = try alloc.alloc(usize, ncols);
    const hlen = try alloc.alloc(usize, ncols);
    const cols = try alloc.alloc(Col, ncols);
    for (cols) |*c| c.* = .{};
    // pass 2: store headers
    pos = 0;
    var hpos: usize = 0;
    var ci: usize = 0;
    while (true) {
        const r = parseField(in, pos, scratch);
        pos = r.pos;
        @memcpy(hdrbuf[hpos .. hpos + r.len], scratch[0..r.len]);
        hoff[ci] = hpos;
        hlen[ci] = r.len;
        hpos += r.len;
        ci += 1;
        if (r.term != .comma) break;
    }

    while (pos < in.len) {
        var col: usize = 0;
        while (true) {
            const r = parseField(in, pos, scratch);
            pos = r.pos;
            if (col < ncols) {
                const c = &cols[col];
                const v = scratch[0..r.len];
                if (v.len > c.maxlen) c.maxlen = v.len;
                if (v.len > 0) {
                    c.count += 1;
                    if (c.allInt) {
                        var ok = true;
                        var i: usize = 0;
                        var neg = false;
                        if (v[0] == '-') {
                            neg = true;
                            i = 1;
                        }
                        if (i >= v.len) ok = false;
                        var val: i64 = 0;
                        while (i < v.len) : (i += 1) {
                            const d = v[i];
                            if (d < '0' or d > '9') {
                                ok = false;
                                break;
                            }
                            val = val *% 10 +% @as(i64, d - '0');
                        }
                        if (!ok) {
                            c.allInt = false;
                        } else {
                            if (neg) val = -val;
                            if (c.count == 1) {
                                c.min = val;
                                c.max = val;
                            } else {
                                if (val < c.min) c.min = val;
                                if (val > c.max) c.max = val;
                            }
                            c.sum +%= val;
                        }
                    }
                }
            }
            col += 1;
            if (r.term != .comma) break;
        }
    }

    var line: [256]u8 = undefined;
    for (cols, 0..) |c, i| {
        emit(hdrbuf[hoff[i] .. hoff[i] + hlen[i]]);
        if (c.count == 0) {
            emit(": empty\n");
        } else if (c.allInt) {
            const s = try std.fmt.bufPrint(&line, ": int count={d} min={d} max={d} sum={d}\n", .{ c.count, c.min, c.max, c.sum });
            emit(s);
        } else {
            const s = try std.fmt.bufPrint(&line, ": text count={d} maxlen={d}\n", .{ c.count, c.maxlen });
            emit(s);
        }
    }
    flush();
}
```