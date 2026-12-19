```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct Node {
    char name[33];
    int isdir;
    long long size;
    struct Node *parent;
    struct Node **kids;
    int nk, cap;
} Node;

static Node *root, *cwd;

static Node *newnode(const char *name, int isdir, long long size) {
    Node *n = calloc(1, sizeof(Node));
    if (!n) exit(1);
    strncpy(n->name, name, 32);
    n->name[32] = 0;
    n->isdir = isdir;
    n->size = size;
    return n;
}

static int lower_idx(const Node *d, const char *name) {
    int lo = 0, hi = d->nk;
    while (lo < hi) {
        int mid = (lo + hi) / 2;
        if (strcmp(d->kids[mid]->name, name) < 0) lo = mid + 1;
        else hi = mid;
    }
    return lo;
}

static Node *findchild(Node *d, const char *name) {
    int i = lower_idx(d, name);
    if (i < d->nk && strcmp(d->kids[i]->name, name) == 0) return d->kids[i];
    return NULL;
}

static void addchild(Node *d, Node *c) {
    int i = lower_idx(d, c->name);
    if (d->nk == d->cap) {
        d->cap = d->cap ? d->cap * 2 : 4;
        d->kids = realloc(d->kids, d->cap * sizeof(Node *));
        if (!d->kids) exit(1);
    }
    memmove(d->kids + i + 1, d->kids + i, (d->nk - i) * sizeof(Node *));
    d->kids[i] = c;
    d->nk++;
    c->parent = d;
}

static void delchild(Node *d, Node *c) {
    int i = lower_idx(d, c->name);
    memmove(d->kids + i, d->kids + i + 1, (d->nk - i - 1) * sizeof(Node *));
    d->nk--;
}

static void freetree(Node *n) {
    for (int i = 0; i < n->nk; i++) freetree(n->kids[i]);
    free(n->kids);
    free(n);
}

static Node *copytree(const Node *s, const char *name) {
    Node *n = newnode(name, s->isdir, s->size);
    for (int i = 0; i < s->nk; i++) {
        Node *c = copytree(s->kids[i], s->kids[i]->name);
        addchild(n, c);
    }
    return n;
}

#define MAXC 2100
typedef struct {
    char *comp[MAXC];
    int n;
    int absol;
    int trailing;
} Path;

static Path pa, pb;

static int validname(const char *s) {
    size_t L = strlen(s);
    if (L < 1 || L > 32) return 0;
    if (s[0] == '-') return 0;
    for (size_t i = 0; i < L; i++) {
        char c = s[i];
        int ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
                 (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '-';
        if (!ok) return 0;
    }
    return 1;
}

static int parsepath(char *s, Path *p) {
    p->absol = (s[0] == '/');
    size_t L = strlen(s);
    p->trailing = (L > 0 && s[L - 1] == '/');
    p->n = 0;
    int valid = 1;
    char *q = s;
    while (*q) {
        if (*q == '/') { q++; continue; }
        char *st = q;
        while (*q && *q != '/') q++;
        if (*q) { *q = 0; q++; }
        if (!validname(st)) valid = 0;
        if (p->n < MAXC) p->comp[p->n++] = st;
    }
    return valid;
}

static int parsesize(const char *s, long long *v) {
    size_t L = strlen(s);
    if (L < 1 || L > 10) return 0;
    long long x = 0;
    for (size_t i = 0; i < L; i++) {
        if (s[i] < '0' || s[i] > '9') return 0;
        x = x * 10 + (s[i] - '0');
    }
    if (x > 1000000000LL) return 0;
    *v = x;
    return 1;
}

enum { R_FOUND, R_NEW, R_ERR };

typedef struct {
    int kind;
    Node *node;
    Node *parent;
    const char *name;
    const char *err;
} Res;

static Res resolve(const Path *p) {
    Res r;
    memset(&r, 0, sizeof r);
    Node *cur = p->absol ? root : cwd;
    for (int i = 0; i < p->n; i++) {
        const char *c = p->comp[i];
        if (!cur->isdir) {
            r.kind = R_ERR;
            r.err = "not a directory";
            return r;
        }
        if (!strcmp(c, ".")) continue;
        if (!strcmp(c, "..")) { cur = cur->parent; continue; }
        Node *ch = findchild(cur, c);
        if (ch) { cur = ch; continue; }
        if (i == p->n - 1) {
            r.kind = R_NEW;
            r.parent = cur;
            r.name = c;
            return r;
        }
        r.kind = R_ERR;
        r.err = "no such file or directory";
        return r;
    }
    if (p->trailing && !cur->isdir) {
        r.kind = R_ERR;
        r.err = "not a directory";
        return r;
    }
    r.kind = R_FOUND;
    r.node = cur;
    return r;
}

static void fail(const char *cmd, const char *reason) {
    printf("error: %s: %s\n", cmd, reason);
}

static int getfound(const char *cmd, const Path *p, Node **out) {
    Res r = resolve(p);
    if (r.kind == R_ERR) { fail(cmd, r.err); return 0; }
    if (r.kind == R_NEW) { fail(cmd, "no such file or directory"); return 0; }
    *out = r.node;
    return 1;
}

static void printabs(Node *n) {
    if (n == root) { puts("/"); return; }
    Node *chain[512];
    int d = 0;
    for (Node *x = n; x != root; x = x->parent) chain[d++] = x;
    for (int i = d - 1; i >= 0; i--) {
        putchar('/');
        fputs(chain[i]->name, stdout);
    }
    putchar('\n');
}

static void cmd_cd(void) {
    Node *n;
    if (!getfound("cd", &pa, &n)) return;
    if (!n->isdir) { fail("cd", "not a directory"); return; }
    cwd = n;
}

static void cmd_mkdir(int opt) {
    if (opt) {
        Node *cur = pa.absol ? root : cwd;
        for (int i = 0; i < pa.n; i++) {
            const char *c = pa.comp[i];
            if (!strcmp(c, ".")) continue;
            if (!strcmp(c, "..")) { cur = cur->parent; continue; }
            Node *ch = findchild(cur, c);
            if (ch) {
                if (!ch->isdir) { fail("mkdir", "not a directory"); return; }
                cur = ch;
            } else {
                ch = newnode(c, 1, 0);
                addchild(cur, ch);
                cur = ch;
            }
        }
        return;
    }
    Res r = resolve(&pa);
    if (r.kind == R_ERR) { fail("mkdir", r.err); return; }
    if (r.kind == R_FOUND) { fail("mkdir", "already exists"); return; }
    Node *n = newnode(r.name, 1, 0);
    addchild(r.parent, n);
}

static void cmd_touch(long long sz) {
    Res r = resolve(&pa);
    if (r.kind == R_ERR) { fail("touch", r.err); return; }
    if (r.kind == R_NEW) {
        if (pa.trailing) { fail("touch", "no such file or directory"); return; }
        Node *n = newnode(r.name, 0, sz);
        addchild(r.parent, n);
        return;
    }
    if (r.node->isdir) { fail("touch", "is a directory"); return; }
    r.node->size = sz;
}

static void cmd_rm(int opt) {
    Node *n;
    if (!getfound("rm", &pa, &n)) return;
    if (!opt) {
        if (n->isdir) { fail("rm", "is a directory"); return; }
    } else {
        for (Node *x = cwd;; x = x->parent) {
            if (x == n) { fail("rm", "busy"); return; }
            if (x == root) break;
        }
    }
    delchild(n->parent, n);
    freetree(n);
}

static void cmd_mvcp(int isCp, int recursive) {
    const char *cmd = isCp ? "cp" : "mv";
    Res rs = resolve(&pa);
    if (rs.kind == R_ERR) { fail(cmd, rs.err); return; }
    if (rs.kind == R_NEW) { fail(cmd, "no such file or directory"); return; }
    Node *src = rs.node;
    if (isCp && !recursive && src->isdir) { fail(cmd, "is a directory"); return; }

    Res rd = resolve(&pb);
    if (rd.kind == R_ERR) { fail(cmd, rd.err); return; }
    Node *T;
    char N[33];
    if (rd.kind == R_NEW) {
        if (pb.trailing) { fail(cmd, "no such file or directory"); return; }
        T = rd.parent;
        strcpy(N, rd.name);
    } else if (rd.node->isdir) {
        T = rd.node;
        strcpy(N, src->name);
    } else {
        T = rd.node->parent;
        strcpy(N, rd.node->name);
    }

    if (src->isdir) {
        for (Node *x = T;; x = x->parent) {
            if (x == src) { fail(cmd, "into own subtree"); return; }
            if (x == root) break;
        }
    }

    Node *E = findchild(T, N);
    if (E) {
        if (E == src) return;
        if (E->isdir || src->isdir) { fail(cmd, "already exists"); return; }
        delchild(T, E);
        freetree(E);
    }

    if (isCp) {
        Node *c = copytree(src, N);
        addchild(T, c);
    } else {
        delchild(src->parent, src);
        strcpy(src->name, N);
        addchild(T, src);
    }
}

static void cmd_ls(void) {
    Node *n;
    if (!getfound("ls", &pa, &n)) return;
    if (n->isdir) {
        for (int i = 0; i < n->nk; i++) {
            Node *c = n->kids[i];
            if (c->isdir) printf("%s/\n", c->name);
            else printf("%s %lld\n", c->name, c->size);
        }
    } else {
        printf("%s %lld\n", n->name, n->size);
    }
}

static unsigned long long dusum(const Node *n) {
    if (!n->isdir) return (unsigned long long)n->size;
    unsigned long long s = 0;
    for (int i = 0; i < n->nk; i++) s += dusum(n->kids[i]);
    return s;
}

static void cmd_du(void) {
    Node *n;
    if (!getfound("du", &pa, &n)) return;
    printf("%llu\n", dusum(n));
}

static void findrec(const Node *n, char *buf, int len) {
    fputs(buf, stdout);
    if (n->isdir && len > 1) putchar('/');
    putchar('\n');
    for (int i = 0; i < n->nk; i++) {
        const Node *c = n->kids[i];
        int l = len;
        if (len > 1) buf[l++] = '/';
        strcpy(buf + l, c->name);
        l += (int)strlen(c->name);
        findrec(c, buf, l);
    }
}

static int buildpath(Node *n, char *buf) {
    if (n == root) { buf[0] = '/'; buf[1] = 0; return 1; }
    Node *chain[512];
    int d = 0;
    for (Node *x = n; x != root; x = x->parent) chain[d++] = x;
    int l = 0;
    for (int i = d - 1; i >= 0; i--) {
        buf[l++] = '/';
        strcpy(buf + l, chain[i]->name);
        l += (int)strlen(chain[i]->name);
    }
    buf[l] = 0;
    return l;
}

static void cmd_find(void) {
    Node *n;
    if (!getfound("find", &pa, &n)) return;
    static char buf[8192];
    int len = buildpath(n, buf);
    findrec(n, buf, len);
}

static void cmd_mkdir_wrapper(int opt) { cmd_mkdir(opt); }

static void printpwd(void) { printabs(cwd); }

static char dotstr[] = ".";

static void setdot(Path *p) { parsepath(dotstr, p); }

typedef struct {
    const char *name;
    int mn, mx;
} CmdInfo;

static const CmdInfo cmds[] = {
    {"pwd", 0, 0}, {"cd", 1, 1}, {"mkdir", 1, 1}, {"touch", 2, 2},
    {"rm", 1, 1}, {"mv", 2, 2}, {"cp", 2, 2}, {"ls", 0, 1},
    {"du", 0, 1}, {"find", 0, 1},
};

static char line[16384];
static char *tok[8200];

static int issep(char c) {
    return c == ' ' || c == '\t' || c == '\n' || c == '\r';
}

int main(void) {
    root = newnode("", 1, 0);
    root->parent = root;
    cwd = root;

    while (fgets(line, sizeof line, stdin)) {
        int nt = 0;
        char *q = line;
        while (1) {
            while (*q && issep(*q)) q++;
            if (!*q) break;
            if (nt < 8200) tok[nt++] = q;
            while (*q && !issep(*q)) q++;
            if (*q) { *q = 0; q++; }
        }
        if (nt == 0) continue;

        char *cmd = tok[0];
        char **a = tok + 1;
        int na = nt - 1;

        const CmdInfo *info = NULL;
        for (size_t i = 0; i < sizeof cmds / sizeof cmds[0]; i++) {
            if (!strcmp(cmd, cmds[i].name)) { info = &cmds[i]; break; }
        }
        if (!info) {
            printf("error: %s: unknown command\n", cmd);
            continue;
        }

        int opt = 0;
        if (na > 0) {
            if (!strcmp(cmd, "mkdir") && !strcmp(a[0], "-p")) {
                opt = 1; a++; na--;
            } else if ((!strcmp(cmd, "rm") || !strcmp(cmd, "cp")) && !strcmp(a[0], "-r")) {
                opt = 1; a++; na--;
            }
        }

        if (na < info->mn || na > info->mx) {
            fail(cmd, "usage");
            continue;
        }

        if (!strcmp(cmd, "touch")) {
            if (!parsepath(a[0], &pa)) { fail(cmd, "invalid path"); continue; }
            long long sz;
            if (!parsesize(a[1], &sz)) { fail(cmd, "invalid size"); continue; }
            cmd_touch(sz);
        } else if (!strcmp(cmd, "mv") || !strcmp(cmd, "cp")) {
            if (!parsepath(a[0], &pa)) { fail(cmd, "invalid path"); continue; }
            if (!parsepath(a[1], &pb)) { fail(cmd, "invalid path"); continue; }
            cmd_mvcp(!strcmp(cmd, "cp"), opt);
        } else if (!strcmp(cmd, "pwd")) {
            printpwd();
        } else {
            if (na >= 1) {
                if (!parsepath(a[0], &pa)) { fail(cmd, "invalid path"); continue; }
            } else {
                setdot(&pa);
            }
            if (!strcmp(cmd, "cd")) cmd_cd();
            else if (!strcmp(cmd, "mkdir")) cmd_mkdir_wrapper(opt);
            else if (!strcmp(cmd, "rm")) cmd_rm(opt);
            else if (!strcmp(cmd, "ls")) cmd_ls();
            else if (!strcmp(cmd, "du")) cmd_du();
            else if (!strcmp(cmd, "find")) cmd_find();
        }
    }
    return 0;
}
```