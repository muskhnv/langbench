Values are kept as exact fractions of arbitrary-precision integers. Each line is first checked completely against the grammar and only then evaluated.

**Integers.** Magnitudes are arrays of 32-bit limbs with a separate sign.
- Multiplication is schoolbook.
- Division is Knuth's Algorithm D.
- Decimal input and output convert in chunks of 10^9.

**GCD.** The GCD uses Lehmer's algorithm, so reducing a 2000-digit fraction costs roughly the square of its length.
- Each outer step takes the top 62 bits of both operands. It runs single-precision Euclid on them with Knuth's quotient-agreement check.
- The cofactors are capped at 2^30, so the multi-precision linear combination fits in signed 64-bit arithmetic.
- When no quotient step can be proven correct, it does one full long-division step instead.

**Rationals.**
- Every result is reduced with this GCD.
- Powers skip the GCD: `p^k / q^k` is already in lowest terms.
- The `: K` form computes `floor((2·|p|·10^K + q) / (2q))`, which rounds halves away from zero.

**Parsing and evaluation.**
- A tokenizer rejects any invalid character, including a stray `.`.
- A recursive-descent parser follows the grammar exactly and builds a syntax tree.
- The tree is evaluated left to right, and evaluation stops at the first error.

**Memory and variables.**
- Temporaries come from an arena that is reset after every line.
- Variables live in a hash table and own copies of their values made with `malloc`.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

typedef uint32_t u32; typedef uint64_t u64; typedef int64_t i64;
typedef struct { u32 *d; int n; } Nat;
typedef struct { int s; Nat n, d; } Rat;

static char *arena; static size_t apos, acap;
static void *aalloc(size_t sz){ sz=(sz+15)&~(size_t)15; if(sz==0) sz=16;
    if(apos+sz>acap) return malloc(sz); void*p=arena+apos; apos+=sz; return p; }

static u32 one_limb=1, ten_limb=10;
static Nat ONE={&one_limb,1}, TEN={&ten_limb,1}, ZERO={NULL,0};

static Nat nnew(int n){ Nat r; r.d=aalloc(4*(size_t)(n>0?n:1)); r.n=n; return r; }
static void nnorm(Nat *a){ while(a->n>0 && a->d[a->n-1]==0) a->n--; }
static int ncmp(Nat a, Nat b){ if(a.n!=b.n) return a.n<b.n?-1:1;
    for(int i=a.n-1;i>=0;i--) if(a.d[i]!=b.d[i]) return a.d[i]<b.d[i]?-1:1; return 0; }
static Nat nadd(Nat a, Nat b){ if(a.n<b.n){Nat t=a;a=b;b=t;} Nat r=nnew(a.n+1); u64 c=0;
    for(int i=0;i<a.n;i++){ c+=(u64)a.d[i]+(i<b.n?b.d[i]:0); r.d[i]=(u32)c; c>>=32; }
    r.d[a.n]=(u32)c; nnorm(&r); return r; }
static Nat nsub(Nat a, Nat b){ Nat r=nnew(a.n); u64 br=0;
    for(int i=0;i<a.n;i++){ u64 bi=(i<b.n?b.d[i]:0); u64 t=(u64)a.d[i]-bi-br; r.d[i]=(u32)t; br=(t>>32)&1; }
    nnorm(&r); return r; }
static Nat nmul(Nat a, Nat b){ if(!a.n||!b.n) return ZERO; Nat r=nnew(a.n+b.n);
    memset(r.d,0,4*(size_t)(a.n+b.n));
    for(int i=0;i<a.n;i++){ u64 c=0, ai=a.d[i];
        for(int j=0;j<b.n;j++){ u64 t=ai*b.d[j]+r.d[i+j]+c; r.d[i+j]=(u32)t; c=t>>32; }
        r.d[i+b.n]=(u32)c; }
    nnorm(&r); return r; }

static void ndivmod(Nat a, Nat b, Nat *q, Nat *r){
    if(ncmp(a,b)<0){ if(q)*q=ZERO; if(r)*r=a; return; }
    if(b.n==1){
        u32 dv=b.d[0]; Nat Q=nnew(a.n); u64 rem=0;
        for(int i=a.n-1;i>=0;i--){ u64 cur=(rem<<32)|a.d[i]; Q.d[i]=(u32)(cur/dv); rem=cur%dv; }
        nnorm(&Q); if(q)*q=Q;
        if(r){ if(rem){ Nat R=nnew(1); R.d[0]=(u32)rem; *r=R; } else *r=ZERO; }
        return;
    }
    int n=b.n, m=a.n-n, i;
    int s=__builtin_clz(b.d[n-1]);
    u32 *vn=aalloc(4*(size_t)n), *un=aalloc(4*(size_t)(a.n+1));
    if(s){
        for(i=n-1;i>0;i--) vn[i]=(b.d[i]<<s)|(b.d[i-1]>>(32-s)); vn[0]=b.d[0]<<s;
        un[a.n]=a.d[a.n-1]>>(32-s);
        for(i=a.n-1;i>0;i--) un[i]=(a.d[i]<<s)|(a.d[i-1]>>(32-s)); un[0]=a.d[0]<<s;
    } else { memcpy(vn,b.d,4*(size_t)n); memcpy(un,a.d,4*(size_t)a.n); un[a.n]=0; }
    Nat Q=nnew(m+1);
    for(int j=m;j>=0;j--){
        u64 num=((u64)un[j+n]<<32)|un[j+n-1];
        u64 qhat=num/vn[n-1], rhat=num%vn[n-1];
        while(qhat>=0x100000000ULL || qhat*vn[n-2] > ((rhat<<32)|un[j+n-2])){
            qhat--; rhat+=vn[n-1]; if(rhat>=0x100000000ULL) break; }
        i64 k=0,t;
        for(i=0;i<n;i++){ u64 p=qhat*vn[i]; t=(i64)un[i+j]-k-(i64)(p&0xFFFFFFFFULL);
            un[i+j]=(u32)t; k=(i64)(p>>32)-(t>>32); }
        t=(i64)un[j+n]-k; un[j+n]=(u32)t;
        if(t<0){ qhat--; u64 c=0;
            for(i=0;i<n;i++){ u64 tt=(u64)un[i+j]+vn[i]+c; un[i+j]=(u32)tt; c=tt>>32; }
            un[j+n]+=(u32)c; }
        Q.d[j]=(u32)qhat;
    }
    nnorm(&Q); if(q)*q=Q;
    if(r){ Nat R=nnew(n);
        for(i=0;i<n-1;i++) R.d[i]= s ? ((un[i]>>s)|(un[i+1]<<(32-s))) : un[i];
        R.d[n-1]=un[n-1]>>s; nnorm(&R); *r=R; }
}

static u64 extract(const u32 *U,int un,int s){
    int w=s/32, off=s%32;
    u64 x0=w<un?U[w]:0, x1=w+1<un?U[w+1]:0, x2=w+2<un?U[w+2]:0;
    u64 r;
    if(off==0) r=x0|(x1<<32);
    else r=(x0>>off)|(x1<<(32-off))|(x2<<(64-off));
    return r&((1ULL<<62)-1);
}
static int lincomb(u32 *R,const u32 *U,int un,const u32 *V,int vn,i64 A,i64 B){
    i64 c=0;
    for(int i=0;i<un;i++){ i64 t=A*(i64)U[i]+B*(i64)(i<vn?V[i]:0)+c; R[i]=(u32)t; c=t>>32; }
    int n=un; while(n>0&&R[n-1]==0) n--; return n;
}
static Nat ngcd(Nat a, Nat b){
    if(a.n==0) return b; if(b.n==0) return a;
    if(ncmp(a,b)<0){Nat t=a;a=b;b=t;}
    Nat res=nnew(b.n);
    size_t mark=apos;
    int cap=a.n+2;
    u32 *U=aalloc(4*(size_t)cap),*V=aalloc(4*(size_t)cap),*T=aalloc(4*(size_t)cap),*W=aalloc(4*(size_t)cap);
    memcpy(U,a.d,4*(size_t)a.n); int un=a.n; memcpy(V,b.d,4*(size_t)b.n); int vn=b.n;
    const i64 LIM=(i64)1<<30;
    while(vn>0){
        if(un<=2){
            u64 x=U[0]|(un>1?(u64)U[1]<<32:0), y=V[0]|(vn>1?(u64)V[1]<<32:0);
            while(y){u64 t=x%y;x=y;y=t;}
            U[0]=(u32)x; U[1]=(u32)(x>>32); un=(x>>32)?2:1; vn=0; break;
        }
        int bits=un*32-__builtin_clz(U[un-1]); int s=bits-62;
        i64 uh=(i64)extract(U,un,s), vh=(i64)extract(V,vn,s);
        i64 A=1,B=0,C=0,D=1;
        for(;;){
            if(vh+C<=0||vh+D<=0) break;
            i64 q=(uh+A)/(vh+C); if(q!=(uh+B)/(vh+D)) break;
            if(q>LIM) break;
            i64 nc=A-q*C, nd=B-q*D;
            if(nc>LIM||nc<-LIM||nd>LIM||nd<-LIM) break;
            i64 nv=uh-q*vh;
            A=C;B=D;C=nc;D=nd;uh=vh;vh=nv;
        }
        if(B==0){
            Nat r; Nat UU={U,un}, VV={V,vn};
            ndivmod(UU,VV,NULL,&r);
            if(r.n) memcpy(T,r.d,4*(size_t)r.n); int tn=r.n;
            u32 *tmp=U; U=V; un=vn; V=T; vn=tn; T=tmp;
        } else {
            int tn=lincomb(T,U,un,V,vn,A,B); int wn=lincomb(W,U,un,V,vn,C,D);
            u32 *x=U;U=T;T=x; un=tn; x=V;V=W;W=x; vn=wn;
        }
    }
    memcpy(res.d,U,4*(size_t)un); res.n=un;
    apos=mark;
    return res;
}

static char *ntodec(Nat a){
    if(a.n==0) return "0";
    int n=a.n; u32 *t=aalloc(4*(size_t)n); memcpy(t,a.d,4*(size_t)n);
    u32 *ch=aalloc(4*(size_t)(2*n+2)); int cnt=0;
    while(n>0){ u64 rem=0;
        for(int i=n-1;i>=0;i--){ u64 cur=(rem<<32)|t[i]; t[i]=(u32)(cur/1000000000u); rem=cur%1000000000u; }
        while(n>0&&t[n-1]==0) n--;
        ch[cnt++]=(u32)rem; }
    char *buf=aalloc((size_t)cnt*9+2); int p=0;
    p+=sprintf(buf+p,"%u",ch[cnt-1]);
    for(int i=cnt-2;i>=0;i--) p+=sprintf(buf+p,"%09u",ch[i]);
    return buf;
}
static Nat nfromdec(const char *s,int len){
    Nat r=nnew(len/9+3); r.n=0;
    int i=0; int first=len%9; if(first==0) first=9;
    while(i<len){
        int gl = (i==0)?first:9; if(gl>len-i) gl=len-i;
        u64 g=0,m=1; for(int k=0;k<gl;k++){ g=g*10+(s[i+k]-'0'); m*=10; }
        u64 c=g; for(int k=0;k<r.n;k++){ u64 t=(u64)r.d[k]*m+c; r.d[k]=(u32)t; c=t>>32; }
        if(c) r.d[r.n++]=(u32)c;
        i+=gl;
    }
    nnorm(&r); return r;
}
static Nat npow(Nat b,int e){ Nat r=ONE, base=b;
    while(e){ if(e&1) r=nmul(r,base); e>>=1; if(e) base=nmul(base,base); } return r; }

static Rat rzero(void){ Rat r; r.s=0; r.n=ZERO; r.d=ONE; return r; }
static Rat mkrat(int s, Nat n, Nat d){
    if(n.n==0) return rzero();
    Nat g=ngcd(n,d);
    if(!(g.n==1&&g.d[0]==1)){ Nat q; ndivmod(n,g,&q,NULL); n=q; ndivmod(d,g,&q,NULL); d=q; }
    Rat r; r.s=s; r.n=n; r.d=d; return r;
}
static Rat mkint(int s, Nat q){ if(q.n==0) return rzero(); Rat r; r.s=s; r.n=q; r.d=ONE; return r; }
static int isint(Rat a){ return a.d.n==1&&a.d.d[0]==1; }
static Rat radd(Rat a, Rat b){
    if(a.s==0) return b; if(b.s==0) return a;
    Nat x=nmul(a.n,b.d), y=nmul(b.n,a.d), d=nmul(a.d,b.d), n; int s;
    if(a.s==b.s){ n=nadd(x,y); s=a.s; }
    else { int c=ncmp(x,y); if(c==0) return rzero();
        if(c>0){ n=nsub(x,y); s=a.s; } else { n=nsub(y,x); s=b.s; } }
    return mkrat(s,n,d);
}
static Rat rmul(Rat a, Rat b){
    if(a.s==0||b.s==0) return rzero();
    return mkrat(a.s*b.s, nmul(a.n,b.n), nmul(a.d,b.d));
}
static Rat rfloor(Rat a,int ceilmode){
    if(isint(a)) return a;
    Nat q,r; ndivmod(a.n,a.d,&q,&r);
    if(a.s>0){ if(ceilmode) q=nadd(q,ONE); } else { if(!ceilmode) q=nadd(q,ONE); }
    return mkint(a.s,q);
}
static Rat rround(Rat a){
    if(isint(a)) return a;
    Nat t=nadd(nadd(a.n,a.n),a.d), d2=nadd(a.d,a.d), q;
    ndivmod(t,d2,&q,NULL);
    return mkint(a.s,q);
}

/* tokens */
enum {T_NUM,T_NAME,T_OP,T_END};
typedef struct { int type,start,len,dot; char op; } Tok;
static Tok *toks; static int ntok, pos; static const char *L;

enum {K_NUM,K_VAR,K_NEG,K_BIN,K_FN};
typedef struct { int kind,a,b,fn; char op; Rat val; const char *name; int len; } Node;
static Node *nodes; static int nnodes;

static const char *fnames[6]={"floor","ceil","round","abs","num","den"};
static int funcid(const char *s,int len){
    for(int i=0;i<6;i++) if((int)strlen(fnames[i])==len && !memcmp(fnames[i],s,len)) return i;
    return -1;
}
static int isop(char c){ return toks[pos].type==T_OP && toks[pos].op==c; }
static int newnode(int kind){ Node *n=&nodes[nnodes]; memset(n,0,sizeof *n); n->kind=kind; return nnodes++; }

static Rat numval(Tok *t){
    char buf[256]; int bl=0, frac=0, after=0;
    for(int i=0;i<t->len;i++){ char c=L[t->start+i]; if(c=='.'){ after=1; continue; } buf[bl++]=c; if(after) frac++; }
    Nat n=nfromdec(buf,bl);
    if(n.n==0) return rzero();
    return mkrat(1,n,npow(TEN,frac));
}

static int pexpr(void);
static int pfactor(void);
static int patom(void){
    Tok *t=&toks[pos];
    if(t->type==T_NUM){ pos++; int id=newnode(K_NUM); nodes[id].val=numval(t); return id; }
    if(t->type==T_NAME){
        int f=funcid(L+t->start,t->len);
        pos++;
        if(f>=0){
            if(!isop('(')) return -1; pos++;
            int e=pexpr(); if(e<0) return -1;
            if(!isop(')')) return -1; pos++;
            int id=newnode(K_FN); nodes[id].fn=f; nodes[id].a=e; return id;
        }
        int id=newnode(K_VAR); nodes[id].name=L+t->start; nodes[id].len=t->len; return id;
    }
    if(isop('(')){ pos++; int e=pexpr(); if(e<0) return -1; if(!isop(')')) return -1; pos++; return e; }
    return -1;
}
static int ppower(void){
    int a=patom(); if(a<0) return -1;
    if(isop('^')){ pos++; int b=pfactor(); if(b<0) return -1;
        int id=newnode(K_BIN); nodes[id].op='^'; nodes[id].a=a; nodes[id].b=b; return id; }
    return a;
}
static int pfactor(void){
    if(isop('-')){ pos++; int f=pfactor(); if(f<0) return -1; int id=newnode(K_NEG); nodes[id].a=f; return id; }
    return ppower();
}
static int pterm(void){
    int a=pfactor(); if(a<0) return -1;
    while(isop('*')||isop('/')){ char op=toks[pos].op; pos++; int b=pfactor(); if(b<0) return -1;
        int id=newnode(K_BIN); nodes[id].op=op; nodes[id].a=a; nodes[id].b=b; a=id; }
    return a;
}
static int pexpr(void){
    int a=pterm(); if(a<0) return -1;
    while(isop('+')||isop('-')){ char op=toks[pos].op; pos++; int b=pterm(); if(b<0) return -1;
        int id=newnode(K_BIN); nodes[id].op=op; nodes[id].a=a; nodes[id].b=b; a=id; }
    return a;
}

/* variables */
typedef struct { char *name; int len; Rat v; } Var;
#define HS 16384
static Var vars[HS];
static Var *vfind(const char *s,int len,int create){
    unsigned h=2166136261u; for(int i=0;i<len;i++) h=(h^(unsigned char)s[i])*16777619u;
    unsigned idx=h&(HS-1);
    while(vars[idx].name){ if(vars[idx].len==len && !memcmp(vars[idx].name,s,len)) return &vars[idx]; idx=(idx+1)&(HS-1); }
    if(!create) return NULL;
    vars[idx].name=malloc(len+1); memcpy(vars[idx].name,s,len); vars[idx].len=len; return &vars[idx];
}
static Nat pcopy(Nat a){ Nat r; r.n=a.n; r.d=malloc(4*(size_t)(a.n?a.n:1)); if(a.n) memcpy(r.d,a.d,4*(size_t)a.n); return r; }

enum {E_UNDEF=1,E_DIV,E_NONINT,E_BIG};
static const char *errname; static int errlen;

static int eval(int id, Rat *out){
    Node *nd=&nodes[id]; int e;
    switch(nd->kind){
    case K_NUM: *out=nd->val; return 0;
    case K_VAR: { Var *v=vfind(nd->name,nd->len,0); if(!v){ errname=nd->name; errlen=nd->len; return E_UNDEF; } *out=v->v; return 0; }
    case K_NEG: { Rat a; e=eval(nd->a,&a); if(e) return e; a.s=-a.s; *out=a; return 0; }
    case K_FN: { Rat a; e=eval(nd->a,&a); if(e) return e;
        switch(nd->fn){
        case 0: *out=rfloor(a,0); break;
        case 1: *out=rfloor(a,1); break;
        case 2: *out=rround(a); break;
        case 3: if(a.s<0) a.s=1; *out=a; break;
        case 4: *out=mkint(a.s,a.n); break;
        case 5: *out=mkint(1,a.d); break;
        }
        return 0; }
    case K_BIN: { Rat a,b; e=eval(nd->a,&a); if(e) return e; e=eval(nd->b,&b); if(e) return e;
        switch(nd->op){
        case '+': *out=radd(a,b); return 0;
        case '-': b.s=-b.s; *out=radd(a,b); return 0;
        case '*': *out=rmul(a,b); return 0;
        case '/': { if(b.s==0) return E_DIV; Rat r; r.s=b.s; r.n=b.d; r.d=b.n; *out=rmul(a,r); return 0; }
        case '^': {
            if(!isint(b)) return E_NONINT;
            if(b.n.n>1 || (b.n.n==1 && b.n.d[0]>1000)) return E_BIG;
            int k=b.n.n?(int)b.n.d[0]:0;
            if(k==0){ *out=mkint(1,ONE); return 0; }
            if(a.s==0){ if(b.s<0) return E_DIV; *out=rzero(); return 0; }
            Nat pn=npow(a.n,k), pd=npow(a.d,k);
            int s=(a.s<0&&(k&1))?-1:1;
            Rat r; r.s=s; if(b.s>0){ r.n=pn; r.d=pd; } else { r.n=pd; r.d=pn; }
            *out=r; return 0; }
        }
    }
    }
    return 0;
}

static void printrat(Rat v){
    if(v.s<0) putchar('-');
    fputs(v.s==0?"0":ntodec(v.n),stdout);
    if(!isint(v)){ putchar('/'); fputs(ntodec(v.d),stdout); }
    putchar('\n');
}
static void printplaces(Rat v,int K){
    Nat p10=npow(TEN,K); Nat t=nmul(v.n,p10); t=nadd(t,t); t=nadd(t,v.d);
    Nat d2=nadd(v.d,v.d), mag; ndivmod(t,d2,&mag,NULL);
    char *ds=ntodec(mag); int Ld=strlen(ds);
    int tot=Ld<K+1?K+1:Ld;
    char *buf=aalloc(tot+2); int pad=tot-Ld;
    for(int i=0;i<pad;i++) buf[i]='0'; memcpy(buf+pad,ds,Ld); buf[tot]=0;
    if(mag.n && v.s<0) putchar('-');
    fwrite(buf,1,tot-K,stdout);
    if(K>0){ putchar('.'); fwrite(buf+tot-K,1,K,stdout); }
    putchar('\n');
}

static int isdig(int c){ return c>='0'&&c<='9'; }
static int isalp(int c){ return (c>='a'&&c<='z')||(c>='A'&&c<='Z')||c=='_'; }

static void process(const char *line,int len){
    int i=0, blank=1;
    for(i=0;i<len;i++) if(line[i]!=' '&&line[i]!='\t'){ blank=0; break; }
    if(blank) return;
    apos=0;
    L=line;
    toks=aalloc(sizeof(Tok)*(size_t)(len+2)); ntok=0;
    i=0;
    while(i<len){
        unsigned char c=(unsigned char)line[i];
        if(c==' '||c=='\t'){ i++; continue; }
        Tok t; t.start=i; t.dot=0; t.op=0;
        if(isdig(c)){ while(i<len&&isdig((unsigned char)line[i])) i++;
            if(i+1<len && line[i]=='.' && isdig((unsigned char)line[i+1])){ t.dot=1; i++; while(i<len&&isdig((unsigned char)line[i])) i++; }
            t.type=T_NUM; }
        else if(isalp(c)){ while(i<len&&(isalp((unsigned char)line[i])||isdig((unsigned char)line[i]))) i++; t.type=T_NAME; }
        else if(c && strchr("+-*/^()=:",c)){ t.type=T_OP; t.op=c; i++; }
        else { puts("ERROR syntax"); return; }
        t.len=i-t.start; toks[ntok++]=t;
    }
    toks[ntok].type=T_END; toks[ntok].op=0;
    nodes=aalloc(sizeof(Node)*(size_t)(ntok+2)); nnodes=0;
    pos=0;
    int assign=0, K=-1, root;
    if(ntok>=2 && toks[0].type==T_NAME && toks[1].type==T_OP && toks[1].op=='='){
        if(funcid(line+toks[0].start,toks[0].len)>=0){ puts("ERROR syntax"); return; }
        assign=1; pos=2;
        root=pexpr();
        if(root<0 || toks[pos].type!=T_END){ puts("ERROR syntax"); return; }
    } else {
        root=pexpr();
        if(root<0){ puts("ERROR syntax"); return; }
        if(toks[pos].type!=T_END){
            if(!isop(':')){ puts("ERROR syntax"); return; }
            pos++;
            Tok *t=&toks[pos];
            if(t->type!=T_NUM || t->dot){ puts("ERROR syntax"); return; }
            int s=t->start, e=t->start+t->len;
            while(s<e-1 && line[s]=='0') s++;
            if(e-s>3){ puts("ERROR syntax"); return; }
            int v=0; for(int k=s;k<e;k++) v=v*10+(line[k]-'0');
            if(v>100){ puts("ERROR syntax"); return; }
            K=v; pos++;
            if(toks[pos].type!=T_END){ puts("ERROR syntax"); return; }
        }
    }
    Rat val; int e=eval(root,&val);
    if(e){
        switch(e){
        case E_UNDEF: fputs("ERROR undefined variable ",stdout); fwrite(errname,1,errlen,stdout); putchar('\n'); break;
        case E_DIV: puts("ERROR division by zero"); break;
        case E_NONINT: puts("ERROR non-integer exponent"); break;
        case E_BIG: puts("ERROR exponent too large"); break;
        }
        return;
    }
    if(assign){
        Var *v=vfind(line+toks[0].start,toks[0].len,1);
        Rat nv; nv.s=val.s; nv.n=pcopy(val.n); nv.d=pcopy(val.d);
        int had = v->v.d.d!=NULL;
        Rat old=v->v;
        v->v=nv;
        if(had){ free(old.n.d); free(old.d.d); }
        printrat(nv);
    } else if(K>=0) printplaces(val,K);
    else printrat(val);
}

int main(void){
    acap=(size_t)256<<20; arena=malloc(acap);
    size_t cap=1<<20, n=0; char *buf=malloc(cap);
    size_t r;
    while((r=fread(buf+n,1,cap-n,stdin))>0){ n+=r; if(n==cap){ cap*=2; buf=realloc(buf,cap); } }
    size_t i=0;
    while(i<n){
        size_t j=i; while(j<n && buf[j]!='\n') j++;
        process(buf+i,(int)(j-i));
        i=j+1;
    }
    return 0;
}
```