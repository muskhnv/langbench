The program reads all of standard input into one buffer and counts words with a hash table, then sorts the distinct words.

1. **Parse K.** Digits are read from the first line only; the text begins after the first newline. If there is no newline, the text is empty.
2. **Extract words.** Each maximal run of ASCII letters is lowercased in place inside the buffer. Words are stored as (offset, length) pairs, so nothing is copied.
3. **Count.** An open-addressing hash table uses the FNV-1a hash and doubles when it becomes half full. A new word is stored only when it is not already present; otherwise its count is incremented.
4. **Sort and print.** The distinct entries are sorted with `qsort`, by count descending and then by word ascending. Word order uses `memcmp` on the common prefix, with the shorter word first on ties. The first `min(K, n)` entries are printed.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

typedef struct { size_t off; size_t len; long cnt; } Entry;

static unsigned char *buf;
static Entry *ents;
static size_t nents = 0, capents = 0;
static int64_t *table; /* index into ents, -1 empty */
static size_t tsize;

static uint64_t hsh(const unsigned char *s, size_t n) {
    uint64_t h = 1469598103934665603ULL;
    for (size_t i = 0; i < n; i++) { h ^= s[i]; h *= 1099511628211ULL; }
    return h;
}

static void rehash(void) {
    size_t ns = tsize * 2;
    int64_t *nt = malloc(ns * sizeof(int64_t));
    for (size_t i = 0; i < ns; i++) nt[i] = -1;
    for (size_t e = 0; e < nents; e++) {
        uint64_t h = hsh(buf + ents[e].off, ents[e].len) & (ns - 1);
        while (nt[h] != -1) h = (h + 1) & (ns - 1);
        nt[h] = (int64_t)e;
    }
    free(table);
    table = nt; tsize = ns;
}

static void add(size_t off, size_t len) {
    uint64_t h = hsh(buf + off, len) & (tsize - 1);
    while (table[h] != -1) {
        Entry *e = &ents[table[h]];
        if (e->len == len && memcmp(buf + e->off, buf + off, len) == 0) { e->cnt++; return; }
        h = (h + 1) & (tsize - 1);
    }
    if (nents == capents) {
        capents = capents ? capents * 2 : 1024;
        ents = realloc(ents, capents * sizeof(Entry));
    }
    ents[nents].off = off; ents[nents].len = len; ents[nents].cnt = 1;
    table[h] = (int64_t)nents;
    nents++;
    if (nents * 2 > tsize) rehash();
}

static int cmp(const void *a, const void *b) {
    const Entry *x = a, *y = b;
    if (x->cnt != y->cnt) return x->cnt > y->cnt ? -1 : 1;
    size_t m = x->len < y->len ? x->len : y->len;
    int c = memcmp(buf + x->off, buf + y->off, m);
    if (c) return c;
    if (x->len != y->len) return x->len < y->len ? -1 : 1;
    return 0;
}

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
    if (i < n) i++; /* skip newline */
    tsize = 1024;
    table = malloc(tsize * sizeof(int64_t));
    for (size_t j = 0; j < tsize; j++) table[j] = -1;

    while (i < n) {
        unsigned char c = buf[i];
        int isl = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z');
        if (!isl) { i++; continue; }
        size_t st = i;
        while (i < n) {
            c = buf[i];
            if (c >= 'A' && c <= 'Z') buf[i] = c + 32;
            else if (!(c >= 'a' && c <= 'z')) break;
            i++;
        }
        add(st, i - st);
    }
    if (nents) qsort(ents, nents, sizeof(Entry), cmp);
    size_t lim = (size_t)K < nents ? (size_t)K : nents;
    for (size_t e = 0; e < lim; e++) {
        fwrite(buf + ents[e].off, 1, ents[e].len, stdout);
        printf(" %ld\n", ents[e].cnt);
    }
    return 0;
}
```