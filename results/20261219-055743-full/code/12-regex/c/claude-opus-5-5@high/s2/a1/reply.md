Approach: validate the pattern with a recursive-descent parser, build a Glushkov (epsilon-free) position automaton on bitsets, then simulate it on each subject.

**Parsing.** A recursive-descent parser follows the grammar and rejects every invalid case listed in the statement:
- unbalanced parentheses;
- a quantifier with nothing to repeat;
- a malformed `{...}`, a bound above 100, or `m > n`;
- a stray `]` or `}` outside a class;
- a bad or trailing escape;
- an empty or unterminated class, or a reversed range.

Bound values are capped while reading, so very long digit strings cannot overflow and are still rejected as above 100.

**Automaton.** I build a Glushkov automaton directly from the tree. Each character-matching atom becomes a position; position 0 is the start state.
- Counted repetitions are expanded by rebuilding the sub-expression with fresh positions:
  - `X{m,n}` becomes m copies of X followed by nested optional copies.
  - `X{m,}` becomes copies of X ending in `X+`.
  - `X+` is built directly, like `X*` but not nullable.
- This uses at most "size" ≤ 1000 positions, so every state set fits in a 17-word bitset.
- Concatenations are processed right to left. Each follow-set update then costs about the number of positions inside the left part, which avoids quadratic blowup on long chains of optional items.
- When `k = 0`, only validation is done and no automaton is built.

**Matching.** Each subject is matched by bitset simulation. For every character, OR together the follow sets of the active positions, then AND with that character's position mask. With the stated limit on (size+1) × (subject length), this is fast. The subject is accepted if the final set meets the last-positions set, or if nothing was consumed and the pattern is nullable.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef unsigned long long u64;
#define W 17
typedef struct { int nul; u64 f[W], l[W]; } Info;

enum { N_CHAR, N_CAT, N_ALT, N_REP };
typedef struct { int type, child, next, last, min, max; u64 set[2]; } Node;

static Node nodes[4000];
static int nn;
static const char *s; static int n, pos, err;

static u64 follow[W*64][W];
static u64 cmask[128][W];
static int npos;

static int newnode(int t){ Node *x=&nodes[nn]; memset(x,0,sizeof(*x)); x->type=t; x->child=-1; x->next=-1; x->last=-1; return nn++; }
static void append(int p,int c){ if(nodes[p].child<0){nodes[p].child=c;} else nodes[nodes[p].last].next=c; nodes[p].last=c; }
static int escapable(char c){ return c && strchr("\\.[]()|*+?{}^-",c)!=NULL; }
static void setbit(u64 *st,int c){ st[c>>6]|=1ULL<<(c&63); }

static int parse_regex(void);

static int readclasschar(int *out){
    if(pos>=n){err=1;return 0;}
    if(s[pos]=='\\'){
        if(pos+1>=n||!escapable(s[pos+1])){err=1;return 0;}
        *out=(unsigned char)s[pos+1]; pos+=2; return 1;
    }
    *out=(unsigned char)s[pos]; pos++; return 1;
}

static int parse_class(int nd){
    pos++; int neg=0;
    if(pos<n&&s[pos]=='^'){neg=1;pos++;}
    u64 st[2]={0,0}; int items=0;
    for(;;){
        if(pos>=n){err=1;return 0;}
        if(s[pos]==']'){pos++;break;}
        int x; if(!readclasschar(&x)) return 0;
        if(pos<n&&s[pos]=='-'&&pos+1<n&&s[pos+1]!=']'){
            pos++; int y; if(!readclasschar(&y)) return 0;
            if(x>y){err=1;return 0;}
            for(int c=x;c<=y;c++) setbit(st,c);
        } else setbit(st,x);
        items++;
    }
    if(!items){err=1;return 0;}
    if(neg){st[0]=~st[0];st[1]=~st[1];}
    nodes[nd].set[0]=st[0]; nodes[nd].set[1]=st[1];
    return 1;
}

static int readnum(int *v){
    if(pos>=n||s[pos]<'0'||s[pos]>'9'){err=1;return 0;}
    long long x=0;
    while(pos<n&&s[pos]>='0'&&s[pos]<='9'){ x=x*10+(s[pos]-'0'); if(x>1000)x=1000; pos++; }
    *v=(int)x; return 1;
}

static int parse_piece(void){
    char c=s[pos]; int atom;
    switch(c){
    case '(':
        pos++; atom=parse_regex(); if(err) return -1;
        if(pos>=n||s[pos]!=')'){err=1;return -1;}
        pos++; break;
    case '.':
        atom=newnode(N_CHAR); nodes[atom].set[0]=nodes[atom].set[1]=~0ULL; pos++; break;
    case '\\':
        if(pos+1>=n||!escapable(s[pos+1])){err=1;return -1;}
        atom=newnode(N_CHAR); setbit(nodes[atom].set,(unsigned char)s[pos+1]); pos+=2; break;
    case '[':
        atom=newnode(N_CHAR); if(!parse_class(atom)) return -1; break;
    case '*': case '+': case '?': case '{': case '}': case ']':
        err=1; return -1;
    default:
        atom=newnode(N_CHAR); setbit(nodes[atom].set,(unsigned char)c); pos++; break;
    }
    for(;;){
        if(pos>=n) break;
        char q=s[pos]; int mn,mx;
        if(q=='*'){mn=0;mx=-1;pos++;}
        else if(q=='+'){mn=1;mx=-1;pos++;}
        else if(q=='?'){mn=0;mx=1;pos++;}
        else if(q=='{'){
            pos++;
            if(!readnum(&mn)) return -1;
            if(pos<n&&s[pos]=='}'){mx=mn;pos++;}
            else if(pos<n&&s[pos]==','){
                pos++;
                if(pos<n&&s[pos]=='}'){mx=-1;pos++;}
                else{
                    if(!readnum(&mx)) return -1;
                    if(pos>=n||s[pos]!='}'){err=1;return -1;}
                    pos++;
                    if(mx>100||mn>mx){err=1;return -1;}
                }
            } else {err=1;return -1;}
            if(mn>100){err=1;return -1;}
        } else break;
        int r=newnode(N_REP); nodes[r].child=atom; nodes[r].min=mn; nodes[r].max=mx; atom=r;
    }
    return atom;
}

static int parse_branch(void){
    int cat=newnode(N_CAT);
    while(pos<n&&s[pos]!='|'&&s[pos]!=')'){
        int p=parse_piece(); if(err) return -1;
        append(cat,p);
    }
    return cat;
}

static int parse_regex(void){
    int alt=newnode(N_ALT);
    int b=parse_branch(); if(err) return -1; append(alt,b);
    while(pos<n&&s[pos]=='|'){ pos++; b=parse_branch(); if(err) return -1; append(alt,b); }
    return alt;
}

static void empty_info(Info *a){ a->nul=1; memset(a->f,0,sizeof a->f); memset(a->l,0,sizeof a->l); }

static void add_follow(const u64 *L,const u64 *F){
    for(int w=0;w<W;w++){ u64 x=L[w]; while(x){ int b=__builtin_ctzll(x); x&=x-1; int p=w*64+b; u64 *fp=follow[p]; for(int k=0;k<W;k++) fp[k]|=F[k]; } }
}

/* acc = b . acc */
static void concat_into(Info *acc,const Info *b){
    add_follow(b->l,acc->f);
    for(int w=0;w<W;w++){
        u64 nf=b->f[w]|(b->nul?acc->f[w]:0);
        u64 nl=acc->l[w]|(acc->nul?b->l[w]:0);
        acc->f[w]=nf; acc->l[w]=nl;
    }
    acc->nul=b->nul&&acc->nul;
}

static void build(int nd,Info *out){
    Node *x=&nodes[nd];
    if(x->type==N_CHAR){
        int p=++npos; empty_info(out); out->nul=0;
        setbit(out->f,p); setbit(out->l,p);
        for(int c=0;c<128;c++) if((x->set[c>>6]>>(c&63))&1) setbit(cmask[c],p);
        return;
    }
    if(x->type==N_ALT){
        empty_info(out); out->nul=0; Info t;
        for(int c=x->child;c>=0;c=nodes[c].next){
            build(c,&t);
            for(int w=0;w<W;w++){out->f[w]|=t.f[w];out->l[w]|=t.l[w];}
            out->nul|=t.nul;
        }
        return;
    }
    if(x->type==N_CAT){
        int ch[512],k=0;
        for(int c=x->child;c>=0;c=nodes[c].next) ch[k++]=c;
        empty_info(out); Info t;
        for(int i=k-1;i>=0;i--){ build(ch[i],&t); concat_into(out,&t); }
        return;
    }
    /* REP */
    int mn=x->min,mx=x->max,c=x->child;
    Info t; int mand;
    if(mx==0){ empty_info(out); return; }
    if(mx<0){
        build(c,out);
        add_follow(out->l,out->f);
        if(mn==0){ out->nul=1; mand=0; } else mand=mn-1;
    } else {
        empty_info(out);
        for(int i=0;i<mx-mn;i++){ build(c,&t); concat_into(out,&t); out->nul=1; }
        mand=mn;
    }
    for(int i=0;i<mand;i++){ build(c,&t); concat_into(out,&t); }
}

static char line[1<<16];
static char pat[1<<16];

static int readline_(char *buf){
    if(!fgets(buf,1<<16,stdin)) return 0;
    size_t L=strlen(buf);
    while(L>0&&(buf[L-1]=='\n'||buf[L-1]=='\r')) buf[--L]=0;
    return 1;
}

int main(void){
    static Info root;
    while(readline_(pat)){
        if(!readline_(line)) break;
        int k=atoi(line);
        s=pat; n=(int)strlen(pat); pos=0; err=0; nn=0;
        int r=parse_regex();
        if(!err&&pos!=n) err=1;
        (void)r;
        if(err){
            puts("INVALID");
            for(int i=0;i<k;i++) readline_(line);
            continue;
        }
        if(k==0) continue;
        npos=0;
        memset(follow,0,sizeof follow);
        memset(cmask,0,sizeof cmask);
        build(r,&root);
        memcpy(follow[0],root.f,sizeof root.f);
        for(int i=0;i<k;i++){
            readline_(line);
            u64 cur[W],nx[W];
            memset(cur,0,sizeof cur); cur[0]=1;
            int alive=1;
            for(const unsigned char *p=(const unsigned char*)line;*p;p++){
                memset(nx,0,sizeof nx);
                for(int w=0;w<W;w++){ u64 x=cur[w]; while(x){ int b=__builtin_ctzll(x); x&=x-1; u64 *fp=follow[w*64+b]; for(int q=0;q<W;q++) nx[q]|=fp[q]; } }
                const u64 *m=cmask[*p&127]; u64 any=0;
                for(int q=0;q<W;q++){ cur[q]=nx[q]&m[q]; any|=cur[q]; }
                if(!any){alive=0;break;}
            }
            int ok=0;
            if(alive){
                if((cur[0]&1)&&root.nul) ok=1;
                for(int w=0;w<W&&!ok;w++) if(cur[w]&root.l[w]) ok=1;
            }
            puts(ok?"YES":"NO");
        }
    }
    return 0;
}
```