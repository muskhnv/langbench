Below is a complete `main.zig`. It reads stdin and writes stdout through raw Linux system calls (`std.os.linux.read` and `write`), so it depends very little on the standard library.

- **Directory lookup:** each directory finds a child by name through one global hash table keyed by (parent, name).
- **Children:** each directory keeps its children in a linked list. `ls` and `find` sort them by name before printing.
- **Sizes for `du`:** every entry stores the total size of its subtree. Each change updates the totals of its ancestors, which costs at most about 100 steps.
- **Entry slots:** nodes live in fixed arrays. Removed entries go back on a free list and are reused.

```zig
const std = @import("std");
const linux = std.os.linux;

const NIL: u32 = 0xFFFFFFFF;
const CAP = 65536;
const HS = 1 << 17;
const HM: u32 = HS - 1;

var par: [CAP]u32 = undefined;
var first: [CAP]u32 = undefined;
var nxt: [CAP]u32 = undefined;
var prv: [CAP]u32 = undefined;
var isdir: [CAP]bool = undefined;
var fsize: [CAP]u64 = undefined;
var total: [CAP]u64 = undefined;
var names: [CAP][32]u8 = undefined;
var nlen: [CAP]u8 = undefined;
var hv: [CAP]u32 = undefined;
var slots: [HS]u32 = undefined;
var freelist: [CAP]u32 = undefined;
var nfree: usize = 0;
var cwd: u32 = 0;

var stk: [CAP]u32 = undefined;
var tmp: [CAP]u32 = undefined;
var sp: usize = 0;
var pbuf: [8192]u8 = undefined;
var comps: [4096][]const u8 = undefined;
var toks: [4096][]const u8 = undefined;

const NOTDIR = "not a directory";
const NOENT = "no such file or directory";
const EXISTS = "already exists";
const ISDIR = "is a directory";
const BUSY = "busy";
const OWN = "into own subtree";

// ---------- output ----------
var obuf: [1 << 20]u8 = undefined;
var opos: usize = 0;

fn flush() void {
    var off: usize = 0;
    while (off < opos) {
        const rc = linux.write(1, obuf[off..].ptr, opos - off);
        if (rc == 0 or rc > opos - off) break;
        off += rc;
    }
    opos = 0;
}

fn out(s: []const u8) void {
    if (opos + s.len > obuf.len) flush();
    @memcpy(obuf[opos .. opos + s.len], s);
    opos += s.len;
}

fn outc(c: u8) void {
    if (opos + 1 > obuf.len) flush();
    obuf[opos] = c;
    opos += 1;
}

fn outNum(v: u64) void {
    var b: [24]u8 = undefined;
    var i: usize = b.len;
    var x = v;
    if (x == 0) {
        outc('0');
        return;
    }
    while (x > 0) {
        i -= 1;
        b[i] = @intCast('0' + (x % 10));
        x /= 10;
    }
    out(b[i..]);
}

fn perr(cmd: []const u8, reason: []const u8) void {
    out("error: ");
    out(cmd);
    out(": ");
    out(reason);
    outc('\n');
}

fn eq(a: []const u8, b: []const u8) bool {
    return std.mem.eql(u8, a, b);
}

// ---------- nodes ----------
fn nameOf(n: u32) []const u8 {
    return names[n][0..nlen[n]];
}

fn hashOf(p: u32, name: []const u8) u32 {
    var h: u32 = 2166136261;
    for (name) |b| {
        h = (h ^ @as(u32, b)) *% 16777619;
    }
    h ^= p *% 0x9E3779B1;
    h ^= h >> 16;
    h *%= 0x85EBCA6B;
    h ^= h >> 13;
    return h;
}

fn lookup(p: u32, name: []const u8) u32 {
    var i = hashOf(p, name) & HM;
    while (true) {
        const s = slots[i];
        if (s == NIL) return NIL;
        if (par[s] == p and eq(nameOf(s), name)) return s;
        i = (i + 1) & HM;
    }
}

fn hinsert(n: u32) void {
    hv[n] = hashOf(par[n], nameOf(n));
    var i = hv[n] & HM;
    while (slots[i] != NIL) i = (i + 1) & HM;
    slots[i] = n;
}

fn hremove(n: u32) void {
    var i = hv[n] & HM;
    while (slots[i] != n) i = (i + 1) & HM;
    var j = i;
    while (true) {
        j = (j + 1) & HM;
        const s = slots[j];
        if (s == NIL) break;
        const k = hv[s] & HM;
        const inRange = if (i <= j) (k > i and k <= j) else (k > i or k <= j);
        if (!inRange) {
            slots[i] = s;
            i = j;
        }
    }
    slots[i] = NIL;
}

fn link(n: u32, p: u32) void {
    nxt[n] = first[p];
    prv[n] = NIL;
    if (first[p] != NIL) prv[first[p]] = n;
    first[p] = n;
}

fn unlink(n: u32) void {
    const p = par[n];
    if (prv[n] != NIL) nxt[prv[n]] = nxt[n] else first[p] = nxt[n];
    if (nxt[n] != NIL) prv[nxt[n]] = prv[n];
}

fn newNode(p: u32, name: []const u8, dir: bool, size: u64) u32 {
    nfree -= 1;
    const n = freelist[nfree];
    par[n] = p;
    first[n] = NIL;
    isdir[n] = dir;
    fsize[n] = size;
    total[n] = if (dir) 0 else size;
    @memcpy(names[n][0..name.len], name);
    nlen[n] = @intCast(name.len);
    link(n, p);
    hinsert(n);
    return n;
}

fn addUp(n: u32, d: u64) void {
    var c = n;
    while (true) {
        total[c] += d;
        if (c == 0) break;
        c = par[c];
    }
}

fn subUp(n: u32, d: u64) void {
    var c = n;
    while (true) {
        total[c] -= d;
        if (c == 0) break;
        c = par[c];
    }
}

fn freeRec(n: u32) void {
    if (isdir[n]) {
        var c = first[n];
        while (c != NIL) {
            const nx = nxt[c];
            freeRec(c);
            c = nx;
        }
    }
    hremove(n);
    freelist[nfree] = n;
    nfree += 1;
}

fn removeNode(n: u32) void {
    const p = par[n];
    subUp(p, total[n]);
    unlink(n);
    freeRec(n);
}

fn copyRec(src: u32, p: u32, name: []const u8) u32 {
    const n = newNode(p, name, isdir[src], fsize[src]);
    total[n] = total[src];
    if (isdir[src]) {
        var c = first[src];
        while (c != NIL) {
            _ = copyRec(c, n, nameOf(c));
            c = nxt[c];
        }
    }
    return n;
}

// ---------- sorting ----------
fn lessN(a: u32, b: u32) bool {
    const x = nameOf(a);
    const y = nameOf(b);
    const m = @min(x.len, y.len);
    for (0..m) |i| {
        if (x[i] != y[i]) return x[i] < y[i];
    }
    return x.len < y.len;
}

fn msort(a: []u32, t: []u32) void {
    if (a.len <= 16) {
        var i: usize = 1;
        while (i < a.len) : (i += 1) {
            const v = a[i];
            var j = i;
            while (j > 0 and lessN(v, a[j - 1])) {
                a[j] = a[j - 1];
                j -= 1;
            }
            a[j] = v;
        }
        return;
    }
    const m = a.len / 2;
    msort(a[0..m], t[0..m]);
    msort(a[m..], t[m..]);
    var i: usize = 0;
    var j: usize = m;
    var k: usize = 0;
    while (i < m and j < a.len) {
        if (lessN(a[j], a[i])) {
            t[k] = a[j];
            j += 1;
        } else {
            t[k] = a[i];
            i += 1;
        }
        k += 1;
    }
    while (i < m) {
        t[k] = a[i];
        i += 1;
        k += 1;
    }
    while (j < a.len) {
        t[k] = a[j];
        j += 1;
        k += 1;
    }
    @memcpy(a, t[0..a.len]);
}

// ---------- paths ----------
fn split(path: []const u8) usize {
    var n: usize = 0;
    var i: usize = 0;
    while (i < path.len) {
        while (i < path.len and path[i] == '/') i += 1;
        const s = i;
        while (i < path.len and path[i] != '/') i += 1;
        if (i > s) {
            comps[n] = path[s..i];
            n += 1;
        }
    }
    return n;
}

fn validName(c: []const u8) bool {
    if (c.len < 1 or c.len > 32) return false;
    if (c[0] == '-') return false;
    if (eq(c, ".") or eq(c, "..")) return false;
    for (c) |ch| {
        const ok = (ch >= 'A' and ch <= 'Z') or (ch >= 'a' and ch <= 'z') or (ch >= '0' and ch <= '9') or ch == '.' or ch == '_' or ch == '-';
        if (!ok) return false;
    }
    return true;
}

fn validPath(p: []const u8) bool {
    const n = split(p);
    for (comps[0..n]) |c| {
        if (eq(c, ".") or eq(c, "..")) continue;
        if (!validName(c)) return false;
    }
    return true;
}

fn validSize(s: []const u8) ?u64 {
    if (s.len < 1 or s.len > 10) return null;
    var v: u64 = 0;
    for (s) |ch| {
        if (ch < '0' or ch > '9') return null;
        v = v * 10 + (ch - '0');
    }
    if (v > 1000000000) return null;
    return v;
}

const Res = struct {
    kind: u8,
    node: u32,
    name: []const u8,
    trail: bool,
    err: []const u8,
};

fn resolve(path: []const u8) Res {
    var cur: u32 = if (path[0] == '/') 0 else cwd;
    const n = split(path);
    const trail = path[path.len - 1] == '/';
    var i: usize = 0;
    while (i < n) : (i += 1) {
        if (!isdir[cur]) return .{ .kind = 2, .node = 0, .name = "", .trail = trail, .err = NOTDIR };
        const c = comps[i];
        if (eq(c, ".")) continue;
        if (eq(c, "..")) {
            cur = par[cur];
            continue;
        }
        const ch = lookup(cur, c);
        if (ch == NIL) {
            if (i == n - 1) return .{ .kind = 1, .node = cur, .name = c, .trail = trail, .err = "" };
            return .{ .kind = 2, .node = 0, .name = "", .trail = trail, .err = NOENT };
        }
        cur = ch;
    }
    if (trail and !isdir[cur]) return .{ .kind = 2, .node = 0, .name = "", .trail = trail, .err = NOTDIR };
    return .{ .kind = 0, .node = cur, .name = "", .trail = trail, .err = "" };
}

fn rExisting(path: []const u8) Res {
    var r = resolve(path);
    if (r.kind == 1) {
        r.kind = 2;
        r.err = NOENT;
    }
    return r;
}

fn writeAbs(n: u32) void {
    var anc: [256]u32 = undefined;
    var k: usize = 0;
    var c = n;
    while (c != 0) {
        anc[k] = c;
        k += 1;
        c = par[c];
    }
    if (k == 0) {
        out("/");
        return;
    }
    while (k > 0) {
        k -= 1;
        outc('/');
        out(nameOf(anc[k]));
    }
}

fn findRec(n: u32, plen: usize) void {
    if (n == 0) {
        out("/");
    } else {
        out(pbuf[0..plen]);
        if (isdir[n]) outc('/');
    }
    outc('\n');
    if (!isdir[n]) return;
    const base = sp;
    var c = first[n];
    while (c != NIL) {
        stk[sp] = c;
        sp += 1;
        c = nxt[c];
    }
    const k = sp - base;
    msort(stk[base..sp], tmp[0..k]);
    var j: usize = base;
    while (j < base + k) : (j += 1) {
        const ch = stk[j];
        pbuf[plen] = '/';
        const nm = nameOf(ch);
        @memcpy(pbuf[plen + 1 .. plen + 1 + nm.len], nm);
        findRec(ch, plen + 1 + nm.len);
    }
    sp = base;
}

const Cmd = enum { pwd, cd, mkdir, touch, rm, mv, cp, ls, du, find };

fn run(t: []const []const u8) void {
    const cmd = t[0];
    var args = t[1..];
    var c: Cmd = undefined;
    if (eq(cmd, "pwd")) {
        c = .pwd;
    } else if (eq(cmd, "cd")) {
        c = .cd;
    } else if (eq(cmd, "mkdir")) {
        c = .mkdir;
    } else if (eq(cmd, "touch")) {
        c = .touch;
    } else if (eq(cmd, "rm")) {
        c = .rm;
    } else if (eq(cmd, "mv")) {
        c = .mv;
    } else if (eq(cmd, "cp")) {
        c = .cp;
    } else if (eq(cmd, "ls")) {
        c = .ls;
    } else if (eq(cmd, "du")) {
        c = .du;
    } else if (eq(cmd, "find")) {
        c = .find;
    } else {
        perr(cmd, "unknown command");
        return;
    }
    var opt = false;
    if (args.len >= 1) {
        if ((c == .mkdir and eq(args[0], "-p")) or ((c == .rm or c == .cp) and eq(args[0], "-r"))) {
            opt = true;
            args = args[1..];
        }
    }
    const okcount = switch (c) {
        .pwd => args.len == 0,
        .cd, .mkdir, .rm => args.len == 1,
        .touch, .mv, .cp => args.len == 2,
        .ls, .du, .find => args.len <= 1,
    };
    if (!okcount) {
        perr(cmd, "usage");
        return;
    }
    var sizeVal: u64 = 0;
    for (args, 0..) |a, i| {
        if (c == .touch and i == 1) {
            if (validSize(a)) |v| {
                sizeVal = v;
            } else {
                perr(cmd, "invalid size");
                return;
            }
        } else if (!validPath(a)) {
            perr(cmd, "invalid path");
            return;
        }
    }
    switch (c) {
        .pwd => {
            writeAbs(cwd);
            outc('\n');
        },
        .cd => {
            const r = rExisting(args[0]);
            if (r.kind == 2) return perr(cmd, r.err);
            if (!isdir[r.node]) return perr(cmd, NOTDIR);
            cwd = r.node;
        },
        .mkdir => {
            if (opt) {
                const path = args[0];
                var cur: u32 = if (path[0] == '/') 0 else cwd;
                const n = split(path);
                for (comps[0..n]) |comp| {
                    if (eq(comp, ".")) continue;
                    if (eq(comp, "..")) {
                        cur = par[cur];
                        continue;
                    }
                    var ch = lookup(cur, comp);
                    if (ch == NIL) {
                        ch = newNode(cur, comp, true, 0);
                    } else if (!isdir[ch]) {
                        return perr(cmd, NOTDIR);
                    }
                    cur = ch;
                }
            } else {
                const r = resolve(args[0]);
                if (r.kind == 2) return perr(cmd, r.err);
                if (r.kind == 0) return perr(cmd, EXISTS);
                _ = newNode(r.node, r.name, true, 0);
            }
        },
        .touch => {
            const r = resolve(args[0]);
            if (r.kind == 2) return perr(cmd, r.err);
            if (r.kind == 1) {
                if (r.trail) return perr(cmd, NOENT);
                _ = newNode(r.node, r.name, false, sizeVal);
                addUp(r.node, sizeVal);
            } else {
                const n = r.node;
                if (isdir[n]) return perr(cmd, ISDIR);
                subUp(n, fsize[n]);
                addUp(n, sizeVal);
                fsize[n] = sizeVal;
            }
        },
        .rm => {
            const r = rExisting(args[0]);
            if (r.kind == 2) return perr(cmd, r.err);
            const n = r.node;
            if (isdir[n]) {
                if (!opt) return perr(cmd, ISDIR);
                var x = cwd;
                while (true) {
                    if (x == n) return perr(cmd, BUSY);
                    if (x == 0) break;
                    x = par[x];
                }
            }
            removeNode(n);
        },
        .mv, .cp => {
            const sr = rExisting(args[0]);
            if (sr.kind == 2) return perr(cmd, sr.err);
            const s = sr.node;
            if (c == .cp and !opt and isdir[s]) return perr(cmd, ISDIR);
            const dr = resolve(args[1]);
            if (dr.kind == 2) return perr(cmd, dr.err);
            if (dr.kind == 1 and dr.trail) return perr(cmd, NOENT);
            var T: u32 = 0;
            var nm: []const u8 = "";
            if (dr.kind == 0) {
                const d = dr.node;
                if (isdir[d]) {
                    T = d;
                    nm = nameOf(s);
                } else {
                    T = par[d];
                    nm = nameOf(d);
                }
            } else {
                T = dr.node;
                nm = dr.name;
            }
            var nb: [32]u8 = undefined;
            const nl = nm.len;
            @memcpy(nb[0..nl], nm);
            if (isdir[s]) {
                var x = T;
                while (true) {
                    if (x == s) return perr(cmd, OWN);
                    if (x == 0) break;
                    x = par[x];
                }
            }
            const N = nb[0..nl];
            const e = lookup(T, N);
            if (e != NIL) {
                if (e == s) return;
                if (isdir[e] or isdir[s]) return perr(cmd, EXISTS);
                removeNode(e);
            }
            if (c == .mv) {
                const p = par[s];
                subUp(p, total[s]);
                unlink(s);
                hremove(s);
                @memcpy(names[s][0..nl], N);
                nlen[s] = @intCast(nl);
                par[s] = T;
                link(s, T);
                hinsert(s);
                addUp(T, total[s]);
            } else {
                _ = copyRec(s, T, N);
                addUp(T, total[s]);
            }
        },
        .ls, .du, .find => {
            const path: []const u8 = if (args.len == 1) args[0] else ".";
            const r = rExisting(path);
            if (r.kind == 2) return perr(cmd, r.err);
            const n = r.node;
            if (c == .du) {
                outNum(total[n]);
                outc('\n');
            } else if (c == .ls) {
                if (!isdir[n]) {
                    out(nameOf(n));
                    outc(' ');
                    outNum(fsize[n]);
                    outc('\n');
                    return;
                }
                var k: usize = 0;
                var x = first[n];
                while (x != NIL) {
                    stk[k] = x;
                    k += 1;
                    x = nxt[x];
                }
                msort(stk[0..k], tmp[0..k]);
                for (stk[0..k]) |y| {
                    out(nameOf(y));
                    if (isdir[y]) {
                        outc('/');
                    } else {
                        outc(' ');
                        outNum(fsize[y]);
                    }
                    outc('\n');
                }
            } else {
                // build absolute path into pbuf
                var anc: [256]u32 = undefined;
                var k: usize = 0;
                var x = n;
                while (x != 0) {
                    anc[k] = x;
                    k += 1;
                    x = par[x];
                }
                var plen: usize = 0;
                while (k > 0) {
                    k -= 1;
                    pbuf[plen] = '/';
                    const nmm = nameOf(anc[k]);
                    @memcpy(pbuf[plen + 1 .. plen + 1 + nmm.len], nmm);
                    plen += 1 + nmm.len;
                }
                sp = 0;
                findRec(n, plen);
            }
        },
    }
}

fn handleLine(line: []const u8) void {
    var n: usize = 0;
    var i: usize = 0;
    while (i < line.len) {
        while (i < line.len and (line[i] == ' ' or line[i] == '\t' or line[i] == '\r')) i += 1;
        const s = i;
        while (i < line.len and !(line[i] == ' ' or line[i] == '\t' or line[i] == '\r')) i += 1;
        if (i > s) {
            if (n < toks.len) {
                toks[n] = line[s..i];
                n += 1;
            }
        }
    }
    if (n == 0) return;
    run(toks[0..n]);
}

var ibuf: [1 << 20]u8 = undefined;

pub fn main() void {
    for (0..HS) |i| slots[i] = NIL;
    nfree = 0;
    var fi: u32 = CAP - 1;
    while (fi >= 1) : (fi -= 1) {
        freelist[nfree] = fi;
        nfree += 1;
    }
    par[0] = 0;
    first[0] = NIL;
    nxt[0] = NIL;
    prv[0] = NIL;
    isdir[0] = true;
    fsize[0] = 0;
    total[0] = 0;
    nlen[0] = 0;
    cwd = 0;

    var ilen: usize = 0;
    var eof = false;
    while (true) {
        while (!eof and ilen < ibuf.len) {
            const rc = linux.read(0, ibuf[ilen..].ptr, ibuf.len - ilen);
            if (rc == 0 or rc > ibuf.len - ilen) {
                eof = true;
                break;
            }
            ilen += rc;
        }
        var start: usize = 0;
        var j: usize = 0;
        while (j < ilen) : (j += 1) {
            if (ibuf[j] == '\n') {
                handleLine(ibuf[start..j]);
                start = j + 1;
            }
        }
        if (eof) {
            if (start < ilen) handleLine(ibuf[start..ilen]);
            break;
        }
        var k: usize = 0;
        while (start + k < ilen) : (k += 1) {
            ibuf[k] = ibuf[start + k];
        }
        ilen -= start;
    }
    flush();
}
```