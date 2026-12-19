The program parses each pattern with recursive descent, validates it, builds an NFA, and removes the empty moves before matching.

**Parsing and validation.** A recursive-descent parser follows the grammar in the statement and builds a small syntax tree. While parsing it checks every invalid-pattern case:
- unbalanced parentheses;
- quantifiers with nothing to repeat;
- malformed or out-of-range `{}` bounds;
- stray `}` or `]`;
- bad or trailing escapes;
- empty or unterminated classes, and reversed ranges.

Each class becomes a 128-bit character set.

**NFA construction.** The program builds a Thompson NFA from the tree, using these rules:
- `X{m}`, `X{m,n}` and `X{m,}` are expanded into copies, as in the size rule.
- `X+` is built once with a back edge, so it adds no extra character states.

The number of character-consuming states ("positions") is therefore at most the pattern's size (≤ 1000).

**Removing empty moves.**
1. The empty-move graph is condensed with an iterative Tarjan SCC pass.
2. Tarjan finishes each component only after every component it can reach. So, as each component finishes, its bitset of reachable positions is the union of its own positions and its successors' bitsets. That bitset also has a bit for whether the accept state is reachable.
3. Each position's follow set is the bitset of the state right after that position. The initial set is the bitset of the start state.

**Matching.** The matcher keeps the current set of positions as a bitset.
- For each subject character `c`, it ANDs that set with a precomputed mask of positions matching `c`.
- It then ORs together the follow sets of the surviving positions, and stops early if the set becomes empty.
- The subject matches if the accept bit is set at the end.

Cost per character is at most size × (size/64) word operations, which fits the stated limits. Patterns that cause exponential backtracking are no problem, because this never backtracks. Groups with `k = 0` are only validated, never built.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

/* ---------- AST ---------- */
enum {N_SET, N_EMPTY, N_CAT, N_ALT, N_STAR, N_PLUS, N_OPT, N_REP};
typedef struct { int type, a, b, m, n; uint64_t set[2]; } Node;
static Node nodes[8192];
static int nn;
static const char *P; static int L, I, bad;

static int mk(int t, int a, int b){ Node *x=&nodes[nn]; memset(x,0,sizeof *x); x->type=t; x->a=a; x->b=b; return nn++; }
static int isEsc(char c){ return c && strchr("\\.[]()|*+?{}^-", c)!=NULL; }
static void setbit(uint64_t *s,int c){ s[c>>6]|=1ULL<<(c&63); }

static int parse_regex(void);

static int classChar(int *out){
    if(I>=L){bad=1;return 0;}
    char c=P[I];
    if(c=='\\'){ if(I+1>=L||!isEsc(P[I+1])){bad=1;return 0;} *out=(unsigned char)P[I+1]; I+=2; return 1; }
    *out=(unsigned char)c; I++; return 1;
}

static int parse_class(void){
    /* P[I]=='[' */
    I++;
    int neg=0;
    if(I<L&&P[I]=='^'){neg=1;I++;}
    int id=mk(N_SET,-1,-1);
    uint64_t s[2]={0,0};
    int items=0;
    for(;;){
        if(I>=L){bad=1;return id;}
        if(P[I]==']'){I++;break;}
        int x; if(!classChar(&x)) return id;
        if(I<L&&P[I]=='-'&&I+1<L&&P[I+1]!=']'){
            I++;
            int y; if(!classChar(&y)) return id;
            if(x>y){bad=1;return id;}
            for(int c=x;c<=y;c++) setbit(s,c);
        } else setbit(s,x);
        items++;
    }
    if(!items){bad=1;return id;}
    if(neg){ s[0]=~s[0]; s[1]=~s[1]; }
    nodes[id].set[0]=s[0]; nodes[id].set[1]=s[1];
    return id;
}

static int parse_atom(void){
    char c=P[I];
    if(c=='('){
        I++;
        int r=parse_regex();
        if(bad) return r;
        if(I>=L||P[I]!=')'){bad=1;return r;}
        I++; return r;
    }
    if(c=='.'){ int id=mk(N_SET,-1,-1); nodes[id].set[0]=~0ULL; nodes[id].set[1]=~0ULL; I++; return id; }
    if(c=='\\'){
        if(I+1>=L||!isEsc(P[I+1])){bad=1;return 0;}
        int id=mk(N_SET,-1,-1); setbit(nodes[id].set,(unsigned char)P[I+1]); I+=2; return id;
    }
    if(c=='[') return parse_class();
    if(c=='*'||c=='+'||c=='?'||c=='{'||c=='}'||c==']'){bad=1;return 0;}
    int id=mk(N_SET,-1,-1); setbit(nodes[id].set,(unsigned char)c); I++; return id;
}

static int readNum(int *v){
    if(I>=L||P[I]<'0'||P[I]>'9') return 0;
    long x=0;
    while(I<L&&P[I]>='0'&&P[I]<='9'){ x=x*10+(P[I]-'0'); if(x>1000)x=1000; I++; }
    *v=(int)x; return 1;
}

static int parse_piece(void){
    int a=parse_atom();
    if(bad) return a;
    while(I<L){
        char c=P[I];
        if(c=='*'){a=mk(N_STAR,a,-1);I++;}
        else if(c=='+'){a=mk(N_PLUS,a,-1);I++;}
        else if(c=='?'){a=mk(N_OPT,a,-1);I++;}
        else if(c=='{'){
            I++;
            int m,n;
            if(!readNum(&m)){bad=1;return a;}
            if(I>=L){bad=1;return a;}
            if(P[I]=='}'){ n=m; I++; }
            else if(P[I]==','){
                I++;
                if(I<L&&P[I]=='}'){ n=-1; I++; }
                else {
                    if(!readNum(&n)){bad=1;return a;}
                    if(I>=L||P[I]!='}'){bad=1;return a;}
                    I++;
                }
            } else {bad=1;return a;}
            if(m>100||n>100){bad=1;return a;}
            if(n>=0&&m>n){bad=1;return a;}
            int id=mk(N_REP,a,-1); nodes[id].m=m; nodes[id].n=n; a=id;
        } else break;
    }
    return a;
}

static int parse_branch(void){
    int n=-1;
    while(!bad&&I<L&&P[I]!='|'&&P[I]!=')'){
        int x=parse_piece();
        if(bad) return 0;
        n = n<0?x:mk(N_CAT,n,x);
    }
    if(n<0) n=mk(N_EMPTY,-1,-1);
    return n;
}

static int parse_regex(void){
    int n=parse_branch();
    while(!bad&&I<L&&P[I]=='|'){ I++; int r=parse_branch(); if(bad) return n; n=mk(N_ALT,n,r); }
    return n;
}

/* ---------- NFA ---------- */
static int *spos,*o1,*o2; static int ns, scap;
static uint64_t (*psets)[2]; static int np, pcap;

static int newstate(int pos){
    if(ns>=scap){ scap=scap?scap*2:1024; spos=realloc(spos,scap*sizeof(int)); o1=realloc(o1,scap*sizeof(int)); o2=realloc(o2,scap*sizeof(int)); }
    spos[ns]=pos; o1[ns]=-1; o2[ns]=-1; return ns++;
}
typedef struct {int s,e;} Frag;

static Frag build(int id){
    Node *x=&nodes[id];
    Frag r,f,g; int s,e;
    switch(x->type){
    case N_SET:{
        if(np>=pcap){ pcap=pcap?pcap*2:256; psets=realloc(psets,pcap*sizeof(*psets)); }
        psets[np][0]=x->set[0]; psets[np][1]=x->set[1];
        s=newstate(np++); e=newstate(-1); o1[s]=e; r.s=s; r.e=e; return r; }
    case N_EMPTY: s=newstate(-1); r.s=s; r.e=s; return r;
    case N_CAT: f=build(x->a); g=build(nodes[id].b); o1[f.e]=g.s; r.s=f.s; r.e=g.e; return r;
    case N_ALT: f=build(x->a); g=build(nodes[id].b); s=newstate(-1); e=newstate(-1);
        o1[s]=f.s; o2[s]=g.s; o1[f.e]=e; o1[g.e]=e; r.s=s; r.e=e; return r;
    case N_STAR: f=build(x->a); s=newstate(-1); e=newstate(-1);
        o1[s]=f.s; o2[s]=e; o1[f.e]=s; r.s=s; r.e=e; return r;
    case N_PLUS: f=build(x->a); e=newstate(-1); o1[f.e]=f.s; o2[f.e]=e; r.s=f.s; r.e=e; return r;
    case N_OPT: f=build(x->a); s=newstate(-1); e=newstate(-1);
        o1[s]=f.s; o2[s]=e; o1[f.e]=e; r.s=s; r.e=e; return r;
    case N_REP: {
        int a=x->a, m=x->m, n=x->n;
        s=newstate(-1); int end=s;
        for(int i=0;i<m;i++){ f=build(a); o1[end]=f.s; end=f.e; }
        if(n<0){
            f=build(a); int s2=newstate(-1), e2=newstate(-1);
            o1[s2]=f.s; o2[s2]=e2; o1[f.e]=s2; o1[end]=s2; end=e2;
        } else {
            for(int i=m;i<n;i++){
                f=build(a); int s2=newstate(-1), e2=newstate(-1);
                o1[s2]=f.s; o2[s2]=e2; o1[f.e]=e2; o1[end]=s2; end=e2;
            }
        }
        r.s=s; r.e=end; return r; }
    }
    r.s=r.e=0; return r;
}

/* Tarjan */
static int *tidx,*tlow,*tcomp,*tst,*cs,*ce; static char *onst; static int tcap;
static uint64_t *cbits; static size_t cbcap;
static int W, accState, ncomp, counter, sp;

static void tarjan(int root){
    int csp=0;
    tidx[root]=tlow[root]=counter++; tst[sp++]=root; onst[root]=1;
    cs[0]=root; ce[0]=0; csp=1;
    while(csp){
        int v=cs[csp-1]; int w=-1;
        while(ce[csp-1]<2){
            int e=ce[csp-1]++;
            int t = spos[v]>=0 ? -1 : (e==0?o1[v]:o2[v]);
            if(t<0) continue;
            if(tidx[t]<0){w=t;break;}
            else if(onst[t]&&tidx[t]<tlow[v]) tlow[v]=tidx[t];
        }
        if(w>=0){
            tidx[w]=tlow[w]=counter++; tst[sp++]=w; onst[w]=1;
            cs[csp]=w; ce[csp]=0; csp++; continue;
        }
        if(tlow[v]==tidx[v]){
            int c=ncomp++;
            uint64_t *b=cbits+(size_t)c*W;
            memset(b,0,W*sizeof(uint64_t));
            int k=sp; while(tst[k-1]!=v) k--; k--;
            for(int j=k;j<sp;j++){ int x=tst[j]; tcomp[x]=c; onst[x]=0;
                if(spos[x]>=0) b[spos[x]>>6]|=1ULL<<(spos[x]&63);
                if(x==accState) b[np>>6]|=1ULL<<(np&63); }
            for(int j=k;j<sp;j++){ int x=tst[j]; if(spos[x]>=0) continue;
                int ts[2]={o1[x],o2[x]};
                for(int q=0;q<2;q++){ int t=ts[q]; if(t<0||tcomp[t]==c) continue;
                    uint64_t *bb=cbits+(size_t)tcomp[t]*W; for(int z=0;z<W;z++) b[z]|=bb[z]; } }
            sp=k;
        }
        csp--;
        if(csp){ int u=cs[csp-1]; if(tlow[v]<tlow[u]) tlow[u]=tlow[v]; }
    }
}

/* ---------- output ---------- */
static char *ob; static size_t olen, ocap;
static void out(const char *s){ size_t l=strlen(s); if(olen+l>ocap){ ocap=(ocap+l)*2; ob=realloc(ob,ocap);} memcpy(ob+olen,s,l); olen+=l; }

static char *buf; static size_t blen, bpos;
static int nextLine(const char **s,int *len){
    if(bpos>=blen) return 0;
    size_t st=bpos; while(bpos<blen&&buf[bpos]!='\n') bpos++;
    size_t en=bpos; if(bpos<blen) bpos++;
    if(en>st&&buf[en-1]=='\r') en--;
    *s=buf+st; *len=(int)(en-st); return 1;
}

int main(void){
    size_t cap=1<<22; buf=malloc(cap); size_t r;
    while((r=fread(buf+blen,1,cap-blen,stdin))>0){ blen+=r; if(blen==cap){cap*=2;buf=realloc(buf,cap);} }
    const char *pl; int plen;
    while(nextLine(&pl,&plen)){
        const char *kl; int klen;
        if(!nextLine(&kl,&klen)) break;
        int k=0; for(int i=0;i<klen;i++) if(kl[i]>='0'&&kl[i]<='9') k=k*10+(kl[i]-'0');
        nn=0; P=pl; L=plen; I=0; bad=0;
        int root=parse_regex();
        if(!bad&&I<L) bad=1;
        if(bad){
            out("INVALID\n");
            const char *s; int sl; for(int i=0;i<k;i++) nextLine(&s,&sl);
            continue;
        }
        if(k==0) continue;
        ns=0; np=0;
        Frag f=build(root);
        accState=f.e;
        W=(np+1+63)/64;
        if(ns>tcap){ tcap=ns*2; tidx=realloc(tidx,tcap*sizeof(int)); tlow=realloc(tlow,tcap*sizeof(int)); tcomp=realloc(tcomp,tcap*sizeof(int));
            tst=realloc(tst,tcap*sizeof(int)); cs=realloc(cs,tcap*sizeof(int)); ce=realloc(ce,tcap*sizeof(int)); onst=realloc(onst,tcap); }
        size_t need=(size_t)ns*W;
        if(need>cbcap){ cbcap=need*2; cbits=realloc(cbits,cbcap*sizeof(uint64_t)); }
        for(int i=0;i<ns;i++){ tidx[i]=-1; tcomp[i]=-1; onst[i]=0; }
        ncomp=0; counter=0; sp=0;
        for(int i=0;i<ns;i++) if(tidx[i]<0) tarjan(i);
        /* follow pointers */
        uint64_t **follow=malloc((np+1)*sizeof(uint64_t*));
        for(int i=0;i<ns;i++) if(spos[i]>=0) follow[spos[i]]=cbits+(size_t)tcomp[o1[i]]*W;
        uint64_t *startb=cbits+(size_t)tcomp[f.s]*W;
        uint64_t *mask=calloc((size_t)256*W,sizeof(uint64_t));
        for(int p=0;p<np;p++) for(int c=0;c<128;c++) if(psets[p][c>>6]>>(c&63)&1) mask[(size_t)c*W+(p>>6)]|=1ULL<<(p&63);
        uint64_t *cur=malloc(W*sizeof(uint64_t)), *nxt=malloc(W*sizeof(uint64_t));
        for(int q=0;q<k;q++){
            const char *s; int sl;
            if(!nextLine(&s,&sl)){ s=""; sl=0; }
            memcpy(cur,startb,W*sizeof(uint64_t));
            int alive=1;
            for(int i=0;i<sl&&alive;i++){
                unsigned char c=(unsigned char)s[i];
                uint64_t *mk2=mask+(size_t)c*W;
                memset(nxt,0,W*sizeof(uint64_t));
                int any=0;
                for(int w=0;w<W;w++){
                    uint64_t m=cur[w]&mk2[w];
                    while(m){ int b=__builtin_ctzll(m); m&=m-1; uint64_t *fb=follow[w*64+b];
                        for(int z=0;z<W;z++) nxt[z]|=fb[z]; any=1; }
                }
                uint64_t *t=cur; cur=nxt; nxt=t;
                if(!any) alive=0;
            }
            int ok = alive && (cur[np>>6]>>(np&63)&1);
            out(ok?"YES\n":"NO\n");
        }
        free(follow); free(mask); free(cur); free(nxt);
    }
    fwrite(ob,1,olen,stdout);
    return 0;
}
```