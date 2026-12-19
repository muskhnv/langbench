## Approach

For each line, I scan left to right while tracking:

- **A stack of open brackets**, each stored with its character and 1-based column.
- **A string flag**, plus the column of the opening `"`.

Scanning rules:

- **Inside a string:** a backslash skips the next character. If the backslash is the last character on the line, it escapes nothing and the string stays unterminated. A `"` closes the string. All other characters are ignored.
- **Outside a string:** a `"` opens a string. An opening bracket is pushed. A closing bracket must match the top of the stack. If it does not match, or the stack is empty, the scan stops with `ERR <col> unexpected <char>`. A backslash outside a string is an ordinary character.

When the scan finishes without an early stop:

1. If a string is still open, report `ERR <col> unterminated string` using the opening quote's column.
2. Otherwise, if brackets remain, report the leftmost one still open (the bottom of the stack), since it is the first element pushed.
3. Otherwise, print `OK`.

Because an unexpected closing bracket stops the scan immediately, it takes priority over any later unterminated-string or unclosed-bracket condition.

Lines are read with `getline`, so empty lines produce `OK`. Each line is processed independently in O(length) time.

```cpp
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
```