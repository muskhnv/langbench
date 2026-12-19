#include <bits/stdc++.h>
using namespace std;

static char buf[1<<25];
int bp=0,bl=0;
inline int gc(){
    if(bp==bl){bl=fread(buf,1,sizeof(buf),stdin);bp=0;if(bl<=0)return -1;}
    return buf[bp++];
}
inline int readInt(){
    int c=gc();
    while(c!='-'&&(c<'0'||c>'9')){if(c==-1)return 0;c=gc();}
    int s=1;if(c=='-'){s=-1;c=gc();}
    int x=0;
    while(c>='0'&&c<='9'){x=x*10+(c-'0');c=gc();}
    return x*s;
}

int main(){
    int n=readInt(), m=readInt();
    vector<int> ea(m), eb(m), deg(n+1,0), head(n+2,0);
    for(int i=0;i<m;i++){
        ea[i]=readInt(); eb[i]=readInt();
        head[ea[i]]++;
        deg[eb[i]]++;
    }
    // CSR
    vector<int> start(n+2,0);
    for(int i=1;i<=n;i++) start[i+1]=start[i]+head[i];
    vector<int> pos(start.begin(), start.end());
    vector<int> adj(m);
    for(int i=0;i<m;i++) adj[pos[ea[i]]++]=eb[i];
    priority_queue<int, vector<int>, greater<int>> pq;
    for(int i=1;i<=n;i++) if(deg[i]==0) pq.push(i);
    vector<int> order;
    order.reserve(n);
    while(!pq.empty()){
        int u=pq.top();pq.pop();
        order.push_back(u);
        for(int k=start[u];k<start[u+1];k++){
            int v=adj[k];
            if(--deg[v]==0) pq.push(v);
        }
    }
    if((int)order.size()<n){
        printf("CYCLE\n");
        return 0;
    }
    string out;
    out.reserve(n*7);
    for(int i=0;i<n;i++){
        if(i) out.push_back(' ');
        out += to_string(order[i]);
    }
    out.push_back('\n');
    fwrite(out.data(),1,out.size(),stdout);
    return 0;
}
