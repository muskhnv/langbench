This uses Kahn's algorithm with a min-heap in place of a plain queue. Among all tasks whose dependencies are already placed, it always outputs the smallest number. Picking the smallest available task first is what makes the order lexicographically smallest.

1. **Graph storage.** Edges are stored in compressed adjacency form. The program counts out-degrees, builds prefix offsets, then fills the adjacency array. Repeated constraints simply raise the in-degree of `b` more than once. They are also removed more than once, so they stay consistent.
2. **Initial heap.** Every task with in-degree 0 goes into the min-heap.
3. **Main loop.** Pop the smallest task, append it to the order, and decrement the in-degree of each successor. Any successor whose in-degree reaches 0 is pushed onto the heap.
4. **Cycle detection.** If fewer than `n` tasks are output, some tasks never reached in-degree 0, so the answer is `CYCLE`. A self-loop `a a` falls into this case automatically, because task `a` can never lose its own incoming edge.

**Running time.** O((n + m) log n).

**I/O choices.** All input is read at once and the output is written in one buffer. I/O uses raw Linux `read`/`write` syscalls rather than the `std.io` API, which has changed across recent Zig versions.

```zig
const std = @import("std");
const linux = std.os.linux;

const MAXN: usize = 200005;

var inbuf: [8 << 20]u8 = undefined;
var outbuf: [4 << 20]u8 = undefined;
var ea: [MAXN]u32 = undefined;
var eb: [MAXN]u32 = undefined;
var head: [MAXN + 2]u32 = undefined;
var pos: [MAXN + 2]u32 = undefined;
var adj: [MAXN]u32 = undefined;
var indeg: [MAXN]u32 = undefined;
var heap: [MAXN]u32 = undefined;
var hsz: usize = 0;

var inlen: usize = 0;
var ip: usize = 0;

fn readNum() u32 {
    while (ip < inlen and (inbuf[ip] < '0' or inbuf[ip] > '9')) : (ip += 1) {}
    var v: u32 = 0;
    while (ip < inlen and inbuf[ip] >= '0' and inbuf[ip] <= '9') : (ip += 1) {
        v = v * 10 + @as(u32, inbuf[ip] - '0');
    }
    return v;
}

fn push(x: u32) void {
    var i = hsz;
    hsz += 1;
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
    const r = heap[0];
    hsz -= 1;
    heap[0] = heap[hsz];
    var i: usize = 0;
    while (true) {
        const l = 2 * i + 1;
        if (l >= hsz) break;
        var c = l;
        if (l + 1 < hsz and heap[l + 1] < heap[l]) c = l + 1;
        if (heap[i] <= heap[c]) break;
        const t = heap[c];
        heap[c] = heap[i];
        heap[i] = t;
        i = c;
    }
    return r;
}

fn writeAll(data: []const u8) void {
    var off: usize = 0;
    while (off < data.len) {
        const r = linux.write(1, data.ptr + off, data.len - off);
        if (r == 0 or r > (1 << 40)) break;
        off += r;
    }
}

pub fn main() void {
    while (inlen < inbuf.len) {
        const r = linux.read(0, @as([*]u8, &inbuf) + inlen, inbuf.len - inlen);
        if (r == 0 or r > (1 << 40)) break;
        inlen += r;
    }
    const n: usize = readNum();
    const m: usize = readNum();
    var i: usize = 0;
    while (i <= n + 1) : (i += 1) {
        head[i] = 0;
        indeg[i] = 0;
    }
    i = 0;
    while (i < m) : (i += 1) {
        const a = readNum();
        const b = readNum();
        ea[i] = a;
        eb[i] = b;
        head[a + 1] += 1;
        indeg[b] += 1;
    }
    i = 1;
    while (i <= n + 1) : (i += 1) head[i] += head[i - 1];
    i = 0;
    while (i <= n + 1) : (i += 1) pos[i] = head[i];
    i = 0;
    while (i < m) : (i += 1) {
        adj[pos[ea[i]]] = eb[i];
        pos[ea[i]] += 1;
    }
    var v: usize = 1;
    while (v <= n) : (v += 1) {
        if (indeg[v] == 0) push(@intCast(v));
    }
    var op: usize = 0;
    var cnt: usize = 0;
    while (hsz > 0) {
        const u = pop();
        cnt += 1;
        if (cnt > 1) {
            outbuf[op] = ' ';
            op += 1;
        }
        var tmp: [12]u8 = undefined;
        var tl: usize = 0;
        var x = u;
        while (true) {
            tmp[tl] = @intCast('0' + x % 10);
            tl += 1;
            x /= 10;
            if (x == 0) break;
        }
        while (tl > 0) {
            tl -= 1;
            outbuf[op] = tmp[tl];
            op += 1;
        }
        var e = head[u];
        while (e < head[u + 1]) : (e += 1) {
            const w = adj[e];
            indeg[w] -= 1;
            if (indeg[w] == 0) push(w);
        }
    }
    if (cnt < n) {
        writeAll("CYCLE\n");
    } else {
        outbuf[op] = '\n';
        op += 1;
        writeAll(outbuf[0..op]);
    }
}
```