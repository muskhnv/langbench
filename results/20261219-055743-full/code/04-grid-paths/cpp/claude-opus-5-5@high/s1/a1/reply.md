Run a BFS from `S`, keeping for every cell its shortest distance and the number of shortest paths that reach it (mod 1 000 000 007).

- Set `dist[S] = 0` and `cnt[S] = 1`. Every other cell starts unvisited.
- When a cell `u` is popped, look at each free neighbour `v` inside the grid:
  - If `v` is unvisited, set `dist[v] = dist[u] + 1`, `cnt[v] = cnt[u]`, and push `v`.
  - If `dist[v] == dist[u] + 1`, add `cnt[u]` to `cnt[v]`.
- BFS pops cells in nondecreasing order of distance. So every cell at distance `d` is popped before any cell at distance `d+1`.
- Because of that ordering, `cnt[u]` is final by the time `u` is popped, and its full count is passed on to the next layer.

If `E` is never reached, print `-1 0`. Otherwise print `dist[E]` and `cnt[E]`.

The grid has at most 10^6 cells, so the queue is a flat array. Lines are read with `>>` into strings, which works because grid rows contain no spaces.

```cpp
#include <bits/stdc++.h>
using namespace std;
int main(){
    int H,W;
    if(!(cin>>H>>W))return 0;
    vector<string> g(H);
    for(auto&s:g)cin>>s;
    int N=H*W;
    vector<int> d(N,-1);
    vector<long long> c(N,0);
    int s=-1,e=-1;
    for(int i=0;i<H;i++)for(int j=0;j<W;j++){
        if(g[i][j]=='S')s=i*W+j;
        if(g[i][j]=='E')e=i*W+j;
    }
    const long long M=1000000007;
    vector<int> q(N);
    int qh=0,qt=0;
    d[s]=0;c[s]=1;q[qt++]=s;
    int dx[4]={1,-1,0,0},dy[4]={0,0,1,-1};
    while(qh<qt){
        int u=q[qh++];
        int r=u/W,col=u%W;
        for(int k=0;k<4;k++){
            int nr=r+dx[k],nc=col+dy[k];
            if(nr<0||nr>=H||nc<0||nc>=W)continue;
            if(g[nr][nc]=='#')continue;
            int v=nr*W+nc;
            if(d[v]==-1){
                d[v]=d[u]+1;c[v]=c[u];q[qt++]=v;
            }else if(d[v]==d[u]+1){
                c[v]=(c[v]+c[u])%M;
            }
        }
    }
    if(d[e]==-1)printf("-1 0\n");
    else printf("%d %lld\n",d[e],c[e]%M);
}
```