#include <bits/stdc++.h>
using namespace std;
struct H{size_t operator()(long long x)const{unsigned long long z=x+0x9e3779b97f4a7c15ULL;z=(z^(z>>30))*0xbf58476d1ce4e5b9ULL;z=(z^(z>>27))*0x94d049bb133111ebULL;return z^(z>>31);}};
int main(){
    long long C,Q;
    if(scanf("%lld %lld",&C,&Q)!=2)return 0;
    list<pair<long long,long long>> L;
    unordered_map<long long,list<pair<long long,long long>>::iterator,H> M;
    M.reserve(C*2+10);
    string out;
    char op[16];
    for(long long i=0;i<Q;i++){
        if(scanf("%15s",op)!=1)break;
        if(op[0]=='P'){
            long long k,v;scanf("%lld %lld",&k,&v);
            auto it=M.find(k);
            if(it!=M.end()){
                it->second->second=v;
                L.splice(L.begin(),L,it->second);
            }else{
                if((long long)L.size()>=C){
                    auto &b=L.back();
                    out+="EVICT ";out+=to_string(b.first);out+='\n';
                    M.erase(b.first);
                    L.pop_back();
                }
                L.emplace_front(k,v);
                M[k]=L.begin();
            }
        }else{
            long long k;scanf("%lld",&k);
            auto it=M.find(k);
            if(it==M.end())out+="NONE\n";
            else{
                L.splice(L.begin(),L,it->second);
                out+=to_string(it->second->second);out+='\n';
            }
        }
    }
    out+="STATE";
    for(auto&p:L){out+=' ';out+=to_string(p.first);}
    out+='\n';
    fwrite(out.data(),1,out.size(),stdout);
}
