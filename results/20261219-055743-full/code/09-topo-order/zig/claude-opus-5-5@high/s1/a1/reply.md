The approach is Kahn's algorithm with a min-heap in place of the usual queue:

1. **Build the graph.** Store the edges in compressed adjacency form. Each `a b` adds an edge `a → b` and increments the in-degree of `b`.
2. **Seed the heap.** Every task with in-degree 0 is eligible to go next, so put them all in the min-heap.
3. **Pick greedily.** Repeatedly pop the smallest eligible task and append it to the order. Then decrement the in-degree of each of its successors, pushing any that reach 0.
4. **Why this is smallest.** At each step the order takes the smallest task that can legally go there. Any valid order that differs at the first such position would have a larger number there, so the result is lexicographically smallest.
5. **Cycle check.** If fewer than `n` tasks get output, some tasks never reached in-degree 0, so there is a cycle and the answer is `CYCLE`. A self-loop `a a` gives `a` an in-degree that can never drop to 0, so it is caught the same way.

Complexity is O((n + m) log n).

For I/O, the program reads stdin and writes stdout with raw Linux `read`/`write` calls on static buffers.

```zig
const std = @import("std");
const linux = std.os.linux;

var inbuf: [1 << 23]u8 = undefined;
var outbuf: [1 << 22]u8 = undefined;

const MAXN = 200005;
var ea: [MAXN]u32 = undefined;
var eb: [MAXN]u32 = undefined;
var start: [MAXN + 2]u32 = undefined;
var adj: [MAXN]u32 = undefined;
var indeg: [MAXN]u32 = undefined;
var heap: [MAXN]u32 = undefined;
var hsize: usize = 0;
var order: [MAXN]u32 = undefined;

var pos: usize = 0;
var inlen: usize = 0;

fn readInt() u32 {
    while (pos < inlen and (inbuf[pos] < '0' or inbuf[pos] > '9')) pos += 1;
    var v: u32 = 0;
    while (pos < inlen and inbuf[pos] >= '0' and inbuf[pos] <= '9') {
        v = v * 10 + (inbuf[pos] - '0');
        pos += 1;
    }
    return v;
}

fn push(x: u32) void {
    var i = hsize;
    hsize += 1;
    heap[i] = x;
    while (i > 0) {
        const p = (i - 1) / 2;
        if (heap[p] <= heap[i]) break;
        const t = heap[p];
        heap[p] = heap[i];
        heap[i] = t;
        i = p;
    }
}

fn pop() u32 {
    const top = heap[0];
    hsize -= 1;
    heap[0] = heap[hsize];
    var i: usize = 0;
    while (true) {
        const l = 2 * i + 1;
        const r = l + 1;
        var s = i;
        if (l < hsize and heap[l] < heap[s]) s = l;
        if (r < hsize and heap[r] < heap[s]) s = r;
        if (s == i) break;
        const t = heap[s];
        heap[s] = heap[i];
        heap[i] = t;
        i = s;
    }
    return top;
}

fn writeAll(data: []const u8) void {
    var off: usize = 0;
    while (off < data.len) {
        const r = linux.write(1, data[off..].ptr, data.len - off);
        if (@as(isize, @bitCast(r)) <= 0) return;
        off += r;
    }
}

pub fn main() void {
    while (inlen < inbuf.len) {
        const r = linux.read(0, inbuf[inlen..].ptr, inbuf.len - inlen);
        if (@as(isize, @bitCast(r)) <= 0) break;
        inlen += r;
    }
    const n: usize = readInt();
    const m: usize = readInt();
    var i: usize = 0;
    while (i <= n + 1) : (i += 1) {
        start[i] = 0;
        if (i < MAXN) indeg[i] = 0;
    }
    i = 0;
    while (i < m) : (i += 1) {
        const a = readInt();
        const b = readInt();
        ea[i] = a;
        eb[i] = b;
        start[a + 1] += 1;
        indeg[b] += 1;
    }
    i = 1;
    while (i <= n + 1) : (i += 1) start[i] += start[i - 1];
    // fill using a cursor copy
    var cur: [MAXN + 2]u32 = undefined;
    i = 0;
    while (i <= n + 1) : (i += 1) cur[i] = start[i];
    i = 0;
    while (i < m) : (i += 1) {
        const a = ea[i];
        adj[cur[a]] = eb[i];
        cur[a] += 1;
    }
    var v: u32 = 1;
    while (v <= n) : (v += 1) {
        if (indeg[v] == 0) push(v);
    }
    var cnt: usize = 0;
    while (hsize > 0) {
        const u = pop();
        order[cnt] = u;
        cnt += 1;
        var k = start[u];
        while (k < start[u + 1]) : (k += 1) {
            const w = adj[k];
            indeg[w] -= 1;
            if (indeg[w] == 0) push(w);
        }
    }
    if (cnt < n) {
        writeAll("CYCLE\n");
        return;
    }
    var o: usize = 0;
    i = 0;
    while (i < n) : (i += 1) {
        if (i > 0) {
            outbuf[o] = ' ';
            o += 1;
        }
        var x = order[i];
        var tmp: [12]u8 = undefined;
        var t: usize = 0;
        if (x == 0) {
            tmp[0] = '0';
            t = 1;
        }
        while (x > 0) {
            tmp[t] = @intCast('0' + x % 10);
            t += 1;
            x /= 10;
        }
        while (t > 0) {
            t -= 1;
            outbuf[o] = tmp[t];
            o += 1;
        }
    }
    outbuf[o] = '\n';
    o += 1;
    writeAll(outbuf[0..o]);
}
```