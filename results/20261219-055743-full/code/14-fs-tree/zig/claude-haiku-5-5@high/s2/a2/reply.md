The error comes from the `**` array-repetition operator in `[_]u8{0} ** 32`, which this Zig version rejects. I replaced both uses (in `allocNode` and in the root initialization in `main`) with `std.mem.zeroes([32]u8)`. The rest of the file is unchanged.

```zig
const std = @import("std");

const MAXN: usize = 60000;
const E_NOTDIR: []const u8 = "not a directory";
const E_NOSUCH: []const u8 = "no such file or directory";
const E_EXISTS: []const u8 = "already exists";
const E_ISDIR: []const u8 = "is a directory";
const E_BUSY: []const u8 = "busy";
const E_INTO: []const u8 = "into own subtree";
const E_INVALID: []const u8 = "invalid path";
const E_INVSIZE: []const u8 = "invalid size";
const E_USAGE: []const u8 = "usage";

const Node = struct {
    name: [32]u8,
    nlen: u8,
    parent: u32,
    is_dir: bool,
    size: u32,
    first: u32,
    next: u32,
};

const Kind = enum { ok, notdir, nosuch, newpath };

const Res = struct {
    kind: Kind,
    ent: u32,
    par: u32,
    nm: []const u8,
    trailing: bool,
};

var nodes: [MAXN]Node = undefined;
var nextFresh: u32 = 1;
var freeHead: u32 = 0;
var cwd: u32 = 0;
var tmp: [MAXN]u32 = undefined;
var sp: usize = 0;
var comps: [4200][]const u8 = undefined;
var toks: [4200][]const u8 = undefined;
var ntok: usize = 0;
var line: [8192]u8 = undefined;
var linelen: usize = 0;
var nbuf: [32]u8 = undefined;
var nlen: usize = 0;
var pbuf: [4096]u8 = undefined;
var obuf: [65536]u8 = undefined;
var olen: usize = 0;

fn flushOut() void {
    var off: usize = 0;
    while (off < olen) {
        const r = std.os.linux.write(1, obuf[off..olen].ptr, olen - off);
        const sr: isize = @bitCast(r);
        if (sr <= 0) break;
        off += r;
    }
    olen = 0;
}

fn emit(s: []const u8) void {
    if (olen + s.len > obuf.len) flushOut();
    for (s) |ch| {
        obuf[olen] = ch;
        olen += 1;
    }
}

fn emitNum(v: u64) void {
    var b: [24]u8 = undefined;
    var i: usize = b.len;
    var x = v;
    if (x == 0) {
        emit("0");
        return;
    }
    while (x > 0) {
        i -= 1;
        b[i] = '0' + @as(u8, @intCast(x % 10));
        x /= 10;
    }
    emit(b[i..]);
}

fn eq(a: []const u8, b: []const u8) bool {
    return std.mem.eql(u8, a, b);
}

fn nameOf(i: u32) []const u8 {
    const n = &nodes[i];
    return n.name[0..n.nlen];
}

fn findChild(p: u32, name: []const u8) u32 {
    var c = nodes[p].first;
    while (c != 0) : (c = nodes[c].next) {
        if (eq(nameOf(c), name)) return c;
    }
    return 0;
}

fn addChild(p: u32, c: u32) void {
    nodes[c].parent = p;
    nodes[c].next = nodes[p].first;
    nodes[p].first = c;
}

fn detach(c: u32) void {
    const p = nodes[c].parent;
    if (nodes[p].first == c) {
        nodes[p].first = nodes[c].next;
    } else {
        var q = nodes[p].first;
        while (nodes[q].next != c) q = nodes[q].next;
        nodes[q].next = nodes[c].next;
    }
    nodes[c].next = 0;
}

fn freeTree(x: u32) void {
    var c = nodes[x].first;
    while (c != 0) {
        const nc = nodes[c].next;
        freeTree(c);
        c = nc;
    }
    nodes[x].next = freeHead;
    freeHead = x;
}

fn removeEntry(c: u32) void {
    detach(c);
    freeTree(c);
}

fn allocNode(name: []const u8, is_dir: bool, size: u32) u32 {
    var idx: u32 = 0;
    if (freeHead != 0) {
        idx = freeHead;
        freeHead = nodes[idx].next;
    } else {
        idx = nextFresh;
        nextFresh += 1;
    }
    const n = &nodes[idx];
    n.name = std.mem.zeroes([32]u8);
    for (name, 0..) |ch, i| n.name[i] = ch;
    n.nlen = @intCast(name.len);
    n.parent = 0;
    n.is_dir = is_dir;
    n.size = size;
    n.first = 0;
    n.next = 0;
    return idx;
}

fn isAncestorOrSelf(a: u32, b: u32) bool {
    var x = b;
    while (true) {
        if (x == a) return true;
        if (x == 0) return false;
        x = nodes[x].parent;
    }
}

fn copyTree(src: u32, name: []const u8) u32 {
    const c = allocNode(name, nodes[src].is_dir, nodes[src].size);
    if (nodes[src].is_dir) {
        var ch = nodes[src].first;
        while (ch != 0) : (ch = nodes[ch].next) {
            const cc = copyTree(ch, nameOf(ch));
            addChild(c, cc);
        }
    }
    return c;
}

fn isNameChar(ch: u8) bool {
    return (ch >= 'a' and ch <= 'z') or (ch >= 'A' and ch <= 'Z') or (ch >= '0' and ch <= '9') or ch == '.' or ch == '_' or ch == '-';
}

fn isName(s: []const u8) bool {
    if (s.len == 0 or s.len > 32) return false;
    if (s[0] == '-') return false;
    if (eq(s, ".") or eq(s, "..")) return false;
    for (s) |ch| {
        if (!isNameChar(ch)) return false;
    }
    return true;
}

fn splitPath(p: []const u8) usize {
    var n: usize = 0;
    var i: usize = 0;
    while (i < p.len) {
        while (i < p.len and p[i] == '/') i += 1;
        if (i >= p.len) break;
        const start = i;
        while (i < p.len and p[i] != '/') i += 1;
        comps[n] = p[start..i];
        n += 1;
    }
    return n;
}

fn validPath(p: []const u8) bool {
    const n = splitPath(p);
    var i: usize = 0;
    while (i < n) : (i += 1) {
        const c = comps[i];
        if (eq(c, ".") or eq(c, "..")) continue;
        if (!isName(c)) return false;
    }
    return true;
}

fn parseSize(s: []const u8) ?u32 {
    if (s.len < 1 or s.len > 10) return null;
    var v: u64 = 0;
    for (s) |ch| {
        if (ch < '0' or ch > '9') return null;
        v = v * 10 + (ch - '0');
    }
    if (v > 1000000000) return null;
    return @intCast(v);
}

fn mkRes(kind: Kind, ent: u32, par: u32, nm: []const u8, trailing: bool) Res {
    return .{ .kind = kind, .ent = ent, .par = par, .nm = nm, .trailing = trailing };
}

fn resolve(p: []const u8, allowNew: bool) Res {
    const n = splitPath(p);
    const trailing = p[p.len - 1] == '/';
    var cur: u32 = if (p[0] == '/') 0 else cwd;
    var i: usize = 0;
    while (i < n) : (i += 1) {
        const c = comps[i];
        if (!nodes[cur].is_dir) return mkRes(.notdir, 0, 0, "", false);
        if (eq(c, ".")) continue;
        if (eq(c, "..")) {
            cur = nodes[cur].parent;
            continue;
        }
        const ch = findChild(cur, c);
        if (ch == 0) {
            if (allowNew and i + 1 == n) return mkRes(.newpath, 0, cur, c, trailing);
            return mkRes(.nosuch, 0, 0, "", false);
        }
        cur = ch;
    }
    if (trailing and !nodes[cur].is_dir) return mkRes(.notdir, 0, 0, "", false);
    return mkRes(.ok, cur, 0, "", false);
}

fn absPath(e: u32, buf: *[4096]u8) []const u8 {
    if (e == 0) {
        buf[4095] = '/';
        return buf[4095..4096];
    }
    var pos: usize = 4096;
    var x = e;
    while (x != 0) {
        const nm = nameOf(x);
        pos -= nm.len;
        for (nm, 0..) |ch, i| buf[pos + i] = ch;
        pos -= 1;
        buf[pos] = '/';
        x = nodes[x].parent;
    }
    return buf[pos..4096];
}

fn lessName(a: u32, b: u32) bool {
    const x = nameOf(a);
    const y = nameOf(b);
    const m = @min(x.len, y.len);
    var i: usize = 0;
    while (i < m) : (i += 1) {
        if (x[i] != y[i]) return x[i] < y[i];
    }
    return x.len < y.len;
}

fn siftDown(a: []u32, start: usize, end: usize) void {
    var root = start;
    while (true) {
        var child = 2 * root + 1;
        if (child >= end) break;
        if (child + 1 < end and lessName(a[child], a[child + 1])) child += 1;
        if (!lessName(a[root], a[child])) break;
        const t = a[root];
        a[root] = a[child];
        a[child] = t;
        root = child;
    }
}

fn heapSort(a: []u32) void {
    const n = a.len;
    if (n < 2) return;
    var i: usize = n / 2;
    while (i > 0) {
        i -= 1;
        siftDown(a, i, n);
    }
    var end: usize = n;
    while (end > 1) {
        end -= 1;
        const t = a[0];
        a[0] = a[end];
        a[end] = t;
        siftDown(a, 0, end);
    }
}

fn collectChildren(e: u32) usize {
    const st = sp;
    var c = nodes[e].first;
    while (c != 0) : (c = nodes[c].next) {
        tmp[sp] = c;
        sp += 1;
    }
    heapSort(tmp[st..sp]);
    return st;
}

fn visit(e: u32) void {
    const p = absPath(e, &pbuf);
    emit(p);
    if (nodes[e].is_dir and e != 0) emit("/");
    emit("\n");
    if (nodes[e].is_dir) {
        const st = collectChildren(e);
        const en = sp;
        var i = st;
        while (i < en) : (i += 1) {
            visit(tmp[i]);
        }
        sp = st;
    }
}

fn duRec(e: u32) u64 {
    if (!nodes[e].is_dir) return nodes[e].size;
    var s: u64 = 0;
    var c = nodes[e].first;
    while (c != 0) : (c = nodes[c].next) {
        s += duRec(c);
    }
    return s;
}

fn mkdirP(p: []const u8) ?[]const u8 {
    const n = splitPath(p);
    var cur: u32 = if (p[0] == '/') 0 else cwd;
    var i: usize = 0;
    while (i < n) : (i += 1) {
        const c = comps[i];
        if (eq(c, ".")) continue;
        if (eq(c, "..")) {
            cur = nodes[cur].parent;
            continue;
        }
        var ch = findChild(cur, c);
        if (ch == 0) {
            ch = allocNode(c, true, 0);
            addChild(cur, ch);
        } else if (!nodes[ch].is_dir) {
            return E_NOTDIR;
        }
        cur = ch;
    }
    return null;
}

fn cmdPwd(args: []const []const u8) ?[]const u8 {
    if (args.len != 0) return E_USAGE;
    var buf: [4096]u8 = undefined;
    const s = absPath(cwd, &buf);
    emit(s);
    emit("\n");
    return null;
}

fn cmdCd(args: []const []const u8) ?[]const u8 {
    if (args.len != 1) return E_USAGE;
    if (!validPath(args[0])) return E_INVALID;
    const r = resolve(args[0], false);
    if (r.kind == .notdir) return E_NOTDIR;
    if (r.kind != .ok) return E_NOSUCH;
    if (!nodes[r.ent].is_dir) return E_NOTDIR;
    cwd = r.ent;
    return null;
}

fn cmdMkdir(args: []const []const u8) ?[]const u8 {
    const opt = args.len > 0 and eq(args[0], "-p");
    const rest = if (opt) args[1..] else args;
    if (rest.len != 1) return E_USAGE;
    if (!validPath(rest[0])) return E_INVALID;
    if (opt) return mkdirP(rest[0]);
    const r = resolve(rest[0], true);
    if (r.kind == .notdir) return E_NOTDIR;
    if (r.kind == .nosuch) return E_NOSUCH;
    if (r.kind == .ok) return E_EXISTS;
    const nd = allocNode(r.nm, true, 0);
    addChild(r.par, nd);
    return null;
}

fn cmdTouch(args: []const []const u8) ?[]const u8 {
    if (args.len != 2) return E_USAGE;
    if (!validPath(args[0])) return E_INVALID;
    const sz = parseSize(args[1]) orelse return E_INVSIZE;
    const r = resolve(args[0], true);
    if (r.kind == .notdir) return E_NOTDIR;
    if (r.kind == .nosuch) return E_NOSUCH;
    if (r.kind == .newpath) {
        if (r.trailing) return E_NOSUCH;
        const nd = allocNode(r.nm, false, sz);
        addChild(r.par, nd);
        return null;
    }
    const e = r.ent;
    if (nodes[e].is_dir) return E_ISDIR;
    nodes[e].size = sz;
    return null;
}

fn cmdRm(args: []const []const u8) ?[]const u8 {
    const opt = args.len > 0 and eq(args[0], "-r");
    const rest = if (opt) args[1..] else args;
    if (rest.len != 1) return E_USAGE;
    if (!validPath(rest[0])) return E_INVALID;
    const r = resolve(rest[0], false);
    if (r.kind == .notdir) return E_NOTDIR;
    if (r.kind != .ok) return E_NOSUCH;
    const e = r.ent;
    if (nodes[e].is_dir) {
        if (!opt) return E_ISDIR;
        if (isAncestorOrSelf(e, cwd)) return E_BUSY;
    }
    removeEntry(e);
    return null;
}

fn setN(s: []const u8) void {
    nlen = s.len;
    for (s, 0..) |ch, i| nbuf[i] = ch;
}

fn transfer(srcP: []const u8, dstP: []const u8, isMove: bool, recursive: bool) ?[]const u8 {
    const r1 = resolve(srcP, false);
    if (r1.kind == .notdir) return E_NOTDIR;
    if (r1.kind != .ok) return E_NOSUCH;
    const src = r1.ent;
    if (!isMove and !recursive and nodes[src].is_dir) return E_ISDIR;

    const r2 = resolve(dstP, true);
    if (r2.kind == .notdir) return E_NOTDIR;
    if (r2.kind == .nosuch) return E_NOSUCH;
    var T: u32 = 0;
    if (r2.kind == .newpath) {
        if (r2.trailing) return E_NOSUCH;
        T = r2.par;
        setN(r2.nm);
    } else if (nodes[r2.ent].is_dir) {
        T = r2.ent;
        setN(nameOf(src));
    } else {
        T = nodes[r2.ent].parent;
        setN(nameOf(r2.ent));
    }
    const N = nbuf[0..nlen];

    if (nodes[src].is_dir and isAncestorOrSelf(src, T)) return E_INTO;

    const ex = findChild(T, N);
    if (ex != 0) {
        if (ex == src) return null;
        if (nodes[ex].is_dir or nodes[src].is_dir) return E_EXISTS;
        removeEntry(ex);
    }

    if (isMove) {
        detach(src);
        nodes[src].nlen = @intCast(nlen);
        for (N, 0..) |ch, i| nodes[src].name[i] = ch;
        addChild(T, src);
    } else {
        const c = copyTree(src, N);
        addChild(T, c);
    }
    return null;
}

fn cmdMvCp(rest: []const []const u8, isMove: bool, rec: bool) ?[]const u8 {
    if (rest.len != 2) return E_USAGE;
    if (!validPath(rest[0])) return E_INVALID;
    if (!validPath(rest[1])) return E_INVALID;
    return transfer(rest[0], rest[1], isMove, rec);
}

fn cmdLs(args: []const []const u8) ?[]const u8 {
    if (args.len > 1) return E_USAGE;
    const p: []const u8 = if (args.len == 1) args[0] else ".";
    if (!validPath(p)) return E_INVALID;
    const r = resolve(p, false);
    if (r.kind == .notdir) return E_NOTDIR;
    if (r.kind != .ok) return E_NOSUCH;
    const e = r.ent;
    if (!nodes[e].is_dir) {
        emit(nameOf(e));
        emit(" ");
        emitNum(nodes[e].size);
        emit("\n");
        return null;
    }
    sp = 0;
    const st = collectChildren(e);
    for (tmp[st..sp]) |c| {
        emit(nameOf(c));
        if (nodes[c].is_dir) {
            emit("/\n");
        } else {
            emit(" ");
            emitNum(nodes[c].size);
            emit("\n");
        }
    }
    sp = 0;
    return null;
}

fn cmdDu(args: []const []const u8) ?[]const u8 {
    if (args.len > 1) return E_USAGE;
    const p: []const u8 = if (args.len == 1) args[0] else ".";
    if (!validPath(p)) return E_INVALID;
    const r = resolve(p, false);
    if (r.kind == .notdir) return E_NOTDIR;
    if (r.kind != .ok) return E_NOSUCH;
    emitNum(duRec(r.ent));
    emit("\n");
    return null;
}

fn cmdFind(args: []const []const u8) ?[]const u8 {
    if (args.len > 1) return E_USAGE;
    const p: []const u8 = if (args.len == 1) args[0] else ".";
    if (!validPath(p)) return E_INVALID;
    const r = resolve(p, false);
    if (r.kind == .notdir) return E_NOTDIR;
    if (r.kind != .ok) return E_NOSUCH;
    sp = 0;
    visit(r.ent);
    sp = 0;
    return null;
}

fn processLine() void {
    var len = linelen;
    if (len > 0 and line[len - 1] == '\r') len -= 1;
    ntok = 0;
    var i: usize = 0;
    while (i < len) {
        while (i < len and (line[i] == ' ' or line[i] == '\t')) i += 1;
        if (i >= len) break;
        const st = i;
        while (i < len and line[i] != ' ' and line[i] != '\t') i += 1;
        toks[ntok] = line[st..i];
        ntok += 1;
    }
    if (ntok == 0) return;
    const cmd = toks[0];
    const args: []const []const u8 = toks[1..ntok];
    var err: ?[]const u8 = null;
    if (eq(cmd, "pwd")) {
        err = cmdPwd(args);
    } else if (eq(cmd, "cd")) {
        err = cmdCd(args);
    } else if (eq(cmd, "mkdir")) {
        err = cmdMkdir(args);
    } else if (eq(cmd, "touch")) {
        err = cmdTouch(args);
    } else if (eq(cmd, "rm")) {
        err = cmdRm(args);
    } else if (eq(cmd, "mv")) {
        err = cmdMvCp(args, true, false);
    } else if (eq(cmd, "cp")) {
        const opt = args.len > 0 and eq(args[0], "-r");
        const rest = if (opt) args[1..] else args;
        err = cmdMvCp(rest, false, opt);
    } else if (eq(cmd, "ls")) {
        err = cmdLs(args);
    } else if (eq(cmd, "du")) {
        err = cmdDu(args);
    } else if (eq(cmd, "find")) {
        err = cmdFind(args);
    } else {
        err = "unknown command";
    }
    if (err) |e| {
        emit("error: ");
        emit(cmd);
        emit(": ");
        emit(e);
        emit("\n");
    }
}

pub fn main() void {
    nodes[0] = .{
        .name = std.mem.zeroes([32]u8),
        .nlen = 0,
        .parent = 0,
        .is_dir = true,
        .size = 0,
        .first = 0,
        .next = 0,
    };
    var rb: [65536]u8 = undefined;
    while (true) {
        const r = std.os.linux.read(0, &rb, rb.len);
        const sr: isize = @bitCast(r);
        if (sr < 0) {
            if (sr == -4) continue;
            break;
        }
        if (sr == 0) break;
        const n: usize = r;
        for (rb[0..n]) |ch| {
            if (ch == '\n') {
                processLine();
                linelen = 0;
            } else if (linelen < line.len) {
                line[linelen] = ch;
                linelen += 1;
            }
        }
    }
    if (linelen > 0) {
        processLine();
        linelen = 0;
    }
    flushOut();
}
```