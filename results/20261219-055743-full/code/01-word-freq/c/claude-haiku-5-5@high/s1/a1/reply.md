This reads all of stdin, lowercases the letters in place, and records each maximal letter run as a pointer and length into that buffer. It sorts the words with `memcmp`, groups equal runs into counts, then sorts by count descending and word ascending. Finally it prints the first `K` entries. I have not compiled or run it.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <ctype.h>

typedef struct {
    char *s;
    size_t len;
} Word;

typedef struct {
    char *s;
    size_t len;
    long cnt;
} Entry;

static int cmp_word(const void *a, const void *b) {
    const Word *x = a, *y = b;
    size_t m = x->len < y->len ? x->len : y->len;
    int r = memcmp(x->s, y->s, m);
    if (r != 0) return r;
    if (x->len < y->len) return -1;
    if (x->len > y->len) return 1;
    return 0;
}

static int cmp_entry(const void *a, const void *b) {
    const Entry *x = a, *y = b;
    if (x->cnt != y->cnt) return (x->cnt > y->cnt) ? -1 : 1;
    size_t m = x->len < y->len ? x->len : y->len;
    int r = memcmp(x->s, y->s, m);
    if (r != 0) return r;
    if (x->len < y->len) return -1;
    if (x->len > y->len) return 1;
    return 0;
}

int main(void) {
    size_t cap = 1 << 16, n = 0;
    char *buf = malloc(cap + 1);
    if (!buf) return 1;
    size_t r;
    while ((r = fread(buf + n, 1, cap - n, stdin)) > 0) {
        n += r;
        if (n == cap) {
            cap *= 2;
            char *nb = realloc(buf, cap + 1);
            if (!nb) { free(buf); return 1; }
            buf = nb;
        }
    }
    buf[n] = '\0';

    char *end = NULL;
    long K = strtol(buf, &end, 10);
    char *p = end;
    while (*p && *p != '\n') p++;
    if (*p == '\n') p++;
    char *text_end = buf + n;

    size_t maxw = (size_t)(text_end - p) / 2 + 2;
    Word *words = malloc(maxw * sizeof(Word));
    if (!words) return 1;
    size_t nw = 0;

    char *q = p;
    while (q < text_end) {
        if (isalpha((unsigned char)*q) && ((unsigned char)*q < 128)) {
            char *st = q;
            while (q < text_end && (unsigned char)*q < 128 && isalpha((unsigned char)*q)) {
                *q = (char)tolower((unsigned char)*q);
                q++;
            }
            words[nw].s = st;
            words[nw].len = (size_t)(q - st);
            nw++;
        } else {
            q++;
        }
    }

    if (nw > 0) qsort(words, nw, sizeof(Word), cmp_word);

    Entry *ents = malloc((nw + 1) * sizeof(Entry));
    if (!ents) return 1;
    size_t ne = 0;
    for (size_t i = 0; i < nw; ) {
        size_t j = i;
        while (j < nw && cmp_word(&words[i], &words[j]) == 0) j++;
        ents[ne].s = words[i].s;
        ents[ne].len = words[i].len;
        ents[ne].cnt = (long)(j - i);
        ne++;
        i = j;
    }

    if (ne > 0) qsort(ents, ne, sizeof(Entry), cmp_entry);

    long lim = K < 0 ? 0 : K;
    for (size_t i = 0; i < ne && (long)i < lim; i++) {
        printf("%.*s %ld\n", (int)ents[i].len, ents[i].s, ents[i].cnt);
    }

    free(ents);
    free(words);
    free(buf);
    return 0;
}
```