## Approach

Process each line independently with a bracket stack and a string state.

- **Outside strings:** an opening bracket is pushed with its column. A closing bracket must match the top of the stack. If the stack is empty or the top does not match, report `ERR <col> unexpected <char>` and stop scanning that line.
- **Opening quote:** enter string mode and remember the quote's column.
- **Inside strings:** a backslash skips the following character. If the backslash is the last character of the line, it escapes nothing and the string stays unterminated. A `"` closes the string. Brackets are ignored.
- **End of line:**
  - If still inside a string, report `ERR <quote col> unterminated string`.
  - Otherwise, if the stack is non-empty, report the bottom element, which is the leftmost unclosed bracket: `ERR <col> unclosed <char>`.
  - Otherwise print `OK`.

Lines are read with `getline`, so empty lines produce `OK` and a final line without a trailing newline is still handled.

```cpp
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
```