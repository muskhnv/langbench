Approach: a hash map from key to node index, plus a doubly linked list of nodes ordered from most to least recently used.

**Data structures**
- At most C nodes exist at once (C ≤ 200000). When the cache is full, the evicted node's slot is reused for the new key, so a node pool of size C is enough.
- The hash table is open addressing with linear probing, sized as a power of two at least 2·(C+1), so 2^19 = 524288 slots.
- Deletion uses backward-shift (no tombstones). This keeps probe chains short even after many evictions.
- Each key is hashed with the splitmix64 finalizer.

**Operations**
- **GET k**: look up k. If found, print its value and move its node to the head of the list. Otherwise print `NONE`.
- **PUT k v**, key present: update the value and move the node to the head.
- **PUT k v**, key absent and cache full: take the tail node, print `EVICT <key>`, remove its key from the hash, unlink it, then reuse that node for k.
- **PUT k v**, key absent and cache not full: take a fresh node from the pool.
- In both insert cases, set key and value, push the node to the head, and insert k into the hash.

**Backward-shift deletion**: after emptying slot i, scan j = i+1, i+2, … until an empty slot. For each occupied slot j, let h be its key's ideal slot. The entry at j may move into i only if i is cyclically within [h, j), i.e. `((j - h) & mask) >= ((j - i) & mask)`. If so, move it to i and set i = j. When the scan hits an empty slot, mark i empty.

**I/O**
- Input is read through a custom fast reader using `fread`.
- Values can be negative and must be parsed as signed 64-bit; the reader also handles the sign on keys.
- Output goes into a large buffer that is flushed to stdout whenever it nears full.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

static char ibuf[1<<16]; static size_t ipos=0, ilen=0;
static int gc(void){ if(ipos==ilen){ ilen=fread(ibuf,1,sizeof ibuf,stdin); ipos=0; if(!ilen) return -1;} return ibuf[ipos++]; }
static int readword(char *w){ int c=gc(); while(c==' '||c=='\n'||c=='\r'||c=='\t') c=gc(); if(c<0) return 0; int n=0; while(c>' '){ w[n++]=(char)c; c=gc(); } w[n]=0; return n; }
static long long readll(void){ int c=gc(); while(c==' '||c=='\n'||c=='\r'||c=='\t') c=gc(); int neg=0; if(c=='-'){neg=1;c=gc();} else if(c=='+') c=gc(); unsigned long long r=0; while(c>='0'&&c<='9'){ r=r*10+(c-'0'); c=gc(); } return neg?(long long)(0ULL-r):(long long)r; }

static char obuf[1<<16]; static size_t opos=0;
static void flush(void){ fwrite(obuf,1,opos,stdout); opos=0; }
static void putstr(const char*s){ while(*s){ if(opos==sizeof obuf) flush(); obuf[opos++]=*s++; } }
static void putll(long long v){ char t[32]; int n=0; unsigned long long u; if(v<0){ putstr("-"); u=0ULL-(unsigned long long)v; } else u=v; do{ t[n++]='0'+u%10; u/=10; }while(u); char s[32]; for(int i=0;i<n;i++) s[i]=t[n-1-i]; s[n]=0; putstr(s); }

static long long *K,*V; static int *prv,*nxt; static int head=-1, tail=-1;
static int *tab; static size_t mask;
static size_t hsh(long long k){ uint64_t x=(uint64_t)k; x+=0x9e3779b97f4a7c15ULL; x=(x^(x>>30))*0xbf58476d1ce4e5b9ULL; x=(x^(x>>27))*0x94d049bb133111ebULL; x^=x>>31; return (size_t)x & mask; }
static size_t findslot(long long k){ size_t i=hsh(k); while(tab[i]>=0 && K[tab[i]]!=k) i=(i+1)&mask; return i; }
static void hdel(long long k){ size_t i=findslot(k); if(tab[i]<0) return; size_t j=i; for(;;){ j=(j+1)&mask; if(tab[j]<0) break; size_t h=hsh(K[tab[j]]); if(((j-h)&mask) >= ((j-i)&mask)){ tab[i]=tab[j]; i=j; } } tab[i]=-1; }
static void unlink_(int x){ if(prv[x]>=0) nxt[prv[x]]=nxt[x]; else head=nxt[x]; if(nxt[x]>=0) prv[nxt[x]]=prv[x]; else tail=prv[x]; }
static void pushfront(int x){ prv[x]=-1; nxt[x]=head; if(head>=0) prv[head]=x; head=x; if(tail<0) tail=x; }

int main(void){
    long long C=readll(), Q=readll();
    K=malloc(sizeof(long long)*(C+1)); V=malloc(sizeof(long long)*(C+1)); prv=malloc(sizeof(int)*(C+1)); nxt=malloc(sizeof(int)*(C+1));
    size_t sz=1; while(sz < (size_t)(2*(C+1))) sz<<=1; mask=sz-1; tab=malloc(sizeof(int)*sz); memset(tab,-1,sizeof(int)*sz);
    int used=0; char w[64];
    for(long long q=0;q<Q;q++){
        if(!readword(w)) break;
        if(w[0]=='P'){
            long long k=readll(), v=readll();
            size_t s=findslot(k);
            if(tab[s]>=0){ int x=tab[s]; V[x]=v; unlink_(x); pushfront(x); }
            else {
                int x;
                if(used==C){ x=tail; putstr("EVICT "); putll(K[x]); putstr("\n"); hdel(K[x]); unlink_(x); }
                else x=used++;
                K[x]=k; V[x]=v; pushfront(x);
                s=findslot(k); tab[s]=x;
            }
        } else {
            long long k=readll(); size_t s=findslot(k);
            if(tab[s]>=0){ int x=tab[s]; putll(V[x]); putstr("\n"); unlink_(x); pushfront(x); }
            else putstr("NONE\n");
        }
    }
    putstr("STATE");
    for(int x=head;x>=0;x=nxt[x]){ putstr(" "); putll(K[x]); }
    putstr("\n"); flush();
    return 0;
}
```