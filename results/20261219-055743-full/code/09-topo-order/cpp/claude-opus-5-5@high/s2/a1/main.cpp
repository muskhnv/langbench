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
