```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define HCAP (1u << 19)

typedef struct {
    char *name;
    long long bal; /* in cents */
} Acc;

static Acc *accs = NULL;
static size_t nacc = 0, acccap = 0;
static int table[HCAP]; /* 0 = empty, otherwise index+1 */

static unsigned hash_str(const char *s) {
    unsigned h = 2166136261u;
    for (; *s; s++) {
        h ^= (unsigned char)*s;
        h *= 16777619u;
    }
    return h;
}

static long find_acc(const char *name) {
    unsigned h = hash_str(name) & (HCAP - 1);
    while (table[h] != 0) {
        long idx = table[h] - 1;
        if (strcmp(accs[idx].name, name) == 0) return idx;
        h = (h + 1) & (HCAP - 1);
    }
    return -1;
}

static long add_acc(const char *name) {
    if (nacc == acccap) {
        acccap = acccap ? acccap * 2 : 1024;
        accs = realloc(accs, acccap * sizeof(Acc));
        if (!accs) exit(1);
    }
    size_t len = strlen(name);
    char *copy = malloc(len + 1);
    if (!copy) exit(1);
    memcpy(copy, name, len + 1);
    accs[nacc].name = copy;
    accs[nacc].bal = 0;
    nacc++;
    unsigned h = hash_str(name) & (HCAP - 1);
    while (table[h] != 0) h = (h + 1) & (HCAP - 1);
    table[h] = (int)nacc; /* index+1 */
    return (long)nacc - 1;
}

/* returns 1 if valid and >0, writes cents */
static int parse_amt(const char *s, long long *out) {
    const char *p = s;
    int n = 0;
    while (p[n] >= '0' && p[n] <= '9') n++;
    if (n < 1 || n > 15) return 0;
    long long v = 0;
    for (int k = 0; k < n; k++) v = v * 10 + (p[k] - '0');
    p += n;
    long long frac = 0;
    if (*p == '.') {
        p++;
        int m = 0;
        while (p[m] >= '0' && p[m] <= '9') m++;
        if (m < 1 || m > 2) return 0;
        frac = p[0] - '0';
        if (m == 2) frac = frac * 10 + (p[1] - '0');
        else frac *= 10;
        p += m;
    }
    if (*p != '\0') return 0;
    long long cents = v * 100 + frac;
    if (cents <= 0) return 0;
    *out = cents;
    return 1;
}

static int cmp_acc(const void *a, const void *b) {
    const Acc *x = (const Acc *)a;
    const Acc *y = (const Acc *)b;
    return strcmp(x->name, y->name);
}

int main(void) {
    size_t cap = 1 << 16, len = 0;
    char *buf = malloc(cap);
    if (!buf) return 1;
    size_t n;
    while ((n = fread(buf + len, 1, cap - len - 1, stdin)) > 0) {
        len += n;
        if (len + 1 >= cap) {
            cap *= 2;
            buf = realloc(buf, cap);
            if (!buf) return 1;
        }
    }
    buf[len] = '\0';

    char *p = buf;
    while (*p) {
        char *line = p;
        char *e = strchr(p, '\n');
        if (e) {
            *e = '\0';
            p = e + 1;
        } else {
            p = line + strlen(line);
        }
        size_t ll = strlen(line);
        if (ll > 0 && line[ll - 1] == '\r') line[ll - 1] = '\0';

        /* tokenize */
        int ntok = 0;
        char *tok[5];
        char *q = line;
        for (;;) {
            while (*q == ' ' || *q == '\t') q++;
            if (*q == '\0') break;
            if (ntok == 4) { /* a fifth token exists */
                ntok = 5;
                break;
            }
            tok[ntok++] = q;
            while (*q && *q != ' ' && *q != '\t') q++;
            if (*q) {
                *q = '\0';
                q++;
            }
        }
        if (ntok == 0) continue;

        const char *cmd = tok[0];
        if (strcmp(cmd, "OPEN") == 0 && ntok == 2) {
            if (find_acc(tok[1]) >= 0) {
                puts("ERR account exists");
            } else {
                add_acc(tok[1]);
                puts("OK");
            }
        } else if ((strcmp(cmd, "DEPOSIT") == 0 || strcmp(cmd, "WITHDRAW") == 0) && ntok == 3) {
            long long amt;
            if (!parse_amt(tok[2], &amt)) {
                puts("ERR invalid amount");
                continue;
            }
            long idx = find_acc(tok[1]);
            if (idx < 0) {
                puts("ERR no such account");
                continue;
            }
            if (cmd[0] == 'D') {
                accs[idx].bal += amt;
                puts("OK");
            } else {
                if (accs[idx].bal < amt) {
                    puts("ERR insufficient funds");
                } else {
                    accs[idx].bal -= amt;
                    puts("OK");
                }
            }
        } else if (strcmp(cmd, "TRANSFER") == 0 && ntok == 4) {
            long long amt;
            if (!parse_amt(tok[3], &amt)) {
                puts("ERR invalid amount");
                continue;
            }
            long fi = find_acc(tok[1]);
            if (fi < 0) {
                puts("ERR no such account");
                continue;
            }
            long ti = find_acc(tok[2]);
            if (ti < 0) {
                puts("ERR no such account");
                continue;
            }
            if (fi == ti) {
                puts("ERR same account");
                continue;
            }
            if (accs[fi].bal < amt) {
                puts("ERR insufficient funds");
                continue;
            }
            accs[fi].bal -= amt;
            accs[ti].bal += amt;
            puts("OK");
        } else {
            puts("ERR bad command");
        }
    }

    /* balances */
    qsort(accs, nacc, sizeof(Acc), cmp_acc);
    puts("BALANCES");
    for (size_t i = 0; i < nacc; i++) {
        printf("%s %lld.%02lld\n", accs[i].name, accs[i].bal / 100, accs[i].bal % 100);
    }
    return 0;
}
```