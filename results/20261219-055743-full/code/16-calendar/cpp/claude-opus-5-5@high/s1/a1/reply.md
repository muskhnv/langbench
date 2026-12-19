Approach: each date maps to a serial day number (0 = 0001-01-01, a Monday), so every query takes a constant or small number of steps.

- **Date ↔ serial.** The date-to-serial conversion counts the days in the preceding years with the leap-year formula, plus a prefix sum of month lengths. Serial-to-date uses Howard Hinnant's civil-from-days algorithm, shifted by the offset of 0001-01-01.
- **Weekday.** The weekday is `serial % 7`, with 0 meaning Monday.
- **`add` and `diff`.** These are plain serial arithmetic. `add` checks the result against `[0, serial(9999-12-31)]`.
- **`addmonths`.** Compute `Y*12 + (M-1) + N`, then use floor division and modulo to get the target year and month. Reject years outside 1..9999, then clamp the day to the month length.
- **`isoweek`.** Find the Thursday of the week, `T = s - wd + 3`. Its year is the ISO year, and its day of year gives the week number.
- **`fromiso`.** Take January 4 of the year and step back to its Monday. Then add `(w-1)*7 + (d-1)` and range-check the result. A year has 53 weeks if January 1 is a Thursday, or if the year is leap and January 1 is a Wednesday.
- **`nth`.**
  - For positive K, find the first matching weekday from the first of the month and add `(K-1)*7`.
  - For negative K, find the last match from the month's last day and subtract `(|K|-1)*7`.
  - If the result leaves the month, print `NONE`.
- **`workdays`.** Weekdays in serials `[0, n)` are `n/7*5 + min(n%7, 5)`. Subtract holidays: these are stored as a set holding only weekday serials, and the ones in the range are counted with `lower_bound`/`upper_bound`.
- **Input and errors.** Tokens are split on spaces and tabs. Errors are reported in the required order: bad query (unknown command or wrong argument count) first, then each argument from left to right, then out of range.

```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;

static bool isLeap(ll y){return (y%4==0&&y%100!=0)||y%400==0;}
static int mlen(ll y,int m){static const int L[]={31,28,31,30,31,30,31,31,30,31,30,31};if(m==2&&isLeap(y))return 29;return L[m-1];}
static ll serialOf(ll y,int m,int d){
    ll p=y-1; ll s=365*p+p/4-p/100+p/400;
    for(int i=1;i<m;i++)s+=mlen(y,i);
    return s+d-1;
}
// Hinnant
static ll daysFromCivil(ll y,unsigned m,unsigned d){
    y-=m<=2; ll era=(y>=0?y:y-399)/400; unsigned yoe=(unsigned)(y-era*400);
    unsigned doy=(153*(m>2?m-3:m+9)+2)/5+d-1; unsigned doe=yoe*365+yoe/4-yoe/100+doy;
    return era*146097+(ll)doe-719468;
}
static void civilFromDays(ll z,ll&y,int&m,int&d){
    z+=719468; ll era=(z>=0?z:z-146096)/146097; unsigned doe=(unsigned)(z-era*146097);
    unsigned yoe=(doe-doe/1460+doe/36524-doe/146096)/365; ll yy=(ll)yoe+era*400;
    unsigned doy=doe-(365*yoe+yoe/4-yoe/100); unsigned mp=(5*doy+2)/153;
    d=doy-(153*mp+2)/5+1; m=mp<10?mp+3:mp-9; y=yy+(m<=2);
}
static ll OFF;
static void fromSerial(ll s,ll&y,int&m,int&d){civilFromDays(s+OFF,y,m,d);}
static ll MAXS;
static string fmt(ll s){ll y;int m,d;fromSerial(s,y,m,d);char b[32];snprintf(b,sizeof b,"%04lld-%02d-%02d",y,m,d);return b;}
static bool dig(char c){return c>='0'&&c<='9';}
static bool parseDate(const string&t,ll&s){
    if(t.size()!=10)return false;
    for(int i:{0,1,2,3,5,6,8,9})if(!dig(t[i]))return false;
    if(t[4]!='-'||t[7]!='-')return false;
    int y=stoi(t.substr(0,4)),m=stoi(t.substr(5,2)),d=stoi(t.substr(8,2));
    if(y<1||m<1||m>12||d<1||d>mlen(y,m))return false;
    s=serialOf(y,m,d);return true;
}
static bool parseMonth(const string&t,int&y,int&m){
    if(t.size()!=7)return false;
    for(int i:{0,1,2,3,5,6})if(!dig(t[i]))return false;
    if(t[4]!='-')return false;
    y=stoi(t.substr(0,4));m=stoi(t.substr(5,2));
    return y>=1&&m>=1&&m<=12;
}
static int weeksIn(ll y){
    int w=serialOf(y,1,1)%7; // 0=Mon
    if(w==3)return 53;
    if(isLeap(y)&&w==2)return 53;
    return 52;
}
static bool parseIso(const string&t,int&y,int&w,int&d){
    if(t.size()!=10)return false;
    for(int i:{0,1,2,3,6,7,9})if(!dig(t[i]))return false;
    if(t[4]!='-'||t[5]!='W'||t[8]!='-')return false;
    y=stoi(t.substr(0,4));w=stoi(t.substr(6,2));d=t[9]-'0';
    if(y<1||d<1||d>7||w<1||w>weeksIn(y))return false;
    return true;
}
static bool parseNum(const string&t,ll&n){
    size_t i=0;bool neg=false;
    if(!t.empty()&&t[0]=='-'){neg=true;i=1;}
    size_t k=t.size()-i;
    if(k<1||k>7)return false;
    ll v=0;for(;i<t.size();i++){if(!dig(t[i]))return false;v=v*10+(t[i]-'0');}
    n=neg?-v:v;return true;
}
static bool parseK(const string&t,int&k){
    static const char*a[]={"1","2","3","4","5","-1","-2","-3","-4","-5"};
    for(auto s:a)if(t==s){k=stoi(t);return true;}
    return false;
}
static bool parseWD(const string&t,int&w){
    static const char*a[]={"Mon","Tue","Wed","Thu","Fri","Sat","Sun"};
    for(int i=0;i<7;i++)if(t==a[i]){w=i;return true;}
    return false;
}
static ll cntW(ll n){return n/7*5+min<ll>(n%7,5);}

int main(){
    OFF=daysFromCivil(1,1,1);
    MAXS=serialOf(9999,12,31);
    set<ll> hol;
    string line;
    const char*WN[]={"Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"};
    string out;
    while(getline(cin,line)){
        vector<string> tk;string cur;
        for(char c:line){if(c==' '||c=='\t'){if(!cur.empty()){tk.push_back(cur);cur.clear();}}else cur+=c;}
        if(!cur.empty())tk.push_back(cur);
        if(tk.empty())continue;
        string c=tk[0];size_t na=tk.size()-1;
        map<string,size_t> ac={{"valid",1},{"weekday",1},{"add",2},{"diff",2},{"addmonths",2},{"isoweek",1},{"fromiso",1},{"nth",3},{"workdays",2},{"holiday",1}};
        auto it=ac.find(c);
        if(it==ac.end()||it->second!=na){out+="ERROR bad query\n";continue;}
        const string BD="ERROR invalid date\n",BN="ERROR bad number\n",BW="ERROR bad weekday\n",OR="ERROR out of range\n";
        if(c=="valid"){ll s;out+=parseDate(tk[1],s)?"YES\n":"NO\n";}
        else if(c=="weekday"){ll s;if(!parseDate(tk[1],s)){out+=BD;continue;}out+=string(WN[s%7])+"\n";}
        else if(c=="add"){ll s,n;if(!parseDate(tk[1],s)){out+=BD;continue;}if(!parseNum(tk[2],n)){out+=BN;continue;}
            ll r=s+n;if(r<0||r>MAXS){out+=OR;continue;}out+=fmt(r)+"\n";}
        else if(c=="diff"){ll a,b;if(!parseDate(tk[1],a)||!parseDate(tk[2],b)){out+=BD;continue;}out+=to_string(b-a)+"\n";}
        else if(c=="addmonths"){ll s,n;if(!parseDate(tk[1],s)){out+=BD;continue;}if(!parseNum(tk[2],n)){out+=BN;continue;}
            ll y;int m,d;fromSerial(s,y,m,d);
            ll tot=y*12+(m-1)+n;ll ty=tot>=0?tot/12:-((-tot+11)/12);int tm=(int)(tot-ty*12)+1;
            if(ty<1||ty>9999){out+=OR;continue;}
            int dd=min(d,mlen(ty,tm));out+=fmt(serialOf(ty,tm,dd))+"\n";}
        else if(c=="isoweek"){ll s;if(!parseDate(tk[1],s)){out+=BD;continue;}
            int wd=s%7;ll T=s-wd+3;ll y;int m,d;fromSerial(T,y,m,d);
            ll t=T-serialOf(y,1,1)+1;ll w=1+(t-1)/7;
            char b[40];snprintf(b,sizeof b,"%04lld-W%02lld-%d\n",y,w,wd+1);out+=b;}
        else if(c=="fromiso"){int y,w,d;if(!parseIso(tk[1],y,w,d)){out+=BD;continue;}
            ll s4=serialOf(y,1,4);ll mon=s4-(s4%7);ll r=mon+(ll)(w-1)*7+d-1;
            if(r<0||r>MAXS){out+=OR;continue;}out+=fmt(r)+"\n";}
        else if(c=="nth"){int k,wd,y,m;if(!parseK(tk[1],k)){out+=BN;continue;}if(!parseWD(tk[2],wd)){out+=BW;continue;}
            if(!parseMonth(tk[3],y,m)){out+=BD;continue;}
            ll f=serialOf(y,m,1),l=f+mlen(y,m)-1;ll r;
            if(k>0){r=f+((wd-f%7)+7)%7+(ll)(k-1)*7;if(r>l){out+="NONE\n";continue;}}
            else{r=l-((l%7-wd)+7)%7-(ll)(-k-1)*7;if(r<f){out+="NONE\n";continue;}}
            out+=fmt(r)+"\n";}
        else if(c=="workdays"){ll a,b;if(!parseDate(tk[1],a)||!parseDate(tk[2],b)){out+=BD;continue;}
            if(a>b)swap(a,b);ll r=cntW(b+1)-cntW(a);
            auto lo=hol.lower_bound(a),hi=hol.upper_bound(b);for(auto i=lo;i!=hi;++i)r--;
            out+=to_string(r)+"\n";}
        else if(c=="holiday"){ll s;if(!parseDate(tk[1],s)){out+=BD;continue;}if(s%7<5)hol.insert(s);out+="OK\n";}
    }
    fputs(out.c_str(),stdout);
    return 0;
}
```