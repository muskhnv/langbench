The approach is to sort the intervals by left endpoint and sweep once, merging as we go:

1. Sort all intervals by `l`.
2. Keep a current merged interval `[cl, cr)`.
3. For each next interval `[l, r)`:
   - If `l <= cr`, it overlaps or touches the current one, so extend `cr = max(cr, r)`.
   - Otherwise, close the current interval and start a new one at `[l, r)`.
4. The total length is the sum of `r - l` over the merged intervals.

**Overflow check:** every coordinate lies in [-10^18, 10^18], so any single length and the total union length are at most 2·10^18. That fits in a signed 64-bit integer, whose maximum is about 9.2·10^18.

**Edge case:** when `n = 0`, the program prints `0` for the count and `0` for the total.

Sorting dominates, so the running time is O(n log n).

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
    long long tot=0;
    string out;
    out+=to_string(res.size())+"\n";
    for(auto&p:res){
        out+=to_string(p.first)+" "+to_string(p.second)+"\n";
        tot+=p.second-p.first;
    }
    out+=to_string(tot)+"\n";
    fputs(out.c_str(),stdout);
    return 0;
}
```