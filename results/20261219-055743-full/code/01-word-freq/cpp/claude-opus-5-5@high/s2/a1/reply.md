Approach:

1. Read all of stdin into one buffer.
2. Parse `K` from the first line. Skip leading whitespace, then read digits. Everything after the first newline is the text.
3. Scan the text byte by byte. Each maximal run of letters becomes a word; lowercase it and count it in an `unordered_map`.
4. Move the counts into a vector and sort by count descending, then by word ascending. Since `std::string` comparison uses `char_traits<char>::compare` (memcmp-like), lowercase ASCII letters compare in byte order.
5. Print the first `K` entries, or all of them if there are fewer.

```cpp
#include <bits/stdc++.h>
using namespace std;
int main(){
    ios::sync_with_stdio(false);
    string data((istreambuf_iterator<char>(cin)), istreambuf_iterator<char>());
    size_t nl = data.find('\n');
    string first = nl==string::npos ? data : data.substr(0,nl);
    long long K = 0;
    {
        size_t i=0;
        while(i<first.size() && !isdigit((unsigned char)first[i])) i++;
        while(i<first.size() && isdigit((unsigned char)first[i])) { K = K*10 + (first[i]-'0'); i++; }
    }
    unordered_map<string,long long> cnt;
    cnt.reserve(1<<16);
    if(nl!=string::npos){
        size_t n=data.size();
        string w;
        for(size_t i=nl+1;i<=n;i++){
            char c = i<n ? data[i] : ' ';
            if((c>='a'&&c<='z')||(c>='A'&&c<='Z')){
                if(c<='Z') c = c-'A'+'a';
                w.push_back(c);
            } else if(!w.empty()){
                cnt[w]++;
                w.clear();
            }
        }
    }
    vector<pair<string,long long>> v(cnt.begin(), cnt.end());
    sort(v.begin(), v.end(), [](const auto&a, const auto&b){
        if(a.second!=b.second) return a.second>b.second;
        return a.first<b.first;
    });
    string out;
    for(size_t i=0;i<v.size() && (long long)i<K;i++){
        out += v[i].first; out += ' '; out += to_string(v[i].second); out += '\n';
    }
    cout<<out;
    return 0;
}
```