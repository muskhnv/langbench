#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static char *read_all(size_t *len) {
    size_t cap = 1 << 16, n = 0;
    char *buf = malloc(cap + 1);
    size_t r;
    while ((r = fread(buf + n, 1, cap - n, stdin)) > 0) {
        n += r;
        if (n == cap) {
            cap *= 2;
            buf = realloc(buf, cap + 1);
        }
    }
    buf[n] = '\0';
    *len = n;
    return buf;
}

/* Cache nodes live in a fixed pool. They form a doubly linked recency list
 * (head = most recent) and singly linked hash chains. Index -1 = none. */
typedef struct {
    int64_t key, val;
    int32_t prev, next; /* recency list */
    int32_t hnext;      /* hash chain */
} Node;

static Node *nodes;
static int32_t *buckets;
static uint64_t bucket_mask;
static int32_t head = -1, tail = -1;

static uint64_t hash_key(int64_t k) {
    uint64_t x = (uint64_t)k;
    x ^= x >> 33;
    x *= 0xff51afd7ed558ccdULL;
    x ^= x >> 33;
    x *= 0xc4ceb9fe1a85ec53ULL;
    x ^= x >> 33;
    return x & bucket_mask;
}

static int32_t find(int64_t k) {
    for (int32_t i = buckets[hash_key(k)]; i != -1; i = nodes[i].hnext)
        if (nodes[i].key == k) return i;
    return -1;
}

static void hash_remove(int32_t idx) {
    int32_t *link = &buckets[hash_key(nodes[idx].key)];
    while (*link != idx) link = &nodes[*link].hnext;
    *link = nodes[idx].hnext;
}

static void hash_insert(int32_t idx) {
    uint64_t b = hash_key(nodes[idx].key);
    nodes[idx].hnext = buckets[b];
    buckets[b] = idx;
}

static void list_unlink(int32_t i) {
    if (nodes[i].prev != -1) nodes[nodes[i].prev].next = nodes[i].next;
    else head = nodes[i].next;
    if (nodes[i].next != -1) nodes[nodes[i].next].prev = nodes[i].prev;
    else tail = nodes[i].prev;
}

static void list_push_front(int32_t i) {
    nodes[i].prev = -1;
    nodes[i].next = head;
    if (head != -1) nodes[head].prev = i;
    head = i;
    if (tail == -1) tail = i;
}

static char *cur;

static void skip_ws(void) {
    while (*cur == ' ' || *cur == '\t' || *cur == '\n' || *cur == '\r') cur++;
}

static int64_t read_int(void) {
    skip_ws();
    int neg = 0;
    if (*cur == '-') {
        neg = 1;
        cur++;
    } else if (*cur == '+') {
        cur++;
    }
    uint64_t v = 0;
    while (*cur >= '0' && *cur <= '9') v = v * 10 + (uint64_t)(*cur++ - '0');
    return neg ? (int64_t)(0 - v) : (int64_t)v;
}

int main(void) {
    size_t n;
    cur = read_all(&n);
    static char outbuf[1 << 16];
    setvbuf(stdout, outbuf, _IOFBF, sizeof outbuf);

    int64_t cap = read_int();
    int64_t q = read_int();

    nodes = malloc((size_t)(cap + 1) * sizeof *nodes);
    uint64_t nb = 1;
    while (nb < (uint64_t)cap * 2) nb <<= 1;
    bucket_mask = nb - 1;
    buckets = malloc(nb * sizeof *buckets);
    for (uint64_t i = 0; i < nb; i++) buckets[i] = -1;
    int32_t used = 0;

    for (int64_t op = 0; op < q; op++) {
        skip_ws();
        int is_put = cur[0] == 'P';
        while (*cur && *cur != ' ' && *cur != '\t') cur++;
        int64_t k = read_int();
        if (is_put) {
            int64_t v = read_int();
            int32_t i = find(k);
            if (i != -1) {
                nodes[i].val = v;
                list_unlink(i);
                list_push_front(i);
                continue;
            }
            if (used >= cap) {
                i = tail;
                printf("EVICT %lld\n", (long long)nodes[i].key);
                list_unlink(i);
                hash_remove(i);
            } else {
                i = used++;
            }
            nodes[i].key = k;
            nodes[i].val = v;
            hash_insert(i);
            list_push_front(i);
        } else {
            int32_t i = find(k);
            if (i == -1) {
                puts("NONE");
            } else {
                list_unlink(i);
                list_push_front(i);
                printf("%lld\n", (long long)nodes[i].val);
            }
        }
    }

    fputs("STATE", stdout);
    for (int32_t i = head; i != -1; i = nodes[i].next) printf(" %lld", (long long)nodes[i].key);
    putchar('\n');
    return 0;
}
