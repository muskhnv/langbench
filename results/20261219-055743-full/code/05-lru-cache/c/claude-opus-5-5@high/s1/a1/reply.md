Approach: a hash map from key to node, plus a doubly linked list ordered by recency.

**Data structures**
- Node pool: at most C live keys. On eviction the evicted node's slot is reused for the new key, so a pool of C+1 nodes is enough.
- List: index 0 is a sentinel. The most recently used node sits right after the head; the least recently used sits right before it (`prv[0]`).
- Hash table: open addressing with linear probing, sized as a power of two ≥ 2·C (so at least 2²⁰ slots for C = 200 000).
  - Deletion uses backward-shift, so no tombstones are needed.
  - Hash function: splitmix64.

**Operations**
- `PUT` on an existing key: update the value and move the node to the front.
- `PUT` on a new key with a full cache: print `EVICT <key>`, remove the LRU node from the hash table, reuse its node for `k`, insert `k` into the hash table, and move the node to the front.
- `PUT` on a new key with room: take a fresh node, insert it into the hash table, and link it at the front.
- `GET`: on a hit, print the value and move the node to the front; on a miss, print `NONE`.
- At the end, print `STATE` followed by the keys walked from head to tail.

**Backward-shift delete** (for the slot `i` being removed):
1. Set `j = i`, then loop with `j = (j+1) & mask`.
2. If slot `j` is empty, stop.
3. Compute the ideal slot `h` of the key in slot `j`.
4. If `h` lies cyclically in `(i, j]`, the entry stays where it is and scanning continues.
5. Otherwise, move the entry from `j` to `i`, and set `i = j`.
6. When the loop stops, mark slot `i` empty.

**I/O**
- Input: read all of stdin with fread and parse manually. Values can be negative, so the parser handles signs.
- Output: write through a large buffer. Values may be negative, so each number is formatted manually.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

static char *buf; static size_t blen, bpos;
static char *ob; static size_t opos, ocap;
static void flushout(void){fwrite(ob,1,opos,stdout);opos=0;}
static void putch(char c){if(opos>=ocap)flushout();ob[opos++]=c;}
static void putstr(const char*s){while(*s)putch(*s++);}
static void putll(long long v){
    char t[24];int n=0;unsigned long long u;
    if(v<0){putch('-');u=(unsigned long long)0-(unsigned long long)v;}else u=v;
    if(u==0)t[n++]='0';
    while(u){t[n++]='0'+u%10;u/=10;}
    while(n)putch(t[--n]);
}
static void skipws(void){while(bpos<blen&&(buf[bpos]==' '||buf[bpos]=='\n'||buf[bpos]=='\r'||buf[bpos]=='\t'))bpos++;}
static long long readll(void){
    skipws();int neg=0;if(bpos<blen&&(buf[bpos]=='-'||buf[bpos]=='+')){neg=buf[bpos]=='-';bpos++;}
    unsigned long long u=0;while(bpos<blen&&buf[bpos]>='0'&&buf[bpos]<='9'){u=u*10+(buf[bpos]-'0');bpos++;}
    return neg?(long long)(0-u):(long long)u;
}
static char readop(void){skipws();char c=buf[bpos];while(bpos<blen&&buf[bpos]>' ')bpos++;return c;}

static long long *keyv,*valv;static int *nxt,*prv;
static int *ht;static size_t mask;
static size_t hsh(long long k){uint64_t z=(uint64_t)k+0x9e3779b97f4a7c15ULL;z=(z^(z>>30))*0xbf58476d1ce4e5b9ULL;z=(z^(z>>27))*0x94d049bb133111ebULL;return (size_t)((z^(z>>31))&mask);}
static size_t findslot(long long k){size_t i=hsh(k);while(ht[i]&&keyv[ht[i]]!=k)i=(i+1)&mask;return i;}
static void hdel(size_t i){
    size_t j=i;
    for(;;){
        j=(j+1)&mask;
        if(!ht[j])break;
        size_t h=hsh(keyv[ht[j]]);
        int inrange = (i<=j)?(h>i&&h<=j):(h>i||h<=j);
        if(inrange)continue;
        ht[i]=ht[j];i=j;
    }
    ht[i]=0;
}
static void unlink_(int x){nxt[prv[x]]=nxt[x];prv[nxt[x]]=prv[x];}
static void pushfront(int x){nxt[x]=nxt[0];prv[x]=0;prv[nxt[0]]=x;nxt[0]=x;}

int main(void){
    size_t cap=1<<20;buf=malloc(cap);blen=0;size_t r;
    while((r=fread(buf+blen,1,cap-blen,stdin))>0){blen+=r;if(blen==cap){cap*=2;buf=realloc(buf,cap);}}
    ocap=1<<16;ob=malloc(ocap);
    long long C=readll(),Q=readll();
    keyv=malloc(sizeof(long long)*(C+2));valv=malloc(sizeof(long long)*(C+2));
    nxt=malloc(sizeof(int)*(C+2));prv=malloc(sizeof(int)*(C+2));
    size_t hs=1;while(hs<(size_t)(2*C+2))hs<<=1;mask=hs-1;
    ht=calloc(hs,sizeof(int));
    nxt[0]=prv[0]=0;int cnt=0;
    for(long long q=0;q<Q;q++){
        char op=readop();
        if(op=='P'){
            long long k=readll(),v=readll();
            size_t s=findslot(k);
            if(ht[s]){int x=ht[s];valv[x]=v;unlink_(x);pushfront(x);}
            else{
                int x;
                if(cnt>=C){
                    x=prv[0];putstr("EVICT ");putll(keyv[x]);putch('\n');
                    unlink_(x);hdel(findslot(keyv[x]));
                    s=findslot(k);
                }else x=++cnt;
                keyv[x]=k;valv[x]=v;ht[s]=x;pushfront(x);
            }
        }else{
            long long k=readll();
            size_t s=findslot(k);
            if(ht[s]){int x=ht[s];putll(valv[x]);putch('\n');unlink_(x);pushfront(x);}
            else putstr("NONE\n");
        }
    }
    putstr("STATE");
    for(int x=nxt[0];x;x=nxt[x]){putch(' ');putll(keyv[x]);}
    putch('\n');
    flushout();
    return 0;
}
```