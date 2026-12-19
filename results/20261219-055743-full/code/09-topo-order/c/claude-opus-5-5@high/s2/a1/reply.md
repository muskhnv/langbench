Use Kahn's algorithm with a min-heap of available tasks, so the smallest task with no remaining prerequisites is always placed next.

1. Store the graph in CSR form (edge lists packed into one array with per-node offsets) and count each task's in-degree.
2. Push every task with in-degree 0 onto the min-heap.
3. Repeatedly pop the smallest task, append it to the order, and decrement the in-degree of each successor. Push any successor whose in-degree reaches 0.
4. If fewer than `n` tasks were output, some tasks were never freed, so print `CYCLE`.

Repeated edges are harmless: each copy adds to the in-degree once and is subtracted once. A self-loop `a a` gives `a` an in-degree that never reaches 0, so it correctly produces `CYCLE`.

Input is read with a fast buffered reader, and the whole output line is built in one buffer before printing.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static char *buf; static size_t blen, bpos;
static int readInt(void){
    while(bpos<blen && (buf[bpos]<'0'||buf[bpos]>'9')) bpos++;
    int x=0;
    while(bpos<blen && buf[bpos]>='0'&&buf[bpos]<='9'){x=x*10+(buf[bpos]-'0');bpos++;}
    return x;
}
static int *heap; static int hs=0;
static void push(int v){
    int i=hs++; heap[i]=v;
    while(i>0){int p=(i-1)/2; if(heap[p]>heap[i]){int t=heap[p];heap[p]=heap[i];heap[i]=t;i=p;} else break;}
}
static int pop(void){
    int r=heap[0]; heap[0]=heap[--hs];
    int i=0;
    for(;;){int l=2*i+1,rr=l+1,s=i;
        if(l<hs&&heap[l]<heap[s])s=l;
        if(rr<hs&&heap[rr]<heap[s])s=rr;
        if(s==i)break;
        int t=heap[s];heap[s]=heap[i];heap[i]=t;i=s;}
    return r;
}
int main(void){
    size_t cap=1<<20; buf=malloc(cap); blen=0;
    size_t r;
    while((r=fread(buf+blen,1,cap-blen,stdin))>0){blen+=r; if(blen==cap){cap*=2;buf=realloc(buf,cap);}}
    int n=readInt(), m=readInt();
    int *A=malloc(sizeof(int)*(m+1)),*B=malloc(sizeof(int)*(m+1));
    int *start=calloc(n+2,sizeof(int)),*indeg=calloc(n+1,sizeof(int));
    for(int i=0;i<m;i++){A[i]=readInt();B[i]=readInt();start[A[i]]++;indeg[B[i]]++;}
    int s=0; for(int v=1;v<=n+1;v++){int t=start[v];start[v]=s;s+=t;}
    // start[v] = beginning offset for v; use pos array
    int *pos=malloc(sizeof(int)*(n+2)); memcpy(pos,start,sizeof(int)*(n+2));
    int *adj=malloc(sizeof(int)*(m+1));
    for(int i=0;i<m;i++) adj[pos[A[i]]++]=B[i];
    heap=malloc(sizeof(int)*(n+1));
    for(int v=1;v<=n;v++) if(!indeg[v]) push(v);
    int *ord=malloc(sizeof(int)*(n+1)); int k=0;
    while(hs){int v=pop(); ord[k++]=v;
        for(int e=start[v];e<start[v+1];e++){int w=adj[e]; if(--indeg[w]==0) push(w);}
    }
    if(k<n){printf("CYCLE\n");return 0;}
    char *out=malloc((size_t)n*8+16); size_t o=0;
    for(int i=0;i<n;i++){
        if(i) out[o++]=' ';
        char tmp[12]; int l=0; int x=ord[i];
        while(x){tmp[l++]='0'+x%10;x/=10;}
        while(l) out[o++]=tmp[--l];
    }
    out[o++]='\n';
    fwrite(out,1,o,stdout);
    return 0;
}
```