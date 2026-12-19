```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    char *p;
    size_t len;
} Word;

typedef struct {
    char *p;
    size_t len;
    long cnt;
} Group;

static int cmp_words(const void *a, const void *b) {
    const Word *x = (const Word *)a;
    const Word *y = (const Word *)b;
    size_t m = x->len < y->len ? x->len : y->len;
    int r = memcmp(x->p, y->p, m);
    if (r != 0) return r;
    if (x->len < y->len) return -1;
    if (x->len > y->len) return 1;
    return 0;
}

static int cmp_groups(const void *a, const void *b) {
    const Group *x = (const Group *)a;
    const Group *y = (const Group *)b;
    if (x->cnt != y->cnt) return (x->cnt > y->cnt) ? -1 : 1;
    size_t m = x->len < y->len ? x->len : y->len;
    int r = memcmp(x->p, y->p, m);
    if (r != 0) return r;
    if (x->len < y->len) return -1;
    if (x->len > y->len) return 1;
    return 0;
}

int main(void) {
    size_t cap = 1 << 16, len = 0;
    char *buf = malloc(cap + 1);
    if (!buf) return 1;
    for (;;) {
        if (len == cap) {
            cap *= 2;
            char *nb = realloc(buf, cap + 1);
            if (!nb) { free(buf); return 1; }
            buf = nb;
        }
        size_t n = fread(buf + len, 1, cap - len, stdin);
        if (n == 0) break;
        len += n;
    }
    buf[len] = '\0';

    char *endp = NULL;
    long K = strtol(buf, &endp, 10);

    char *nl = memchr(buf, '\n', len);
    char *start = nl ? nl + 1 : buf + len;
    char *end = buf + len;

    /* Collect words */
    size_t wcap = 1024, wn = 0;
    Word *words = malloc(wcap * sizeof(Word));
    if (!words) return 1;

    char *p = start;
    while (p < end) {
        while (p < end && !((*p >= 'A' && *p <= 'Z') || (*p >= 'a' && *p <= 'z'))) p++;
        if (p >= end) break;
        char *ws = p;
        while (p < end && ((*p >= 'A' && *p <= 'Z') || (*p >= 'a' && *p <= 'z'))) {
            if (*p >= 'A' && *p <= 'Z') *p = (char)(*p + 32);
            p++;
        }
        if (wn == wcap) {
            wcap *= 2;
            Word *nw = realloc(words, wcap * sizeof(Word));
            if (!nw) return 1;
            words = nw;
        }
        words[wn].p = ws;
        words[wn].len = (size_t)(p - ws);
        wn++;
    }

    if (wn == 0 || K <= 0) {
        free(words);
        free(buf);
        return 0;
    }

    qsort(words, wn, sizeof(Word), cmp_words);

    /* Group distinct words */
    Group *groups = malloc(wn * sizeof(Group));
    if (!groups) return 1;
    size_t gn = 0;
    for (size_t i = 0; i < wn; ) {
        size_t j = i;
        while (j < wn && cmp_words(&words[i], &words[j]) == 0) j++;
        groups[gn].p = words[i].p;
        groups[gn].len = words[i].len;
        groups[gn].cnt = (long)(j - i);
        gn++;
        i = j;
    }

    qsort(groups, gn, sizeof(Group), cmp_groups);

    long out = K < (long)gn ? K : (long)gn;
    for (long i = 0; i < out; i++) {
        printf("%.*s %ld\n", (int)groups[i].len, groups[i].p, groups[i].cnt);
    }

    free(groups);
    free(words);
    free(buf);
    return 0;
}
```