The program converts every date to a day number, counting days since 0001-01-01, which is day 0 and a Monday. All arithmetic is done on these numbers, so no query ever loops over days.

**Conversion.**
- A date becomes a day number through the standard closed-form "days from civil" formula, shifted so that 0001-01-01 is 0.
- The inverse formula turns a day number back into year, month and day.
- The weekday is simply the day number modulo 7, with 0 meaning Monday.

**Parsing and errors.**
- Each line is split on spaces and tabs, and blank lines are skipped.
- The command and its argument count are checked first (`ERROR bad query`).
- The arguments are then checked from left to right with strict format checks for dates, months, ISO week dates, numbers, counts and weekday names. Only the first failure is reported.

**Queries.**
- **`add` and `diff`:** these are plain addition and subtraction of day numbers. Any result outside 0 … day(9999-12-31) is `ERROR out of range`.
- **`addmonths`:** compute `Y*12 + (M-1) + N` and split it back into a year and month with floor division. Reject the target year if it is outside 1–9999. Otherwise clamp the day to the length of the target month.
- **`isoweek`:** find the Thursday of the date's week, `T = D - (wd-1) + 3`. The ISO year is T's calendar year, and the week number is `1 + (dayOfYear(T) - 1) / 7`.
- **`fromiso`:**
  - The Monday of week 1 is January 4 minus its ISO weekday plus 1.
  - The answer is that Monday plus `(w-1)*7 + (d-1)` days, followed by the range check.
  - A week number is valid only up to the year's week count. A year has 53 weeks if January 1 is a Thursday, or if it is a leap year whose January 1 is a Wednesday.
- **`nth`:**
  - Find the first day in the month with the requested weekday.
  - The number of such days is `(len - firstDay) / 7 + 1`.
  - A positive K counts forward from the first one, and a negative K counts back from the last one. If the month has fewer than |K| such days, print `NONE`.
- **`workdays`:**
  - The number of weekdays among day numbers 0 … n−1 is `n/7*5 + min(n%7, 5)`, because day 0 is a Monday.
  - The count for a range is the difference of two such values.
  - Holidays are kept in a sorted set. The program walks the holidays inside the range and subtracts each one that falls on Monday to Friday.

```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;

static ll dfc(ll y, unsigned m, unsigned d){
    y -= m <= 2;
    ll era = (y >= 0 ? y : y-399) / 400;
    unsigned yoe = (unsigned)(y - era * 400);
    unsigned doy = (153*(m + (m > 2 ? -3 : 9)) + 2)/5 + d-1;
    unsigned doe = yoe * 365 + yoe/4 - yoe/100 + doy;
    return era * 146097 + (ll)doe;
}
static ll OFF;
static ll dn(ll y,int m,int d){return dfc(y,m,d)-OFF;}
static void cfd(ll z, ll&y,int&m,int&d){
    z += OFF;
    ll era = (z >= 0 ? z : z - 146096) / 146097;
    unsigned doe = (unsigned)(z - era * 146097);
    unsigned yoe = (doe - doe/1460 + doe/36524 - doe/146096) / 365;
    ll yy = (ll)yoe + era * 400;
    unsigned doy = doe - (365*yoe + yoe/4 - yoe/100);
    unsigned mp = (5*doy + 2)/153;
    d = doy - (153*mp+2)/5 + 1;
    m = mp < 10 ? mp+3 : mp-9;
    y = yy + (m <= 2);
}
static bool leap(ll y){return (y%4==0&&y%100!=0)||y%400==0;}
static int mlen(ll y,int m){static int L[]={31,28,31,30,31,30,31,31,30,31,30,31}; if(m==2&&leap(y))return 29; return L[m-1];}
static int wdOf(ll n){return (int)(((n%7)+7)%7);} // 0=Mon
static bool isd(char c){return c>='0'&&c<='9';}
static int num(const string&s,int a,int b){int v=0;for(int i=a;i<b;i++)v=v*10+(s[i]-'0');return v;}

static bool parseDate(const string&s,ll&out){
    if(s.size()!=10)return false;
    for(int i=0;i<10;i++){ if(i==4||i==7){if(s[i]!='-')return false;} else if(!isd(s[i]))return false;}
    int y=num(s,0,4),m=num(s,5,7),d=num(s,8,10);
    if(y<1||m<1||m>12||d<1||d>mlen(y,m))return false;
    out=dn(y,m,d);return true;
}
static bool parseMonth(const string&s,int&y,int&m){
    if(s.size()!=7)return false;
    for(int i=0;i<7;i++){ if(i==4){if(s[i]!='-')return false;} else if(!isd(s[i]))return false;}
    y=num(s,0,4);m=num(s,5,7);
    return y>=1&&m>=1&&m<=12;
}
static int weeksIn(ll y){
    int w=wdOf(dn(y,1,1));
    if(w==3||(leap(y)&&w==2))return 53;
    return 52;
}
static bool parseIso(const string&s,int&y,int&w,int&d){
    if(s.size()!=10)return false;
    if(!isd(s[0])||!isd(s[1])||!isd(s[2])||!isd(s[3])||s[4]!='-'||s[5]!='W'||!isd(s[6])||!isd(s[7])||s[8]!='-'||!isd(s[9]))return false;
    y=num(s,0,4);w=num(s,6,8);d=num(s,9,10);
    if(y<1||d<1||d>7||w<1||w>weeksIn(y))return false;
    return true;
}
static bool parseN(const string&s,ll&v){
    size_t i=0;bool neg=false;
    if(!s.empty()&&s[0]=='-'){neg=true;i=1;}
    size_t nd=s.size()-i;
    if(nd<1||nd>7)return false;
    v=0;for(;i<s.size();i++){if(!isd(s[i]))return false;v=v*10+(s[i]-'0');}
    if(neg)v=-v;return true;
}
static bool parseK(const string&s,int&k){
    static const char* ok[]={"1","2","3","4","5","-1","-2","-3","-4","-5"};
    for(auto o:ok)if(s==o){k=atoi(s.c_str());return true;}
    return false;
}
static bool parseWD(const string&s,int&w){
    static const char* n[]={"Mon","Tue","Wed","Thu","Fri","Sat","Sun"};
    for(int i=0;i<7;i++)if(s==n[i]){w=i;return true;}
    return false;
}
static string fmt(ll n){
    ll y;int m,d;cfd(n,y,m,d);
    char b[32];snprintf(b,sizeof b,"%04lld-%02d-%02d",y,m,d);return b;
}
static ll wkBefore(ll n){ // weekdays in [0,n)
    return n/7*5+min<ll>(n%7,5);
}

int main(){
    OFF=dfc(1,1,1);
    ll MAXD=dn(9999,12,31);
    set<ll> hol;
    map<string,int> ac={{"valid",1},{"weekday",1},{"add",2},{"diff",2},{"addmonths",2},{"isoweek",1},{"fromiso",1},{"nth",3},{"workdays",2},{"holiday",1}};
    static const char* WN[]={"Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"};
    string line;
    string out;
    while(getline(cin,line)){
        vector<string> t;string cur;
        for(char c:line){ if(c==' '||c=='\t'||c=='\r'){if(!cur.empty()){t.push_back(cur);cur.clear();}} else cur+=c;}
        if(!cur.empty())t.push_back(cur);
        if(t.empty())continue;
        auto it=ac.find(t[0]);
        if(it==ac.end()||(int)t.size()-1!=it->second){out+="ERROR bad query\n";continue;}
        const string&c=t[0];
        string r;
        if(c=="valid"){ll x;r=parseDate(t[1],x)?"YES":"NO";}
        else if(c=="weekday"){ll x;if(!parseDate(t[1],x))r="ERROR invalid date";else r=WN[wdOf(x)];}
        else if(c=="add"){ll x,n;if(!parseDate(t[1],x))r="ERROR invalid date";else if(!parseN(t[2],n))r="ERROR bad number";
            else{ll z=x+n;if(z<0||z>MAXD)r="ERROR out of range";else r=fmt(z);}}
        else if(c=="diff"){ll a,b;if(!parseDate(t[1],a)||!parseDate(t[2],b))r="ERROR invalid date";else r=to_string(b-a);}
        else if(c=="addmonths"){ll x,n;if(!parseDate(t[1],x))r="ERROR invalid date";else if(!parseN(t[2],n))r="ERROR bad number";
            else{ll y;int m,d;cfd(x,y,m,d);ll tot=y*12+(m-1)+n;ll ny=tot>=0?tot/12:-((-tot+11)/12);int nm=(int)(tot-ny*12)+1;
                if(ny<1||ny>9999)r="ERROR out of range";else{int nd=min(d,mlen(ny,nm));r=fmt(dn(ny,nm,nd));}}}
        else if(c=="isoweek"){ll x;if(!parseDate(t[1],x))r="ERROR invalid date";else{
            int w=wdOf(x);ll T=x-w+3;ll y;int m,d;cfd(T,y,m,d);ll doy=T-dn(y,1,1)+1;int wk=1+(int)((doy-1)/7);
            char b[32];snprintf(b,sizeof b,"%04lld-W%02d-%d",y,wk,w+1);r=b;}}
        else if(c=="fromiso"){int y,w,d;if(!parseIso(t[1],y,w,d))r="ERROR invalid date";else{
            ll j4=dn(y,1,4);ll mon=j4-wdOf(j4);ll z=mon+(ll)(w-1)*7+(d-1);
            if(z<0||z>MAXD)r="ERROR out of range";else r=fmt(z);}}
        else if(c=="nth"){int k,wd,y,m;if(!parseK(t[1],k))r="ERROR bad number";else if(!parseWD(t[2],wd))r="ERROR bad weekday";
            else if(!parseMonth(t[3],y,m))r="ERROR invalid date";else{
                ll f=dn(y,m,1);int fw=wdOf(f);int first=1+((wd-fw)%7+7)%7;int len=mlen(y,m);int cnt=(len-first)/7+1;
                if(abs(k)>cnt)r="NONE";else{int idx=k>0?k-1:cnt+k;r=fmt(f+first-1+(ll)idx*7);}}}
        else if(c=="workdays"){ll a,b;if(!parseDate(t[1],a)||!parseDate(t[2],b))r="ERROR invalid date";else{
            if(a>b)swap(a,b);ll cnt=wkBefore(b+1)-wkBefore(a);
            for(auto i=hol.lower_bound(a);i!=hol.end()&&*i<=b;++i)if(wdOf(*i)<5)cnt--;
            r=to_string(cnt);}}
        else if(c=="holiday"){ll x;if(!parseDate(t[1],x))r="ERROR invalid date";else{hol.insert(x);r="OK";}}
        out+=r;out+='\n';
    }
    fwrite(out.data(),1,out.size(),stdout);
    return 0;
}
```