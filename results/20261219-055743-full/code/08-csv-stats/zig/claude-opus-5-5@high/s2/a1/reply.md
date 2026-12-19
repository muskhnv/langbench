The program reads all of standard input into a static buffer and parses it in one pass with a small field scanner.

**Reading and writing I/O.** It uses raw Linux `read` and `write` syscalls. The standard library's I/O APIs have changed a lot across recent Zig versions, and I wasn't sure which ones Zig 0.17.1 provides. The syscalls avoid that uncertainty, but they tie the program to Linux.

**Field scanner.** Each call returns the field's value and the character that ended it: a comma, a newline, or end of input.
- A quoted field is copied into a scratch buffer with `""` collapsed to `"`. Commas and newlines inside quotes are kept as part of the value.
- An unquoted field is returned as a slice of the input.
- A record ends at a newline or at end of input. A final `\n` does not start a new record.

**Header.** Header fields contain no newlines, so the number of columns is at most (commas on the first line + 1). The per-column arrays are sized from that bound. Header names are copied out before the scratch buffer is reused for data fields.

**Per-column statistics.**
- `count` is the number of non-empty values.
- `maxlen` is the length of the longest unquoted value.
- An `isInt` flag starts true. It turns false the first time a non-empty value fails the `^-?[0-9]+$` check.
- `min`, `max` and `sum` are 64-bit integers.

Integers are parsed digit by digit, so `007` becomes 7 and `-0` becomes 0. Wrapping arithmetic is used as a safety measure; values within ±10^12 never actually overflow.

**Output.** Each line is formatted with `bufPrint` into one output buffer, which is written out at the end. A column prints as:
- `empty` if its count is 0;
- `int` if every non-empty value was an integer;
- `text` otherwise.

```zig
const std = @import("std");
const linux = std.os.linux;

var buf: [6 * 1024 * 1024]u8 = undefined;
var scratch: [6 * 1024 * 1024]u8 = undefined;
var hbuf: [6 * 1024 * 1024]u8 = undefined;
var n: usize = 0;
var pos: usize = 0;

const Field = struct { val: []const u8, term: u8 };

fn parseField() Field {
    if (pos < n and buf[pos] == '"') {
        pos += 1;
        var k: usize = 0;
        while (pos < n) {
            const c = buf[pos];
            if (c == '"') {
                if (pos + 1 < n and buf[pos + 1] == '"') {
                    scratch[k] = '"';
                    k += 1;
                    pos += 2;
                } else {
                    pos += 1;
                    break;
                }
            } else {
                scratch[k] = c;
                k += 1;
                pos += 1;
            }
        }
        var term: u8 = 0;
        if (pos < n) {
            term = buf[pos];
            pos += 1;
        }
        return .{ .val = scratch[0..k], .term = term };
    } else {
        const start = pos;
        while (pos < n and buf[pos] != ',' and buf[pos] != '\n') pos += 1;
        const v = buf[start..pos];
        var term: u8 = 0;
        if (pos < n) {
            term = buf[pos];
            pos += 1;
        }
        return .{ .val = v, .term = term };
    }
}

const Col = struct {
    count: u64 = 0,
    isInt: bool = true,
    min: i64 = std.math.maxInt(i64),
    max: i64 = std.math.minInt(i64),
    sum: i64 = 0,
    maxlen: usize = 0,
};

fn parseInt(s: []const u8) ?i64 {
    if (s.len == 0) return null;
    var i: usize = 0;
    var neg = false;
    if (s[0] == '-') {
        neg = true;
        i = 1;
    }
    if (i >= s.len) return null;
    var v: i64 = 0;
    while (i < s.len) : (i += 1) {
        const c = s[i];
        if (c < '0' or c > '9') return null;
        v = v *% 10 +% @as(i64, c - '0');
    }
    return if (neg) -%v else v;
}

pub fn main() void {
    while (n < buf.len) {
        const r = linux.read(0, buf[n..].ptr, buf.len - n);
        if (r == 0 or @as(isize, @bitCast(r)) < 0) break;
        n += r;
    }
    if (n == 0) return;
    // bound columns
    var bound: usize = 1;
    {
        var i: usize = 0;
        while (i < n and buf[i] != '\n') : (i += 1) {
            if (buf[i] == ',') bound += 1;
        }
    }
    const alloc = std.heap.page_allocator;
    const names = alloc.alloc([]const u8, bound) catch return;
    const cols = alloc.alloc(Col, bound) catch return;
    @memset(cols, Col{});
    var ncols: usize = 0;
    var hk: usize = 0;
    while (true) {
        const f = parseField();
        if (ncols < bound) {
            @memcpy(hbuf[hk .. hk + f.val.len], f.val);
            names[ncols] = hbuf[hk .. hk + f.val.len];
            hk += f.val.len;
            ncols += 1;
        }
        if (f.term != ',') break;
    }
    while (pos < n) {
        var col: usize = 0;
        while (true) {
            const f = parseField();
            if (col < ncols) {
                const c = &cols[col];
                const v = f.val;
                if (v.len > c.maxlen) c.maxlen = v.len;
                if (v.len > 0) {
                    c.count += 1;
                    if (c.isInt) {
                        if (parseInt(v)) |x| {
                            if (x < c.min) c.min = x;
                            if (x > c.max) c.max = x;
                            c.sum +%= x;
                        } else {
                            c.isInt = false;
                        }
                    }
                }
            }
            col += 1;
            if (f.term != ',') break;
        }
    }
    const out = alloc.alloc(u8, hk + ncols * 160 + 16) catch return;
    var o: usize = 0;
    for (0..ncols) |ci| {
        const c = cols[ci];
        const s = if (c.count == 0)
            std.fmt.bufPrint(out[o..], "{s}: empty\n", .{names[ci]}) catch unreachable
        else if (c.isInt)
            std.fmt.bufPrint(out[o..], "{s}: int count={d} min={d} max={d} sum={d}\n", .{ names[ci], c.count, c.min, c.max, c.sum }) catch unreachable
        else
            std.fmt.bufPrint(out[o..], "{s}: text count={d} maxlen={d}\n", .{ names[ci], c.count, c.maxlen }) catch unreachable;
        o += s.len;
    }
    var w: usize = 0;
    while (w < o) {
        const r = linux.write(1, out[w..].ptr, o - w);
        if (@as(isize, @bitCast(r)) <= 0) break;
        w += r;
    }
}
```