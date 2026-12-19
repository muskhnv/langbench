```zig
const std = @import("std");
const linux = std.os.linux;

var outbuf: [65536]u8 = undefined;
var outlen: usize = 0;

var col: usize = 0;
var pending: bool = false;
var stack_ch: [1 << 16]u8 = undefined;
var stack_col: [1 << 16]usize = undefined;
var sp: usize = 0;
var in_str: bool = false;
var esc: bool = false;
var str_col: usize = 0;
var failed: bool = false;

fn flush() void {
    var off: usize = 0;
    while (off < outlen) {
        const rc = linux.write(1, outbuf[off..].ptr, outlen - off);
        if (rc == 0 or @as(isize, @bitCast(rc)) < 0) break;
        off += rc;
    }
    outlen = 0;
}

fn emit(comptime fmt: []const u8, args: anytype) void {
    var tmp: [128]u8 = undefined;
    const s = std.fmt.bufPrint(&tmp, fmt, args) catch return;
    if (outlen + s.len > outbuf.len) flush();
    for (s, 0..) |b, i| {
        outbuf[outlen + i] = b;
    }
    outlen += s.len;
}

fn finishLine() void {
    if (!failed) {
        if (in_str) {
            emit("ERR {d} unterminated string\n", .{str_col});
        } else if (sp > 0) {
            emit("ERR {d} unclosed {c}\n", .{ stack_col[0], stack_ch[0] });
        } else {
            emit("OK\n", .{});
        }
    }
    col = 0;
    sp = 0;
    in_str = false;
    esc = false;
    failed = false;
    pending = false;
}

fn process(c: u8) void {
    if (c == '\n') {
        finishLine();
        return;
    }
    pending = true;
    col += 1;
    if (failed) return;
    if (in_str) {
        if (esc) {
            esc = false;
            return;
        }
        if (c == '\\') {
            esc = true;
            return;
        }
        if (c == '"') in_str = false;
        return;
    }
    switch (c) {
        '"' => {
            in_str = true;
            str_col = col;
        },
        '(', '[', '{' => {
            if (sp < stack_ch.len) {
                stack_ch[sp] = c;
                stack_col[sp] = col;
                sp += 1;
            }
        },
        ')', ']', '}' => {
            const want: u8 = switch (c) {
                ')' => '(',
                ']' => '[',
                else => '{',
            };
            if (sp == 0 or stack_ch[sp - 1] != want) {
                emit("ERR {d} unexpected {c}\n", .{ col, c });
                failed = true;
            } else {
                sp -= 1;
            }
        },
        else => {},
    }
}

pub fn main() void {
    var inbuf: [65536]u8 = undefined;
    while (true) {
        const rc = linux.read(0, &inbuf, inbuf.len);
        if (rc == 0 or @as(isize, @bitCast(rc)) < 0) break;
        for (inbuf[0..rc]) |c| {
            process(c);
        }
    }
    if (pending) finishLine();
    flush();
}
```