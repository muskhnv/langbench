BFS from `S` gives each cell's shortest distance and, at the same time, the number of shortest paths reaching it.

- **Order:** cells come off the queue in nondecreasing distance. So by the time a cell is popped, every predecessor at distance d−1 has already added its count.
- **New neighbour:** when we pop cell `u` and look at a free neighbour `v` that has not been seen, set `dist[v] = dist[u] + 1`, set `cnt[v] = cnt[u]`, and push `v`.
- **Already-seen neighbour:** if `dist[v] == dist[u] + 1`, add `cnt[u]` to `cnt[v]` modulo 1 000 000 007.
- **Answer:** print `dist[E]` and `cnt[E]`. If `E` was never reached, print `-1 0`.

**Input and memory:** read each row with `scanf("%s")`. Row length is at most 1000, so a buffer of 1001 bytes is enough. Store the grid in a flat array of size H·W. Distances, counts and the queue each need one entry per cell, which is about 1e6 integers.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MOD 1000000007LL

int main(void){
    int H,W;
    if(scanf("%d %d",&H,&W)!=2) return 0;
    int N=H*W;
    char *g=malloc(N);
    char *buf=malloc(W+16);
    int s=-1,e=-1;
    for(int i=0;i<H;i++){
        if(scanf("%s",buf)!=1) buf[0]=0;
        int len=strlen(buf);
        for(int j=0;j<W;j++){
            char c = j<len?buf[j]:'#';
            g[i*W+j]=c;
            if(c=='S') s=i*W+j;
            else if(c=='E') e=i*W+j;
        }
    }
    int *dist=malloc(sizeof(int)*N);
    int *cnt=malloc(sizeof(int)*N);
    int *q=malloc(sizeof(int)*N);
    for(int i=0;i<N;i++){dist[i]=-1;cnt[i]=0;}
    if(s<0||e<0){printf("-1 0\n");return 0;}
    int qh=0,qt=0;
    dist[s]=0;cnt[s]=1;q[qt++]=s;
    while(qh<qt){
        int u=q[qh++];
        int r=u/W,c=u%W;
        int nb[4];int k=0;
        if(r>0) nb[k++]=u-W;
        if(r<H-1) nb[k++]=u+W;
        if(c>0) nb[k++]=u-1;
        if(c<W-1) nb[k++]=u+1;
        for(int t=0;t<k;t++){
            int v=nb[t];
            if(g[v]=='#') continue;
            if(dist[v]==-1){
                dist[v]=dist[u]+1;
                cnt[v]=cnt[u];
                q[qt++]=v;
            } else if(dist[v]==dist[u]+1){
                cnt[v]=(int)(((long long)cnt[v]+cnt[u])%MOD);
            }
        }
    }
    if(dist[e]<0) printf("-1 0\n");
    else printf("%d %d\n",dist[e],cnt[e]);
    return 0;
}
```