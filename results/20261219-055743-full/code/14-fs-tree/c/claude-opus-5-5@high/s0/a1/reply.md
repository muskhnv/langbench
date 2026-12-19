The program keeps the file system as a tree of nodes. Each directory stores its children in an array sorted by name, so lookups use binary search and `ls`/`find` get byte order for free.

- **Path parsing** splits a token at `/`, drops empty parts, records whether it is absolute and whether it ends with `/`, and checks that every component is `.`, `..` or a valid name.
- **Resolution** walks the components from `/` or the working directory. It returns one of: an existing entry, a *new path* (parent plus new name), `not a directory`, or `no such file or directory`. Each command then decides whether a new path is allowed.
- **`mv`/`cp` checks:**
  - "into own subtree" walks up from the target directory looking for the source.
  - "busy" for `rm -r` walks up from the working directory looking for the directory being removed.
- **Output** goes through a large buffer that is flushed when full, since `find` can print many long lines.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct Node {
    char name[33];
    char dir;
    long long size;
    struct Node *parent;
    struct Node **ch;
    int n, cap;
} Node;

static Node *root, *cwd;

/* output buffer */
static char obuf[1 << 16];
static int olen = 0;
static void oflush(void) { fwrite(obuf, 1, olen, stdout); olen = 0; }
static void owrite(const char *s, int n) {
    while (n > 0) {
        int sp = (int)sizeof(obuf) - olen;
        if (sp == 0) { oflush(); continue; }
        int k = n < sp ? n : sp;
        memcpy(obuf + olen, s, k); olen += k; s += k; n -= k;
    }
}
static void ostr(const char *s) { owrite(s, (int)strlen(s)); }
static void oll(long long v) { char b[32]; int k = sprintf(b, "%lld", v); owrite(b, k); }

static void err(const char *cmd, const char *r) { ostr("error: "); ostr(cmd); ostr(": "); ostr(r); ostr("\n"); }

static Node *newnode(const char *name, int dir, long long size) {
    Node *x = calloc(1, sizeof(Node));
    strcpy(x->name, name); x->dir = (char)dir; x->size = size;
    return x;
}

static Node *lookup(Node *d, const char *name, int *pos) {
    int lo = 0, hi = d->n;
    while (lo < hi) {
        int m = (lo + hi) / 2;
        int c = strcmp(d->ch[m]->name, name);
        if (c == 0) { if (pos) *pos = m; return d->ch[m]; }
        if (c < 0) lo = m + 1; else hi = m;
    }
    if (pos) *pos = lo;
    return NULL;
}

static void insertChild(Node *d, Node *c) {
    int pos;
    lookup(d, c->name, &pos);
    if (d->n == d->cap) {
        d->cap = d->cap ? d->cap * 2 : 4;
        d->ch = realloc(d->ch, sizeof(Node *) * d->cap);
    }
    memmove(d->ch + pos + 1, d->ch + pos, sizeof(Node *) * (d->n - pos));
    d->ch[pos] = c; d->n++;
    c->parent = d;
}

static void detach(Node *c) {
    Node *d = c->parent;
    int pos;
    lookup(d, c->name, &pos);
    memmove(d->ch + pos, d->ch + pos + 1, sizeof(Node *) * (d->n - pos - 1));
    d->n--;
    c->parent = NULL;
}

static void freeTree(Node *x) {
    for (int i = 0; i < x->n; i++) freeTree(x->ch[i]);
    free(x->ch); free(x);
}

static Node *copyTree(Node *x, const char *name) {
    Node *y = newnode(name, x->dir, x->size);
    if (x->n) {
        y->cap = x->n; y->n = x->n;
        y->ch = malloc(sizeof(Node *) * x->n);
        for (int i = 0; i < x->n; i++) {
            y->ch[i] = copyTree(x->ch[i], x->ch[i]->name);
            y->ch[i]->parent = y;
        }
    }
    return y;
}

static int isAncOrSelf(Node *a, Node *b) {
    while (b) { if (b == a) return 1; b = b->parent; }
    return 0;
}

typedef struct {
    char buf[4200];
    int abs, trailing, n;
    char *comp[2100];
} Path;

static int validName(const char *s) {
    int len = (int)strlen(s);
    if (len < 1 || len > 32) return 0;
    if (s[0] == '-') return 0;
    if (!strcmp(s, ".") || !strcmp(s, "..")) return 0;
    for (int i = 0; i < len; i++) {
        char c = s[i];
        if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '.' || c == '_' || c == '-')) return 0;
    }
    return 1;
}

static int parsePath(const char *tok, Path *p) {
    int L = (int)strlen(tok);
    memcpy(p->buf, tok, L + 1);
    p->abs = tok[0] == '/';
    p->trailing = L > 0 && tok[L - 1] == '/';
    p->n = 0;
    char *s = p->buf;
    int i = 0;
    while (i < L) {
        if (s[i] == '/') { s[i] = 0; i++; continue; }
        int j = i;
        while (j < L && s[j] != '/') j++;
        s[j] = 0;
        p->comp[p->n++] = s + i;
        i = j + 1;
    }
    for (int k = 0; k < p->n; k++) {
        char *c = p->comp[k];
        if (!strcmp(c, ".") || !strcmp(c, "..")) continue;
        if (!validName(c)) return 0;
    }
    return 1;
}

enum { R_OK, R_NEW, R_ENOTDIR, R_ENOENT };
typedef struct { Node *node; Node *parent; char *name; } Res;

static int resolve(Path *p, Res *r) {
    Node *cur = p->abs ? root : cwd;
    for (int i = 0; i < p->n; i++) {
        if (!cur->dir) return R_ENOTDIR;
        char *c = p->comp[i];
        if (!strcmp(c, ".")) continue;
        if (!strcmp(c, "..")) { cur = cur->parent ? cur->parent : root; continue; }
        Node *ch = lookup(cur, c, NULL);
        if (!ch) {
            if (i == p->n - 1) { r->parent = cur; r->name = c; return R_NEW; }
            return R_ENOENT;
        }
        cur = ch;
    }
    if (p->trailing && !cur->dir) return R_ENOTDIR;
    r->node = cur;
    return R_OK;
}

static const char *rerr(int code) {
    return code == R_ENOTDIR ? "not a directory" : "no such file or directory";
}

static void printAbs(Node *x, int dirSlash) {
    if (x == root) { ostr("/"); return; }
    Node *st[256]; int k = 0;
    while (x != root) { st[k++] = x; x = x->parent; }
    for (int i = k - 1; i >= 0; i--) { ostr("/"); ostr(st[i]->name); }
    if (dirSlash) ostr("/");
}

static char fbuf[16384];
static void findRec(Node *x, int len) {
    owrite(fbuf, len);
    if (x->dir && x != root) ostr("/");
    ostr("\n");
    for (int i = 0; i < x->n; i++) {
        Node *c = x->ch[i];
        int b = len;
        if (x != root) fbuf[b++] = '/';
        int nl = (int)strlen(c->name);
        memcpy(fbuf + b, c->name, nl);
        findRec(c, b + nl);
    }
}

static long long du(Node *x) {
    if (!x->dir) return x->size;
    long long s = 0;
    for (int i = 0; i < x->n; i++) s += du(x->ch[i]);
    return s;
}

static Path P1, P2;
static char line[8192];
static char *tok[4200];

int main(void) {
    root = newnode("", 1, 0);
    cwd = root;
    while (fgets(line, sizeof(line), stdin)) {
        int nt = 0;
        char *s = line;
        while (*s) {
            while (*s == ' ' || *s == '\t' || *s == '\n' || *s == '\r') s++;
            if (!*s) break;
            tok[nt++] = s;
            while (*s && *s != ' ' && *s != '\t' && *s != '\n' && *s != '\r') s++;
            if (*s) { *s = 0; s++; }
        }
        if (nt == 0) continue;
        char *cmd = tok[0];
        static const char *names[] = {"pwd", "cd", "mkdir", "touch", "rm", "mv", "cp", "ls", "du", "find"};
        int id = -1;
        for (int i = 0; i < 10; i++) if (!strcmp(cmd, names[i])) id = i;
        if (id < 0) { err(cmd, "unknown command"); continue; }
        int opt = 0;
        char **args = tok + 1;
        int na = nt - 1;
        if (na >= 1) {
            if (id == 2 && !strcmp(args[0], "-p")) opt = 1;
            if ((id == 4 || id == 6) && !strcmp(args[0], "-r")) opt = 1;
        }
        if (opt) { args++; na--; }
        int ok;
        switch (id) {
            case 0: ok = na == 0; break;
            case 1: case 2: case 4: ok = na == 1; break;
            case 3: case 5: case 6: ok = na == 2; break;
            default: ok = na <= 1;
        }
        if (!ok) { err(cmd, "usage"); continue; }
        /* validity */
        int bad = 0;
        long long size = 0;
        if (id == 3) {
            if (!parsePath(args[0], &P1)) { err(cmd, "invalid path"); continue; }
            char *z = args[1];
            int L = (int)strlen(z);
            if (L < 1 || L > 10) bad = 1;
            for (int i = 0; i < L && !bad; i++) if (z[i] < '0' || z[i] > '9') bad = 1;
            if (!bad) { for (int i = 0; i < L; i++) size = size * 10 + (z[i] - '0'); if (size > 1000000000LL) bad = 1; }
            if (bad) { err(cmd, "invalid size"); continue; }
        } else if (id != 0) {
            if (na >= 1 && !parsePath(args[0], &P1)) { err(cmd, "invalid path"); continue; }
            if (na == 0) parsePath(".", &P1);
            if (na >= 2 && !parsePath(args[1], &P2)) { err(cmd, "invalid path"); continue; }
        }
        Res r;
        int rc;
        switch (id) {
        case 0:
            printAbs(cwd, 0); ostr("\n");
            break;
        case 1:
            rc = resolve(&P1, &r);
            if (rc == R_NEW) rc = R_ENOENT;
            if (rc != R_OK) { err(cmd, rerr(rc)); break; }
            if (!r.node->dir) { err(cmd, "not a directory"); break; }
            cwd = r.node;
            break;
        case 2:
            if (!opt) {
                rc = resolve(&P1, &r);
                if (rc == R_OK) { err(cmd, "already exists"); break; }
                if (rc != R_NEW) { err(cmd, rerr(rc)); break; }
                insertChild(r.parent, newnode(r.name, 1, 0));
            } else {
                Node *cur = P1.abs ? root : cwd;
                int e = 0;
                for (int i = 0; i < P1.n; i++) {
                    char *c = P1.comp[i];
                    if (!strcmp(c, ".")) continue;
                    if (!strcmp(c, "..")) { cur = cur->parent ? cur->parent : root; continue; }
                    Node *ch = lookup(cur, c, NULL);
                    if (!ch) { ch = newnode(c, 1, 0); insertChild(cur, ch); }
                    else if (!ch->dir) { e = 1; break; }
                    cur = ch;
                }
                if (e) err(cmd, "not a directory");
            }
            break;
        case 3:
            rc = resolve(&P1, &r);
            if (rc == R_NEW && P1.trailing) rc = R_ENOENT;
            if (rc == R_NEW) { insertChild(r.parent, newnode(r.name, 0, size)); break; }
            if (rc != R_OK) { err(cmd, rerr(rc)); break; }
            if (r.node->dir) { err(cmd, "is a directory"); break; }
            r.node->size = size;
            break;
        case 4:
            rc = resolve(&P1, &r);
            if (rc == R_NEW) rc = R_ENOENT;
            if (rc != R_OK) { err(cmd, rerr(rc)); break; }
            if (!opt) {
                if (r.node->dir) { err(cmd, "is a directory"); break; }
                detach(r.node); freeTree(r.node);
            } else {
                if (r.node->dir && isAncOrSelf(r.node, cwd)) { err(cmd, "busy"); break; }
                detach(r.node); freeTree(r.node);
            }
            break;
        case 5: case 6: {
            rc = resolve(&P1, &r);
            if (rc == R_NEW) rc = R_ENOENT;
            if (rc != R_OK) { err(cmd, rerr(rc)); break; }
            Node *src = r.node;
            if (id == 6 && !opt && src->dir) { err(cmd, "is a directory"); break; }
            Res d;
            rc = resolve(&P2, &d);
            if (rc == R_NEW && P2.trailing) rc = R_ENOENT;
            Node *T; char N[64];
            if (rc == R_NEW) { T = d.parent; strcpy(N, d.name); }
            else if (rc != R_OK) { err(cmd, rerr(rc)); break; }
            else if (d.node->dir) { T = d.node; strcpy(N, src->name); }
            else { T = d.node->parent; strcpy(N, d.node->name); }
            if (src->dir && isAncOrSelf(src, T)) { err(cmd, "into own subtree"); break; }
            Node *ex = lookup(T, N, NULL);
            if (ex) {
                if (ex == src) break;
                if (ex->dir || src->dir) { err(cmd, "already exists"); break; }
                detach(ex); freeTree(ex);
            }
            if (id == 5) {
                detach(src);
                strcpy(src->name, N);
                insertChild(T, src);
            } else {
                Node *cp = copyTree(src, N);
                insertChild(T, cp);
            }
            break;
        }
        case 7: case 8: case 9:
            rc = resolve(&P1, &r);
            if (rc == R_NEW) rc = R_ENOENT;
            if (rc != R_OK) { err(cmd, rerr(rc)); break; }
            if (id == 7) {
                Node *x = r.node;
                if (x->dir) {
                    for (int i = 0; i < x->n; i++) {
                        Node *c = x->ch[i];
                        ostr(c->name);
                        if (c->dir) ostr("/\n");
                        else { ostr(" "); oll(c->size); ostr("\n"); }
                    }
                } else {
                    ostr(x->name); ostr(" "); oll(x->size); ostr("\n");
                }
            } else if (id == 8) {
                oll(du(r.node)); ostr("\n");
            } else {
                Node *x = r.node;
                int len;
                if (x == root) { fbuf[0] = '/'; len = 1; }
                else {
                    Node *st[256]; int k = 0;
                    Node *y = x;
                    while (y != root) { st[k++] = y; y = y->parent; }
                    len = 0;
                    for (int i = k - 1; i >= 0; i--) {
                        fbuf[len++] = '/';
                        int nl = (int)strlen(st[i]->name);
                        memcpy(fbuf + len, st[i]->name, nl); len += nl;
                    }
                }
                findRec(x, len);
            }
            break;
        }
    }
    oflush();
    return 0;
}
```