```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct Entry {
    char name[40];
    int is_dir;
    long long size;
    struct Entry *parent;
    struct Entry **ch;
    int nch, cap;
} Entry;

static Entry *root, *cwd;

typedef struct {
    int kind;           /* 0 found, 1 new path, 2 error */
    Entry *e;
    Entry *parent;
    char name[40];
    int trailing;
    const char *err;
} Res;

static Entry *new_entry(const char *name, int is_dir, long long size) {
    Entry *e = calloc(1, sizeof *e);
    strcpy(e->name, name);
    e->is_dir = is_dir;
    e->size = size;
    return e;
}

static int lower_bound(Entry *d, const char *name) {
    int lo = 0, hi = d->nch;
    while (lo < hi) {
        int mid = (lo + hi) / 2;
        if (strcmp(d->ch[mid]->name, name) < 0) lo = mid + 1;
        else hi = mid;
    }
    return lo;
}

static int find_child(Entry *d, const char *name) {
    int lo = lower_bound(d, name);
    if (lo < d->nch && strcmp(d->ch[lo]->name, name) == 0) return lo;
    return -1;
}

static void insert_child(Entry *d, Entry *c) {
    int pos = lower_bound(d, c->name);
    if (d->nch == d->cap) {
        d->cap = d->cap ? d->cap * 2 : 4;
        d->ch = realloc(d->ch, (size_t)d->cap * sizeof(Entry *));
    }
    memmove(&d->ch[pos + 1], &d->ch[pos], (size_t)(d->nch - pos) * sizeof(Entry *));
    d->ch[pos] = c;
    d->nch++;
    c->parent = d;
}

static void remove_child(Entry *d, Entry *c) {
    int idx = find_child(d, c->name);
    memmove(&d->ch[idx], &d->ch[idx + 1], (size_t)(d->nch - idx - 1) * sizeof(Entry *));
    d->nch--;
}

static void free_subtree(Entry *e) {
    for (int i = 0; i < e->nch; i++) free_subtree(e->ch[i]);
    free(e->ch);
    free(e);
}

static Entry *deep_copy(const Entry *src, const char *name) {
    Entry *e = new_entry(name, src->is_dir, src->size);
    for (int i = 0; i < src->nch; i++) {
        Entry *c2 = deep_copy(src->ch[i], src->ch[i]->name);
        insert_child(e, c2);
    }
    return e;
}

static void abs_path(const Entry *e, char *out) {
    if (e == root) { strcpy(out, "/"); return; }
    const Entry *st[256];
    int n = 0;
    for (const Entry *x = e; x != root; x = x->parent) st[n++] = x;
    out[0] = 0;
    for (int i = n - 1; i >= 0; i--) {
        strcat(out, "/");
        strcat(out, st[i]->name);
    }
}

static long long du_rec(const Entry *e) {
    if (!e->is_dir) return e->size;
    long long s = 0;
    for (int i = 0; i < e->nch; i++) s += du_rec(e->ch[i]);
    return s;
}

static void find_rec(const Entry *e, const char *path) {
    if (e->is_dir && e != root) printf("%s/\n", path);
    else printf("%s\n", path);
    if (e->is_dir) {
        for (int i = 0; i < e->nch; i++) {
            const Entry *c = e->ch[i];
            char cp[4200];
            if (e == root) snprintf(cp, sizeof cp, "/%s", c->name);
            else snprintf(cp, sizeof cp, "%s/%s", path, c->name);
            find_rec(c, cp);
        }
    }
}

static int is_sep(char c) {
    return c == ' ' || c == '\t' || c == '\r' || c == '\n';
}

static int valid_char(char c) {
    return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
           c == '.' || c == '_' || c == '-';
}

static int valid_comp(const char *c) {
    if (!strcmp(c, ".") || !strcmp(c, "..")) return 1;
    size_t L = strlen(c);
    if (L < 1 || L > 32) return 0;
    if (c[0] == '-') return 0;
    for (size_t i = 0; i < L; i++)
        if (!valid_char(c[i])) return 0;
    return 1;
}

static int split_path(const char *path, char *buf, char **comps) {
    strcpy(buf, path);
    int n = 0;
    char *p = buf;
    while (*p) {
        if (*p == '/') { p++; continue; }
        comps[n++] = p;
        while (*p && *p != '/') p++;
        if (*p) { *p = 0; p++; }
    }
    return n;
}

static int valid_path(const char *path) {
    char buf[4200];
    char *comps[2200];
    int n = split_path(path, buf, comps);
    for (int i = 0; i < n; i++)
        if (!valid_comp(comps[i])) return 0;
    return 1;
}

static int parse_size(const char *s, long long *out) {
    size_t L = strlen(s);
    if (L < 1 || L > 10) return 0;
    for (size_t i = 0; i < L; i++)
        if (s[i] < '0' || s[i] > '9') return 0;
    long long v = 0;
    for (size_t i = 0; i < L; i++) v = v * 10 + (s[i] - '0');
    if (v > 1000000000LL) return 0;
    *out = v;
    return 1;
}

static Res resolve(const char *path) {
    Res r;
    memset(&r, 0, sizeof r);
    size_t L = strlen(path);
    r.trailing = (L > 0 && path[L - 1] == '/');
    char buf[4200];
    char *comps[2200];
    int n = split_path(path, buf, comps);
    Entry *cur = (path[0] == '/') ? root : cwd;
    for (int i = 0; i < n; i++) {
        if (!cur->is_dir) {
            r.kind = 2; r.err = "not a directory"; return r;
        }
        const char *c = comps[i];
        if (!strcmp(c, ".")) continue;
        if (!strcmp(c, "..")) {
            if (cur->parent) cur = cur->parent;
            continue;
        }
        int idx = find_child(cur, c);
        if (idx >= 0) { cur = cur->ch[idx]; continue; }
        if (i == n - 1) {
            r.kind = 1;
            r.parent = cur;
            strcpy(r.name, c);
            return r;
        }
        r.kind = 2; r.err = "no such file or directory"; return r;
    }
    if (r.trailing && !cur->is_dir) {
        r.kind = 2; r.err = "not a directory"; return r;
    }
    r.kind = 0;
    r.e = cur;
    return r;
}

static void fail(const char *cmd, const char *reason) {
    printf("error: %s: %s\n", cmd, reason);
}

static Entry *get_existing(const char *cmd, const char *path) {
    Res r = resolve(path);
    if (r.kind == 2) { fail(cmd, r.err); return NULL; }
    if (r.kind == 1) { fail(cmd, "no such file or directory"); return NULL; }
    return r.e;
}

static void mkdir_p(const char *path) {
    char buf[4200];
    char *comps[2200];
    int n = split_path(path, buf, comps);
    Entry *cur = (path[0] == '/') ? root : cwd;
    for (int i = 0; i < n; i++) {
        const char *c = comps[i];
        if (!strcmp(c, ".")) continue;
        if (!strcmp(c, "..")) {
            if (cur->parent) cur = cur->parent;
            continue;
        }
        int idx = find_child(cur, c);
        if (idx >= 0) {
            Entry *ch = cur->ch[idx];
            if (!ch->is_dir) { fail("mkdir", "not a directory"); return; }
            cur = ch;
        } else {
            Entry *ne = new_entry(c, 1, 0);
            insert_child(cur, ne);
            cur = ne;
        }
    }
}

static void transfer(const char *cmd, int is_mv, int rec, const char *src, const char *dst) {
    Res rs = resolve(src);
    if (rs.kind == 2) { fail(cmd, rs.err); return; }
    if (rs.kind == 1) { fail(cmd, "no such file or directory"); return; }
    Entry *S = rs.e;
    if (!is_mv && !rec && S->is_dir) { fail(cmd, "is a directory"); return; }

    Res rd = resolve(dst);
    if (rd.kind == 2) { fail(cmd, rd.err); return; }
    Entry *T;
    char N[40];
    if (rd.kind == 1) {
        if (rd.trailing) { fail(cmd, "no such file or directory"); return; }
        T = rd.parent;
        strcpy(N, rd.name);
    } else if (rd.e->is_dir) {
        T = rd.e;
        strcpy(N, S->name);
    } else {
        T = rd.e->parent;
        strcpy(N, rd.e->name);
    }

    if (S->is_dir) {
        for (Entry *a = T; a; a = a->parent) {
            if (a == S) { fail(cmd, "into own subtree"); return; }
        }
    }

    Entry *E = NULL;
    int idx = find_child(T, N);
    if (idx >= 0) {
        E = T->ch[idx];
        if (E == S) return;
        if (E->is_dir || S->is_dir) { fail(cmd, "already exists"); return; }
    }

    if (is_mv) {
        remove_child(S->parent, S);
        if (E) {
            remove_child(T, E);
            free_subtree(E);
        }
        strcpy(S->name, N);
        insert_child(T, S);
    } else {
        if (E) {
            remove_child(T, E);
            free_subtree(E);
        }
        Entry *c = deep_copy(S, N);
        insert_child(T, c);
    }
}

static char line[1 << 16];
static char *toks[8192];

int main(void) {
    root = new_entry("", 1, 0);
    root->parent = NULL;
    cwd = root;

    while (fgets(line, sizeof line, stdin)) {
        int nt = 0;
        char *p = line;
        while (*p) {
            if (is_sep(*p)) { *p = 0; p++; }
            else {
                toks[nt++] = p;
                while (*p && !is_sep(*p)) p++;
            }
        }
        if (nt == 0) continue;

        const char *cmd = toks[0];
        char **args = toks + 1;
        int na = nt - 1;

        int known = !strcmp(cmd, "pwd") || !strcmp(cmd, "cd") || !strcmp(cmd, "mkdir") ||
                    !strcmp(cmd, "touch") || !strcmp(cmd, "rm") || !strcmp(cmd, "mv") ||
                    !strcmp(cmd, "cp") || !strcmp(cmd, "ls") || !strcmp(cmd, "du") ||
                    !strcmp(cmd, "find");
        if (!known) {
            printf("error: %s: unknown command\n", cmd);
            continue;
        }

        int is_mkdir = !strcmp(cmd, "mkdir");
        int is_rm = !strcmp(cmd, "rm");
        int is_cp = !strcmp(cmd, "cp");
        int pOpt = 0, rOpt = 0;
        if (is_mkdir && na >= 1 && !strcmp(args[0], "-p")) {
            pOpt = 1; args++; na--;
        }
        if ((is_rm || is_cp) && na >= 1 && !strcmp(args[0], "-r")) {
            rOpt = 1; args++; na--;
        }

        int mn, mx;
        if (!strcmp(cmd, "pwd")) { mn = 0; mx = 0; }
        else if (!strcmp(cmd, "cd")) { mn = 1; mx = 1; }
        else if (is_mkdir) { mn = 1; mx = 1; }
        else if (!strcmp(cmd, "touch")) { mn = 2; mx = 2; }
        else if (is_rm) { mn = 1; mx = 1; }
        else if (!strcmp(cmd, "mv")) { mn = 2; mx = 2; }
        else if (is_cp) { mn = 2; mx = 2; }
        else { mn = 0; mx = 1; }

        if (na < mn || na > mx) {
            fail(cmd, "usage");
            continue;
        }

        /* argument validation */
        if (!strcmp(cmd, "pwd")) {
            /* nothing */
        } else if (!strcmp(cmd, "touch")) {
            if (!valid_path(args[0])) { fail(cmd, "invalid path"); continue; }
            long long sz;
            if (!parse_size(args[1], &sz)) { fail(cmd, "invalid size"); continue; }
        } else if (!strcmp(cmd, "mv") || is_cp) {
            if (!valid_path(args[0]) || !valid_path(args[1])) { fail(cmd, "invalid path"); continue; }
        } else {
            if (na >= 1 && !valid_path(args[0])) { fail(cmd, "invalid path"); continue; }
        }

        if (!strcmp(cmd, "pwd")) {
            char out[4200];
            abs_path(cwd, out);
            printf("%s\n", out);
        } else if (!strcmp(cmd, "cd")) {
            Entry *e = get_existing(cmd, args[0]);
            if (!e) continue;
            if (!e->is_dir) { fail(cmd, "not a directory"); continue; }
            cwd = e;
        } else if (is_mkdir) {
            if (pOpt) {
                mkdir_p(args[0]);
            } else {
                Res r = resolve(args[0]);
                if (r.kind == 2) fail(cmd, r.err);
                else if (r.kind == 1) {
                    Entry *ne = new_entry(r.name, 1, 0);
                    insert_child(r.parent, ne);
                } else fail(cmd, "already exists");
            }
        } else if (!strcmp(cmd, "touch")) {
            long long sz;
            parse_size(args[1], &sz);
            Res r = resolve(args[0]);
            if (r.kind == 2) fail(cmd, r.err);
            else if (r.kind == 1) {
                if (r.trailing) fail(cmd, "no such file or directory");
                else {
                    Entry *ne = new_entry(r.name, 0, sz);
                    insert_child(r.parent, ne);
                }
            } else {
                if (r.e->is_dir) fail(cmd, "is a directory");
                else r.e->size = sz;
            }
        } else if (is_rm) {
            Entry *e = get_existing(cmd, args[0]);
            if (!e) continue;
            if (rOpt) {
                int busy = 0;
                for (Entry *a = cwd; a; a = a->parent)
                    if (a == e) { busy = 1; break; }
                if (e->is_dir && busy) { fail(cmd, "busy"); continue; }
                remove_child(e->parent, e);
                free_subtree(e);
            } else {
                if (e->is_dir) { fail(cmd, "is a directory"); continue; }
                remove_child(e->parent, e);
                free_subtree(e);
            }
        } else if (!strcmp(cmd, "mv")) {
            transfer(cmd, 1, 0, args[0], args[1]);
        } else if (is_cp) {
            transfer(cmd, 0, rOpt, args[0], args[1]);
        } else if (!strcmp(cmd, "ls")) {
            Entry *e = get_existing(cmd, na >= 1 ? args[0] : ".");
            if (!e) continue;
            if (e->is_dir) {
                for (int i = 0; i < e->nch; i++) {
                    Entry *c = e->ch[i];
                    if (c->is_dir) printf("%s/\n", c->name);
                    else printf("%s %lld\n", c->name, c->size);
                }
            } else {
                printf("%s %lld\n", e->name, e->size);
            }
        } else if (!strcmp(cmd, "du")) {
            Entry *e = get_existing(cmd, na >= 1 ? args[0] : ".");
            if (!e) continue;
            printf("%lld\n", du_rec(e));
        } else if (!strcmp(cmd, "find")) {
            Entry *e = get_existing(cmd, na >= 1 ? args[0] : ".");
            if (!e) continue;
            char out[4200];
            abs_path(e, out);
            find_rec(e, out);
        }
    }
    return 0;
}
```