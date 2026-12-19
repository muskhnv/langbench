**Approach**

- **Day numbers.** Every date is converted to a day number, with 0001-01-01 as day 0 and 9999-12-31 as day 3 652 058.
  - The days before year `y` are `365(y-1) + (y-1)/4 - (y-1)/100 + (y-1)/400`.
  - Day 0 is a Monday, so the weekday is `n % 7`, with 0 meaning Monday.
- **Back to a date.** To turn a day number into a date, estimate the year as `n / 365.2425 + 1`. Correct the estimate with a couple of loop steps, then walk through at most 12 months.
- **add / diff.** These are plain arithmetic on day numbers. `add` checks that the result stays in the range.
- **addmonths.** Compute `total = 12y + (m-1) + N` and split it with floor division. Reject a target year outside 0001–9999, then clamp the day to the length of the target month.
- **isoweek.** Find the Thursday of the date's week, `T = n - wd + 3`. Its calendar year is the ISO year, and its day of year `t` gives the week number `1 + (t-1)/7`.
- **fromiso.** Week 1's Monday is the day of January 4 minus that day's weekday. Add `(w-1)*7 + (d-1)` and check the range. A year has 53 weeks if January 1 is a Thursday, or a Wednesday in a leap year.
- **nth.** For positive K, find the offset of the first matching weekday from the 1st of the month, then add `(K-1)*7`. For negative K, do the same backwards from the last day of the month. Print `NONE` if the result falls outside the month.
- **workdays.** The number of Monday–Friday days in `[0, x)` is `(x/7)*5 + min(x%7, 5)`. The count for an inclusive range is a difference of two such values.
  - Holidays are stored once each, and only if they fall on a weekday, using a seen-array to skip duplicates.
  - The holidays inside the range are subtracted by scanning that list. With at most 3 000 lines this is cheap.
- **Errors.** Checks run in the required order: command name and argument count first, then each argument from left to right, then the range of the result.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAXDAY 3652058L

static const int mlen[13]={0,31,28,31,30,31,30,31,31,30,31,30,31};
static int isleap(long y){return (y%4==0&&y%100!=0)||y%400==0;}
static int monlen(long y,int m){return (m==2&&isleap(y))?29:mlen[m];}
static long ybefore(long y){long p=y-1;return 365*p+p/4-p/100+p/400;}
static long daynum(long y,int m,int d){
    long n=ybefore(y);
    for(int i=1;i<m;i++)n+=monlen(y,i);
    return n+d-1;
}
static void fromday(long n,long*py,int*pm,int*pd){
    long y=(long)(n/365.2425)+1;
    if(y<1)y=1;
    while(y>1&&ybefore(y)>n)y--;
    while(ybefore(y+1)<=n)y++;
    long r=n-ybefore(y);
    int m=1;
    while(r>=monlen(y,m)){r-=monlen(y,m);m++;}
    *py=y;*pm=m;*pd=(int)r+1;
}
static int isd(char c){return c>='0'&&c<='9';}
static int parsedate(const char*s,long*n){
    if(strlen(s)!=10)return 0;
    for(int i=0;i<10;i++){
        if(i==4||i==7){if(s[i]!='-')return 0;}
        else if(!isd(s[i]))return 0;
    }
    long y=(s[0]-'0')*1000+(s[1]-'0')*100+(s[2]-'0')*10+(s[3]-'0');
    int m=(s[5]-'0')*10+(s[6]-'0');
    int d=(s[8]-'0')*10+(s[9]-'0');
    if(y<1||m<1||m>12||d<1||d>monlen(y,m))return 0;
    *n=daynum(y,m,d);return 1;
}
static int parsemonth(const char*s,long*y,int*m){
    if(strlen(s)!=7)return 0;
    for(int i=0;i<7;i++){
        if(i==4){if(s[i]!='-')return 0;}
        else if(!isd(s[i]))return 0;
    }
    *y=(s[0]-'0')*1000+(s[1]-'0')*100+(s[2]-'0')*10+(s[3]-'0');
    *m=(s[5]-'0')*10+(s[6]-'0');
    if(*y<1||*m<1||*m>12)return 0;
    return 1;
}
static int isoweeks(long y){
    int w=(int)(ybefore(y)%7);
    if(w==3||(w==2&&isleap(y)))return 53;
    return 52;
}
static int parseiso(const char*s,long*y,int*w,int*d){
    if(strlen(s)!=10)return 0;
    for(int i=0;i<10;i++){
        if(i==4||i==8){if(s[i]!='-')return 0;}
        else if(i==5){if(s[i]!='W')return 0;}
        else if(!isd(s[i]))return 0;
    }
    *y=(s[0]-'0')*1000+(s[1]-'0')*100+(s[2]-'0')*10+(s[3]-'0');
    *w=(s[6]-'0')*10+(s[7]-'0');
    *d=s[9]-'0';
    if(*y<1||*d<1||*d>7||*w<1||*w>isoweeks(*y))return 0;
    return 1;
}
static int parsenum(const char*s,long*v){
    int neg=0;
    if(*s=='-'){neg=1;s++;}
    int L=strlen(s);
    if(L<1||L>7)return 0;
    long r=0;
    for(int i=0;i<L;i++){if(!isd(s[i]))return 0;r=r*10+(s[i]-'0');}
    *v=neg?-r:r;return 1;
}
static int parsecount(const char*s,int*k){
    const char*a[]={"1","2","3","4","5","-1","-2","-3","-4","-5"};
    int v[]={1,2,3,4,5,-1,-2,-3,-4,-5};
    for(int i=0;i<10;i++)if(!strcmp(s,a[i])){*k=v[i];return 1;}
    return 0;
}
static int parsewd(const char*s,int*w){
    const char*a[]={"Mon","Tue","Wed","Thu","Fri","Sat","Sun"};
    for(int i=0;i<7;i++)if(!strcmp(s,a[i])){*w=i;return 1;}
    return 0;
}
static void printdate(long n){
    long y;int m,d;fromday(n,&y,&m,&d);
    printf("%04ld-%02d-%02d\n",y,m,d);
}
static long fw(long x){return (x/7)*5+(x%7<5?x%7:5);}

static unsigned char *hseen;
static long *hol;static int nh=0;

#define BAD_DATE {puts("ERROR invalid date");return;}
#define BAD_NUM {puts("ERROR bad number");return;}
#define OOR {puts("ERROR out of range");return;}

static void handle(char**t,int nt){
    const char*c=t[0];int na=nt-1;
    static const char*days[]={"Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"};
    if(!strcmp(c,"valid")&&na==1){long n;puts(parsedate(t[1],&n)?"YES":"NO");}
    else if(!strcmp(c,"weekday")&&na==1){long n;if(!parsedate(t[1],&n))BAD_DATE;puts(days[n%7]);}
    else if(!strcmp(c,"add")&&na==2){
        long n,v;if(!parsedate(t[1],&n))BAD_DATE;if(!parsenum(t[2],&v))BAD_NUM;
        long r=n+v;if(r<0||r>MAXDAY)OOR;printdate(r);
    }
    else if(!strcmp(c,"diff")&&na==2){
        long a,b;if(!parsedate(t[1],&a))BAD_DATE;if(!parsedate(t[2],&b))BAD_DATE;
        printf("%ld\n",b-a);
    }
    else if(!strcmp(c,"addmonths")&&na==2){
        long n,v;if(!parsedate(t[1],&n))BAD_DATE;if(!parsenum(t[2],&v))BAD_NUM;
        long y;int m,d;fromday(n,&y,&m,&d);
        long tot=y*12+(m-1)+v;
        long ty=tot>=0?tot/12:-((-tot+11)/12);
        int tm=(int)(tot-ty*12)+1;
        if(ty<1||ty>9999)OOR;
        int L=monlen(ty,tm);if(d>L)d=L;
        printf("%04ld-%02d-%02d\n",ty,tm,d);
    }
    else if(!strcmp(c,"isoweek")&&na==1){
        long n;if(!parsedate(t[1],&n))BAD_DATE;
        int wd=n%7;long T=n-wd+3;
        long y;int m,d;fromday(T,&y,&m,&d);
        long doy=T-ybefore(y)+1;
        printf("%04ld-W%02ld-%d\n",y,1+(doy-1)/7,wd+1);
    }
    else if(!strcmp(c,"fromiso")&&na==1){
        long y;int w,d;if(!parseiso(t[1],&y,&w,&d))BAD_DATE;
        long j4=ybefore(y)+3;long mon=j4-j4%7;
        long r=mon+(long)(w-1)*7+(d-1);
        if(r<0||r>MAXDAY)OOR;printdate(r);
    }
    else if(!strcmp(c,"nth")&&na==3){
        int k,wd;long y;int m;
        if(!parsecount(t[1],&k))BAD_NUM;
        if(!parsewd(t[2],&wd)){puts("ERROR bad weekday");return;}
        if(!parsemonth(t[3],&y,&m))BAD_DATE;
        long n0=daynum(y,m,1);int L=monlen(y,m);
        long day;
        if(k>0){int off=(wd-(int)(n0%7)+7)%7;day=off+(long)(k-1)*7;}
        else{long nl=n0+L-1;int off=((int)(nl%7)-wd+7)%7;day=L-1-off-(long)(-k-1)*7;}
        if(day<0||day>=L)puts("NONE");else printdate(n0+day);
    }
    else if(!strcmp(c,"workdays")&&na==2){
        long a,b;if(!parsedate(t[1],&a))BAD_DATE;if(!parsedate(t[2],&b))BAD_DATE;
        if(a>b){long x=a;a=b;b=x;}
        long cnt=fw(b+1)-fw(a);
        for(int i=0;i<nh;i++)if(hol[i]>=a&&hol[i]<=b)cnt--;
        printf("%ld\n",cnt);
    }
    else if(!strcmp(c,"holiday")&&na==1){
        long n;if(!parsedate(t[1],&n))BAD_DATE;
        if(!hseen[n]){hseen[n]=1;if(n%7<5)hol[nh++]=n;}
        puts("OK");
    }
    else puts("ERROR bad query");
}

int main(void){
    size_t cap=1<<16,len=0;char*buf=malloc(cap);
    size_t r;
    while((r=fread(buf+len,1,cap-len,stdin))>0){len+=r;if(len==cap){cap*=2;buf=realloc(buf,cap);}}
    buf=realloc(buf,len+2);buf[len]=0;
    hseen=calloc(MAXDAY+1,1);
    hol=malloc(sizeof(long)*(len+10));
    size_t i=0;
    while(i<len){
        size_t j=i;while(j<len&&buf[j]!='\n')j++;
        buf[j]=0;
        char*t[8];int nt=0;
        char*p=buf+i;
        while(*p){
            while(*p==' '||*p=='\t')p++;
            if(!*p)break;
            char*s=p;
            while(*p&&*p!=' '&&*p!='\t')p++;
            if(*p){*p=0;p++;}
            if(nt<8)t[nt]=s;
            nt++;
        }
        if(nt>0){
            if(nt>8)puts("ERROR bad query");
            else handle(t,nt);
        }
        i=j+1;
    }
    return 0;
}
```