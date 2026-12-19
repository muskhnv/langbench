This uses a hash table with chaining plus a doubly linked list, so each operation runs in expected O(1). Nodes live in fixed arrays sized by `C`, and an evicted node's slot is reused for the new key.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

static long long *keyArr;
static long long *valArr;
static int *prv, *nxt, *hnext;
static int *bucket;
static uint64_t mask;
static int head = 0, tail = 0;
static int size = 0, cap = 0;

static uint64_t hashk(long long k) {
    uint64_t x = (uint64_t)k;
    x += 0x9E3779B97F4A7C15ULL;
    x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ULL;
    x = (x ^ (x >> 27)) * 0x94D049BB133111EBULL;
    x = x ^ (x >> 31);
    return x;
}

static int findNode(long long k) {
    int i = bucket[hashk(k) & mask];
    while (i && keyArr[i] != k) i = hnext[i];
    return i;
}

static void hashInsert(int i) {
    uint64_t h = hashk(keyArr[i]) & mask;
    hnext[i] = bucket[h];
    bucket[h] = i;
}

static void hashRemove(int i) {
    uint64_t h = hashk(keyArr[i]) & mask;
    if (bucket[h] == i) {
        bucket[h] = hnext[i];
    } else {
        int j = bucket[h];
        while (j && hnext[j] != i) j = hnext[j];
        if (j) hnext[j] = hnext[i];
    }
    hnext[i] = 0;
}

static void listRemove(int i) {
    if (prv[i]) nxt[prv[i]] = nxt[i]; else head = nxt[i];
    if (nxt[i]) prv[nxt[i]] = prv[i]; else tail = prv[i];
    prv[i] = nxt[i] = 0;
}

static void pushFront(int i) {
    prv[i] = 0;
    nxt[i] = head;
    if (head) prv[head] = i;
    head = i;
    if (!tail) tail = i;
}

static void touch(int i) {
    if (head == i) return;
    listRemove(i);
    pushFront(i);
}

int main(void) {
    long long C, Q;
    if (scanf("%lld %lld", &C, &Q) != 2) return 0;
    cap = (int)C;
    keyArr = malloc(sizeof(long long) * (cap + 2));
    valArr = malloc(sizeof(long long) * (cap + 2));
    prv = calloc(cap + 2, sizeof(int));
    nxt = calloc(cap + 2, sizeof(int));
    hnext = calloc(cap + 2, sizeof(int));
    uint64_t bsz = 1;
    while (bsz < (uint64_t)cap * 2 + 2) bsz <<= 1;
    mask = bsz - 1;
    bucket = calloc(bsz, sizeof(int));

    char op[16];
    for (long long q = 0; q < Q; q++) {
        if (scanf("%15s", op) != 1) break;
        if (op[0] == 'P') {
            long long k, v;
            scanf("%lld %lld", &k, &v);
            int i = findNode(k);
            if (i) {
                valArr[i] = v;
                touch(i);
            } else {
                if (size == cap) {
                    int t = tail;
                    printf("EVICT %lld\n", keyArr[t]);
                    hashRemove(t);
                    listRemove(t);
                    i = t;
                } else {
                    size++;
                    i = size;
                }
                keyArr[i] = k;
                valArr[i] = v;
                hashInsert(i);
                pushFront(i);
            }
        } else {
            long long k;
            scanf("%lld", &k);
            int i = findNode(k);
            if (!i) {
                printf("NONE\n");
            } else {
                printf("%lld\n", valArr[i]);
                touch(i);
            }
        }
    }
    printf("STATE");
    for (int i = head; i; i = nxt[i]) {
        printf(" %lld", keyArr[i]);
    }
    printf("\n");
    return 0;
}
```