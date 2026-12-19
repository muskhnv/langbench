```zig
const std = @import("std");

const Node = struct {
    name: []const u8,
    parent: ?*Node,
    is_dir: bool,
    size: u64,
    children: std.array_hash_map.String(*Node),
};

var g_alloc: std.mem.Allocator = undefined;
var out: *std.Io.Writer = undefined;
var root: *Node = undefined;
var cwd: *Node = undefined;

const Resolved = union(enum) {
    ok: *Node,
    new: struct { parent: *Node, name: []const u8, trailing: bool },
    err: []const u8,
};

fn newNode(name: []const u8, parent: ?*Node, is_dir: bool, size: u64) !*Node {
    const n = try g_alloc.create(Node);
    n.* = .{
        .name = name,
        .parent = parent,
        .is_dir = is_dir,
        .size = size,
        .children = .empty,
    };
    return n;
}

fn fail(cmd: []const u8, reason: []const u8) !void {
    try out.print("error: {s}: {s}\n", .{ cmd, reason });
}

fn isName(s: []const u8) bool {
    if (s.len == 0 or s.len > 32) return false;
    if (s[0] == '-') return false;
    if (std.mem.eql(u8, s, ".") or std.mem.eql(u8, s, "..")) return false;
    for (s) |c| {
        const ok = (c >= 'A' and c <= 'Z') or (c >= 'a' and c <= 'z') or
            (c >= '0' and c <= '9') or c == '.' or c == '_' or c == '-';
        if (!ok) return false;
    }
    return true;
}

fn validPath(p: []const u8) bool {
    var it = std.mem.tokenizeScalar(u8, p, '/');
    while (it.next()) |c| {
        if (!(std.mem.eql(u8, c, ".") or std.mem.eql(u8, c, "..") or isName(c))) return false;
    }
    return true;
}

fn allValid(paths: []const []const u8) bool {
    for (paths) |p| {
        if (!validPath(p)) return false;
    }
    return true;
}

fn resolve(path: []const u8, accept_new: bool) Resolved {
    var cur: *Node = if (path.len > 0 and path[0] == '/') root else cwd;
    const trailing = path[path.len - 1] == '/';
    var it = std.mem.tokenizeScalar(u8, path, '/');
    while (it.next()) |comp| {
        if (!cur.is_dir) return .{ .err = "not a directory" };
        if (std.mem.eql(u8, comp, ".")) continue;
        if (std.mem.eql(u8, comp, "..")) {
            cur = cur.parent orelse cur;
            continue;
        }
        if (cur.children.get(comp)) |child| {
            cur = child;
            continue;
        }
        if (accept_new and it.peek() == null) {
            return .{ .new = .{ .parent = cur, .name = comp, .trailing = trailing } };
        }
        return .{ .err = "no such file or directory" };
    }
    if (trailing and !cur.is_dir) return .{ .err = "not a directory" };
    return .{ .ok = cur };
}

fn isWithin(node: *Node, anc: *Node) bool {
    var p: ?*Node = node;
    while (p) |x| : (p = x.parent) {
        if (x == anc) return true;
    }
    return false;
}

fn appendAbs(list: *std.ArrayList(u8), node: *Node) anyerror!void {
    if (node.parent) |p| {
        try appendAbs(list, p);
        try list.append(g_alloc, '/');
        try list.appendSlice(g_alloc, node.name);
    }
}

fn lessByName(_: void, a: *Node, b: *Node) bool {
    return std.mem.lessThan(u8, a.name, b.name);
}

fn sortedChildren(node: *Node) ![]*Node {
    const arr = try g_alloc.dupe(*Node, node.children.values());
    std.mem.sort(*Node, arr, {}, lessByName);
    return arr;
}

fn duSum(node: *Node) u64 {
    if (!node.is_dir) return node.size;
    var s: u64 = 0;
    for (node.children.values()) |c| s += duSum(c);
    return s;
}

fn findRec(node: *Node, path: *std.ArrayList(u8)) anyerror!void {
    if (node.parent == null) {
        try out.writeAll("/\n");
    } else {
        try out.writeAll(path.items);
        if (node.is_dir) try out.writeAll("/");
        try out.writeAll("\n");
    }
    if (node.is_dir) {
        const kids = try sortedChildren(node);
        for (kids) |c| {
            const mark = path.items.len;
            try path.append(g_alloc, '/');
            try path.appendSlice(g_alloc, c.name);
            try findRec(c, path);
            path.shrinkRetainingCapacity(mark);
        }
    }
}

fn deepCopy(src: *Node, parent: *Node, name: []const u8) anyerror!*Node {
    const n = try newNode(name, parent, src.is_dir, src.size);
    for (src.children.values()) |c| {
        const cc = try deepCopy(c, n, c.name);
        try n.children.put(g_alloc, cc.name, cc);
    }
    return n;
}

fn removeNode(node: *Node) void {
    _ = node.parent.?.children.swapRemove(node.name);
}

fn mkdirP(path: []const u8) !void {
    var cur: *Node = if (path.len > 0 and path[0] == '/') root else cwd;
    var it = std.mem.tokenizeScalar(u8, path, '/');
    while (it.next()) |comp| {
        if (!cur.is_dir) return fail("mkdir", "not a directory");
        if (std.mem.eql(u8, comp, ".")) continue;
        if (std.mem.eql(u8, comp, "..")) {
            cur = cur.parent orelse cur;
            continue;
        }
        if (cur.children.get(comp)) |c| {
            cur = c;
            continue;
        }
        const nd = try newNode(comp, cur, true, 0);
        try cur.children.put(g_alloc, comp, nd);
        cur = nd;
    }
    if (!cur.is_dir) return fail("mkdir", "not a directory");
}

fn mkdirPlain(path: []const u8) !void {
    switch (resolve(path, true)) {
        .ok => return fail("mkdir", "already exists"),
        .err => |e| return fail("mkdir", e),
        .new => |nw| {
            const nd = try newNode(nw.name, nw.parent, true, 0);
            try nw.parent.children.put(g_alloc, nw.name, nd);
        },
    }
}

fn transfer(cmd: []const u8, src_path: []const u8, dst_path: []const u8, is_move: bool, recursive: bool) !void {
    const src: *Node = switch (resolve(src_path, false)) {
        .ok => |n| n,
        .err => |e| return fail(cmd, e),
        .new => unreachable,
    };
    if (!is_move and !recursive and src.is_dir) return fail(cmd, "is a directory");

    var target: *Node = undefined;
    var name: []const u8 = undefined;
    switch (resolve(dst_path, true)) {
        .ok => |n| {
            if (n.is_dir) {
                target = n;
                name = src.name;
            } else {
                target = n.parent.?;
                name = n.name;
            }
        },
        .err => |e| return fail(cmd, e),
        .new => |nw| {
            if (nw.trailing) return fail(cmd, "no such file or directory");
            target = nw.parent;
            name = nw.name;
        },
    }

    if (src.is_dir and isWithin(target, src)) return fail(cmd, "into own subtree");

    if (target.children.get(name)) |ex| {
        if (ex == src) return;
        if (ex.is_dir or src.is_dir) return fail(cmd, "already exists");
        _ = target.children.swapRemove(name);
    }

    if (is_move) {
        _ = src.parent.?.children.swapRemove(src.name);
        src.name = name;
        src.parent = target;
        try target.children.put(g_alloc, name, src);
    } else {
        const copy = try deepCopy(src, target, name);
        try target.children.put(g_alloc, name, copy);
    }
}

fn cmdLs(p: []const u8) !void {
    switch (resolve(p, false)) {
        .ok => |n| {
            if (!n.is_dir) {
                try out.print("{s} {d}\n", .{ n.name, n.size });
                return;
            }
            const kids = try sortedChildren(n);
            for (kids) |c| {
                if (c.is_dir) {
                    try out.print("{s}/\n", .{c.name});
                } else {
                    try out.print("{s} {d}\n", .{ c.name, c.size });
                }
            }
        },
        .err => |e| try fail("ls", e),
        .new => unreachable,
    }
}

fn cmdDu(p: []const u8) !void {
    switch (resolve(p, false)) {
        .ok => |n| try out.print("{d}\n", .{duSum(n)}),
        .err => |e| try fail("du", e),
        .new => unreachable,
    }
}

fn cmdFind(p: []const u8) !void {
    switch (resolve(p, false)) {
        .ok => |n| {
            var list: std.ArrayList(u8) = .empty;
            try appendAbs(&list, n);
            try findRec(n, &list);
        },
        .err => |e| try fail("find", e),
        .new => unreachable,
    }
}

fn takeOpt(rest: *[]const []const u8, opt: []const u8) bool {
    if (rest.len > 0 and std.mem.eql(u8, rest.*[0], opt)) {
        rest.* = rest.*[1..];
        return true;
    }
    return false;
}

fn parseSize(s: []const u8) ?u64 {
    if (s.len == 0 or s.len > 10) return null;
    var v: u64 = 0;
    for (s) |c| {
        if (c < '0' or c > '9') return null;
        v = v * 10 + @as(u64, c - '0');
    }
    if (v > 1000000000) return null;
    return v;
}

fn dispatch(args: []const []const u8) !void {
    const cmd = args[0];
    var rest: []const []const u8 = args[1..];

    if (std.mem.eql(u8, cmd, "pwd")) {
        if (rest.len != 0) return fail(cmd, "usage");
        var list: std.ArrayList(u8) = .empty;
        try appendAbs(&list, cwd);
        if (list.items.len == 0) {
            try out.writeAll("/\n");
        } else {
            try out.writeAll(list.items);
            try out.writeAll("\n");
        }
    } else if (std.mem.eql(u8, cmd, "cd")) {
        if (rest.len != 1) return fail(cmd, "usage");
        if (!validPath(rest[0])) return fail(cmd, "invalid path");
        switch (resolve(rest[0], false)) {
            .ok => |n| {
                if (!n.is_dir) return fail(cmd, "not a directory");
                cwd = n;
            },
            .err => |e| return fail(cmd, e),
            .new => unreachable,
        }
    } else if (std.mem.eql(u8, cmd, "mkdir")) {
        const p = takeOpt(&rest, "-p");
        if (rest.len != 1) return fail(cmd, "usage");
        if (!validPath(rest[0])) return fail(cmd, "invalid path");
        if (p) {
            try mkdirP(rest[0]);
        } else {
            try mkdirPlain(rest[0]);
        }
    } else if (std.mem.eql(u8, cmd, "touch")) {
        if (rest.len != 2) return fail(cmd, "usage");
        if (!validPath(rest[0])) return fail(cmd, "invalid path");
        const size = parseSize(rest[1]) orelse return fail(cmd, "invalid size");
        switch (resolve(rest[0], true)) {
            .ok => |n| {
                if (n.is_dir) return fail(cmd, "is a directory");
                n.size = size;
            },
            .err => |e| return fail(cmd, e),
            .new => |nw| {
                if (nw.trailing) return fail(cmd, "no such file or directory");
                const nd = try newNode(nw.name, nw.parent, false, size);
                try nw.parent.children.put(g_alloc, nw.name, nd);
            },
        }
    } else if (std.mem.eql(u8, cmd, "rm")) {
        const r = takeOpt(&rest, "-r");
        if (rest.len != 1) return fail(cmd, "usage");
        if (!validPath(rest[0])) return fail(cmd, "invalid path");
        switch (resolve(rest[0], false)) {
            .ok => |n| {
                if (!n.is_dir) {
                    removeNode(n);
                } else if (!r) {
                    return fail(cmd, "is a directory");
                } else if (isWithin(cwd, n)) {
                    return fail(cmd, "busy");
                } else {
                    removeNode(n);
                }
            },
            .err => |e| return fail(cmd, e),
            .new => unreachable,
        }
    } else if (std.mem.eql(u8, cmd, "mv")) {
        if (rest.len != 2) return fail(cmd, "usage");
        if (!allValid(rest)) return fail(cmd, "invalid path");
        try transfer(cmd, rest[0], rest[1], true, false);
    } else if (std.mem.eql(u8, cmd, "cp")) {
        const r = takeOpt(&rest, "-r");
        if (rest.len != 2) return fail(cmd, "usage");
        if (!allValid(rest)) return fail(cmd, "invalid path");
        try transfer(cmd, rest[0], rest[1], false, r);
    } else if (std.mem.eql(u8, cmd, "ls")) {
        if (rest.len > 1) return fail(cmd, "usage");
        if (!allValid(rest)) return fail(cmd, "invalid path");
        const p: []const u8 = if (rest.len == 1) rest[0] else ".";
        try cmdLs(p);
    } else if (std.mem.eql(u8, cmd, "du")) {
        if (rest.len > 1) return fail(cmd, "usage");
        if (!allValid(rest)) return fail(cmd, "invalid path");
        const p: []const u8 = if (rest.len == 1) rest[0] else ".";
        try cmdDu(p);
    } else if (std.mem.eql(u8, cmd, "find")) {
        if (rest.len > 1) return fail(cmd, "usage");
        if (!allValid(rest)) return fail(cmd, "invalid path");
        const p: []const u8 = if (rest.len == 1) rest[0] else ".";
        try cmdFind(p);
    } else {
        return fail(cmd, "unknown command");
    }
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    g_alloc = init.arena.allocator();

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(g_alloc, .unlimited);

    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    out = &fw.interface;

    root = try newNode("", null, true, 0);
    cwd = root;

    var toks: [4100][]const u8 = undefined;
    var lines = std.mem.splitScalar(u8, input, '\n');
    while (lines.next()) |raw| {
        var ti = std.mem.tokenizeAny(u8, raw, " \t\r");
        var n: usize = 0;
        while (ti.next()) |t| {
            toks[n] = t;
            n += 1;
        }
        if (n == 0) continue;
        try dispatch(toks[0..n]);
    }
    try out.flush();
}
```