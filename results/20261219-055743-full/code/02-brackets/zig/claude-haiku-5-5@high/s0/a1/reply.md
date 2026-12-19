```zig
const std = @import("std");

pub fn main() !void {
    const allocator = std.heap.page_allocator;
    const stdin = std.fs.File.stdin();
    const stdout = std.fs.File.stdout();

    // Read all of stdin into a growing buffer.
    var cap: usize = 1 << 16;
    var buf = try allocator.alloc(u8, cap);
    var len: usize = 0;
    while (true) {
        if (len == cap) {
            buf = try allocator.realloc(buf, cap * 2);
            cap *= 2;
        }
        const n = try stdin.read(buf[len..]);
        if (n == 0) break;
        len += n;
    }
    const data = buf[0..len];

    // Output buffer: each output line is at most ~32 bytes; lines <= len+1.
    const out = try allocator.alloc(u8, (len + 1) * 40 + 64);
    var op: usize = 0;

    const stack_c = try allocator.alloc(u8, len + 1);
    const stack_col = try allocator.alloc(usize, len + 1);

    var pos: usize = 0;
    while (pos < len) {
        var e: usize = pos;
        while (e < len and data[e] != '\n') : (e += 1) {}
        const line = data[pos..e];
        pos = e + 1;

        var sp: usize = 0;
        var in_str = false;
        var str_col: usize = 0;
        var done = false;
        var j: usize = 0;
        while (j < line.len) {
            const c = line[j];
            const col = j + 1;
            if (in_str) {
                if (c == '\\') {
                    if (j + 1 >= line.len) break;
                    j += 2;
                    continue;
                }
                if (c == '"') in_str = false;
                j += 1;
                continue;
            }
            if (c == '"') {
                in_str = true;
                str_col = col;
            } else if (c == '(' or c == '[' or c == '{') {
                stack_c[sp] = c;
                stack_col[sp] = col;
                sp += 1;
            } else if (c == ')' or c == ']' or c == '}') {
                const want: u8 = if (c == ')') '(' else if (c == ']') '[' else '{';
                if (sp == 0 or stack_c[sp - 1] != want) {
                    const s = try std.fmt.bufPrint(out[op..], "ERR {d} unexpected {c}\n", .{ col, c });
                    op += s.len;
                    done = true;
                    break;
                }
                sp -= 1;
            }
            j += 1;
        }

        if (!done) {
            if (in_str) {
                const s = try std.fmt.bufPrint(out[op..], "ERR {d} unterminated string\n", .{str_col});
                op += s.len;
            } else if (sp > 0) {
                const s = try std.fmt.bufPrint(out[op..], "ERR {d} unclosed {c}\n", .{ stack_col[0], stack_c[0] });
                op += s.len;
            } else {
                const s = try std.fmt.bufPrint(out[op..], "OK\n", .{});
                op += s.len;
            }
        }
    }

    try stdout.writeAll(out[0..op]);
}
```