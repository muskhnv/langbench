#include <cstdint>
#include <cstdio>
#include <iostream>
#include <iterator>
#include <string>

// Recursive-descent parser; all arithmetic wraps (unsigned) to avoid UB on
// lines where the "fits in range" guarantee might not hold.
struct Parser {
    const char* s;
    size_t n, p = 0;
    bool syntaxErr = false;
    bool divZero = false;

    void ws() {
        while (p < n && (s[p] == ' ' || s[p] == '\t')) ++p;
    }
    static int64_t add(int64_t a, int64_t b) { return (int64_t)((uint64_t)a + (uint64_t)b); }
    static int64_t sub(int64_t a, int64_t b) { return (int64_t)((uint64_t)a - (uint64_t)b); }
    static int64_t mul(int64_t a, int64_t b) { return (int64_t)((uint64_t)a * (uint64_t)b); }

    int64_t expr() {
        int64_t v = term();
        if (syntaxErr) return 0;
        for (;;) {
            ws();
            if (p < n && (s[p] == '+' || s[p] == '-')) {
                char op = s[p++];
                int64_t r = term();
                if (syntaxErr) return 0;
                v = op == '+' ? add(v, r) : sub(v, r);
            } else {
                return v;
            }
        }
    }
    int64_t term() {
        int64_t v = unary();
        if (syntaxErr) return 0;
        for (;;) {
            ws();
            if (p < n && (s[p] == '*' || s[p] == '/' || s[p] == '%')) {
                char op = s[p++];
                int64_t r = unary();
                if (syntaxErr) return 0;
                if (op == '*') {
                    v = mul(v, r);
                } else if (r == 0) {
                    divZero = true;
                    v = 0;
                } else if (r == -1) {
                    v = op == '/' ? sub(0, v) : 0;
                } else {
                    v = op == '/' ? v / r : v % r;
                }
            } else {
                return v;
            }
        }
    }
    int64_t unary() {
        size_t negs = 0;
        for (;;) {
            ws();
            if (p < n && s[p] == '-') {
                ++negs;
                ++p;
            } else {
                break;
            }
        }
        int64_t v = primary();
        if (syntaxErr) return 0;
        if (negs & 1) v = sub(0, v);
        return v;
    }
    int64_t primary() {
        ws();
        if (p >= n) {
            syntaxErr = true;
            return 0;
        }
        if (s[p] == '(') {
            ++p;
            int64_t v = expr();
            if (syntaxErr) return 0;
            ws();
            if (p >= n || s[p] != ')') {
                syntaxErr = true;
                return 0;
            }
            ++p;
            return v;
        }
        if (s[p] >= '0' && s[p] <= '9') {
            uint64_t v = 0;
            while (p < n && s[p] >= '0' && s[p] <= '9') {
                v = v * 10 + (uint64_t)(s[p] - '0');
                ++p;
            }
            return (int64_t)v;
        }
        syntaxErr = true;
        return 0;
    }
};

int main() {
    std::ios::sync_with_stdio(false);
    std::string data((std::istreambuf_iterator<char>(std::cin)), std::istreambuf_iterator<char>());
    std::string out;
    size_t i = 0;
    while (i < data.size()) {
        size_t j = data.find('\n', i);
        if (j == std::string::npos) j = data.size();
        Parser ps{data.data() + i, j - i};
        int64_t v = ps.expr();
        if (!ps.syntaxErr) {
            ps.ws();
            if (ps.p != ps.n) ps.syntaxErr = true;
        }
        if (ps.syntaxErr) out += "ERROR syntax\n";
        else if (ps.divZero) out += "ERROR division by zero\n";
        else {
            out += std::to_string(v);
            out += '\n';
        }
        i = j + 1;
    }
    fwrite(out.data(), 1, out.size(), stdout);
}
