const std = @import("std");
const linux = std.os.linux;

const Ctx = struct {
    buf: []const u8,
    starts: []const u32,
    lens: []const u32,
    counts: []const u32,
};

fn word(ctx: Ctx, i: u32) []const u8 {
    return ctx.buf[ctx.starts[i] .. ctx.starts[i] + ctx.lens[i]];
}

fn less(ctx: Ctx, a: u32, b: u32) bool {
    const ca = ctx.counts[a];
    const cb = ctx.counts[b];
    if (ca != cb) return ca > cb;
    const wa = word(ctx, a);
    const wb = word(ctx, b);
    const n = if (wa.len < wb.len) wa.len else wb.len;
    var i: usize = 0;
    while (i < n) : (i += 1) {
        if (wa[i] != wb[i]) return wa[i] < wb[i];
    }
    return wa.len < wb.len;
}

fn isLetter(c: u8) bool {
    return (c >= 'a' and c <= 'z') or (c >= 'A' and c <= 'Z');
}

fn writeAll(data: []const u8) void {
    var off: usize = 0;
    while (off < data.len) {
        const r = linux.write(1, data.ptr + off, data.len - off);
        if (@as(isize, @bitCast(r)) <= 0) return;
        off += r;
    }
}

pub fn main() !void {
    const alloc = std.heap.page_allocator;
    var cap: usize = 1 << 16;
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
        if (@as(isize, @bitCast(r)) <= 0) break;
        len += r;
    }
    const data = buf[0..len];

    var p: usize = 0;
    while (p < len and (data[p] < '0' or data[p] > '9')) : (p += 1) {}
    var k: usize = 0;
    while (p < len and data[p] >= '0' and data[p] <= '9') : (p += 1) {
        k = k * 10 + (data[p] - '0');
    }
    while (p < len and data[p] != '\n') : (p += 1) {}
    if (p < len) p += 1;

    // hash table
    var tsize: usize = 16;
    while (tsize < len + 2) tsize *= 2;
    const table = try alloc.alloc(u32, tsize);
    @memset(table, 0);
    const maxw = len / 2 + 2;
    const starts = try alloc.alloc(u32, maxw);
    const lens = try alloc.alloc(u32, maxw);
    const counts = try alloc.alloc(u32, maxw);
    var nw: u32 = 0;
    const mask = tsize - 1;

    var i = p;
    while (i < len) {
        if (!isLetter(data[i])) {
            i += 1;
            continue;
        }
        const s = i;
        var h: u64 = 14695981039346656037;
        while (i < len and isLetter(data[i])) : (i += 1) {
            data[i] |= 0x20;
            h = (h ^ data[i]) *% 1099511628211;
        }
        const w = data[s..i];
        var slot: usize = @intCast(h & mask);
        while (true) {
            const e = table[slot];
            if (e == 0) {
                starts[nw] = @intCast(s);
                lens[nw] = @intCast(w.len);
                counts[nw] = 1;
                nw += 1;
                table[slot] = nw;
                break;
            }
            const idx = e - 1;
            if (lens[idx] == w.len and std.mem.eql(u8, data[starts[idx] .. starts[idx] + lens[idx]], w)) {
                counts[idx] += 1;
                break;
            }
            slot = (slot + 1) & mask;
        }
    }

    const order = try alloc.alloc(u32, nw);
    var j: u32 = 0;
    while (j < nw) : (j += 1) order[j] = j;
    const ctx = Ctx{ .buf = data, .starts = starts, .lens = lens, .counts = counts };
    std.mem.sort(u32, order, ctx, less);

    const outn = if (k < nw) k else nw;
    var out = try alloc.alloc(u8, outn * 64 + 64);
    var o: usize = 0;
    var q: usize = 0;
    while (q < outn) : (q += 1) {
        const idx = order[q];
        const w = word(ctx, idx);
        if (o + w.len + 16 > out.len) {
            writeAll(out[0..o]);
            o = 0;
            if (w.len + 16 > out.len) {
                alloc.free(out);
                out = try alloc.alloc(u8, w.len + 64);
            }
        }
        @memcpy(out[o .. o + w.len], w);
        o += w.len;
        out[o] = ' ';
        o += 1;
        var tmp: [12]u8 = undefined;
        var tl: usize = 0;
        var c = counts[idx];
        if (c == 0) {
            tmp[0] = '0';
            tl = 1;
        }
        while (c > 0) : (c /= 10) {
            tmp[tl] = @intCast('0' + c % 10);
            tl += 1;
        }
        while (tl > 0) {
            tl -= 1;
            out[o] = tmp[tl];
            o += 1;
        }
        out[o] = '\n';
        o += 1;
    }
    writeAll(out[0..o]);
}
