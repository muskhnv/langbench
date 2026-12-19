```zig
const std = @import("std");

const NIL: u32 = std.math.maxInt(u32);

const Cache = struct {
    keys: []i64,
    vals: []i64,
    prev: []u32,
    next: []u32,
    head: u32 = NIL,
    tail: u32 = NIL,
    size: usize = 0,
    cap: usize,
    map: std.AutoHashMap(i64, u32),

    fn unlink(self: *Cache, idx: u32) void {
        const p = self.prev[idx];
        const n = self.next[idx];
        if (p != NIL) {
            self.next[p] = n;
        } else {
            self.head = n;
        }
        if (n != NIL) {
            self.prev[n] = p;
        } else {
            self.tail = p;
        }
    }

    fn pushFront(self: *Cache, idx: u32) void {
        self.prev[idx] = NIL;
        self.next[idx] = self.head;
        if (self.head != NIL) {
            self.prev[self.head] = idx;
        }
        self.head = idx;
        if (self.tail == NIL) {
            self.tail = idx;
        }
    }

    fn moveToFront(self: *Cache, idx: u32) void {
        if (self.head == idx) return;
        self.unlink(idx);
        self.pushFront(idx);
    }
};

pub fn main() !void {
    const gpa = std.heap.page_allocator;

    const stdin_file = std.fs.File.stdin();
    const data = try stdin_file.readToEndAlloc(gpa, 1 << 30);
    defer gpa.free(data);

    var it = std.mem.tokenizeAny(u8, data, " \t\r\n");

    const c_tok = it.next() orelse return;
    const q_tok = it.next() orelse return;
    const cap = try std.fmt.parseInt(usize, c_tok, 10);
    const q = try std.fmt.parseInt(usize, q_tok, 10);

    const keys = try gpa.alloc(i64, cap);
    defer gpa.free(keys);
    const vals = try gpa.alloc(i64, cap);
    defer gpa.free(vals);
    const prev = try gpa.alloc(u32, cap);
    defer gpa.free(prev);
    const next = try gpa.alloc(u32, cap);
    defer gpa.free(next);

    var cache = Cache{
        .keys = keys,
        .vals = vals,
        .prev = prev,
        .next = next,
        .cap = cap,
        .map = std.AutoHashMap(i64, u32).init(gpa),
    };
    defer cache.map.deinit();
    try cache.map.ensureTotalCapacity(@intCast(cap));

    var out: std.Io.Writer.Allocating = .init(gpa);
    defer out.deinit();
    const w = &out.writer;

    var op_i: usize = 0;
    while (op_i < q) : (op_i += 1) {
        const op = it.next() orelse break;
        if (op.len == 3 and (op[0] == 'P' or op[0] == 'p')) {
            // PUT
            const k_tok = it.next() orelse break;
            const v_tok = it.next() orelse break;
            const k = try std.fmt.parseInt(i64, k_tok, 10);
            const v = try std.fmt.parseInt(i64, v_tok, 10);
            if (cache.map.get(k)) |idx| {
                cache.vals[idx] = v;
                cache.moveToFront(idx);
            } else {
                var idx: u32 = undefined;
                if (cache.size == cache.cap) {
                    idx = cache.tail;
                    const old_key = cache.keys[idx];
                    try w.print("EVICT {d}\n", .{old_key});
                    _ = cache.map.remove(old_key);
                    cache.unlink(idx);
                } else {
                    idx = @intCast(cache.size);
                    cache.size += 1;
                }
                cache.keys[idx] = k;
                cache.vals[idx] = v;
                try cache.map.put(k, idx);
                cache.pushFront(idx);
            }
        } else {
            // GET
            const k_tok = it.next() orelse break;
            const k = try std.fmt.parseInt(i64, k_tok, 10);
            if (cache.map.get(k)) |idx| {
                try w.print("{d}\n", .{cache.vals[idx]});
                cache.moveToFront(idx);
            } else {
                try w.writeAll("NONE\n");
            }
        }
    }

    try w.writeAll("STATE");
    var cur = cache.head;
    while (cur != NIL) : (cur = cache.next[cur]) {
        try w.print(" {d}", .{cache.keys[cur]});
    }
    try w.writeAll("\n");

    const stdout_file = std.fs.File.stdout();
    try stdout_file.writeAll(out.written());
}
```