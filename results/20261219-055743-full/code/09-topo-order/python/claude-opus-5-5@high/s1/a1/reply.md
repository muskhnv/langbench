Use Kahn's algorithm with a min-heap: at each step, output the smallest task whose dependencies are all done. Picking the smallest available task at every position gives the lexicographically smallest order.

Details:
- Duplicate edges are fine. Each copy adds one to the in-degree and is removed once when its source task is output.
- A self-loop `a a` gives task `a` an in-degree that can never reach zero. Fewer than `n` tasks get output, so the answer is `CYCLE`, which is correct.

```python
import sys, heapq
def main():
    data=sys.stdin.buffer.read().split()
    n=int(data[0]); m=int(data[1])
    adj=[[] for _ in range(n+1)]
    indeg=[0]*(n+1)
    idx=2
    for _ in range(m):
        a=int(data[idx]); b=int(data[idx+1]); idx+=2
        adj[a].append(b)
        indeg[b]+=1
    h=[i for i in range(1,n+1) if indeg[i]==0]
    heapq.heapify(h)
    res=[]
    pop=heapq.heappop; push=heapq.heappush
    while h:
        u=pop(h)
        res.append(u)
        for v in adj[u]:
            indeg[v]-=1
            if indeg[v]==0:
                push(h,v)
    if len(res)<n:
        sys.stdout.write("CYCLE\n")
    else:
        sys.stdout.write(" ".join(map(str,res))+"\n")
main()
```