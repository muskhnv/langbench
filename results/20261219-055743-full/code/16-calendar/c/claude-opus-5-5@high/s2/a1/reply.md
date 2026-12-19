Each date is converted to a day number, with 0001-01-01 as day 0 (a Monday). Arithmetic and range checks are then done on integers, so no query steps through the calendar day by day.

- **Day number:** computed in closed form as `365*(y-1) + (y-1)/4 - (y-1)/100 + (y-1)/400` plus the day of the year minus 1. The reverse conversion uses the standard civil-from-days algorithm.
- **Weekday:** day number mod 7, where 0 is Monday.
- **`add`, `diff`:** integer arithmetic on day numbers. Results outside day 0 to the day number of 9999-12-31 are reported as out of range.
- **`addmonths`:** the target month is found from `Y*12 + (M-1) + N` with floor division, so negative values carry correctly. The day is then clamped to the month length.
- **`isoweek`:** take the Thursday of D's Monday-to-Sunday week, then apply the formula from the statement.
- **`fromiso`:** take the Monday of the week containing January 4 and add `(w-1)*7 + (d-1)` days.
- **`nth`:** the first or last occurrence in the month comes from the weekday of the month's first or last day. Step 7 days per extra count and print `NONE` if this leaves the month.
- **`workdays`:** the number of Monday–Friday days in `[0, n)` is `n/7*5 + min(n%7, 5)`. Holidays that fall on weekdays and inside the range are then subtracted. They are stored without duplicates, and a linear scan is fast enough for 3000 lines.
- **Errors:** the command and argument count are checked first, then each argument from left to right, then whether the result is in range.

```c
#include <stdio.h>
#include <string.h>
#include <ctype.h>

static int isleap(long y){ return (y%4==0 && y%100!=0) || y%400==0; }
static int mlen(long y,int m){
    static const int L[12]={31,28,31,30,31,30,31,31,30,31,30,31};
    if(m==2 && isleap(y)) return 29;
    return L[m-1];
}
static long long days_of(long y,int m,int d){
    long long yy=y-1;
    long long n=365*yy+yy/4-yy/100+yy/400;
    for(int i=1;i<m;i++) n+=mlen(y,i);
    return n+d-1;
}
static void civil(long long z,long *Y,int *M,int *D){
    /* Hinnant: z days since 1970-01-01 */
    z += 719468;
    long long era=(z>=0?z:z-146096)/146097;
    long long doe=z-era*146097;
    long long yoe=(doe-doe/1460+doe/36524-doe/146096)/365;
    long long y=yoe+era*400;
    long long doy=doe-(365*yoe+yoe/4-yoe/100);
    long long mp=(5*doy+2)/153;
    long long d=doy-(153*mp+2)/5+1;
    long long m=mp<10?mp+3:mp-9;
    *Y=(long)(y+(m<=2)); *M=(int)m; *D=(int)d;
}
static long long OFF; /* days_of(1970,1,1) */
static void fromday(long long n,long *y,int *m,int *d){ civil(n-OFF,y,m,d); }
static long long MAXD;

static int dig(const char*s,int n){ for(int i=0;i<n;i++) if(!isdigit((unsigned char)s[i])) return 0; return 1; }
static int num(const char*s,int n){ int v=0; for(int i=0;i<n;i++) v=v*10+(s[i]-'0'); return v; }

static int pdate(const char*s,long long*out){
    if(strlen(s)!=10) return 0;
    if(!dig(s,4)||s[4]!='-'||!dig(s+5,2)||s[7]!='-'||!dig(s+8,2)) return 0;
    int y=num(s,4),m=num(s+5,2),d=num(s+8,2);
    if(y<1||m<1||m>12||d<1||d>mlen(y,m)) return 0;
    *out=days_of(y,m,d); return 1;
}
static int pmonth(const char*s,int*y,int*m){
    if(strlen(s)!=7) return 0;
    if(!dig(s,4)||s[4]!='-'||!dig(s+5,2)) return 0;
    *y=num(s,4); *m=num(s+5,2);
    return *y>=1 && *m>=1 && *m<=12;
}
static int wd(long long n){ return (int)(((n%7)+7)%7); }
static int isoweeks(int y){
    int w=wd(days_of(y,1,1));
    if(w==3) return 53;
    if(isleap(y)&&w==2) return 53;
    return 52;
}
static int piso(const char*s,int*y,int*w,int*d){
    if(strlen(s)!=10) return 0;
    if(!dig(s,4)||s[4]!='-'||s[5]!='W'||!dig(s+6,2)||s[8]!='-'||!dig(s+9,1)) return 0;
    *y=num(s,4); *w=num(s+6,2); *d=num(s+9,1);
    if(*y<1||*d<1||*d>7||*w<1||*w>isoweeks(*y)) return 0;
    return 1;
}
static int pnum(const char*s,long long*out){
    int neg=0; if(*s=='-'){neg=1;s++;}
    int n=strlen(s);
    if(n<1||n>7||!dig(s,n)) return 0;
    long long v=num(s,n); *out=neg?-v:v; return 1;
}
static int pcount(const char*s,int*k){
    const char*v[]={"1","2","3","4","5","-1","-2","-3","-4","-5"};
    for(int i=0;i<10;i++) if(!strcmp(s,v[i])){ *k=i<5?i+1:-(i-4); return 1; }
    return 0;
}
static const char*WDS[7]={"Mon","Tue","Wed","Thu","Fri","Sat","Sun"};
static const char*WDL[7]={"Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"};
static int pwd(const char*s,int*w){ for(int i=0;i<7;i++) if(!strcmp(s,WDS[i])){*w=i;return 1;} return 0; }

static void pd(long long n){ long y;int m,d; fromday(n,&y,&m,&d); printf("%04ld-%02d-%02d\n",y,m,d); }
static long long hol[4000]; static int nh=0;
static long long fw(long long n){ return n/7*5 + (n%7<5?n%7:5); }

int main(void){
    OFF=days_of(1970,1,1);
    MAXD=days_of(9999,12,31);
    static char line[1<<16];
    while(fgets(line,sizeof line,stdin)){
        char*tok[64]; int nt=0;
        char*p=line;
        while(*p){
            while(*p==' '||*p=='\t'||*p=='\n') *p++=0;
            if(!*p) break;
            if(nt<64) tok[nt++]=p;
            while(*p&&*p!=' '&&*p!='\t'&&*p!='\n') p++;
        }
        if(nt==0) continue;
        const char*c=tok[0]; int na=nt-1;
        const char*names[]={"valid","weekday","add","diff","addmonths","isoweek","fromiso","nth","workdays","holiday"};
        int ar[]={1,1,2,2,2,1,1,3,2,1};
        int ci=-1; for(int i=0;i<10;i++) if(!strcmp(c,names[i])) ci=i;
        if(ci<0||ar[ci]!=na){ puts("ERROR bad query"); continue; }
        long long a,b,n;
        switch(ci){
        case 0: puts(pdate(tok[1],&a)?"YES":"NO"); break;
        case 1: if(!pdate(tok[1],&a)){puts("ERROR invalid date");break;} puts(WDL[wd(a)]); break;
        case 2:
            if(!pdate(tok[1],&a)){puts("ERROR invalid date");break;}
            if(!pnum(tok[2],&n)){puts("ERROR bad number");break;}
            a+=n; if(a<0||a>MAXD){puts("ERROR out of range");break;}
            pd(a); break;
        case 3:
            if(!pdate(tok[1],&a)||!pdate(tok[2],&b)){puts("ERROR invalid date");break;}
            printf("%lld\n",b-a); break;
        case 4: {
            if(!pdate(tok[1],&a)){puts("ERROR invalid date");break;}
            if(!pnum(tok[2],&n)){puts("ERROR bad number");break;}
            long y;int m,d; fromday(a,&y,&m,&d);
            long long t=(long long)y*12+(m-1)+n;
            long long ty=t>=0?t/12:-((-t+11)/12);
            int tm=(int)(t-ty*12)+1;
            if(ty<1||ty>9999){puts("ERROR out of range");break;}
            int L=mlen(ty,tm); if(d>L) d=L;
            pd(days_of(ty,tm,d)); break; }
        case 5: {
            if(!pdate(tok[1],&a)){puts("ERROR invalid date");break;}
            int w=wd(a); long long T=a-w+3;
            long y;int m,d; fromday(T,&y,&m,&d);
            long long t=T-days_of(y,1,1)+1;
            printf("%04ld-W%02d-%d\n",y,(int)(1+(t-1)/7),w+1); break; }
        case 6: {
            int y,w,d;
            if(!piso(tok[1],&y,&w,&d)){puts("ERROR invalid date");break;}
            long long j4=days_of(y,1,4);
            long long r=j4-wd(j4)+(long long)(w-1)*7+d-1;
            if(r<0||r>MAXD){puts("ERROR out of range");break;}
            pd(r); break; }
        case 7: {
            int k,w,y,m;
            if(!pcount(tok[1],&k)){puts("ERROR bad number");break;}
            if(!pwd(tok[2],&w)){puts("ERROR bad weekday");break;}
            if(!pmonth(tok[3],&y,&m)){puts("ERROR invalid date");break;}
            int L=mlen(y,m); long long f=days_of(y,m,1);
            int day;
            if(k>0){ int first=1+((w-wd(f))%7+7)%7; day=first+7*(k-1); if(day>L){puts("NONE");break;} }
            else { int last=L-((wd(f+L-1)-w)%7+7)%7; day=last-7*(-k-1); if(day<1){puts("NONE");break;} }
            pd(f+day-1); break; }
        case 8: {
            if(!pdate(tok[1],&a)||!pdate(tok[2],&b)){puts("ERROR invalid date");break;}
            if(a>b){long long t=a;a=b;b=t;}
            long long r=fw(b+1)-fw(a);
            for(int i=0;i<nh;i++) if(hol[i]>=a&&hol[i]<=b) r--;
            printf("%lld\n",r); break; }
        case 9: {
            if(!pdate(tok[1],&a)){puts("ERROR invalid date");break;}
            if(wd(a)<5){ int f=0; for(int i=0;i<nh;i++) if(hol[i]==a){f=1;break;} if(!f&&nh<4000) hol[nh++]=a; }
            puts("OK"); break; }
        }
    }
    return 0;
}
```