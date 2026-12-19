#include <cstdint>
#include <cstdio>
#include <iostream>
#include <iterator>
#include <list>
#include <string>
#include <unordered_map>
#include <utility>

int main() {
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    long long C, Q;
    if (!(std::cin >> C >> Q)) return 0;
    std::list<std::pair<int64_t, int64_t>> lru;  // front = most recent
    std::unordered_map<int64_t, std::list<std::pair<int64_t, int64_t>>::iterator> pos;
    pos.reserve((size_t)C * 2 + 16);
    std::string out;
    std::string op;
    for (long long i = 0; i < Q; ++i) {
        std::cin >> op;
        if (op == "PUT") {
            int64_t k, v;
            std::cin >> k >> v;
            auto it = pos.find(k);
            if (it != pos.end()) {
                it->second->second = v;
                lru.splice(lru.begin(), lru, it->second);
            } else {
                if ((long long)lru.size() >= C) {
                    int64_t old = lru.back().first;
                    out += "EVICT ";
                    out += std::to_string(old);
                    out += '\n';
                    pos.erase(old);
                    lru.pop_back();
                }
                lru.emplace_front(k, v);
                pos[k] = lru.begin();
            }
        } else {  // GET
            int64_t k;
            std::cin >> k;
            auto it = pos.find(k);
            if (it == pos.end()) {
                out += "NONE\n";
            } else {
                lru.splice(lru.begin(), lru, it->second);
                out += std::to_string(it->second->second);
                out += '\n';
            }
        }
    }
    out += "STATE";
    for (auto& kv : lru) {
        out += ' ';
        out += std::to_string(kv.first);
    }
    out += '\n';
    fwrite(out.data(), 1, out.size(), stdout);
}
