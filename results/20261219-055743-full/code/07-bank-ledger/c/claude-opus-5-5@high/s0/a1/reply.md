The program reads all of standard input into memory and processes it line by line.

**Parsing**
- Tokens are split in place on spaces, tabs, `\r`, `\v` and `\f`.
- This handles CRLF line endings.
- It also treats a whitespace-only line as blank.

**Money**
- All money is kept as integer cents in `long long`.
- A valid amount is at most 15 integer digits plus 2 decimals, so it is below 10^17 cents.
- Balances stay below 10^15 units, which is also below 10^17 cents.
- Both fit easily in a signed 64-bit integer, and no floating point is used.

**Accounts**
- Accounts live in an open-addressing hash table with 2^19 slots, keyed by name.
- That table size is enough for up to 200 000 accounts.

**Checks**
- Each command is checked in the required order: token count/command name, existing account (for `OPEN`), amount validity, account existence (`from` then `to`), same account, then funds.
- The first failing check is printed.

**Final listing**
- Accounts are sorted with `strcmp`, which compares bytes as unsigned values and so gives byte order.
- Each balance is printed as `cents/100` and `cents%100` with two digits.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define HSIZE (1<<19)
static char *hname[HSIZE];
static int hidx[HSIZE];
static char **names;
static long long *bal;
static int nacc = 0;

static unsigned long hashs(const char *s){
    unsigned long h=1469598103934665603UL;
    while(*s){h^=(unsigned char)*s++;h*=1099511628211UL;}
    return h;
}
static int find(const char *s){
    unsigned long h=hashs(s)&(HSIZE-1);
    while(hname[h]){
        if(strcmp(hname[h],s)==0) return hidx[h];
        h=(h+1)&(HSIZE-1);
    }
    return -1;
}
static void add(char *s){
    unsigned long h=hashs(s)&(HSIZE-1);
    while(hname[h]) h=(h+1)&(HSIZE-1);
    hname[h]=s; hidx[h]=nacc;
    names[nacc]=s; bal[nacc]=0; nacc++;
}
static long long parse_amt(const char *s){
    /* returns cents >0 or -1 */
    int n=0; long long v=0;
    while(s[n]>='0'&&s[n]<='9'){ v=v*10+(s[n]-'0'); n++; if(n>15) return -1; }
    if(n==0) return -1;
    v*=100;
    const char *p=s+n;
    if(*p=='.'){
        p++;
        int m=0; long long f=0;
        while(p[m]>='0'&&p[m]<='9'){ f=f*10+(p[m]-'0'); m++; if(m>2) return -1; }
        if(m==0) return -1;
        if(p[m]!=0) return -1;
        if(m==1) f*=10;
        v+=f;
    } else if(*p!=0) return -1;
    if(v<=0) return -1;
    return v;
}
static int isws(char c){ return c==' '||c=='\t'||c=='\r'||c=='\v'||c=='\f'; }
static int cmpn(const void *a,const void *b){
    int x=*(const int*)a,y=*(const int*)b;
    return strcmp(names[x],names[y]);
}
int main(void){
    size_t cap=1<<20,len=0;
    char *buf=malloc(cap);
    size_t r;
    while((r=fread(buf+len,1,cap-len,stdin))>0){
        len+=r;
        if(len==cap){cap*=2;buf=realloc(buf,cap);}
    }
    buf=realloc(buf,len+1); buf[len]=0;
    int lines=1; for(size_t i=0;i<len;i++) if(buf[i]=='\n') lines++;
    names=malloc(sizeof(char*)*(lines+1));
    bal=malloc(sizeof(long long)*(lines+1));
    size_t ocap=1<<20,olen=0; char *out=malloc(ocap);
#define EMIT(str) do{ size_t L=strlen(str); if(olen+L+64>ocap){ocap*=2;out=realloc(out,ocap);} memcpy(out+olen,str,L); olen+=L; }while(0)
    size_t pos=0;
    while(pos<len){
        size_t e=pos; while(e<len&&buf[e]!='\n') e++;
        buf[e]=0;
        char *tok[5]; int nt=0;
        char *p=buf+pos;
        while(*p){
            while(*p&&isws(*p)) p++;
            if(!*p) break;
            if(nt<5) tok[nt]=p;
            nt++;
            while(*p&&!isws(*p)) p++;
            if(*p){*p=0;p++;}
        }
        pos=e+1;
        if(nt==0) continue;
        const char *res="OK\n";
        char *c=tok[0];
        if(strcmp(c,"OPEN")==0&&nt==2){
            if(find(tok[1])>=0) res="ERR account exists\n";
            else add(tok[1]);
        } else if(strcmp(c,"DEPOSIT")==0&&nt==3){
            long long a=parse_amt(tok[2]);
            int i;
            if(a<0) res="ERR invalid amount\n";
            else if((i=find(tok[1]))<0) res="ERR no such account\n";
            else bal[i]+=a;
        } else if(strcmp(c,"WITHDRAW")==0&&nt==3){
            long long a=parse_amt(tok[2]);
            int i;
            if(a<0) res="ERR invalid amount\n";
            else if((i=find(tok[1]))<0) res="ERR no such account\n";
            else if(a>bal[i]) res="ERR insufficient funds\n";
            else bal[i]-=a;
        } else if(strcmp(c,"TRANSFER")==0&&nt==4){
            long long a=parse_amt(tok[3]);
            int i,j;
            if(a<0) res="ERR invalid amount\n";
            else if((i=find(tok[1]))<0) res="ERR no such account\n";
            else if((j=find(tok[2]))<0) res="ERR no such account\n";
            else if(i==j) res="ERR same account\n";
            else if(a>bal[i]) res="ERR insufficient funds\n";
            else {bal[i]-=a;bal[j]+=a;}
        } else res="ERR bad command\n";
        EMIT(res);
    }
    EMIT("BALANCES\n");
    int *ord=malloc(sizeof(int)*(nacc+1));
    for(int i=0;i<nacc;i++) ord[i]=i;
    qsort(ord,nacc,sizeof(int),cmpn);
    for(int k=0;k<nacc;k++){
        int i=ord[k];
        EMIT(names[i]);
        char tmp[64];
        sprintf(tmp," %lld.%02lld\n",bal[i]/100,bal[i]%100);
        EMIT(tmp);
    }
    fwrite(out,1,olen,stdout);
    return 0;
}
```