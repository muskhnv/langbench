```cpp
#include <bits/stdc++.h>
using namespace std;

typedef long long ll;

struct SplitMixHash {
    size_t operator()(ll x) const {
        uint64_t z = (uint64_t)x + 0x9e3779b97f4a7c15ULL;
        z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
        z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
        return (size_t)(z ^ (z >> 31));
    }
};

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);

    ll C, Q;
    cin >> C >> Q;

    list<pair<ll, ll>> lst;
    unordered_map<ll, list<pair<ll, ll>>::iterator, SplitMixHash> mp;
    mp.reserve((size_t)min<ll>(C, 1 << 20) * 2 + 16);

    string out;
    out.reserve(1 << 20);

    for (ll i = 0; i < Q; i++) {
        string op;
        cin >> op;
        if (op == "PUT") {
            ll k, v;
            cin >> k >> v;
            auto it = mp.find(k);
            if (it != mp.end()) {
                lst.splice(lst.begin(), lst, it->second);
                it->second->second = v;
            } else {
                if ((ll)lst.size() >= C) {
                    ll ek = lst.back().first;
                    out += "EVICT ";
                    out += to_string(ek);
                    out += '\n';
                    mp.erase(ek);
                    lst.pop_back();
                }
                lst.push_front({k, v});
                mp[k] = lst.begin();
            }
        } else {
            ll k;
            cin >> k;
            auto it = mp.find(k);
            if (it != mp.end()) {
                lst.splice(lst.begin(), lst, it->second);
                out += to_string(it->second->second);
                out += '\n';
            } else {
                out += "NONE\n";
            }
        }
    }

    out += "STATE";
    for (auto &p : lst) {
        out += ' ';
        out += to_string(p.first);
    }
    out += '\n';

    fwrite(out.data(), 1, out.size(), stdout);
    return 0;
}
```