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
