#include <iostream>
#include <string>
#include <vector>
#include <utility>

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    std::string line;
    std::string out;
    while (std::getline(std::cin, line)) {
        std::vector<std::pair<char, int>> st; // char, 1-based column
        bool inString = false;
        int strStart = 0;
        bool errored = false;
        size_t n = line.size();
        size_t i = 0;
        while (i < n) {
            char c = line[i];
            int col = static_cast<int>(i) + 1;
            if (inString) {
                if (c == '\\') {
                    if (i + 1 < n) {
                        i += 2;
                        continue;
                    } else {
                        // backslash at end of line escapes nothing
                        i++;
                        continue;
                    }
                } else if (c == '"') {
                    inString = false;
                }
                i++;
                continue;
            }
            if (c == '"') {
                inString = true;
                strStart = col;
                i++;
                continue;
            }
            if (c == '(' || c == '[' || c == '{') {
                st.push_back({c, col});
            } else if (c == ')' || c == ']' || c == '}') {
                char want = (c == ')') ? '(' : (c == ']') ? '[' : '{';
                if (st.empty() || st.back().first != want) {
                    out += "ERR " + std::to_string(col) + " unexpected " + c + "\n";
                    errored = true;
                    break;
                }
                st.pop_back();
            }
            i++;
        }
        if (!errored) {
            if (inString) {
                out += "ERR " + std::to_string(strStart) + " unterminated string\n";
            } else if (!st.empty()) {
                out += "ERR " + std::to_string(st[0].second) + " unclosed " + st[0].first + "\n";
            } else {
                out += "OK\n";
            }
        }
    }
    std::cout << out;
    return 0;
}
