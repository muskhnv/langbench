```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
    char *name;
    size_t len;
    long long bal; /* balance in cents */
} Acc;

static Acc *accs = NULL;
static size_t nacc = 0, capacc = 0;

#define HS (1u << 19)
static int table[HS];

static unsigned long long hsh(const char *s, size_t n) {
    unsigned long long h = 1469598103934665603ULL;
    for (size_t i = 0; i < n; i++) {
        h ^= (unsigned char)s[i];
        h *= 1099511628211ULL;
    }
    return h;
}

/* returns slot; *found set if the name exists at that slot */
static size_t lookup(const char *s, size_t n, int *found) {
    size_t h = (size_t)(hsh(s, n) & (HS - 1));
    while (table[h] != -1) {
        Acc *a = &accs[table[h]];
        if (a->len == n && memcmp(a->name, s, n) == 0) {
            *found = 1;
            return h;
        }
        h = (h + 1) & (HS - 1);
    }
    *found = 0;
    return h;
}

static long find_acc(const char *s, size_t n) {
    int found;
    size_t h = lookup(s, n, &found);
    if (found) return table[h];
    return -1;
}

static void insert_acc(const char *s, size_t n) {
    int found;
    size_t h = lookup(s, n, &found);
    if (nacc == capacc) {
        capacc = capacc ? capacc * 2 : 1024;
        accs = realloc(accs, capacc * sizeof(Acc));
        if (!accs) { fprintf(stderr, "oom\n"); exit(1); }
    }
    char *nm = malloc(n + 1);
    if (!nm) { fprintf(stderr, "oom\n"); exit(1); }
    memcpy(nm, s, n);
    nm[n] = '\0';
    accs[nacc].name = nm;
    accs[nacc].len = n;
    accs[nacc].bal = 0;
    table[h] = (int)nacc;
    nacc++;
}

static int isdig(char c) { return c >= '0' && c <= '9'; }

static int isSep(char c) { return c == ' ' || c == '\t' || c == '\r'; }

static int parse_amt(const char *s, size_t n, long long *out) {
    size_t i = 0;
    while (i < n && isdig(s[i])) i++;
    if (i < 1 || i > 15) return 0;
    long long ip = 0;
    for (size_t j = 0; j < i; j++) ip = ip * 10 + (s[j] - '0');
    long long fr = 0;
    if (i != n) {
        if (s[i] != '.') return 0;
        size_t k = n - (i + 1);
        if (k < 1 || k > 2) return 0;
        for (size_t j = i + 1; j < n; j++) {
            if (!isdig(s[j])) return 0;
            fr = fr * 10 + (s[j] - '0');
        }
        if (k == 1) fr *= 10;
    }
    long long val = ip * 100 + fr;
    if (val <= 0) return 0;
    *out = val;
    return 1;
}

static int cmp_acc(const void *a, const void *b) {
    return strcmp(((const Acc *)a)->name, ((const Acc *)b)->name);
}

static int eqlit(const char *s, size_t n, const char *lit) {
    size_t l = strlen(lit);
    return n == l && memcmp(s, lit, n) == 0;
}

int main(void) {
    for (size_t i = 0; i < HS; i++) table[i] = -1;

    size_t cap = 1 << 16, len = 0;
    char *buf = malloc(cap);
    if (!buf) return 1;
    for (;;) {
        if (len == cap) {
            cap *= 2;
            buf = realloc(buf, cap);
            if (!buf) return 1;
        }
        size_t r = fread(buf + len, 1, cap - len, stdin);
        if (r == 0) break;
        len += r;
    }

    size_t pos = 0;
    while (pos < len) {
        size_t e = pos;
        while (e < len && buf[e] != '\n') e++;

        /* tokenize [pos, e) */
        size_t p = pos;
        int nt = 0;
        const char *ts[4];
        size_t tn[4];
        while (p < e) {
            while (p < e && isSep(buf[p])) p++;
            if (p >= e) break;
            size_t st = p;
            while (p < e && !isSep(buf[p])) p++;
            if (nt < 4) {
                ts[nt] = buf + st;
                tn[nt] = p - st;
            }
            nt++;
        }

        if (nt > 0) {
            if (eqlit(ts[0], tn[0], "OPEN") && nt == 2) {
                if (find_acc(ts[1], tn[1]) >= 0) {
                    puts("ERR account exists");
                } else {
                    insert_acc(ts[1], tn[1]);
                    puts("OK");
                }
            } else if (eqlit(ts[0], tn[0], "DEPOSIT") && nt == 3) {
                long long amt;
                if (!parse_amt(ts[2], tn[2], &amt)) {
                    puts("ERR invalid amount");
                } else {
                    long idx = find_acc(ts[1], tn[1]);
                    if (idx < 0) {
                        puts("ERR no such account");
                    } else {
                        accs[idx].bal += amt;
                        puts("OK");
                    }
                }
            } else if (eqlit(ts[0], tn[0], "WITHDRAW") && nt == 3) {
                long long amt;
                if (!parse_amt(ts[2], tn[2], &amt)) {
                    puts("ERR invalid amount");
                } else {
                    long idx = find_acc(ts[1], tn[1]);
                    if (idx < 0) {
                        puts("ERR no such account");
                    } else if (accs[idx].bal < amt) {
                        puts("ERR insufficient funds");
                    } else {
                        accs[idx].bal -= amt;
                        puts("OK");
                    }
                }
            } else if (eqlit(ts[0], tn[0], "TRANSFER") && nt == 4) {
                long long amt;
                if (!parse_amt(ts[3], tn[3], &amt)) {
                    puts("ERR invalid amount");
                } else {
                    long from = find_acc(ts[1], tn[1]);
                    if (from < 0) {
                        puts("ERR no such account");
                    } else {
                        long to = find_acc(ts[2], tn[2]);
                        if (to < 0) {
                            puts("ERR no such account");
                        } else if (from == to) {
                            puts("ERR same account");
                        } else if (accs[from].bal < amt) {
                            puts("ERR insufficient funds");
                        } else {
                            accs[from].bal -= amt;
                            accs[to].bal += amt;
                            puts("OK");
                        }
                    }
                }
            } else {
                puts("ERR bad command");
            }
        }

        pos = e + 1;
    }

    qsort(accs, nacc, sizeof(Acc), cmp_acc);
    puts("BALANCES");
    for (size_t i = 0; i < nacc; i++) {
        long long b = accs[i].bal;
        printf("%s %lld.%02lld\n", accs[i].name, b / 100, b % 100);
    }

    return 0;
}
```