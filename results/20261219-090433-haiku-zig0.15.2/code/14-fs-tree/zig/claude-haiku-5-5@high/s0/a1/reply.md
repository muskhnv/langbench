```zig
const std = @import("std");

const Node = struct {
    name: []const u8,
    is_dir: bool,
    size: u64,
    parent: ?*Node,
    children: std.StringHashMapUnmanaged(*Node),
};

var g_alloc: std.mem.Allocator = undefined;
var g_root: *Node = undefined;
var g_cwd: *Node = undefined;
var w: *std.Io.Writer = undefined;

const NewP = struct { parent: *Node, name: []const u8, trailing: bool };
const Res = union(enum) { entry: *Node, new: NewP, err: []const u8 };

fn eq(a: []const u8, b: []const u8) bool {
    return std.mem.eql(u8, a, b);
}

fn newNode(name: []const u8, is_dir: bool, size: u64, parent: ?*Node) !*Node {
    const n = try g_alloc.create(Node);
    n.* = .{ .name = name, .is_dir = is_dir, .size = size, .parent = parent, .children = .empty };
    return n;
}

fn addChild(parent: *Node, child: *Node) !void {
    try parent.children.put(g_alloc, child.name, child);
}

fn isNameChar(c: u8) bool {
    return std.ascii.isAlphanumeric(c) or c == '.' or c == '_' or c == '-';
}

fn isName(s: []const u8) bool {
    if (s.len == 0 or s.len > 32) return false;
    if (s[0] == '-') return false;
    for (s) |c| {
        if (!isNameChar(c)) return false;
    }
    return true;
}

fn validPath(p: []const u8) bool {
    var it = std.mem.tokenizeScalar(u8, p, '/');
    while (it.next()) |c| {
        if (eq(c, ".") or eq(c, "..")) continue;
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

fn resolve(path: []const u8, allow_new: bool) Res {
    var cur: *Node = if (path.len > 0 and path[0] == '/') g_root else g_cwd;
    const trailing = path.len > 0 and path[path.len - 1] == '/';
    var it = std.mem.tokenizeScalar(u8, path, '/');
    while (it.next()) |comp| {
        const is_last = it.peek() == null;
        if (!cur.is_dir) return .{ .err = "not a directory" };
        if (eq(comp, ".")) continue;
        if (eq(comp, "..")) {
            if (cur.parent) |p| cur = p;
            continue;
        }
        if (cur.children.get(comp)) |child| {
            cur = child;
            continue;
        }
        if (is_last and allow_new) {
            return .{ .new = .{ .parent = cur, .name = comp, .trailing = trailing } };
        }
        return .{ .err = "no such file or directory" };
    }
    if (!cur.is_dir and trailing) return .{ .err = "not a directory" };
    return .{ .entry = cur };
}

fn printErr(cmd: []const u8, reason: []const u8) !void {
    try w.print("error: {s}: {s}\n", .{ cmd, reason });
}

fn absPath(n: *Node) ![]const u8 {
    if (n.parent == null) return "/";
    var len: usize = 0;
    var c: *Node = n;
    while (c.parent) |p| {
        len += 1 + c.name.len;
        c = p;
    }
    const buf = try g_alloc.alloc(u8, len);
    var pos: usize = len;
    c = n;
    while (c.parent) |p| {
        pos -= c.name.len;
        @memcpy(buf[pos .. pos + c.name.len], c.name);
        pos -= 1;
        buf[pos] = '/';
        c = p;
    }
    return buf;
}

fn lessByName(_: void, a: *Node, b: *Node) bool {
    return std.mem.lessThan(u8, a.name, b.name);
}

fn sortedChildren(n: *Node) ![]*Node {
    const arr = try g_alloc.alloc(*Node, n.children.count());
    var i: usize = 0;
    var it = n.children.valueIterator();
    while (it.next()) |v| {
        arr[i] = v.*;
        i += 1;
    }
    std.mem.sort(*Node, arr, {}, lessByName);
    return arr;
}

fn duRec(n: *Node) u64 {
    if (!n.is_dir) return n.size;
    var total: u64 = 0;
    var it = n.children.valueIterator();
    while (it.next()) |v| {
        total += duRec(v.*);
    }
    return total;
}

fn findRec(n: *Node) anyerror!void {
    const p = try absPath(n);
    try w.writeAll(p);
    if (n.is_dir and n.parent != null) try w.writeAll("/");
    try w.writeAll("\n");
    if (n.is_dir) {
        const ch = try sortedChildren(n);
        for (ch) |c| {
            try findRec(c);
        }
    }
}

fn copyTree(src: *Node, name: []const u8, parent: ?*Node) anyerror!*Node {
    const n = try newNode(name, src.is_dir, src.size, parent);
    if (src.is_dir) {
        var it = src.children.valueIterator();
        while (it.next()) |v| {
            const child = v.*;
            const c = try copyTree(child, child.name, n);
            try addChild(n, c);
        }
    }
    return n;
}

fn within(t: *Node, anc: *Node) bool {
    var c: ?*Node = t;
    while (c) |x| {
        if (x == anc) return true;
        c = x.parent;
    }
    return false;
}

fn mkdirP(path: []const u8) !?[]const u8 {
    var cur: *Node = if (path.len > 0 and path[0] == '/') g_root else g_cwd;
    var it = std.mem.tokenizeScalar(u8, path, '/');
    while (it.next()) |comp| {
        if (!cur.is_dir) return "not a directory";
        if (eq(comp, ".")) continue;
        if (eq(comp, "..")) {
            if (cur.parent) |p| cur = p;
            continue;
        }
        if (cur.children.get(comp)) |c| {
            cur = c;
        } else {
            const d = try newNode(comp, true, 0, cur);
            try addChild(cur, d);
            cur = d;
        }
    }
    if (!cur.is_dir) return "not a directory";
    return null;
}

fn mvcp(cmd: []const u8, is_mv: bool, r: bool, src: []const u8, dst: []const u8) !void {
    const sn: *Node = switch (resolve(src, false)) {
        .entry => |n| n,
        .err => |e| {
            try printErr(cmd, e);
            return;
        },
        .new => unreachable,
    };
    if (!is_mv and !r and sn.is_dir) {
        return printErr(cmd, "is a directory");
    }
    var T: *Node = undefined;
    var N: []const u8 = undefined;
    switch (resolve(dst, true)) {
        .err => |e| return printErr(cmd, e),
        .entry => |dn| {
            if (dn.is_dir) {
                T = dn;
                N = sn.name;
            } else {
                T = dn.parent.?;
                N = dn.name;
            }
        },
        .new => |nw| {
            if (nw.trailing) return printErr(cmd, "no such file or directory");
            T = nw.parent;
            N = nw.name;
        },
    }
    if (sn.is_dir and within(T, sn)) {
        return printErr(cmd, "into own subtree");
    }
    if (T.children.get(N)) |e| {
        if (e == sn) return;
        if (e.is_dir or sn.is_dir) return printErr(cmd, "already exists");
    }
    if (is_mv) {
        _ = sn.parent.?.children.remove(sn.name);
        _ = T.children.remove(N);
        sn.name = N;
        sn.parent = T;
        try addChild(T, sn);
    } else {
        const c = try copyTree(sn, N, T);
        _ = T.children.remove(N);
        try addChild(T, c);
    }
}

fn exec(cmd: []const u8, args: []const []const u8) !void {
    const names = [_][]const u8{ "pwd", "cd", "mkdir", "touch", "rm", "mv", "cp", "ls", "du", "find" };
    var known = false;
    for (names) |nm| {
        if (eq(nm, cmd)) known = true;
    }
    if (!known) return printErr(cmd, "unknown command");

    var opt_name: ?[]const u8 = null;
    if (eq(cmd, "mkdir")) {
        opt_name = "-p";
    } else if (eq(cmd, "rm") or eq(cmd, "cp")) {
        opt_name = "-r";
    }
    var rest: []const []const u8 = args;
    var has_opt = false;
    if (opt_name) |o| {
        if (args.len > 0 and eq(args[0], o)) {
            has_opt = true;
            rest = args[1..];
        }
    }

    var min_a: usize = 0;
    var max_a: usize = 0;
    if (eq(cmd, "pwd")) {
        min_a = 0;
        max_a = 0;
    } else if (eq(cmd, "cd")) {
        min_a = 1;
        max_a = 1;
    } else if (eq(cmd, "mkdir")) {
        min_a = 1;
        max_a = 1;
    } else if (eq(cmd, "touch")) {
        min_a = 2;
        max_a = 2;
    } else if (eq(cmd, "rm")) {
        min_a = 1;
        max_a = 1;
    } else if (eq(cmd, "mv") or eq(cmd, "cp")) {
        min_a = 2;
        max_a = 2;
    } else {
        min_a = 0;
        max_a = 1;
    }
    if (rest.len < min_a or rest.len > max_a) return printErr(cmd, "usage");

    if (eq(cmd, "touch")) {
        if (!validPath(rest[0])) return printErr(cmd, "invalid path");
        if (parseSize(rest[1]) == null) return printErr(cmd, "invalid size");
    } else {
        for (rest) |a| {
            if (!validPath(a)) return printErr(cmd, "invalid path");
        }
    }

    if (eq(cmd, "pwd")) {
        const p = try absPath(g_cwd);
        try w.print("{s}\n", .{p});
        return;
    }
    if (eq(cmd, "cd")) {
        switch (resolve(rest[0], false)) {
            .entry => |n| {
                if (n.is_dir) {
                    g_cwd = n;
                } else {
                    try printErr(cmd, "not a directory");
                }
            },
            .err => |e| try printErr(cmd, e),
            .new => {},
        }
        return;
    }
    if (eq(cmd, "mkdir")) {
        if (has_opt) {
            if (try mkdirP(rest[0])) |reason| {
                try printErr(cmd, reason);
            }
            return;
        }
        switch (resolve(rest[0], true)) {
            .err => |e| try printErr(cmd, e),
            .entry => try printErr(cmd, "already exists"),
            .new => |nw| {
                const d = try newNode(nw.name, true, 0, nw.parent);
                try addChild(nw.parent, d);
            },
        }
        return;
    }
    if (eq(cmd, "touch")) {
        const size = parseSize(rest[1]).?;
        switch (resolve(rest[0], true)) {
            .err => |e| try printErr(cmd, e),
            .entry => |n| {
                if (n.is_dir) {
                    try printErr(cmd, "is a directory");
                } else {
                    n.size = size;
                }
            },
            .new => |nw| {
                if (nw.trailing) {
                    try printErr(cmd, "no such file or directory");
                } else {
                    const f = try newNode(nw.name, false, size, nw.parent);
                    try addChild(nw.parent, f);
                }
            },
        }
        return;
    }
    if (eq(cmd, "rm")) {
        switch (resolve(rest[0], false)) {
            .err => |e| try printErr(cmd, e),
            .entry => |n| {
                if (n.is_dir and !has_opt) {
                    try printErr(cmd, "is a directory");
                } else if (n.is_dir and within(g_cwd, n)) {
                    try printErr(cmd, "busy");
                } else {
                    _ = n.parent.?.children.remove(n.name);
                }
            },
            .new => {},
        }
        return;
    }
    if (eq(cmd, "mv")) {
        try mvcp(cmd, true, false, rest[0], rest[1]);
        return;
    }
    if (eq(cmd, "cp")) {
        try mvcp(cmd, false, has_opt, rest[0], rest[1]);
        return;
    }
    if (eq(cmd, "ls")) {
        const path: []const u8 = if (rest.len > 0) rest[0] else ".";
        switch (resolve(path, false)) {
            .err => |e| try printErr(cmd, e),
            .entry => |n| {
                if (n.is_dir) {
                    const ch = try sortedChildren(n);
                    for (ch) |c| {
                        if (c.is_dir) {
                            try w.print("{s}/\n", .{c.name});
                        } else {
                            try w.print("{s} {d}\n", .{ c.name, c.size });
                        }
                    }
                } else {
                    try w.print("{s} {d}\n", .{ n.name, n.size });
                }
            },
            .new => {},
        }
        return;
    }
    if (eq(cmd, "du")) {
        const path: []const u8 = if (rest.len > 0) rest[0] else ".";
        switch (resolve(path, false)) {
            .err => |e| try printErr(cmd, e),
            .entry => |n| try w.print("{d}\n", .{duRec(n)}),
            .new => {},
        }
        return;
    }
    if (eq(cmd, "find")) {
        const path: []const u8 = if (rest.len > 0) rest[0] else ".";
        switch (resolve(path, false)) {
            .err => |e| try printErr(cmd, e),
            .entry => |n| try findRec(n),
            .new => {},
        }
        return;
    }
}

pub fn main() !void {
    var arena = std.heap.ArenaAllocator.init(std.heap.page_allocator);
    defer arena.deinit();
    g_alloc = arena.allocator();

    var stdout_buf: [1 << 16]u8 = undefined;
    var stdout_writer = std.fs.File.stdout().writer(&stdout_buf);
    w = &stdout_writer.interface;
    defer w.flush() catch {};

    var input: std.ArrayList(u8) = .empty;
    var rbuf: [65536]u8 = undefined;
    while (true) {
        const n = try std.posix.read(std.posix.STDIN_FILENO, &rbuf);
        if (n == 0) break;
        try input.appendSlice(g_alloc, rbuf[0..n]);
    }

    g_root = try newNode("", true, 0, null);
    g_cwd = g_root;

    var toks: std.ArrayList([]const u8) = .empty;
    var lines = std.mem.splitScalar(u8, input.items, '\n');
    while (lines.next()) |raw| {
        const line = std.mem.trimRight(u8, raw, "\r");
        toks.clearRetainingCapacity();
        var ti = std.mem.tokenizeAny(u8, line, " \t");
        while (ti.next()) |t| {
            try toks.append(g_alloc, t);
        }
        if (toks.items.len == 0) continue;
        try exec(toks.items[0], toks.items[1..]);
    }
}
```