The approach is a recursive-descent parser that follows the grammar directly. A syntax error is signalled by an exception, so the whole line is checked before any division-by-zero result is reported. Division by a zero divisor sets a flag and skips the operation, so evaluation never crashes. Each line is processed independently, and both a line with no trailing newline and an empty line are handled.

```cpp
#include <bits/stdc++.h>
using namespace std;

struct SyntaxErr {};

static string s;
static size_t pos;
static bool divZero;

static void skipWs() {
    while (pos < s.size() && (s[pos] == ' ' || s[pos] == '\t')) ++pos;
}

static long long parseExpr();

static long long parsePrimary() {
    skipWs();
    if (pos >= s.size()) throw SyntaxErr{};
    if (s[pos] == '(') {
        ++pos;
        long long v = parseExpr();
        skipWs();
        if (pos >= s.size() || s[pos] != ')') throw SyntaxErr{};
        ++pos;
        return v;
    }
    if (s[pos] >= '0' && s[pos] <= '9') {
        long long v = 0;
        while (pos < s.size() && s[pos] >= '0' && s[pos] <= '9') {
            v = v * 10 + (s[pos] - '0');
            ++pos;
        }
        return v;
    }
    throw SyntaxErr{};
}

static long long parseUnary() {
    skipWs();
    if (pos < s.size() && s[pos] == '-') {
        ++pos;
        long long v = parseUnary();
        return -v;
    }
    return parsePrimary();
}

static long long parseTerm() {
    long long v = parseUnary();
    while (true) {
        skipWs();
        if (pos >= s.size()) break;
        char c = s[pos];
        if (c == '*') {
            ++pos;
            long long r = parseUnary();
            v = v * r;
        } else if (c == '/') {
            ++pos;
            long long r = parseUnary();
            if (r == 0) { divZero = true; v = 0; }
            else v = v / r;
        } else if (c == '%') {
            ++pos;
            long long r = parseUnary();
            if (r == 0) { divZero = true; v = 0; }
            else v = v % r;
        } else {
            break;
        }
    }
    return v;
}

static long long parseExpr() {
    long long v = parseTerm();
    while (true) {
        skipWs();
        if (pos >= s.size()) break;
        char c = s[pos];
        if (c == '+') {
            ++pos;
            long long r = parseTerm();
            v = v + r;
        } else if (c == '-') {
            ++pos;
            long long r = parseTerm();
            v = v - r;
        } else {
            break;
        }
    }
    return v;
}

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    string line;
    string out;
    while (getline(cin, line)) {
        s = line;
        pos = 0;
        divZero = false;
        try {
            long long v = parseExpr();
            skipWs();
            if (pos != s.size()) throw SyntaxErr{};
            if (divZero) out += "ERROR division by zero\n";
            else {
                out += to_string(v);
                out += '\n';
            }
        } catch (const SyntaxErr&) {
            out += "ERROR syntax\n";
        }
    }
    cout << out;
    return 0;
}
```