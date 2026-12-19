```zig
const std = @import("std");

fn nextTok(data: []const u8, pos: *usize) ?[]const u8 {
    var p = pos.*;
    while (p < data.len and (data[p] == ' ' or data[p] == '\n' or data[p] == '\r' or data[p] == '\t')) : (p += 1) {}
    if (p >= data.len) {
        pos.* = p;
        return null;
    }
    const start = p;
    while (p < data.len and !(data[p] == ' ' or data[p] == '\n' or data[p] == '\r' or data[p] == '\t')) : (p += 1) {}
    pos.* = p;
    return data[start..p];
}

pub fn main() !void {
    var gpa_state = std.heap.GeneralPurposeAllocator(.{}){};
    const gpa = gpa_state.allocator();

    // Read all of stdin
    const stdin = std.fs.File.stdin();
    var input = std.ArrayList(u8){};
    defer input.deinit(gpa);
    var rbuf: [65536]u8 = undefined;
    while (true) {
        const n = try stdin.read(&rbuf);
        if (n == 0) break;
        try input.appendSlice(gpa, rbuf[0..n]);
    }
    const data = input.items;
    var pos: usize = 0;

    const cap_tok = nextTok(data, &pos) orelse return;
    const cap = std.fmt.parseInt(usize, cap_tok, 10) catch 1;
    const q_tok = nextTok(data, &pos) orelse "0";
    const q = std.fmt.parseInt(usize, q_tok, 10) catch 0;

    const C: usize = if (cap == 0) 1 else cap;

    // Node arrays; index 0 is sentinel head of circular list
    const keys = try gpa.alloc(i64, C + 1);
    defer gpa.free(keys);
    const vals = try gpa.alloc(i64, C + 1);
    defer gpa.free(vals);
    const prev = try gpa.alloc(u32, C + 1);
    defer gpa.free(prev);
    const next = try gpa.alloc(u32, C + 1);
    defer gpa.free(next);

    prev[0] = 0;
    next[0] = 0;

    var map = std.AutoHashMap(i64, u32).init(gpa);
    defer map.deinit();

    var out = std.ArrayList(u8){};
    defer out.deinit(gpa);

    var size: usize = 0;
    var tmp: [64]u8 = undefined;

    var op_i: usize = 0;
    while (op_i < q) : (op_i += 1) {
        const op = nextTok(data, &pos) orelse break;
        if (op.len >= 3 and op[0] == 'P') {
            const k_tok = nextTok(data, &pos) orelse break;
            const v_tok = nextTok(data, &pos) orelse break;
            const k = std.fmt.parseInt(i64, k_tok, 10) catch 0;
            const v = std.fmt.parseInt(i64, v_tok, 10) catch 0;

            if (map.get(k)) |idx| {
                vals[idx] = v;
                // remove from list
                next[prev[idx]] = next[idx];
                prev[next[idx]] = prev[idx];
                // push front
                const first = next[0];
                next[idx] = first;
                prev[idx] = 0;
                prev[first] = @intCast(idx);
                next[0] = @intCast(idx);
            } else {
                var idx: usize = undefined;
                if (size == C) {
                    const t: usize = prev[0];
                    const ek = keys[t];
                    const line = try std.fmt.bufPrint(&tmp, "EVICT {d}\n", .{ek});
                    try out.appendSlice(gpa, line);
                    _ = map.remove(ek);
                    // remove t from list
                    next[prev[t]] = next[t];
                    prev[next[t]] = prev[t];
                    idx = t;
                } else {
                    size += 1;
                    idx = size;
                }
                keys[idx] = k;
                vals[idx] = v;
                try map.put(k, @intCast(idx));
                const first = next[0];
                next[idx] = first;
                prev[idx] = 0;
                prev[first] = @intCast(idx);
                next[0] = @intCast(idx);
            }
        } else {
            // GET
            const k_tok = nextTok(data, &pos) orelse break;
            const k = std.fmt.parseInt(i64, k_tok, 10) catch 0;
            if (map.get(k)) |idx| {
                const line = try std.fmt.bufPrint(&tmp, "{d}\n", .{vals[idx]});
                try out.appendSlice(gpa, line);
                next[prev[idx]] = next[idx];
                prev[next[idx]] = prev[idx];
                const first = next[0];
                next[idx] = first;
                prev[idx] = 0;
                prev[first] = @intCast(idx);
                next[0] = @intCast(idx);
            } else {
                try out.appendSlice(gpa, "NONE\n");
            }
        }
    }

    // STATE line
    try out.appendSlice(gpa, "STATE");
    var cur: usize = next[0];
    while (cur != 0) : (cur = next[cur]) {
        const line = try std.fmt.bufPrint(&tmp, " {d}", .{keys[cur]});
        try out.appendSlice(gpa, line);
    }
    try out.append(gpa, '\n');

    const stdout = std.fs.File.stdout();
    try stdout.writeAll(out.items);
}
```