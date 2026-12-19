Approach:

- Keep a doubly linked list of cache entries, ordered from most to least recently used. The list lives in arrays, using indices from a pool of at most `C` nodes.
- Keep a hash map from key to node index. Use a custom splitmix64 hash and reserve space up front so lookups stay fast.
- Each `GET` and `PUT` is O(1) expected:
  - On a hit, unlink the node and move it to the front.
  - On a `PUT` miss with a full cache, take the tail node, print `EVICT <key>`, erase its key from the map, and reuse that node for the new key.
- Use fast input reading and buffered output, since there can be 500 000 operations.

At the end, walk the list from head to tail to print the `STATE` line.

```cpp
#include <bits/stdc++.h>
using namespace std;

struct SH {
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
    vector<long long> K(C + 1), V(C + 1);
    vector<int> pr(C + 1), nx(C + 1);
    int head = -1, tail = -1, cnt = 0;
    unordered_map<long long, int, SH> mp;
    mp.reserve(C * 2 + 10);
    string out; out.reserve(1 << 20);
    auto unlink = [&](int i) {
        if (pr[i] != -1) nx[pr[i]] = nx[i]; else head = nx[i];
        if (nx[i] != -1) pr[nx[i]] = pr[i]; else tail = pr[i];
    };
    auto pushFront = [&](int i) {
        pr[i] = -1; nx[i] = head;
        if (head != -1) pr[head] = i; else tail = i;
        head = i;
    };
    string op;
    for (long long q = 0; q < Q; q++) {
        if (!readTok(op)) break;
        if (op == "PUT") {
            long long k = readLL(), v = readLL();
            auto it = mp.find(k);
            if (it != mp.end()) {
                int i = it->second; V[i] = v; unlink(i); pushFront(i);
            } else {
                int i;
                if (cnt == C) {
                    i = tail; unlink(i);
                    out += "EVICT "; out += to_string(K[i]); out += '\n';
                    mp.erase(K[i]);
                } else i = cnt++;
                K[i] = k; V[i] = v; pushFront(i); mp[k] = i;
            }
        } else {
            long long k = readLL();
            auto it = mp.find(k);
            if (it == mp.end()) out += "NONE\n";
            else {
                int i = it->second; unlink(i); pushFront(i);
                out += to_string(V[i]); out += '\n';
            }
        }
    }
    out += "STATE";
    for (int i = head; i != -1; i = nx[i]) { out += ' '; out += to_string(K[i]); }
    out += '\n';
    fwrite(out.data(), 1, out.size(), stdout);
    return 0;
}
```