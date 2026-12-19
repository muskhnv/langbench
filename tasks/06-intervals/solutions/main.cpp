#include <algorithm>
#include <cstdio>
#include <utility>
#include <vector>

int main() {
    long n = 0;
    if (std::scanf("%ld", &n) != 1) return 0;
    std::vector<std::pair<long long, long long>> v(n);
    for (auto &p : v) std::scanf("%lld %lld", &p.first, &p.second);
    std::sort(v.begin(), v.end());
    std::vector<std::pair<long long, long long>> m;
    for (auto [l, r] : v) {
        if (!m.empty() && l <= m.back().second) m.back().second = std::max(m.back().second, r);
        else m.emplace_back(l, r);
    }
    long long total = 0;
    std::printf("%zu\n", m.size());
    for (auto [l, r] : m) {
        std::printf("%lld %lld\n", l, r);
        total += r - l;
    }
    std::printf("%lld\n", total);
}
