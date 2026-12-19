```cpp
#include <iostream>
#include <string>
#include <vector>
#include <utility>

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);

    std::string s;
    while (std::getline(std::cin, s)) {
        // Strip a trailing carriage return, if any.
        if (!s.empty() && s.back() == '\r') {
            s.pop_back();
        }

        std::vector<std::pair<char, int>> st;
        int n = static_cast<int>(s.size());
        bool err = false;
        bool inStr = false;
        int strStart = 0;

        for (int i = 0; i < n; ++i) {
            char c = s[i];
            int col = i + 1;

            if (inStr) {
                if (c == '\\') {
                    if (i + 1 < n) {
                        ++i; // escaped character is skipped
                    }
                    // else: backslash at end escapes nothing
                } else if (c == '"') {
                    inStr = false;
                }
                continue;
            }

            if (c == '"') {
                inStr = true;
                strStart = col;
            } else if (c == '(' || c == '[' || c == '{') {
                st.emplace_back(c, col);
            } else if (c == ')' || c == ']' || c == '}') {
                bool match = false;
                if (!st.empty()) {
                    char t = st.back().first;
                    match = (c == ')' && t == '(') ||
                            (c == ']' && t == '[') ||
                            (c == '}' && t == '{');
                }
                if (!match) {
                    std::cout << "ERR " << col << " unexpected " << c << "\n";
                    err = true;
                    break;
                }
                st.pop_back();
            }
        }

        if (err) {
            continue;
        }
        if (inStr) {
            std::cout << "ERR " << strStart << " unterminated string\n";
        } else if (!st.empty()) {
            std::cout << "ERR " << st[0].second << " unclosed " << st[0].first << "\n";
        } else {
            std::cout << "OK\n";
        }
    }

    return 0;
}
```