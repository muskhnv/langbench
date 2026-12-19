#include <algorithm>
#include <cstdio>
#include <iostream>
#include <iterator>
#include <string>
#include <unordered_map>
#include <vector>

int main() {
    std::ios::sync_with_stdio(false);
    std::string data((std::istreambuf_iterator<char>(std::cin)), std::istreambuf_iterator<char>());
    size_t pos = data.find('\n');
    std::string first = data.substr(0, pos == std::string::npos ? data.size() : pos);
    long long K = std::stoll(first);
    size_t start = (pos == std::string::npos) ? data.size() : pos + 1;

    std::unordered_map<std::string, long long> cnt;
    cnt.reserve(1 << 16);
    std::string word;
    for (size_t i = start; i <= data.size(); ++i) {
        unsigned char c = i < data.size() ? (unsigned char)data[i] : 0;
        if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z')) {
            word.push_back((char)(c | 0x20));
        } else if (!word.empty()) {
            ++cnt[word];
            word.clear();
        }
    }
    std::vector<std::pair<std::string, long long>> v(cnt.begin(), cnt.end());
    std::sort(v.begin(), v.end(), [](const auto& a, const auto& b) {
        if (a.second != b.second) return a.second > b.second;
        return a.first < b.first;
    });
    std::string out;
    for (size_t i = 0; i < v.size() && (long long)i < K; ++i) {
        out += v[i].first;
        out += ' ';
        out += std::to_string(v[i].second);
        out += '\n';
    }
    fwrite(out.data(), 1, out.size(), stdout);
}
