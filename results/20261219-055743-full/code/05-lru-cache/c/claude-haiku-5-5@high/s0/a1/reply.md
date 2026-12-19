This uses a hash table with separate chaining plus a doubly linked list ordered from most to least recently used. Each operation runs in expected O(1) time. When the cache is full, the evicted tail node's slot is reused for the new key.

```c
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>

static int *node_prev, *node_next, *node_hnext;
static long long *node_key, *node_val;
static int *buckets;
static uint64_t bmask;
static int head = -1, tail = -1;
static int size = 0;
static int cap;

static uint64_t mix(uint64_t x) {
    x += 0x9E3779B97F4A7C15ULL;
    x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ULL;
    x = (x ^ (x >> 27)) * 0x94D049BB133111EBULL;
    x = x ^ (x >> 31);
    return x;
}

static uint64_t bidx(long long k) {
    return mix((uint64_t)k) & bmask;
}

static int hfind(long long k) {
    int p = buckets[bidx(k)];
    while (p != -1) {
        if (node_key[p] == k) return p;
        p = node_hnext[p];
    }
    return -1;
}

static void hinsert(int i) {
    uint64_t b = bidx(node_key[i]);
    node_hnext[i] = buckets[b];
    buckets[b] = i;
}

static void hremove(int i) {
    uint64_t b = bidx(node_key[i]);
    if (buckets[b] == i) {
        buckets[b] = node_hnext[i];
        return;
    }
    int p = buckets[b];
    while (p != -1) {
        if (node_hnext[p] == i) {
            node_hnext[p] = node_hnext[i];
            return;
        }
        p = node_hnext[p];
    }
}

static void unlink_node(int i) {
    if (node_prev[i] != -1) node_next[node_prev[i]] = node_next[i];
    else head = node_next[i];
    if (node_next[i] != -1) node_prev[node_next[i]] = node_prev[i];
    else tail = node_prev[i];
}

static void push_front(int i) {
    node_prev[i] = -1;
    node_next[i] = head;
    if (head != -1) node_prev[head] = i;
    head = i;
    if (tail == -1) tail = i;
}

int main(void) {
    long long C, Q;
    if (scanf("%lld %lld", &C, &Q) != 2) return 0;
    cap = (int)C;

    node_prev = malloc(sizeof(int) * (size_t)cap);
    node_next = malloc(sizeof(int) * (size_t)cap);
    node_hnext = malloc(sizeof(int) * (size_t)cap);
    node_key = malloc(sizeof(long long) * (size_t)cap);
    node_val = malloc(sizeof(long long) * (size_t)cap);

    uint64_t bs = 1;
    while (bs < (uint64_t)cap * 2) bs <<= 1;
    bmask = bs - 1;
    buckets = malloc(sizeof(int) * (size_t)bs);
    for (uint64_t i = 0; i < bs; i++) buckets[i] = -1;

    for (long long qi = 0; qi < Q; qi++) {
        char op[16];
        if (scanf("%15s", op) != 1) break;
        if (op[0] == 'P') {
            long long k, v;
            scanf("%lld %lld", &k, &v);
            int f = hfind(k);
            if (f != -1) {
                node_val[f] = v;
                unlink_node(f);
                push_front(f);
            } else {
                int idx;
                if (size == cap) {
                    int t = tail;
                    printf("EVICT %lld\n", node_key[t]);
                    hremove(t);
                    unlink_node(t);
                    idx = t;
                } else {
                    idx = size++;
                }
                node_key[idx] = k;
                node_val[idx] = v;
                hinsert(idx);
                push_front(idx);
            }
        } else {
            long long k;
            scanf("%lld", &k);
            int f = hfind(k);
            if (f != -1) {
                printf("%lld\n", node_val[f]);
                unlink_node(f);
                push_front(f);
            } else {
                printf("NONE\n");
            }
        }
    }

    printf("STATE");
    for (int p = head; p != -1; p = node_next[p]) {
        printf(" %lld", node_key[p]);
    }
    printf("\n");
    return 0;
}
```