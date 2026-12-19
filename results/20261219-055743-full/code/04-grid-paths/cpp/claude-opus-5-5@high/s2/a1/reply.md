A single BFS from `S` gives both answers.

1. Run BFS from `S`, recording each cell's distance `d` and a path count `cnt`.
2. Set `cnt[S] = 1`.
3. When BFS relaxes an edge from cell `u` to a neighbour `v`:
   - If `v` is unvisited, set `d[v] = d[u] + 1` and `cnt[v] = cnt[u]`, then push `v`.
   - If `v` is already visited with `d[v] == d[u] + 1`, add `cnt[u]` to `cnt[v]` modulo 1 000 000 007.
4. Every node at distance `k` is popped before any node at distance `k+1`. So when `u` is popped, all of its predecessors have already been popped, and `cnt[u]` is final.
5. If `E` is never reached, print `-1 0`. Otherwise print `d[E]` and `cnt[E]`.

**Complexity.** The grid has up to 10^6 cells. Each cell is pushed once and each edge is checked a constant number of times, so time and memory are O(H·W).

**Input handling.** Rows are read with `cin >> string`. This works because the grid characters `.`, `#`, `S` and `E` contain no whitespace.

```cpp
#include <bits/stdc++.h>
using namespace std;
int main(){
    int H,W;
    if(!(cin>>H>>W))return 0;
    vector<string> g(H);
    for(auto&s:g)cin>>s;
    int N=H*W;
    int s=-1,e=-1;
    for(int i=0;i<H;i++)for(int j=0;j<W;j++){
        if(g[i][j]=='S')s=i*W+j;
        if(g[i][j]=='E')e=i*W+j;
    }
    const long long MOD=1000000007LL;
    vector<int> d(N,-1);
    vector<long long> c(N,0);
    vector<int> q(N);
    int qh=0,qt=0;
    d[s]=0;c[s]=1;q[qt++]=s;
    int dr[4]={-1,1,0,0},dc[4]={0,0,-1,1};
    while(qh<qt){
        int u=q[qh++];
        int r=u/W,cc=u%W;
        for(int k=0;k<4;k++){
            int nr=r+dr[k],nc=cc+dc[k];
            if(nr<0||nr>=H||nc<0||nc>=W)continue;
            if(g[nr][nc]=='#')continue;
            int v=nr*W+nc;
            if(d[v]==-1){
                d[v]=d[u]+1;c[v]=c[u];q[qt++]=v;
            }else if(d[v]==d[u]+1){
                c[v]=(c[v]+c[u])%MOD;
            }
        }
    }
    if(d[e]==-1)printf("-1 0\n");
    else printf("%d %lld\n",d[e],c[e]%MOD);
}
```