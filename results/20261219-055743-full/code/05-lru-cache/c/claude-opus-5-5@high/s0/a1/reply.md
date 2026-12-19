Approach: a hash map from key to node index, plus a doubly linked list ordered by recency.

**Data structures**
- Nodes live in a pool of size C+1. The list head is the most recently used key and the tail is the least recently used.
- The hash table uses open addressing with linear probing. Size is 2^20, about 1M slots, for at most 200k live keys.
- Deleting from a linear-probing table needs care, because a plain empty slot would break probe chains. Two options:
  - tombstones, whose count is bounded by the number of evictions (up to 500k) and could fill the table;
  - backward-shift deletion, which keeps chains intact with no tombstones.
- I use backward-shift deletion. Each table slot stores a node index (-1 means empty), and the key is read from the node.

**Backward-shift deletion**
1. Empty slot `i`, then set `j = i`.
2. Loop: `j = (j+1) & mask`. If slot `j` is empty, stop.
3. Let `k` be the ideal slot of the entry at `j`. If `k` is cyclically in `(i, j]`, the entry can stay; continue.
4. Otherwise move the entry from `j` to `i`, empty `j`, set `i = j`, and continue.

**Hashing**: splitmix64 on the key.

**Eviction**: when the cache is full, take the tail node, delete its key from the hash table, unlink it, and reuse the node for the new key.

**I/O**: read the whole input with fread and parse it by hand. Output goes into a large buffer written with fwrite. The output size is bounded by about 500k lines of ~25 chars, plus the STATE line of 200k keys at ~21 chars each, which is fine. The buffer is flushed whenever it gets nearly full.

**Parsing**: each operation starts with a token. If it begins with 'P' it is a PUT, otherwise a GET. Integers may be negative.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

static char *ib; static size_t ip, il;
static long long rd(void){
    while(ip<il && (ib[ip]==' '||ib[ip]=='\n'||ib[ip]=='\r'||ib[ip]=='\t')) ip++;
    int neg=0; if(ip<il && (ib[ip]=='-'||ib[ip]=='+')){neg=ib[ip]=='-';ip++;}
    unsigned long long v=0;
    while(ip<il && ib[ip]>='0'&&ib[ip]<='9'){v=v*10+(ib[ip]-'0');ip++;}
    return neg?(long long)(0ULL-v):(long long)v;
}
static char rdop(void){
    while(ip<il && (ib[ip]==' '||ib[ip]=='\n'||ib[ip]=='\r'||ib[ip]=='\t')) ip++;
    char c=ib[ip];
    while(ip<il && ib[ip]!=' '&&ib[ip]!='\n'&&ib[ip]!='\r'&&ib[ip]!='\t') ip++;
    return c;
}
static char ob[1<<16]; static size_t op;
static void fl(void){fwrite(ob,1,op,stdout);op=0;}
static void wc(char c){if(op>=sizeof ob)fl();ob[op++]=c;}
static void ws(const char*s){while(*s)wc(*s++);}
static void wn(long long x){
    char t[24];int n=0;unsigned long long u;
    if(x<0){wc('-');u=0ULL-(unsigned long long)x;}else u=x;
    do{t[n++]='0'+u%10;u/=10;}while(u);
    while(n)wc(t[--n]);
}
#define HS (1<<20)
#define MASK (HS-1)
static int ht[HS];
static long long *K,*V; static int *pr,*nx;
static int head=-1,tail=-1;
static unsigned hsh(long long k){
    uint64_t z=(uint64_t)k+0x9e3779b97f4a7c15ULL;
    z=(z^(z>>30))*0xbf58476d1ce4e5b9ULL;
    z=(z^(z>>27))*0x94d049bb133111ebULL;
    z^=z>>31; return (unsigned)(z&MASK);
}
static int findslot(long long k){
    unsigned i=hsh(k);
    while(ht[i]!=-1){ if(K[ht[i]]==k) return i; i=(i+1)&MASK;}
    return -(int)i-1;
}
static void hdel(unsigned i){
    ht[i]=-1; unsigned j=i;
    for(;;){
        j=(j+1)&MASK;
        if(ht[j]==-1) return;
        unsigned k=hsh(K[ht[j]]);
        int stay = (i<=j) ? (i<k && k<=j) : (i<k || k<=j);
        if(stay) continue;
        ht[i]=ht[j]; ht[j]=-1; i=j;
    }
}
static void unlink_(int n){
    if(pr[n]!=-1) nx[pr[n]]=nx[n]; else head=nx[n];
    if(nx[n]!=-1) pr[nx[n]]=pr[n]; else tail=pr[n];
}
static void pushf(int n){
    pr[n]=-1; nx[n]=head;
    if(head!=-1) pr[head]=n; else tail=n;
    head=n;
}
int main(void){
    size_t cap=1<<20; ib=malloc(cap); il=0; size_t r;
    while((r=fread(ib+il,1,cap-il,stdin))>0){il+=r; if(il==cap){cap*=2; ib=realloc(ib,cap);}}
    ip=0;
    long long C=rd(), Q=rd();
    K=malloc((C+1)*sizeof(long long)); V=malloc((C+1)*sizeof(long long));
    pr=malloc((C+1)*sizeof(int)); nx=malloc((C+1)*sizeof(int));
    memset(ht,-1,sizeof ht);
    int cnt=0;
    for(long long q=0;q<Q;q++){
        char c=rdop();
        if(c=='P'){
            long long k=rd(), v=rd();
            int s=findslot(k);
            if(s>=0){ int n=ht[s]; V[n]=v; unlink_(n); pushf(n); }
            else {
                int n;
                if(cnt==C){
                    n=tail; ws("EVICT "); wn(K[n]); wc('\n');
                    int ts=findslot(K[n]); hdel((unsigned)ts);
                    unlink_(n);
                } else n=cnt++;
                K[n]=k; V[n]=v;
                s=findslot(k); ht[-s-1]=n;
                pushf(n);
            }
        } else {
            long long k=rd();
            int s=findslot(k);
            if(s>=0){ int n=ht[s]; wn(V[n]); wc('\n'); unlink_(n); pushf(n); }
            else ws("NONE\n");
        }
    }
    ws("STATE");
    for(int n=head;n!=-1;n=nx[n]){wc(' ');wn(K[n]);}
    wc('\n'); fl();
    return 0;
}
```