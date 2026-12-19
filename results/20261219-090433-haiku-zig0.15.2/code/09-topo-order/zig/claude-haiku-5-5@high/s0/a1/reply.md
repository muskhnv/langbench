This uses Kahn's algorithm with a min-heap. All tasks with no remaining prerequisites sit in the heap, and the smallest one is always taken next. If fewer than `n` tasks get output, there is a cycle. Edges are stored in CSR form for speed, and input is read in one shot.

```zig
const std = @import("std");

fn nextInt(buf: []const u8, pos: *usize) usize {
    var p = pos.*;
    while (p < buf.len and (buf[p] < '0' or buf[p] > '9')) : (p += 1) {}
    var v: usize = 0;
    while (p < buf.len and buf[p] >= '0' and buf[p] <= '9') : (p += 1) {
        v = v * 10 + (buf[p] - '0');
    }
    pos.* = p;
    return v;
}

pub fn main() !void {
    const allocator = std.heap.page_allocator;
    const input = try std.fs.File.stdin().readToEndAlloc(allocator, 1 << 27);
    defer allocator.free(input);

    var pos: usize = 0;
    const n = nextInt(input, &pos);
    const m = nextInt(input, &pos);

    const ea = try allocator.alloc(u32, m);
    defer allocator.free(ea);
    const eb = try allocator.alloc(u32, m);
    defer allocator.free(eb);

    const indeg = try allocator.alloc(u32, n + 1);
    defer allocator.free(indeg);
    @memset(indeg, 0);
    const start = try allocator.alloc(u32, n + 2);
    defer allocator.free(start);
    @memset(start, 0);

    var i: usize = 0;
    while (i < m) : (i += 1) {
        const a = nextInt(input, &pos);
        const b = nextInt(input, &pos);
        ea[i] = @intCast(a);
        eb[i] = @intCast(b);
        indeg[b] += 1;
        start[a + 1] += 1;
    }
    // prefix sums: start[v] = beginning index for node v
    var v: usize = 1;
    while (v <= n + 1) : (v += 1) {
        start[v] += start[v - 1];
    }
    const fill = try allocator.alloc(u32, n + 2);
    defer allocator.free(fill);
    @memcpy(fill, start);
    const adj = try allocator.alloc(u32, m);
    defer allocator.free(adj);
    i = 0;
    while (i < m) : (i += 1) {
        const a = ea[i];
        adj[fill[a]] = eb[i];
        fill[a] += 1;
    }

    // min-heap
    const heap = try allocator.alloc(u32, n + 1);
    defer allocator.free(heap);
    var hs: usize = 0;

    const push = struct {
        fn f(h: []u32, sz: *usize, x: u32) void {
            var idx = sz.*;
            h[idx] = x;
            sz.* += 1;
            while (idx > 0) {
                const par = (idx - 1) / 2;
                if (h[par] > h[idx]) {
                    const t = h[par];
                    h[par] = h[idx];
                    h[idx] = t;
                    idx = par;
                } else break;
            }
        }
    }.f;

    const pop = struct {
        fn f(h: []u32, sz: *usize) u32 {
            const top = h[0];
            sz.* -= 1;
            h[0] = h[sz.*];
            var idx: usize = 0;
            const len = sz.*;
            while (true) {
                const l = 2 * idx + 1;
                const r = l + 1;
                var smallest = idx;
                if (l < len and h[l] < h[smallest]) smallest = l;
                if (r < len and h[r] < h[smallest]) smallest = r;
                if (smallest == idx) break;
                const t = h[smallest];
                h[smallest] = h[idx];
                h[idx] = t;
                idx = smallest;
            }
            return top;
        }
    }.f;

    var node: usize = 1;
    while (node <= n) : (node += 1) {
        if (indeg[node] == 0) push(heap, &hs, @intCast(node));
    }

    const out = try allocator.alloc(u8, n * 8 + 16);
    defer allocator.free(out);
    var op: usize = 0;
    var count: usize = 0;

    while (hs > 0) {
        const x = pop(heap, &hs);
        count += 1;
        // write number
        var tmp: [12]u8 = undefined;
        var tl: usize = 0;
        var val: u32 = x;
        if (val == 0) {
            tmp[0] = '0';
            tl = 1;
        } else {
            while (val > 0) : (val /= 10) {
                tmp[tl] = @intCast('0' + val % 10);
                tl += 1;
            }
        }
        while (tl > 0) {
            tl -= 1;
            out[op] = tmp[tl];
            op += 1;
        }
        if (count < n) {
            out[op] = ' ';
        } else {
            out[op] = '\n';
        }
        op += 1;

        var e: usize = start[x];
        while (e < start[x + 1]) : (e += 1) {
            const y = adj[e];
            indeg[y] -= 1;
            if (indeg[y] == 0) push(heap, &hs, y);
        }
    }

    if (count < n) {
        try std.fs.File.stdout().writeAll("CYCLE\n");
    } else {
        try std.fs.File.stdout().writeAll(out[0..op]);
    }
}
```