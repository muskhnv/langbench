Approach: read all input into memory, take `K` from the first line, then hash each lowercased word and sort the distinct words.

1. **Read input.** Read all of stdin into one buffer with `fread`. Parse `K` from the first line. The text starts right after the first newline; if there is no newline, the text is empty.
2. **Tokenize.** Scan the text for maximal runs of ASCII letters. Lowercase each run in place inside the buffer. A word is stored as an offset and a length into the buffer, so nothing is copied.
3. **Count.** Use an open-addressing hash table with FNV-1a hashing and linear probing. Its size is a power of two at least twice the maximum possible number of words. Each distinct word gets an entry holding its offset, length and count.
4. **Sort.** `qsort` the entries by count descending, then by word ascending in byte order. The word comparison uses `memcmp` on the common prefix; if that is equal, the shorter word comes first.
5. **Output.** Print the first `min(K, distinct)` entries as `word count`.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { size_t off; size_t len; long cnt; } Ent;

static char *buf;

static int cmp(const void *a, const void *b) {
    const Ent *x = a, *y = b;
    if (x->cnt != y->cnt) return x->cnt > y->cnt ? -1 : 1;
    size_t m = x->len < y->len ? x->len : y->len;
    int c = memcmp(buf + x->off, buf + y->off, m);
    if (c) return c;
    if (x->len != y->len) return x->len < y->len ? -1 : 1;
    return 0;
}

static int isal(unsigned char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z'); }

int main(void) {
    size_t cap = 1 << 20, n = 0;
    buf = malloc(cap);
    for (;;) {
        if (n == cap) { cap *= 2; buf = realloc(buf, cap); }
        size_t r = fread(buf + n, 1, cap - n, stdin);
        if (r == 0) break;
        n += r;
    }
    size_t i = 0;
    long K = 0;
    while (i < n && buf[i] != '\n') {
        if (buf[i] >= '0' && buf[i] <= '9') K = K * 10 + (buf[i] - '0');
        i++;
    }
    if (i < n) i++; else i = n;

    size_t maxw = (n - i) / 2 + 2;
    size_t hs = 1;
    while (hs < maxw * 2) hs <<= 1;
    int *ht = malloc(hs * sizeof(int));
    memset(ht, -1, hs * sizeof(int));
    Ent *ents = malloc(maxw * sizeof(Ent));
    size_t ne = 0;

    while (i < n) {
        if (!isal((unsigned char)buf[i])) { i++; continue; }
        size_t s = i;
        unsigned long long h = 1469598103934665603ULL;
        while (i < n && isal((unsigned char)buf[i])) {
            char c = buf[i];
            if (c >= 'A' && c <= 'Z') c = c - 'A' + 'a';
            buf[i] = c;
            h ^= (unsigned char)c;
            h *= 1099511628211ULL;
            i++;
        }
        size_t len = i - s;
        size_t p = (size_t)(h ^ (h >> 29)) & (hs - 1);
        for (;;) {
            int e = ht[p];
            if (e < 0) {
                ents[ne].off = s; ents[ne].len = len; ents[ne].cnt = 1;
                ht[p] = (int)ne++;
                break;
            }
            if (ents[e].len == len && memcmp(buf + ents[e].off, buf + s, len) == 0) {
                ents[e].cnt++;
                break;
            }
            p = (p + 1) & (hs - 1);
        }
    }

    qsort(ents, ne, sizeof(Ent), cmp);
    size_t lim = ne < (size_t)K ? ne : (size_t)K;
    for (size_t j = 0; j < lim; j++) {
        fwrite(buf + ents[j].off, 1, ents[j].len, stdout);
        printf(" %ld\n", ents[j].cnt);
    }
    return 0;
}
```