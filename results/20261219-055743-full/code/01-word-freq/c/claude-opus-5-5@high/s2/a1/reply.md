The program reads all of standard input into one buffer, counts words with a hash table, sorts the distinct words and prints the first `K`.

1. **Parsing `K`.** `K` is read from the first line. Everything after the first newline is the text. If there is no newline, the text is empty.
2. **Lowercasing in place.** Each letter run is lowercased directly in the buffer. A word is then just an offset and a length, so words are never copied.
3. **Counting.** Counts are kept in an open-addressing hash table keyed by those offset/length pairs, using FNV-1a hashing with linear probing.
4. **Table growth.** The table starts at 2^16 slots and doubles whenever it becomes half full. A 4 MB text can contain about 2 million distinct words, and the table only grows as large as needed.
5. **Sorting and output.** The occupied entries are collected and sorted with `qsort`. The order is count descending, then word ascending in byte order. When one word is a prefix of another, the shorter word comes first. The first `min(K, distinct words)` entries are printed.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

typedef struct { int start; int len; int count; } Ent;

static char *buf;
static Ent *tab;
static size_t tsize, used;

static uint64_t hsh(const char *s, int len) {
    uint64_t h = 1469598103934665603ULL;
    for (int i = 0; i < len; i++) { h ^= (unsigned char)s[i]; h *= 1099511628211ULL; }
    return h;
}

static void insert_raw(Ent *t, size_t sz, Ent e) {
    size_t m = sz - 1;
    size_t i = hsh(buf + e.start, e.len) & m;
    while (t[i].len) i = (i + 1) & m;
    t[i] = e;
}

static void grow(void) {
    size_t ns = tsize * 2;
    Ent *nt = calloc(ns, sizeof(Ent));
    for (size_t i = 0; i < tsize; i++) if (tab[i].len) insert_raw(nt, ns, tab[i]);
    free(tab); tab = nt; tsize = ns;
}

static void add(int start, int len) {
    size_t m = tsize - 1;
    size_t i = hsh(buf + start, len) & m;
    while (tab[i].len) {
        if (tab[i].len == len && memcmp(buf + tab[i].start, buf + start, len) == 0) {
            tab[i].count++; return;
        }
        i = (i + 1) & m;
    }
    tab[i].start = start; tab[i].len = len; tab[i].count = 1;
    used++;
    if (used * 2 > tsize) grow();
}

static int cmp(const void *a, const void *b) {
    const Ent *x = a, *y = b;
    if (x->count != y->count) return x->count > y->count ? -1 : 1;
    int ml = x->len < y->len ? x->len : y->len;
    int c = memcmp(buf + x->start, buf + y->start, ml);
    if (c) return c;
    return (x->len > y->len) - (x->len < y->len);
}

int main(void) {
    size_t cap = 1 << 20, n = 0;
    buf = malloc(cap + 1);
    size_t r;
    while ((r = fread(buf + n, 1, cap - n, stdin)) > 0) {
        n += r;
        if (n == cap) { cap *= 2; buf = realloc(buf, cap + 1); }
    }
    buf[n] = 0;
    size_t p = 0;
    while (p < n && buf[p] != '\n') p++;
    long K = strtol(buf, NULL, 10);
    if (K < 0) K = 0;
    if (p < n) p++;
    tsize = 1 << 16;
    tab = calloc(tsize, sizeof(Ent));
    used = 0;
    while (p < n) {
        char c = buf[p];
        if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z')) {
            size_t s = p;
            while (p < n) {
                c = buf[p];
                if (c >= 'A' && c <= 'Z') { buf[p] = c + 32; p++; }
                else if (c >= 'a' && c <= 'z') p++;
                else break;
            }
            add((int)s, (int)(p - s));
        } else p++;
    }
    Ent *arr = malloc((used + 1) * sizeof(Ent));
    size_t k = 0;
    for (size_t i = 0; i < tsize; i++) if (tab[i].len) arr[k++] = tab[i];
    qsort(arr, k, sizeof(Ent), cmp);
    size_t lim = (size_t)K < k ? (size_t)K : k;
    for (size_t i = 0; i < lim; i++) {
        fwrite(buf + arr[i].start, 1, arr[i].len, stdout);
        printf(" %d\n", arr[i].count);
    }
    return 0;
}
```