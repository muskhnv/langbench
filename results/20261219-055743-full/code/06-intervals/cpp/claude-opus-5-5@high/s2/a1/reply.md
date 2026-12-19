Sort the intervals by their left end, then sweep once:

1. Keep a current merged interval `[cur_l, cur_r)`.
2. For each next interval, if `l <= cur_r` it overlaps or touches, so extend `cur_r = max(cur_r, r)`.
3. Otherwise, close the current interval and start a new one at `[l, r)`.

Overflow check: every coordinate lies in [-10^18, 10^18] and the merged intervals are disjoint, so the total union length is at most 2·10^18. That fits in a signed 64-bit integer (limit about 9.2·10^18).

Edge case: when `n = 0`, the output is `0` for the count and `0` for the total length.

Complexity: O(n log n) for the sort plus a linear sweep.

```cpp
#include <bits/stdc++.h>
using namespace std;
int main(){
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
    string out;
    out+=to_string(res.size())+"\n";
    long long tot=0;
    for(auto&p:res){
        out+=to_string(p.first)+" "+to_string(p.second)+"\n";
        tot+=p.second-p.first;
    }
    out+=to_string(tot)+"\n";
    fputs(out.c_str(),stdout);
    return 0;
}
```