The program reads all of standard input, splits it into lines, and handles each non-blank line as one query.

**Day numbering**
- Every date is converted to a day count where 0001-01-01 is day 0, using the standard closed-form civil-to-days conversion and its inverse. No query loops over days or years.
- Because day 0 is a Monday, `day % 7` gives the weekday with 0 for Monday.
- `add` and `diff` are plain arithmetic on day counts. Results outside day 0 … day of 9999-12-31 print `ERROR out of range`.

**Month and ISO queries**
- **`addmonths`**: the target month is computed as `Y*12 + (M-1) + N` with floor division. The day is then clamped to the length of the target month, and the target year must be 0001–9999.
- **`isoweek`**: `T = d - weekday + 3` is the Thursday of the week containing `d`. The ISO year is T's calendar year, and the week number comes from T's day of the year.
- **`fromiso`**: the Monday of week 01 is the Monday on or before January 4. A year has 53 weeks if January 1 is a Thursday, or if it is a leap year starting on a Wednesday.
- **`nth`**: the weekday offset is measured from the first day of the month (positive K) or the last day (negative K). If the resulting day falls outside the month, it prints `NONE`.

**Workdays and holidays**
- The number of weekdays in days `[0, n)` is `(n/7)*5 + min(n%7, 5)`. The answer is that count for the inclusive range, minus the stored holidays inside the range.
- Holidays are stored only if they fall on Monday–Friday, and duplicates are ignored. A linear scan is enough for at most 3 000 lines.

**Errors**
- Arguments are checked left to right in the order given by the specification.
- For `nth`, that order is K, then the weekday name, then the month.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static long BASE;
static long dfc0(long y,int m,int d){
    y -= m<=2;
    long era = y/400;
    long yoe = y - era*400;
    long doy = (153*(m+(m>2?-3:9))+2)/5 + d-1;
    long doe = yoe*365+yoe/4-yoe/100+doy;
    return era*146097+doe-719468;
}
static long dfc(long y,int m,int d){ return dfc0(y,m,d)-BASE; }
static void civil(long z,long *Y,int *M,int *D){
    z += BASE; z += 719468;
    long era = z/146097;
    long doe = z-era*146097;
    long yoe = (doe - doe/1460 + doe/36524 - doe/146096)/365;
    long y = yoe+era*400;
    long doy = doe-(365*yoe+yoe/4-yoe/100);
    long mp = (5*doy+2)/153;
    int d = (int)(doy-(153*mp+2)/5+1);
    int m = mp<10?(int)mp+3:(int)mp-9;
    y += m<=2;
    *Y=y;*M=m;*D=d;
}
static int leap(long y){ return (y%4==0&&y%100!=0)||y%400==0; }
static int mlen(long y,int m){
    static const int L[]={31,28,31,30,31,30,31,31,30,31,30,31};
    if(m==2&&leap(y)) return 29;
    return L[m-1];
}
static int dg(char c){return c>='0'&&c<='9';}
static long MAXD;

static int parse_date(const char*s,long*out){
    if(strlen(s)!=10) return 0;
    for(int i=0;i<10;i++){
        if(i==4||i==7){ if(s[i]!='-') return 0; }
        else if(!dg(s[i])) return 0;
    }
    int y=(s[0]-'0')*1000+(s[1]-'0')*100+(s[2]-'0')*10+(s[3]-'0');
    int m=(s[5]-'0')*10+(s[6]-'0');
    int d=(s[8]-'0')*10+(s[9]-'0');
    if(y<1||m<1||m>12||d<1||d>mlen(y,m)) return 0;
    *out=dfc(y,m,d);
    return 1;
}
static int parse_month(const char*s,int*Y,int*M){
    if(strlen(s)!=7) return 0;
    for(int i=0;i<7;i++){
        if(i==4){ if(s[i]!='-') return 0; }
        else if(!dg(s[i])) return 0;
    }
    int y=(s[0]-'0')*1000+(s[1]-'0')*100+(s[2]-'0')*10+(s[3]-'0');
    int m=(s[5]-'0')*10+(s[6]-'0');
    if(y<1||m<1||m>12) return 0;
    *Y=y;*M=m;return 1;
}
static int isoweeks(long y){
    long j=dfc(y,1,1); int w=(int)(j%7);
    if(w==3) return 53;
    if(w==2&&leap(y)) return 53;
    return 52;
}
static int parse_iso(const char*s,long*out){
    if(strlen(s)!=10) return 0;
    for(int i=0;i<4;i++) if(!dg(s[i])) return 0;
    if(s[4]!='-'||s[5]!='W'||!dg(s[6])||!dg(s[7])||s[8]!='-'||!dg(s[9])) return 0;
    int y=(s[0]-'0')*1000+(s[1]-'0')*100+(s[2]-'0')*10+(s[3]-'0');
    int w=(s[6]-'0')*10+(s[7]-'0');
    int d=s[9]-'0';
    if(y<1||d<1||d>7||w<1||w>isoweeks(y)) return 0;
    long j4=dfc(y,1,4);
    long mon=j4-j4%7;
    *out=mon+(long)(w-1)*7+(d-1);
    return 1;
}
static int parse_num(const char*s,long*out){
    int neg=0; if(*s=='-'){neg=1;s++;}
    int n=strlen(s);
    if(n<1||n>7) return 0;
    long v=0;
    for(int i=0;i<n;i++){ if(!dg(s[i])) return 0; v=v*10+(s[i]-'0'); }
    *out=neg?-v:v; return 1;
}
static int parse_count(const char*s,int*out){
    const char*a[]={"1","2","3","4","5","-1","-2","-3","-4","-5"};
    for(int i=0;i<10;i++) if(!strcmp(s,a[i])){ *out=i<5?i+1:-(i-4); return 1; }
    return 0;
}
static int parse_wd(const char*s,int*out){
    const char*a[]={"Mon","Tue","Wed","Thu","Fri","Sat","Sun"};
    for(int i=0;i<7;i++) if(!strcmp(s,a[i])){*out=i;return 1;}
    return 0;
}
static void pdate(long d){
    long y;int m,dd; civil(d,&y,&m,&dd);
    printf("%04ld-%02d-%02d\n",y,m,dd);
}
static long fwd(long n){ return (n/7)*5 + (n%7<5?n%7:5); }

static long hol[10000]; static int nh=0;

int main(void){
    BASE=dfc0(1,1,1);
    MAXD=dfc(9999,12,31);
    size_t cap=1<<16,len=0; char*buf=malloc(cap);
    size_t r;
    while((r=fread(buf+len,1,cap-len,stdin))>0){ len+=r; if(len==cap){cap*=2;buf=realloc(buf,cap);} }
    buf=realloc(buf,len+1); buf[len]=0;
    char*p=buf;
    const char*names[]={"Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"};
    while(*p){
        char*line=p; char*e=strchr(p,'\n');
        if(e){*e=0;p=e+1;} else p+=strlen(p);
        char*tok[8]; int nt=0;
        char*q=line;
        while(*q){
            while(*q==' '||*q=='\t') q++;
            if(!*q) break;
            char*st=q;
            while(*q&&*q!=' '&&*q!='\t') q++;
            if(*q){*q=0;q++;}
            if(nt<8) tok[nt]=st;
            nt++;
        }
        if(nt==0) continue;
        int na=nt-1;
        const char*c=tok[0];
        int need=-1;
        if(!strcmp(c,"valid")||!strcmp(c,"weekday")||!strcmp(c,"isoweek")||!strcmp(c,"fromiso")||!strcmp(c,"holiday")) need=1;
        else if(!strcmp(c,"add")||!strcmp(c,"diff")||!strcmp(c,"addmonths")||!strcmp(c,"workdays")) need=2;
        else if(!strcmp(c,"nth")) need=3;
        if(need<0||na!=need){ puts("ERROR bad query"); continue; }
        long d1,d2,n;
        if(!strcmp(c,"valid")){
            puts(parse_date(tok[1],&d1)?"YES":"NO");
        } else if(!strcmp(c,"weekday")){
            if(!parse_date(tok[1],&d1)){puts("ERROR invalid date");continue;}
            puts(names[d1%7]);
        } else if(!strcmp(c,"add")){
            if(!parse_date(tok[1],&d1)){puts("ERROR invalid date");continue;}
            if(!parse_num(tok[2],&n)){puts("ERROR bad number");continue;}
            long t=d1+n;
            if(t<0||t>MAXD){puts("ERROR out of range");continue;}
            pdate(t);
        } else if(!strcmp(c,"diff")){
            if(!parse_date(tok[1],&d1)||!parse_date(tok[2],&d2)){puts("ERROR invalid date");continue;}
            printf("%ld\n",d2-d1);
        } else if(!strcmp(c,"addmonths")){
            if(!parse_date(tok[1],&d1)){puts("ERROR invalid date");continue;}
            if(!parse_num(tok[2],&n)){puts("ERROR bad number");continue;}
            long y;int m,dd; civil(d1,&y,&m,&dd);
            long tot=y*12+(m-1)+n;
            long ty = tot>=0? tot/12 : -((-tot+11)/12);
            int tm=(int)(tot-ty*12)+1;
            if(ty<1||ty>9999){puts("ERROR out of range");continue;}
            int L=mlen(ty,tm); if(dd>L) dd=L;
            pdate(dfc(ty,tm,dd));
        } else if(!strcmp(c,"isoweek")){
            if(!parse_date(tok[1],&d1)){puts("ERROR invalid date");continue;}
            int wd=(int)(d1%7);
            long T=d1-wd+3;
            long y;int m,dd; civil(T,&y,&m,&dd);
            long doy=T-dfc(y,1,1)+1;
            printf("%04ld-W%02ld-%d\n",y,1+(doy-1)/7,wd+1);
        } else if(!strcmp(c,"fromiso")){
            if(!parse_iso(tok[1],&d1)){puts("ERROR invalid date");continue;}
            if(d1<0||d1>MAXD){puts("ERROR out of range");continue;}
            pdate(d1);
        } else if(!strcmp(c,"nth")){
            int k,wd,Y,M;
            if(!parse_count(tok[1],&k)){puts("ERROR bad number");continue;}
            if(!parse_wd(tok[2],&wd)){puts("ERROR bad weekday");continue;}
            if(!parse_month(tok[3],&Y,&M)){puts("ERROR invalid date");continue;}
            long f=dfc(Y,M,1); int L=mlen(Y,M);
            int day;
            if(k>0){
                int off=(int)((wd-f%7+7)%7);
                day=1+off+(k-1)*7;
            } else {
                long l=f+L-1;
                int off=(int)((l%7-wd+7)%7);
                day=L-off-(-k-1)*7;
            }
            if(day<1||day>L){puts("NONE");continue;}
            pdate(f+day-1);
        } else if(!strcmp(c,"workdays")){
            if(!parse_date(tok[1],&d1)||!parse_date(tok[2],&d2)){puts("ERROR invalid date");continue;}
            if(d1>d2){long t=d1;d1=d2;d2=t;}
            long cnt=fwd(d2+1)-fwd(d1);
            for(int i=0;i<nh;i++) if(hol[i]>=d1&&hol[i]<=d2) cnt--;
            printf("%ld\n",cnt);
        } else if(!strcmp(c,"holiday")){
            if(!parse_date(tok[1],&d1)){puts("ERROR invalid date");continue;}
            if(d1%7<5){
                int f=0; for(int i=0;i<nh;i++) if(hol[i]==d1){f=1;break;}
                if(!f && nh<10000) hol[nh++]=d1;
            }
            puts("OK");
        }
    }
    return 0;
}
```