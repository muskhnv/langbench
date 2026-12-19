#include <bits/stdc++.h>
using namespace std;

int main(){
    string a,b;
    cin>>a>>b;
    bool neg=false;
    if(!a.empty()&&a[0]=='-'){neg=!neg;a=a.substr(1);}
    if(!b.empty()&&b[0]=='-'){neg=!neg;b=b.substr(1);}
    auto conv=[](const string&s){
        vector<long long> v;
        for(int i=(int)s.size();i>0;i-=4){
            int st=max(0,i-4);
            v.push_back(stoll(s.substr(st,i-st)));
        }
        return v;
    };
    vector<long long> x=conv(a),y=conv(b);
    vector<long long> r(x.size()+y.size()+1,0);
    for(size_t i=0;i<x.size();i++){
        long long xi=x[i];
        if(!xi)continue;
        long long* rp=r.data()+i;
        for(size_t j=0;j<y.size();j++) rp[j]+=xi*y[j];
    }
    long long carry=0;
    for(size_t i=0;i<r.size();i++){
        long long t=r[i]+carry;
        r[i]=t%10000;
        carry=t/10000;
    }
    while(carry){r.push_back(carry%10000);carry/=10000;}
    while(r.size()>1&&r.back()==0)r.pop_back();
    bool zero=(r.size()==1&&r[0]==0);
    string out;
    if(neg&&!zero)out+='-';
    out+=to_string(r.back());
    char buf[8];
    for(int i=(int)r.size()-2;i>=0;i--){
        snprintf(buf,sizeof buf,"%04lld",r[i]);
        out+=buf;
    }
    printf("%s\n",out.c_str());
    return 0;
}
