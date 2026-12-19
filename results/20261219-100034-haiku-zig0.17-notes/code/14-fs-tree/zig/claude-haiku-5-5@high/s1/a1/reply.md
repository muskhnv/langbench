```zig
const std = @import("std");

const gpa = std.heap.smp_allocator;

const Node = struct {
    name: []const u8,
    parent: u32,
    is_dir: bool,
    size: u64,
    children: std.array_hash_map.String(u32),
};

const NewPath = struct { parent: u32, name: []const u8 };
const Target = union(enum) { found: u32, newp: NewPath };
const ResErr = error{ NotDir, NoSuch };

const Cmd = enum { pwd, cd, mkdir, touch, rm, mv, cp, ls, du, find };

var nodes: std.ArrayList(Node) = .empty;
var free_list: std.ArrayList(u32) = .empty;
var cwd: u32 = 0;
var out_w: *std.Io.Writer = undefined;

fn fail(cmd: []const u8, reason: []const u8) !void {
    try out_w.print("error: {s}: {s}\n", .{ cmd, reason });
}

fn errText(e: ResErr) []const u8 {
    return switch (e) {
        error.NotDir => "not a directory",
        error.NoSuch => "no such file or directory",
    };
}

fn validName(s: []const u8) bool {
    if (s.len == 0 or s.len > 32) return false;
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
    while (it.next()) |comp| {
        if (std.mem.eql(u8, comp, ".") or std.mem.eql(u8, comp, "..")) continue;
        if (!validName(comp)) return false;
    }
    return true;
}

fn parseSize(s: []const u8) ?u64 {
    if (s.len == 0 or s.len > 10) return null;
    var v: u64 = 0;
    for (s) |c| {
        if (c < '0' or c > '9') return null;
        v = v * 10 + (c - '0');
    }
    if (v > 1_000_000_000) return null;
    return v;
}

fn hasTrailingSlash(p: []const u8) bool {
    return p.len > 0 and p[p.len - 1] == '/';
}

fn resolve(path: []const u8) ResErr!Target {
    const trailing = hasTrailingSlash(path);
    var cur: u32 = if (path.len > 0 and path[0] == '/') 0 else cwd;
    var it = std.mem.tokenizeScalar(u8, path, '/');
    var pending: ?[]const u8 = it.next();
    while (pending) |comp| {
        const nxt = it.next();
        const last = nxt == null;
        if (!nodes.items[cur].is_dir) return error.NotDir;
        if (std.mem.eql(u8, comp, ".")) {
            // stay
        } else if (std.mem.eql(u8, comp, "..")) {
            cur = nodes.items[cur].parent;
        } else if (nodes.items[cur].children.get(comp)) |c| {
            cur = c;
        } else if (last) {
            return .{ .newp = .{ .parent = cur, .name = comp } };
        } else {
            return error.NoSuch;
        }
        pending = nxt;
    }
    if (trailing and !nodes.items[cur].is_dir) return error.NotDir;
    return .{ .found = cur };
}

fn resolveExisting(path: []const u8) ResErr!u32 {
    const t = try resolve(path);
    return switch (t) {
        .found => |f| f,
        .newp => error.NoSuch,
    };
}

fn addChild(parent: u32, name: []const u8, is_dir: bool, size: u64) !u32 {
    const owned = try gpa.dupe(u8, name);
    errdefer gpa.free(owned);
    const node = Node{
        .name = owned,
        .parent = parent,
        .is_dir = is_dir,
        .size = size,
        .children = .empty,
    };
    var idx: u32 = undefined;
    if (free_list.pop()) |f| {
        idx = f;
        nodes.items[idx] = node;
    } else {
        try nodes.append(gpa, node);
        idx = @intCast(nodes.items.len - 1);
    }
    try nodes.items[parent].children.put(gpa, owned, idx);
    return idx;
}

fn freeSubtree(idx: u32) !void {
    if (nodes.items[idx].is_dir) {
        const cnt = nodes.items[idx].children.count();
        var i: usize = 0;
        while (i < cnt) : (i += 1) {
            const c = nodes.items[idx].children.values()[i];
            try freeSubtree(c);
        }
        nodes.items[idx].children.deinit(gpa);
    }
    gpa.free(nodes.items[idx].name);
    try free_list.append(gpa, idx);
}

fn removeNode(idx: u32) !void {
    const p = nodes.items[idx].parent;
    _ = nodes.items[p].children.swapRemove(nodes.items[idx].name);
    try freeSubtree(idx);
}

fn copyTree(src: u32, parent: u32, name: []const u8) !u32 {
    const is_dir = nodes.items[src].is_dir;
    const size = nodes.items[src].size;
    const new = try addChild(parent, name, is_dir, size);
    if (is_dir) {
        const cnt = nodes.items[src].children.count();
        var i: usize = 0;
        while (i < cnt) : (i += 1) {
            const c = nodes.items[src].children.values()[i];
            _ = try copyTree(c, new, nodes.items[c].name);
        }
    }
    return new;
}

fn isWithin(t: u32, anc: u32) bool {
    var c = t;
    while (true) {
        if (c == anc) return true;
        if (c == 0) return false;
        c = nodes.items[c].parent;
    }
}

fn absInto(buf: *std.ArrayList(u8), idx: u32) !void {
    if (idx == 0) {
        try buf.append(gpa, '/');
        return;
    }
    var chain: [256]u32 = undefined;
    var k: usize = 0;
    var c = idx;
    while (c != 0) : (c = nodes.items[c].parent) {
        chain[k] = c;
        k += 1;
    }
    while (k > 0) {
        k -= 1;
        try buf.append(gpa, '/');
        try buf.appendSlice(gpa, nodes.items[chain[k]].name);
    }
}

fn lessByName(_: void, a: u32, b: u32) bool {
    return std.mem.lessThan(u8, nodes.items[a].name, nodes.items[b].name);
}

fn sortedChildren(idx: u32) !std.ArrayList(u32) {
    var list: std.ArrayList(u32) = .empty;
    errdefer list.deinit(gpa);
    for (nodes.items[idx].children.values()) |c| {
        try list.append(gpa, c);
    }
    std.mem.sort(u32, list.items, {}, lessByName);
    return list;
}

fn duSum(idx: u32) u64 {
    if (!nodes.items[idx].is_dir) return nodes.items[idx].size;
    var s: u64 = 0;
    for (nodes.items[idx].children.values()) |c| {
        s += duSum(c);
    }
    return s;
}

fn findRec(idx: u32, buf: *std.ArrayList(u8)) !void {
    try out_w.writeAll(buf.items);
    if (nodes.items[idx].is_dir and idx != 0) try out_w.writeByte('/');
    try out_w.writeByte('\n');
    if (!nodes.items[idx].is_dir) return;
    var list = try sortedChildren(idx);
    defer list.deinit(gpa);
    for (list.items) |c| {
        const saved = buf.items.len;
        if (idx != 0) try buf.append(gpa, '/');
        try buf.appendSlice(gpa, nodes.items[c].name);
        try findRec(c, buf);
        buf.shrinkRetainingCapacity(saved);
    }
}

fn cmdPwd() !void {
    var buf: std.ArrayList(u8) = .empty;
    defer buf.deinit(gpa);
    try absInto(&buf, cwd);
    try out_w.writeAll(buf.items);
    try out_w.writeByte('\n');
}

fn cmdCd(cmd: []const u8, p: []const u8) !void {
    const f = resolveExisting(p) catch |e| return fail(cmd, errText(e));
    if (!nodes.items[f].is_dir) return fail(cmd, "not a directory");
    cwd = f;
}

fn cmdMkdir(cmd: []const u8, p: []const u8) !void {
    const t = resolve(p) catch |e| return fail(cmd, errText(e));
    switch (t) {
        .found => return fail(cmd, "already exists"),
        .newp => |np| {
            _ = try addChild(np.parent, np.name, true, 0);
        },
    }
}

fn cmdMkdirP(cmd: []const u8, p: []const u8) !void {
    var cur: u32 = if (p.len > 0 and p[0] == '/') 0 else cwd;
    var it = std.mem.tokenizeScalar(u8, p, '/');
    while (it.next()) |comp| {
        if (std.mem.eql(u8, comp, ".")) continue;
        if (std.mem.eql(u8, comp, "..")) {
            cur = nodes.items[cur].parent;
            continue;
        }
        if (nodes.items[cur].children.get(comp)) |c| {
            if (!nodes.items[c].is_dir) return fail(cmd, "not a directory");
            cur = c;
        } else {
            cur = try addChild(cur, comp, true, 0);
        }
    }
}

fn cmdTouch(cmd: []const u8, p: []const u8, size_s: []const u8) !void {
    const sz = parseSize(size_s).?;
    const t = resolve(p) catch |e| return fail(cmd, errText(e));
    switch (t) {
        .found => |f| {
            if (nodes.items[f].is_dir) return fail(cmd, "is a directory");
            nodes.items[f].size = sz;
        },
        .newp => |np| {
            if (hasTrailingSlash(p)) return fail(cmd, "no such file or directory");
            _ = try addChild(np.parent, np.name, false, sz);
        },
    }
}

fn cmdRm(cmd: []const u8, p: []const u8) !void {
    const f = resolveExisting(p) catch |e| return fail(cmd, errText(e));
    if (nodes.items[f].is_dir) return fail(cmd, "is a directory");
    try removeNode(f);
}

fn cmdRmR(cmd: []const u8, p: []const u8) !void {
    const f = resolveExisting(p) catch |e| return fail(cmd, errText(e));
    if (nodes.items[f].is_dir and isWithin(cwd, f)) return fail(cmd, "busy");
    try removeNode(f);
}

fn cmdTransfer(cmd: []const u8, src_p: []const u8, dst_p: []const u8, is_move: bool, recursive: bool) !void {
    const src = resolveExisting(src_p) catch |e| return fail(cmd, errText(e));
    const src_is_dir = nodes.items[src].is_dir;
    if (!is_move and !recursive and src_is_dir) return fail(cmd, "is a directory");
    const t = resolve(dst_p) catch |e| return fail(cmd, errText(e));
    var tdir: u32 = undefined;
    var n_raw: []const u8 = undefined;
    switch (t) {
        .found => |d| {
            if (nodes.items[d].is_dir) {
                tdir = d;
                n_raw = nodes.items[src].name;
            } else {
                tdir = nodes.items[d].parent;
                n_raw = nodes.items[d].name;
            }
        },
        .newp => |np| {
            if (hasTrailingSlash(dst_p)) return fail(cmd, "no such file or directory");
            tdir = np.parent;
            n_raw = np.name;
        },
    }
    const nm = try gpa.dupe(u8, n_raw);
    defer gpa.free(nm);
    if (src_is_dir and isWithin(tdir, src)) return fail(cmd, "into own subtree");
    if (nodes.items[tdir].children.get(nm)) |e| {
        if (e == src) return;
        if (nodes.items[e].is_dir or src_is_dir) return fail(cmd, "already exists");
        try removeNode(e);
    }
    if (is_move) {
        const p = nodes.items[src].parent;
        _ = nodes.items[p].children.swapRemove(nodes.items[src].name);
        const old = nodes.items[src].name;
        nodes.items[src].name = try gpa.dupe(u8, nm);
        gpa.free(old);
        nodes.items[src].parent = tdir;
        try nodes.items[tdir].children.put(gpa, nodes.items[src].name, src);
    } else {
        _ = try copyTree(src, tdir, nm);
    }
}

fn cmdLs(cmd: []const u8, p: []const u8) !void {
    const f = resolveExisting(p) catch |e| return fail(cmd, errText(e));
    if (!nodes.items[f].is_dir) {
        try out_w.print("{s} {d}\n", .{ nodes.items[f].name, nodes.items[f].size });
        return;
    }
    var list = try sortedChildren(f);
    defer list.deinit(gpa);
    for (list.items) |c| {
        if (nodes.items[c].is_dir) {
            try out_w.print("{s}/\n", .{nodes.items[c].name});
        } else {
            try out_w.print("{s} {d}\n", .{ nodes.items[c].name, nodes.items[c].size });
        }
    }
}

fn cmdDu(cmd: []const u8, p: []const u8) !void {
    const f = resolveExisting(p) catch |e| return fail(cmd, errText(e));
    try out_w.print("{d}\n", .{duSum(f)});
}

fn cmdFind(cmd: []const u8, p: []const u8) !void {
    const f = resolveExisting(p) catch |e| return fail(cmd, errText(e));
    var buf: std.ArrayList(u8) = .empty;
    defer buf.deinit(gpa);
    try absInto(&buf, f);
    try findRec(f, &buf);
}

fn runCommand(argv: []const []const u8) !void {
    const name = argv[0];
    const kind = std.meta.stringToEnum(Cmd, name) orelse return fail(name, "unknown command");
    var rest = argv[1..];
    var flag = false;
    switch (kind) {
        .mkdir => {
            if (rest.len > 0 and std.mem.eql(u8, rest[0], "-p")) {
                flag = true;
                rest = rest[1..];
            }
        },
        .rm, .cp => {
            if (rest.len > 0 and std.mem.eql(u8, rest[0], "-r")) {
                flag = true;
                rest = rest[1..];
            }
        },
        else => {},
    }
    const count_ok = switch (kind) {
        .pwd => rest.len == 0,
        .cd, .mkdir, .rm => rest.len == 1,
        .touch, .mv, .cp => rest.len == 2,
        .ls, .du, .find => rest.len <= 1,
    };
    if (!count_ok) return fail(name, "usage");
    const is_touch = kind == .touch;
    for (rest, 0..) |a, i| {
        if (is_touch and i == 1) {
            if (parseSize(a) == null) return fail(name, "invalid size");
        } else if (!validPath(a)) {
            return fail(name, "invalid path");
        }
    }
    switch (kind) {
        .pwd => try cmdPwd(),
        .cd => try cmdCd(name, rest[0]),
        .mkdir => {
            if (flag) {
                try cmdMkdirP(name, rest[0]);
            } else {
                try cmdMkdir(name, rest[0]);
            }
        },
        .touch => try cmdTouch(name, rest[0], rest[1]),
        .rm => {
            if (flag) {
                try cmdRmR(name, rest[0]);
            } else {
                try cmdRm(name, rest[0]);
            }
        },
        .mv => try cmdTransfer(name, rest[0], rest[1], true, false),
        .cp => try cmdTransfer(name, rest[0], rest[1], false, flag),
        .ls => try cmdLs(name, if (rest.len > 0) rest[0] else "."),
        .du => try cmdDu(name, if (rest.len > 0) rest[0] else "."),
        .find => try cmdFind(name, if (rest.len > 0) rest[0] else "."),
    }
}

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(gpa, .unlimited);

    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    out_w = &fw.interface;

    try nodes.append(gpa, .{
        .name = "",
        .parent = 0,
        .is_dir = true,
        .size = 0,
        .children = .empty,
    });

    var tokens: std.ArrayList([]const u8) = .empty;
    var lines = std.mem.splitScalar(u8, input, '\n');
    while (lines.next()) |line| {
        tokens.clearRetainingCapacity();
        var tok = std.mem.tokenizeAny(u8, line, " \t\r");
        while (tok.next()) |t| {
            try tokens.append(gpa, t);
        }
        if (tokens.items.len == 0) continue;
        try runCommand(tokens.items);
    }
    try out_w.flush();
}
```