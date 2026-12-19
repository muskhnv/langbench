#include <bits/stdc++.h>
using namespace std;
int main(){
    ios::sync_with_stdio(false);
    string first;
    if(!getline(cin,first)) return 0;
    long long K=0;
    {
        size_t i=0;
        while(i<first.size() && !isdigit((unsigned char)first[i])) i++;
        while(i<first.size() && isdigit((unsigned char)first[i])){K=K*10+(first[i]-'0');i++;}
    }
    string text((istreambuf_iterator<char>(cin)), istreambuf_iterator<char>());
    unordered_map<string,int> mp;
    mp.reserve(1<<16);
    string cur;
    for(size_t i=0;i<=text.size();i++){
        unsigned char c = i<text.size()? (unsigned char)text[i] : 0;
        if((c>='A'&&c<='Z')||(c>='a'&&c<='z')){
            cur.push_back((char)(c|32));
        } else if(!cur.empty()){
            mp[cur]++;
            cur.clear();
        }
    }
    vector<pair<string,int>> v(mp.begin(),mp.end());
    auto cmp=[](const pair<string,int>&a,const pair<string,int>&b){
        if(a.second!=b.second) return a.second>b.second;
        return a.first<b.first;
    };
    size_t k=min((size_t)K,v.size());
    partial_sort(v.begin(),v.begin()+k,v.end(),cmp);
    string out;
    for(size_t i=0;i<k;i++){
        out+=v[i].first;
        out+=' ';
        out+=to_string(v[i].second);
        out+='\n';
    }
    fwrite(out.data(),1,out.size(),stdout);
    return 0;
}
