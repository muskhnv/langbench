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
