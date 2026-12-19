This reads `K`, then scans the rest of standard input byte by byte. Each maximal run of ASCII letters is lowercased and counted in a hash map. The counts are sorted by count descending, then word ascending, and the first `K` are printed.

```cpp
#include <iostream>
#include <iterator>
#include <string>
#include <unordered_map>
#include <vector>
#include <algorithm>
#include <utility>

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);

    long long K = 0;
    std::cin >> K;

    std::string text((std::istreambuf_iterator<char>(std::cin)), std::istreambuf_iterator<char>());

    std::unordered_map<std::string, long long> freq;
    freq.reserve(1 << 16);

    std::string cur;
    for (unsigned char c : text) {
        bool isLetter = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z');
        if (isLetter) {
            if (c >= 'A' && c <= 'Z') c = static_cast<unsigned char>(c - 'A' + 'a');
            cur.push_back(static_cast<char>(c));
        } else {
            if (!cur.empty()) {
                ++freq[cur];
                cur.clear();
            }
        }
    }
    if (!cur.empty()) {
        ++freq[cur];
        cur.clear();
    }

    std::vector<std::pair<std::string, long long>> items(freq.begin(), freq.end());
    std::sort(items.begin(), items.end(), [](const auto& a, const auto& b) {
        if (a.second != b.second) return a.second > b.second;
        return a.first < b.first;
    });

    std::string out;
    long long limit = K < 0 ? 0 : K;
    for (size_t i = 0; i < items.size() && static_cast<long long>(i) < limit; ++i) {
        out += items[i].first;
        out += ' ';
        out += std::to_string(items[i].second);
        out += '\n';
    }
    std::cout << out;
    return 0;
}
```