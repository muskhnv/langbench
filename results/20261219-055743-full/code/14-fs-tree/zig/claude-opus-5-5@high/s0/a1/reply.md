The program keeps the tree in fixed-size arrays and reads and writes through raw Linux syscalls, so it depends on very little of the standard library API.

- **Nodes:** entries live in a pool of 65 536 slots, and freed slots are reused through a free list.
- **Child lookup:** a hash table keyed by (parent, name) finds a child in constant time, even when a directory has many children.
- **Sizes:** each directory stores the total size of its subtree. Every change updates the totals of its ancestors, which costs at most about 100 steps, so `du` answers instantly.
- **Copying:** `cp -r` copies node sizes as they are, then adds the total to the new ancestors once.
- **Sorting:** `ls` and `find` sort children by name only when printing, using a shared index stack.
- **Ancestor checks:** `into own subtree` and `busy` are found by walking up parent links.

```zig
const std = @import("std");
const linux = std.os.linux;

const MAXN: usize = 65536;
const NONE: u32 = 0xFFFFFFFF;
const HSIZE: usize = 1 << 18;
const HMASK: u32 = @intCast(HSIZE - 1);
const MAXC: usize = 2100;

const ENOTDIR = "not a directory";
const ENOENT = "no such file or directory";
const EEXIST = "already exists";
const EISDIR = "is a directory";
const EOWN = "into own subtree";

const Node = struct {
    parent: u32 = 0,
    first: u32 = NONE,
    next: u32 = NONE,
    prev: u32 = NONE,
    h: u32 = 0,
    size: u64 = 0,
    is_dir: bool = false,
    nlen: u8 = 0,
    name: [32]u8 = undefined,
};

var nodes: [MAXN]Node = undefined;
var free_head: u32 = NONE;
var next_unused: u32 = 1;
var htab: [HSIZE]u32 = undefined;
var cwd: u32 = 0;

var obuf: [1 << 16]u8 = undefined;
var olen: usize = 0;

fn flush() void {
    var off: usize = 0;
    while (off < olen) {
        const rc = linux.write(1, obuf[off..].ptr, olen - off);
        const n: isize = @bitCast(rc);
        if (n <= 0) break;
        off += @intCast(n);
    }
    olen = 0;
}

fn out(s: []const u8) void {
    if (olen + s.len > obuf.len) flush();
    @memcpy(obuf[olen..][0..s.len], s);
    olen += s.len;
}

fn outNum(v: u64) void {
    var b: [24]u8 = undefined;
    var i: usize = b.len;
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

fn eql(a: []const u8, b: []const u8) bool {
    return std.mem.eql(u8, a, b);
}

fn nameOf(n: u32) []const u8 {
    return nodes[n].name[0..nodes[n].nlen];
}

fn hashOf(parent: u32, name: []const u8) u32 {
    var h: u32 = 2166136261 ^ (parent *% 0x9E3779B1);
    for (name) |c| {
        h ^= c;
        h *%= 16777619;
    }
    h ^= h >> 15;
    h *%= 0x2c1b3c6d;
    h ^= h >> 12;
    return h & HMASK;
}

fn lookup(parent: u32, name: []const u8) u32 {
    var i = hashOf(parent, name);
    while (htab[i] != NONE) {
        const v = htab[i];
        if (nodes[v].parent == parent and eql(nameOf(v), name)) return v;
        i = (i + 1) & HMASK;
    }
    return NONE;
}

fn hashInsert(n: u32) void {
    const h = hashOf(nodes[n].parent, nameOf(n));
    nodes[n].h = h;
    var i = h;
    while (htab[i] != NONE) i = (i + 1) & HMASK;
    htab[i] = n;
}

fn hashRemove(n: u32) void {
    var i = nodes[n].h;
    while (htab[i] != n) i = (i + 1) & HMASK;
    var j = i;
    while (true) {
        j = (j + 1) & HMASK;
        const v = htab[j];
        if (v == NONE) break;
        const k = nodes[v].h;
        const stay = if (i <= j) (k > i and k <= j) else (k > i or k <= j);
        if (!stay) {
            htab[i] = v;
            i = j;
        }
    }
    htab[i] = NONE;
}

fn allocNode() u32 {
    if (free_head != NONE) {
        const n = free_head;
        free_head = nodes[n].next;
        return n;
    }
    const n = next_unused;
    next_unused += 1;
    return n;
}

fn link(n: u32, par: u32) void {
    nodes[n].parent = par;
    nodes[n].prev = NONE;
    const f = nodes[par].first;
    nodes[n].next = f;
    if (f != NONE) nodes[f].prev = n;
    nodes[par].first = n;
}

fn unlink(n: u32) void {
    const p = nodes[n].parent;
    const pv = nodes[n].prev;
    const nx = nodes[n].next;
    if (pv != NONE) nodes[pv].next = nx else nodes[p].first = nx;
    if (nx != NONE) nodes[nx].prev = pv;
}

fn adjust(d: u32, add: u64, sub: u64) void {
    var x = d;
    while (true) {
        nodes[x].size = nodes[x].size + add - sub;
        if (x == 0) break;
        x = nodes[x].parent;
    }
}

fn newNode(par: u32, name: []const u8, isdir: bool, size: u64) u32 {
    const n = allocNode();
    nodes[n] = .{ .parent = par, .is_dir = isdir, .size = size, .nlen = @intCast(name.len) };
    @memcpy(nodes[n].name[0..name.len], name);
    link(n, par);
    hashInsert(n);
    return n;
}

fn detach(n: u32) void {
    unlink(n);
    hashRemove(n);
    adjust(nodes[n].parent, 0, nodes[n].size);
}

fn attach(n: u32, par: u32) void {
    link(n, par);
    hashInsert(n);
    adjust(par, nodes[n].size, 0);
}

fn freeTree(n: u32) void {
    var c = nodes[n].first;
    while (c != NONE) {
        const nx = nodes[c].next;
        hashRemove(c);
        freeTree(c);
        c = nx;
    }
    nodes[n].next = free_head;
    free_head = n;
}

fn removeTree(n: u32) void {
    detach(n);
    freeTree(n);
}

fn copyRec(src: u32, par: u32, name: []const u8) void {
    const n = newNode(par, name, nodes[src].is_dir, nodes[src].size);
    var c = nodes[src].first;
    while (c != NONE) : (c = nodes[c].next) {
        copyRec(c, n, nameOf(c));
    }
}

const Path = struct {
    comps: [MAXC][]const u8 = undefined,
    n: usize = 0,
    abs: bool = false,
    trail: bool = false,
};
var paths: [2]Path = undefined;

fn validName(s: []const u8) bool {
    if (s.len < 1 or s.len > 32) return false;
    if (s[0] == '-') return false;
    if (eql(s, ".") or eql(s, "..")) return false;
    for (s) |c| {
        const ok = (c >= 'A' and c <= 'Z') or (c >= 'a' and c <= 'z') or (c >= '0' and c <= '9') or c == '.' or c == '_' or c == '-';
        if (!ok) return false;
    }
    return true;
}

fn validComp(s: []const u8) bool {
    if (eql(s, ".") or eql(s, "..")) return true;
    return validName(s);
}

fn parsePath(p: *Path, s: []const u8) bool {
    p.n = 0;
    p.abs = s.len > 0 and s[0] == '/';
    p.trail = s.len > 0 and s[s.len - 1] == '/';
    var i: usize = 0;
    while (i < s.len) {
        if (s[i] == '/') {
            i += 1;
            continue;
        }
        var j = i;
        while (j < s.len and s[j] != '/') j += 1;
        const c = s[i..j];
        if (!validComp(c)) return false;
        p.comps[p.n] = c;
        p.n += 1;
        i = j;
    }
    return true;
}

const Res = struct {
    st: u8,
    node: u32 = 0,
    name: []const u8 = "",
    err: []const u8 = "",
};

fn resolve(p: *const Path) Res {
    var cur: u32 = if (p.abs) 0 else cwd;
    var i: usize = 0;
    while (i < p.n) : (i += 1) {
        if (!nodes[cur].is_dir) return .{ .st = 2, .err = ENOTDIR };
        const c = p.comps[i];
        if (eql(c, ".")) continue;
        if (eql(c, "..")) {
            cur = nodes[cur].parent;
            continue;
        }
        const ch = lookup(cur, c);
        if (ch == NONE) {
            if (i + 1 == p.n) return .{ .st = 1, .node = cur, .name = c };
            return .{ .st = 2, .err = ENOENT };
        }
        cur = ch;
    }
    if (p.trail and !nodes[cur].is_dir) return .{ .st = 2, .err = ENOTDIR };
    return .{ .st = 0, .node = cur };
}

fn fail(cmd: []const u8, reason: []const u8) void {
    out("error: ");
    out(cmd);
    out(": ");
    out(reason);
    out("\n");
}

fn printAbs(n: u32) void {
    if (n == 0) {
        out("/");
        return;
    }
    var st: [256]u32 = undefined;
    var k: usize = 0;
    var x = n;
    while (x != 0) {
        st[k] = x;
        k += 1;
        x = nodes[x].parent;
    }
    while (k > 0) {
        k -= 1;
        out("/");
        out(nameOf(st[k]));
    }
}

var stk: [MAXN + 16]u32 = undefined;
var stop: usize = 0;
var pathbuf: [8192]u8 = undefined;
var plen: usize = 0;

fn lessName(_: void, a: u32, b: u32) bool {
    return std.mem.order(u8, nameOf(a), nameOf(b)) == .lt;
}

fn pushSortedKids(n: u32) void {
    const base = stop;
    var c = nodes[n].first;
    while (c != NONE) : (c = nodes[c].next) {
        stk[stop] = c;
        stop += 1;
    }
    std.mem.sort(u32, stk[base..stop], {}, lessName);
}

fn findRec(n: u32) void {
    if (n == 0) {
        out("/");
    } else {
        out(pathbuf[0..plen]);
        if (nodes[n].is_dir) out("/");
    }
    out("\n");
    if (!nodes[n].is_dir) return;
    const base = stop;
    pushSortedKids(n);
    const end = stop;
    var k = base;
    while (k < end) : (k += 1) {
        const ch = stk[k];
        const save = plen;
        pathbuf[plen] = '/';
        plen += 1;
        const nm = nameOf(ch);
        @memcpy(pathbuf[plen..][0..nm.len], nm);
        plen += nm.len;
        findRec(ch);
        plen = save;
    }
    stop = base;
}

fn parseSize(s: []const u8) ?u64 {
    if (s.len < 1 or s.len > 10) return null;
    var v: u64 = 0;
    for (s) |c| {
        if (c < '0' or c > '9') return null;
        v = v * 10 + (c - '0');
    }
    if (v > 1000000000) return null;
    return v;
}

const Kind = enum { pwd, cd, mkdir, touch, rm, mv, cp, ls, du, find };

var toks: [4200][]const u8 = undefined;

fn getKind(s: []const u8) ?Kind {
    if (eql(s, "pwd")) return .pwd;
    if (eql(s, "cd")) return .cd;
    if (eql(s, "mkdir")) return .mkdir;
    if (eql(s, "touch")) return .touch;
    if (eql(s, "rm")) return .rm;
    if (eql(s, "mv")) return .mv;
    if (eql(s, "cp")) return .cp;
    if (eql(s, "ls")) return .ls;
    if (eql(s, "du")) return .du;
    if (eql(s, "find")) return .find;
    return null;
}

fn doMvCp(cmd: []const u8, isCp: bool, rflag: bool) void {
    const rs = resolve(&paths[0]);
    if (rs.st == 2) return fail(cmd, rs.err);
    if (rs.st == 1) return fail(cmd, ENOENT);
    const src = rs.node;
    if (isCp and !rflag and nodes[src].is_dir) return fail(cmd, EISDIR);
    const rd = resolve(&paths[1]);
    if (rd.st == 2) return fail(cmd, rd.err);
    var T: u32 = 0;
    var nbuf: [32]u8 = undefined;
    var nl: usize = 0;
    if (rd.st == 1) {
        if (paths[1].trail) return fail(cmd, ENOENT);
        T = rd.node;
        nl = rd.name.len;
        @memcpy(nbuf[0..nl], rd.name);
    } else if (nodes[rd.node].is_dir) {
        T = rd.node;
        const nm = nameOf(src);
        nl = nm.len;
        @memcpy(nbuf[0..nl], nm);
    } else {
        T = nodes[rd.node].parent;
        const nm = nameOf(rd.node);
        nl = nm.len;
        @memcpy(nbuf[0..nl], nm);
    }
    const N = nbuf[0..nl];
    if (nodes[src].is_dir) {
        var x = T;
        while (true) {
            if (x == src) return fail(cmd, EOWN);
            if (x == 0) break;
            x = nodes[x].parent;
        }
    }
    const e = lookup(T, N);
    if (e != NONE) {
        if (e == src) return;
        if (nodes[e].is_dir or nodes[src].is_dir) return fail(cmd, EEXIST);
        if (isCp) {
            const old = nodes[e].size;
            const nw = nodes[src].size;
            nodes[e].size = nw;
            adjust(T, nw, old);
            return;
        }
        removeTree(e);
    }
    if (isCp) {
        copyRec(src, T, N);
        adjust(T, nodes[src].size, 0);
    } else {
        detach(src);
        nodes[src].nlen = @intCast(nl);
        @memcpy(nodes[src].name[0..nl], N);
        attach(src, T);
    }
}

fn processLine(line: []const u8) void {
    var nt: usize = 0;
    var i: usize = 0;
    while (i < line.len) {
        const c = line[i];
        if (c == ' ' or c == '\t' or c == '\r') {
            i += 1;
            continue;
        }
        var j = i;
        while (j < line.len and line[j] != ' ' and line[j] != '\t' and line[j] != '\r') j += 1;
        toks[nt] = line[i..j];
        nt += 1;
        i = j;
    }
    if (nt == 0) return;
    const cmd = toks[0];
    var args = toks[1..nt];
    const kind = getKind(cmd) orelse return fail(cmd, "unknown command");
    var opt = false;
    if (args.len >= 1) {
        if ((kind == .mkdir and eql(args[0], "-p")) or ((kind == .rm or kind == .cp) and eql(args[0], "-r"))) {
            opt = true;
            args = args[1..];
        }
    }
    const okCount = switch (kind) {
        .pwd => args.len == 0,
        .cd, .mkdir, .rm => args.len == 1,
        .touch, .mv, .cp => args.len == 2,
        .ls, .du, .find => args.len <= 1,
    };
    if (!okCount) return fail(cmd, "usage");
    var size: u64 = 0;
    switch (kind) {
        .pwd => {},
        .touch => {
            if (!parsePath(&paths[0], args[0])) return fail(cmd, "invalid path");
            size = parseSize(args[1]) orelse return fail(cmd, "invalid size");
        },
        .ls, .du, .find => {
            const s: []const u8 = if (args.len == 1) args[0] else ".";
            if (!parsePath(&paths[0], s)) return fail(cmd, "invalid path");
        },
        else => {
            for (args, 0..) |a, k| {
                if (!parsePath(&paths[k], a)) return fail(cmd, "invalid path");
            }
        },
    }
    switch (kind) {
        .pwd => {
            printAbs(cwd);
            out("\n");
        },
        .cd => {
            const r = resolve(&paths[0]);
            if (r.st == 2) return fail(cmd, r.err);
            if (r.st == 1) return fail(cmd, ENOENT);
            if (!nodes[r.node].is_dir) return fail(cmd, ENOTDIR);
            cwd = r.node;
        },
        .mkdir => {
            const p = &paths[0];
            if (opt) {
                var cur: u32 = if (p.abs) 0 else cwd;
                var k: usize = 0;
                while (k < p.n) : (k += 1) {
                    if (!nodes[cur].is_dir) return fail(cmd, ENOTDIR);
                    const c = p.comps[k];
                    if (eql(c, ".")) continue;
                    if (eql(c, "..")) {
                        cur = nodes[cur].parent;
                        continue;
                    }
                    var ch = lookup(cur, c);
                    if (ch == NONE) {
                        ch = newNode(cur, c, true, 0);
                    } else if (!nodes[ch].is_dir) {
                        return fail(cmd, ENOTDIR);
                    }
                    cur = ch;
                }
            } else {
                const r = resolve(p);
                if (r.st == 2) return fail(cmd, r.err);
                if (r.st == 0) return fail(cmd, EEXIST);
                _ = newNode(r.node, r.name, true, 0);
            }
        },
        .touch => {
            const r = resolve(&paths[0]);
            if (r.st == 2) return fail(cmd, r.err);
            if (r.st == 1) {
                if (paths[0].trail) return fail(cmd, ENOENT);
                _ = newNode(r.node, r.name, false, size);
                adjust(r.node, size, 0);
            } else {
                const n = r.node;
                if (nodes[n].is_dir) return fail(cmd, EISDIR);
                const old = nodes[n].size;
                nodes[n].size = size;
                adjust(nodes[n].parent, size, old);
            }
        },
        .rm => {
            const r = resolve(&paths[0]);
            if (r.st == 2) return fail(cmd, r.err);
            if (r.st == 1) return fail(cmd, ENOENT);
            const n = r.node;
            if (nodes[n].is_dir) {
                if (!opt) return fail(cmd, EISDIR);
                var x = cwd;
                while (true) {
                    if (x == n) return fail(cmd, "busy");
                    if (x == 0) break;
                    x = nodes[x].parent;
                }
            }
            removeTree(n);
        },
        .mv => doMvCp(cmd, false, false),
        .cp => doMvCp(cmd, true, opt),
        .ls => {
            const r = resolve(&paths[0]);
            if (r.st == 2) return fail(cmd, r.err);
            if (r.st == 1) return fail(cmd, ENOENT);
            const n = r.node;
            if (nodes[n].is_dir) {
                const base = stop;
                pushSortedKids(n);
                var k = base;
                while (k < stop) : (k += 1) {
                    const ch = stk[k];
                    out(nameOf(ch));
                    if (nodes[ch].is_dir) {
                        out("/\n");
                    } else {
                        out(" ");
                        outNum(nodes[ch].size);
                        out("\n");
                    }
                }
                stop = base;
            } else {
                out(nameOf(n));
                out(" ");
                outNum(nodes[n].size);
                out("\n");
            }
        },
        .du => {
            const r = resolve(&paths[0]);
            if (r.st == 2) return fail(cmd, r.err);
            if (r.st == 1) return fail(cmd, ENOENT);
            outNum(nodes[r.node].size);
            out("\n");
        },
        .find => {
            const r = resolve(&paths[0]);
            if (r.st == 2) return fail(cmd, r.err);
            if (r.st == 1) return fail(cmd, ENOENT);
            const n = r.node;
            plen = 0;
            if (n != 0) {
                var st: [256]u32 = undefined;
                var k: usize = 0;
                var x = n;
                while (x != 0) {
                    st[k] = x;
                    k += 1;
                    x = nodes[x].parent;
                }
                while (k > 0) {
                    k -= 1;
                    pathbuf[plen] = '/';
                    plen += 1;
                    const nm = nameOf(st[k]);
                    @memcpy(pathbuf[plen..][0..nm.len], nm);
                    plen += nm.len;
                }
            }
            findRec(n);
        },
    }
}

pub fn main() void {
    nodes[0] = .{ .parent = 0, .is_dir = true };
    @memset(htab[0..], NONE);
    const cap: usize = 81 * 1000 * 1000 + 16;
    const buf = std.heap.page_allocator.alloc(u8, cap) catch return;
    var len: usize = 0;
    while (len < cap) {
        const rc = linux.read(0, buf[len..].ptr, cap - len);
        const n: isize = @bitCast(rc);
        if (n <= 0) break;
        len += @intCast(n);
    }
    var start: usize = 0;
    var k: usize = 0;
    while (k < len) : (k += 1) {
        if (buf[k] == '\n') {
            processLine(buf[start..k]);
            start = k + 1;
        }
    }
    if (start < len) processLine(buf[start..len]);
    flush();
}
```