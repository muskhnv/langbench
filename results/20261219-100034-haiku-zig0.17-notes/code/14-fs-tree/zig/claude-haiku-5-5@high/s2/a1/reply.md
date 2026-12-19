```zig
const std = @import("std");

const Node = struct {
    is_dir: bool,
    name: []const u8,
    parent: ?*Node,
    size: u64,
    children: std.array_hash_map.String(*Node) = .empty,
};

const Resolved = union(enum) {
    ok: *Node,
    newp: struct { parent: *Node, name: []const u8, slash: bool },
    err: []const u8,
};

var A: std.mem.Allocator = undefined;
var OUT: *std.Io.Writer = undefined;
var root: *Node = undefined;
var cwd: *Node = undefined;
var toks: [4096][]const u8 = undefined;
var comps: [4096][]const u8 = undefined;

fn fail(cmd: []const u8, reason: []const u8) anyerror!void {
    try OUT.print("error: {s}: {s}\n", .{ cmd, reason });
}

fn validName(s: []const u8) bool {
    if (s.len < 1 or s.len > 32) return false;
    if (s[0] == '-') return false;
    if (std.mem.eql(u8, s, ".") or std.mem.eql(u8, s, "..")) return false;
    for (s) |c| {
        const ok = (c >= 'A' and c <= 'Z') or (c >= 'a' and c <= 'z') or (c >= '0' and c <= '9') or c == '.' or c == '_' or c == '-';
        if (!ok) return false;
    }
    return true;
}

fn validPath(p: []const u8) bool {
    var it = std.mem.tokenizeScalar(u8, p, '/');
    while (it.next()) |c| {
        if (std.mem.eql(u8, c, ".") or std.mem.eql(u8, c, "..")) continue;
        if (!validName(c)) return false;
    }
    return true;
}

fn resolve(p: []const u8) Resolved {
    const slash = p[p.len - 1] == '/';
    var cur: *Node = if (p[0] == '/') root else cwd;
    var n: usize = 0;
    var it = std.mem.tokenizeScalar(u8, p, '/');
    while (it.next()) |c| {
        comps[n] = c;
        n += 1;
    }
    for (comps[0..n], 0..) |c, i| {
        const last = i + 1 == n;
        if (!cur.is_dir) return .{ .err = "not a directory" };
        if (std.mem.eql(u8, c, ".")) continue;
        if (std.mem.eql(u8, c, "..")) {
            cur = cur.parent orelse cur;
            continue;
        }
        if (cur.children.get(c)) |ch| {
            cur = ch;
            continue;
        }
        if (last) return .{ .newp = .{ .parent = cur, .name = c, .slash = slash } };
        return .{ .err = "no such file or directory" };
    }
    if (slash and !cur.is_dir) return .{ .err = "not a directory" };
    return .{ .ok = cur };
}

fn resolveNoNew(p: []const u8) Resolved {
    const r = resolve(p);
    return switch (r) {
        .newp => .{ .err = "no such file or directory" },
        else => r,
    };
}

fn addChild(parent: *Node, name: []const u8, is_dir: bool, size: u64) anyerror!*Node {
    const n = try A.create(Node);
    n.* = .{ .is_dir = is_dir, .name = name, .parent = parent, .size = size };
    try parent.children.put(A, name, n);
    return n;
}

fn cloneTree(src: *Node, parent: *Node, name: []const u8) anyerror!*Node {
    const n = try addChild(parent, name, src.is_dir, src.size);
    if (src.is_dir) {
        for (src.children.values()) |c| {
            _ = try cloneTree(c, n, c.name);
        }
    }
    return n;
}

fn isAncestorOrSelf(a: *Node, b: *Node) bool {
    var x: ?*Node = b;
    while (x) |y| : (x = y.parent) {
        if (y == a) return true;
    }
    return false;
}

fn appendAbs(buf: *std.ArrayList(u8), node: *Node) anyerror!void {
    if (node.parent) |p| {
        try appendAbs(buf, p);
        if (buf.items.len > 1) try buf.append(A, '/');
        try buf.appendSlice(A, node.name);
    } else {
        try buf.append(A, '/');
    }
}

fn lessNode(_: void, a: *Node, b: *Node) bool {
    return std.mem.lessThan(u8, a.name, b.name);
}

fn sortedChildren(node: *Node) anyerror![]*Node {
    const vals = node.children.values();
    const copy = try A.dupe(*Node, vals);
    std.mem.sort(*Node, copy, {}, lessNode);
    return copy;
}

fn duSum(node: *Node) u64 {
    if (!node.is_dir) return node.size;
    var s: u64 = 0;
    for (node.children.values()) |c| s += duSum(c);
    return s;
}

fn findDfs(node: *Node, buf: *std.ArrayList(u8)) anyerror!void {
    try OUT.writeAll(buf.items);
    if (node.is_dir and buf.items.len > 1) try OUT.writeByte('/');
    try OUT.writeByte('\n');
    if (!node.is_dir) return;
    const kids = try sortedChildren(node);
    for (kids) |c| {
        const saved = buf.items.len;
        if (buf.items.len > 1) try buf.append(A, '/');
        try buf.appendSlice(A, c.name);
        try findDfs(c, buf);
        buf.shrinkRetainingCapacity(saved);
    }
}

fn parseSize(s: []const u8) ?u64 {
    if (s.len < 1 or s.len > 10) return null;
    var v: u64 = 0;
    for (s) |ch| {
        if (ch < '0' or ch > '9') return null;
        v = v * 10 + (ch - '0');
    }
    if (v > 1000000000) return null;
    return v;
}

fn mkdirP(p: []const u8) anyerror!void {
    var cur: *Node = if (p[0] == '/') root else cwd;
    var it = std.mem.tokenizeScalar(u8, p, '/');
    while (it.next()) |c| {
        if (!cur.is_dir) return fail("mkdir", "not a directory");
        if (std.mem.eql(u8, c, ".")) continue;
        if (std.mem.eql(u8, c, "..")) {
            cur = cur.parent orelse cur;
            continue;
        }
        if (cur.children.get(c)) |ch| {
            if (!ch.is_dir) return fail("mkdir", "not a directory");
            cur = ch;
        } else {
            cur = try addChild(cur, c, true, 0);
        }
    }
}

fn cmdPwd(args: []const []const u8) anyerror!void {
    if (args.len != 0) return fail("pwd", "usage");
    var buf: std.ArrayList(u8) = .empty;
    try appendAbs(&buf, cwd);
    try OUT.writeAll(buf.items);
    try OUT.writeByte('\n');
}

fn cmdCd(args: []const []const u8) anyerror!void {
    if (args.len != 1) return fail("cd", "usage");
    if (!validPath(args[0])) return fail("cd", "invalid path");
    switch (resolveNoNew(args[0])) {
        .ok => |n| {
            if (!n.is_dir) return fail("cd", "not a directory");
            cwd = n;
        },
        .err => |e| return fail("cd", e),
        else => unreachable,
    }
}

fn cmdMkdir(args: []const []const u8) anyerror!void {
    var a = args;
    var p = false;
    if (a.len > 0 and std.mem.eql(u8, a[0], "-p")) {
        p = true;
        a = a[1..];
    }
    if (a.len != 1) return fail("mkdir", "usage");
    if (!validPath(a[0])) return fail("mkdir", "invalid path");
    if (p) return mkdirP(a[0]);
    switch (resolve(a[0])) {
        .ok => return fail("mkdir", "already exists"),
        .err => |e| return fail("mkdir", e),
        .newp => |np| {
            _ = try addChild(np.parent, np.name, true, 0);
        },
    }
}

fn cmdTouch(args: []const []const u8) anyerror!void {
    if (args.len != 2) return fail("touch", "usage");
    if (!validPath(args[0])) return fail("touch", "invalid path");
    const sz = parseSize(args[1]) orelse return fail("touch", "invalid size");
    switch (resolve(args[0])) {
        .ok => |n| {
            if (n.is_dir) return fail("touch", "is a directory");
            n.size = sz;
        },
        .newp => |np| {
            if (np.slash) return fail("touch", "no such file or directory");
            _ = try addChild(np.parent, np.name, false, sz);
        },
        .err => |e| return fail("touch", e),
    }
}

fn cmdRm(args: []const []const u8) anyerror!void {
    var a = args;
    var rec = false;
    if (a.len > 0 and std.mem.eql(u8, a[0], "-r")) {
        rec = true;
        a = a[1..];
    }
    if (a.len != 1) return fail("rm", "usage");
    if (!validPath(a[0])) return fail("rm", "invalid path");
    const n = switch (resolveNoNew(a[0])) {
        .ok => |x| x,
        .err => |e| return fail("rm", e),
        else => unreachable,
    };
    if (n.is_dir) {
        if (!rec) return fail("rm", "is a directory");
        if (isAncestorOrSelf(n, cwd)) return fail("rm", "busy");
    }
    _ = n.parent.?.children.swapRemove(n.name);
}

fn cmdTransfer(is_mv: bool, rec: bool, args: []const []const u8) anyerror!void {
    const cmd: []const u8 = if (is_mv) "mv" else "cp";
    if (args.len != 2) return fail(cmd, "usage");
    if (!validPath(args[0]) or !validPath(args[1])) return fail(cmd, "invalid path");
    const src = switch (resolveNoNew(args[0])) {
        .ok => |x| x,
        .err => |e| return fail(cmd, e),
        else => unreachable,
    };
    if (!is_mv and !rec and src.is_dir) return fail(cmd, "is a directory");
    var tgt: *Node = undefined;
    var nm: []const u8 = undefined;
    switch (resolve(args[1])) {
        .ok => |d| {
            if (d.is_dir) {
                tgt = d;
                nm = src.name;
            } else {
                tgt = d.parent.?;
                nm = d.name;
            }
        },
        .newp => |np| {
            if (np.slash) return fail(cmd, "no such file or directory");
            tgt = np.parent;
            nm = np.name;
        },
        .err => |e| return fail(cmd, e),
    }
    if (src.is_dir and isAncestorOrSelf(src, tgt)) return fail(cmd, "into own subtree");
    if (tgt.children.get(nm)) |e| {
        if (e == src) return;
        if (e.is_dir or src.is_dir) return fail(cmd, "already exists");
        _ = tgt.children.swapRemove(nm);
    }
    if (is_mv) {
        _ = src.parent.?.children.swapRemove(src.name);
        src.name = nm;
        src.parent = tgt;
        try tgt.children.put(A, nm, src);
    } else {
        _ = try cloneTree(src, tgt, nm);
    }
}

fn cmdMv(args: []const []const u8) anyerror!void {
    return cmdTransfer(true, false, args);
}

fn cmdCp(args: []const []const u8) anyerror!void {
    var a = args;
    var rec = false;
    if (a.len > 0 and std.mem.eql(u8, a[0], "-r")) {
        rec = true;
        a = a[1..];
    }
    return cmdTransfer(false, rec, a);
}

fn cmdLs(args: []const []const u8) anyerror!void {
    if (args.len > 1) return fail("ls", "usage");
    const p: []const u8 = if (args.len == 1) args[0] else ".";
    if (!validPath(p)) return fail("ls", "invalid path");
    const n = switch (resolveNoNew(p)) {
        .ok => |x| x,
        .err => |e| return fail("ls", e),
        else => unreachable,
    };
    if (!n.is_dir) {
        try OUT.print("{s} {d}\n", .{ n.name, n.size });
        return;
    }
    const kids = try sortedChildren(n);
    for (kids) |c| {
        if (c.is_dir) {
            try OUT.print("{s}/\n", .{c.name});
        } else {
            try OUT.print("{s} {d}\n", .{ c.name, c.size });
        }
    }
}

fn cmdDu(args: []const []const u8) anyerror!void {
    if (args.len > 1) return fail("du", "usage");
    const p: []const u8 = if (args.len == 1) args[0] else ".";
    if (!validPath(p)) return fail("du", "invalid path");
    const n = switch (resolveNoNew(p)) {
        .ok => |x| x,
        .err => |e| return fail("du", e),
        else => unreachable,
    };
    try OUT.print("{d}\n", .{duSum(n)});
}

fn cmdFind(args: []const []const u8) anyerror!void {
    if (args.len > 1) return fail("find", "usage");
    const p: []const u8 = if (args.len == 1) args[0] else ".";
    if (!validPath(p)) return fail("find", "invalid path");
    const n = switch (resolveNoNew(p)) {
        .ok => |x| x,
        .err => |e| return fail("find", e),
        else => unreachable,
    };
    var buf: std.ArrayList(u8) = .empty;
    try appendAbs(&buf, n);
    try findDfs(n, &buf);
}

fn processLine(line: []const u8) anyerror!void {
    var nt: usize = 0;
    var it = std.mem.tokenizeAny(u8, line, " \t\r");
    while (it.next()) |t| {
        toks[nt] = t;
        nt += 1;
    }
    if (nt == 0) return;
    const cmd = toks[0];
    const args = toks[1..nt];
    if (std.mem.eql(u8, cmd, "pwd")) return cmdPwd(args);
    if (std.mem.eql(u8, cmd, "cd")) return cmdCd(args);
    if (std.mem.eql(u8, cmd, "mkdir")) return cmdMkdir(args);
    if (std.mem.eql(u8, cmd, "touch")) return cmdTouch(args);
    if (std.mem.eql(u8, cmd, "rm")) return cmdRm(args);
    if (std.mem.eql(u8, cmd, "mv")) return cmdMv(args);
    if (std.mem.eql(u8, cmd, "cp")) return cmdCp(args);
    if (std.mem.eql(u8, cmd, "ls")) return cmdLs(args);
    if (std.mem.eql(u8, cmd, "du")) return cmdDu(args);
    if (std.mem.eql(u8, cmd, "find")) return cmdFind(args);
    try OUT.print("error: {s}: unknown command\n", .{cmd});
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.arena.allocator();
    A = gpa;

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(gpa, .unlimited);

    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    OUT = &fw.interface;

    root = try gpa.create(Node);
    root.* = .{ .is_dir = true, .name = "", .parent = null, .size = 0 };
    cwd = root;

    var lines = std.mem.splitScalar(u8, input, '\n');
    while (lines.next()) |line| {
        try processLine(line);
    }
    try OUT.flush();
}
```