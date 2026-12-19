The program reads each line and evaluates it with a recursive-descent parser that follows the grammar.

- **Syntax checking.** Spaces and tabs are skipped before every token. Any other unexpected character throws a syntax error. So do a missing operand, an unclosed parenthesis, or leftover input after a complete expression. Empty and whitespace-only lines fail because `primary` finds no token.
- **Division by zero.** It is recorded in a flag and does not stop evaluation. The zero-divisor operation yields 0 and parsing continues, so a syntax error later in the same line still takes priority over division by zero.
- **Arithmetic.** C++ `/` and `%` on `long long` already truncate toward zero, and the remainder takes the sign of the dividend, which matches the required semantics. The problem guarantees every intermediate value stays within ±10^18, so 64-bit arithmetic cannot overflow.
- **Recursion depth.** Nesting is bounded by 1000 parentheses and 1000 consecutive unary minus signs. That gives a few thousand stack frames at most, which is safe.

```cpp
#include <bits/stdc++.h>
using namespace std;

struct SyntaxErr {};

static string s;
static size_t p;
static bool divz;

static void ws() { while (p < s.size() && (s[p] == ' ' || s[p] == '\t')) p++; }

static long long expr();

static long long primary() {
    ws();
    if (p >= s.size()) throw SyntaxErr();
    if (s[p] == '(') {
        p++;
        long long v = expr();
        ws();
        if (p >= s.size() || s[p] != ')') throw SyntaxErr();
        p++;
        return v;
    }
    if (isdigit((unsigned char)s[p])) {
        long long v = 0;
        while (p < s.size() && isdigit((unsigned char)s[p])) {
            v = v * 10 + (s[p] - '0');
            if (v > (long long)2e18) v = (long long)2e18; // shouldn't happen
            p++;
        }
        return v;
    }
    throw SyntaxErr();
}

static long long unary() {
    ws();
    if (p < s.size() && s[p] == '-') {
        p++;
        return -unary();
    }
    return primary();
}

static long long term() {
    long long v = unary();
    while (true) {
        ws();
        if (p < s.size() && (s[p] == '*' || s[p] == '/' || s[p] == '%')) {
            char op = s[p++];
            long long r = unary();
            if (op == '*') v = v * r;
            else if (r == 0) { divz = true; v = 0; }
            else if (op == '/') v = v / r;
            else v = v % r;
        } else break;
    }
    return v;
}

static long long expr() {
    long long v = term();
    while (true) {
        ws();
        if (p < s.size() && (s[p] == '+' || s[p] == '-')) {
            char op = s[p++];
            long long r = term();
            if (op == '+') v += r; else v -= r;
        } else break;
    }
    return v;
}

int main() {
    ios::sync_with_stdio(false);
    string out;
    while (getline(cin, s)) {
        p = 0; divz = false;
        try {
            long long v = expr();
            ws();
            if (p != s.size()) throw SyntaxErr();
            if (divz) out += "ERROR division by zero\n";
            else out += to_string(v) + "\n";
        } catch (SyntaxErr&) {
            out += "ERROR syntax\n";
        }
    }
    cout << out;
    return 0;
}
```