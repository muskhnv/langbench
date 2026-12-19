The program reads each line, tokenizes it, and parses it into a small syntax tree. A line that fails the grammar prints `ERROR syntax` before anything is evaluated, so no variable changes. Otherwise the tree is evaluated left to right and stops at the first error.

**Numbers.** Values are exact rationals. Numerator and denominator are unsigned big integers in base 2^32, and the sign is kept separately. The integer code provides:
- schoolbook multiplication;
- Knuth's Algorithm D for long division;
- decimal output by repeated division by 10^9.

**Fast reduction.** Fractions are reduced with Lehmer's GCD. Each multi-word step uses the top 62 bits of both numbers to compute a 2×2 cofactor matrix. Cofactors are capped at 2^30, so they fit in 64-bit arithmetic. Each pass removes about 30 bits with linear work, so the whole GCD costs time proportional to the square of the length, as the limits require.

**Fixed-size storage.** Numbers live in fixed arrays of 420 limbs, about 4,000 decimal digits. That covers the stated limit of 1,000-digit values and 2,000-digit intermediates, but there is no runtime size check. An input that breaks the size guarantee would overflow the arrays.

**Powers.** For `^`, the exponent is checked in the required order: non-integer, then too large, then division by zero. The power is then computed by left-to-right binary exponentiation. Numerator and denominator are raised separately, and since they are already coprime, no reduction is needed afterwards.

**Rounding.** `round`, and the `: K` output form, use floor((2|p|·10^K + q) / 2q) with the sign put back afterwards. This rounds exact halves away from zero, and a value that rounds to zero prints without a minus sign.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

#define MAXL 420
typedef struct { int n; uint32_t d[MAXL]; } U;

static void u_copy(U*r,const U*a){ if(r!=a){ r->n=a->n; memcpy(r->d,a->d,(size_t)a->n*4);} }
static void u_set(U*r,uint32_t v){ r->n=v?1:0; r->d[0]=v; }
static void u_norm(U*a){ while(a->n>0&&a->d[a->n-1]==0) a->n--; }
static int u_cmp(const U*a,const U*b){
    if(a->n!=b->n) return a->n<b->n?-1:1;
    for(int i=a->n-1;i>=0;i--) if(a->d[i]!=b->d[i]) return a->d[i]<b->d[i]?-1:1;
    return 0;
}
static int u_isone(const U*a){ return a->n==1&&a->d[0]==1; }
static void u_add(U*r,const U*a,const U*b){
    int an=a->n,bn=b->n,n=an>bn?an:bn; uint64_t c=0;
    for(int i=0;i<n;i++){ c+=(uint64_t)(i<an?a->d[i]:0)+(i<bn?b->d[i]:0); r->d[i]=(uint32_t)c; c>>=32; }
    if(c) r->d[n++]=(uint32_t)c;
    r->n=n;
}
static void u_sub(U*r,const U*a,const U*b){
    int an=a->n,bn=b->n; int64_t br=0;
    for(int i=0;i<an;i++){ int64_t t=(int64_t)a->d[i]-(i<bn?b->d[i]:0)-br; if(t<0){t+=((int64_t)1<<32);br=1;}else br=0; r->d[i]=(uint32_t)t; }
    r->n=an; u_norm(r);
}
static void u_mul(U*r,const U*a,const U*b){
    static U t;
    if(a->n==0||b->n==0){ r->n=0; return; }
    int na=a->n,nb=b->n;
    memset(t.d,0,(size_t)(na+nb)*4);
    for(int i=0;i<na;i++){
        uint64_t c=0,ai=a->d[i];
        if(!ai) continue;
        for(int j=0;j<nb;j++){ c+=ai*b->d[j]+t.d[i+j]; t.d[i+j]=(uint32_t)c; c>>=32; }
        t.d[i+nb]=(uint32_t)c;
    }
    t.n=na+nb; u_norm(&t); u_copy(r,&t);
}
static void u_mulsmall(U*r,const U*a,uint32_t m,uint32_t add){
    uint64_t c=add; int n=a->n;
    for(int i=0;i<n;i++){ c+=(uint64_t)a->d[i]*m; r->d[i]=(uint32_t)c; c>>=32; }
    if(c) r->d[n++]=(uint32_t)c;
    r->n=n; u_norm(r);
}
static uint32_t u_divsmall(U*q,const U*a,uint32_t m){
    uint64_t r=0; int n=a->n;
    for(int i=n-1;i>=0;i--){ uint64_t cur=(r<<32)|a->d[i]; q->d[i]=(uint32_t)(cur/m); r=cur%m; }
    q->n=n; u_norm(q); return (uint32_t)r;
}
static void u_divmod(U*q,U*r,const U*a,const U*b){
    if(u_cmp(a,b)<0){ if(r) u_copy(r,a); if(q) q->n=0; return; }
    if(b->n==1){ static U tq; uint32_t rem=u_divsmall(&tq,a,b->d[0]); if(q) u_copy(q,&tq); if(r) u_set(r,rem); return; }
    static uint32_t un[MAXL+2],vn[MAXL+1],qq[MAXL+1];
    int m=a->n,n=b->n; int s=__builtin_clz(b->d[n-1]);
    const uint64_t B32=(uint64_t)1<<32;
    for(int i=n-1;i>0;i--) vn[i]=(b->d[i]<<s)|(s?(uint32_t)((uint64_t)b->d[i-1]>>(32-s)):0);
    vn[0]=b->d[0]<<s;
    un[m]=s?(uint32_t)((uint64_t)a->d[m-1]>>(32-s)):0;
    for(int i=m-1;i>0;i--) un[i]=(a->d[i]<<s)|(s?(uint32_t)((uint64_t)a->d[i-1]>>(32-s)):0);
    un[0]=a->d[0]<<s;
    for(int j=m-n;j>=0;j--){
        uint64_t num=((uint64_t)un[j+n]<<32)|un[j+n-1];
        uint64_t qhat=num/vn[n-1],rhat=num%vn[n-1];
        while(qhat>=B32||qhat*vn[n-2]>((rhat<<32)|un[j+n-2])){ qhat--; rhat+=vn[n-1]; if(rhat>=B32) break; }
        int64_t k=0,t;
        for(int i=0;i<n;i++){ uint64_t p=qhat*vn[i]; t=(int64_t)un[i+j]-k-(int64_t)(p&0xFFFFFFFFu); un[i+j]=(uint32_t)t; k=(int64_t)(p>>32)-(t>>32); }
        t=(int64_t)un[j+n]-k; un[j+n]=(uint32_t)t;
        if(t<0){ qhat--; uint64_t c=0; for(int i=0;i<n;i++){ c+=(uint64_t)un[i+j]+vn[i]; un[i+j]=(uint32_t)c; c>>=32; } un[j+n]+=(uint32_t)c; }
        qq[j]=(uint32_t)qhat;
    }
    if(r){ for(int i=0;i<n;i++) r->d[i]=(un[i]>>s)|(s?(uint32_t)((uint64_t)un[i+1]<<(32-s)):0); r->n=n; u_norm(r); }
    if(q){ q->n=m-n+1; memcpy(q->d,qq,(size_t)q->n*4); u_norm(q); }
}
static uint32_t limb(const U*a,int i){ return i<a->n?a->d[i]:0; }
static int64_t extract(const U*a,int s){
    int w=s/32,off=s%32;
    uint64_t r=(((uint64_t)limb(a,w+1)<<32)|limb(a,w))>>off;
    if(off) r|=(uint64_t)limb(a,w+2)<<(64-off);
    return (int64_t)r;
}
static void u_gcd(U*g,const U*a,const U*b){
    static U A,B,T1,T2;
    u_copy(&A,a); u_copy(&B,b);
    U*u=&A,*v=&B,*t;
    if(u_cmp(u,v)<0){ t=u;u=v;v=t; }
    const int64_t LIM=(int64_t)1<<30;
    while(v->n>0){
        if(u->n<=2){
            uint64_t x=((uint64_t)limb(u,1)<<32)|limb(u,0), y=((uint64_t)limb(v,1)<<32)|limb(v,0);
            while(y){ uint64_t rr=x%y; x=y; y=rr; }
            g->d[0]=(uint32_t)x; g->d[1]=(uint32_t)(x>>32); g->n=2; u_norm(g); return;
        }
        int bl=(u->n-1)*32+(32-__builtin_clz(u->d[u->n-1]));
        int s=bl-62;
        int64_t uh=extract(u,s),vh=extract(v,s);
        int64_t A1=1,B1=0,C1=0,D1=1;
        for(;;){
            if(vh+C1<=0||vh+D1<=0) break;
            if(uh+A1<0||uh+B1<0) break;
            int64_t q=(uh+A1)/(vh+C1);
            if(q!=(uh+B1)/(vh+D1)) break;
            if(q>=LIM) break;
            int64_t nc=A1-q*C1,nd=B1-q*D1;
            if(nc>=LIM||nc<=-LIM||nd>=LIM||nd<=-LIM) break;
            A1=C1;B1=D1;C1=nc;D1=nd;
            int64_t nv=uh-q*vh; uh=vh; vh=nv;
        }
        if(B1==0){
            u_divmod(NULL,&T1,u,v);
            t=u;u=v;v=t; u_copy(v,&T1);
        } else {
            int n=u->n; int64_t cu=0,cv=0;
            for(int i=0;i<n;i++){
                int64_t ui=u->d[i],vi=limb(v,i);
                int64_t x=A1*ui+B1*vi+cu; T1.d[i]=(uint32_t)x; cu=x>>32;
                int64_t y=C1*ui+D1*vi+cv; T2.d[i]=(uint32_t)y; cv=y>>32;
            }
            T1.n=n;u_norm(&T1);T2.n=n;u_norm(&T2);
            u_copy(u,&T1); u_copy(v,&T2);
        }
    }
    u_copy(g,u);
}
static char sbuf[8000];
static char* u_tostr(const U*a){
    static U t; static uint32_t ch[1000]; int nc=0;
    u_copy(&t,a);
    if(t.n==0){ strcpy(sbuf,"0"); return sbuf; }
    while(t.n>0) ch[nc++]=u_divsmall(&t,&t,1000000000u);
    char*p=sbuf; p+=sprintf(p,"%u",ch[nc-1]);
    for(int i=nc-2;i>=0;i--) p+=sprintf(p,"%09u",ch[i]);
    return sbuf;
}
/* rationals */
typedef struct { int neg; U n,d; } Rat;
static void r_copy(Rat*r,const Rat*x){ if(r!=x){ r->neg=x->neg; u_copy(&r->n,&x->n); u_copy(&r->d,&x->d);} }
static void r_reduce(Rat*x){
    if(x->n.n==0){ x->neg=0; u_set(&x->d,1); return; }
    if(u_isone(&x->d)) return;
    static U g; u_gcd(&g,&x->n,&x->d);
    if(!u_isone(&g)){ u_divmod(&x->n,NULL,&x->n,&g); u_divmod(&x->d,NULL,&x->d,&g); }
}
static void r_addsub(Rat*r,const Rat*x,const Rat*y,int flip){
    static U t1,t2,t3,dd; int yneg=y->neg^flip,neg;
    u_mul(&t1,&x->n,&y->d); u_mul(&t2,&y->n,&x->d); u_mul(&dd,&x->d,&y->d);
    if(x->neg==yneg){ u_add(&t3,&t1,&t2); neg=x->neg; }
    else if(u_cmp(&t1,&t2)>=0){ u_sub(&t3,&t1,&t2); neg=x->neg; }
    else { u_sub(&t3,&t2,&t1); neg=yneg; }
    r->neg=neg; u_copy(&r->n,&t3); u_copy(&r->d,&dd); r_reduce(r);
}
static void r_mul(Rat*r,const Rat*x,const Rat*y,int div){
    static U t1,t2; int neg=x->neg^y->neg;
    if(!div){ u_mul(&t1,&x->n,&y->n); u_mul(&t2,&x->d,&y->d); }
    else { u_mul(&t1,&x->n,&y->d); u_mul(&t2,&x->d,&y->n); }
    r->neg=neg; u_copy(&r->n,&t1); u_copy(&r->d,&t2); r_reduce(r);
}
static void u_pow(U*r,const U*a,int e){
    static U res; u_set(&res,1);
    for(int bit=10;bit>=0;bit--){ u_mul(&res,&res,&res); if((e>>bit)&1) u_mul(&res,&res,a); }
    u_copy(r,&res);
}
/* tokens */
enum { T_NUM=256,T_NAME,T_FUNC,T_END };
typedef struct { int type,st,len,dot,fid; } Tok;
static Tok toks[1200]; static int nt;
static const char*fnames[6]={"floor","ceil","round","abs","num","den"};
static char*line;
static int isdig(int c){return c>='0'&&c<='9';}
static int isal(int c){return (c>='a'&&c<='z')||(c>='A'&&c<='Z')||c=='_';}
static int tokenize(const char*s){
    nt=0; int i=0;
    while(s[i]){
        int c=(unsigned char)s[i];
        Tok*t=&toks[nt];
        if(c==' '||c=='\t'){i++;continue;}
        if(isdig(c)){
            int st=i; while(isdig((unsigned char)s[i])) i++;
            int dot=0;
            if(s[i]=='.'&&isdig((unsigned char)s[i+1])){ dot=1; i++; while(isdig((unsigned char)s[i])) i++; }
            t->type=T_NUM;t->st=st;t->len=i-st;t->dot=dot;nt++;
        } else if(isal(c)){
            int st=i; while(isal((unsigned char)s[i])||isdig((unsigned char)s[i])) i++;
            t->type=T_NAME;t->st=st;t->len=i-st;t->fid=-1;
            for(int f=0;f<6;f++) if((int)strlen(fnames[f])==t->len&&!memcmp(fnames[f],s+st,t->len)){ t->type=T_FUNC; t->fid=f; }
            nt++;
        } else if(c=='+'||c=='-'||c=='*'||c=='/'||c=='^'||c=='('||c==')'||c=='='||c==':'){
            t->type=c;t->st=i;t->len=1;nt++;i++;
        } else return -1;
    }
    toks[nt].type=T_END; nt++;
    return 0;
}
/* AST */
enum {N_NUM,N_VAR,N_NEG,N_ADD,N_SUB,N_MUL,N_DIV,N_POW,N_FUNC};
typedef struct { int type,a,b,tok; } Node;
static Node nodes[1200]; static int nn,pos,perr;
static int mk(int type,int a,int b,int tok){ nodes[nn].type=type;nodes[nn].a=a;nodes[nn].b=b;nodes[nn].tok=tok; return nn++; }
static int parse_expr(void);
static int parse_factor(void);
static int parse_atom(void){
    Tok*t=&toks[pos];
    if(t->type==T_NUM){ pos++; return mk(N_NUM,-1,-1,pos-1); }
    if(t->type==T_NAME){ pos++; return mk(N_VAR,-1,-1,pos-1); }
    if(t->type==T_FUNC){
        int ti=pos; pos++;
        if(toks[pos].type!='('){perr=1;return -1;}
        pos++; int e=parse_expr(); if(perr) return -1;
        if(toks[pos].type!=')'){perr=1;return -1;}
        pos++; return mk(N_FUNC,e,-1,ti);
    }
    if(t->type=='('){
        pos++; int e=parse_expr(); if(perr) return -1;
        if(toks[pos].type!=')'){perr=1;return -1;}
        pos++; return e;
    }
    perr=1; return -1;
}
static int parse_power(void){
    int a=parse_atom(); if(perr) return -1;
    if(toks[pos].type=='^'){ pos++; int e=parse_factor(); if(perr) return -1; return mk(N_POW,a,e,-1); }
    return a;
}
static int parse_factor(void){
    if(toks[pos].type=='-'){ pos++; int c=parse_factor(); if(perr) return -1; return mk(N_NEG,c,-1,-1); }
    return parse_power();
}
static int parse_term(void){
    int l=parse_factor(); if(perr) return -1;
    while(toks[pos].type=='*'||toks[pos].type=='/'){
        int op=toks[pos].type=='*'?N_MUL:N_DIV; pos++;
        int r=parse_factor(); if(perr) return -1;
        l=mk(op,l,r,-1);
    }
    return l;
}
static int parse_expr(void){
    int l=parse_term(); if(perr) return -1;
    while(toks[pos].type=='+'||toks[pos].type=='-'){
        int op=toks[pos].type=='+'?N_ADD:N_SUB; pos++;
        int r=parse_term(); if(perr) return -1;
        l=mk(op,l,r,-1);
    }
    return l;
}
/* variables */
#define HS 8192
typedef struct Var { char*name; int len; Rat val; struct Var*next; } Var;
static Var*ht[HS];
static unsigned hsh(const char*s,int len){ unsigned h=5381; for(int i=0;i<len;i++) h=h*33+(unsigned char)s[i]; return h%HS; }
static Var* lookup(const char*s,int len){
    for(Var*v=ht[hsh(s,len)];v;v=v->next) if(v->len==len&&!memcmp(v->name,s,len)) return v;
    return NULL;
}
static void store(const char*s,int len,const Rat*x){
    Var*v=lookup(s,len);
    if(!v){ v=malloc(sizeof(Var)); v->name=malloc(len+1); memcpy(v->name,s,len); v->len=len; unsigned h=hsh(s,len); v->next=ht[h]; ht[h]=v; }
    r_copy(&v->val,x);
}
enum {E_OK,E_UNDEF,E_DIV,E_NONINT,E_BIG};
static int errtok;
static void parse_num(const Tok*t,Rat*out){
    u_set(&out->n,0); u_set(&out->d,1); out->neg=0;
    int f=0,after=0;
    for(int i=0;i<t->len;i++){
        char c=line[t->st+i];
        if(c=='.'){after=1;continue;}
        u_mulsmall(&out->n,&out->n,10,(uint32_t)(c-'0'));
        if(after) f++;
    }
    for(int i=0;i<f;i++) u_mulsmall(&out->d,&out->d,10,0);
    r_reduce(out);
}
static int eval(int id,Rat*out){
    Node*nd=&nodes[id]; int e;
    switch(nd->type){
    case N_NUM: parse_num(&toks[nd->tok],out); return 0;
    case N_VAR: {
        Tok*t=&toks[nd->tok]; Var*v=lookup(line+t->st,t->len);
        if(!v){ errtok=nd->tok; return E_UNDEF; }
        r_copy(out,&v->val); return 0; }
    case N_NEG:
        e=eval(nd->a,out); if(e) return e;
        if(out->n.n) out->neg^=1; return 0;
    case N_FUNC: {
        e=eval(nd->a,out); if(e) return e;
        int f=toks[nd->tok].fid;
        static U q,t2;
        switch(f){
        case 0: /* floor */
            if(u_isone(&out->d)) break;
            u_divmod(&q,NULL,&out->n,&out->d);
            if(out->neg) u_mulsmall(&q,&q,1,1);
            u_copy(&out->n,&q); u_set(&out->d,1); if(out->n.n==0) out->neg=0; break;
        case 1: /* ceil */
            if(u_isone(&out->d)) break;
            u_divmod(&q,NULL,&out->n,&out->d);
            if(!out->neg) u_mulsmall(&q,&q,1,1);
            u_copy(&out->n,&q); u_set(&out->d,1); if(out->n.n==0) out->neg=0; break;
        case 2: /* round */
            if(u_isone(&out->d)) break;
            u_mulsmall(&q,&out->n,2,0); u_add(&q,&q,&out->d);
            u_mulsmall(&t2,&out->d,2,0);
            u_divmod(&q,NULL,&q,&t2);
            u_copy(&out->n,&q); u_set(&out->d,1); if(out->n.n==0) out->neg=0; break;
        case 3: out->neg=0; break;
        case 4: u_set(&out->d,1); break;
        case 5: u_copy(&out->n,&out->d); u_set(&out->d,1); out->neg=0; break;
        }
        return 0; }
    default: {
        e=eval(nd->a,out); if(e) return e;
        Rat r; e=eval(nd->b,&r); if(e) return e;
        switch(nd->type){
        case N_ADD: r_addsub(out,out,&r,0); break;
        case N_SUB: r_addsub(out,out,&r,1); break;
        case N_MUL: r_mul(out,out,&r,0); break;
        case N_DIV: if(r.n.n==0) return E_DIV; r_mul(out,out,&r,1); break;
        case N_POW: {
            if(!u_isone(&r.d)) return E_NONINT;
            if(r.n.n>1||(r.n.n==1&&r.n.d[0]>1000)) return E_BIG;
            int ex=r.n.n?(int)r.n.d[0]:0;
            if(ex==0){ out->neg=0; u_set(&out->n,1); u_set(&out->d,1); break; }
            if(r.neg){
                if(out->n.n==0) return E_DIV;
                static U tmp; u_copy(&tmp,&out->n); u_copy(&out->n,&out->d); u_copy(&out->d,&tmp);
            }
            if(out->n.n==0) break;
            out->neg=out->neg&&(ex&1);
            u_pow(&out->n,&out->n,ex); u_pow(&out->d,&out->d,ex);
            break; }
        }
        return 0; }
    }
}
static void print_rat(const Rat*x){
    if(x->neg&&x->n.n) putchar('-');
    fputs(u_tostr(&x->n),stdout);
    if(!u_isone(&x->d)){ putchar('/'); fputs(u_tostr(&x->d),stdout); }
    putchar('\n');
}
static void print_places(const Rat*x,int K){
    static U t,p,dd,q;
    u_set(&p,1); for(int i=0;i<K;i++) u_mulsmall(&p,&p,10,0);
    u_mul(&t,&x->n,&p); u_mulsmall(&t,&t,2,0); u_add(&t,&t,&x->d);
    u_mulsmall(&dd,&x->d,2,0);
    u_divmod(&q,NULL,&t,&dd);
    char*s=u_tostr(&q); int len=(int)strlen(s);
    if(q.n&&x->neg) putchar('-');
    if(K==0) fputs(s,stdout);
    else if(len<=K){ fputs("0.",stdout); for(int i=0;i<K-len;i++) putchar('0'); fputs(s,stdout); }
    else { fwrite(s,1,len-K,stdout); putchar('.'); fputs(s+len-K,stdout); }
    putchar('\n');
}
int main(void){
    static char buf[8192];
    static Rat res;
    while(fgets(buf,sizeof buf,stdin)){
        size_t L=strlen(buf);
        while(L>0&&(buf[L-1]=='\n'||buf[L-1]=='\r')) buf[--L]=0;
        line=buf;
        if(tokenize(buf)<0){ puts("ERROR syntax"); continue; }
        if(nt==1) continue;
        pos=0; nn=0; perr=0; int assign=-1,places=-1;
        if(toks[0].type==T_NAME&&toks[1].type=='='){ assign=0; pos=2; }
        int root=parse_expr();
        if(!perr){
            if(assign<0&&toks[pos].type==':'){
                pos++;
                if(toks[pos].type==T_NUM&&!toks[pos].dot){
                    Tok*t=&toks[pos]; int i=0;
                    while(i<t->len-1&&line[t->st+i]=='0') i++;
                    if(t->len-i>3) perr=1;
                    else { int v=0; for(;i<t->len;i++) v=v*10+(line[t->st+i]-'0'); if(v>100) perr=1; else places=v; }
                    pos++;
                } else perr=1;
            }
            if(!perr&&toks[pos].type!=T_END) perr=1;
        }
        if(perr){ puts("ERROR syntax"); continue; }
        int e=eval(root,&res);
        if(e){
            switch(e){
            case E_UNDEF: printf("ERROR undefined variable %.*s\n",toks[errtok].len,line+toks[errtok].st); break;
            case E_DIV: puts("ERROR division by zero"); break;
            case E_NONINT: puts("ERROR non-integer exponent"); break;
            case E_BIG: puts("ERROR exponent too large"); break;
            }
            continue;
        }
        if(assign>=0){ store(line+toks[0].st,toks[0].len,&res); print_rat(&res); }
        else if(places>=0) print_places(&res,places);
        else print_rat(&res);
    }
    return 0;
}
```