```cpp
#include <iostream>
#include <string>
#include <cstddef>

using namespace std;

struct SyntaxErr {};

struct Parser {
    const string& s;
    size_t i = 0;
    bool dz = false;

    explicit Parser(const string& str) : s(str) {}

    void skipws() {
        while (i < s.size() && (s[i] == ' ' || s[i] == '\t')) ++i;
    }

    __int128 expr() {
        __int128 v = term();
        while (true) {
            skipws();
            if (i < s.size() && (s[i] == '+' || s[i] == '-')) {
                char op = s[i++];
                __int128 t = term();
                if (op == '+') v = v + t;
                else v = v - t;
            } else {
                break;
            }
        }
        return v;
    }

    __int128 term() {
        __int128 v = unary();
        while (true) {
            skipws();
            if (i < s.size() && (s[i] == '*' || s[i] == '/' || s[i] == '%')) {
                char op = s[i++];
                __int128 t = unary();
                if (op == '*') {
                    v = v * t;
                } else {
                    if (t == 0) {
                        dz = true;
                        v = 0;
                    } else if (op == '/') {
                        v = v / t;
                    } else {
                        v = v % t;
                    }
                }
            } else {
                break;
            }
        }
        return v;
    }

    __int128 unary() {
        skipws();
        if (i < s.size() && s[i] == '-') {
            ++i;
            return -unary();
        }
        return primary();
    }

    __int128 primary() {
        skipws();
        if (i < s.size() && s[i] >= '0' && s[i] <= '9') {
            __int128 v = 0;
            while (i < s.size() && s[i] >= '0' && s[i] <= '9') {
                v = v * 10 + (s[i] - '0');
                ++i;
            }
            return v;
        }
        if (i < s.size() && s[i] == '(') {
            ++i;
            __int128 v = expr();
            skipws();
            if (i < s.size() && s[i] == ')') {
                ++i;
                return v;
            }
            throw SyntaxErr{};
        }
        throw SyntaxErr{};
    }
};

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    string line;
    while (getline(cin, line)) {
        Parser p(line);
        try {
            __int128 v = p.expr();
            p.skipws();
            if (p.i != line.size()) {
                cout << "ERROR syntax\n";
                continue;
            }
            if (p.dz) {
                cout << "ERROR division by zero\n";
            } else {
                cout << (long long)v << "\n";
            }
        } catch (const SyntaxErr&) {
            cout << "ERROR syntax\n";
        }
    }
    return 0;
}
```