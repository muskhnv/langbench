Approach:

1. Read the whole of stdin into one string.
2. Parse `K` from the first line, then treat everything after the first newline as the text.
3. Scan the text byte by byte. A run of ASCII letters forms a word; lowercase each letter as it is added. Any other byte ends the current word, and the word's count goes up in an `unordered_map`.
4. Copy the map entries into a vector and sort by count descending, then by word ascending.
5. Print the first `min(K, size)` entries.

Edge cases:
- **No newline after `K`:** the text is empty, so nothing is printed.
- **Trailing `\r` on the first line:** `stoi`-style parsing stops at it, so it does no harm.
- **Signed `char` values:** letter checks are done on plain ASCII ranges, so negative bytes never count as letters.

```cpp
#include <bits/stdc++.h>
using namespace std;
int main(){
    ios::sync_with_stdio(false);
    string s((istreambuf_iterator<char>(cin)), istreambuf_iterator<char>());
    size_t nl = s.find('\n');
    string first = nl==string::npos ? s : s.substr(0,nl);
    long long K=0;
    {
        size_t i=0;
        while(i<first.size() && !isdigit((unsigned char)first[i])) i++;
        while(i<first.size() && isdigit((unsigned char)first[i])){K=K*10+(first[i]-'0'); i++; if(K>1000000)break;}
    }
    unordered_map<string,long long> cnt;
    cnt.reserve(1<<16);
    if(nl!=string::npos){
        string w;
        for(size_t i=nl+1;i<=s.size();i++){
            char c = i<s.size()?s[i]:' ';
            if(c>='A'&&c<='Z'){w.push_back(c-'A'+'a');}
            else if(c>='a'&&c<='z'){w.push_back(c);}
            else if(!w.empty()){cnt[w]++; w.clear();}
        }
    }
    vector<pair<string,long long>> v(cnt.begin(),cnt.end());
    sort(v.begin(),v.end(),[](const auto&a,const auto&b){
        if(a.second!=b.second) return a.second>b.second;
        return a.first<b.first;
    });
    string out;
    for(size_t i=0;i<v.size() && (long long)i<K;i++){
        out+=v[i].first; out+=' '; out+=to_string(v[i].second); out+='\n';
    }
    fwrite(out.data(),1,out.size(),stdout);
}
```