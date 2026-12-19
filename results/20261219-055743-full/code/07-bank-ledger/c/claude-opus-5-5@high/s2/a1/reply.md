Approach:

- **Reading input.** All of stdin is read at once and split into lines in place. A trailing `\r` is treated as whitespace, which is safe because names contain only printable characters.
- **Tokenizing.** Each line is split on spaces and tabs. A line with no tokens is blank and prints nothing.
- **Command check.** The command must match exactly (case-sensitive) and have the right token count: `OPEN` 2, `DEPOSIT`/`WITHDRAW` 3, `TRANSFER` 4. Anything else gives `ERR bad command`.
- **Amounts.** An amount is parsed by hand against `^[0-9]{1,15}(\.[0-9]{1,2})?$` and stored as integer cents in `long long`, so no floating point is used. Zero is rejected. The largest possible value is about 10^17 cents, which fits.
- **Accounts.** Names go in an open-addressing hash table with 2^19 slots, enough for up to 200,000 accounts.
- **Check order.** The checks run in the required sequence: exists, then amount, then account lookup (`<from>` before `<to>`), then same account, then funds.
- **Final listing.** Accounts are sorted with `strcmp`, which compares in byte order. Each is printed as `name whole.cc` with two decimals.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define HSIZE (1u<<19)
static char *hname[HSIZE];
static long long hbal[HSIZE];
static int hused[HSIZE];

static unsigned long long hashs(const char *s){
    unsigned long long h=1469598103934665603ULL;
    while(*s){h^=(unsigned char)*s++;h*=1099511628211ULL;}
    return h;
}
/* returns slot index; found set if exists */
static unsigned find(const char *s,int *found){
    unsigned i=(unsigned)(hashs(s)&(HSIZE-1));
    while(hused[i]){
        if(strcmp(hname[i],s)==0){*found=1;return i;}
        i=(i+1)&(HSIZE-1);
    }
    *found=0;return i;
}
static int parse_amount(const char *s,long long *out){
    long long v=0;int nd=0;
    while(*s>='0'&&*s<='9'){v=v*10+(*s-'0');nd++;s++;if(nd>15)return 0;}
    if(nd<1)return 0;
    long long c=v*100;
    if(*s=='.'){
        s++;int fd=0;long long f=0;
        while(*s>='0'&&*s<='9'){f=f*10+(*s-'0');fd++;s++;if(fd>2)return 0;}
        if(fd<1)return 0;
        if(fd==1)f*=10;
        c+=f;
    }
    if(*s)return 0;
    if(c<=0)return 0;
    *out=c;return 1;
}
static int cmpp(const void*a,const void*b){
    return strcmp(*(char*const*)a,*(char*const*)b);
}
static int idxs[HSIZE];
static int cmpi(const void*a,const void*b){
    return strcmp(hname[*(const int*)a],hname[*(const int*)b]);
}

int main(void){
    size_t cap=1<<20,len=0;
    char *buf=malloc(cap);
    size_t r;
    while((r=fread(buf+len,1,cap-len,stdin))>0){
        len+=r;
        if(len==cap){cap*=2;buf=realloc(buf,cap);}
    }
    buf=realloc(buf,len+1);buf[len]=0;
    static char outb[1<<16];
    setvbuf(stdout,outb,_IOFBF,sizeof outb);
    (void)cmpp;
    char *p=buf,*end=buf+len;
    while(p<end){
        char *ls=p;
        while(p<end&&*p!='\n')p++;
        char *le=p;
        if(p<end){*p=0;p++;}
        /* tokenize */
        char *tok[5];int nt=0;
        char *q=ls;
        while(q<le){
            while(q<le&&(*q==' '||*q=='\t'||*q=='\r'))*q++=0;
            if(q>=le)break;
            if(nt<5)tok[nt]=q;
            nt++;
            while(q<le&&!(*q==' '||*q=='\t'||*q=='\r'))q++;
            if(q<le)*q++=0;
        }
        if(nt==0)continue;
        int type=-1;
        if(nt==2&&strcmp(tok[0],"OPEN")==0)type=0;
        else if(nt==3&&strcmp(tok[0],"DEPOSIT")==0)type=1;
        else if(nt==3&&strcmp(tok[0],"WITHDRAW")==0)type=2;
        else if(nt==4&&strcmp(tok[0],"TRANSFER")==0)type=3;
        if(type<0){puts("ERR bad command");continue;}
        if(type==0){
            int f;unsigned i=find(tok[1],&f);
            if(f){puts("ERR account exists");continue;}
            hused[i]=1;hname[i]=tok[1];hbal[i]=0;
            puts("OK");continue;
        }
        long long amt;
        if(!parse_amount(tok[nt-1],&amt)){puts("ERR invalid amount");continue;}
        if(type==1||type==2){
            int f;unsigned i=find(tok[1],&f);
            if(!f){puts("ERR no such account");continue;}
            if(type==2){
                if(amt>hbal[i]){puts("ERR insufficient funds");continue;}
                hbal[i]-=amt;
            } else hbal[i]+=amt;
            puts("OK");continue;
        }
        int f1,f2;
        unsigned a=find(tok[1],&f1);
        if(!f1){puts("ERR no such account");continue;}
        unsigned b=find(tok[2],&f2);
        if(!f2){puts("ERR no such account");continue;}
        if(a==b){puts("ERR same account");continue;}
        if(amt>hbal[a]){puts("ERR insufficient funds");continue;}
        hbal[a]-=amt;hbal[b]+=amt;
        puts("OK");
    }
    puts("BALANCES");
    int n=0;
    for(unsigned i=0;i<HSIZE;i++)if(hused[i])idxs[n++]=(int)i;
    qsort(idxs,n,sizeof(int),cmpi);
    for(int k=0;k<n;k++){
        long long v=hbal[idxs[k]];
        printf("%s %lld.%02lld\n",hname[idxs[k]],v/100,v%100);
    }
    fflush(stdout);
    return 0;
}
```