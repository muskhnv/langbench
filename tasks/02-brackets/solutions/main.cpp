#include <cstdio>
#include <iostream>
#include <iterator>
#include <string>
#include <vector>

static std::string check(const char* s, size_t n) {
    std::vector<std::pair<char, size_t>> st;  // opening char, column
    bool inStr = false;
    size_t strCol = 0;
    for (size_t i = 0; i < n; ++i) {
        char c = s[i];
        size_t col = i + 1;
        if (inStr) {
            if (c == '\\') {
                ++i;  // skip escaped char (if any)
            } else if (c == '"') {
                inStr = false;
            }
            continue;
        }
        if (c == '"') {
            inStr = true;
            strCol = col;
        } else if (c == '(' || c == '[' || c == '{') {
            st.push_back({c, col});
        } else if (c == ')' || c == ']' || c == '}') {
            char want = c == ')' ? '(' : c == ']' ? '[' : '{';
            if (st.empty() || st.back().first != want) {
                return "ERR " + std::to_string(col) + " unexpected " + c;
            }
            st.pop_back();
        }
    }
    if (inStr) return "ERR " + std::to_string(strCol) + " unterminated string";
    if (!st.empty()) return "ERR " + std::to_string(st.front().second) + " unclosed " + st.front().first;
    return "OK";
}

int main() {
    std::ios::sync_with_stdio(false);
    std::string data((std::istreambuf_iterator<char>(std::cin)), std::istreambuf_iterator<char>());
    std::string out;
    size_t i = 0;
    while (i < data.size()) {
        size_t j = data.find('\n', i);
        if (j == std::string::npos) j = data.size();
        out += check(data.data() + i, j - i);
        out += '\n';
        i = j + 1;
    }
    fwrite(out.data(), 1, out.size(), stdout);
}
