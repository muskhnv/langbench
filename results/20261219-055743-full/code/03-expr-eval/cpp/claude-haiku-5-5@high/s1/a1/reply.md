```cpp
#include <bits/stdc++.h>
using namespace std;

struct SyntaxError {};

struct Parser {
    const string& s;
    size_t pos = 0;
    size_t n;
    bool dbz = false;

    explicit Parser(const string& str) : s(str), n(str.size()) {}

    void ws() {
        while (pos < n && (s[pos] == ' ' || s[pos] == '\t')) pos++;
    }

    long long expr() {
        long long v = term();
        while (true) {
            ws();
            if (pos < n && (s[pos] == '+' || s[pos] == '-')) {
                char op = s[pos++];
                long long w = term();
                if (op == '+') v = v + w;
                else v = v - w;
            } else {
                break;
            }
        }
        return v;
    }

    long long term() {
        long long v = unary();
        while (true) {
            ws();
            if (pos < n && (s[pos] == '*' || s[pos] == '/' || s[pos] == '%')) {
                char op = s[pos++];
                long long w = unary();
                if (op == '*') {
                    __int128 r = (__int128)v * (__int128)w;
                    v = (long long)r;
                } else {
                    if (w == 0) {
                        dbz = true;
                        v = 0;
                    } else {
                        if (op == '/') v = v / w;
                        else v = v % w;
                    }
                }
            } else {
                break;
            }
        }
        return v;
    }

    long long unary() {
        ws();
        if (pos < n && s[pos] == '-') {
            pos++;
            long long v = unary();
            return -v;
        }
        return primary();
    }

    long long primary() {
        ws();
        if (pos < n && isdigit((unsigned char)s[pos])) {
            __int128 v = 0;
            while (pos < n && isdigit((unsigned char)s[pos])) {
                v = v * 10 + (s[pos] - '0');
                if (v > (__int128)4000000000000000000LL) {
                    // Should not happen given constraints; keep bounded.
                    v = 4000000000000000000LL;
                }
                pos++;
            }
            return (long long)v;
        }
        if (pos < n && s[pos] == '(') {
            pos++;
            long long v = expr();
            ws();
            if (pos < n && s[pos] == ')') {
                pos++;
                return v;
            }
            throw SyntaxError{};
        }
        throw SyntaxError{};
    }
};

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    string line;
    string out;
    while (getline(cin, line)) {
        Parser p(line);
        bool syntax = false;
        long long val = 0;
        try {
            val = p.expr();
            p.ws();
            if (p.pos != p.n) syntax = true;
        } catch (const SyntaxError&) {
            syntax = true;
        }
        if (syntax) {
            out += "ERROR syntax\n";
        } else if (p.dbz) {
            out += "ERROR division by zero\n";
        } else {
            out += to_string(val);
            out += '\n';
        }
    }
    cout << out;
    return 0;
}
```