Approach: keep a doubly linked list of nodes ordered from most to least recently used, plus a hash map from key to node. Every operation then runs in O(1) expected time.

- **List storage.** The list lives in index-based arrays: `prev`, `next`, `key`, `val`. A sentinel node at index 0 marks both ends, and new nodes are allocated sequentially.
  - `sentinel.next` is the most recently used node.
  - `sentinel.prev` is the least recently used node.
- **Node reuse.** On eviction, the evicted node's slot is reused for the new key. This caps the pool at `C + 1` slots, but sizing it at `Q + 2` is also fine.
- **Hash map.** It is `std::unordered_map<long long,int>` with `reserve` called up front. A custom hash (splitmix64) guards against worst-case collisions on adversarial keys.
- **I/O.** Input is read with a fast reader. Output is built up in a string and written once at the end.

```cpp
#include <bits/stdc++.h>
using namespace std;

struct H {
    size_t operator()(long long x) const {
        unsigned long long z = (unsigned long long)x + 0x9e3779b97f4a7c15ULL;
        z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
        z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
        return z ^ (z >> 31);
    }
};

static char buf[1 << 25];
int bl, bp;
int gc() {
    if (bp == bl) { bl = fread(buf, 1, sizeof(buf), stdin); bp = 0; if (bl <= 0) return -1; }
    return buf[bp++];
}
bool readTok(string &s) {
    s.clear(); int c = gc();
    while (c != -1 && isspace(c)) c = gc();
    if (c == -1) return false;
    while (c != -1 && !isspace(c)) { s.push_back((char)c); c = gc(); }
    return true;
}
long long readLL() {
    int c = gc();
    while (c != -1 && isspace(c)) c = gc();
    bool neg = false;
    if (c == '-') { neg = true; c = gc(); } else if (c == '+') c = gc();
    unsigned long long r = 0;
    while (c >= '0' && c <= '9') { r = r * 10 + (c - '0'); c = gc(); }
    return neg ? -(long long)r : (long long)r;
}

int main() {
    long long C = readLL(), Q = readLL();
    size_t N = (size_t)min<long long>(C, Q) + 2;
    vector<int> pv(N), nx(N);
    vector<long long> ky(N), vl(N);
    pv[0] = nx[0] = 0;
    int cnt = 0; // used nodes
    unordered_map<long long, int, H> mp;
    mp.reserve(N * 2);
    auto unlink = [&](int i) { nx[pv[i]] = nx[i]; pv[nx[i]] = pv[i]; };
    auto pushFront = [&](int i) { pv[i] = 0; nx[i] = nx[0]; pv[nx[0]] = i; nx[0] = i; };
    string out, op;
    out.reserve(1 << 20);
    for (long long q = 0; q < Q; q++) {
        if (!readTok(op)) break;
        if (op == "PUT") {
            long long k = readLL(), v = readLL();
            auto it = mp.find(k);
            if (it != mp.end()) {
                int i = it->second;
                vl[i] = v; unlink(i); pushFront(i);
            } else {
                int i;
                if ((long long)mp.size() >= C) {
                    i = pv[0];
                    out += "EVICT "; out += to_string(ky[i]); out += '\n';
                    mp.erase(ky[i]);
                    unlink(i);
                } else {
                    i = ++cnt;
                }
                ky[i] = k; vl[i] = v;
                mp[k] = i;
                pushFront(i);
            }
        } else {
            long long k = readLL();
            auto it = mp.find(k);
            if (it == mp.end()) out += "NONE\n";
            else {
                int i = it->second;
                out += to_string(vl[i]); out += '\n';
                unlink(i); pushFront(i);
            }
        }
    }
    out += "STATE";
    for (int i = nx[0]; i != 0; i = nx[i]) { out += ' '; out += to_string(ky[i]); }
    out += '\n';
    fwrite(out.data(), 1, out.size(), stdout);
    return 0;
}
```