The lexicographically smallest topological order comes from Kahn's algorithm with a min-heap: at each step, output the smallest task that currently has no unmet dependencies.

**Why this is correct.** Look at any position in the order. Every task placed there must have in-degree zero among the tasks not yet placed. Choosing the smallest such task is always safe:
- Picking it never makes a later step impossible, because removing a node only lowers other in-degrees.
- So the greedy choice minimises each position in turn, which gives the lexicographically smallest order.

**Building the graph.**
- Edges are stored in a forward-star structure (CSR arrays), so all 200 000 edges fit in flat arrays.
- Duplicate edges are harmless: each copy adds one to the in-degree and is removed once.
- A self-loop `a a` gives task `a` an in-degree that can never reach zero.

**Detecting a cycle.** If fewer than `n` tasks are output, the remaining tasks lie on a cycle (or depend on one), so the answer is `CYCLE`. This also covers self-loops.

**Implementation details.**
- Input is read with a custom fast reader.
- Output is built in one buffer and written in a single call.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static char *buf; static size_t bp=0, bl=0;
static int rd(void){
    while(bp<bl && (buf[bp]<'0'||buf[bp]>'9')) bp++;
    int x=0;
    while(bp<bl && buf[bp]>='0'&&buf[bp]<='9'){ x=x*10+(buf[bp]-'0'); bp++; }
    return x;
}

static int *heap; static int hs=0;
static void push(int v){
    int i=hs++; heap[i]=v;
    while(i>0){ int p=(i-1)/2; if(heap[p]<=heap[i]) break; int t=heap[p];heap[p]=heap[i];heap[i]=t;i=p; }
}
static int pop(void){
    int r=heap[0]; heap[0]=heap[--hs]; int i=0;
    for(;;){ int l=2*i+1, rr=l+1, s=i;
        if(l<hs&&heap[l]<heap[s]) s=l;
        if(rr<hs&&heap[rr]<heap[s]) s=rr;
        if(s==i) break; int t=heap[s];heap[s]=heap[i];heap[i]=t;i=s; }
    return r;
}

int main(void){
    size_t cap=1<<20; buf=malloc(cap);
    size_t r;
    while((r=fread(buf+bl,1,cap-bl,stdin))>0){ bl+=r; if(bl==cap){cap*=2;buf=realloc(buf,cap);} }
    int n=rd(), m=rd();
    int *ea=malloc(sizeof(int)*(m+1)), *eb=malloc(sizeof(int)*(m+1));
    int *start=calloc(n+2,sizeof(int)), *indeg=calloc(n+1,sizeof(int));
    for(int i=0;i<m;i++){ ea[i]=rd(); eb[i]=rd(); start[ea[i]+1]++; indeg[eb[i]]++; }
    for(int i=1;i<=n+1;i++) start[i]+=start[i-1];
    int *pos=malloc(sizeof(int)*(n+2)); memcpy(pos,start,sizeof(int)*(n+2));
    int *adj=malloc(sizeof(int)*(m+1));
    for(int i=0;i<m;i++) adj[pos[ea[i]]++]=eb[i];
    heap=malloc(sizeof(int)*(n+1));
    for(int i=1;i<=n;i++) if(indeg[i]==0) push(i);
    int *out=malloc(sizeof(int)*(n+1)); int cnt=0;
    while(hs>0){
        int u=pop(); out[cnt++]=u;
        for(int k=start[u];k<start[u+1];k++){ int v=adj[k]; if(--indeg[v]==0) push(v); }
    }
    if(cnt<n){ printf("CYCLE\n"); return 0; }
    char *ob=malloc((size_t)n*8+16); size_t op=0;
    for(int i=0;i<n;i++){
        if(i) ob[op++]=' ';
        char t[12]; int l=0, x=out[i];
        while(x){ t[l++]='0'+x%10; x/=10; }
        while(l) ob[op++]=t[--l];
    }
    ob[op++]='\n';
    fwrite(ob,1,op,stdout);
    return 0;
}
```