The solution has three phases per pattern: a syntax-checking parser, a normalisation step that expands bounded quantifiers, and a Thompson NFA simulated with state sets.

**1. Parse and validate.** A recursive-descent parser follows the grammar exactly and builds a raw syntax tree. Every rule in the statement maps to an explicit error check:
- unbalanced parentheses;
- quantifiers with nothing to repeat;
- malformed or out-of-range `{…}` bounds;
- stray `]` or `}`;
- bad or trailing escapes;
- empty, unterminated or reversed classes.

Number values saturate, so huge numbers cannot overflow. An invalid pattern is reported before any expansion happens, so invalid patterns with enormous repetitions cost nothing.

**2. Normalise and expand.** This step runs only when the pattern is valid and `k > 0`.
- `X{m,n}` becomes `m` copies of `X` followed by `n−m` copies of `X?`.
- `X{m,}` becomes `m` copies of `X` followed by `X*`.
- `X+` becomes `X X*`.
- Copies share the same subtree, so expansion is cheap even for cases like `(a{100}{100}){0}`.

At the same time the tree is simplified:
- Subtrees with no character-consuming leaves collapse to ε, because such a subtree can only match the empty string.
- Stacked unary operators collapse (`X**`, `X?*`, `X*?`, and `X?` when `X` is already nullable).
- An alternation with an empty branch becomes optional.

After this, the number of nodes in the expanded tree is O(size), where size is the number of character positions. The statement guarantees size is at most 1000.

**3. Build and run the NFA.** A Thompson NFA is built in continuation-passing style. It has O(size) states: one per character position, plus split nodes. The subject is then simulated with state lists and epsilon closures, using generation marks so nullable loops terminate. Each subject character costs O(size). The statement's bound on (size+1)×(k + subject length), summed over groups, therefore keeps the total work small. Backtracking-hostile patterns like `(a*)*b` are not a problem because nothing backtracks.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

/* ---------- input ---------- */
static char *buf; static size_t blen, bp;
static int next_line(char **s, int *l){
    if(bp>=blen) return 0;
    size_t st=bp; while(bp<blen && buf[bp]!='\n') bp++;
    *s=buf+st; *l=(int)(bp-st); if(bp<blen) bp++; return 1;
}
/* ---------- output ---------- */
static char *ob; static size_t olen, ocap;
static void out(const char *s){
    size_t l=strlen(s);
    if(olen+l+2>ocap){ ocap=ocap*2+l+1024; ob=realloc(ob,ocap); }
    memcpy(ob+olen,s,l); olen+=l; ob[olen++]='\n';
}
/* ---------- classes ---------- */
#define MAXCLS 8192
static uint64_t cls[MAXCLS][2]; static int ncls;
static int newcls(void){ cls[ncls][0]=cls[ncls][1]=0; return ncls++; }
static void setb(int c,int ch){ cls[c][ch>>6]|=1ULL<<(ch&63); }
/* ---------- raw AST ---------- */
enum {RLIT,RCAT,RALT,RREP};
#define MAXR 8192
static int rt[MAXR], rks[MAXR], rkc[MAXR], rm[MAXR], rn[MAXR], rc[MAXR], rch[MAXR]; static int nr;
static int rkids[MAXR*2]; static int nrk;
static const char *P; static int n, pos, err;
static int escapable(char c){ return c && strchr("\\.[]()|*+?{}^-",c)!=NULL; }
static int newraw(int t){ rt[nr]=t; return nr++; }
static int mklist(int t,int *k,int c){
    int r=newraw(t); rks[r]=nrk; rkc[r]=c;
    for(int i=0;i<c;i++) rkids[nrk++]=k[i];
    return r;
}
static int parse_regex(void);
static int readcc(void){
    if(pos>=n){err=1;return 0;}
    char c=P[pos];
    if(c=='\\'){ pos++; if(pos>=n||!escapable(P[pos])){err=1;return 0;} c=P[pos]; }
    pos++; return (unsigned char)c;
}
static int parse_class(void){
    pos++; int neg=0;
    if(pos<n && P[pos]=='^'){neg=1;pos++;}
    int c=newcls(); int items=0;
    for(;;){
        if(pos>=n){err=1;return -1;}
        if(P[pos]==']'){pos++;break;}
        int x=readcc(); if(err) return -1;
        if(pos+1<n && P[pos]=='-' && P[pos+1]!=']'){
            pos++; int y=readcc(); if(err) return -1;
            if(x>y){err=1;return -1;}
            for(int ch=x;ch<=y;ch++) setb(c,ch);
        } else setb(c,x);
        items++;
    }
    if(items==0){err=1;return -1;}
    if(neg){ cls[c][0]=~cls[c][0]; cls[c][1]=~cls[c][1]; }
    int r=newraw(RLIT); rc[r]=c; return r;
}
static int parse_atom(void){
    char c=P[pos];
    if(c=='('){
        pos++; int r=parse_regex(); if(err) return -1;
        if(pos>=n||P[pos]!=')'){err=1;return -1;}
        pos++; return r;
    }
    if(c=='.'){ int k=newcls(); cls[k][0]=cls[k][1]=~0ULL; int r=newraw(RLIT); rc[r]=k; return r; }
    if(c=='\\'){
        pos++; if(pos>=n||!escapable(P[pos])){err=1;return -1;}
        int k=newcls(); setb(k,(unsigned char)P[pos]); pos++;
        int r=newraw(RLIT); rc[r]=k; return r;
    }
    if(c=='[') return parse_class();
    if(strchr("*+?{}]",c)){err=1;return -1;}
    int k=newcls(); setb(k,(unsigned char)c); pos++;
    int r=newraw(RLIT); rc[r]=k; return r;
}
static int readnum(void){
    int st=pos; long v=0;
    while(pos<n && P[pos]>='0'&&P[pos]<='9'){ v=v*10+(P[pos]-'0'); if(v>101) v=101; pos++; }
    if(pos==st){err=1;return -1;}
    return (int)v;
}
static int parse_piece(void){
    int a=parse_atom(); if(err) return -1;
    while(pos<n && strchr("*+?{",P[pos])){
        char c=P[pos]; int m,mx;
        if(c=='*'){m=0;mx=-1;pos++;}
        else if(c=='+'){m=1;mx=-1;pos++;}
        else if(c=='?'){m=0;mx=1;pos++;}
        else {
            pos++; m=readnum(); if(err) return -1;
            if(pos>=n){err=1;return -1;}
            if(P[pos]=='}'){pos++;mx=m;}
            else if(P[pos]==','){
                pos++; if(pos>=n){err=1;return -1;}
                if(P[pos]=='}'){pos++;mx=-1;}
                else { mx=readnum(); if(err) return -1; if(pos>=n||P[pos]!='}'){err=1;return -1;} pos++; }
            } else {err=1;return -1;}
            if(m>100||mx>100||(mx>=0&&m>mx)){err=1;return -1;}
        }
        int r=newraw(RREP); rch[r]=a; rm[r]=m; rn[r]=mx; a=r;
    }
    return a;
}
static int parse_branch(void){
    int k[256]; int c=0;
    while(pos<n && P[pos]!='|' && P[pos]!=')'){
        int p=parse_piece(); if(err) return -1; k[c++]=p;
    }
    return mklist(RCAT,k,c);
}
static int parse_regex(void){
    int k[256]; int c=0;
    int b=parse_branch(); if(err) return -1; k[c++]=b;
    while(pos<n && P[pos]=='|'){ pos++; b=parse_branch(); if(err) return -1; k[c++]=b; }
    if(c==1) return b;
    return mklist(RALT,k,c);
}
/* ---------- normalized ---------- */
enum {NEPS,NSYM,NCAT,NALT,NSTAR,NOPT};
#define MAXN 100000
static int nt[MAXN], nnul[MAXN], nks[MAXN], nkc[MAXN], nch[MAXN], ncl[MAXN]; static int nn;
static int *nkids; static int nnk, nkcap;
static int newn(int t,int nul){ nt[nn]=t; nnul[nn]=nul; return nn++; }
static int mk_opt(int x){ if(nt[x]==NEPS||nnul[x]) return x; int r=newn(NOPT,1); nch[r]=x; return r; }
static int mk_star(int x){ if(nt[x]==NEPS) return x; if(nt[x]==NOPT||nt[x]==NSTAR) x=nch[x]; int r=newn(NSTAR,1); nch[r]=x; return r; }
static int mk_cat(int *k,int c){
    int cnt=0,last=0,nul=1;
    for(int i=0;i<c;i++) if(nt[k[i]]!=NEPS){cnt++;last=k[i];nul&=nnul[k[i]];}
    if(cnt==0) return 0; if(cnt==1) return last;
    if(nnk+cnt>nkcap){ nkcap=nkcap*2+cnt+1024; nkids=realloc(nkids,sizeof(int)*nkcap); }
    int r=newn(NCAT,nul); nks[r]=nnk; nkc[r]=cnt;
    for(int i=0;i<c;i++) if(nt[k[i]]!=NEPS) nkids[nnk++]=k[i];
    return r;
}
static int mk_alt(int *k,int c){
    int cnt=0,last=0,nul=0,had=0;
    for(int i=0;i<c;i++){ if(nt[k[i]]!=NEPS){cnt++;last=k[i];nul|=nnul[k[i]];} else had=1; }
    if(cnt==0) return 0;
    int r;
    if(cnt==1) r=last;
    else {
        if(nnk+cnt>nkcap){ nkcap=nkcap*2+cnt+1024; nkids=realloc(nkids,sizeof(int)*nkcap); }
        r=newn(NALT,nul); nks[r]=nnk; nkc[r]=cnt;
        for(int i=0;i<c;i++) if(nt[k[i]]!=NEPS) nkids[nnk++]=k[i];
    }
    if(had) r=mk_opt(r);
    return r;
}
static int norm(int r){
    if(rt[r]==RLIT){ int x=newn(NSYM,0); ncl[x]=rc[r]; return x; }
    if(rt[r]==RCAT||rt[r]==RALT){
        int c=rkc[r]; int *k=malloc(sizeof(int)*(c+1));
        for(int i=0;i<c;i++) k[i]=norm(rkids[rks[r]+i]);
        int x=(rt[r]==RCAT)?mk_cat(k,c):mk_alt(k,c);
        free(k); return x;
    }
    int x=norm(rch[r]);
    if(nt[x]==NEPS) return 0;
    int m=rm[r], mx=rn[r];
    int k[210]; int c=0;
    for(int i=0;i<m;i++) k[c++]=x;
    if(mx<0) k[c++]=mk_star(x);
    else { int o=mk_opt(x); for(int i=m;i<mx;i++) k[c++]=o; }
    return mk_cat(k,c);
}
/* ---------- NFA ---------- */
static int *st_t,*st_o1,*st_o2,*st_c; static int ns, scap;
static int news(int t,int o1,int o2,int c){
    if(ns>=scap){ scap=scap*2+1024; st_t=realloc(st_t,sizeof(int)*scap); st_o1=realloc(st_o1,sizeof(int)*scap); st_o2=realloc(st_o2,sizeof(int)*scap); st_c=realloc(st_c,sizeof(int)*scap); }
    st_t[ns]=t; st_o1[ns]=o1; st_o2[ns]=o2; st_c[ns]=c; return ns++;
}
static int compile(int x,int next){
    switch(nt[x]){
    case NEPS: return next;
    case NSYM: return news(0,next,-1,ncl[x]);
    case NCAT: for(int i=nkc[x]-1;i>=0;i--) next=compile(nkids[nks[x]+i],next); return next;
    case NALT: {
        int s=compile(nkids[nks[x]+nkc[x]-1],next);
        for(int i=nkc[x]-2;i>=0;i--){ int a=compile(nkids[nks[x]+i],next); s=news(1,a,s,0); }
        return s; }
    case NOPT: { int a=compile(nch[x],next); return news(1,a,next,0); }
    case NSTAR: { int L=news(1,-1,next,0); int b=compile(nch[x],L); st_o1[L]=b; return L; }
    }
    return next;
}
static int *mark,*stk,*cur,*nxt; static int gen, ncur, nnxt, acc, mcap;
static void addc(int s){
    if(mark[s]==gen) return; mark[s]=gen; int sp=0; stk[sp++]=s;
    while(sp){
        int u=stk[--sp];
        if(st_t[u]==0) nxt[nnxt++]=u;
        else if(st_t[u]==2) acc=1;
        else {
            int a=st_o1[u], b=st_o2[u];
            if(mark[a]!=gen){mark[a]=gen;stk[sp++]=a;}
            if(mark[b]!=gen){mark[b]=gen;stk[sp++]=b;}
        }
    }
}
int main(void){
    size_t cap=1<<20; buf=malloc(cap); blen=0;
    for(;;){ if(blen==cap){cap*=2;buf=realloc(buf,cap);} size_t r=fread(buf+blen,1,cap-blen,stdin); if(r==0) break; blen+=r; }
    char *s; int l;
    while(next_line(&s,&l)){
        P=s; n=l;
        char *ks; int kl; if(!next_line(&ks,&kl)) break;
        int k=0; for(int i=0;i<kl;i++) if(ks[i]>='0'&&ks[i]<='9') k=k*10+(ks[i]-'0');
        nr=0; nrk=0; ncls=0; pos=0; err=0;
        int root=parse_regex();
        if(!err && pos!=n) err=1;
        if(err){ out("INVALID"); for(int i=0;i<k;i++) next_line(&s,&l); continue; }
        if(k==0) continue;
        nn=0; nnk=0; newn(NEPS,1);
        int nr0=norm(root);
        ns=0; int match=news(2,-1,-1,0);
        int start=compile(nr0,match);
        if(ns>mcap){ mcap=ns; mark=realloc(mark,sizeof(int)*mcap); stk=realloc(stk,sizeof(int)*mcap); cur=realloc(cur,sizeof(int)*mcap); nxt=realloc(nxt,sizeof(int)*mcap); }
        memset(mark,0,sizeof(int)*ns); gen=0;
        for(int q=0;q<k;q++){
            next_line(&s,&l);
            gen++; nnxt=0; acc=0; addc(start);
            { int *t=cur; cur=nxt; nxt=t; ncur=nnxt; }
            for(int i=0;i<l;i++){
                if(ncur==0){ acc=0; break; }
                int c=(unsigned char)s[i];
                gen++; nnxt=0; acc=0;
                for(int j=0;j<ncur;j++){
                    int u=cur[j]; int cc=st_c[u];
                    if(c<128 && ((cls[cc][c>>6]>>(c&63))&1)) addc(st_o1[u]);
                }
                int *t=cur; cur=nxt; nxt=t; ncur=nnxt;
            }
            out(acc?"YES":"NO");
        }
    }
    fwrite(ob,1,olen,stdout);
    return 0;
}
```