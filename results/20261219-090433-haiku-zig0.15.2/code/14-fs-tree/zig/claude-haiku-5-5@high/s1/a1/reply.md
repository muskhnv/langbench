```zig
const std = @import("std");

const Node = struct {
    name: []const u8,
    parent: ?*Node,
    is_dir: bool,
    size: u64,
    children: std.StringHashMapUnmanaged(*Node),
};

const NewInfo = struct { parent: *Node, name: []const u8, trailing: bool };
const Res = union(enum) { found: *Node, newp: NewInfo, fail: []const u8 };

var gpa: std.mem.Allocator = undefined;
var root: *Node = undefined;
var cwd: *Node = undefined;
var out: std.ArrayList(u8) = .empty;
var pbuf: [8192]u8 = undefined;

fn panicOom() noreturn {
    @panic("out of memory");
}

fn emit(s: []const u8) void {
    out.appendSlice(gpa, s) catch panicOom();
}

fn emitErr(cmd: []const u8, reason: []const u8) void {
    emit("error: ");
    emit(cmd);
    emit(": ");
    emit(reason);
    emit("\n");
}

fn emitNum(v: u64) void {
    var tmp: [32]u8 = undefined;
    const s = std.fmt.bufPrint(&tmp, "{d}", .{v}) catch unreachable;
    emit(s);
}

fn newNode(name: []const u8, parent: ?*Node, is_dir: bool, size: u64) *Node {
    const n = gpa.create(Node) catch panicOom();
    n.* = .{ .name = name, .parent = parent, .is_dir = is_dir, .size = size, .children = .empty };
    return n;
}

fn attach(parent: *Node, name: []const u8, child: *Node) void {
    parent.children.put(gpa, name, child) catch panicOom();
}

fn detach(n: *Node) void {
    _ = n.parent.?.children.remove(n.name);
}

fn copyTree(src: *Node, name: []const u8, parent: ?*Node) *Node {
    const n = newNode(name, parent, src.is_dir, src.size);
    if (src.is_dir) {
        var it = src.children.valueIterator();
        while (it.next()) |v| {
            const c = copyTree(v.*, v.*.name, n);
            attach(n, c.name, c);
        }
    }
    return n;
}

fn isNameChar(c: u8) bool {
    return std.ascii.isAlphanumeric(c) or c == '.' or c == '_' or c == '-';
}

fn isName(s: []const u8) bool {
    if (s.len == 0 or s.len > 32 or s[0] == '-') return false;
    for (s) |c| {
        if (!isNameChar(c)) return false;
    }
    return true;
}

fn isValidPath(p: []const u8) bool {
    var it = std.mem.tokenizeScalar(u8, p, '/');
    while (it.next()) |c| {
        if (std.mem.eql(u8, c, ".") or std.mem.eql(u8, c, "..")) continue;
        if (!isName(c)) return false;
    }
    return true;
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

fn resolve(path: []const u8) Res {
    var cur: *Node = if (path[0] == '/') root else cwd;
    const trailing = path[path.len - 1] == '/';
    var it = std.mem.tokenizeScalar(u8, path, '/');
    var c = it.next();
    while (c) |comp| {
        const nxt = it.next();
        const last = nxt == null;
        if (!cur.is_dir) return .{ .fail = "not a directory" };
        if (std.mem.eql(u8, comp, ".")) {
            // keep
        } else if (std.mem.eql(u8, comp, "..")) {
            cur = cur.parent orelse cur;
        } else if (cur.children.get(comp)) |ch| {
            cur = ch;
        } else {
            if (last) return .{ .newp = .{ .parent = cur, .name = comp, .trailing = trailing } };
            return .{ .fail = "no such file or directory" };
        }
        c = nxt;
    }
    if (trailing and !cur.is_dir) return .{ .fail = "not a directory" };
    return .{ .found = cur };
}

fn mkdirP(path: []const u8) void {
    var cur: *Node = if (path[0] == '/') root else cwd;
    var it = std.mem.tokenizeScalar(u8, path, '/');
    while (it.next()) |comp| {
        if (std.mem.eql(u8, comp, ".")) continue;
        if (std.mem.eql(u8, comp, "..")) {
            cur = cur.parent orelse cur;
            continue;
        }
        if (cur.children.get(comp)) |ch| {
            if (!ch.is_dir) {
                emitErr("mkdir", "not a directory");
                return;
            }
            cur = ch;
        } else {
            const n = newNode(comp, cur, true, 0);
            attach(cur, comp, n);
            cur = n;
        }
    }
}

fn lessNode(_: void, a: *Node, b: *Node) bool {
    return std.mem.lessThan(u8, a.name, b.name);
}

fn sortedChildren(n: *Node) std.ArrayList(*Node) {
    var list: std.ArrayList(*Node) = .empty;
    var it = n.children.valueIterator();
    while (it.next()) |v| {
        list.append(gpa, v.*) catch panicOom();
    }
    std.mem.sort(*Node, list.items, {}, lessNode);
    return list;
}

fn du(n: *Node) u64 {
    if (!n.is_dir) return n.size;
    var total: u64 = 0;
    var it = n.children.valueIterator();
    while (it.next()) |v| {
        total += du(v.*);
    }
    return total;
}

fn absPath(n: *Node) []const u8 {
    var len: usize = 0;
    var p = n;
    while (p.parent) |par| : (p = par) {
        len += 1 + p.name.len;
    }
    if (len == 0) {
        pbuf[0] = '/';
        return pbuf[0..1];
    }
    var pos = len;
    p = n;
    while (p.parent) |par| : (p = par) {
        pos -= 1 + p.name.len;
        pbuf[pos] = '/';
        @memcpy(pbuf[pos + 1 .. pos + 1 + p.name.len], p.name);
    }
    return pbuf[0..len];
}

fn findRec(n: *Node, buf: []u8, len: usize) void {
    emit(buf[0..len]);
    if (n.is_dir and n.parent != null) emit("/");
    emit("\n");
    if (n.is_dir) {
        var list = sortedChildren(n);
        defer list.deinit(gpa);
        for (list.items) |c| {
            var start: usize = undefined;
            var newlen: usize = undefined;
            if (len == 1) {
                start = 1;
                newlen = 1 + c.name.len;
            } else {
                buf[len] = '/';
                start = len + 1;
                newlen = len + 1 + c.name.len;
            }
            @memcpy(buf[start..newlen], c.name);
            findRec(c, buf, newlen);
        }
    }
}

fn isCwdOrAncestor(n: *Node) bool {
    var p: ?*Node = cwd;
    while (p) |x| : (p = x.parent) {
        if (x == n) return true;
    }
    return false;
}

fn cmdCd(cmd: []const u8, path: []const u8) void {
    switch (resolve(path)) {
        .fail => |m| emitErr(cmd, m),
        .newp => emitErr(cmd, "no such file or directory"),
        .found => |n| {
            if (!n.is_dir) {
                emitErr(cmd, "not a directory");
            } else {
                cwd = n;
            }
        },
    }
}

fn cmdMkdir(path: []const u8) void {
    switch (resolve(path)) {
        .fail => |m| emitErr("mkdir", m),
        .found => emitErr("mkdir", "already exists"),
        .newp => |np| {
            const n = newNode(np.name, np.parent, true, 0);
            attach(np.parent, np.name, n);
        },
    }
}

fn cmdTouch(path: []const u8, sz: u64) void {
    switch (resolve(path)) {
        .fail => |m| emitErr("touch", m),
        .newp => |np| {
            if (np.trailing) {
                emitErr("touch", "no such file or directory");
                return;
            }
            const n = newNode(np.name, np.parent, false, sz);
            attach(np.parent, np.name, n);
        },
        .found => |n| {
            if (n.is_dir) {
                emitErr("touch", "is a directory");
            } else {
                n.size = sz;
            }
        },
    }
}

fn cmdRm(path: []const u8, r_opt: bool) void {
    switch (resolve(path)) {
        .fail => |m| emitErr("rm", m),
        .newp => emitErr("rm", "no such file or directory"),
        .found => |n| {
            if (!r_opt) {
                if (n.is_dir) {
                    emitErr("rm", "is a directory");
                } else {
                    detach(n);
                }
            } else {
                if (n.is_dir and isCwdOrAncestor(n)) {
                    emitErr("rm", "busy");
                } else {
                    detach(n);
                }
            }
        },
    }
}

fn cmdMvCp(cmd: []const u8, src: []const u8, dst: []const u8, is_mv: bool, r_opt: bool) void {
    const sn: *Node = switch (resolve(src)) {
        .fail => |m| {
            emitErr(cmd, m);
            return;
        },
        .newp => {
            emitErr(cmd, "no such file or directory");
            return;
        },
        .found => |n| n,
    };
    if (!is_mv and !r_opt and sn.is_dir) {
        emitErr(cmd, "is a directory");
        return;
    }
    var T: *Node = undefined;
    var N: []const u8 = undefined;
    switch (resolve(dst)) {
        .fail => |m| {
            emitErr(cmd, m);
            return;
        },
        .newp => |np| {
            if (np.trailing) {
                emitErr(cmd, "no such file or directory");
                return;
            }
            T = np.parent;
            N = np.name;
        },
        .found => |dn| {
            if (dn.is_dir) {
                T = dn;
                N = sn.name;
            } else {
                T = dn.parent.?;
                N = dn.name;
            }
        },
    }
    if (sn.is_dir) {
        var p: ?*Node = T;
        while (p) |x| : (p = x.parent) {
            if (x == sn) {
                emitErr(cmd, "into own subtree");
                return;
            }
        }
    }
    if (T.children.get(N)) |E| {
        if (E == sn) return;
        if (E.is_dir or sn.is_dir) {
            emitErr(cmd, "already exists");
            return;
        }
        _ = T.children.remove(N);
    }
    if (is_mv) {
        detach(sn);
        sn.name = N;
        sn.parent = T;
        attach(T, N, sn);
    } else {
        const c = copyTree(sn, N, T);
        attach(T, N, c);
    }
}

fn cmdLs(path: []const u8) void {
    switch (resolve(path)) {
        .fail => |m| emitErr("ls", m),
        .newp => emitErr("ls", "no such file or directory"),
        .found => |n| {
            if (!n.is_dir) {
                emit(n.name);
                emit(" ");
                emitNum(n.size);
                emit("\n");
            } else {
                var list = sortedChildren(n);
                defer list.deinit(gpa);
                for (list.items) |c| {
                    emit(c.name);
                    if (c.is_dir) {
                        emit("/\n");
                    } else {
                        emit(" ");
                        emitNum(c.size);
                        emit("\n");
                    }
                }
            }
        },
    }
}

fn cmdDu(path: []const u8) void {
    switch (resolve(path)) {
        .fail => |m| emitErr("du", m),
        .newp => emitErr("du", "no such file or directory"),
        .found => |n| {
            emitNum(du(n));
            emit("\n");
        },
    }
}

fn cmdFind(path: []const u8) void {
    switch (resolve(path)) {
        .fail => |m| emitErr("find", m),
        .newp => emitErr("find", "no such file or directory"),
        .found => |n| {
            const p = absPath(n);
            findRec(n, pbuf[0..], p.len);
        },
    }
}

fn eq(a: []const u8, b: []const u8) bool {
    return std.mem.eql(u8, a, b);
}

fn runLine(raw: []const u8) void {
    var line = raw;
    if (line.len > 0 and line[line.len - 1] == '\r') line = line[0 .. line.len - 1];
    var toks: [4200][]const u8 = undefined;
    var nt: usize = 0;
    var it = std.mem.tokenizeAny(u8, line, " \t");
    while (it.next()) |t| {
        if (nt >= toks.len) break;
        toks[nt] = t;
        nt += 1;
    }
    if (nt == 0) return;
    const cmd = toks[0];
    const names = [_][]const u8{ "pwd", "cd", "mkdir", "touch", "rm", "mv", "cp", "ls", "du", "find" };
    var known = false;
    for (names) |nm| {
        if (eq(nm, cmd)) known = true;
    }
    if (!known) {
        emit("error: ");
        emit(cmd);
        emit(": unknown command\n");
        return;
    }
    var a: []const []const u8 = toks[1..nt];
    const is_mkdir = eq(cmd, "mkdir");
    const is_rm = eq(cmd, "rm");
    const is_cp = eq(cmd, "cp");
    const is_mv = eq(cmd, "mv");
    const is_touch = eq(cmd, "touch");
    var p_opt = false;
    var r_opt = false;
    if (is_mkdir and a.len > 0 and eq(a[0], "-p")) {
        p_opt = true;
        a = a[1..];
    }
    if ((is_rm or is_cp) and a.len > 0 and eq(a[0], "-r")) {
        r_opt = true;
        a = a[1..];
    }
    var lo: usize = 1;
    var hi: usize = 1;
    if (eq(cmd, "pwd")) {
        lo = 0;
        hi = 0;
    } else if (is_touch or is_mv or is_cp) {
        lo = 2;
        hi = 2;
    } else if (eq(cmd, "ls") or eq(cmd, "du") or eq(cmd, "find")) {
        lo = 0;
        hi = 1;
    }
    if (a.len < lo or a.len > hi) {
        emitErr(cmd, "usage");
        return;
    }
    const npaths: usize = if (is_touch) 1 else a.len;
    for (a[0..npaths]) |p| {
        if (!isValidPath(p)) {
            emitErr(cmd, "invalid path");
            return;
        }
    }
    var sz: u64 = 0;
    if (is_touch) {
        sz = parseSize(a[1]) orelse {
            emitErr(cmd, "invalid size");
            return;
        };
    }

    if (eq(cmd, "pwd")) {
        emit(absPath(cwd));
        emit("\n");
    } else if (eq(cmd, "cd")) {
        cmdCd(cmd, a[0]);
    } else if (is_mkdir) {
        if (p_opt) {
            mkdirP(a[0]);
        } else {
            cmdMkdir(a[0]);
        }
    } else if (is_touch) {
        cmdTouch(a[0], sz);
    } else if (is_rm) {
        cmdRm(a[0], r_opt);
    } else if (is_mv) {
        cmdMvCp(cmd, a[0], a[1], true, false);
    } else if (is_cp) {
        cmdMvCp(cmd, a[0], a[1], false, r_opt);
    } else if (eq(cmd, "ls")) {
        cmdLs(if (a.len > 0) a[0] else ".");
    } else if (eq(cmd, "du")) {
        cmdDu(if (a.len > 0) a[0] else ".");
    } else if (eq(cmd, "find")) {
        cmdFind(if (a.len > 0) a[0] else ".");
    }
}

pub fn main() !void {
    var gpa_state: std.heap.GeneralPurposeAllocator(.{}) = .{};
    gpa = gpa_state.allocator();
    root = newNode("/", null, true, 0);
    cwd = root;

    var input: std.ArrayList(u8) = .empty;
    var chunk: [65536]u8 = undefined;
    while (true) {
        const k = std.fs.File.stdin().read(&chunk) catch break;
        if (k == 0) break;
        input.appendSlice(gpa, chunk[0..k]) catch panicOom();
    }

    var lit = std.mem.splitScalar(u8, input.items, '\n');
    while (lit.next()) |ln| {
        runLine(ln);
    }

    std.fs.File.stdout().writeAll(out.items) catch {};
}
```