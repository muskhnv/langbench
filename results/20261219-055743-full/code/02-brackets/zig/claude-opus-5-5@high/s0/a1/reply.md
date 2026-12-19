The program scans each line left to right and keeps a stack of open brackets with their columns:

- **Outside a string**, an opening bracket is pushed. A closing bracket must match the top of the stack. Otherwise the line reports `unexpected` and scanning stops. A `"` starts a string, and its column is remembered.
- **Inside a string**, a backslash skips the next character. At the end of the line it escapes nothing. A `"` ends the string.
- **At the end of the line**, the checks follow the spec's order. An open string gives `unterminated string`. Otherwise, if the stack is not empty, its bottom entry is the leftmost bracket still open. If neither applies, the line is `OK`.

A final line without a trailing `\n` is still checked. A `\r` before the newline is dropped.

Recent Zig versions keep changing the standard I/O and formatting APIs. To stay safe, the program reads and writes with raw Linux system calls and formats numbers by hand. As a result it only runs on Linux.

```zig
const std = @import("std");
const linux = std.os.linux;

pub fn main() !void {
    const alloc = std.heap.page_allocator;
    var cap: usize = 1 << 16;
    var buf = try alloc.alloc(u8, cap);
    var len: usize = 0;
    while (true) {
        if (len == cap) {
            const ncap = cap * 2;
            buf = try alloc.realloc(buf, ncap);
            cap = ncap;
        }
        const r = linux.read(0, buf.ptr + len, cap - len);
        const sr: isize = @bitCast(r);
        if (sr <= 0) break;
        len += @intCast(sr);
    }
    const data = buf[0..len];

    var out_cap: usize = len * 2 + 1024;
    var out = try alloc.alloc(u8, out_cap);
    var olen: usize = 0;

    const stack_ch = try alloc.alloc(u8, len + 1);
    const stack_col = try alloc.alloc(usize, len + 1);

    var pos: usize = 0;
    while (pos < len) {
        var end = pos;
        while (end < len and data[end] != '\n') end += 1;
        var line = data[pos..end];
        if (line.len > 0 and line[line.len - 1] == '\r') line = line[0 .. line.len - 1];
        pos = end + 1;

        // ensure output space
        if (olen + 64 > out_cap) {
            const ncap = out_cap * 2 + 64;
            out = try alloc.realloc(out, ncap);
            out_cap = ncap;
        }

        var sp: usize = 0;
        var in_str = false;
        var str_col: usize = 0;
        var err_kind: u8 = 0; // 0 none, 1 unexpected
        var err_col: usize = 0;
        var err_ch: u8 = 0;
        var i: usize = 0;
        while (i < line.len) : (i += 1) {
            const c = line[i];
            if (in_str) {
                if (c == '\\') {
                    if (i + 1 < line.len) {
                        i += 1;
                    } else {
                        break;
                    }
                } else if (c == '"') {
                    in_str = false;
                }
                continue;
            }
            switch (c) {
                '"' => {
                    in_str = true;
                    str_col = i + 1;
                },
                '(', '[', '{' => {
                    stack_ch[sp] = c;
                    stack_col[sp] = i + 1;
                    sp += 1;
                },
                ')', ']', '}' => {
                    const want: u8 = switch (c) {
                        ')' => '(',
                        ']' => '[',
                        else => '{',
                    };
                    if (sp == 0 or stack_ch[sp - 1] != want) {
                        err_kind = 1;
                        err_col = i + 1;
                        err_ch = c;
                        break;
                    }
                    sp -= 1;
                },
                else => {},
            }
        }

        if (err_kind == 1) {
            olen = put(out, olen, "ERR ");
            olen = putNum(out, olen, err_col);
            olen = put(out, olen, " unexpected ");
            out[olen] = err_ch;
            olen += 1;
        } else if (in_str) {
            olen = put(out, olen, "ERR ");
            olen = putNum(out, olen, str_col);
            olen = put(out, olen, " unterminated string");
        } else if (sp > 0) {
            olen = put(out, olen, "ERR ");
            olen = putNum(out, olen, stack_col[0]);
            olen = put(out, olen, " unclosed ");
            out[olen] = stack_ch[0];
            olen += 1;
        } else {
            olen = put(out, olen, "OK");
        }
        out[olen] = '\n';
        olen += 1;
    }

    var w: usize = 0;
    while (w < olen) {
        const r = linux.write(1, out.ptr + w, olen - w);
        const sr: isize = @bitCast(r);
        if (sr <= 0) break;
        w += @intCast(sr);
    }
}

fn put(out: []u8, olen: usize, s: []const u8) usize {
    @memcpy(out[olen .. olen + s.len], s);
    return olen + s.len;
}

fn putNum(out: []u8, olen: usize, n: usize) usize {
    var tmp: [24]u8 = undefined;
    var k: usize = 0;
    var v = n;
    if (v == 0) {
        tmp[0] = '0';
        k = 1;
    }
    while (v > 0) {
        tmp[k] = @intCast('0' + v % 10);
        v /= 10;
        k += 1;
    }
    var o = olen;
    while (k > 0) {
        k -= 1;
        out[o] = tmp[k];
        o += 1;
    }
    return o;
}
```