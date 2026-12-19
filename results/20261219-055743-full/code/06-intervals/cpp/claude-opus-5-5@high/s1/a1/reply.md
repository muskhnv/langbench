Sort the intervals by left endpoint and sweep once, keeping a current merged interval `[cl, cr)`:

- If the next interval has `l ≤ cr`, it overlaps or touches the current one. Extend with `cr = max(cr, r)`.
- Otherwise, close the current interval and start a new one.

Because `l ≤ cr` is used instead of `l < cr`, touching intervals such as `[1, 3)` and `[3, 5)` merge, as required.

The merged intervals are disjoint and lie inside [-10^18, 10^18], so the total length is at most 2·10^18. This fits in a signed 64-bit integer.

When `n = 0`, the program prints `0` for the count and `0` for the total length.

The sort is O(n log n), and input/output is buffered for speed.

```cpp
#include <bits/stdc++.h>
using namespace std;
int main(){
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    int n;
    if(!(cin>>n)) n=0;
    vector<pair<long long,long long>> v(n);
    for(auto&p:v) cin>>p.first>>p.second;
    sort(v.begin(),v.end());
    vector<pair<long long,long long>> res;
    for(auto&p:v){
        if(!res.empty() && p.first<=res.back().second){
            res.back().second=max(res.back().second,p.second);
        } else res.push_back(p);
    }
    long long total=0;
    string out;
    out.reserve(res.size()*44+64);
    out+=to_string(res.size());
    out+='\n';
    for(auto&p:res){
        total+=p.second-p.first;
        out+=to_string(p.first);
        out+=' ';
        out+=to_string(p.second);
        out+='\n';
    }
    out+=to_string(total);
    out+='\n';
    fwrite(out.data(),1,out.size(),stdout);
    return 0;
}
```