Use Kahn's algorithm with a min-heap so that the smallest available task is always placed next.

1. Read the edges and build adjacency lists and in-degrees. Duplicate edges are fine: each copy adds one to the in-degree and is removed once.
2. A self-loop `a a` gives task `a` an in-degree that never reaches 0. That task is never output, so it is reported as a cycle with no special handling.
3. Push every task with in-degree 0 into a min-heap.
4. Repeatedly pop the smallest task, append it to the order, and decrement the in-degree of each successor. Push any successor whose in-degree drops to 0.
5. If fewer than `n` tasks were output, print `CYCLE`. Otherwise print the order.

Choosing the smallest available task at each step gives the lexicographically smallest order. Any valid order must place an available task first. Picking the smallest one never blocks a later choice, because the set of available tasks only grows as more tasks are placed.

Complexity is O((n + m) log n), with fast input.

```cpp
#include <bits/stdc++.h>
using namespace std;
static char buf[1<<25];
int main(){
    size_t len=fread(buf,1,sizeof(buf)-1,stdin);buf[len]=0;
    char*p=buf;
    auto rd=[&]()->int{while(*p&&(*p<'0'||*p>'9'))p++;int x=0;while(*p>='0'&&*p<='9'){x=x*10+(*p-'0');p++;}return x;};
    int n=rd(),m=rd();
    vector<int> ea(m),eb(m),deg(n+1,0),start(n+2,0);
    for(int i=0;i<m;i++){ea[i]=rd();eb[i]=rd();deg[eb[i]]++;start[ea[i]]++;}
    // CSR
    vector<int> off(n+2,0);
    for(int i=1;i<=n;i++)off[i+1]=off[i]+start[i];
    vector<int> adj(m),pos(off.begin(),off.end());
    for(int i=0;i<m;i++)adj[pos[ea[i]]++]=eb[i];
    priority_queue<int,vector<int>,greater<int>> pq;
    for(int i=1;i<=n;i++)if(deg[i]==0)pq.push(i);
    vector<int> order;order.reserve(n);
    while(!pq.empty()){
        int u=pq.top();pq.pop();order.push_back(u);
        for(int k=off[u];k<off[u+1];k++){int v=adj[k];if(--deg[v]==0)pq.push(v);}
    }
    if((int)order.size()<n){puts("CYCLE");return 0;}
    string out;out.reserve(n*8);
    for(int i=0;i<n;i++){if(i)out+=' ';out+=to_string(order[i]);}
    out+='\n';
    fwrite(out.data(),1,out.size(),stdout);
}
```