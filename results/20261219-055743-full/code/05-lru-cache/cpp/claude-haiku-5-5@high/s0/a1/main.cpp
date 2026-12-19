#include <bits/stdc++.h>
using namespace std;

int main() {
    ios::sync_with_stdio(false);
    cin.tie(nullptr);

    long long C, Q;
    cin >> C >> Q;

    // list: front = most recently used; stores (key, value)
    list<pair<long long, long long>> lst;
    map<long long, list<pair<long long, long long>>::iterator> idx;

    string out;
    out.reserve(1 << 20);

    for (long long i = 0; i < Q; ++i) {
        string op;
        cin >> op;
        if (op == "PUT") {
            long long k, v;
            cin >> k >> v;
            auto it = idx.find(k);
            if (it != idx.end()) {
                it->second->second = v;
                lst.splice(lst.begin(), lst, it->second);
            } else {
                if ((long long)lst.size() >= C) {
                    auto &back = lst.back();
                    out += "EVICT ";
                    out += to_string(back.first);
                    out += '\n';
                    idx.erase(back.first);
                    lst.pop_back();
                }
                lst.emplace_front(k, v);
                idx[k] = lst.begin();
            }
        } else if (op == "GET") {
            long long k;
            cin >> k;
            auto it = idx.find(k);
            if (it != idx.end()) {
                out += to_string(it->second->second);
                out += '\n';
                lst.splice(lst.begin(), lst, it->second);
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

    cout << out;
    return 0;
}
