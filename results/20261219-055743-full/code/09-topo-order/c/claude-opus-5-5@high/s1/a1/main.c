#include <stdio.h>
#include <stdlib.h>

static char buf[1<<16];
static int bp=0,bl=0;
static int gc(void){if(bp==bl){bl=fread(buf,1,sizeof buf,stdin);bp=0;if(bl<=0)return -1;}return buf[bp++];}
static int rd(void){int c=gc();while(c!=-1&&(c<'0'||c>'9'))c=gc();int x=0;while(c>='0'&&c<='9'){x=x*10+c-'0';c=gc();}return x;}

static int heap[200005];static int hs=0;
static void push(int v){int i=hs++;heap[i]=v;while(i>0){int p=(i-1)/2;if(heap[p]>heap[i]){int t=heap[p];heap[p]=heap[i];heap[i]=t;i=p;}else break;}}
static int pop(void){int r=heap[0];heap[0]=heap[--hs];int i=0;for(;;){int l=2*i+1,rr=l+1,s=i;if(l<hs&&heap[l]<heap[s])s=l;if(rr<hs&&heap[rr]<heap[s])s=rr;if(s==i)break;int t=heap[s];heap[s]=heap[i];heap[i]=t;i=s;}return r;}

int main(void){
    int n=rd(),m=rd();
    int *A=malloc(sizeof(int)*(m+1)),*B=malloc(sizeof(int)*(m+1));
    int *off=calloc(n+2,sizeof(int)),*indeg=calloc(n+1,sizeof(int)),*adj=malloc(sizeof(int)*(m+1));
    for(int i=0;i<m;i++){A[i]=rd();B[i]=rd();off[A[i]+1]++;indeg[B[i]]++;}
    for(int i=1;i<=n+1;i++)off[i]+=off[i-1];
    int *pos=malloc(sizeof(int)*(n+2));
    for(int i=0;i<=n+1;i++)pos[i]=off[i];
    for(int i=0;i<m;i++)adj[pos[A[i]]++]=B[i];
    for(int i=1;i<=n;i++)if(!indeg[i])push(i);
    int *out=malloc(sizeof(int)*(n+1));int cnt=0;
    while(hs){int u=pop();out[cnt++]=u;for(int k=off[u];k<off[u+1];k++){int v=adj[k];if(--indeg[v]==0)push(v);}}
    if(cnt<n){printf("CYCLE\n");return 0;}
    char *ob=malloc((size_t)n*8+16);size_t p=0;
    for(int i=0;i<n;i++){if(i)ob[p++]=' ';char t[12];int l=0,x=out[i];while(x){t[l++]='0'+x%10;x/=10;}while(l)ob[p++]=t[--l];}
    ob[p++]='\n';fwrite(ob,1,p,stdout);
    return 0;
}
