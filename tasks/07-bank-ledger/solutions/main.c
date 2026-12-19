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

/* ---- account table: open addressing, keys are NUL-terminated names
 * pointing into the input buffer ---- */
typedef struct {
    const char *name;
    int64_t cents;
} Account;

static Account *accts;
static size_t n_accts, cap_accts;
static int32_t *table; /* index into accts, -1 = empty */
static size_t table_size;

static uint64_t hash_str(const char *s) {
    uint64_t h = 1469598103934665603ULL; /* FNV-1a */
    for (; *s; s++) {
        h ^= (unsigned char)*s;
        h *= 1099511628211ULL;
    }
    return h;
}

static void rehash(size_t new_size) {
    free(table);
    table = malloc(new_size * sizeof *table);
    for (size_t i = 0; i < new_size; i++) table[i] = -1;
    table_size = new_size;
    for (size_t a = 0; a < n_accts; a++) {
        size_t i = hash_str(accts[a].name) & (table_size - 1);
        while (table[i] != -1) i = (i + 1) & (table_size - 1);
        table[i] = (int32_t)a;
    }
}

static Account *lookup(const char *name) {
    size_t i = hash_str(name) & (table_size - 1);
    while (table[i] != -1) {
        if (strcmp(accts[table[i]].name, name) == 0) return &accts[table[i]];
        i = (i + 1) & (table_size - 1);
    }
    return NULL;
}

static void create(const char *name) {
    if (n_accts == cap_accts) {
        cap_accts *= 2;
        accts = realloc(accts, cap_accts * sizeof *accts);
    }
    accts[n_accts] = (Account){name, 0};
    size_t i = hash_str(name) & (table_size - 1);
    while (table[i] != -1) i = (i + 1) & (table_size - 1);
    table[i] = (int32_t)n_accts;
    n_accts++;
    if (n_accts * 2 > table_size) rehash(table_size * 2);
}

/* Amount must match ^[0-9]{1,15}(\.[0-9]{1,2})?$ and be > 0.
 * Returns cents, or -1 if invalid. */
static int64_t parse_amount(const char *t) {
    int64_t whole = 0;
    int nd = 0;
    while (t[nd] >= '0' && t[nd] <= '9') {
        whole = whole * 10 + (t[nd] - '0');
        nd++;
        if (nd > 15) return -1;
    }
    if (nd == 0) return -1;
    const char *f = t + nd;
    int64_t frac = 0;
    if (*f == '.') {
        f++;
        int fd = 0;
        while (f[fd] >= '0' && f[fd] <= '9') {
            if (fd == 2) return -1;
            frac = frac * 10 + (f[fd] - '0');
            fd++;
        }
        if (fd == 0) return -1;
        if (fd == 1) frac *= 10;
        f += fd;
    }
    if (*f != '\0') return -1;
    int64_t c = whole * 100 + frac;
    return c > 0 ? c : -1;
}

static const char *run(char **tok, int nt) {
    const char *cmd = tok[0];
    int arity = !strcmp(cmd, "OPEN")       ? 2
                : !strcmp(cmd, "DEPOSIT")  ? 3
                : !strcmp(cmd, "WITHDRAW") ? 3
                : !strcmp(cmd, "TRANSFER") ? 4
                                           : 0;
    if (arity == 0 || nt != arity) return "ERR bad command";
    if (arity == 2) {
        if (lookup(tok[1])) return "ERR account exists";
        create(tok[1]);
        return "OK";
    }
    int64_t amt = parse_amount(tok[nt - 1]);
    if (amt < 0) return "ERR invalid amount";
    Account *a = lookup(tok[1]);
    if (!a) return "ERR no such account";
    if (cmd[0] == 'D') {
        a->cents += amt;
        return "OK";
    }
    Account *b = NULL;
    if (cmd[0] == 'T') {
        b = lookup(tok[2]);
        if (!b) return "ERR no such account";
        if (a == b) return "ERR same account";
    }
    if (a->cents < amt) return "ERR insufficient funds";
    a->cents -= amt;
    if (b) b->cents += amt;
    return "OK";
}

static int cmp_acct(const void *pa, const void *pb) {
    const Account *a = pa, *b = pb;
    return strcmp(a->name, b->name); /* strcmp compares as unsigned char */
}

int main(void) {
    size_t n;
    char *buf = read_all(&n);
    static char outbuf[1 << 16];
    setvbuf(stdout, outbuf, _IOFBF, sizeof outbuf);

    cap_accts = 1024;
    accts = malloc(cap_accts * sizeof *accts);
    rehash(1 << 12);

    size_t pos = 0;
    while (pos < n) {
        char *nl = memchr(buf + pos, '\n', n - pos);
        size_t end = nl ? (size_t)(nl - buf) : n;
        buf[end] = '\0'; /* end == n is the existing terminator */
        /* split the line on spaces/tabs in place; keep at most 5 tokens
         * (5 is already "too many" for every command) */
        char *tok[5];
        int nt = 0;
        char *c = buf + pos;
        while (*c) {
            while (*c == ' ' || *c == '\t') *c++ = '\0';
            if (!*c) break;
            if (nt < 5) tok[nt] = c;
            nt++;
            while (*c && *c != ' ' && *c != '\t') c++;
        }
        if (nt > 0) puts(run(tok, nt > 5 ? 5 : nt));
        pos = end + 1;
    }

    qsort(accts, n_accts, sizeof *accts, cmp_acct);
    puts("BALANCES");
    for (size_t i = 0; i < n_accts; i++)
        printf("%s %lld.%02lld\n", accts[i].name, (long long)(accts[i].cents / 100),
               (long long)(accts[i].cents % 100));
    return 0;
}
