```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct Node Node;
struct Node {
    char name[40];
    int is_dir;
    long long size;
    Node *parent;
    Node **kids;
    int nk, cap;
};

static Node *root, *cwd;

typedef struct {
    char buf[4104];
    char *comps[2100];
    int n;
    int abs;
    int trailing;
} Path;

enum { R_OK, R_NEW, R_ERR };

typedef struct {
    int kind;
    Node *node;
    Node *parent;
    const char *name;
    const char *err;
} Res;

static Node *new_node(const char *name, int is_dir, long long size, Node *parent) {
    Node *n = calloc(1, sizeof(Node));
    strcpy(n->name, name);
    n->is_dir = is_dir;
    n->size = size;
    n->parent = parent;
    return n;
}

static int lower_bound(Node *d, const char *name) {
    int lo = 0, hi = d->nk;
    while (lo < hi) {
        int mid = (lo + hi) / 2;
        if (strcmp(d->kids[mid]->name, name) < 0) lo = mid + 1;
        else hi = mid;
    }
    return lo;
}

static Node *find_child(Node *d, const char *name) {
    int i = lower_bound(d, name);
    if (i < d->nk && strcmp(d->kids[i]->name, name) == 0) return d->kids[i];
    return NULL;
}

static void insert_child(Node *d, Node *c) {
    if (d->nk == d->cap) {
        d->cap = d->cap ? d->cap * 2 : 4;
        d->kids = realloc(d->kids, (size_t)d->cap * sizeof(Node *));
    }
    int i = lower_bound(d, c->name);
    memmove(&d->kids[i + 1], &d->kids[i], (size_t)(d->nk - i) * sizeof(Node *));
    d->kids[i] = c;
    d->nk++;
    c->parent = d;
}

static void remove_child(Node *d, Node *c) {
    int i = lower_bound(d, c->name);
    memmove(&d->kids[i], &d->kids[i + 1], (size_t)(d->nk - i - 1) * sizeof(Node *));
    d->nk--;
}

static void free_tree(Node *n) {
    for (int i = 0; i < n->nk; i++) free_tree(n->kids[i]);
    free(n->kids);
    free(n);
}

static Node *copy_tree(Node *s, const char *name, Node *parent) {
    Node *c = new_node(name, s->is_dir, s->size, parent);
    if (s->is_dir) {
        c->nk = s->nk;
        c->cap = s->nk;
        if (s->nk > 0) c->kids = malloc((size_t)s->nk * sizeof(Node *));
        for (int i = 0; i < s->nk; i++) {
            c->kids[i] = copy_tree(s->kids[i], s->kids[i]->name, c);
        }
    }
    return c;
}

static int get_abs(Node *n, char *buf) {
    Node *st[256];
    int d = 0;
    while (n != root) {
        st[d++] = n;
        n = n->parent;
    }
    int len = 0;
    for (int i = d - 1; i >= 0; i--) {
        buf[len++] = '/';
        int l = (int)strlen(st[i]->name);
        memcpy(buf + len, st[i]->name, (size_t)l);
        len += l;
    }
    buf[len] = 0;
    return len;
}

static void parse_path(const char *s, Path *p) {
    size_t len = strlen(s);
    memcpy(p->buf, s, len + 1);
    p->abs = (s[0] == '/');
    p->trailing = (len > 0 && s[len - 1] == '/');
    p->n = 0;
    size_t i = 0;
    while (i < len) {
        if (p->buf[i] == '/') {
            p->buf[i] = 0;
            i++;
            continue;
        }
        p->comps[p->n++] = p->buf + i;
        while (i < len && p->buf[i] != '/') i++;
    }
}

static int valid_name(const char *c) {
    if (!strcmp(c, ".") || !strcmp(c, "..")) return 1;
    size_t L = strlen(c);
    if (L < 1 || L > 32 || c[0] == '-') return 0;
    for (size_t i = 0; i < L; i++) {
        unsigned char ch = (unsigned char)c[i];
        if ((ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9') ||
            ch == '.' || ch == '_' || ch == '-')
            continue;
        return 0;
    }
    return 1;
}

static int valid_path(const Path *p) {
    for (int i = 0; i < p->n; i++)
        if (!valid_name(p->comps[i])) return 0;
    return 1;
}

static int parse_size(const char *s, long long *out) {
    size_t len = strlen(s);
    if (len < 1 || len > 10) return 0;
    long long v = 0;
    for (size_t i = 0; i < len; i++) {
        if (s[i] < '0' || s[i] > '9') return 0;
        v = v * 10 + (s[i] - '0');
    }
    if (v > 1000000000LL) return 0;
    *out = v;
    return 1;
}

static Res errr(const char *msg) {
    Res r;
    r.kind = R_ERR;
    r.node = NULL;
    r.parent = NULL;
    r.name = NULL;
    r.err = msg;
    return r;
}

static Res resolve(const Path *p, int allow_new, int allow_new_trailing) {
    Res r;
    r.kind = R_OK;
    r.node = NULL;
    r.parent = NULL;
    r.name = NULL;
    r.err = NULL;
    Node *cur = p->abs ? root : cwd;
    for (int i = 0; i < p->n; i++) {
        if (!cur->is_dir) return errr("not a directory");
        const char *c = p->comps[i];
        if (!strcmp(c, ".")) continue;
        if (!strcmp(c, "..")) {
            cur = cur->parent;
            continue;
        }
        Node *ch = find_child(cur, c);
        if (ch) {
            cur = ch;
            continue;
        }
        if (allow_new && i == p->n - 1) {
            if (p->trailing && !allow_new_trailing) return errr("no such file or directory");
            r.kind = R_NEW;
            r.parent = cur;
            r.name = c;
            return r;
        }
        return errr("no such file or directory");
    }
    if (p->trailing && !cur->is_dir) return errr("not a directory");
    r.kind = R_OK;
    r.node = cur;
    return r;
}

static void bad(const char *cmd, const char *reason) {
    printf("error: %s: %s\n", cmd, reason);
}

static void cmd_pwd(const char *cmd, int na, char **a) {
    (void)a;
    if (na != 0) { bad(cmd, "usage"); return; }
    static char abuf[8192];
    int len = get_abs(cwd, abuf);
    if (len == 0) printf("/\n");
    else printf("%s\n", abuf);
}

static void cmd_cd(const char *cmd, int na, char **a) {
    if (na != 1) { bad(cmd, "usage"); return; }
    static Path p;
    parse_path(a[0], &p);
    if (!valid_path(&p)) { bad(cmd, "invalid path"); return; }
    Res r = resolve(&p, 0, 0);
    if (r.kind == R_ERR) { bad(cmd, r.err); return; }
    if (!r.node->is_dir) { bad(cmd, "not a directory"); return; }
    cwd = r.node;
}

static void mkdir_p(const char *cmd, const Path *p) {
    Node *cur = p->abs ? root : cwd;
    for (int i = 0; i < p->n; i++) {
        const char *c = p->comps[i];
        if (!strcmp(c, ".")) continue;
        if (!strcmp(c, "..")) {
            cur = cur->parent;
            continue;
        }
        Node *ch = find_child(cur, c);
        if (ch) {
            if (!ch->is_dir) { bad(cmd, "not a directory"); return; }
            cur = ch;
        } else {
            ch = new_node(c, 1, 0, NULL);
            insert_child(cur, ch);
            cur = ch;
        }
    }
}

static void cmd_mkdir(const char *cmd, int na, char **a) {
    int opt = 0;
    if (na > 0 && !strcmp(a[0], "-p")) { opt = 1; a++; na--; }
    if (na != 1) { bad(cmd, "usage"); return; }
    static Path p;
    parse_path(a[0], &p);
    if (!valid_path(&p)) { bad(cmd, "invalid path"); return; }
    if (opt) {
        mkdir_p(cmd, &p);
        return;
    }
    Res r = resolve(&p, 1, 1);
    if (r.kind == R_ERR) { bad(cmd, r.err); return; }
    if (r.kind == R_NEW) {
        Node *d = new_node(r.name, 1, 0, NULL);
        insert_child(r.parent, d);
    } else {
        bad(cmd, "already exists");
    }
}

static void cmd_touch(const char *cmd, int na, char **a) {
    if (na != 2) { bad(cmd, "usage"); return; }
    static Path p;
    parse_path(a[0], &p);
    if (!valid_path(&p)) { bad(cmd, "invalid path"); return; }
    long long sz;
    if (!parse_size(a[1], &sz)) { bad(cmd, "invalid size"); return; }
    Res r = resolve(&p, 1, 0);
    if (r.kind == R_ERR) { bad(cmd, r.err); return; }
    if (r.kind == R_NEW) {
        Node *f = new_node(r.name, 0, sz, NULL);
        insert_child(r.parent, f);
    } else {
        if (r.node->is_dir) { bad(cmd, "is a directory"); return; }
        r.node->size = sz;
    }
}

static void cmd_rm(const char *cmd, int opt, int na, char **a) {
    if (na != 1) { bad(cmd, "usage"); return; }
    static Path p;
    parse_path(a[0], &p);
    if (!valid_path(&p)) { bad(cmd, "invalid path"); return; }
    Res r = resolve(&p, 0, 0);
    if (r.kind == R_ERR) { bad(cmd, r.err); return; }
    Node *n = r.node;
    if (!n->is_dir) {
        remove_child(n->parent, n);
        free_tree(n);
        return;
    }
    if (!opt) { bad(cmd, "is a directory"); return; }
    Node *x = cwd;
    while (1) {
        if (x == n) { bad(cmd, "busy"); return; }
        if (x == root) break;
        x = x->parent;
    }
    remove_child(n->parent, n);
    free_tree(n);
}

static void cmd_mvcp(const char *cmd, int is_mv, int na, char **a) {
    int rflag = 0;
    if (!is_mv && na > 0 && !strcmp(a[0], "-r")) { rflag = 1; a++; na--; }
    if (na != 2) { bad(cmd, "usage"); return; }
    static Path ps, pd;
    parse_path(a[0], &ps);
    parse_path(a[1], &pd);
    if (!valid_path(&ps) || !valid_path(&pd)) { bad(cmd, "invalid path"); return; }
    Res rs = resolve(&ps, 0, 0);
    if (rs.kind == R_ERR) { bad(cmd, rs.err); return; }
    Node *S = rs.node;
    if (!is_mv && !rflag && S->is_dir) { bad(cmd, "is a directory"); return; }
    Res rd = resolve(&pd, 1, 0);
    if (rd.kind == R_ERR) { bad(cmd, rd.err); return; }
    Node *T;
    char N[40];
    if (rd.kind == R_OK) {
        if (rd.node->is_dir) {
            T = rd.node;
            strcpy(N, S->name);
        } else {
            T = rd.node->parent;
            strcpy(N, rd.node->name);
        }
    } else {
        T = rd.parent;
        strcpy(N, rd.name);
    }
    if (S->is_dir) {
        Node *x = T;
        while (1) {
            if (x == S) { bad(cmd, "into own subtree"); return; }
            if (x == root) break;
            x = x->parent;
        }
    }
    Node *E = find_child(T, N);
    if (E) {
        if (E == S) return;
        if (E->is_dir || S->is_dir) { bad(cmd, "already exists"); return; }
        remove_child(T, E);
        free_tree(E);
    }
    if (is_mv) {
        remove_child(S->parent, S);
        strcpy(S->name, N);
        insert_child(T, S);
    } else {
        Node *c = copy_tree(S, N, T);
        insert_child(T, c);
    }
}

static void cmd_ls(const char *cmd, int na, char **a) {
    if (na > 1) { bad(cmd, "usage"); return; }
    static Path p;
    memset(&p, 0, sizeof(p));
    if (na == 1) {
        parse_path(a[0], &p);
        if (!valid_path(&p)) { bad(cmd, "invalid path"); return; }
    }
    Res r = resolve(&p, 0, 0);
    if (r.kind == R_ERR) { bad(cmd, r.err); return; }
    Node *n = r.node;
    if (n->is_dir) {
        for (int i = 0; i < n->nk; i++) {
            Node *k = n->kids[i];
            if (k->is_dir) printf("%s/\n", k->name);
            else printf("%s %lld\n", k->name, k->size);
        }
    } else {
        printf("%s %lld\n", n->name, n->size);
    }
}

static long long du_sum(Node *n) {
    if (!n->is_dir) return n->size;
    long long s = 0;
    for (int i = 0; i < n->nk; i++) s += du_sum(n->kids[i]);
    return s;
}

static void cmd_du(const char *cmd, int na, char **a) {
    if (na > 1) { bad(cmd, "usage"); return; }
    static Path p;
    memset(&p, 0, sizeof(p));
    if (na == 1) {
        parse_path(a[0], &p);
        if (!valid_path(&p)) { bad(cmd, "invalid path"); return; }
    }
    Res r = resolve(&p, 0, 0);
    if (r.kind == R_ERR) { bad(cmd, r.err); return; }
    printf("%lld\n", du_sum(r.node));
}

static void dfs(Node *n, char *buf, int len) {
    if (len == 0) printf("/\n");
    else printf("%.*s%s\n", len, buf, n->is_dir ? "/" : "");
    for (int i = 0; i < n->nk; i++) {
        Node *c = n->kids[i];
        int l = (int)strlen(c->name);
        buf[len] = '/';
        memcpy(buf + len + 1, c->name, (size_t)l);
        dfs(c, buf, len + 1 + l);
    }
}

static void cmd_find(const char *cmd, int na, char **a) {
    if (na > 1) { bad(cmd, "usage"); return; }
    static Path p;
    memset(&p, 0, sizeof(p));
    if (na == 1) {
        parse_path(a[0], &p);
        if (!valid_path(&p)) { bad(cmd, "invalid path"); return; }
    }
    Res r = resolve(&p, 0, 0);
    if (r.kind == R_ERR) { bad(cmd, r.err); return; }
    static char abuf[8192];
    int len = get_abs(r.node, abuf);
    dfs(r.node, abuf, len);
}

static void dispatch(int nt, char **tok) {
    const char *cmd = tok[0];
    int na = nt - 1;
    char **a = tok + 1;
    if (!strcmp(cmd, "pwd")) cmd_pwd(cmd, na, a);
    else if (!strcmp(cmd, "cd")) cmd_cd(cmd, na, a);
    else if (!strcmp(cmd, "mkdir")) cmd_mkdir(cmd, na, a);
    else if (!strcmp(cmd, "touch")) cmd_touch(cmd, na, a);
    else if (!strcmp(cmd, "rm")) {
        int opt = 0;
        if (na > 0 && !strcmp(a[0], "-r")) { opt = 1; a++; na--; }
        cmd_rm(cmd, opt, na, a);
    }
    else if (!strcmp(cmd, "mv")) cmd_mvcp(cmd, 1, na, a);
    else if (!strcmp(cmd, "cp")) cmd_mvcp(cmd, 0, na, a);
    else if (!strcmp(cmd, "ls")) cmd_ls(cmd, na, a);
    else if (!strcmp(cmd, "du")) cmd_du(cmd, na, a);
    else if (!strcmp(cmd, "find")) cmd_find(cmd, na, a);
    else printf("error: %s: unknown command\n", cmd);
}

int main(void) {
    root = new_node("", 1, 0, NULL);
    root->parent = root;
    cwd = root;
    static char line[16384];
    static char *tok[2100];
    while (fgets(line, sizeof line, stdin)) {
        size_t L = strlen(line);
        while (L > 0 && (line[L - 1] == '\n' || line[L - 1] == '\r')) line[--L] = 0;
        int nt = 0;
        char *p = line;
        while (*p) {
            while (*p == ' ' || *p == '\t') p++;
            if (!*p) break;
            tok[nt++] = p;
            while (*p && *p != ' ' && *p != '\t') p++;
            if (*p) { *p = 0; p++; }
        }
        if (nt == 0) continue;
        dispatch(nt, tok);
    }
    return 0;
}
```