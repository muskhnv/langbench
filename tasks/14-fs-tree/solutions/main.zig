const std = @import("std");

const Allocator = std.mem.Allocator;
const Writer = std.Io.Writer;

const root: u32 = 0;
const max_size = 1_000_000_000;

/// Failures reported as "error: CMD: REASON".
const FsError = error{ UnknownCommand, Usage, InvalidPath, InvalidSize, NotDir, NoEnt, Exists, IsDir, Busy, OwnSubtree };
const Error = FsError || Allocator.Error || Writer.Error;

fn reason(e: FsError) []const u8 {
    return switch (e) {
        error.UnknownCommand => "unknown command",
        error.Usage => "usage",
        error.InvalidPath => "invalid path",
        error.InvalidSize => "invalid size",
        error.NotDir => "not a directory",
        error.NoEnt => "no such file or directory",
        error.Exists => "already exists",
        error.IsDir => "is a directory",
        error.Busy => "busy",
        error.OwnSubtree => "into own subtree",
    };
}

/// Entries live in an arena and refer to each other by index; slots of removed
/// entries are recycled.
const Node = struct {
    name: []const u8, // a slice of the input text, which outlives the tree
    parent: u32, // the root is its own parent
    is_dir: bool,
    size: u64, // file: its size; directory: total size of all files below it
    children: std.ArrayList(u32) = .empty, // directories only, sorted by name
};

/// Result of walking a path: an existing entry, or a missing last name in a directory.
const Walk = union(enum) {
    found: u32,
    new: struct { dir: u32, name: []const u8 },
};

const Cmd = enum { pwd, cd, mkdir, touch, rm, mv, cp, ls, du, find };

fn isName(s: []const u8) bool {
    if (s.len < 1 or s.len > 32 or s[0] == '-') return false;
    if (std.mem.eql(u8, s, ".") or std.mem.eql(u8, s, "..")) return false;
    for (s) |c| {
        if (!std.ascii.isAlphanumeric(c) and c != '.' and c != '_' and c != '-') return false;
    }
    return true;
}

fn validPath(p: []const u8) bool {
    var it = std.mem.splitScalar(u8, p, '/');
    while (it.next()) |c| {
        if (c.len == 0 or std.mem.eql(u8, c, ".") or std.mem.eql(u8, c, "..")) continue;
        if (!isName(c)) return false;
    }
    return true;
}

fn parseSize(s: []const u8) ?u64 {
    if (s.len < 1 or s.len > 10) return null;
    for (s) |c| if (!std.ascii.isDigit(c)) return null;
    const v = std.fmt.parseInt(u64, s, 10) catch return null;
    return if (v <= max_size) v else null;
}

const Fs = struct {
    gpa: Allocator,
    w: *Writer,
    nodes: std.ArrayList(Node) = .empty,
    free: std.ArrayList(u32) = .empty,
    cwd: u32 = root,

    fn init(gpa: Allocator, w: *Writer) !Fs {
        var fs: Fs = .{ .gpa = gpa, .w = w };
        try fs.nodes.append(gpa, .{ .name = "", .parent = root, .is_dir = true, .size = 0 });
        return fs;
    }

    fn deinit(fs: *Fs) void {
        for (fs.nodes.items) |*n| n.children.deinit(fs.gpa);
        fs.nodes.deinit(fs.gpa);
        fs.free.deinit(fs.gpa);
    }

    fn node(fs: *Fs, id: u32) *Node {
        return &fs.nodes.items[id];
    }

    fn alloc(fs: *Fs, n: Node) Allocator.Error!u32 {
        if (fs.free.pop()) |id| {
            fs.nodes.items[id] = n;
            return id;
        }
        try fs.nodes.append(fs.gpa, n);
        return @intCast(fs.nodes.items.len - 1);
    }

    /// Lower bound of `name` among the children of `dir`.
    fn childPos(fs: *Fs, dir: u32, name: []const u8) struct { pos: usize, found: bool } {
        const kids = fs.node(dir).children.items;
        var lo: usize = 0;
        var hi: usize = kids.len;
        while (lo < hi) {
            const mid = lo + (hi - lo) / 2;
            if (std.mem.order(u8, fs.node(kids[mid]).name, name) == .lt) lo = mid + 1 else hi = mid;
        }
        const found = lo < kids.len and std.mem.eql(u8, fs.node(kids[lo]).name, name);
        return .{ .pos = lo, .found = found };
    }

    fn child(fs: *Fs, dir: u32, name: []const u8) ?u32 {
        const r = fs.childPos(dir, name);
        return if (r.found) fs.node(dir).children.items[r.pos] else null;
    }

    /// Adds `delta` to the totals of `dir` and all its ancestors.
    fn addSize(fs: *Fs, dir: u32, delta: i64) void {
        var d = dir;
        while (true) : (d = fs.node(d).parent) {
            const n = fs.node(d);
            n.size = @intCast(@as(i64, @intCast(n.size)) + delta);
            if (d == root) break;
        }
    }

    /// Makes `id` a child of `dir`, which must not yet have a child of that name.
    fn attach(fs: *Fs, dir: u32, id: u32) Allocator.Error!void {
        const pos = fs.childPos(dir, fs.node(id).name).pos;
        try fs.node(dir).children.insert(fs.gpa, pos, id);
        fs.node(id).parent = dir;
        fs.addSize(dir, @intCast(fs.node(id).size));
    }

    /// Takes `id` (not the root) out of its parent; the subtree stays intact.
    fn detach(fs: *Fs, id: u32) void {
        const dir = fs.node(id).parent;
        const pos = fs.childPos(dir, fs.node(id).name).pos;
        _ = fs.node(dir).children.orderedRemove(pos);
        fs.addSize(dir, -@as(i64, @intCast(fs.node(id).size)));
    }

    /// Detaches `id` and recycles the slots of its whole subtree.
    fn remove(fs: *Fs, id: u32) Allocator.Error!void {
        fs.detach(id);
        try fs.release(id);
    }

    fn release(fs: *Fs, id: u32) Allocator.Error!void {
        for (fs.node(id).children.items) |c| try fs.release(c);
        fs.node(id).children.deinit(fs.gpa);
        fs.node(id).children = .empty;
        try fs.free.append(fs.gpa, id);
    }

    /// Deep copy of `src` named `name`, not yet attached anywhere.
    fn cloneTree(fs: *Fs, src: u32, name: []const u8) Allocator.Error!u32 {
        const s = fs.node(src).*;
        const id = try fs.alloc(.{ .name = name, .parent = root, .is_dir = s.is_dir, .size = s.size });
        try fs.node(id).children.ensureTotalCapacityPrecise(fs.gpa, s.children.items.len);
        for (s.children.items) |c| {
            const copy = try fs.cloneTree(c, fs.node(c).name);
            fs.node(copy).parent = id;
            fs.node(id).children.appendAssumeCapacity(copy);
        }
        return id;
    }

    /// True if `n` is `top` or a descendant of it.
    fn inside(fs: *Fs, top: u32, n: u32) bool {
        var cur = n;
        while (true) : (cur = fs.node(cur).parent) {
            if (cur == top) return true;
            if (cur == root) return false;
        }
    }

    fn start(fs: *Fs, p: []const u8) u32 {
        return if (std.mem.startsWith(u8, p, "/")) root else fs.cwd;
    }

    fn walk(fs: *Fs, p: []const u8) FsError!Walk {
        var cur = fs.start(p);
        var it = std.mem.tokenizeScalar(u8, p, '/');
        while (it.next()) |c| {
            if (!fs.node(cur).is_dir) return error.NotDir;
            if (std.mem.eql(u8, c, ".")) continue;
            if (std.mem.eql(u8, c, "..")) {
                cur = fs.node(cur).parent;
                continue;
            }
            cur = fs.child(cur, c) orelse {
                if (it.peek() == null) return .{ .new = .{ .dir = cur, .name = c } };
                return error.NoEnt;
            };
        }
        if (std.mem.endsWith(u8, p, "/") and !fs.node(cur).is_dir) return error.NotDir;
        return .{ .found = cur };
    }

    /// Resolves `p` to an existing entry.
    fn lookup(fs: *Fs, p: []const u8) FsError!u32 {
        return switch (try fs.walk(p)) {
            .found => |n| n,
            .new => error.NoEnt,
        };
    }

    /// Resolves `p`, also accepting a new path (ending in "/" only if `slash_ok`).
    fn lookupNew(fs: *Fs, p: []const u8, slash_ok: bool) FsError!Walk {
        const r = try fs.walk(p);
        if (r == .new and std.mem.endsWith(u8, p, "/") and !slash_ok) return error.NoEnt;
        return r;
    }

    /// Appends the absolute path of `n` without a trailing "/" (nothing for the root).
    fn pathOf(fs: *Fs, n: u32, buf: *std.ArrayList(u8)) Allocator.Error!void {
        if (n == root) return;
        try fs.pathOf(fs.node(n).parent, buf);
        try buf.append(fs.gpa, '/');
        try buf.appendSlice(fs.gpa, fs.node(n).name);
    }

    fn mkdirP(fs: *Fs, p: []const u8) Error!void {
        var cur = fs.start(p);
        var it = std.mem.tokenizeScalar(u8, p, '/');
        while (it.next()) |c| {
            if (std.mem.eql(u8, c, ".")) continue;
            if (std.mem.eql(u8, c, "..")) {
                cur = fs.node(cur).parent;
                continue;
            }
            if (fs.child(cur, c)) |existing| {
                if (!fs.node(existing).is_dir) return error.NotDir;
                cur = existing;
            } else {
                const dir = try fs.alloc(.{ .name = c, .parent = cur, .is_dir = true, .size = 0 });
                try fs.attach(cur, dir);
                cur = dir;
            }
        }
    }

    /// `mv` (copy == false) and `cp`.
    fn transfer(fs: *Fs, src_path: []const u8, dst_path: []const u8, copy: bool, recursive: bool) Error!void {
        const src = try fs.lookup(src_path);
        const src_is_dir = fs.node(src).is_dir;
        if (copy and !recursive and src_is_dir) return error.IsDir;
        var tdir: u32 = undefined;
        var tname: []const u8 = undefined;
        switch (try fs.lookupNew(dst_path, false)) {
            .new => |n| {
                tdir = n.dir;
                tname = n.name;
            },
            .found => |d| if (fs.node(d).is_dir) {
                tdir = d;
                tname = fs.node(src).name;
            } else {
                tdir = fs.node(d).parent;
                tname = fs.node(d).name;
            },
        }
        if (src_is_dir and fs.inside(src, tdir)) return error.OwnSubtree;
        if (fs.child(tdir, tname)) |old| {
            if (old == src) return;
            if (src_is_dir or fs.node(old).is_dir) return error.Exists;
            try fs.remove(old);
        }
        const moved = if (copy) try fs.cloneTree(src, tname) else blk: {
            fs.detach(src);
            fs.node(src).name = tname;
            break :blk src;
        };
        try fs.attach(tdir, moved);
    }

    fn printEntry(fs: *Fs, n: u32) Writer.Error!void {
        const e = fs.node(n);
        if (e.is_dir) {
            try fs.w.print("{s}/\n", .{e.name});
        } else {
            try fs.w.print("{s} {d}\n", .{ e.name, e.size });
        }
    }

    /// Preorder listing; `path` holds the absolute path of `n` without a trailing "/".
    fn find(fs: *Fs, n: u32, path: *std.ArrayList(u8)) Error!void {
        try fs.w.writeAll(path.items);
        try fs.w.writeAll(if (fs.node(n).is_dir) "/\n" else "\n");
        const len = path.items.len;
        for (fs.node(n).children.items) |c| {
            try path.append(fs.gpa, '/');
            try path.appendSlice(fs.gpa, fs.node(c).name);
            try fs.find(c, path);
            path.shrinkRetainingCapacity(len);
        }
    }

    fn run(fs: *Fs, name: []const u8, all_args: []const []const u8) Error!void {
        const cmd = std.meta.stringToEnum(Cmd, name) orelse return error.UnknownCommand;
        const option: ?[]const u8 = switch (cmd) {
            .mkdir => "-p",
            .rm, .cp => "-r",
            else => null,
        };
        var args = all_args;
        var opt = false;
        if (option) |o| {
            if (args.len > 0 and std.mem.eql(u8, args[0], o)) {
                opt = true;
                args = args[1..];
            }
        }
        const count_ok = switch (cmd) {
            .pwd => args.len == 0,
            .cd, .mkdir, .rm => args.len == 1,
            .touch, .mv, .cp => args.len == 2,
            .ls, .du, .find => args.len <= 1,
        };
        if (!count_ok) return error.Usage;
        var size: u64 = 0;
        for (args, 0..) |a, i| {
            if (cmd == .touch and i == 1) {
                size = parseSize(a) orelse return error.InvalidSize;
            } else if (!validPath(a)) {
                return error.InvalidPath;
            }
        }
        const p = if (args.len > 0) args[0] else ".";

        switch (cmd) {
            .pwd => {
                var buf: std.ArrayList(u8) = .empty;
                defer buf.deinit(fs.gpa);
                try fs.pathOf(fs.cwd, &buf);
                try fs.w.print("{s}\n", .{if (buf.items.len == 0) "/" else buf.items});
            },
            .cd => {
                const n = try fs.lookup(p);
                if (!fs.node(n).is_dir) return error.NotDir;
                fs.cwd = n;
            },
            .mkdir => {
                if (opt) return fs.mkdirP(p);
                switch (try fs.lookupNew(p, true)) {
                    .found => return error.Exists,
                    .new => |n| {
                        const id = try fs.alloc(.{ .name = n.name, .parent = n.dir, .is_dir = true, .size = 0 });
                        try fs.attach(n.dir, id);
                    },
                }
            },
            .touch => switch (try fs.lookupNew(p, false)) {
                .new => |n| {
                    const id = try fs.alloc(.{ .name = n.name, .parent = n.dir, .is_dir = false, .size = size });
                    try fs.attach(n.dir, id);
                },
                .found => |n| {
                    const f = fs.node(n);
                    if (f.is_dir) return error.IsDir;
                    const delta = @as(i64, @intCast(size)) - @as(i64, @intCast(f.size));
                    f.size = size;
                    fs.addSize(f.parent, delta);
                },
            },
            .rm => {
                const n = try fs.lookup(p);
                if (fs.node(n).is_dir) {
                    if (!opt) return error.IsDir;
                    if (fs.inside(n, fs.cwd)) return error.Busy;
                }
                try fs.remove(n);
            },
            .mv, .cp => try fs.transfer(args[0], args[1], cmd == .cp, opt),
            .ls => {
                const n = try fs.lookup(p);
                if (fs.node(n).is_dir) {
                    for (fs.node(n).children.items) |c| try fs.printEntry(c);
                } else {
                    try fs.printEntry(n);
                }
            },
            .du => {
                const n = try fs.lookup(p);
                try fs.w.print("{d}\n", .{fs.node(n).size});
            },
            .find => {
                const n = try fs.lookup(p);
                var path: std.ArrayList(u8) = .empty;
                defer path.deinit(fs.gpa);
                try fs.pathOf(n, &path);
                try fs.find(n, &path);
            },
        }
    }
};

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.gpa;

    var in_buf: [64 * 1024]u8 = undefined;
    var stdin = std.Io.File.stdin().reader(io, &in_buf);
    const data = try stdin.interface.allocRemaining(gpa, .unlimited);
    defer gpa.free(data);

    var out_buf: [64 * 1024]u8 = undefined;
    var stdout = std.Io.File.stdout().writer(io, &out_buf);
    const w = &stdout.interface;

    var fs = try Fs.init(gpa, w);
    defer fs.deinit();

    var tokens: std.ArrayList([]const u8) = .empty;
    defer tokens.deinit(gpa);

    var lines = std.mem.splitScalar(u8, data, '\n');
    while (lines.next()) |line| {
        tokens.clearRetainingCapacity();
        var it = std.mem.tokenizeAny(u8, line, " \t");
        while (it.next()) |t| try tokens.append(gpa, t);
        if (tokens.items.len == 0) continue;
        const cmd = tokens.items[0];
        fs.run(cmd, tokens.items[1..]) catch |e| switch (e) {
            error.OutOfMemory, error.WriteFailed => |fatal| return fatal,
            else => |fe| try w.print("error: {s}: {s}\n", .{ cmd, reason(fe) }),
        };
    }
    try w.flush();
}
