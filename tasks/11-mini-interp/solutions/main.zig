// Mini interpreter: a lexer, a recursive-descent parser that also enforces the
// static rules, and a tree-walking evaluator. Everything lives in the process
// arena; nothing is freed before exit.
const std = @import("std");
const Allocator = std.mem.Allocator;

const max_calls = 1000;
const stack_size = 256 << 20; // deep recursion needs a big native stack

// ---------------- Lexer ----------------

const Tag = enum {
    end,
    int,
    ident,
    invalid,
    kw_fn,
    kw_let,
    kw_if,
    kw_else,
    kw_while,
    kw_break,
    kw_continue,
    kw_return,
    kw_print,
    kw_array,
    kw_len,
    plus,
    minus,
    star,
    slash,
    percent,
    eq,
    ne,
    lt,
    le,
    gt,
    ge,
    and_and,
    or_or,
    bang,
    assign,
    l_paren,
    r_paren,
    l_bracket,
    r_bracket,
    l_brace,
    r_brace,
    comma,
    semicolon,
};

const Token = struct {
    tag: Tag,
    line: u32,
    value: i64 = 0, // int: the literal; ident: the interned name id
};

const keywords = std.StaticStringMap(Tag).initComptime(.{
    .{ "fn", .kw_fn },
    .{ "let", .kw_let },
    .{ "if", .kw_if },
    .{ "else", .kw_else },
    .{ "while", .kw_while },
    .{ "break", .kw_break },
    .{ "continue", .kw_continue },
    .{ "return", .kw_return },
    .{ "print", .kw_print },
    .{ "array", .kw_array },
    .{ "len", .kw_len },
});

const two_char_ops = std.StaticStringMap(Tag).initComptime(.{
    .{ "==", .eq }, .{ "!=", .ne }, .{ "<=", .le }, .{ ">=", .ge }, .{ "&&", .and_and }, .{ "||", .or_or },
});

fn oneCharOp(c: u8) Tag {
    return switch (c) {
        '+' => .plus,
        '-' => .minus,
        '*' => .star,
        '/' => .slash,
        '%' => .percent,
        '<' => .lt,
        '>' => .gt,
        '!' => .bang,
        '=' => .assign,
        '(' => .l_paren,
        ')' => .r_paren,
        '[' => .l_bracket,
        ']' => .r_bracket,
        '{' => .l_brace,
        '}' => .r_brace,
        ',' => .comma,
        ';' => .semicolon,
        else => .invalid,
    };
}

fn isIdentChar(c: u8) bool {
    return std.ascii.isAlphanumeric(c) or c == '_';
}

const Lexed = struct { toks: []Token, nnames: usize };

/// The final `end` token carries the line of the last real token, where a
/// premature end of the program is reported.
fn lex(alloc: Allocator, src: []const u8) !Lexed {
    var toks: std.ArrayList(Token) = .empty;
    var names: std.StringHashMapUnmanaged(u32) = .empty;
    var line: u32 = 1;
    var i: usize = 0;
    while (i < src.len) {
        const c = src[i];
        if (c == '\n') {
            line += 1;
            i += 1;
            continue;
        }
        if (c == ' ' or c == '\t' or c == '\r') {
            i += 1;
            continue;
        }
        if (c == '#') {
            while (i < src.len and src[i] != '\n') i += 1;
            continue;
        }
        const start = i;
        var tok: Token = .{ .tag = .invalid, .line = line };
        if (std.ascii.isDigit(c)) {
            while (i < src.len and std.ascii.isDigit(src[i])) i += 1;
            if (std.fmt.parseInt(i64, src[start..i], 10)) |v| {
                tok = .{ .tag = .int, .line = line, .value = v };
            } else |_| {} // too large: stays invalid
        } else if (std.ascii.isAlphabetic(c) or c == '_') {
            while (i < src.len and isIdentChar(src[i])) i += 1;
            const word = src[start..i];
            if (keywords.get(word)) |kw| {
                tok.tag = kw;
            } else {
                const entry = try names.getOrPut(alloc, word);
                if (!entry.found_existing) entry.value_ptr.* = @intCast(names.count() - 1);
                tok = .{ .tag = .ident, .line = line, .value = entry.value_ptr.* };
            }
        } else if (i + 1 < src.len and two_char_ops.get(src[i .. i + 2]) != null) {
            tok.tag = two_char_ops.get(src[i .. i + 2]).?;
            i += 2;
        } else {
            tok.tag = oneCharOp(c);
            i += 1;
        }
        try toks.append(alloc, tok);
    }
    const end_line = if (toks.items.len > 0) toks.items[toks.items.len - 1].line else 1;
    try toks.append(alloc, .{ .tag = .end, .line = end_line });
    return .{ .toks = toks.items, .nnames = names.count() };
}

// ---------------- AST ----------------

const Pair = struct { a: *Expr, b: *Expr };

const Expr = struct {
    line: u32, // line of the token the expression's errors are reported at
    kind: union(enum) {
        int: i64,
        variable: u32,
        call: struct { name: u32, args: []*Expr },
        new_array: *Expr,
        len: *Expr,
        list: []*Expr,
        index: Pair, // a[b]
        neg: *Expr,
        not: *Expr,
        binary: struct { op: Tag, a: *Expr, b: *Expr },
        logical_and: Pair,
        logical_or: Pair,
    },
};

const Stmt = union(enum) {
    let: struct { name: u32, value: *Expr },
    /// The target is a variable, or a chain of indexes over a variable.
    assign: struct { target: *Expr, value: *Expr },
    expr: *Expr,
    print: *Expr,
    if_else: struct { line: u32, cond: *Expr, then: []Stmt, otherwise: []Stmt },
    loop: struct { line: u32, cond: *Expr, body: []Stmt },
    break_loop,
    continue_loop,
    return_value: ?*Expr,
    block: []Stmt,
};

const Func = struct { params: []u32, body: []Stmt };

// ---------------- Parser ----------------

/// On error.Syntax, `pos` is the error token.
const ParseError = error{ Syntax, OutOfMemory };

const Parser = struct {
    alloc: Allocator,
    toks: []const Token,
    pos: usize = 0,
    funcs: []?Func, // indexed by name id
    loop_depth: u32 = 0,
    in_function: bool = false,
    declared: std.ArrayList(u32) = .empty, // names declared in the open blocks
    scope_start: usize = 0, // where the innermost block's names start in `declared`

    fn peek(p: *const Parser) Tag {
        return p.toks[p.pos].tag;
    }

    fn line(p: *const Parser) u32 {
        return p.toks[p.pos].line;
    }

    fn accept(p: *Parser, tag: Tag) bool {
        if (p.peek() != tag) return false;
        p.pos += 1;
        return true;
    }

    fn expect(p: *Parser, tag: Tag) ParseError!void {
        if (!p.accept(tag)) return error.Syntax;
    }

    /// Returns the token index of the identifier.
    fn expectIdent(p: *Parser) ParseError!usize {
        if (p.peek() != .ident) return error.Syntax;
        p.pos += 1;
        return p.pos - 1;
    }

    fn nameAt(p: *const Parser, at: usize) u32 {
        return @intCast(p.toks[at].value);
    }

    fn openScope(p: *Parser) usize {
        const saved = p.scope_start;
        p.scope_start = p.declared.items.len;
        return saved;
    }

    fn closeScope(p: *Parser, saved: usize) void {
        p.declared.shrinkRetainingCapacity(p.scope_start);
        p.scope_start = saved;
    }

    /// Declares the identifier at token `at` in the innermost scope (static rules 4 and 5).
    fn declare(p: *Parser, at: usize) ParseError!u32 {
        const name = p.nameAt(at);
        if (std.mem.findScalar(u32, p.declared.items[p.scope_start..], name) != null) {
            p.pos = at;
            return error.Syntax;
        }
        try p.declared.append(p.alloc, name);
        return name;
    }

    fn newExpr(p: *Parser, line_: u32, kind: @FieldType(Expr, "kind")) ParseError!*Expr {
        const e = try p.alloc.create(Expr);
        e.* = .{ .line = line_, .kind = kind };
        return e;
    }

    fn program(p: *Parser) ParseError![]Stmt {
        var top: std.ArrayList(Stmt) = .empty;
        while (p.peek() != .end) {
            if (p.peek() == .kw_fn) {
                try p.function();
            } else {
                try top.append(p.alloc, try p.statement());
            }
        }
        return top.items;
    }

    fn function(p: *Parser) ParseError!void {
        p.pos += 1; // fn
        const at = try p.expectIdent();
        const name = p.nameAt(at);
        if (p.funcs[name] != null) {
            p.pos = at;
            return error.Syntax;
        }
        try p.expect(.l_paren);
        const saved = p.openScope(); // the parameters belong to the body's scope
        var params: std.ArrayList(u32) = .empty;
        if (!p.accept(.r_paren)) {
            while (true) {
                try params.append(p.alloc, try p.declare(try p.expectIdent()));
                if (!p.accept(.comma)) break;
            }
            try p.expect(.r_paren);
        }
        p.in_function = true;
        const body = try p.blockBody();
        p.in_function = false;
        p.closeScope(saved);
        p.funcs[name] = .{ .params = params.items, .body = body };
    }

    /// Parses "{ statements }" without opening a scope.
    fn blockBody(p: *Parser) ParseError![]Stmt {
        try p.expect(.l_brace);
        var body: std.ArrayList(Stmt) = .empty;
        while (!p.accept(.r_brace)) try body.append(p.alloc, try p.statement());
        return body.items;
    }

    fn block(p: *Parser) ParseError![]Stmt {
        const saved = p.openScope();
        const body = try p.blockBody();
        p.closeScope(saved);
        return body;
    }

    fn ifStatement(p: *Parser) ParseError!Stmt {
        const line_ = p.line();
        p.pos += 1; // if
        try p.expect(.l_paren);
        const cond = try p.expr();
        try p.expect(.r_paren);
        const then = try p.block();
        var otherwise: []Stmt = &.{};
        if (p.accept(.kw_else)) {
            if (p.peek() == .kw_if) {
                otherwise = try p.alloc.alloc(Stmt, 1);
                otherwise[0] = try p.ifStatement();
            } else {
                otherwise = try p.block();
            }
        }
        return .{ .if_else = .{ .line = line_, .cond = cond, .then = then, .otherwise = otherwise } };
    }

    fn statement(p: *Parser) ParseError!Stmt {
        const tok = p.toks[p.pos];
        const s: Stmt = switch (tok.tag) {
            .kw_let => blk: {
                p.pos += 1;
                const name = try p.declare(try p.expectIdent());
                try p.expect(.assign);
                break :blk .{ .let = .{ .name = name, .value = try p.expr() } };
            },
            .kw_print => blk: {
                p.pos += 1;
                break :blk .{ .print = try p.expr() };
            },
            .kw_if => return p.ifStatement(),
            .kw_while => {
                p.pos += 1;
                try p.expect(.l_paren);
                const cond = try p.expr();
                try p.expect(.r_paren);
                p.loop_depth += 1;
                const body = try p.block();
                p.loop_depth -= 1;
                return .{ .loop = .{ .line = tok.line, .cond = cond, .body = body } };
            },
            .kw_break, .kw_continue => blk: {
                if (p.loop_depth == 0) return error.Syntax;
                p.pos += 1;
                break :blk if (tok.tag == .kw_break) .break_loop else .continue_loop;
            },
            .kw_return => blk: {
                if (!p.in_function) return error.Syntax;
                p.pos += 1;
                break :blk .{ .return_value = if (p.peek() == .semicolon) null else try p.expr() };
            },
            .l_brace => return .{ .block = try p.block() },
            else => blk: {
                const e = try p.expr();
                if (tok.tag == .ident and p.peek() == .assign and isTarget(e)) {
                    p.pos += 1;
                    break :blk .{ .assign = .{ .target = e, .value = try p.expr() } };
                }
                break :blk .{ .expr = e };
            },
        };
        try p.expect(.semicolon);
        return s;
    }

    fn isTarget(target: *const Expr) bool {
        var e = target;
        while (e.kind == .index) e = e.kind.index.a;
        return e.kind == .variable;
    }

    fn expr(p: *Parser) ParseError!*Expr {
        var e = try p.andExpr();
        while (p.peek() == .or_or) {
            const line_ = p.line();
            p.pos += 1;
            e = try p.newExpr(line_, .{ .logical_or = .{ .a = e, .b = try p.andExpr() } });
        }
        return e;
    }

    fn andExpr(p: *Parser) ParseError!*Expr {
        var e = try p.equality();
        while (p.peek() == .and_and) {
            const line_ = p.line();
            p.pos += 1;
            e = try p.newExpr(line_, .{ .logical_and = .{ .a = e, .b = try p.equality() } });
        }
        return e;
    }

    /// Parses the right operand with `operand` and builds `a op b`.
    fn binary(p: *Parser, a: *Expr, comptime operand: fn (*Parser) ParseError!*Expr) ParseError!*Expr {
        const tok = p.toks[p.pos];
        p.pos += 1;
        return p.newExpr(tok.line, .{ .binary = .{ .op = tok.tag, .a = a, .b = try operand(p) } });
    }

    // Comparisons do not chain: at most one operator per level.
    fn equality(p: *Parser) ParseError!*Expr {
        const e = try p.relation();
        return switch (p.peek()) {
            .eq, .ne => p.binary(e, relation),
            else => e,
        };
    }

    fn relation(p: *Parser) ParseError!*Expr {
        const e = try p.sum();
        return switch (p.peek()) {
            .lt, .le, .gt, .ge => p.binary(e, sum),
            else => e,
        };
    }

    fn sum(p: *Parser) ParseError!*Expr {
        var e = try p.product();
        while (p.peek() == .plus or p.peek() == .minus) e = try p.binary(e, product);
        return e;
    }

    fn product(p: *Parser) ParseError!*Expr {
        var e = try p.unary();
        while (true) {
            switch (p.peek()) {
                .star, .slash, .percent => e = try p.binary(e, unary),
                else => return e,
            }
        }
    }

    fn unary(p: *Parser) ParseError!*Expr {
        const tok = p.toks[p.pos];
        if (tok.tag != .minus and tok.tag != .bang) return p.postfix();
        p.pos += 1;
        const a = try p.unary();
        return p.newExpr(tok.line, if (tok.tag == .minus) .{ .neg = a } else .{ .not = a });
    }

    fn postfix(p: *Parser) ParseError!*Expr {
        var e = try p.primary();
        while (p.peek() == .l_bracket) {
            const line_ = p.line();
            p.pos += 1;
            const index = try p.expr();
            try p.expect(.r_bracket);
            e = try p.newExpr(line_, .{ .index = .{ .a = e, .b = index } });
        }
        return e;
    }

    /// Parses `[ args ] close`.
    fn items(p: *Parser, close: Tag) ParseError![]*Expr {
        var list: std.ArrayList(*Expr) = .empty;
        if (p.accept(close)) return list.items;
        while (true) {
            try list.append(p.alloc, try p.expr());
            if (!p.accept(.comma)) break;
        }
        try p.expect(close);
        return list.items;
    }

    fn primary(p: *Parser) ParseError!*Expr {
        const tok = p.toks[p.pos];
        switch (tok.tag) {
            .int, .ident, .kw_array, .kw_len, .l_paren, .l_bracket => p.pos += 1,
            else => return error.Syntax,
        }
        switch (tok.tag) {
            .int => return p.newExpr(tok.line, .{ .int = tok.value }),
            .ident => {
                const name: u32 = @intCast(tok.value);
                if (!p.accept(.l_paren)) return p.newExpr(tok.line, .{ .variable = name });
                return p.newExpr(tok.line, .{ .call = .{ .name = name, .args = try p.items(.r_paren) } });
            },
            .kw_array, .kw_len => {
                try p.expect(.l_paren);
                const a = try p.expr();
                try p.expect(.r_paren);
                return p.newExpr(tok.line, if (tok.tag == .kw_array) .{ .new_array = a } else .{ .len = a });
            },
            .l_paren => {
                const e = try p.expr();
                try p.expect(.r_paren);
                return e;
            },
            .l_bracket => return p.newExpr(tok.line, .{ .list = try p.items(.r_bracket) }),
            else => unreachable,
        }
    }
};

// ---------------- Runtime ----------------

const Array = struct {
    items: []Value,
    printing: bool = false, // set while print is inside this array
};

const Value = union(enum) {
    int: i64,
    arr: *Array,
};

const Var = struct { name: u32, value: Value };

const Flow = union(enum) {
    normal,
    break_loop,
    continue_loop,
    return_value: Value,
};

const hidden = std.math.maxInt(u32); // name of an argument slot before the call starts

/// On error.Runtime, `err_line` and `err_kind` describe the error.
const RunError = error{ Runtime, OutOfMemory, WriteFailed };

const Interp = struct {
    alloc: Allocator,
    funcs: []const ?Func,
    out: *std.Io.Writer,
    vars: std.ArrayList(Var) = .empty, // all variables of all active calls
    frame_base: usize = 0, // where the current call's variables start
    depth: u32 = 0,
    err_line: u32 = 0,
    err_kind: []const u8 = "",

    fn fail(in: *Interp, line: u32, kind: []const u8) RunError {
        in.err_line = line;
        in.err_kind = kind;
        return error.Runtime;
    }

    fn asInt(in: *Interp, v: Value, line: u32) RunError!i64 {
        return switch (v) {
            .int => |n| n,
            .arr => in.fail(line, "type error"),
        };
    }

    fn newArray(in: *Interp, len: usize) RunError!Value {
        const a = try in.alloc.create(Array);
        a.* = .{ .items = try in.alloc.alloc(Value, len) };
        return .{ .arr = a };
    }

    /// Checks an indexing operation and returns the element.
    fn element(in: *Interp, arr: Value, index: Value, line: u32) RunError!*Value {
        if (arr != .arr or index != .int) return in.fail(line, "type error");
        const i = index.int;
        if (i < 0 or i >= arr.arr.items.len) return in.fail(line, "index out of range");
        return &arr.arr.items[@intCast(i)];
    }

    /// Returns the slot of the variable `name` in the current call.
    fn findVar(in: *Interp, name: u32, line: u32) RunError!usize {
        var i = in.vars.items.len;
        while (i > in.frame_base) {
            i -= 1;
            if (in.vars.items[i].name == name) return i;
        }
        return in.fail(line, "undefined variable");
    }

    fn call(in: *Interp, name: u32, args: []*Expr, line: u32) RunError!Value {
        const f = in.funcs[name] orelse return in.fail(line, "undefined function");
        if (f.params.len != args.len) return in.fail(line, "wrong argument count");
        const first = in.vars.items.len;
        for (args) |arg| {
            const v = try in.eval(arg);
            try in.vars.append(in.alloc, .{ .name = hidden, .value = v });
        }
        if (in.depth == max_calls) return in.fail(line, "stack overflow");
        for (in.vars.items[first..], f.params) |*slot, param| slot.name = param;
        const saved_base = in.frame_base;
        in.frame_base = first;
        in.depth += 1;
        const flow = try in.execList(f.body);
        in.depth -= 1;
        in.frame_base = saved_base;
        in.vars.shrinkRetainingCapacity(first);
        return switch (flow) {
            .return_value => |v| v,
            else => .{ .int = 0 },
        };
    }

    fn binary(in: *Interp, op: Tag, a: Value, b: Value, line: u32) RunError!Value {
        if (op == .eq or op == .ne) {
            const equal = switch (a) {
                .int => |x| if (b == .int) x == b.int else return in.fail(line, "type error"),
                .arr => |x| if (b == .arr) x == b.arr else return in.fail(line, "type error"),
            };
            return .{ .int = @intFromBool(equal == (op == .eq)) };
        }
        const x = try in.asInt(a, line);
        const y = try in.asInt(b, line);
        const r: struct { i64, u1 } = switch (op) {
            .plus => @addWithOverflow(x, y),
            .minus => @subWithOverflow(x, y),
            .star => @mulWithOverflow(x, y),
            .slash, .percent => blk: {
                if (y == 0) return in.fail(line, "division by zero");
                if (y == -1) { // avoids the trap on minInt / -1
                    if (op == .percent) break :blk .{ 0, 0 };
                    break :blk @subWithOverflow(0, x);
                }
                break :blk .{ if (op == .slash) @divTrunc(x, y) else @rem(x, y), 0 };
            },
            .lt => .{ @intFromBool(x < y), 0 },
            .le => .{ @intFromBool(x <= y), 0 },
            .gt => .{ @intFromBool(x > y), 0 },
            .ge => .{ @intFromBool(x >= y), 0 },
            else => unreachable,
        };
        if (r[1] != 0) return in.fail(line, "overflow");
        return .{ .int = r[0] };
    }

    fn eval(in: *Interp, e: *const Expr) RunError!Value {
        const line = e.line;
        switch (e.kind) {
            .int => |v| return .{ .int = v },
            .variable => |name| return in.vars.items[try in.findVar(name, line)].value,
            .call => |c| return in.call(c.name, c.args, line),
            .new_array => |a| {
                const n = try in.asInt(try in.eval(a), line);
                if (n < 0) return in.fail(line, "negative size");
                const arr = try in.newArray(@intCast(n));
                @memset(arr.arr.items, .{ .int = 0 });
                return arr;
            },
            .len => |a| switch (try in.eval(a)) {
                .arr => |arr| return .{ .int = @intCast(arr.items.len) },
                .int => return in.fail(line, "type error"),
            },
            .list => |list| {
                const arr = try in.newArray(list.len);
                for (list, 0..) |item, i| {
                    const v = try in.eval(item);
                    arr.arr.items[i] = v;
                }
                return arr;
            },
            .index => |ix| {
                const arr = try in.eval(ix.a);
                const index = try in.eval(ix.b);
                return (try in.element(arr, index, line)).*;
            },
            .neg => |a| {
                const x = try in.asInt(try in.eval(a), line);
                if (x == std.math.minInt(i64)) return in.fail(line, "overflow");
                return .{ .int = -x };
            },
            .not => |a| return .{ .int = @intFromBool(try in.asInt(try in.eval(a), line) == 0) },
            .logical_and => |pair| {
                if (try in.asInt(try in.eval(pair.a), line) == 0) return .{ .int = 0 };
                return .{ .int = @intFromBool(try in.asInt(try in.eval(pair.b), line) != 0) };
            },
            .logical_or => |pair| {
                if (try in.asInt(try in.eval(pair.a), line) != 0) return .{ .int = 1 };
                return .{ .int = @intFromBool(try in.asInt(try in.eval(pair.b), line) != 0) };
            },
            .binary => |bin| {
                const a = try in.eval(bin.a);
                const b = try in.eval(bin.b);
                return in.binary(bin.op, a, b, line);
            },
        }
    }

    fn print(in: *Interp, v: Value) RunError!void {
        const arr = switch (v) {
            .int => |n| return in.out.print("{d}", .{n}),
            .arr => |arr| arr,
        };
        arr.printing = true;
        try in.out.writeByte('[');
        for (arr.items, 0..) |item, i| {
            if (i > 0) try in.out.writeAll(", ");
            if (item == .arr and item.arr.printing) {
                try in.out.writeAll("[...]");
            } else {
                try in.print(item);
            }
        }
        try in.out.writeByte(']');
        arr.printing = false;
    }

    /// Runs a block in a fresh scope: its variables vanish when it ends.
    fn execBlock(in: *Interp, body: []const Stmt) RunError!Flow {
        const mark = in.vars.items.len;
        const flow = try in.execList(body);
        in.vars.shrinkRetainingCapacity(mark);
        return flow;
    }

    fn execList(in: *Interp, body: []const Stmt) RunError!Flow {
        for (body) |*s| {
            const flow = try in.exec(s);
            if (flow != .normal) return flow;
        }
        return .normal;
    }

    fn exec(in: *Interp, s: *const Stmt) RunError!Flow {
        switch (s.*) {
            .let => |let| {
                const v = try in.eval(let.value);
                try in.vars.append(in.alloc, .{ .name = let.name, .value = v });
            },
            .assign => |assign| switch (assign.target.kind) {
                .variable => |name| {
                    const slot = try in.findVar(name, assign.target.line);
                    const v = try in.eval(assign.value);
                    in.vars.items[slot].value = v;
                },
                .index => |ix| {
                    // Evaluating ix.a finds the variable and applies all indexes but the last.
                    const arr = try in.eval(ix.a);
                    const index = try in.eval(ix.b);
                    const v = try in.eval(assign.value);
                    (try in.element(arr, index, assign.target.line)).* = v;
                },
                else => unreachable, // the parser only accepts variables and indexes as targets
            },
            .expr => |e| _ = try in.eval(e),
            .print => |e| {
                try in.print(try in.eval(e));
                try in.out.writeByte('\n');
            },
            .if_else => |st| {
                const taken = try in.asInt(try in.eval(st.cond), st.line) != 0;
                return in.execBlock(if (taken) st.then else st.otherwise);
            },
            .loop => |st| {
                while (try in.asInt(try in.eval(st.cond), st.line) != 0) {
                    switch (try in.execBlock(st.body)) {
                        .break_loop => break,
                        .return_value => |v| return .{ .return_value = v },
                        .normal, .continue_loop => {},
                    }
                }
            },
            .break_loop => return .break_loop,
            .continue_loop => return .continue_loop,
            .return_value => |e| {
                const v: Value = if (e) |x| try in.eval(x) else .{ .int = 0 };
                return .{ .return_value = v };
            },
            .block => |body| return in.execBlock(body),
        }
        return .normal;
    }
};

fn run(alloc: Allocator, src: []const u8, out: *std.Io.Writer) !void {
    const lexed = try lex(alloc, src);
    const funcs = try alloc.alloc(?Func, lexed.nnames);
    @memset(funcs, null);
    var parser: Parser = .{ .alloc = alloc, .toks = lexed.toks, .funcs = funcs };
    const program = parser.program() catch |err| switch (err) {
        error.Syntax => return out.print("SYNTAX ERROR line {d}\n", .{lexed.toks[parser.pos].line}),
        else => return err,
    };
    var interp: Interp = .{ .alloc = alloc, .funcs = funcs, .out = out };
    _ = interp.execList(program) catch |err| switch (err) {
        error.Runtime => return out.print("RUNTIME ERROR line {d}: {s}\n", .{ interp.err_line, interp.err_kind }),
        else => return err,
    };
}

const Job = struct {
    alloc: Allocator,
    src: []const u8,
    out: *std.Io.Writer,
    result: anyerror!void = {},

    fn start(job: *Job) void {
        job.result = run(job.alloc, job.src, job.out);
    }
};

pub fn main(init: std.process.Init) !void {
    const io = init.io;
    const alloc = init.arena.allocator();

    var in_buf: [64 * 1024]u8 = undefined;
    var stdin = std.Io.File.stdin().reader(io, &in_buf);
    const src = try stdin.interface.allocRemaining(alloc, .unlimited);

    var out_buf: [64 * 1024]u8 = undefined;
    var stdout = std.Io.File.stdout().writer(io, &out_buf);
    const w = &stdout.interface;

    var job: Job = .{ .alloc = alloc, .src = src, .out = w };
    const thread = try std.Thread.spawn(.{ .stack_size = stack_size }, Job.start, .{&job});
    thread.join();
    try job.result;
    try w.flush();
}
