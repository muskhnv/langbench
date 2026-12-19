The approach is a breadth-first search (BFS) from `S` that also counts shortest paths.

1. **Distances.** Run BFS from `S`. Every move costs 1, so the first time a cell is reached gives its shortest distance from `S`.
2. **Path counts.** Keep `cnt[v]`, the number of shortest paths from `S` to `v`. Set `cnt[S] = 1`. When BFS processes a cell `u` and looks at a free neighbour `v`:
   - If `v` has not been visited yet, set `dist[v] = dist[u] + 1` and `cnt[v] = cnt[u]`, then add `v` to the queue.
   - If `v` was already reached with `dist[v] == dist[u] + 1`, then `u` is another valid predecessor, so add `cnt[u]` to `cnt[v]` modulo 1 000 000 007.
3. **Why counts are complete.** BFS takes cells off the queue in non-decreasing order of distance. So all cells at distance `d` are processed before any cell at distance `d+1`. By the time a cell is taken off the queue, every predecessor has already added to its count.
4. **Answer.** If `E` was never reached, print `-1 0`. Otherwise print `dist[E]` and `cnt[E]`.

The whole search is O(H·W) in time and memory. Rows are read with `cin >> string`, which skips whitespace and avoids problems with spaces. A trailing `\r` from Windows-style line endings is stripped from each row.

```cpp
#include <bits/stdc++.h>
using namespace std;
int main(){
    ios::sync_with_stdio(false);cin.tie(nullptr);
    int H,W;
    if(!(cin>>H>>W))return 0;
    vector<string> g(H);
    int s=-1,e=-1;
    for(int i=0;i<H;i++){
        cin>>g[i];
        while(!g[i].empty() && (g[i].back()=='\r')) g[i].pop_back();
        if((int)g[i].size()<W) g[i].resize(W,'#');
        for(int j=0;j<W;j++){
            if(g[i][j]=='S')s=i*W+j;
            else if(g[i][j]=='E')e=i*W+j;
        }
    }
    const long long MOD=1000000007LL;
    int N=H*W;
    vector<int> dist(N,-1);
    vector<long long> cnt(N,0);
    if(s<0||e<0){printf("-1 0\n");return 0;}
    vector<int> q(N);
    int qh=0,qt=0;
    dist[s]=0;cnt[s]=1;q[qt++]=s;
    int dr[4]={-1,1,0,0},dc[4]={0,0,-1,1};
    while(qh<qt){
        int u=q[qh++];
        int r=u/W,c=u%W;
        for(int k=0;k<4;k++){
            int nr=r+dr[k],nc=c+dc[k];
            if(nr<0||nr>=H||nc<0||nc>=W)continue;
            if(g[nr][nc]=='#')continue;
            int v=nr*W+nc;
            if(dist[v]==-1){
                dist[v]=dist[u]+1;
                cnt[v]=cnt[u];
                q[qt++]=v;
            } else if(dist[v]==dist[u]+1){
                cnt[v]=(cnt[v]+cnt[u])%MOD;
            }
        }
    }
    if(dist[e]==-1)printf("-1 0\n");
    else printf("%d %lld\n",dist[e],cnt[e]%MOD);
    return 0;
}
```