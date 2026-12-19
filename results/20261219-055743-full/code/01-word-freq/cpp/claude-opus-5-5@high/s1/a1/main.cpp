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
