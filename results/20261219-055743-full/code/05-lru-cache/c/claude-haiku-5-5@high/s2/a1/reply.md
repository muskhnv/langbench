This uses a hash table with chaining for key lookup, plus a doubly linked list for recency order. Nodes come from a fixed pool of size `C`, so each operation is O(1) on average.

```c
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>

#define HBITS 19
#define HSIZE (1 << HBITS)
#define HMASK (HSIZE - 1)

static int64_t *nk, *nv;
static int *prv, *nxt, *hnx;
static int bucket[HSIZE];
static int head = -1, tail = -1, cnt = 0, C;

static uint32_t hashk(int64_t k) {
    uint64_t x = (uint64_t)k;
    x += 0x9E3779B97F4A7C15ULL;
    x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ULL;
    x = (x ^ (x >> 27)) * 0x94D049BB133111EBULL;
    x = x ^ (x >> 31);
    return (uint32_t)(x & HMASK);
}

static int findnode(int64_t k) {
    int i = bucket[hashk(k)];
    while (i >= 0) {
        if (nk[i] == k) return i;
        i = hnx[i];
    }
    return -1;
}

static void hash_insert(int i) {
    uint32_t b = hashk(nk[i]);
    hnx[i] = bucket[b];
    bucket[b] = i;
}

static void hash_remove(int i) {
    uint32_t b = hashk(nk[i]);
    int p = bucket[b];
    if (p == i) {
        bucket[b] = hnx[i];
        return;
    }
    while (p >= 0) {
        if (hnx[p] == i) {
            hnx[p] = hnx[i];
            return;
        }
        p = hnx[p];
    }
}

static void unlink_node(int i) {
    if (prv[i] >= 0) nxt[prv[i]] = nxt[i];
    else head = nxt[i];
    if (nxt[i] >= 0) prv[nxt[i]] = prv[i];
    else tail = prv[i];
}

static void push_front(int i) {
    prv[i] = -1;
    nxt[i] = head;
    if (head >= 0) prv[head] = i;
    head = i;
    if (tail < 0) tail = i;
}

int main(void) {
    long long cl, ql;
    if (scanf("%lld %lld", &cl, &ql) != 2) return 0;
    C = (int)cl;
    long long Q = ql;

    nk = malloc(sizeof(int64_t) * (C + 1));
    nv = malloc(sizeof(int64_t) * (C + 1));
    prv = malloc(sizeof(int) * (C + 1));
    nxt = malloc(sizeof(int) * (C + 1));
    hnx = malloc(sizeof(int) * (C + 1));
    for (int i = 0; i < HSIZE; i++) bucket[i] = -1;

    setvbuf(stdout, NULL, _IOFBF, 1 << 20);

    char op[16];
    for (long long q = 0; q < Q; q++) {
        if (scanf("%15s", op) != 1) break;
        if (op[0] == 'P') {
            long long k, v;
            scanf("%lld %lld", &k, &v);
            int i = findnode(k);
            if (i >= 0) {
                nv[i] = v;
                unlink_node(i);
                push_front(i);
            } else {
                if (cnt == C) {
                    int t = tail;
                    printf("EVICT %lld\n", (long long)nk[t]);
                    hash_remove(t);
                    unlink_node(t);
                    i = t;
                } else {
                    i = cnt++;
                }
                nk[i] = k;
                nv[i] = v;
                hash_insert(i);
                push_front(i);
            }
        } else {
            long long k;
            scanf("%lld", &k);
            int i = findnode(k);
            if (i >= 0) {
                printf("%lld\n", (long long)nv[i]);
                unlink_node(i);
                push_front(i);
            } else {
                printf("NONE\n");
            }
        }
    }

    printf("STATE");
    for (int i = head; i >= 0; i = nxt[i]) {
        printf(" %lld", (long long)nk[i]);
    }
    printf("\n");
    fflush(stdout);
    return 0;
}
```