This uses Kahn's algorithm with a min-heap in place of the usual queue.

- **Method:** at each step, output the smallest task whose dependencies have all been placed. Then decrease the in-degree of each task that depends on it.
- **Why it is lexicographically smallest:** any task with in-degree 0 may legally come next. Taking the smallest one at each position therefore gives the smallest order.
- **Cycle detection:** if fewer than `n` tasks get placed, some tasks were never freed, so the answer is `CYCLE`. A self-loop `a a` gives task `a` an in-degree that never reaches 0, so it is detected the same way.
- **Graph storage:** edges are stored compactly as offset and target arrays.
- **I/O:** it uses raw Linux `read` and `write` syscalls. This assumes a Linux target. I chose raw syscalls because I wasn't sure the standard-library I/O API is the same in Zig 0.17.1, while these syscall wrappers have been stable for a long time.

```zig
const std = @import("std");
const linux = std.os.linux;

fn readAll(alloc: std.mem.Allocator) ![]u8 {
    var cap: usize = 1 << 22;
    var buf = try alloc.alloc(u8, cap);
    var len: usize = 0;
    while (true) {
        if (len == cap) {
            const nb = try alloc.alloc(u8, cap * 2);
            @memcpy(nb[0..len], buf[0..len]);
            alloc.free(buf);
            buf = nb;
            cap *= 2;
        }
        const r = linux.read(0, buf.ptr + len, cap - len);
        const s: isize = @bitCast(r);
        if (s <= 0) break;
        len += r;
    }
    return buf[0..len];
}

var pos: usize = 0;
fn nextInt(data: []const u8) u32 {
    while (pos < data.len and (data[pos] < '0' or data[pos] > '9')) pos += 1;
    var v: u32 = 0;
    while (pos < data.len and data[pos] >= '0' and data[pos] <= '9') {
        v = v * 10 + (data[pos] - '0');
        pos += 1;
    }
    return v;
}

fn writeAll(b: []const u8) void {
    var off: usize = 0;
    while (off < b.len) {
        const r = linux.write(1, b.ptr + off, b.len - off);
        const s: isize = @bitCast(r);
        if (s <= 0) return;
        off += r;
    }
}

pub fn main() !void {
    const alloc = std.heap.page_allocator;
    const data = try readAll(alloc);
    const n = nextInt(data);
    const m = nextInt(data);
    const ea = try alloc.alloc(u32, m);
    const eb = try alloc.alloc(u32, m);
    const start = try alloc.alloc(u32, n + 2);
    @memset(start, 0);
    const indeg = try alloc.alloc(u32, n + 1);
    @memset(indeg, 0);
    var i: usize = 0;
    while (i < m) : (i += 1) {
        ea[i] = nextInt(data);
        eb[i] = nextInt(data);
        start[ea[i] + 1] += 1;
        indeg[eb[i]] += 1;
    }
    i = 1;
    while (i <= n + 1) : (i += 1) start[i] += start[i - 1];
    const fill = try alloc.alloc(u32, n + 1);
    @memcpy(fill, start[0 .. n + 1]);
    const adj = try alloc.alloc(u32, m);
    i = 0;
    while (i < m) : (i += 1) {
        adj[fill[ea[i]]] = eb[i];
        fill[ea[i]] += 1;
    }
    // min-heap
    const heap = try alloc.alloc(u32, n + 1);
    var hs: usize = 0;
    const order = try alloc.alloc(u32, n);
    var cnt: usize = 0;
    var v: u32 = 1;
    while (v <= n) : (v += 1) {
        if (indeg[v] == 0) {
            heap[hs] = v; // increasing insertion keeps heap property
            hs += 1;
        }
    }
    while (hs > 0) {
        const top = heap[0];
        hs -= 1;
        // sift down last element from root
        if (hs > 0) {
            const x = heap[hs];
            var p: usize = 0;
            while (true) {
                var c = 2 * p + 1;
                if (c >= hs) break;
                if (c + 1 < hs and heap[c + 1] < heap[c]) c += 1;
                if (heap[c] >= x) break;
                heap[p] = heap[c];
                p = c;
            }
            heap[p] = x;
        }
        order[cnt] = top;
        cnt += 1;
        var e = start[top];
        while (e < start[top + 1]) : (e += 1) {
            const w = adj[e];
            indeg[w] -= 1;
            if (indeg[w] == 0) {
                var p = hs;
                hs += 1;
                while (p > 0) {
                    const par = (p - 1) / 2;
                    if (heap[par] <= w) break;
                    heap[p] = heap[par];
                    p = par;
                }
                heap[p] = w;
            }
        }
    }
    if (cnt < n) {
        writeAll("CYCLE\n");
        return;
    }
    const out = try alloc.alloc(u8, n * 8 + 16);
    var o: usize = 0;
    i = 0;
    while (i < n) : (i += 1) {
        if (i > 0) {
            out[o] = ' ';
            o += 1;
        }
        var tmp: [12]u8 = undefined;
        var t: usize = 0;
        var x = order[i];
        while (true) {
            tmp[t] = @intCast('0' + x % 10);
            t += 1;
            x /= 10;
            if (x == 0) break;
        }
        while (t > 0) {
            t -= 1;
            out[o] = tmp[t];
            o += 1;
        }
    }
    out[o] = '\n';
    o += 1;
    writeAll(out[0..o]);
}
```