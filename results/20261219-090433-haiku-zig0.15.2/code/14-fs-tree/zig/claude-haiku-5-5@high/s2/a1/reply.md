```zig
const std = @import("std");
const Allocator = std.mem.Allocator;
const E = Allocator.Error;

var gpa_state: std.heap.GeneralPurposeAllocator(.{}) = .{};

fn gpa() Allocator {
    return gpa_state.allocator();
}

const Node = struct {
    name: []const u8,
    is_dir: bool,
    size: u64,
    parent: ?*Node,
    children: std.StringHashMap(*Node),
};

const Kind = enum { ok, new, fail };

const Res = struct {
    kind: Kind,
    node: *Node,
    name: []const u8,
    trailing: bool,
    reason: []const u8,
};

var root: *Node = undefined;
var cwd: *Node = undefined;
var out: std.ArrayList(u8) = .empty;

fn eq(a: []const u8, b: []const u8) bool {
    return std.mem.eql(u8, a, b);
}

fn newNode(name: []const u8, is_dir: bool, size: u64, parent: ?*Node) E!*Node {
    const n = try gpa().create(Node);
    n.* = .{
        .name = name,
        .is_dir = is_dir,
        .size = size,
        .parent = parent,
        .children = std.StringHashMap(*Node).init(gpa()),
    };
    return n;
}

fn freeTree(n: *Node) void {
    if (n.is_dir) {
        var it = n.children.valueIterator();
        while (it.next()) |v| freeTree(v.*);
    }
    n.children.deinit();
    gpa().destroy(n);
}

fn removeNode(n: *Node) void {
    if (n.parent) |p| _ = p.children.remove(n.name);
    freeTree(n);
}

fn deepCopy(src: *Node, name: []const u8, parent: *Node) E!*Node {
    const c = try newNode(name, src.is_dir, src.size, parent);
    if (src.is_dir) {
        var it = src.children.valueIterator();
        while (it.next()) |v| {
            const cc = try deepCopy(v.*, v.*.name, c);
            try c.children.put(cc.name, cc);
        }
    }
    return c;
}

fn emit(s: []const u8) E!void {
    try out.appendSlice(gpa(), s);
}

fn emitNum(n: u64) E!void {
    var buf: [32]u8 = undefined;
    const s = std.fmt.bufPrint(&buf, "{d}", .{n}) catch unreachable;
    try emit(s);
}

fn failMsg(cmd: []const u8, reason: []const u8) E!void {
    try emit("error: ");
    try emit(cmd);
    try emit(": ");
    try emit(reason);
    try emit("\n");
}

fn writePath(n: *Node) E!void {
    const p = n.parent orelse return;
    try writePath(p);
    try emit("/");
    try emit(n.name);
}

fn emitPath(n: *Node, slash: bool) E!void {
    if (n.parent == null) {
        try emit("/");
    } else {
        try writePath(n);
        if (slash and n.is_dir) try emit("/");
    }
    try emit("\n");
}

fn nextComp(it: anytype) ?[]const u8 {
    while (it.next()) |s| {
        if (s.len > 0) return s;
    }
    return null;
}

fn validName(s: []const u8) bool {
    if (s.len < 1 or s.len > 32) return false;
    if (s[0] == '-') return false;
    if (eq(s, ".") or eq(s, "..")) return false;
    for (s) |ch| {
        const ok = (ch >= 'A' and ch <= 'Z') or (ch >= 'a' and ch <= 'z') or
            (ch >= '0' and ch <= '9') or ch == '.' or ch == '_' or ch == '-';
        if (!ok) return false;
    }
    return true;
}

fn validPath(p: []const u8) bool {
    var it = std.mem.splitScalar(u8, p, '/');
    while (nextComp(&it)) |c| {
        if (!(eq(c, ".") or eq(c, "..") or validName(c))) return false;
    }
    return true;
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

fn failRes(reason: []const u8) Res {
    return .{ .kind = .fail, .node = root, .name = "", .trailing = false, .reason = reason };
}

fn resolve(p: []const u8) Res {
    const trailing = p.len > 0 and p[p.len - 1] == '/';
    var cur: *Node = if (p.len > 0 and p[0] == '/') root else cwd;
    var it = std.mem.splitScalar(u8, p, '/');
    while (nextComp(&it)) |c| {
        if (!cur.is_dir) return failRes("not a directory");
        if (eq(c, ".")) continue;
        if (eq(c, "..")) {
            cur = cur.parent orelse cur;
            continue;
        }
        if (cur.children.get(c)) |ch| {
            cur = ch;
            continue;
        }
        var peek = it;
        if (nextComp(&peek) == null) {
            return .{ .kind = .new, .node = cur, .name = c, .trailing = trailing, .reason = "" };
        }
        return failRes("no such file or directory");
    }
    if (trailing and !cur.is_dir) return failRes("not a directory");
    return .{ .kind = .ok, .node = cur, .name = "", .trailing = trailing, .reason = "" };
}

fn resolveReport(cmd: []const u8, p: []const u8) E!?*Node {
    const r = resolve(p);
    switch (r.kind) {
        .ok => return r.node,
        .new => {
            try failMsg(cmd, "no such file or directory");
            return null;
        },
        .fail => {
            try failMsg(cmd, r.reason);
            return null;
        },
    }
}

fn lessNode(_: void, a: *Node, b: *Node) bool {
    return std.mem.lessThan(u8, a.name, b.name);
}

fn sortedChildren(n: *Node) E![]*Node {
    var list: std.ArrayList(*Node) = .empty;
    errdefer list.deinit(gpa());
    var it = n.children.valueIterator();
    while (it.next()) |v| try list.append(gpa(), v.*);
    std.mem.sort(*Node, list.items, {}, lessNode);
    return list.toOwnedSlice(gpa());
}

fn sumSize(n: *Node) u64 {
    if (!n.is_dir) return n.size;
    var s: u64 = 0;
    var it = n.children.valueIterator();
    while (it.next()) |v| s += sumSize(v.*);
    return s;
}

fn visit(n: *Node) E!void {
    try emitPath(n, true);
    if (n.is_dir) {
        const ch = try sortedChildren(n);
        defer gpa().free(ch);
        for (ch) |c| try visit(c);
    }
}

fn isAncestorOrSelf(n: *Node) bool {
    var x: ?*Node = cwd;
    while (x) |xx| {
        if (xx == n) return true;
        x = xx.parent;
    }
    return false;
}

fn cmdMkdir(cmd: []const u8, args: []const []const u8) E!void {
    var a = args;
    var popt = false;
    if (a.len > 0 and eq(a[0], "-p")) {
        popt = true;
        a = a[1..];
    }
    if (a.len != 1) return failMsg(cmd, "usage");
    if (!validPath(a[0])) return failMsg(cmd, "invalid path");
    if (popt) {
        var cur: *Node = if (a[0].len > 0 and a[0][0] == '/') root else cwd;
        var it = std.mem.splitScalar(u8, a[0], '/');
        while (nextComp(&it)) |c| {
            if (!cur.is_dir) return failMsg(cmd, "not a directory");
            if (eq(c, ".")) continue;
            if (eq(c, "..")) {
                cur = cur.parent orelse cur;
                continue;
            }
            if (cur.children.get(c)) |ch| {
                if (!ch.is_dir) return failMsg(cmd, "not a directory");
                cur = ch;
                continue;
            }
            const nn = try newNode(c, true, 0, cur);
            try cur.children.put(c, nn);
            cur = nn;
        }
        return;
    }
    const r = resolve(a[0]);
    switch (r.kind) {
        .fail => return failMsg(cmd, r.reason),
        .ok => return failMsg(cmd, "already exists"),
        .new => {
            const d = try newNode(r.name, true, 0, r.node);
            try r.node.children.put(r.name, d);
        },
    }
}

fn cmdTouch(cmd: []const u8, args: []const []const u8) E!void {
    if (args.len != 2) return failMsg(cmd, "usage");
    if (!validPath(args[0])) return failMsg(cmd, "invalid path");
    const size = parseSize(args[1]) orelse return failMsg(cmd, "invalid size");
    const r = resolve(args[0]);
    switch (r.kind) {
        .fail => return failMsg(cmd, r.reason),
        .ok => {
            if (r.node.is_dir) return failMsg(cmd, "is a directory");
            r.node.size = size;
        },
        .new => {
            if (r.trailing) return failMsg(cmd, "no such file or directory");
            const f = try newNode(r.name, false, size, r.node);
            try r.node.children.put(r.name, f);
        },
    }
}

fn cmdRm(cmd: []const u8, args: []const []const u8) E!void {
    var a = args;
    var rec = false;
    if (a.len > 0 and eq(a[0], "-r")) {
        rec = true;
        a = a[1..];
    }
    if (a.len != 1) return failMsg(cmd, "usage");
    if (!validPath(a[0])) return failMsg(cmd, "invalid path");
    const node = (try resolveReport(cmd, a[0])) orelse return;
    if (!rec) {
        if (node.is_dir) return failMsg(cmd, "is a directory");
        removeNode(node);
    } else {
        if (node.is_dir and isAncestorOrSelf(node)) return failMsg(cmd, "busy");
        removeNode(node);
    }
}

fn cmdCopyMove(cmd: []const u8, args: []const []const u8) E!void {
    const is_cp = eq(cmd, "cp");
    var a = args;
    var rec = false;
    if (is_cp and a.len > 0 and eq(a[0], "-r")) {
        rec = true;
        a = a[1..];
    }
    if (a.len != 2) return failMsg(cmd, "usage");
    if (!validPath(a[0]) or !validPath(a[1])) return failMsg(cmd, "invalid path");
    const src = (try resolveReport(cmd, a[0])) orelse return;
    if (is_cp and !rec and src.is_dir) return failMsg(cmd, "is a directory");
    const r = resolve(a[1]);
    var t: *Node = undefined;
    var nm: []const u8 = undefined;
    switch (r.kind) {
        .fail => return failMsg(cmd, r.reason),
        .new => {
            if (r.trailing) return failMsg(cmd, "no such file or directory");
            t = r.node;
            nm = r.name;
        },
        .ok => {
            if (r.node.is_dir) {
                t = r.node;
                nm = src.name;
            } else {
                t = r.node.parent.?;
                nm = r.node.name;
            }
        },
    }
    if (src.is_dir) {
        var x: ?*Node = t;
        while (x) |xx| {
            if (xx == src) return failMsg(cmd, "into own subtree");
            x = xx.parent;
        }
    }
    if (t.children.get(nm)) |e| {
        if (e == src) return;
        if (e.is_dir or src.is_dir) return failMsg(cmd, "already exists");
        removeNode(e);
    }
    if (is_cp) {
        const c = try deepCopy(src, nm, t);
        try t.children.put(nm, c);
    } else {
        _ = src.parent.?.children.remove(src.name);
        src.name = nm;
        src.parent = t;
        try t.children.put(nm, src);
    }
}

fn cmdLs(cmd: []const u8, args: []const []const u8) E!void {
    if (args.len > 1) return failMsg(cmd, "usage");
    if (args.len == 1 and !validPath(args[0])) return failMsg(cmd, "invalid path");
    const p: []const u8 = if (args.len == 1) args[0] else ".";
    const node = (try resolveReport(cmd, p)) orelse return;
    if (!node.is_dir) {
        try emit(node.name);
        try emit(" ");
        try emitNum(node.size);
        try emit("\n");
        return;
    }
    const ch = try sortedChildren(node);
    defer gpa().free(ch);
    for (ch) |c| {
        try emit(c.name);
        if (c.is_dir) {
            try emit("/");
        } else {
            try emit(" ");
            try emitNum(c.size);
        }
        try emit("\n");
    }
}

fn cmdDu(cmd: []const u8, args: []const []const u8) E!void {
    if (args.len > 1) return failMsg(cmd, "usage");
    if (args.len == 1 and !validPath(args[0])) return failMsg(cmd, "invalid path");
    const p: []const u8 = if (args.len == 1) args[0] else ".";
    const node = (try resolveReport(cmd, p)) orelse return;
    try emitNum(sumSize(node));
    try emit("\n");
}

fn cmdFind(cmd: []const u8, args: []const []const u8) E!void {
    if (args.len > 1) return failMsg(cmd, "usage");
    if (args.len == 1 and !validPath(args[0])) return failMsg(cmd, "invalid path");
    const p: []const u8 = if (args.len == 1) args[0] else ".";
    const node = (try resolveReport(cmd, p)) orelse return;
    try visit(node);
}

fn runLine(tokens: []const []const u8) E!void {
    const cmd = tokens[0];
    const args = tokens[1..];
    if (eq(cmd, "pwd")) {
        if (args.len != 0) return failMsg(cmd, "usage");
        try emitPath(cwd, false);
    } else if (eq(cmd, "cd")) {
        if (args.len != 1) return failMsg(cmd, "usage");
        if (!validPath(args[0])) return failMsg(cmd, "invalid path");
        const node = (try resolveReport(cmd, args[0])) orelse return;
        if (!node.is_dir) return failMsg(cmd, "not a directory");
        cwd = node;
    } else if (eq(cmd, "mkdir")) {
        try cmdMkdir(cmd, args);
    } else if (eq(cmd, "touch")) {
        try cmdTouch(cmd, args);
    } else if (eq(cmd, "rm")) {
        try cmdRm(cmd, args);
    } else if (eq(cmd, "mv") or eq(cmd, "cp")) {
        try cmdCopyMove(cmd, args);
    } else if (eq(cmd, "ls")) {
        try cmdLs(cmd, args);
    } else if (eq(cmd, "du")) {
        try cmdDu(cmd, args);
    } else if (eq(cmd, "find")) {
        try cmdFind(cmd, args);
    } else {
        try failMsg(cmd, "unknown command");
    }
}

pub fn main() !void {
    root = try newNode("", true, 0, null);
    cwd = root;

    var input: std.ArrayList(u8) = .empty;
    const stdin = std.fs.File.stdin();
    var buf: [65536]u8 = undefined;
    while (true) {
        const n = stdin.read(&buf) catch break;
        if (n == 0) break;
        try input.appendSlice(gpa(), buf[0..n]);
    }

    var tokens: std.ArrayList([]const u8) = .empty;
    var lines = std.mem.splitScalar(u8, input.items, '\n');
    while (lines.next()) |line| {
        tokens.clearRetainingCapacity();
        var tk = std.mem.tokenizeAny(u8, line, " \t\r");
        while (tk.next()) |t| try tokens.append(gpa(), t);
        if (tokens.items.len == 0) continue;
        try runLine(tokens.items);
    }

    try std.fs.File.stdout().writeAll(out.items);
}
```