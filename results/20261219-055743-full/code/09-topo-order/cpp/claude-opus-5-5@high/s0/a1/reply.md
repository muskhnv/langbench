The lexicographically smallest valid order comes from Kahn's algorithm with a min-heap:

1. Count the in-degree of every task. A repeated constraint simply adds to the in-degree again; this is still consistent, because the same edge is also listed again in the adjacency list.
2. Push every task with in-degree 0 into a min-heap.
3. Repeatedly pop the smallest available task, append it to the order, and decrement the in-degree of each task that depends on it. Any task whose in-degree reaches 0 is pushed into the heap.

Taking the smallest available task at each step is optimal. That task is placeable now, and choosing it never prevents a later valid completion.

If fewer than `n` tasks get output, the constraints contain a cycle, so the program prints `CYCLE`. A self-loop `a = a` is covered by this: task `a` keeps in-degree at least 1, never becomes available, and the order ends up short.

The running time is O((n + m) log n), and the program uses fast input reading.

```cpp
#include <bits/stdc++.h>
using namespace std;

static char buf[1<<25];
int bufpos=0,buflen=0;
inline int gc(){
    if(bufpos==buflen){buflen=fread(buf,1,sizeof(buf),stdin);bufpos=0;if(buflen<=0)return -1;}
    return buf[bufpos++];
}
inline bool readInt(int &x){
    int c=gc();
    while(c!=-1 && (c<'0'||c>'9')) c=gc();
    if(c==-1) return false;
    x=0;
    while(c>='0'&&c<='9'){x=x*10+(c-'0');c=gc();}
    return true;
}

int main(){
    int n,m;
    if(!readInt(n)) return 0;
    readInt(m);
    vector<int> ea(m), eb(m), indeg(n+1,0), start(n+2,0);
    for(int i=0;i<m;i++){
        readInt(ea[i]); readInt(eb[i]);
        start[ea[i]+1]++;
        indeg[eb[i]]++;
    }
    for(int i=1;i<=n+1;i++) start[i]+=start[i-1];
    vector<int> adj(m);
    vector<int> pos(start.begin(), start.end());
    for(int i=0;i<m;i++) adj[pos[ea[i]]++]=eb[i];
    priority_queue<int, vector<int>, greater<int>> pq;
    for(int i=1;i<=n;i++) if(indeg[i]==0) pq.push(i);
    vector<int> order;
    order.reserve(n);
    while(!pq.empty()){
        int u=pq.top(); pq.pop();
        order.push_back(u);
        for(int k=start[u];k<start[u+1];k++){
            int v=adj[k];
            if(--indeg[v]==0) pq.push(v);
        }
    }
    if((int)order.size()<n){
        printf("CYCLE\n");
        return 0;
    }
    string out;
    out.reserve(n*8);
    for(int i=0;i<n;i++){
        if(i) out.push_back(' ');
        out += to_string(order[i]);
    }
    out.push_back('\n');
    fwrite(out.data(),1,out.size(),stdout);
    return 0;
}
```