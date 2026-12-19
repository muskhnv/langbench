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
