#include <iostream>
#include <string>
#include <vector>
#include <utility>

int main() {
    std::ios::sync_with_stdio(false);
    std::string line;
    while (std::getline(std::cin, line)) {
        std::vector<std::pair<char, int>> st;
        bool inStr = false;
        int strCol = 0;
        bool errored = false;
        std::string out;
        int n = static_cast<int>(line.size());
        for (int i = 0; i < n && !errored; ++i) {
            char c = line[i];
            int col = i + 1;
            if (inStr) {
                if (c == '\\') {
                    if (i + 1 < n) ++i; // skip escaped char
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
                char want = (c == ')') ? '(' : (c == ']') ? '[' : '{';
                if (st.empty() || st.back().first != want) {
                    out = "ERR " + std::to_string(col) + " unexpected " + c;
                    errored = true;
                } else {
                    st.pop_back();
                }
            }
        }
        if (!errored) {
            if (inStr) {
                out = "ERR " + std::to_string(strCol) + " unterminated string";
            } else if (!st.empty()) {
                out = "ERR " + std::to_string(st[0].second) + " unclosed " + st[0].first;
            } else {
                out = "OK";
            }
        }
        std::cout << out << '\n';
    }
    return 0;
}
