The program scans each line once from left to right:

- **Brackets:** opening brackets go on a stack along with their column. A closing bracket must match the top of the stack. If it doesn't, the line reports `unexpected` and scanning stops.
- **Strings:** a `"` outside a string starts one, and its column is remembered. Inside a string, a backslash skips the next character only if one exists before the end of the line. Otherwise the string stays open.
- **End of line:** if a string is still open, report its opening column as `unterminated string`. Otherwise, if brackets remain, report the bottom of the stack (the leftmost open bracket) as `unclosed`. If neither applies, print `OK`.

A final line without a trailing `\n` is still processed if it is non-empty.

Zig's I/O APIs have changed a lot between recent versions, and I couldn't confirm the 0.17.1 ones. So the program avoids them: it reads and writes with raw Linux syscalls (`std.os.linux.read`/`write`) and uses only `std.heap.page_allocator`. Numbers are formatted by hand. This means it will only build and run on Linux.

```zig
const std = @import("std");
const linux = std.os.linux;

var out_buf: [1 << 16]u8 = undefined;
var out_len: usize = 0;

fn flush() void {
    var off: usize = 0;
    while (off < out_len) {
        const rc = linux.write(1, out_buf[off..].ptr, out_len - off);
        const r: isize = @bitCast(rc);
        if (r <= 0) break;
        off += @intCast(r);
    }
    out_len = 0;
}

fn put(s: []const u8) void {
    for (s) |c| {
        if (out_len == out_buf.len) flush();
        out_buf[out_len] = c;
        out_len += 1;
    }
}

fn putNum(n: usize) void {
    var tmp: [24]u8 = undefined;
    var i: usize = tmp.len;
    var v = n;
    if (v == 0) {
        i -= 1;
        tmp[i] = '0';
    }
    while (v > 0) {
        i -= 1;
        tmp[i] = @intCast('0' + v % 10);
        v /= 10;
    }
    put(tmp[i..]);
}

fn errLine(col: usize, msg: []const u8, ch: ?u8) void {
    put("ERR ");
    putNum(col);
    put(" ");
    put(msg);
    if (ch) |c| {
        put(" ");
        put(&[_]u8{c});
    }
    put("\n");
}

pub fn main() void {
    const alloc = std.heap.page_allocator;
    var cap: usize = 1 << 20;
    var buf = alloc.alloc(u8, cap) catch return;
    var len: usize = 0;
    while (true) {
        if (len == cap) {
            const nb = alloc.alloc(u8, cap * 2) catch return;
            @memcpy(nb[0..len], buf[0..len]);
            alloc.free(buf);
            buf = nb;
            cap *= 2;
        }
        const rc = linux.read(0, buf[len..].ptr, cap - len);
        const r: isize = @bitCast(rc);
        if (r <= 0) break;
        len += @intCast(r);
    }
    const data = buf[0..len];

    const stack_ch = alloc.alloc(u8, len + 1) catch return;
    const stack_col = alloc.alloc(usize, len + 1) catch return;

    var start: usize = 0;
    while (start < len) {
        var end = start;
        while (end < len and data[end] != '\n') end += 1;
        const line = data[start..end];
        start = end + 1;

        var sp: usize = 0;
        var in_str = false;
        var str_col: usize = 0;
        var done = false;
        var i: usize = 0;
        while (i < line.len) : (i += 1) {
            const c = line[i];
            if (in_str) {
                if (c == '\\') {
                    if (i + 1 < line.len) i += 1;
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
                        errLine(i + 1, "unexpected", c);
                        done = true;
                        break;
                    }
                    sp -= 1;
                },
                else => {},
            }
        }
        if (done) continue;
        if (in_str) {
            errLine(str_col, "unterminated string", null);
        } else if (sp > 0) {
            errLine(stack_col[0], "unclosed", stack_ch[0]);
        } else {
            put("OK\n");
        }
    }
    flush();
}
```