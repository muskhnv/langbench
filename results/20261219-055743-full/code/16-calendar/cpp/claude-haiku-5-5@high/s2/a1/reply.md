```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;

static const char* DAYNAMES[7] = {"Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"};
static const char* WDSHORT[7] = {"Mon","Tue","Wed","Thu","Fri","Sat","Sun"};

// day index: 0 = 0001-01-01 (Monday). weekday = idx % 7, 0 = Monday.
ll dby(ll y){ ll p=y-1; return p*365+p/4-p/100+p/400; }
bool isLeap(ll y){ return (y%4==0&&y%100!=0)||y%400==0; }
int mlen(ll y,int m){
    static const int L[12]={31,28,31,30,31,30,31,31,30,31,30,31};
    if(m==2&&isLeap(y)) return 29;
    return L[m-1];
}
ll dmBefore(ll y,int m){ ll s=0; for(int i=1;i<m;i++) s+=mlen(y,i); return s; }
ll dateIdx(ll y,int m,int d){ return dby(y)+dmBefore(y,m)+d-1; }
const ll MAXI = dby(10000)-1;

void toYMD(ll idx, ll& y, int& m, int& d){
    y = idx*400/146097 + 1;
    if(y<1) y=1;
    if(y>9999) y=9999;
    while(y<9999 && dby(y+1)<=idx) y++;
    while(y>1 && dby(y)>idx) y--;
    ll doy = idx-dby(y);
    m=1;
    while(doy>=mlen(y,m)){ doy-=mlen(y,m); m++; }
    d=(int)doy+1;
}

int weeksIn(ll Y){
    ll j = dby(Y)%7;
    bool leap = isLeap(Y);
    return (j==3 || (leap && j==2)) ? 53 : 52;
}

string fmtIdx(ll idx){
    ll y; int m,d;
    toYMD(idx,y,m,d);
    char buf[32];
    snprintf(buf,sizeof(buf),"%04lld-%02d-%02d",y,m,d);
    return string(buf);
}

bool isDig(char c){ return c>='0'&&c<='9'; }
bool allDig(const string& s, size_t a, size_t b){
    for(size_t i=a;i<b;i++) if(!isDig(s[i])) return false;
    return true;
}
int dv(const string& s, size_t a, size_t b){
    int v=0;
    for(size_t i=a;i<b;i++) v=v*10+(s[i]-'0');
    return v;
}

bool parseYMD(const string& s, ll& y, int& m, int& d){
    if(s.size()!=10) return false;
    if(s[4]!='-'||s[7]!='-') return false;
    if(!allDig(s,0,4)||!allDig(s,5,7)||!allDig(s,8,10)) return false;
    y=dv(s,0,4); m=dv(s,5,7); d=dv(s,8,10);
    if(y<1) return false;
    if(m<1||m>12) return false;
    if(d<1||d>mlen(y,m)) return false;
    return true;
}

bool parseDate(const string& s, ll& idx){
    ll y; int m,d;
    if(!parseYMD(s,y,m,d)) return false;
    idx=dateIdx(y,m,d);
    return true;
}

bool parseMonth(const string& s, ll& y, int& m){
    if(s.size()!=7) return false;
    if(s[4]!='-') return false;
    if(!allDig(s,0,4)||!allDig(s,5,7)) return false;
    y=dv(s,0,4); m=dv(s,5,7);
    if(y<1) return false;
    if(m<1||m>12) return false;
    return true;
}

bool parseWeek(const string& s, ll& Y, int& w, int& d){
    if(s.size()!=10) return false;
    if(s[4]!='-'||s[5]!='W'||s[8]!='-') return false;
    if(!allDig(s,0,4)||!allDig(s,6,8)||!allDig(s,9,10)) return false;
    Y=dv(s,0,4); w=dv(s,6,8); d=dv(s,9,10);
    if(Y<1) return false;
    if(d<1||d>7) return false;
    if(w<1||w>weeksIn(Y)) return false;
    return true;
}

bool parseNum(const string& s, ll& v){
    size_t p=0;
    bool neg=false;
    if(!s.empty()&&s[0]=='-'){ neg=true; p=1; }
    size_t len=s.size()-p;
    if(len<1||len>7) return false;
    if(!allDig(s,p,s.size())) return false;
    ll x=0;
    for(size_t i=p;i<s.size();i++) x=x*10+(s[i]-'0');
    v = neg? -x : x;
    return true;
}

bool parseCount(const string& s, ll& v){
    static const char* ok[]={"1","2","3","4","5","-1","-2","-3","-4","-5"};
    static const ll vals[]={1,2,3,4,5,-1,-2,-3,-4,-5};
    for(int i=0;i<10;i++) if(s==ok[i]){ v=vals[i]; return true; }
    return false;
}

int parseWeekday(const string& s){
    for(int i=0;i<7;i++) if(s==WDSHORT[i]) return i;
    return -1;
}

ll Wf(ll n){ return (n/7)*5 + min(n%7, 5LL); }

int main(){
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    set<ll> hol;
    string line;
    while(getline(cin,line)){
        vector<string> t;
        string cur;
        for(char c: line){
            if(c==' '||c=='\t'){
                if(!cur.empty()){ t.push_back(cur); cur.clear(); }
            } else cur.push_back(c);
        }
        if(!cur.empty()) t.push_back(cur);
        if(t.empty()) continue;

        const string cmd=t[0];
        size_t n=t.size()-1;
        int want=-1;
        if(cmd=="valid") want=1;
        else if(cmd=="weekday") want=1;
        else if(cmd=="add") want=2;
        else if(cmd=="diff") want=2;
        else if(cmd=="addmonths") want=2;
        else if(cmd=="isoweek") want=1;
        else if(cmd=="fromiso") want=1;
        else if(cmd=="nth") want=3;
        else if(cmd=="workdays") want=2;
        else if(cmd=="holiday") want=1;

        if(want<0 || (int)n!=want){
            cout<<"ERROR bad query\n";
            continue;
        }

        if(cmd=="valid"){
            ll a;
            cout<<(parseDate(t[1],a)?"YES":"NO")<<"\n";
        }
        else if(cmd=="weekday"){
            ll a;
            if(!parseDate(t[1],a)){ cout<<"ERROR invalid date\n"; continue; }
            cout<<DAYNAMES[a%7]<<"\n";
        }
        else if(cmd=="add"){
            ll a;
            if(!parseDate(t[1],a)){ cout<<"ERROR invalid date\n"; continue; }
            ll N;
            if(!parseNum(t[2],N)){ cout<<"ERROR bad number\n"; continue; }
            ll r=a+N;
            if(r<0||r>MAXI){ cout<<"ERROR out of range\n"; continue; }
            cout<<fmtIdx(r)<<"\n";
        }
        else if(cmd=="diff"){
            ll a,b;
            if(!parseDate(t[1],a)){ cout<<"ERROR invalid date\n"; continue; }
            if(!parseDate(t[2],b)){ cout<<"ERROR invalid date\n"; continue; }
            cout<<(b-a)<<"\n";
        }
        else if(cmd=="addmonths"){
            ll y; int m,d;
            if(!parseYMD(t[1],y,m,d)){ cout<<"ERROR invalid date\n"; continue; }
            ll N;
            if(!parseNum(t[2],N)){ cout<<"ERROR bad number\n"; continue; }
            ll total = y*12 + (m-1) + N;
            ll r = ((total%12)+12)%12;
            ll ny = (total - r)/12;
            int nm = (int)r+1;
            if(ny<1||ny>9999){ cout<<"ERROR out of range\n"; continue; }
            int nd = min(d, mlen(ny,nm));
            char buf[32];
            snprintf(buf,sizeof(buf),"%04lld-%02d-%02d",ny,nm,nd);
            cout<<buf<<"\n";
        }
        else if(cmd=="isoweek"){
            ll a;
            if(!parseDate(t[1],a)){ cout<<"ERROR invalid date\n"; continue; }
            ll w = a%7;
            ll T = a - w + 3;
            ll Y; int mm,dd;
            toYMD(T,Y,mm,dd);
            ll doy0 = T - dby(Y);
            ll week = 1 + doy0/7;
            ll isoWd = w+1;
            char buf[64];
            snprintf(buf,sizeof(buf),"%04lld-W%02lld-%lld",Y,week,isoWd);
            cout<<buf<<"\n";
        }
        else if(cmd=="fromiso"){
            ll Y; int w,d;
            if(!parseWeek(t[1],Y,w,d)){ cout<<"ERROR invalid date\n"; continue; }
            ll jan4 = dby(Y)+3;
            ll w4 = jan4%7;
            ll mon1 = jan4 - w4;
            ll target = mon1 + (ll)(w-1)*7 + (d-1);
            if(target<0||target>MAXI){ cout<<"ERROR out of range\n"; continue; }
            cout<<fmtIdx(target)<<"\n";
        }
        else if(cmd=="nth"){
            ll K;
            if(!parseCount(t[1],K)){ cout<<"ERROR bad number\n"; continue; }
            int wd = parseWeekday(t[2]);
            if(wd<0){ cout<<"ERROR bad weekday\n"; continue; }
            ll y; int m;
            if(!parseMonth(t[3],y,m)){ cout<<"ERROR invalid date\n"; continue; }
            ll f = dateIdx(y,m,1);
            ll wf = f%7;
            ll off = ((wd - wf)%7 + 7)%7;
            ll len = mlen(y,m);
            if(K>0){
                ll pos = off + 7*(K-1);
                if(pos>=len){ cout<<"NONE\n"; continue; }
                cout<<fmtIdx(f+pos)<<"\n";
            } else {
                ll j = -K;
                ll last = off + 7*((len-1-off)/7);
                ll pos = last - 7*(j-1);
                if(pos<off){ cout<<"NONE\n"; continue; }
                cout<<fmtIdx(f+pos)<<"\n";
            }
        }
        else if(cmd=="workdays"){
            ll a,b;
            if(!parseDate(t[1],a)){ cout<<"ERROR invalid date\n"; continue; }
            if(!parseDate(t[2],b)){ cout<<"ERROR invalid date\n"; continue; }
            ll lo=min(a,b), hi=max(a,b);
            ll cnt = Wf(hi+1) - Wf(lo);
            auto it = hol.lower_bound(lo);
            while(it!=hol.end() && *it<=hi){
                if(*it%7<5) cnt--;
                ++it;
            }
            cout<<cnt<<"\n";
        }
        else if(cmd=="holiday"){
            ll a;
            if(!parseDate(t[1],a)){ cout<<"ERROR invalid date\n"; continue; }
            hol.insert(a);
            cout<<"OK\n";
        }
    }
    return 0;
}
```