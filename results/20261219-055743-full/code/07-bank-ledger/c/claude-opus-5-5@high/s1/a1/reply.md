The program reads all of standard input at once and handles each line separately. It looks up account names in a hash table and keeps every amount as an integer number of cents.

1. **Reading and tokenizing.** The whole input is read into one buffer and split on `\n`. Each line is split in place on spaces and tabs. A stray `\r` is also treated as a separator, so Windows line endings work. A line with no tokens is blank and prints nothing.
2. **Command shape (check 1).** The first token must be exactly `OPEN` with 2 tokens, `DEPOSIT` or `WITHDRAW` with 3, or `TRANSFER` with 4. Anything else gives `ERR bad command`.
3. **Amount parsing (check 3).** An amount must be 1–15 digits, optionally followed by `.` and 1–2 digits, and nothing more. It is converted to cents; a single decimal digit counts as tens of cents, so `7.5` becomes 750. The largest possible value is below 10^17 cents, which fits in a 64-bit integer. Zero is rejected.
4. **Accounts.** Names are stored as pointers into the input buffer, in a hash table with 2^19 slots that resolves collisions by linear probing. With at most 200 000 accounts, the table never fills up.
5. **Check order.** The checks run in the order given: duplicate `OPEN`, then invalid amount, then a missing account (`<from>` before `<to>`), then a transfer to the same account, then insufficient funds.
6. **Final report.** Account indices are sorted by name with `strcmp`, which compares bytes as unsigned values, giving byte order. Each balance is printed as `cents/100` and a zero-padded `cents%100`.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define HSZ (1<<19)
static char **names;
static long long *bal;
static int nacc = 0, cap = 0;
static int htab[HSZ];

static unsigned hashs(const char *s){
    unsigned h=2166136261u;
    while(*s){h^=(unsigned char)*s++;h*=16777619u;}
    return h;
}
static int find(const char *s){
    unsigned h=hashs(s)&(HSZ-1);
    while(htab[h]){
        int i=htab[h]-1;
        if(strcmp(names[i],s)==0) return i;
        h=(h+1)&(HSZ-1);
    }
    return -1;
}
static void add(char *s){
    if(nacc==cap){cap=cap?cap*2:1024;names=realloc(names,cap*sizeof(char*));bal=realloc(bal,cap*sizeof(long long));}
    names[nacc]=s;bal[nacc]=0;
    unsigned h=hashs(s)&(HSZ-1);
    while(htab[h]) h=(h+1)&(HSZ-1);
    htab[h]=nacc+1;
    nacc++;
}
static long long parse_amt(const char *s){
    int n=0; long long v=0;
    while(s[n]>='0'&&s[n]<='9'){v=v*10+(s[n]-'0');n++;}
    if(n<1||n>15) return -1;
    v*=100;
    if(s[n]=='.'){
        const char *p=s+n+1; int m=0; long long f=0;
        while(p[m]>='0'&&p[m]<='9'){f=f*10+(p[m]-'0');m++;}
        if(m<1||m>2||p[m]) return -1;
        if(m==1) f*=10;
        v+=f;
    } else if(s[n]) return -1;
    if(v<=0) return -1;
    return v;
}
static int cmpi(const void *a,const void *b){
    return strcmp(names[*(const int*)a],names[*(const int*)b]);
}
static int issep(char c){return c==' '||c=='\t'||c=='\r';}

int main(void){
    size_t len=0,bc=1<<16; char *buf=malloc(bc);
    size_t r;
    while((r=fread(buf+len,1,bc-len-1,stdin))>0){
        len+=r;
        if(bc-len-1==0){bc*=2;buf=realloc(buf,bc);}
    }
    buf[len]=0;
    size_t pos=0;
    char *tok[8];
    while(pos<len){
        size_t e=pos;
        while(e<len&&buf[e]!='\n') e++;
        buf[e]=0;
        char *p=buf+pos;
        int nt=0;
        while(*p){
            while(*p&&issep(*p)) *p++=0;
            if(!*p) break;
            if(nt<8) tok[nt]=p;
            nt++;
            while(*p&&!issep(*p)) p++;
        }
        pos=e+1;
        if(nt==0) continue;
        const char *res="OK";
        const char *c=tok[0];
        if(strcmp(c,"OPEN")==0&&nt==2){
            if(find(tok[1])>=0) res="ERR account exists";
            else add(tok[1]);
        } else if((strcmp(c,"DEPOSIT")==0||strcmp(c,"WITHDRAW")==0)&&nt==3){
            long long a=parse_amt(tok[2]);
            if(a<0) res="ERR invalid amount";
            else{
                int i=find(tok[1]);
                if(i<0) res="ERR no such account";
                else if(c[0]=='D') bal[i]+=a;
                else{
                    if(a>bal[i]) res="ERR insufficient funds";
                    else bal[i]-=a;
                }
            }
        } else if(strcmp(c,"TRANSFER")==0&&nt==4){
            long long a=parse_amt(tok[3]);
            if(a<0) res="ERR invalid amount";
            else{
                int i=find(tok[1]);
                int j=i>=0?find(tok[2]):-1;
                if(i<0||j<0) res="ERR no such account";
                else if(i==j) res="ERR same account";
                else if(a>bal[i]) res="ERR insufficient funds";
                else {bal[i]-=a;bal[j]+=a;}
            }
        } else res="ERR bad command";
        fputs(res,stdout);fputc('\n',stdout);
    }
    puts("BALANCES");
    int *idx=malloc((nacc+1)*sizeof(int));
    for(int i=0;i<nacc;i++) idx[i]=i;
    qsort(idx,nacc,sizeof(int),cmpi);
    for(int k=0;k<nacc;k++){
        int i=idx[k];
        printf("%s %lld.%02lld\n",names[i],bal[i]/100,bal[i]%100);
    }
    return 0;
}
```