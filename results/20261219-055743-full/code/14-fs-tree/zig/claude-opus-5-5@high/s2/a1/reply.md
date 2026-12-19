The program keeps the whole tree in fixed-size static arrays and does all I/O through raw Linux `read`/`write` syscalls, so it relies on very little of the standard library API.

**Storing entries**
- Each entry stores its parent, an intrusive doubly linked list of siblings, a flag for file or directory, and an inline name of up to 32 bytes.
- Freed slots go on a free list and are reused, so creating and removing many entries over time never runs out of slots.
- Child lookup by (parent, name) goes through one global hash table with chaining.

**Sizes and `du`**
- Each directory caches the total size of the files below it.
- Every change to a file size, every removal, every move and every copy adds the size difference to all ancestors, which is at most 100 steps.
- So `du` just prints the cached number.

**Copying and removing subtrees**
- `cp -r` first builds the copy detached from the tree. Every copied node keeps the cached size of its original, so the totals are already correct. The copy is then attached once and its size is added up the ancestor chain once.
- `rm -r` detaches the top entry, subtracts its size once, and then frees every node below it, taking each one out of the hash table.

**Output order**
- `ls` and `find` sort children by byte order on the fly, using a shared scratch stack and a heapsort.
- The sorting work is therefore proportional to the number of lines printed.

```zig
const std = @import("std");
const linux = std.os.linux;

const NONE: u32 = 0xFFFFFFFF;
const MAXN: usize = 1 << 16;
const HB: u32 = 1 << 17;

var gPar: [MAXN]u32 = undefined;
var gFch: [MAXN]u32 = undefined;
var gNxs: [MAXN]u32 = undefined;
var gPrs: [MAXN]u32 = undefined;
var gHnx: [MAXN]u32 = undefined;
var gDir: [MAXN]bool = undefined;
var gSz: [MAXN]u64 = undefined;
var gNm: [MAXN][32]u8 = undefined;
var gNl: [MAXN]u8 = undefined;
var buckets: [HB]u32 = undefined;
var freeHead: u32 = NONE;
var nextFresh: u32 = 1;
var cwd: u32 = 0;

const NOENT = "no such file or directory";
const NOTDIR = "not a directory";

fn sysWrite(b: []const u8) void {
    var off: usize = 0;
    while (off < b.len) {
        const rc = linux.write(1, b.ptr + off, b.len - off);
        const s: isize = @bitCast(rc);
        if (s < 0) {
            if (s == -4) continue;
            return;
        }
        off += rc;
    }
}
fn sysRead(b: []u8) usize {
    while (true) {
        const rc = linux.read(0, b.ptr, b.len);
        const s: isize = @bitCast(rc);
        if (s < 0) {
            if (s == -4) continue;
            return 0;
        }
        return rc;
    }
}

var obuf: [1 << 16]u8 = undefined;
var olen: usize = 0;
fn out(s: []const u8) void {
    if (olen + s.len > obuf.len) {
        sysWrite(obuf[0..olen]);
        olen = 0;
    }
    if (s.len > obuf.len) {
        sysWrite(s);
        return;
    }
    @memcpy(obuf[olen..][0..s.len], s);
    olen += s.len;
}
fn outNum(v: u64) void {
    var b: [24]u8 = undefined;
    var i: usize = 24;
    var x = v;
    if (x == 0) {
        out("0");
        return;
    }
    while (x > 0) {
        i -= 1;
        b[i] = @intCast('0' + x % 10);
        x /= 10;
    }
    out(b[i..]);
}

var ibuf: [1 << 20]u8 = undefined;
var istart: usize = 0;
var iend: usize = 0;
var ieof = false;
fn nextLine() ?[]const u8 {
    while (true) {
        var k = istart;
        while (k < iend and ibuf[k] != '\n') k += 1;
        if (k < iend) {
            const line = ibuf[istart..k];
            istart = k + 1;
            return line;
        }
        if (ieof) {
            if (istart < iend) {
                const line = ibuf[istart..iend];
                istart = iend;
                return line;
            }
            return null;
        }
        const rem = iend - istart;
        var j: usize = 0;
        while (j < rem) : (j += 1) ibuf[j] = ibuf[istart + j];
        istart = 0;
        iend = rem;
        const n = sysRead(ibuf[iend..]);
        if (n == 0) ieof = true;
        iend += n;
    }
}

fn eql(a: []const u8, b: []const u8) bool {
    if (a.len != b.len) return false;
    for (a, 0..) |ch, i| {
        if (ch != b[i]) return false;
    }
    return true;
}

fn nameOf(i: u32) []const u8 {
    return gNm[i][0..gNl[i]];
}

fn hashOf(p: u32, s: []const u8) u32 {
    var h: u32 = 2166136261 ^ (p *% 0x9E3779B1);
    for (s) |ch| {
        h ^= ch;
        h *%= 16777619;
    }
    h ^= h >> 15;
    h *%= 0x85EBCA6B;
    h ^= h >> 13;
    return h & (HB - 1);
}

fn newNode(dir: bool, name: []const u8) u32 {
    var n: u32 = undefined;
    if (freeHead != NONE) {
        n = freeHead;
        freeHead = gNxs[n];
    } else {
        n = nextFresh;
        nextFresh += 1;
    }
    gDir[n] = dir;
    gSz[n] = 0;
    gFch[n] = NONE;
    gNxs[n] = NONE;
    gPrs[n] = NONE;
    gPar[n] = NONE;
    @memcpy(gNm[n][0..name.len], name);
    gNl[n] = @intCast(name.len);
    return n;
}

fn link(n: u32, p: u32) void {
    gPar[n] = p;
    gPrs[n] = NONE;
    gNxs[n] = gFch[p];
    if (gFch[p] != NONE) gPrs[gFch[p]] = n;
    gFch[p] = n;
    const h = hashOf(p, nameOf(n));
    gHnx[n] = buckets[h];
    buckets[h] = n;
}

fn hashRemove(n: u32) void {
    const h = hashOf(gPar[n], nameOf(n));
    var prev: u32 = NONE;
    var x = buckets[h];
    while (x != n) {
        prev = x;
        x = gHnx[x];
    }
    if (prev == NONE) {
        buckets[h] = gHnx[n];
    } else {
        gHnx[prev] = gHnx[n];
    }
}

fn unlink(n: u32) void {
    const p = gPar[n];
    if (gPrs[n] != NONE) {
        gNxs[gPrs[n]] = gNxs[n];
    } else {
        gFch[p] = gNxs[n];
    }
    if (gNxs[n] != NONE) gPrs[gNxs[n]] = gPrs[n];
    hashRemove(n);
}

fn lookup(p: u32, s: []const u8) u32 {
    var x = buckets[hashOf(p, s)];
    while (x != NONE) : (x = gHnx[x]) {
        if (gPar[x] == p and eql(nameOf(x), s)) return x;
    }
    return NONE;
}

fn propagate(p: u32, d: u64) void {
    var x = p;
    while (true) {
        gSz[x] +%= d;
        if (x == 0) break;
        x = gPar[x];
    }
}

fn freeAll(n: u32) void {
    var c = gFch[n];
    while (c != NONE) {
        const nx = gNxs[c];
        hashRemove(c);
        freeAll(c);
        c = nx;
    }
    gNxs[n] = freeHead;
    freeHead = n;
}

fn removeNode(n: u32) void {
    const p = gPar[n];
    unlink(n);
    propagate(p, @as(u64, 0) -% gSz[n]);
    freeAll(n);
}

fn copyTree(src: u32, name: []const u8) u32 {
    const n = newNode(gDir[src], name);
    gSz[n] = gSz[src];
    var c = gFch[src];
    while (c != NONE) : (c = gNxs[c]) {
        const cc = copyTree(c, nameOf(c));
        link(cc, n);
    }
    return n;
}

var comps: [4200][]const u8 = undefined;
var ncomps: usize = 0;
fn splitPath(p: []const u8) void {
    ncomps = 0;
    var i: usize = 0;
    while (i < p.len) {
        while (i < p.len and p[i] == '/') i += 1;
        if (i >= p.len) break;
        const s = i;
        while (i < p.len and p[i] != '/') i += 1;
        comps[ncomps] = p[s..i];
        ncomps += 1;
    }
}

fn isName(s: []const u8) bool {
    if (s.len < 1 or s.len > 32) return false;
    if (s[0] == '-') return false;
    if (eql(s, ".") or eql(s, "..")) return false;
    for (s) |ch| {
        const ok = (ch >= 'A' and ch <= 'Z') or (ch >= 'a' and ch <= 'z') or (ch >= '0' and ch <= '9') or ch == '.' or ch == '_' or ch == '-';
        if (!ok) return false;
    }
    return true;
}

fn validPath(p: []const u8) bool {
    splitPath(p);
    var i: usize = 0;
    while (i < ncomps) : (i += 1) {
        const c = comps[i];
        if (eql(c, ".") or eql(c, "..")) continue;
        if (!isName(c)) return false;
    }
    return true;
}

fn parseSize(s: []const u8) ?u64 {
    if (s.len < 1 or s.len > 10) return null;
    var v: u64 = 0;
    for (s) |ch| {
        if (ch < '0' or ch > '9') return null;
        v = v * 10 + @as(u64, ch - '0');
    }
    if (v > 1000000000) return null;
    return v;
}

const RK = enum { ok, new, err };
const Res = struct { k: RK, node: u32, name: []const u8, trailing: bool, msg: []const u8 };
fn rerr(m: []const u8) Res {
    return .{ .k = .err, .node = 0, .name = "", .trailing = false, .msg = m };
}

fn resolve(p: []const u8, allowNew: bool) Res {
    var cur: u32 = if (p[0] == '/') 0 else cwd;
    const trailing = p[p.len - 1] == '/';
    splitPath(p);
    var i: usize = 0;
    while (i < ncomps) : (i += 1) {
        const c = comps[i];
        if (!gDir[cur]) return rerr(NOTDIR);
        if (eql(c, ".")) continue;
        if (eql(c, "..")) {
            cur = gPar[cur];
            continue;
        }
        const ch = lookup(cur, c);
        if (ch != NONE) {
            cur = ch;
        } else {
            if (allowNew and i == ncomps - 1) {
                return .{ .k = .new, .node = cur, .name = c, .trailing = trailing, .msg = "" };
            }
            return rerr(NOENT);
        }
    }
    if (trailing and !gDir[cur]) return rerr(NOTDIR);
    return .{ .k = .ok, .node = cur, .name = "", .trailing = trailing, .msg = "" };
}

fn fail(cmd: []const u8, reason: []const u8) void {
    out("error: ");
    out(cmd);
    out(": ");
    out(reason);
    out("\n");
}

fn less(a: u32, b: u32) bool {
    const x = nameOf(a);
    const y = nameOf(b);
    const m = @min(x.len, y.len);
    for (0..m) |i| {
        if (x[i] != y[i]) return x[i] < y[i];
    }
    return x.len < y.len;
}
fn siftDown(a: []u32, start: usize, n: usize) void {
    var r = start;
    while (true) {
        var c = 2 * r + 1;
        if (c >= n) return;
        if (c + 1 < n and less(a[c], a[c + 1])) c += 1;
        if (less(a[r], a[c])) {
            const t = a[r];
            a[r] = a[c];
            a[c] = t;
            r = c;
        } else return;
    }
}
fn sortIdx(a: []u32) void {
    const n = a.len;
    if (n < 2) return;
    var i = n / 2;
    while (i > 0) {
        i -= 1;
        siftDown(a, i, n);
    }
    var e = n;
    while (e > 1) {
        e -= 1;
        const t = a[0];
        a[0] = a[e];
        a[e] = t;
        siftDown(a, 0, e);
    }
}

var sstack: [MAXN + 16]u32 = undefined;
var stop: usize = 0;
var pbuf: [8192]u8 = undefined;

fn absPath(n: u32) usize {
    var chain: [256]u32 = undefined;
    var k: usize = 0;
    var x = n;
    while (x != 0) {
        chain[k] = x;
        k += 1;
        x = gPar[x];
    }
    var len: usize = 0;
    while (k > 0) {
        k -= 1;
        const nmv = nameOf(chain[k]);
        pbuf[len] = '/';
        len += 1;
        @memcpy(pbuf[len..][0..nmv.len], nmv);
        len += nmv.len;
    }
    return len;
}

fn findRec(n: u32, len: usize) void {
    if (n == 0) {
        out("/\n");
    } else if (gDir[n]) {
        out(pbuf[0..len]);
        out("/\n");
    } else {
        out(pbuf[0..len]);
        out("\n");
    }
    if (!gDir[n]) return;
    const base = stop;
    var c = gFch[n];
    while (c != NONE) : (c = gNxs[c]) {
        sstack[stop] = c;
        stop += 1;
    }
    const end = stop;
    sortIdx(sstack[base..end]);
    var k = base;
    while (k < end) : (k += 1) {
        const ch = sstack[k];
        const nmv = nameOf(ch);
        pbuf[len] = '/';
        @memcpy(pbuf[len + 1 ..][0..nmv.len], nmv);
        findRec(ch, len + 1 + nmv.len);
    }
    stop = base;
}

fn doMvCp(cmd: []const u8, isCp: bool, opt: bool, a0: []const u8, a1: []const u8) void {
    const rs = resolve(a0, false);
    if (rs.k == .err) return fail(cmd, rs.msg);
    const src = rs.node;
    if (isCp and !opt and gDir[src]) return fail(cmd, "is a directory");
    const rd = resolve(a1, true);
    if (rd.k == .err) return fail(cmd, rd.msg);
    var t: u32 = undefined;
    var nbuf: [32]u8 = undefined;
    var nlen: usize = 0;
    if (rd.k == .new) {
        if (rd.trailing) return fail(cmd, NOENT);
        t = rd.node;
        @memcpy(nbuf[0..rd.name.len], rd.name);
        nlen = rd.name.len;
    } else if (gDir[rd.node]) {
        t = rd.node;
        const s = nameOf(src);
        @memcpy(nbuf[0..s.len], s);
        nlen = s.len;
    } else {
        t = gPar[rd.node];
        const s = nameOf(rd.node);
        @memcpy(nbuf[0..s.len], s);
        nlen = s.len;
    }
    if (gDir[src]) {
        var x = t;
        while (true) {
            if (x == src) return fail(cmd, "into own subtree");
            if (x == 0) break;
            x = gPar[x];
        }
    }
    const nn = nbuf[0..nlen];
    const e = lookup(t, nn);
    if (e != NONE) {
        if (e == src) return;
        if (gDir[e] or gDir[src]) return fail(cmd, "already exists");
        removeNode(e);
    }
    if (isCp) {
        const c = copyTree(src, nn);
        link(c, t);
        propagate(t, gSz[c]);
    } else {
        const p = gPar[src];
        unlink(src);
        propagate(p, @as(u64, 0) -% gSz[src]);
        @memcpy(gNm[src][0..nlen], nn);
        gNl[src] = @intCast(nlen);
        link(src, t);
        propagate(t, gSz[src]);
    }
}

const cmdNames = [_][]const u8{ "pwd", "cd", "mkdir", "touch", "rm", "mv", "cp", "ls", "du", "find" };

fn execute(t: []const []const u8) void {
    const cmd = t[0];
    var args = t[1..];
    var ci: usize = 99;
    for (cmdNames, 0..) |nmx, k| {
        if (eql(cmd, nmx)) ci = k;
    }
    if (ci == 99) return fail(cmd, "unknown command");
    var opt = false;
    if (args.len > 0) {
        if ((ci == 2 and eql(args[0], "-p")) or ((ci == 4 or ci == 6) and eql(args[0], "-r"))) {
            opt = true;
            args = args[1..];
        }
    }
    const okCount = switch (ci) {
        0 => args.len == 0,
        1, 2, 4 => args.len == 1,
        3, 5, 6 => args.len == 2,
        else => args.len <= 1,
    };
    if (!okCount) return fail(cmd, "usage");
    var size: u64 = 0;
    if (ci == 3) {
        if (!validPath(args[0])) return fail(cmd, "invalid path");
        if (parseSize(args[1])) |v| {
            size = v;
        } else return fail(cmd, "invalid size");
    } else {
        for (args) |a| {
            if (!validPath(a)) return fail(cmd, "invalid path");
        }
    }
    switch (ci) {
        0 => {
            const len = absPath(cwd);
            if (len == 0) out("/") else out(pbuf[0..len]);
            out("\n");
        },
        1 => {
            const r = resolve(args[0], false);
            if (r.k == .err) return fail(cmd, r.msg);
            if (!gDir[r.node]) return fail(cmd, NOTDIR);
            cwd = r.node;
        },
        2 => {
            if (opt) {
                const p = args[0];
                var cur: u32 = if (p[0] == '/') 0 else cwd;
                splitPath(p);
                var i: usize = 0;
                while (i < ncomps) : (i += 1) {
                    const c = comps[i];
                    if (eql(c, ".")) continue;
                    if (eql(c, "..")) {
                        cur = gPar[cur];
                        continue;
                    }
                    const ch = lookup(cur, c);
                    if (ch != NONE) {
                        if (!gDir[ch]) return fail(cmd, NOTDIR);
                        cur = ch;
                    } else {
                        const n = newNode(true, c);
                        link(n, cur);
                        cur = n;
                    }
                }
            } else {
                const r = resolve(args[0], true);
                if (r.k == .err) return fail(cmd, r.msg);
                if (r.k == .ok) return fail(cmd, "already exists");
                const n = newNode(true, r.name);
                link(n, r.node);
            }
        },
        3 => {
            const r = resolve(args[0], true);
            if (r.k == .err) return fail(cmd, r.msg);
            if (r.k == .new) {
                if (r.trailing) return fail(cmd, NOENT);
                const n = newNode(false, r.name);
                gSz[n] = size;
                link(n, r.node);
                propagate(r.node, size);
            } else {
                if (gDir[r.node]) return fail(cmd, "is a directory");
                const d = size -% gSz[r.node];
                gSz[r.node] = size;
                propagate(gPar[r.node], d);
            }
        },
        4 => {
            const r = resolve(args[0], false);
            if (r.k == .err) return fail(cmd, r.msg);
            const n = r.node;
            if (gDir[n]) {
                if (!opt) return fail(cmd, "is a directory");
                var x = cwd;
                while (true) {
                    if (x == n) return fail(cmd, "busy");
                    if (x == 0) break;
                    x = gPar[x];
                }
            }
            removeNode(n);
        },
        5 => doMvCp(cmd, false, opt, args[0], args[1]),
        6 => doMvCp(cmd, true, opt, args[0], args[1]),
        else => {
            const p: []const u8 = if (args.len == 1) args[0] else ".";
            const r = resolve(p, false);
            if (r.k == .err) return fail(cmd, r.msg);
            const n = r.node;
            if (ci == 7) {
                if (!gDir[n]) {
                    out(nameOf(n));
                    out(" ");
                    outNum(gSz[n]);
                    out("\n");
                } else {
                    const base = stop;
                    var c = gFch[n];
                    while (c != NONE) : (c = gNxs[c]) {
                        sstack[stop] = c;
                        stop += 1;
                    }
                    sortIdx(sstack[base..stop]);
                    var k = base;
                    while (k < stop) : (k += 1) {
                        const ch = sstack[k];
                        out(nameOf(ch));
                        if (gDir[ch]) {
                            out("/\n");
                        } else {
                            out(" ");
                            outNum(gSz[ch]);
                            out("\n");
                        }
                    }
                    stop = base;
                }
            } else if (ci == 8) {
                outNum(gSz[n]);
                out("\n");
            } else {
                const len = absPath(n);
                findRec(n, len);
            }
        },
    }
}

pub fn main() void {
    var b: usize = 0;
    while (b < HB) : (b += 1) buckets[b] = NONE;
    gPar[0] = 0;
    gDir[0] = true;
    gFch[0] = NONE;
    gNxs[0] = NONE;
    gPrs[0] = NONE;
    gNl[0] = 0;
    gSz[0] = 0;
    freeHead = NONE;
    nextFresh = 1;
    cwd = 0;
    var toks: [4100][]const u8 = undefined;
    while (nextLine()) |line| {
        var nt: usize = 0;
        var i: usize = 0;
        while (i < line.len) {
            while (i < line.len and (line[i] == ' ' or line[i] == '\t')) i += 1;
            if (i >= line.len) break;
            const s = i;
            while (i < line.len and line[i] != ' ' and line[i] != '\t') i += 1;
            toks[nt] = line[s..i];
            nt += 1;
        }
        if (nt == 0) continue;
        execute(toks[0..nt]);
    }
    if (olen > 0) sysWrite(obuf[0..olen]);
}
```