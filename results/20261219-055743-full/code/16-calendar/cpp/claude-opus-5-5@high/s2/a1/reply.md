The program converts every date to a day index, where 0001-01-01 is 0, and works with those indices.

**Day index and weekday.** Conversion between `YYYY-MM-DD` and the index uses the standard days-from-civil and civil-from-days formulas. Index 0 is a Monday, so the weekday is `index % 7`, with 0 meaning Monday and 6 meaning Sunday.

**Parsing tokens.** Each line is split on spaces and tabs.
- Dates, months, week dates, numbers and counts are checked character by character against their exact formats before any value is used.
- The command name and argument count are checked first.
- Arguments are then checked left to right, so the first bad argument determines the error.

**Each query:**
- `add` adds N to the index. A result outside 0 … index(9999-12-31) is out of range.
- `diff` subtracts the two indices.
- `addmonths` computes the total month count `Y*12 + (M-1) + N` and splits it back with floor division. If the target year is outside 1–9999 the result is out of range. Otherwise the day is clamped to the month length.
- `isoweek` finds the Thursday of the date's week. Its calendar year is the ISO year, and its day of the year gives the week number.
- `fromiso` validates the week number against 52 or 53 for that year. The result is the Monday of week 01 (the Monday on or before January 4), plus `(ww-1)*7 + (d-1)` days, with a range check.
- `nth` uses the weekday of the first day of the month (for positive K) or the last day (for negative K) to find the first or last matching day. It then steps 7 days at a time and prints `NONE` if this leaves the month.
- `workdays` counts Monday–Friday days in the range with a closed formula. With `f(n) = (n/7)*5 + min(n%7, 5)`, which counts Monday–Friday days among indices 0 … n−1, the count for [a, b] is `f(b+1) − f(a)`. It then subtracts the stored holidays inside the range.
- `holiday` stores only dates that fall on Monday–Friday, in a set, so repeats are ignored automatically.

```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;

static ll dfc(ll y, ll m, ll d){
    y -= m <= 2;
    ll era = (y >= 0 ? y : y-399) / 400;
    ll yoe = y - era * 400;
    ll doy = (153*(m + (m > 2 ? -3 : 9)) + 2)/5 + d-1;
    ll doe = yoe * 365 + yoe/4 - yoe/100 + doy;
    return era * 146097 + doe - 719468;
}
static void cfd(ll z, ll&y, ll&m, ll&d){
    z += 719468;
    ll era = (z >= 0 ? z : z - 146096) / 146097;
    ll doe = z - era * 146097;
    ll yoe = (doe - doe/1460 + doe/36524 - doe/146096) / 365;
    y = yoe + era * 400;
    ll doy = doe - (365*yoe + yoe/4 - yoe/100);
    ll mp = (5*doy + 2)/153;
    d = doy - (153*mp+2)/5 + 1;
    m = mp + (mp < 10 ? 3 : -9);
    y += (m <= 2);
}
ll OFF, MAXI;
bool leap(ll y){return (y%4==0&&y%100!=0)||y%400==0;}
int mlen(ll y,ll m){static int L[]={31,28,31,30,31,30,31,31,30,31,30,31}; if(m==2&&leap(y))return 29; return L[m-1];}
ll idx(ll y,ll m,ll d){return dfc(y,m,d)-OFF;}
void fromIdx(ll i,ll&y,ll&m,ll&d){cfd(i+OFF,y,m,d);}
bool isd(char c){return c>='0'&&c<='9';}
ll num(const string&s,int a,int n){ll r=0;for(int i=0;i<n;i++)r=r*10+(s[a+i]-'0');return r;}
bool parseDate(const string&s,ll&out){
    if(s.size()!=10)return false;
    for(int i=0;i<10;i++){ if(i==4||i==7){if(s[i]!='-')return false;} else if(!isd(s[i]))return false;}
    ll y=num(s,0,4),m=num(s,5,2),d=num(s,8,2);
    if(y<1||m<1||m>12||d<1||d>mlen(y,m))return false;
    out=idx(y,m,d);return true;
}
bool parseMonth(const string&s,ll&y,ll&m){
    if(s.size()!=7)return false;
    for(int i=0;i<7;i++){ if(i==4){if(s[i]!='-')return false;} else if(!isd(s[i]))return false;}
    y=num(s,0,4);m=num(s,5,2);
    return y>=1&&m>=1&&m<=12;
}
int wdOf(ll i){return (int)(((i%7)+7)%7);}
int isoWeeks(ll y){
    int w=wdOf(idx(y,1,1));
    if(w==3||(leap(y)&&w==2))return 53;
    return 52;
}
bool parseIso(const string&s,ll&y,ll&w,ll&d){
    if(s.size()!=10)return false;
    if(!isd(s[0])||!isd(s[1])||!isd(s[2])||!isd(s[3])||s[4]!='-'||s[5]!='W'||!isd(s[6])||!isd(s[7])||s[8]!='-'||!isd(s[9]))return false;
    y=num(s,0,4);w=num(s,6,2);d=num(s,9,1);
    if(y<1||d<1||d>7||w<1)return false;
    return w<=isoWeeks(y);
}
bool parseNum(const string&s,ll&v){
    size_t p=0;bool neg=false;
    if(!s.empty()&&s[0]=='-'){neg=true;p=1;}
    size_t n=s.size()-p;
    if(n<1||n>7)return false;
    for(size_t i=p;i<s.size();i++)if(!isd(s[i]))return false;
    v=0;for(size_t i=p;i<s.size();i++)v=v*10+(s[i]-'0');
    if(neg)v=-v;return true;
}
bool parseCount(const string&s,ll&v){
    static const char*c[]={"1","2","3","4","5","-1","-2","-3","-4","-5"};
    for(int i=0;i<10;i++)if(s==c[i]){v=(i<5?i+1:-(i-4));return true;}
    return false;
}
int parseWd(const string&s){
    static const char*c[]={"Mon","Tue","Wed","Thu","Fri","Sat","Sun"};
    for(int i=0;i<7;i++)if(s==c[i])return i;
    return -1;
}
string fmt(ll i){
    ll y,m,d;fromIdx(i,y,m,d);
    char b[32];snprintf(b,sizeof b,"%04lld-%02lld-%02lld",y,m,d);return b;
}
ll fw(ll n){return (n/7)*5+min<ll>(n%7,5);}
int main(){
    OFF=dfc(1,1,1);MAXI=dfc(9999,12,31)-OFF;
    set<ll> hol;
    string line;
    const char* names[]={"Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"};
    map<string,int> ac={{"valid",1},{"weekday",1},{"add",2},{"diff",2},{"addmonths",2},{"isoweek",1},{"fromiso",1},{"nth",3},{"workdays",2},{"holiday",1}};
    string out;
    while(getline(cin,line)){
        vector<string> t;string cur;
        for(char c:line){ if(c==' '||c=='\t'||c=='\r'){ if(!cur.empty()){t.push_back(cur);cur.clear();} } else cur+=c; }
        if(!cur.empty())t.push_back(cur);
        if(t.empty())continue;
        auto it=ac.find(t[0]);
        if(it==ac.end()||(int)t.size()-1!=it->second){out+="ERROR bad query\n";continue;}
        const string&c=t[0];
        const string ID="ERROR invalid date\n",BN="ERROR bad number\n",OR="ERROR out of range\n";
        if(c=="valid"){ll x;out+=parseDate(t[1],x)?"YES\n":"NO\n";}
        else if(c=="weekday"){ll x;if(!parseDate(t[1],x)){out+=ID;continue;}out+=string(names[wdOf(x)])+"\n";}
        else if(c=="add"){ll x,n;if(!parseDate(t[1],x)){out+=ID;continue;}if(!parseNum(t[2],n)){out+=BN;continue;}
            ll r=x+n;if(r<0||r>MAXI){out+=OR;continue;}out+=fmt(r)+"\n";}
        else if(c=="diff"){ll a,b;if(!parseDate(t[1],a)){out+=ID;continue;}if(!parseDate(t[2],b)){out+=ID;continue;}out+=to_string(b-a)+"\n";}
        else if(c=="addmonths"){ll x,n;if(!parseDate(t[1],x)){out+=ID;continue;}if(!parseNum(t[2],n)){out+=BN;continue;}
            ll y,m,d;fromIdx(x,y,m,d);
            ll tot=y*12+(m-1)+n;
            ll ny=tot>=0?tot/12:-((-tot+11)/12);
            ll nm=tot-ny*12+1;
            if(ny<1||ny>9999){out+=OR;continue;}
            ll nd=min<ll>(d,mlen(ny,nm));
            out+=fmt(idx(ny,nm,nd))+"\n";}
        else if(c=="isoweek"){ll x;if(!parseDate(t[1],x)){out+=ID;continue;}
            int w=wdOf(x);ll T=x-w+3;ll y,m,d;fromIdx(T,y,m,d);
            ll doy=T-idx(y,1,1)+1;ll wk=1+(doy-1)/7;
            char b[32];snprintf(b,sizeof b,"%04lld-W%02lld-%d",y,wk,w+1);out+=string(b)+"\n";}
        else if(c=="fromiso"){ll y,w,d;if(!parseIso(t[1],y,w,d)){out+=ID;continue;}
            ll j4=idx(y,1,4);ll mon=j4-wdOf(j4);ll r=mon+(w-1)*7+(d-1);
            if(r<0||r>MAXI){out+=OR;continue;}out+=fmt(r)+"\n";}
        else if(c=="nth"){ll k;if(!parseCount(t[1],k)){out+=BN;continue;}int wd=parseWd(t[2]);if(wd<0){out+="ERROR bad weekday\n";continue;}
            ll y,m;if(!parseMonth(t[3],y,m)){out+=ID;continue;}
            int L=mlen(y,m);ll day;
            if(k>0){int w1=wdOf(idx(y,m,1));ll f=1+((wd-w1)%7+7)%7;day=f+7*(k-1);if(day>L){out+="NONE\n";continue;}}
            else{int wl=wdOf(idx(y,m,L));ll l=L-((wl-wd)%7+7)%7;day=l-7*(-k-1);if(day<1){out+="NONE\n";continue;}}
            out+=fmt(idx(y,m,day))+"\n";}
        else if(c=="workdays"){ll a,b;if(!parseDate(t[1],a)){out+=ID;continue;}if(!parseDate(t[2],b)){out+=ID;continue;}
            if(a>b)swap(a,b);ll cnt=fw(b+1)-fw(a);
            for(auto i=hol.lower_bound(a);i!=hol.end()&&*i<=b;++i)cnt--;
            out+=to_string(cnt)+"\n";}
        else if(c=="holiday"){ll x;if(!parseDate(t[1],x)){out+=ID;continue;}if(wdOf(x)<5)hol.insert(x);out+="OK\n";}
    }
    fputs(out.c_str(),stdout);
    return 0;
}
```