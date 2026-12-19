```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    const char *w;
    long cnt;
} Group;

static int cmp_str(const void *a, const void *b) {
    const char *const *x = a;
    const char *const *y = b;
    return strcmp(*x, *y);
}

static int cmp_group(const void *a, const void *b) {
    const Group *x = a;
    const Group *y = b;
    if (x->cnt != y->cnt) return (x->cnt > y->cnt) ? -1 : 1;
    return strcmp(x->w, y->w);
}

int main(void) {
    size_t cap = 1 << 20, len = 0;
    char *buf = malloc(cap + 1);
    if (!buf) return 0;
    for (;;) {
        size_t n = fread(buf + len, 1, cap - len, stdin);
        len += n;
        if (len == cap) {
            cap *= 2;
            char *nb = realloc(buf, cap + 1);
            if (!nb) { free(buf); return 0; }
            buf = nb;
        }
        if (n == 0) break;
    }
    buf[len] = '\0';

    char *end = NULL;
    long K = strtol(buf, &end, 10);
    if (end == NULL) end = buf;

    /* transform the text region: letters -> lowercase, others -> NUL */
    char *start = end;
    char *stop = buf + len;
    for (char *p = start; p < stop; p++) {
        unsigned char c = (unsigned char)*p;
        if (c >= 'A' && c <= 'Z') {
            *p = (char)(c - 'A' + 'a');
        } else if (c >= 'a' && c <= 'z') {
            /* already lowercase */
        } else {
            *p = '\0';
        }
    }

    /* collect word starts */
    size_t wcap = 1024, wn = 0;
    char **words = malloc(wcap * sizeof(char *));
    if (!words) { free(buf); return 0; }
    int prev_zero = 1;
    for (char *p = start; p < stop; p++) {
        if (*p != '\0') {
            if (prev_zero) {
                if (wn == wcap) {
                    wcap *= 2;
                    char **nw = realloc(words, wcap * sizeof(char *));
                    if (!nw) { free(words); free(buf); return 0; }
                    words = nw;
                }
                words[wn++] = p;
            }
            prev_zero = 0;
        } else {
            prev_zero = 1;
        }
    }

    if (wn == 0) {
        free(words);
        free(buf);
        return 0;
    }

    qsort(words, wn, sizeof(char *), cmp_str);

    /* group identical words */
    Group *groups = malloc(wn * sizeof(Group));
    if (!groups) { free(words); free(buf); return 0; }
    size_t gn = 0;
    for (size_t i = 0; i < wn; ) {
        size_t j = i;
        while (j < wn && strcmp(words[j], words[i]) == 0) j++;
        groups[gn].w = words[i];
        groups[gn].cnt = (long)(j - i);
        gn++;
        i = j;
    }

    qsort(groups, gn, sizeof(Group), cmp_group);

    long limit = K;
    if (limit < 0) limit = 0;
    for (size_t i = 0; i < gn && (long)i < limit; i++) {
        printf("%s %ld\n", groups[i].w, groups[i].cnt);
    }

    free(groups);
    free(words);
    free(buf);
    return 0;
}
```