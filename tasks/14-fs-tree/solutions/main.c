#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct Node {
    char name[33];
    int isdir;
    long long sum;          /* file: size; dir: total size of files below */
    struct Node *parent;
    struct Node **ch;
    int nch, cap;
} Node;

static Node *root, *cwd;

/* ---------- output ---------- */
static char *obuf;
static size_t olen, ocap;
static void outn(const char *s, size_t n) {
    if (olen + n + 1 > ocap) {
        while (olen + n + 1 > ocap) ocap = ocap ? ocap * 2 : 1 << 16;
        obuf = realloc(obuf, ocap);
        if (!obuf) exit(1);
    }
    memcpy(obuf + olen, s, n);
    olen += n;
}
static void outs(const char *s) { outn(s, strlen(s)); }
static void outc(char c) { outn(&c, 1); }
static void outll(long long v) {
    char b[32];
    int n = snprintf(b, sizeof b, "%lld", v);
    outn(b, (size_t)n);
}

enum { E_OK = 0, E_NOTDIR, E_NOENT, E_EXISTS, E_ISDIR, E_BUSY, E_OWN };
static const char *emsg[] = {"", "not a directory", "no such file or directory",
                             "already exists", "is a directory", "busy", "into own subtree"};

static void err(const char *cmd, const char *reason) {
    outs("error: ");
    outs(cmd);
    outs(": ");
    outs(reason);
    outc('\n');
}

/* ---------- tree helpers ---------- */
static Node *newnode(const char *name, int isdir, Node *parent) {
    Node *n = calloc(1, sizeof(Node));
    if (!n) exit(1);
    strcpy(n->name, name);
    n->isdir = isdir;
    n->parent = parent;
    return n;
}

/* returns index if found, else -(insertion point)-1 */
static int child_search(Node *d, const char *name) {
    int lo = 0, hi = d->nch - 1;
    while (lo <= hi) {
        int mid = (lo + hi) / 2;
        int c = strcmp(d->ch[mid]->name, name);
        if (c == 0) return mid;
        if (c < 0) lo = mid + 1; else hi = mid - 1;
    }
    return -lo - 1;
}
static Node *child_find(Node *d, const char *name) {
    int i = child_search(d, name);
    return i >= 0 ? d->ch[i] : NULL;
}
static void child_insert(Node *d, Node *n) {
    int i = child_search(d, n->name);
    i = -i - 1;
    if (d->nch == d->cap) {
        d->cap = d->cap ? d->cap * 2 : 4;
        d->ch = realloc(d->ch, sizeof(Node *) * (size_t)d->cap);
        if (!d->ch) exit(1);
    }
    memmove(d->ch + i + 1, d->ch + i, sizeof(Node *) * (size_t)(d->nch - i));
    d->ch[i] = n;
    d->nch++;
    n->parent = d;
}
static void child_remove(Node *d, Node *n) {
    int i = child_search(d, n->name);
    memmove(d->ch + i, d->ch + i + 1, sizeof(Node *) * (size_t)(d->nch - i - 1));
    d->nch--;
}
static void add_up(Node *from, long long delta) {
    for (Node *p = from; p; p = p->parent) p->sum += delta;
}
static void free_tree(Node *n) {
    for (int i = 0; i < n->nch; i++) free_tree(n->ch[i]);
    free(n->ch);
    free(n);
}
static Node *copy_tree(Node *s, Node *parent, const char *name) {
    Node *c = newnode(name, s->isdir, parent);
    c->sum = s->sum;
    if (s->nch) {
        c->cap = s->nch;
        c->nch = s->nch;
        c->ch = malloc(sizeof(Node *) * (size_t)s->nch);
        if (!c->ch) exit(1);
        for (int i = 0; i < s->nch; i++) c->ch[i] = copy_tree(s->ch[i], c, s->ch[i]->name);
    }
    return c;
}
/* detach n from its parent (n != root) and free it */
static void remove_node(Node *n) {
    Node *p = n->parent;
    child_remove(p, n);
    add_up(p, -n->sum);
    free_tree(n);
}
static int is_desc_or_self(Node *t, Node *s) { /* is t == s or below s */
    for (Node *p = t; p; p = p->parent)
        if (p == s) return 1;
    return 0;
}

/* ---------- names / paths ---------- */
static int is_name(const char *s) {
    size_t n = strlen(s);
    if (n < 1 || n > 32) return 0;
    if (s[0] == '-') return 0;
    if (!strcmp(s, ".") || !strcmp(s, "..")) return 0;
    for (size_t i = 0; i < n; i++) {
        char c = s[i];
        if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
              c == '.' || c == '_' || c == '-'))
            return 0;
    }
    return 1;
}

#define MAXC 4096
static char pbuf[8192];
static char *comps[MAXC];

static int split(const char *path) {
    size_t L = strlen(path);
    if (L >= sizeof pbuf) L = sizeof pbuf - 1;
    memcpy(pbuf, path, L);
    pbuf[L] = 0;
    int n = 0;
    char *p = pbuf;
    while (*p) {
        while (*p == '/') *p++ = 0;
        if (!*p) break;
        comps[n++] = p;
        while (*p && *p != '/') p++;
    }
    return n;
}
static int valid_path(const char *path) {
    int n = split(path);
    for (int i = 0; i < n; i++) {
        if (!strcmp(comps[i], ".") || !strcmp(comps[i], "..")) continue;
        if (!is_name(comps[i])) return 0;
    }
    return 1;
}

typedef struct {
    Node *node;     /* existing entry, or NULL for a new path */
    Node *parent;   /* for new path */
    char newname[33];
} Res;

/* acceptNew: 0 = no new paths; 1 = new path ok but not with trailing '/'; 2 = also with '/' */
static int resolve(const char *path, int acceptNew, Res *r) {
    size_t L = strlen(path);
    int trailing = L > 0 && path[L - 1] == '/';
    int n = split(path);
    Node *cur = (path[0] == '/') ? root : cwd;
    r->node = NULL;
    r->parent = NULL;
    r->newname[0] = 0;
    for (int i = 0; i < n; i++) {
        const char *c = comps[i];
        if (!cur->isdir) return E_NOTDIR;
        if (!strcmp(c, ".")) continue;
        if (!strcmp(c, "..")) {
            if (cur->parent) cur = cur->parent;
            continue;
        }
        Node *ch = child_find(cur, c);
        if (!ch) {
            if (i == n - 1 && acceptNew) {
                if (trailing && acceptNew < 2) return E_NOENT;
                r->parent = cur;
                strcpy(r->newname, c);
                return E_OK;
            }
            return E_NOENT;
        }
        cur = ch;
    }
    if (trailing && !cur->isdir) return E_NOTDIR;
    r->node = cur;
    return E_OK;
}

static char apbuf[8192];
static size_t abs_path(Node *n, char *buf) { /* writes path without trailing '/', root -> "" */
    Node *stack[256];
    int k = 0;
    for (Node *p = n; p->parent; p = p->parent) stack[k++] = p;
    size_t len = 0;
    while (k > 0) {
        Node *p = stack[--k];
        buf[len++] = '/';
        size_t l = strlen(p->name);
        memcpy(buf + len, p->name, l);
        len += l;
    }
    buf[len] = 0;
    return len;
}

static void find_rec(Node *n, char *buf, size_t len) {
    if (len == 0) outs("/");
    else {
        outn(buf, len);
        if (n->isdir) outc('/');
    }
    outc('\n');
    for (int i = 0; i < n->nch; i++) {
        Node *c = n->ch[i];
        size_t l = strlen(c->name);
        buf[len] = '/';
        memcpy(buf + len + 1, c->name, l);
        find_rec(c, buf, len + 1 + l);
    }
}

/* ---------- commands ---------- */
enum { C_PWD, C_CD, C_MKDIR, C_TOUCH, C_RM, C_MV, C_CP, C_LS, C_DU, C_FIND, C_N };
static const char *cnames[C_N] = {"pwd", "cd", "mkdir", "touch", "rm", "mv", "cp", "ls", "du", "find"};

static int parse_size(const char *s, long long *v) {
    size_t n = strlen(s);
    if (n < 1 || n > 10) return 0;
    long long x = 0;
    for (size_t i = 0; i < n; i++) {
        if (s[i] < '0' || s[i] > '9') return 0;
        x = x * 10 + (s[i] - '0');
    }
    if (x > 1000000000LL) return 0;
    *v = x;
    return 1;
}

static void run(char **tok, int ntok) {
    const char *cmd = tok[0];
    int which = -1;
    for (int i = 0; i < C_N; i++)
        if (!strcmp(cmd, cnames[i])) { which = i; break; }
    if (which < 0) { err(cmd, "unknown command"); return; }
    char **args = tok + 1;
    int na = ntok - 1;
    int opt = 0;
    if (na >= 1 && ((which == C_MKDIR && !strcmp(args[0], "-p")) ||
                    ((which == C_RM || which == C_CP) && !strcmp(args[0], "-r")))) {
        opt = 1;
        args++;
        na--;
    }
    int ok;
    switch (which) {
        case C_PWD: ok = na == 0; break;
        case C_CD: case C_MKDIR: case C_RM: ok = na == 1; break;
        case C_TOUCH: case C_MV: case C_CP: ok = na == 2; break;
        default: ok = na <= 1; break;
    }
    if (!ok) { err(cmd, "usage"); return; }
    long long size = 0;
    for (int i = 0; i < na; i++) {
        if (which == C_TOUCH && i == 1) {
            if (!parse_size(args[i], &size)) { err(cmd, "invalid size"); return; }
        } else if (!valid_path(args[i])) {
            err(cmd, "invalid path");
            return;
        }
    }
    Res r;
    int e;
    switch (which) {
        case C_PWD: {
            size_t l = abs_path(cwd, apbuf);
            if (l == 0) outs("/"); else outn(apbuf, l);
            outc('\n');
            break;
        }
        case C_CD:
            e = resolve(args[0], 0, &r);
            if (e) { err(cmd, emsg[e]); return; }
            if (!r.node->isdir) { err(cmd, emsg[E_NOTDIR]); return; }
            cwd = r.node;
            break;
        case C_MKDIR:
            if (!opt) {
                e = resolve(args[0], 2, &r);
                if (e) { err(cmd, emsg[e]); return; }
                if (r.node) { err(cmd, emsg[E_EXISTS]); return; }
                child_insert(r.parent, newnode(r.newname, 1, r.parent));
            } else {
                const char *path = args[0];
                int n = split(path);
                Node *cur = (path[0] == '/') ? root : cwd;
                for (int i = 0; i < n; i++) {
                    const char *c = comps[i];
                    if (!strcmp(c, ".")) continue;
                    if (!strcmp(c, "..")) { if (cur->parent) cur = cur->parent; continue; }
                    Node *ch = child_find(cur, c);
                    if (!ch) {
                        ch = newnode(c, 1, cur);
                        child_insert(cur, ch);
                    } else if (!ch->isdir) {
                        err(cmd, emsg[E_NOTDIR]);
                        return;
                    }
                    cur = ch;
                }
            }
            break;
        case C_TOUCH:
            e = resolve(args[0], 1, &r);
            if (e) { err(cmd, emsg[e]); return; }
            if (r.node) {
                if (r.node->isdir) { err(cmd, emsg[E_ISDIR]); return; }
                long long d = size - r.node->sum;
                r.node->sum = size;
                add_up(r.node->parent, d);
            } else {
                Node *f = newnode(r.newname, 0, r.parent);
                f->sum = size;
                child_insert(r.parent, f);
                add_up(r.parent, size);
            }
            break;
        case C_RM:
            e = resolve(args[0], 0, &r);
            if (e) { err(cmd, emsg[e]); return; }
            if (!opt) {
                if (r.node->isdir) { err(cmd, emsg[E_ISDIR]); return; }
                remove_node(r.node);
            } else {
                if (r.node->isdir && is_desc_or_self(cwd, r.node)) { err(cmd, emsg[E_BUSY]); return; }
                remove_node(r.node);
            }
            break;
        case C_MV:
        case C_CP: {
            e = resolve(args[0], 0, &r);
            if (e) { err(cmd, emsg[e]); return; }
            Node *src = r.node;
            if (which == C_CP && !opt && src->isdir) { err(cmd, emsg[E_ISDIR]); return; }
            Res d;
            e = resolve(args[1], 1, &d);
            if (e) { err(cmd, emsg[e]); return; }
            Node *T;
            const char *N;
            if (d.node && d.node->isdir) { T = d.node; N = src->name; }
            else if (d.node) { T = d.node->parent; N = d.node->name; }
            else { T = d.parent; N = d.newname; }
            if (src->isdir && is_desc_or_self(T, src)) { err(cmd, emsg[E_OWN]); return; }
            char nm[33];
            strcpy(nm, N);
            Node *ex = child_find(T, nm);
            if (ex) {
                if (ex == src) return;
                if (ex->isdir || src->isdir) { err(cmd, emsg[E_EXISTS]); return; }
            }
            if (which == C_MV) {
                Node *op = src->parent;
                child_remove(op, src);
                add_up(op, -src->sum);
                if (ex) remove_node(ex);
                strcpy(src->name, nm);
                child_insert(T, src);
                add_up(T, src->sum);
            } else {
                Node *c = copy_tree(src, T, nm);
                if (ex) remove_node(ex);
                child_insert(T, c);
                add_up(T, c->sum);
            }
            break;
        }
        case C_LS:
            e = resolve(na ? args[0] : ".", 0, &r);
            if (e) { err(cmd, emsg[e]); return; }
            if (r.node->isdir) {
                for (int i = 0; i < r.node->nch; i++) {
                    Node *c = r.node->ch[i];
                    outs(c->name);
                    if (c->isdir) outc('/');
                    else { outc(' '); outll(c->sum); }
                    outc('\n');
                }
            } else {
                outs(r.node->name);
                outc(' ');
                outll(r.node->sum);
                outc('\n');
            }
            break;
        case C_DU:
            e = resolve(na ? args[0] : ".", 0, &r);
            if (e) { err(cmd, emsg[e]); return; }
            outll(r.node->sum);
            outc('\n');
            break;
        case C_FIND: {
            e = resolve(na ? args[0] : ".", 0, &r);
            if (e) { err(cmd, emsg[e]); return; }
            size_t l = abs_path(r.node, apbuf);
            find_rec(r.node, apbuf, l);
            break;
        }
    }
}

int main(void) {
    size_t cap = 1 << 20, len = 0;
    char *in = malloc(cap);
    if (!in) return 1;
    size_t k;
    while ((k = fread(in + len, 1, cap - len - 1, stdin)) > 0) {
        len += k;
        if (cap - len - 1 == 0) {
            cap *= 2;
            in = realloc(in, cap);
            if (!in) return 1;
        }
    }
    in[len] = 0;

    root = newnode("", 1, NULL);
    cwd = root;

    static char *tok[8192];
    char *p = in;
    while (*p) {
        char *line = p;
        while (*p && *p != '\n') p++;
        if (*p) *p++ = 0;
        int nt = 0;
        char *q = line;
        while (*q) {
            while (*q == ' ' || *q == '\t') *q++ = 0;
            if (!*q) break;
            if (nt < 8192) tok[nt++] = q;
            while (*q && *q != ' ' && *q != '\t') q++;
        }
        if (nt == 0) continue;
        run(tok, nt);
    }
    fwrite(obuf, 1, olen, stdout);
    return 0;
}
