const std = @import("std");

// Dates are day numbers: 0001-01-01 is day 0 (a Monday), so n mod 7 is the
// weekday with 0 = Monday.

const max_day: i64 = 3_652_058; // 9999-12-31

const wd_short = [7][]const u8{ "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun" };
const wd_long = [7][]const u8{ "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday" };
const counts = [10][]const u8{ "1", "2", "3", "4", "5", "-1", "-2", "-3", "-4", "-5" };

const Command = enum { valid, weekday, add, diff, addmonths, isoweek, fromiso, nth, workdays, holiday };

fn arity(cmd: Command) usize {
    return switch (cmd) {
        .valid, .weekday, .isoweek, .fromiso, .holiday => 1,
        .add, .diff, .addmonths, .workdays => 2,
        .nth => 3,
    };
}

const QueryError = error{ BadQuery, InvalidDate, BadNumber, BadWeekday, OutOfRange };
const Error = QueryError || std.Io.Writer.Error;

fn message(err: QueryError) []const u8 {
    return switch (err) {
        error.BadQuery => "ERROR bad query",
        error.InvalidDate => "ERROR invalid date",
        error.BadNumber => "ERROR bad number",
        error.BadWeekday => "ERROR bad weekday",
        error.OutOfRange => "ERROR out of range",
    };
}

fn isLeap(y: i64) bool {
    return @mod(y, 4) == 0 and (@mod(y, 100) != 0 or @mod(y, 400) == 0);
}

fn monthLen(y: i64, m: i64) i64 {
    const len = [12]i64{ 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31 };
    return if (m == 2 and isLeap(y)) 29 else len[@intCast(m - 1)];
}

/// Day number of January 1 of year `y`.
fn yearStart(y: i64) i64 {
    const p = y - 1;
    return p * 365 + @divFloor(p, 4) - @divFloor(p, 100) + @divFloor(p, 400);
}

fn toDays(y: i64, m: i64, d: i64) i64 {
    var n = yearStart(y);
    var i: i64 = 1;
    while (i < m) : (i += 1) n += monthLen(y, i);
    return n + d - 1;
}

const Date = struct { y: i64, m: i64, d: i64 };

fn fromDays(n: i64) Date {
    var y = @divFloor(n * 400, 146_097) + 1; // within one of the true year
    while (yearStart(y) > n) y -= 1;
    while (yearStart(y + 1) <= n) y += 1;
    var r = n - yearStart(y);
    var m: i64 = 1;
    while (r >= monthLen(y, m)) : (m += 1) r -= monthLen(y, m);
    return .{ .y = y, .m = m, .d = r + 1 };
}

fn writeDate(w: *std.Io.Writer, n: i64) Error!void {
    if (n < 0 or n > max_day) return error.OutOfRange;
    const date = fromDays(n);
    const y: u32 = @intCast(date.y);
    const m: u32 = @intCast(date.m);
    const d: u32 = @intCast(date.d);
    try w.print("{d:0>4}-{d:0>2}-{d:0>2}", .{ y, m, d });
}

/// Checks `tok` against a pattern where '9' stands for any digit and every
/// other character must match literally.
fn matches(tok: []const u8, pattern: []const u8) bool {
    if (tok.len != pattern.len) return false;
    for (tok, pattern) |c, p| {
        if (if (p == '9') !std.ascii.isDigit(c) else c != p) return false;
    }
    return true;
}

/// Value of a slice already known to consist of ASCII digits.
fn digits(s: []const u8) i64 {
    var v: i64 = 0;
    for (s) |c| v = v * 10 + (c - '0');
    return v;
}

fn parseDate(tok: []const u8) ?i64 {
    if (!matches(tok, "9999-99-99")) return null;
    const y = digits(tok[0..4]);
    const m = digits(tok[5..7]);
    const d = digits(tok[8..10]);
    if (y < 1 or m < 1 or m > 12 or d < 1 or d > monthLen(y, m)) return null;
    return toDays(y, m, d);
}

fn dateArg(tok: []const u8) QueryError!i64 {
    return parseDate(tok) orelse error.InvalidDate;
}

fn numberArg(tok: []const u8) QueryError!i64 {
    const negative = tok.len > 0 and tok[0] == '-';
    const body = if (negative) tok[1..] else tok;
    if (body.len < 1 or body.len > 7) return error.BadNumber;
    for (body) |c| if (!std.ascii.isDigit(c)) return error.BadNumber;
    return if (negative) -digits(body) else digits(body);
}

fn isoWeeks(y: i64) i64 {
    const jan1 = @mod(yearStart(y), 7);
    return if (jan1 == 3 or (jan1 == 2 and isLeap(y))) 53 else 52;
}

fn addMonths(w: *std.Io.Writer, n: i64, k: i64) Error!void {
    const date = fromDays(n);
    const idx = date.y * 12 + (date.m - 1) + k; // months since 0000-01
    if (idx < 12 or idx >= 10_000 * 12) return error.OutOfRange;
    const ny = @divFloor(idx, 12);
    const nm = @mod(idx, 12) + 1;
    try writeDate(w, toDays(ny, nm, @min(date.d, monthLen(ny, nm))));
}

fn isoWeek(w: *std.Io.Writer, n: i64) Error!void {
    const wd = @mod(n, 7);
    const thu = n - wd + 3;
    const ty = fromDays(thu).y;
    const week = @divFloor(thu - yearStart(ty), 7) + 1;
    const y: u32 = @intCast(ty);
    const wk: u32 = @intCast(week);
    try w.print("{d:0>4}-W{d:0>2}-{d}", .{ y, wk, wd + 1 });
}

fn fromIso(w: *std.Io.Writer, tok: []const u8) Error!void {
    if (!matches(tok, "9999-W99-9")) return error.InvalidDate;
    const y = digits(tok[0..4]);
    const wk = digits(tok[6..8]);
    const d = digits(tok[9..10]);
    if (y < 1 or d < 1 or d > 7 or wk < 1 or wk > isoWeeks(y)) return error.InvalidDate;
    const jan4 = yearStart(y) + 3;
    const week1 = jan4 - @mod(jan4, 7); // Monday of the week containing January 4
    try writeDate(w, week1 + (wk - 1) * 7 + d - 1);
}

fn indexOf(list: []const []const u8, tok: []const u8) ?usize {
    for (list, 0..) |s, i| if (std.mem.eql(u8, s, tok)) return i;
    return null;
}

fn nth(w: *std.Io.Writer, ktok: []const u8, wtok: []const u8, mtok: []const u8) Error!void {
    if (indexOf(&counts, ktok) == null) return error.BadNumber;
    const k = numberArg(ktok) catch unreachable;
    const wd: i64 = @intCast(indexOf(&wd_short, wtok) orelse return error.BadWeekday);
    if (!matches(mtok, "9999-99")) return error.InvalidDate;
    const y = digits(mtok[0..4]);
    const m = digits(mtok[5..7]);
    if (y < 1 or m < 1 or m > 12) return error.InvalidDate;
    const first = toDays(y, m, 1);
    const last = first + monthLen(y, m) - 1;
    const n = if (k > 0)
        first + @mod(wd - first, 7) + (k - 1) * 7
    else
        last - @mod(last - wd, 7) + (k + 1) * 7;
    if (n < first or n > last) return w.writeAll("NONE");
    try writeDate(w, n);
}

/// Number of Monday-to-Friday days among day numbers 0 .. n-1.
fn weekdaysBefore(n: i64) i64 {
    return @divFloor(n, 7) * 5 + @min(@mod(n, 7), 5);
}

const Calendar = struct {
    gpa: std.mem.Allocator,
    holidays: std.ArrayList(i64) = .empty, // sorted, distinct, Monday-to-Friday only

    /// Index of the first holiday >= n.
    fn lowerBound(c: *const Calendar, n: i64) usize {
        var lo: usize = 0;
        var hi = c.holidays.items.len;
        while (lo < hi) {
            const mid = lo + (hi - lo) / 2;
            if (c.holidays.items[mid] < n) lo = mid + 1 else hi = mid;
        }
        return lo;
    }

    fn addHoliday(c: *Calendar, n: i64) !void {
        if (@mod(n, 7) >= 5) return;
        const i = c.lowerBound(n);
        if (i < c.holidays.items.len and c.holidays.items[i] == n) return;
        try c.holidays.insert(c.gpa, i, n);
    }

    fn workdays(c: *const Calendar, a: i64, b: i64) i64 {
        const lo = @min(a, b);
        const hi = @max(a, b);
        const marked: i64 = @intCast(c.lowerBound(hi + 1) - c.lowerBound(lo));
        return weekdaysBefore(hi + 1) - weekdaysBefore(lo) - marked;
    }

    fn run(c: *Calendar, toks: []const []const u8, w: *std.Io.Writer) !void {
        const cmd = std.meta.stringToEnum(Command, toks[0]) orelse return error.BadQuery;
        const args = toks[1..];
        if (args.len != arity(cmd)) return error.BadQuery;
        switch (cmd) {
            .valid => return w.writeAll(if (parseDate(args[0]) != null) "YES" else "NO"),
            .fromiso => return fromIso(w, args[0]),
            .nth => return nth(w, args[0], args[1], args[2]),
            else => {},
        }

        // Every remaining command starts with a date.
        const a = try dateArg(args[0]);
        switch (cmd) {
            .weekday => try w.writeAll(wd_long[@intCast(@mod(a, 7))]),
            .isoweek => try isoWeek(w, a),
            .holiday => {
                try c.addHoliday(a);
                try w.writeAll("OK");
            },
            .add => try writeDate(w, a + try numberArg(args[1])),
            .addmonths => try addMonths(w, a, try numberArg(args[1])),
            .diff => try w.print("{d}", .{try dateArg(args[1]) - a}),
            .workdays => try w.print("{d}", .{c.workdays(a, try dateArg(args[1]))}),
            .valid, .fromiso, .nth => unreachable,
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

    var cal: Calendar = .{ .gpa = gpa };
    defer cal.holidays.deinit(gpa);

    var lines = std.mem.splitScalar(u8, data, '\n');
    while (lines.next()) |line| {
        // No command takes more than three arguments, so keeping the first
        // four tokens is enough; n still counts all of them.
        var toks: [4][]const u8 = undefined;
        var n: usize = 0;
        var it = std.mem.tokenizeAny(u8, line, " \t");
        while (it.next()) |t| : (n += 1) {
            if (n < toks.len) toks[n] = t;
        }
        if (n == 0) continue;
        if (n > toks.len) {
            try w.writeAll(message(error.BadQuery));
        } else {
            cal.run(toks[0..n], w) catch |err| switch (err) {
                error.BadQuery, error.InvalidDate, error.BadNumber, error.BadWeekday, error.OutOfRange => |e| try w.writeAll(message(e)),
                else => |e| return e,
            };
        }
        try w.writeByte('\n');
    }
    try w.flush();
}
