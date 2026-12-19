The program has three parts: arbitrary-precision unsigned integers, exact rationals built on them, and a line parser that builds an AST before evaluating anything.

**Integers**
- Magnitudes are arrays of 32-bit limbs, least significant first, with 64-bit intermediates.
- Multiplication is schoolbook.
- Division is Knuth's Algorithm D, so dividing an n-limb number by an m-limb number costs O(n·m).
- The GCD uses Lehmer's algorithm on the leading 60 bits of the operands. Each step folds many single-precision Euclid steps into one 2×2 matrix with cofactors kept at or below 2^30, so all products fit in signed 64-bit. Each matrix application removes about 30 bits, which keeps the GCD of 2000-digit numbers quadratic rather than cubic.

**Rationals**
- Every value is stored as sign, numerator and denominator, reduced by the GCD after each `+ - * /`.
- `^` uses square-and-multiply on the numerator and denominator separately. No reduction is needed there, because powers of coprime numbers stay coprime.

**Parsing and evaluation**
- Each line is tokenised and parsed by recursive descent following the grammar. Any syntax failure prints `ERROR syntax` before evaluation starts, so no variable can change.
- Evaluation is a depth-first, left-to-right walk of the AST that stops at the first error.
- Variables live in a hash table and are replaced only when the whole statement succeeds.

**Output**
- Values print in decimal by repeated division by 10^9.
- The `: K` form computes `floor((2·|p|·10^K + q) / (2q))`, which rounds halves away from zero. A minus sign is added only if that rounded result is non-zero.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

typedef uint32_t u32; typedef uint64_t u64; typedef int64_t i64;
typedef struct { u32 *d; int n; } Big;

static Big bnew(int cap){ Big b; b.d=calloc(cap>0?cap:1,sizeof(u32)); b.n=0; return b; }
static void btrim(Big *b){ while(b->n>0 && b->d[b->n-1]==0) b->n--; }
static Big bfromu64(u64 v){ Big b=bnew(2); b.d[0]=(u32)v; b.d[1]=(u32)(v>>32); b.n=2; btrim(&b); return b; }
static Big bcopy(Big a){ Big b=bnew(a.n); if(a.n) memcpy(b.d,a.d,a.n*sizeof(u32)); b.n=a.n; return b; }
static void bfree(Big *a){ free(a->d); a->d=NULL; a->n=0; }
static int bisone(Big a){ return a.n==1 && a.d[0]==1; }
static int bcmp(Big a, Big b){ if(a.n!=b.n) return a.n<b.n?-1:1; for(int i=a.n-1;i>=0;i--) if(a.d[i]!=b.d[i]) return a.d[i]<b.d[i]?-1:1; return 0; }
static Big badd(Big a, Big b){
    if(a.n<b.n){Big t=a;a=b;b=t;}
    Big r=bnew(a.n+1); u64 c=0;
    for(int i=0;i<a.n;i++){ c+=(u64)a.d[i]+(i<b.n?b.d[i]:0); r.d[i]=(u32)c; c>>=32; }
    r.d[a.n]=(u32)c; r.n=a.n+1; btrim(&r); return r;
}
static Big bsub(Big a, Big b){
    Big r=bnew(a.n); i64 br=0;
    for(int i=0;i<a.n;i++){ i64 t=(i64)a.d[i]-(i64)(i<b.n?b.d[i]:0)-br; if(t<0){t+=((i64)1<<32);br=1;} else br=0; r.d[i]=(u32)t; }
    r.n=a.n; btrim(&r); return r;
}
static Big bmul(Big a, Big b){
    if(!a.n||!b.n) return bnew(1);
    Big r=bnew(a.n+b.n);
    for(int i=0;i<a.n;i++){
        u64 c=0, ai=a.d[i];
        for(int j=0;j<b.n;j++){ c+=ai*b.d[j]+r.d[i+j]; r.d[i+j]=(u32)c; c>>=32; }
        r.d[i+b.n]=(u32)c;
    }
    r.n=a.n+b.n; btrim(&r); return r;
}
static Big bmulsmall(Big a, u32 m, u32 add){
    Big r=bnew(a.n+1); u64 c=add;
    for(int i=0;i<a.n;i++){ c+=(u64)a.d[i]*m; r.d[i]=(u32)c; c>>=32; }
    r.d[a.n]=(u32)c; r.n=a.n+1; btrim(&r); return r;
}
static u32 bdivsmall(Big *a, u32 m){
    u64 rem=0;
    for(int i=a->n-1;i>=0;i--){ u64 cur=(rem<<32)|a->d[i]; a->d[i]=(u32)(cur/m); rem=cur%m; }
    btrim(a); return (u32)rem;
}
static void bdivmod(Big u, Big v, Big *qo, Big *ro){
    if(bcmp(u,v)<0){ if(qo)*qo=bnew(1); if(ro)*ro=bcopy(u); return; }
    int m=u.n, n=v.n;
    if(n==1){
        Big q=bcopy(u); u32 rem=bdivsmall(&q,v.d[0]);
        if(qo)*qo=q; else bfree(&q);
        if(ro)*ro=bfromu64(rem);
        return;
    }
    int s=__builtin_clz(v.d[n-1]);
    u32 *vn=malloc(sizeof(u32)*n), *un=malloc(sizeof(u32)*(m+1));
    for(int i=n-1;i>0;i--) vn[i]=(u32)(((((u64)v.d[i])<<32)|v.d[i-1])>>(32-s));
    vn[0]=v.d[0]<<s;
    un[m]=(u32)(((u64)u.d[m-1])>>(32-s));
    for(int i=m-1;i>0;i--) un[i]=(u32)(((((u64)u.d[i])<<32)|u.d[i-1])>>(32-s));
    un[0]=u.d[0]<<s;
    Big q=bnew(m-n+1); q.n=m-n+1;
    const u64 B=(u64)1<<32;
    for(int j=m-n;j>=0;j--){
        u64 num=(((u64)un[j+n])<<32)|un[j+n-1];
        u64 qhat=num/vn[n-1], rhat=num%vn[n-1];
        while(qhat>=B || qhat*vn[n-2] > ((rhat<<32)|un[j+n-2])){
            qhat--; rhat+=vn[n-1]; if(rhat>=B) break;
        }
        i64 k=0,t;
        for(int i=0;i<n;i++){
            u64 p=qhat*vn[i];
            t=(i64)un[i+j]-k-(i64)(p&0xFFFFFFFFu);
            un[i+j]=(u32)t;
            k=(i64)(p>>32)-(t>>32);
        }
        t=(i64)un[j+n]-k; un[j+n]=(u32)t;
        q.d[j]=(u32)qhat;
        if(t<0){
            q.d[j]--; u64 c=0;
            for(int i=0;i<n;i++){ c+=(u64)un[i+j]+vn[i]; un[i+j]=(u32)c; c>>=32; }
            un[j+n]+=(u32)c;
        }
    }
    btrim(&q);
    if(qo)*qo=q; else bfree(&q);
    if(ro){
        Big r=bnew(n);
        for(int i=0;i<n;i++) r.d[i]=(u32)(((((u64)un[i+1])<<32)|un[i])>>s);
        r.n=n; btrim(&r); *ro=r;
    }
    free(vn); free(un);
}
static int bbitlen(Big a){ return a.n?(a.n-1)*32+32-__builtin_clz(a.d[a.n-1]):0; }
static u64 bgetbits(Big a,int shift){
    int w=shift/32,b=shift%32;
    u64 lo=w<a.n?a.d[w]:0, mid=w+1<a.n?a.d[w+1]:0, hi=w+2<a.n?a.d[w+2]:0;
    u64 r=(lo|(mid<<32))>>b; if(b) r|=hi<<(64-b); return r;
}
static u64 bval(Big a){ u64 v=0; if(a.n>0)v=a.d[0]; if(a.n>1)v|=((u64)a.d[1])<<32; return v; }
static Big bgcd(Big a0, Big b0){
    Big a=bcopy(a0), b=bcopy(b0);
    if(bcmp(a,b)<0){Big t=a;a=b;b=t;}
    const i64 LIM=(i64)1<<30;
    while(b.n>0){
        if(a.n<=2){
            u64 x=bval(a), y=bval(b);
            while(y){u64 t=x%y;x=y;y=t;}
            bfree(&a); bfree(&b); return bfromu64(x);
        }
        int shift=bbitlen(a)-60;
        i64 x=(i64)bgetbits(a,shift), y=(i64)bgetbits(b,shift);
        i64 A=1,Bc=0,C=0,D=1;
        for(;;){
            if(y+C<=0||y+D<=0) break;
            i64 q=(x+A)/(y+C), q2=(x+Bc)/(y+D);
            if(q!=q2||q>LIM) break;
            i64 nC=A-q*C, nD=Bc-q*D;
            if(nC>LIM||nC<-LIM||nD>LIM||nD<-LIM) break;
            A=C;C=nC;Bc=D;D=nD;
            i64 T=x-q*y; x=y; y=T;
        }
        if(Bc==0){
            Big r; bdivmod(a,b,NULL,&r); bfree(&a); a=b; b=r;
        } else {
            Big na=bnew(a.n), nb=bnew(a.n); i64 c1=0,c2=0;
            for(int i=0;i<a.n;i++){
                i64 ai=a.d[i], bi=i<b.n?b.d[i]:0;
                i64 t1=A*ai+Bc*bi+c1; na.d[i]=(u32)t1; c1=t1>>32;
                i64 t2=C*ai+D*bi+c2; nb.d[i]=(u32)t2; c2=t2>>32;
            }
            na.n=nb.n=a.n; btrim(&na); btrim(&nb);
            bfree(&a); bfree(&b); a=na; b=nb;
            if(bcmp(a,b)<0){Big t=a;a=b;b=t;}
        }
    }
    bfree(&b); return a;
}
static Big bpow(Big b, int e){
    Big r=bfromu64(1), base=bcopy(b);
    while(e>0){
        if(e&1){Big t=bmul(r,base); bfree(&r); r=t;}
        e>>=1;
        if(e){Big t=bmul(base,base); bfree(&base); base=t;}
    }
    bfree(&base); return r;
}
static char *btodec(Big a){
    if(!a.n){ char *s=malloc(2); s[0]='0'; s[1]=0; return s; }
    Big t=bcopy(a); u32 *ch=malloc(sizeof(u32)*(a.n*2+2)); int nc=0;
    while(t.n) ch[nc++]=bdivsmall(&t,1000000000u);
    bfree(&t);
    char *s=malloc(nc*9+12); int len=sprintf(s,"%u",ch[nc-1]);
    for(int i=nc-2;i>=0;i--) len+=sprintf(s+len,"%09u",ch[i]);
    free(ch); return s;
}

typedef struct { int neg; Big p,q; } Rat;
static Rat rmake(int neg, Big P, Big Q){
    Rat r;
    if(P.n==0){ bfree(&P); bfree(&Q); r.neg=0; r.p=bnew(1); r.q=bfromu64(1); return r; }
    if(!bisone(Q)){
        Big g=bgcd(P,Q);
        if(!bisone(g)){
            Big P2,Q2; bdivmod(P,g,&P2,NULL); bdivmod(Q,g,&Q2,NULL);
            bfree(&P); bfree(&Q); P=P2; Q=Q2;
        }
        bfree(&g);
    }
    r.neg=neg; r.p=P; r.q=Q; return r;
}
static Rat rcopy(Rat a){ Rat r; r.neg=a.neg; r.p=bcopy(a.p); r.q=bcopy(a.q); return r; }
static void rfree(Rat *a){ bfree(&a->p); bfree(&a->q); }
static Rat radd(Rat a, Rat b, int flipb){
    int bn=b.neg^flipb;
    Big X=bmul(a.p,b.q), Y=bmul(b.p,a.q), Q=bmul(a.q,b.q), S; int neg;
    if(a.neg==bn){ S=badd(X,Y); neg=a.neg; }
    else if(bcmp(X,Y)>=0){ S=bsub(X,Y); neg=a.neg; }
    else { S=bsub(Y,X); neg=bn; }
    bfree(&X); bfree(&Y);
    return rmake(neg,S,Q);
}
static Rat rmul(Rat a, Rat b){ return rmake(a.neg^b.neg,bmul(a.p,b.p),bmul(a.q,b.q)); }
static Rat rdiv(Rat a, Rat b){ return rmake(a.neg^b.neg,bmul(a.p,b.q),bmul(a.q,b.p)); }

/* ---------- tokens / parser ---------- */
typedef struct { char type; int s,len,hasdot; } Tok;
typedef struct { char type; int l,r,func,ts,tl; Rat val; int hasval; } Node;
static const char *line;
static Tok *toks; static int ntok, pos;
static Node *nodes; static int nnodes;
static const char *fnames[6]={"floor","ceil","round","abs","num","den"};
static int isfunc(int ti){
    for(int i=0;i<6;i++) if((int)strlen(fnames[i])==toks[ti].len && !memcmp(fnames[i],line+toks[ti].s,toks[ti].len)) return i;
    return -1;
}
static int mk(char type,int l,int r){ Node *n=&nodes[nnodes]; memset(n,0,sizeof(Node)); n->type=type; n->l=l; n->r=r; return nnodes++; }
static int isop(char c){ return pos<ntok && toks[pos].type==c; }
static int parse_expr(void);
static int parse_factor(void);
static int parse_atom(void){
    if(pos>=ntok) return -1;
    Tok *t=&toks[pos];
    if(t->type=='n'){
        Big P=bnew(1); int f=0, infrac=0;
        for(int i=0;i<t->len;i++){
            char c=line[t->s+i];
            if(c=='.'){infrac=1;continue;}
            Big T=bmulsmall(P,10,(u32)(c-'0')); bfree(&P); P=T; if(infrac) f++;
        }
        Big ten=bfromu64(10); Big Q=bpow(ten,f); bfree(&ten);
        int k=mk('N',-1,-1); nodes[k].val=rmake(0,P,Q); nodes[k].hasval=1; pos++; return k;
    }
    if(t->type=='a'){
        int fi=isfunc(pos);
        if(fi<0){ int k=mk('V',-1,-1); nodes[k].ts=t->s; nodes[k].tl=t->len; pos++; return k; }
        pos++;
        if(!isop('(')) return -1;
        pos++;
        int e=parse_expr(); if(e<0) return -1;
        if(!isop(')')) return -1;
        pos++;
        int k=mk('F',e,-1); nodes[k].func=fi; return k;
    }
    if(t->type=='('){
        pos++; int e=parse_expr(); if(e<0) return -1;
        if(!isop(')')) return -1;
        pos++; return e;
    }
    return -1;
}
static int parse_power(void){
    int a=parse_atom(); if(a<0) return -1;
    if(isop('^')){ pos++; int e=parse_factor(); if(e<0) return -1; return mk('^',a,e); }
    return a;
}
static int parse_factor(void){
    if(isop('-')){ pos++; int f=parse_factor(); if(f<0) return -1; return mk('u',f,-1); }
    return parse_power();
}
static int parse_term(void){
    int l=parse_factor(); if(l<0) return -1;
    while(isop('*')||isop('/')){ char op=toks[pos].type; pos++; int r=parse_factor(); if(r<0) return -1; l=mk(op,l,r); }
    return l;
}
static int parse_expr(void){
    int l=parse_term(); if(l<0) return -1;
    while(isop('+')||isop('-')){ char op=toks[pos].type; pos++; int r=parse_term(); if(r<0) return -1; l=mk(op,l,r); }
    return l;
}

/* ---------- variables ---------- */
#define HS 16384
static char *hkey[HS]; static Rat hval[HS];
static int hfind(const char *s,int len){
    unsigned h=2166136261u; for(int i=0;i<len;i++){ h^=(unsigned char)s[i]; h*=16777619u; }
    int i=h&(HS-1);
    while(hkey[i]){ if((int)strlen(hkey[i])==len && !memcmp(hkey[i],s,len)) return i; i=(i+1)&(HS-1); }
    return i;
}

static int errts, errtl;
static int eval(int i, Rat *out){
    Node *n=&nodes[i]; Rat a,b; int e;
    switch(n->type){
    case 'N': *out=rcopy(n->val); return 0;
    case 'V': {
        int h=hfind(line+n->ts,n->tl);
        if(!hkey[h]){ errts=n->ts; errtl=n->tl; return 1; }
        *out=rcopy(hval[h]); return 0;
    }
    case 'u':
        e=eval(n->l,&a); if(e) return e;
        if(a.p.n) a.neg=!a.neg;
        *out=a; return 0;
    case '+': case '-': case '*': case '/': case '^':
        e=eval(n->l,&a); if(e) return e;
        e=eval(n->r,&b); if(e){ rfree(&a); return e; }
        if(n->type=='+') *out=radd(a,b,0);
        else if(n->type=='-') *out=radd(a,b,1);
        else if(n->type=='*') *out=rmul(a,b);
        else if(n->type=='/'){
            if(b.p.n==0){ rfree(&a); rfree(&b); return 2; }
            *out=rdiv(a,b);
        } else {
            if(!bisone(b.q)){ rfree(&a); rfree(&b); return 3; }
            if(b.p.n>1 || (b.p.n==1 && b.p.d[0]>1000)){ rfree(&a); rfree(&b); return 4; }
            int ex=b.p.n?(int)b.p.d[0]:0; int neg=b.neg;
            if(neg && a.p.n==0){ rfree(&a); rfree(&b); return 2; }
            if(ex==0) *out=rmake(0,bfromu64(1),bfromu64(1));
            else {
                Big P=bpow(a.p,ex), Q=bpow(a.q,ex); int sg=a.neg&&(ex&1);
                if(neg){ Big t=P;P=Q;Q=t; }
                Rat r; r.neg=sg; r.p=P; r.q=Q; *out=r;
            }
        }
        rfree(&a); rfree(&b); return 0;
    case 'F': {
        e=eval(n->l,&a); if(e) return e;
        Rat r;
        switch(n->func){
        case 0: case 1: {
            if(bisone(a.q)){ r=rcopy(a); break; }
            Big Q,R; bdivmod(a.p,a.q,&Q,&R); bfree(&R);
            Big one=bfromu64(1);
            int up = (n->func==0)? a.neg : !a.neg;
            if(up){ Big t=badd(Q,one); bfree(&Q); Q=t; }
            bfree(&one);
            r=rmake(a.neg,Q,bfromu64(1));
            break;
        }
        case 2: {
            Big N2=badd(a.p,a.p), N=badd(N2,a.q), D=badd(a.q,a.q), Q;
            bdivmod(N,D,&Q,NULL); bfree(&N2); bfree(&N); bfree(&D);
            r=rmake(a.neg,Q,bfromu64(1)); break;
        }
        case 3: r=rcopy(a); r.neg=0; break;
        case 4: r=rmake(a.neg,bcopy(a.p),bfromu64(1)); break;
        default: r=rmake(0,bcopy(a.q),bfromu64(1)); break;
        }
        rfree(&a); *out=r; return 0;
    }
    }
    return 0;
}

static void printrat(Rat a){
    char *ps=btodec(a.p);
    if(a.neg) putchar('-');
    fputs(ps,stdout); free(ps);
    if(!bisone(a.q)){ char *qs=btodec(a.q); putchar('/'); fputs(qs,stdout); free(qs); }
    putchar('\n');
}
static void printplaces(Rat a,int K){
    Big ten=bfromu64(10); Big pw=bpow(ten,K); bfree(&ten);
    Big N=bmul(a.p,pw), N2=badd(N,N), NN=badd(N2,a.q), D=badd(a.q,a.q), R;
    bdivmod(NN,D,&R,NULL);
    bfree(&pw); bfree(&N); bfree(&N2); bfree(&NN); bfree(&D);
    int neg=a.neg && R.n>0;
    char *s=btodec(R); bfree(&R);
    int L=(int)strlen(s);
    if(neg) putchar('-');
    if(K==0){ fputs(s,stdout); }
    else {
        char *buf=malloc(L+K+3); int bl=0;
        for(int i=L;i<K+1;i++) buf[bl++]='0';
        memcpy(buf+bl,s,L); bl+=L;
        fwrite(buf,1,bl-K,stdout); putchar('.'); fwrite(buf+bl-K,1,K,stdout);
        free(buf);
    }
    putchar('\n'); free(s);
}

static int isletter(char c){ return (c>='a'&&c<='z')||(c>='A'&&c<='Z')||c=='_'; }
static int isdig(char c){ return c>='0'&&c<='9'; }

static void process(const char *ln){
    int L=(int)strlen(ln);
    int blank=1; for(int i=0;i<L;i++) if(ln[i]!=' '&&ln[i]!='\t'){blank=0;break;}
    if(blank) return;
    line=ln;
    toks=malloc(sizeof(Tok)*(L+2)); ntok=0;
    int bad=0;
    for(int i=0;i<L && !bad;){
        char c=ln[i];
        if(c==' '||c=='\t'){i++;continue;}
        Tok t; t.s=i; t.hasdot=0;
        if(isdig(c)){
            while(i<L&&isdig(ln[i])) i++;
            if(i+1<L && ln[i]=='.' && isdig(ln[i+1])){ i++; t.hasdot=1; while(i<L&&isdig(ln[i])) i++; }
            t.type='n';
        } else if(isletter(c)){
            while(i<L&&(isletter(ln[i])||isdig(ln[i]))) i++;
            t.type='a';
        } else if(strchr("+-*/^()=:",c)){ i++; t.type=c; }
        else { bad=1; break; }
        t.len=i-t.s; toks[ntok++]=t;
    }
    nodes=malloc(sizeof(Node)*(ntok*2+10)); nnodes=0;
    int assign=0, places=-1, root=-1;
    if(!bad){
        pos=0;
        if(ntok>=2 && toks[0].type=='a' && isfunc(0)<0 && toks[1].type=='='){
            assign=1; pos=2; root=parse_expr();
            if(root<0||pos!=ntok) bad=1;
        } else {
            root=parse_expr();
            if(root<0) bad=1;
            else if(pos<ntok){
                if(toks[pos].type==':'){
                    pos++;
                    if(pos<ntok && toks[pos].type=='n' && !toks[pos].hasdot){
                        const char *s=ln+toks[pos].s; int l=toks[pos].len, k=0;
                        while(k<l-1 && s[k]=='0') k++;
                        if(l-k>3) bad=1;
                        else { int v=0; for(;k<l;k++) v=v*10+(s[k]-'0'); if(v>100) bad=1; else places=v; }
                        pos++;
                        if(pos!=ntok) bad=1;
                    } else bad=1;
                } else bad=1;
            }
        }
    }
    if(bad){ puts("ERROR syntax"); }
    else {
        Rat v; int e=eval(root,&v);
        if(e==1) printf("ERROR undefined variable %.*s\n",errtl,ln+errts);
        else if(e==2) puts("ERROR division by zero");
        else if(e==3) puts("ERROR non-integer exponent");
        else if(e==4) puts("ERROR exponent too large");
        else {
            if(assign){
                int h=hfind(ln+toks[0].s,toks[0].len);
                if(!hkey[h]){ char *k=malloc(toks[0].len+1); memcpy(k,ln+toks[0].s,toks[0].len); k[toks[0].len]=0; hkey[h]=k; }
                else rfree(&hval[h]);
                hval[h]=rcopy(v);
                printrat(v);
            } else if(places>=0) printplaces(v,places);
            else printrat(v);
            rfree(&v);
        }
    }
    for(int i=0;i<nnodes;i++) if(nodes[i].hasval) rfree(&nodes[i].val);
    free(nodes); free(toks);
}

int main(void){
    static char buf[1<<17];
    while(fgets(buf,sizeof buf,stdin)){
        size_t l=strlen(buf);
        if(l>0 && buf[l-1]=='\n') buf[--l]=0;
        process(buf);
    }
    return 0;
}
```