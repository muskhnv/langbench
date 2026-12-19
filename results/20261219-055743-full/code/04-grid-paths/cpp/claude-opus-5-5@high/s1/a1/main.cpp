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
