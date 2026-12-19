This reads `K` from the first line, then scans the rest of the input byte by byte, collecting maximal runs of ASCII letters and lowercasing them. Counts go into a hash map, and the entries are sorted by count descending, then word ascending. The first `K` are printed.

```cpp
#include <iostream>
#include <string>
#include <unordered_map>
#include <vector>
#include <algorithm>
#include <iterator>
#include <sstream>

int main() {
    std::ios::sync_with_stdio(false);
    std::string firstLine;
    std::getline(std::cin, firstLine);
    long long K = 0;
    {
        std::istringstream iss(firstLine);
        iss >> K;
    }

    std::string text((std::istreambuf_iterator<char>(std::cin)), std::istreambuf_iterator<char>());

    std::unordered_map<std::string, long long> counts;
    counts.reserve(1 << 16);

    std::string cur;
    for (char c : text) {
        if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z')) {
            if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
            cur.push_back(c);
        } else {
            if (!cur.empty()) {
                ++counts[cur];
                cur.clear();
            }
        }
    }
    if (!cur.empty()) {
        ++counts[cur];
        cur.clear();
    }

    std::vector<std::pair<std::string, long long>> items(counts.begin(), counts.end());
    std::sort(items.begin(), items.end(), [](const auto& a, const auto& b) {
        if (a.second != b.second) return a.second > b.second;
        return a.first < b.first;
    });

    std::string out;
    long long limit = std::min<long long>(K, static_cast<long long>(items.size()));
    for (long long i = 0; i < limit; ++i) {
        out += items[i].first;
        out += ' ';
        out += std::to_string(items[i].second);
        out += '\n';
    }
    std::cout << out;
    return 0;
}
```