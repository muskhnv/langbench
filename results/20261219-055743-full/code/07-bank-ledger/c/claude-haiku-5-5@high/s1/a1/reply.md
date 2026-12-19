```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define CAP (1 << 19)

typedef struct {
    char *name;
    long long bal; /* in cents */
    int used;
} Entry;

static Entry table[CAP];
static int naccounts = 0;

static unsigned long long hash_str(const char *s) {
    unsigned long long h = 1469598103934665603ULL;
    while (*s) {
        h ^= (unsigned char)*s++;
        h *= 1099511628211ULL;
    }
    return h;
}

static char *dup_str(const char *s) {
    size_t n = strlen(s) + 1;
    char *p = malloc(n);
    if (!p) exit(1);
    memcpy(p, s, n);
    return p;
}

static Entry *find_acc(const char *name) {
    size_t i = (size_t)(hash_str(name) & (CAP - 1));
    while (table[i].used) {
        if (strcmp(table[i].name, name) == 0) return &table[i];
        i = (i + 1) & (CAP - 1);
    }
    return NULL;
}

static Entry *insert_acc(const char *name) {
    size_t i = (size_t)(hash_str(name) & (CAP - 1));
    while (table[i].used) i = (i + 1) & (CAP - 1);
    table[i].used = 1;
    table[i].name = dup_str(name);
    table[i].bal = 0;
    naccounts++;
    return &table[i];
}

/* Parse amount per ^[0-9]{1,15}(\.[0-9]{1,2})?$ and > 0; output cents. */
static int parse_amount(const char *s, long long *out) {
    size_t n = strlen(s);
    size_t i = 0;
    int intd = 0;
    long long v = 0;
    while (i < n && s[i] >= '0' && s[i] <= '9') {
        v = v * 10 + (s[i] - '0');
        intd++;
        i++;
        if (intd > 15) return 0;
    }
    if (intd == 0) return 0;
    int fd = 0;
    long long frac = 0;
    if (i < n && s[i] == '.') {
        i++;
        while (i < n && s[i] >= '0' && s[i] <= '9') {
            frac = frac * 10 + (s[i] - '0');
            fd++;
            i++;
            if (fd > 2) return 0;
        }
        if (fd == 0) return 0;
        if (fd == 1) frac *= 10;
    }
    if (i != n) return 0;
    long long c = v * 100 + frac;
    if (c <= 0) return 0;
    *out = c;
    return 1;
}

static int is_sep(char c) {
    return c == ' ' || c == '\t' || c == '\r' || c == '\v' || c == '\f';
}

static int cmp_entry(const void *a, const void *b) {
    const Entry *const *x = a;
    const Entry *const *y = b;
    return strcmp((*x)->name, (*y)->name);
}

int main(void) {
    size_t cap = 1 << 16, len = 0;
    char *buf = malloc(cap);
    if (!buf) return 1;
    size_t r;
    while ((r = fread(buf + len, 1, cap - len, stdin)) > 0) {
        len += r;
        if (len == cap) {
            cap *= 2;
            char *nb = realloc(buf, cap);
            if (!nb) return 1;
            buf = nb;
        }
    }
    if (len + 1 >= cap) {
        cap = len + 2;
        char *nb = realloc(buf, cap);
        if (!nb) return 1;
        buf = nb;
    }
    buf[len] = '\n';
    len++;
    buf[len] = '\0';

    size_t pos = 0;
    while (pos < len) {
        /* find line end */
        size_t end = pos;
        while (end < len && buf[end] != '\n') end++;
        /* tokenize in place */
        char *toks[8];
        int ntok = 0;
        size_t k = pos;
        while (k < end) {
            while (k < end && is_sep(buf[k])) k++;
            if (k >= end) break;
            size_t st = k;
            while (k < end && !is_sep(buf[k])) k++;
            if (ntok < 8) toks[ntok] = &buf[st];
            ntok++;
            if (k < end) {
                buf[k] = '\0';
                k++;
            }
        }
        /* terminate the last token at end of line */
        if (ntok > 0) {
            /* the last token may end at 'end' without a separator; ensure termination */
            size_t lastEnd = end;
            if (lastEnd < len) buf[lastEnd] = '\0';
        }
        pos = end + 1;

        if (ntok == 0) continue;

        const char *cmd = toks[0];
        if (strcmp(cmd, "OPEN") == 0) {
            if (ntok != 2) { puts("ERR bad command"); continue; }
            if (find_acc(toks[1])) { puts("ERR account exists"); continue; }
            insert_acc(toks[1]);
            puts("OK");
        } else if (strcmp(cmd, "DEPOSIT") == 0) {
            if (ntok != 3) { puts("ERR bad command"); continue; }
            long long amt;
            if (!parse_amount(toks[2], &amt)) { puts("ERR invalid amount"); continue; }
            Entry *a = find_acc(toks[1]);
            if (!a) { puts("ERR no such account"); continue; }
            a->bal += amt;
            puts("OK");
        } else if (strcmp(cmd, "WITHDRAW") == 0) {
            if (ntok != 3) { puts("ERR bad command"); continue; }
            long long amt;
            if (!parse_amount(toks[2], &amt)) { puts("ERR invalid amount"); continue; }
            Entry *a = find_acc(toks[1]);
            if (!a) { puts("ERR no such account"); continue; }
            if (a->bal < amt) { puts("ERR insufficient funds"); continue; }
            a->bal -= amt;
            puts("OK");
        } else if (strcmp(cmd, "TRANSFER") == 0) {
            if (ntok != 4) { puts("ERR bad command"); continue; }
            long long amt;
            if (!parse_amount(toks[3], &amt)) { puts("ERR invalid amount"); continue; }
            Entry *from = find_acc(toks[1]);
            if (!from) { puts("ERR no such account"); continue; }
            Entry *to = find_acc(toks[2]);
            if (!to) { puts("ERR no such account"); continue; }
            if (from == to) { puts("ERR same account"); continue; }
            if (from->bal < amt) { puts("ERR insufficient funds"); continue; }
            from->bal -= amt;
            to->bal += amt;
            puts("OK");
        } else {
            puts("ERR bad command");
        }
    }

    puts("BALANCES");
    Entry **list = malloc(sizeof(Entry *) * (naccounts > 0 ? naccounts : 1));
    if (!list) return 1;
    int n = 0;
    for (size_t i = 0; i < CAP; i++) {
        if (table[i].used) list[n++] = &table[i];
    }
    qsort(list, n, sizeof(Entry *), cmp_entry);
    for (int i = 0; i < n; i++) {
        long long c = list[i]->bal;
        printf("%s %lld.%02lld\n", list[i]->name, c / 100, c % 100);
    }
    free(list);
    free(buf);
    return 0;
}
```