The program reads all of stdin into one buffer and unescapes quoted fields in place, which is safe because unescaping never writes past the read position. It then folds each column's values into count, emptiness, integer min/max/sum, and max byte length, and prints one line per column. I haven't compiled or run it.

```zig
const std = @import("std");
const linux = std.os.linux;

const Stat = struct {
    nonempty: u64 = 0,
    all_int: bool = true,
    min: i64 = std.math.maxInt(i64),
    max: i64 = std.math.minInt(i64),
    sum: i64 = 0,
    maxlen: usize = 0,
};

const Rec = struct { cnt: usize, next: usize };

fn parseRecord(data: []u8, start: usize, out: [][]u8) Rec {
    const n = data.len;
    var i = start;
    var cnt: usize = 0;
    while (true) {
        var val: []u8 = undefined;
        if (i < n and data[i] == '"') {
            i += 1;
            const fs = i;
            var o = fs;
            while (i < n) {
                if (data[i] == '"') {
                    if (i + 1 < n and data[i + 1] == '"') {
                        data[o] = '"';
                        o += 1;
                        i += 2;
                    } else {
                        i += 1;
                        break;
                    }
                } else {
                    data[o] = data[i];
                    o += 1;
                    i += 1;
                }
            }
            val = data[fs..o];
        } else {
            const fs = i;
            while (i < n and data[i] != ',' and data[i] != '\n') i += 1;
            val = data[fs..i];
        }
        if (cnt < out.len) out[cnt] = val;
        cnt += 1;
        if (i >= n) return .{ .cnt = cnt, .next = n };
        if (data[i] == ',') {
            i += 1;
            continue;
        }
        i += 1;
        return .{ .cnt = cnt, .next = i };
    }
}

fn isInt(v: []const u8) bool {
    var i: usize = 0;
    if (v.len > 0 and v[0] == '-') i = 1;
    if (i >= v.len) return false;
    while (i < v.len) : (i += 1) {
        if (v[i] < '0' or v[i] > '9') return false;
    }
    return true;
}

fn update(st: *Stat, v: []const u8) void {
    if (v.len == 0) return;
    st.nonempty += 1;
    if (v.len > st.maxlen) st.maxlen = v.len;
    if (!st.all_int) return;
    if (!isInt(v)) {
        st.all_int = false;
        return;
    }
    var neg = false;
    var i: usize = 0;
    if (v[0] == '-') {
        neg = true;
        i = 1;
    }
    var x: i64 = 0;
    while (i < v.len) : (i += 1) {
        x = x * 10 + @as(i64, v[i] - '0');
    }
    if (neg) x = -x;
    if (x < st.min) st.min = x;
    if (x > st.max) st.max = x;
    st.sum += x;
}

fn app(out: []u8, olen: *usize, s: []const u8) void {
    @memcpy(out[olen.* .. olen.* + s.len], s);
    olen.* += s.len;
}

fn appInt(out: []u8, olen: *usize, v: anytype) void {
    var tmp: [32]u8 = undefined;
    const s = std.fmt.bufPrint(&tmp, "{d}", .{v}) catch unreachable;
    app(out, olen, s);
}

pub fn main() !void {
    const gpa = std.heap.page_allocator;
    var cap: usize = 1 << 23;
    var buf = try gpa.alloc(u8, cap);
    var len: usize = 0;
    while (true) {
        if (len == cap) {
            const nc = cap * 2;
            const nb = try gpa.alloc(u8, nc);
            @memcpy(nb[0..len], buf[0..len]);
            gpa.free(buf);
            buf = nb;
            cap = nc;
        }
        const rc = linux.read(0, buf.ptr + len, cap - len);
        const s: isize = @bitCast(rc);
        if (s <= 0) break;
        len += @intCast(s);
    }
    const data = buf[0..len];
    if (len == 0) return;

    const fields = try gpa.alloc([]u8, len / 2 + 2);
    const h = parseRecord(data, 0, fields);
    const ncols = h.cnt;
    const hdr = try gpa.alloc([]u8, ncols);
    for (0..ncols) |c| hdr[c] = fields[c];

    const stats = try gpa.alloc(Stat, ncols);
    for (stats) |*st| st.* = Stat{};

    var pos = h.next;
    while (pos < len) {
        const r = parseRecord(data, pos, fields);
        pos = r.next;
        var c: usize = 0;
        while (c < ncols) : (c += 1) {
            const v: []const u8 = if (c < r.cnt) fields[c] else data[0..0];
            update(&stats[c], v);
        }
    }

    const out_cap = len + ncols * 192 + 64;
    const out = try gpa.alloc(u8, out_cap);
    var olen: usize = 0;
    for (0..ncols) |c| {
        const hn = hdr[c];
        const st = stats[c];
        app(out, &olen, hn);
        if (st.nonempty == 0) {
            app(out, &olen, ": empty\n");
        } else if (st.all_int) {
            app(out, &olen, ": int count=");
            appInt(out, &olen, st.nonempty);
            app(out, &olen, " min=");
            appInt(out, &olen, st.min);
            app(out, &olen, " max=");
            appInt(out, &olen, st.max);
            app(out, &olen, " sum=");
            appInt(out, &olen, st.sum);
            app(out, &olen, "\n");
        } else {
            app(out, &olen, ": text count=");
            appInt(out, &olen, st.nonempty);
            app(out, &olen, " maxlen=");
            appInt(out, &olen, st.maxlen);
            app(out, &olen, "\n");
        }
    }

    var off: usize = 0;
    while (off < olen) {
        const rc2 = linux.write(1, out.ptr + off, olen - off);
        const s2: isize = @bitCast(rc2);
        if (s2 <= 0) break;
        off += @intCast(s2);
    }
}
```