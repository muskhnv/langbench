This uses Kahn's algorithm with a min-heap, so each step takes the smallest task whose prerequisites are all done. The heap is hand-written to avoid depending on the `PriorityQueue` API. If fewer than `n` tasks get output, there is a cycle (self-loops included), and the program prints `CYCLE`. I have not compiled or run this.

```zig
const std = @import("std");

fn heapPush(heap: []usize, len: *usize, x: usize) void {
    var i = len.*;
    len.* += 1;
    heap[i] = x;
    while (i > 0) {
        const p = (i - 1) / 2;
        if (heap[p] > heap[i]) {
            const t = heap[p];
            heap[p] = heap[i];
            heap[i] = t;
            i = p;
        } else break;
    }
}

fn heapPop(heap: []usize, len: *usize) usize {
    const top = heap[0];
    len.* -= 1;
    if (len.* > 0) {
        heap[0] = heap[len.*];
        var i: usize = 0;
        while (true) {
            const l = 2 * i + 1;
            const r = 2 * i + 2;
            var smallest = i;
            if (l < len.* and heap[l] < heap[smallest]) smallest = l;
            if (r < len.* and heap[r] < heap[smallest]) smallest = r;
            if (smallest == i) break;
            const t = heap[smallest];
            heap[smallest] = heap[i];
            heap[i] = t;
            i = smallest;
        }
    }
    return top;
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.arena.allocator();

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(gpa, .unlimited);

    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    const out = &fw.interface;

    var it = std.mem.tokenizeAny(u8, input, " \r\n\t");
    const n = try std.fmt.parseInt(usize, it.next().?, 10);
    const m = try std.fmt.parseInt(usize, it.next().?, 10);

    const ea = try gpa.alloc(usize, m);
    const eb = try gpa.alloc(usize, m);
    const indeg = try gpa.alloc(usize, n + 2);
    @memset(indeg, 0);
    const cnt = try gpa.alloc(usize, n + 2);
    @memset(cnt, 0);

    for (0..m) |i| {
        const a = try std.fmt.parseInt(usize, it.next().?, 10);
        const b = try std.fmt.parseInt(usize, it.next().?, 10);
        ea[i] = a;
        eb[i] = b;
        cnt[a] += 1;
        indeg[b] += 1;
    }

    // CSR adjacency: start[v]..start[v+1]
    const start = try gpa.alloc(usize, n + 2);
    @memset(start, 0);
    start[1] = 0;
    for (1..n + 1) |v| {
        start[v + 1] = start[v] + cnt[v];
    }
    const pos = try gpa.alloc(usize, n + 2);
    @memcpy(pos, start);
    const adj = try gpa.alloc(usize, m);
    for (0..m) |i| {
        const a = ea[i];
        adj[pos[a]] = eb[i];
        pos[a] += 1;
    }

    const heap = try gpa.alloc(usize, n + 1);
    var hlen: usize = 0;
    for (1..n + 1) |v| {
        if (indeg[v] == 0) heapPush(heap, &hlen, v);
    }

    const result = try gpa.alloc(usize, n);
    var rlen: usize = 0;
    while (hlen > 0) {
        const u = heapPop(heap, &hlen);
        result[rlen] = u;
        rlen += 1;
        var e = start[u];
        while (e < start[u + 1]) : (e += 1) {
            const w = adj[e];
            indeg[w] -= 1;
            if (indeg[w] == 0) heapPush(heap, &hlen, w);
        }
    }

    if (rlen < n) {
        try out.writeAll("CYCLE\n");
    } else {
        for (0..n) |i| {
            if (i > 0) try out.writeByte(' ');
            try out.print("{d}", .{result[i]});
        }
        try out.writeByte('\n');
    }
    try out.flush();
}
```