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

typedef struct {
    const char *w; /* points into the (lowercased) input buffer */
    size_t len;
    long count;
} Entry;

static Entry *entries;
static size_t n_entries, cap_entries;
static int32_t *table; /* index into entries, -1 = empty */
static size_t table_size;

static uint64_t hash_bytes(const char *s, size_t n) {
    uint64_t h = 1469598103934665603ULL; /* FNV-1a */
    for (size_t i = 0; i < n; i++) {
        h ^= (unsigned char)s[i];
        h *= 1099511628211ULL;
    }
    return h;
}

static void rehash(size_t new_size) {
    free(table);
    table = malloc(new_size * sizeof *table);
    for (size_t i = 0; i < new_size; i++) table[i] = -1;
    table_size = new_size;
    for (size_t e = 0; e < n_entries; e++) {
        size_t i = hash_bytes(entries[e].w, entries[e].len) & (table_size - 1);
        while (table[i] != -1) i = (i + 1) & (table_size - 1);
        table[i] = (int32_t)e;
    }
}

static void add_word(const char *w, size_t len) {
    size_t i = hash_bytes(w, len) & (table_size - 1);
    while (table[i] != -1) {
        Entry *e = &entries[table[i]];
        if (e->len == len && memcmp(e->w, w, len) == 0) {
            e->count++;
            return;
        }
        i = (i + 1) & (table_size - 1);
    }
    if (n_entries == cap_entries) {
        cap_entries *= 2;
        entries = realloc(entries, cap_entries * sizeof *entries);
    }
    entries[n_entries] = (Entry){w, len, 1};
    table[i] = (int32_t)n_entries;
    n_entries++;
    if (n_entries * 2 > table_size) rehash(table_size * 2);
}

static int cmp_entry(const void *pa, const void *pb) {
    const Entry *a = pa, *b = pb;
    if (a->count != b->count) return a->count > b->count ? -1 : 1;
    size_t m = a->len < b->len ? a->len : b->len;
    int c = memcmp(a->w, b->w, m);
    if (c != 0) return c;
    return (a->len > b->len) - (a->len < b->len);
}

static int is_alpha(unsigned char c) {
    return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z');
}

int main(void) {
    size_t n;
    char *buf = read_all(&n);
    long k = strtol(buf, NULL, 10);
    char *nl = memchr(buf, '\n', n);
    size_t pos = nl ? (size_t)(nl - buf) + 1 : n;

    cap_entries = 1024;
    entries = malloc(cap_entries * sizeof *entries);
    rehash(1 << 12);

    while (pos < n) {
        if (!is_alpha((unsigned char)buf[pos])) {
            pos++;
            continue;
        }
        size_t start = pos;
        while (pos < n && is_alpha((unsigned char)buf[pos])) {
            if (buf[pos] >= 'A' && buf[pos] <= 'Z') buf[pos] = (char)(buf[pos] - 'A' + 'a');
            pos++;
        }
        add_word(buf + start, pos - start);
    }

    qsort(entries, n_entries, sizeof *entries, cmp_entry);
    size_t limit = (size_t)k < n_entries ? (size_t)k : n_entries;
    for (size_t i = 0; i < limit; i++) {
        fwrite(entries[i].w, 1, entries[i].len, stdout);
        printf(" %ld\n", entries[i].count);
    }
    return 0;
}
