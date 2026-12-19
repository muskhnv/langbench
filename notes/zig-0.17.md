# Zig 0.17.1 reference (where it differs from 0.11–0.15)

```zig
const std = @import("std");

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const gpa = init.arena.allocator(); // freed at exit, no deinit needed

    var rbuf: [64 * 1024]u8 = undefined;
    var fr = std.Io.File.stdin().readerStreaming(io, &rbuf);
    const input = try fr.interface.allocRemaining(gpa, .unlimited);

    var wbuf: [64 * 1024]u8 = undefined;
    var fw = std.Io.File.stdout().writerStreaming(io, &wbuf);
    const out = &fw.interface; // pointer! copying the interface crashes

    var lines = std.mem.tokenizeAny(u8, input, "\r\n");
    while (lines.next()) |line| try out.print("{s}\n", .{line});
    try out.flush(); // also before std.process.exit or returning an error
}
```

## I/O
- `std.io`, `std.fs.File`, `getStdOut`, `GeneralPurposeAllocator`, `process.argsAlloc` are gone. I/O calls take `io`. Args: `try init.minimal.args.toSlice(gpa)`.
- Use the `…Streaming` variants: plain `.reader`/`.writer` use file offsets and misbehave on redirected, shared files.
- Pass writers as `w: *std.Io.Writer`. Methods: `print`, `writeAll`, `writeByte`, `splatByteAll(c, n)`.
- Line by line: `while (try r.takeDelimiter('\n')) |line|` with `r = &fr.interface`; lines longer than the buffer give `error.StreamTooLong`. `takeDelimiterExclusive` does not consume the delimiter.
- `init.gpa` in ReleaseSafe is a checking allocator: about 10x slower for alloc/free churn, reports leaks on stderr. Prefer the arena; `std.heap.smp_allocator` if memory must be reused.

## Containers: allocator goes to each call, init with `.empty`
```zig
var list: std.ArrayList(u32) = .empty; // not .init(gpa), not .{}
try list.append(gpa, 1);
try list.appendSlice(gpa, &.{ 2, 3 });
const popped: ?u32 = list.pop(); // optional; also list.last()
const owned: []u32 = try list.toOwnedSlice(gpa);

var map: std.StringHashMapUnmanaged(u32) = .empty; // or std.AutoHashMapUnmanaged(K, V)
const e = try map.getOrPut(gpa, "key"); // keys are not copied
if (!e.found_existing) e.value_ptr.* = 0;
e.value_ptr.* += 1;

var omap: std.array_hash_map.String(u32) = .empty; // or .Auto(K, V); insertion order
try omap.put(gpa, "k", 1);
for (omap.keys(), omap.values()) |k, v| try out.print("{s}={d}\n", .{ k, v });
_ = omap.swapRemove("k"); // or orderedRemove, O(n)

var heap: std.PriorityQueue(u32, void, order) = .empty; // with context: .initContext(ctx)
try heap.push(gpa, 5); // was add
while (heap.pop()) |x| try out.print("{d}\n", .{x}); // was removeOrNull

var dq: std.Deque(u32) = .empty;
try dq.pushBack(gpa, 1); // pushFront, popBack, front, back, at(i), len
_ = dq.popFront();
// fn order(_: void, a: u32, b: u32) std.math.Order { return std.math.order(a, b); }
```
- **Trap:** deletion tombstones in `HashMap`s (Auto/String, managed or not) are never reclaimed at steady size. With many interleaved `remove`/`put`, operations become 100x+ slower. Use `array_hash_map` with `swapRemove`, or call `map.rehash(std.hash_map.AutoContext(K){})` (managed: `map.rehash()`) every ~capacity/4 removals.
- Managed `std.StringHashMap(V).init(gpa)` and `AutoHashMap` still exist; `std.StringArrayHashMap`/`AutoArrayHashMap` do not.
- Auto maps reject slice and float keys; structs, tuples and arrays work.
- Growing a container invalidates pointers and slices into it, silently.
- Bit sets: `std.bit_set.Dynamic.initEmpty(gpa, n)`, `std.bit_set.Static(n)` = `.empty`; `set`, `unset`, `isSet`, `count`.
- `BoundedArray`, `std.fifo` and generic linked lists are gone.

## Sorting
```zig
std.mem.sort(u32, items, {}, std.sort.asc(u32)); // stable; sortUnstable is faster
std.mem.sort([]const u8, names, {}, struct {
    fn lt(_: void, a: []const u8, b: []const u8) bool {
        return std.mem.lessThan(u8, a, b);
    }
}.lt);
const at = std.sort.lowerBound(u32, items, @as(u32, 3), cmp); // also upperBound, binarySearch
// fn cmp(target: u32, item: u32) std.math.Order { return std.math.order(target, item); }
```

## Strings, parsing, formatting
- `std.mem`: `splitScalar` (keeps empty fields, including one after a trailing separator), `splitSequence`, `tokenizeScalar`/`tokenizeAny` (skip empties), `trim`, `trimStart`, `trimEnd` (not trimLeft/Right), `find`, `findScalar` (`indexOf…` still works), `startsWith`, `eql`, `join`, `replaceOwned`.
- `if (std.mem.cutScalar(u8, s, '=')) |kv|` gives `kv[0]`, `kv[1]`; also `cut`, `cutPrefix`.
- Build: `try gpa.print("{d}", .{x})` (allocated), `std.mem.print(&buf, …)`, `list.print(gpa, …)` on `ArrayList(u8)`. No `list.writer()`; use `var aw: std.Io.Writer.Allocating = .init(gpa)`, `&aw.writer`, `aw.written()`.
- `std.fmt.parseInt(T, s, 10)` accepts `+5` and `1_0`, rejects spaces and `\r`. `parseFloat` accepts `nan`, `1_0`, `0x10`.
- Slices need `{s}` or `{any}`; optionals `{?d}`; enum and error names `{t}`; custom `pub fn format(self: T, w: *std.Io.Writer) std.Io.Writer.Error!void` needs `{f}`.
- `{d:0>5}`, `{s:<8}`; runtime width: `print("{[v]d:>[n]}", .{ .v = x, .n = width })`. Default alignment is right.
- **Trap:** non-negative *signed* integers with a width print `+`: `{d:4}` of `@as(i32, 5)` is `  +5`. Cast to unsigned, or format to a buffer and pad with `{s:>4}`.
- `{d:.2}` rounds the shortest decimal half away from zero (0.125 → 0.13, 2.675 → 2.68), unlike C.

## Language
- Arrays: `a ** b` is removed. `var a: [5]u8 = @splat(0);`, nested `@splat(@splat(0))`. `++` needs comptime-known lengths.
- Removed: `usingnamespace`, `async`/`await`, `@Type` (use `@Int(.unsigned, 7)`), `errdefer |e|`, `void{}` (use `{}`), `std.meta.fields`.
- `@backingInt(e)` and `@fromBackingInt(x)` replace `@intFromEnum`/`@enumFromInt` (which still work); `x` must already have the exact tag type.
- `@trunc`, `@round`, `@floor`, `@ceil` convert float to int directly: `const i: i32 = @round(f);`.
- `switch` state machines: `sw: switch (s) { .a => continue :sw .b, … }`.
- Mutually recursive functions with inferred `!T` fail ("dependency loop"): write an explicit set, `error{Bad,OutOfMemory}!T`.

Compile errors: unused locals, parameters, captures (`_ = x;`); `_ = x` when x is used; `var` never mutated; any local or parameter named like an outer local, a file-level declaration, a sibling method, or a primitive (`u8`, `i1`); `var x = 5` without a type; ignored non-void results; code after `return`; `==` or `switch` on strings (use `std.mem.eql`, `std.meta.stringToEnum`, `std.StaticStringMap`).

## Integers
- Arithmetic happens in the operand type, then converts: `const r: u64 = a32 * b32;` can panic. Write `@as(u64, a32) * b32`.
- `@min(x, 255)` returns `u8`, so `@min(x, 255) + 1` can panic; annotate the result type.
- `@intCast` needs a result type: `buf[@intCast(i)]` works, `buf[@as(usize, @intCast(i)) + 1]` otherwise.
- Signed `/` and `%` are errors: `@divTrunc`, `@divFloor`, `@rem`, `@mod`. `@divCeil` is new.
- Indices and `for (0..n)` need `usize`-compatible unsigned values; `usize` subtraction below 0 panics (`-|` saturates, `+%` wraps).
- Shifts: `@as(u64, 1) << @intCast(n)`. `@abs` returns unsigned. Mixing `i64` and `u64` is an error.
- Stack is about 8 MB: for deep recursion use `std.Thread.spawn(.{ .stack_size = 1 << 30 }, f, .{args})` then `.join()`; put big arrays in globals or on the heap.
