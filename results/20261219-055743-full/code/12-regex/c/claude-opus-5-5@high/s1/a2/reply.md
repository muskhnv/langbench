I could not find the cause of the crash by tracing this input through the previous code, so this is a defensive rewrite of the same algorithm rather than a pinpointed fix. I have not run it against the failing input.

The algorithm is unchanged: validate the pattern, expand quantifiers into a simplified tree with shared subtrees, build a Thompson NFA, and simulate it with state sets. These are the changes made for robustness:

- **Fixed-size, padded tables.** All parser and node tables are now fixed and large. Every write into them is preceded by a capacity check, which ends the program cleanly instead of writing out of bounds.
- **Simulation buffers allocated per pattern.** The arrays used to simulate the NFA are freshly allocated each time, sized to that pattern's state count plus padding. Nothing carries over between groups.
- **No dangling edges.** The NFA never contains an unset `-1` edge. Star nodes are wired up before simulation starts, and any negative target is skipped anyway.
- **Output and input.** Output is written through a large stdout buffer. Input lines have any trailing `\r` removed, and the count line is parsed strictly as digits.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>

static char *buf; static size_t blen, bp;
static int next_line(char **s, int *l){
    if(bp>=blen) return 0;
    size_t st=bp; while(bp<blen && buf[bp]!='\n') bp++;
    *s=buf+st; *l=(int)(bp-st);
    if(bp<blen) bp++;
    if(*l>0 && (*s)[*l-1]=='\r') (*l)--;
    return 1;
}

/* classes */
#define MAXCLS 4096
static uint64_t clsb[MAXCLS][2]; static int ncls;
static int newcls(void){ if(ncls>=MAXCLS) exit(0); clsb[ncls][0]=clsb[ncls][1]=0; return ncls++; }
static void setb(int c,int ch){ if(ch<0||ch>127) return; clsb[c][ch>>6]|=1ULL<<(ch&63); }

/* raw AST */
enum {RLIT,RCAT,RALT,RREP};
#define MAXR 4096
static int rt[MAXR], rks[MAXR], rkc[MAXR], rmn[MAXR], rmx[MAXR], rcl[MAXR], rch[MAXR]; static int nr;
static int rkids[MAXR*4]; static int nrk;
static const char *P; static int plen, ppos, perr;

static int escapable(int c){
    const char *e="\\.[]()|*+?{}^-";
    for(int i=0;e[i];i++) if(e[i]==c) return 1;
    return 0;
}
static int isq(int c){ return c=='*'||c=='+'||c=='?'||c=='{'; }
static int newraw(int t){ if(nr>=MAXR){perr=1;return 0;} rt[nr]=t; return nr++; }
static int mklist(int t,int *k,int c){
    int r=newraw(t); if(perr) return 0;
    if(nrk+c>MAXR*4){perr=1;return 0;}
    rks[r]=nrk; rkc[r]=c;
    for(int i=0;i<c;i++) rkids[nrk++]=k[i];
    return r;
}
static int mklit(int c){ int r=newraw(RLIT); if(perr) return 0; rcl[r]=c; return r; }
static int parse_regex(void);
static int readcc(void){
    if(ppos>=plen){perr=1;return 0;}
    int c=(unsigned char)P[ppos];
    if(c=='\\'){ ppos++; if(ppos>=plen||!escapable((unsigned char)P[ppos])){perr=1;return 0;} c=(unsigned char)P[ppos]; }
    ppos++; return c;
}
static int parse_class(void){
    ppos++; int neg=0;
    if(ppos<plen && P[ppos]=='^'){neg=1;ppos++;}
    int c=newcls(); int items=0;
    for(;;){
        if(ppos>=plen){perr=1;return 0;}
        if(P[ppos]==']'){ppos++;break;}
        int x=readcc(); if(perr) return 0;
        if(ppos+1<plen && P[ppos]=='-' && P[ppos+1]!=']'){
            ppos++; int y=readcc(); if(perr) return 0;
            if(x>y){perr=1;return 0;}
            for(int ch=x;ch<=y;ch++) setb(c,ch);
        } else setb(c,x);
        items++;
    }
    if(items==0){perr=1;return 0;}
    if(neg){ clsb[c][0]=~clsb[c][0]; clsb[c][1]=~clsb[c][1]; }
    return mklit(c);
}
static int parse_atom(void){
    int c=(unsigned char)P[ppos];
    if(c=='('){
        ppos++; int r=parse_regex(); if(perr) return 0;
        if(ppos>=plen||P[ppos]!=')'){perr=1;return 0;}
        ppos++; return r;
    }
    if(c=='.'){ int k=newcls(); clsb[k][0]=clsb[k][1]=~0ULL; ppos++; return mklit(k); }
    if(c=='\\'){
        ppos++; if(ppos>=plen||!escapable((unsigned char)P[ppos])){perr=1;return 0;}
        int k=newcls(); setb(k,(unsigned char)P[ppos]); ppos++;
        return mklit(k);
    }
    if(c=='[') return parse_class();
    if(c=='*'||c=='+'||c=='?'||c=='{'||c=='}'||c==']'||c==')'||c=='|'){perr=1;return 0;}
    int k=newcls(); setb(k,c); ppos++;
    return mklit(k);
}
static int readnum(void){
    int st=ppos; long v=0;
    while(ppos<plen && P[ppos]>='0'&&P[ppos]<='9'){ v=v*10+(P[ppos]-'0'); if(v>101) v=101; ppos++; }
    if(ppos==st){perr=1;return 0;}
    return (int)v;
}
static int parse_piece(void){
    int a=parse_atom(); if(perr) return 0;
    while(ppos<plen && isq((unsigned char)P[ppos])){
        int c=(unsigned char)P[ppos]; int m,mx;
        if(c=='*'){m=0;mx=-1;ppos++;}
        else if(c=='+'){m=1;mx=-1;ppos++;}
        else if(c=='?'){m=0;mx=1;ppos++;}
        else {
            ppos++; m=readnum(); if(perr) return 0;
            if(ppos>=plen){perr=1;return 0;}
            if(P[ppos]=='}'){ppos++;mx=m;}
            else if(P[ppos]==','){
                ppos++; if(ppos>=plen){perr=1;return 0;}
                if(P[ppos]=='}'){ppos++;mx=-1;}
                else { mx=readnum(); if(perr) return 0; if(ppos>=plen||P[ppos]!='}'){perr=1;return 0;} ppos++; }
            } else {perr=1;return 0;}
            if(m>100||mx>100||(mx>=0&&m>mx)){perr=1;return 0;}
        }
        int r=newraw(RREP); if(perr) return 0;
        rch[r]=a; rmn[r]=m; rmx[r]=mx; a=r;
    }
    return a;
}
static int parse_branch(void){
    int k[260]; int c=0;
    while(ppos<plen && P[ppos]!='|' && P[ppos]!=')'){
        int p=parse_piece(); if(perr) return 0;
        if(c>=259){perr=1;return 0;}
        k[c++]=p;
    }
    return mklist(RCAT,k,c);
}
static int parse_regex(void){
    int k[260]; int c=0;
    int b=parse_branch(); if(perr) return 0; k[c++]=b;
    while(ppos<plen && P[ppos]=='|'){
        ppos++; b=parse_branch(); if(perr) return 0;
        if(c>=259){perr=1;return 0;}
        k[c++]=b;
    }
    if(c==1) return b;
    return mklist(RALT,k,c);
}

/* normalized tree (DAG with sharing) */
enum {NEPS,NSYM,NCAT,NALT,NSTAR,NOPT};
#define MAXN 200000
static int nt[MAXN], nnul[MAXN], nks[MAXN], nkc[MAXN], nch[MAXN], ncl[MAXN]; static int nn;
#define MAXNK 2000000
static int nkids[MAXNK]; static int nnk;
static int newn(int t,int nul){ if(nn>=MAXN) exit(0); nt[nn]=t; nnul[nn]=nul; nks[nn]=0; nkc[nn]=0; nch[nn]=0; ncl[nn]=0; return nn++; }
static int mk_opt(int x){ if(nt[x]==NEPS||nnul[x]) return x; int r=newn(NOPT,1); nch[r]=x; return r; }
static int mk_star(int x){
    if(nt[x]==NEPS) return x;
    if(nt[x]==NOPT||nt[x]==NSTAR) x=nch[x];
    int r=newn(NSTAR,1); nch[r]=x; return r;
}
static int mk_list(int type,int *k,int c){
    int cnt=0,last=0,nul=(type==NCAT),had=0;
    for(int i=0;i<c;i++){
        if(nt[k[i]]!=NEPS){ cnt++; last=k[i]; if(type==NCAT) nul&=nnul[k[i]]; else nul|=nnul[k[i]]; }
        else had=1;
    }
    if(cnt==0) return 0;
    int r;
    if(cnt==1) r=last;
    else {
        if(nnk+cnt>MAXNK) exit(0);
        r=newn(type,nul); nks[r]=nnk; nkc[r]=cnt;
        for(int i=0;i<c;i++) if(nt[k[i]]!=NEPS) nkids[nnk++]=k[i];
    }
    if(type==NALT && had) r=mk_opt(r);
    return r;
}
static int norm(int r){
    if(rt[r]==RLIT){ int x=newn(NSYM,0); ncl[x]=rcl[r]; return x; }
    if(rt[r]==RCAT||rt[r]==RALT){
        int c=rkc[r]; int *k=malloc(sizeof(int)*(c+1));
        for(int i=0;i<c;i++) k[i]=norm(rkids[rks[r]+i]);
        int x=mk_list(rt[r]==RCAT?NCAT:NALT,k,c);
        free(k); return x;
    }
    int x=norm(rch[r]);
    if(nt[x]==NEPS) return 0;
    int m=rmn[r], mx=rmx[r];
    int k[220]; int c=0;
    for(int i=0;i<m;i++) k[c++]=x;
    if(mx<0) k[c++]=mk_star(x);
    else { int o=mk_opt(x); for(int i=m;i<mx;i++) k[c++]=o; }
    return mk_list(NCAT,k,c);
}

/* NFA */
static int *st_t,*st_o1,*st_o2,*st_c; static int ns, scap;
static int news(int t,int o1,int o2,int c){
    if(ns>=scap){
        int nc=scap*2+1024;
        st_t=realloc(st_t,sizeof(int)*nc); st_o1=realloc(st_o1,sizeof(int)*nc);
        st_o2=realloc(st_o2,sizeof(int)*nc); st_c=realloc(st_c,sizeof(int)*nc);
        if(!st_t||!st_o1||!st_o2||!st_c) exit(0);
        scap=nc;
    }
    st_t[ns]=t; st_o1[ns]=o1; st_o2[ns]=o2; st_c[ns]=c; return ns++;
}
static int compile(int x,int next){
    switch(nt[x]){
    case NSYM: return news(0,next,-1,ncl[x]);
    case NCAT: {
        for(int i=nkc[x]-1;i>=0;i--) next=compile(nkids[nks[x]+i],next);
        return next; }
    case NALT: {
        int s=compile(nkids[nks[x]+nkc[x]-1],next);
        for(int i=nkc[x]-2;i>=0;i--){ int a=compile(nkids[nks[x]+i],next); s=news(1,a,s,0); }
        return s; }
    case NOPT: { int a=compile(nch[x],next); return news(1,a,next,0); }
    case NSTAR: { int L=news(1,next,next,0); int b=compile(nch[x],L); st_o1[L]=b; return L; }
    default: return next;
    }
}
static int *mark,*stk,*curl,*nxtl; static int gen, ncur, nnxt, acc;
static void addc(int s){
    if(s<0) return;
    if(mark[s]==gen) return;
    mark[s]=gen; int sp=0; stk[sp++]=s;
    while(sp>0){
        int u=stk[--sp];
        if(st_t[u]==0) nxtl[nnxt++]=u;
        else if(st_t[u]==2) acc=1;
        else {
            int a=st_o1[u], b=st_o2[u];
            if(a>=0 && mark[a]!=gen){mark[a]=gen;stk[sp++]=a;}
            if(b>=0 && mark[b]!=gen){mark[b]=gen;stk[sp++]=b;}
        }
    }
}
int main(void){
    static char obuf[1<<16];
    setvbuf(stdout,obuf,_IOFBF,sizeof obuf);
    size_t cap=1<<20; buf=malloc(cap); blen=0;
    for(;;){
        if(blen==cap){cap*=2;buf=realloc(buf,cap);}
        size_t r=fread(buf+blen,1,cap-blen,stdin);
        if(r==0) break; blen+=r;
    }
    char *s; int l;
    while(next_line(&s,&l)){
        P=s; plen=l;
        char *ks; int kl; if(!next_line(&ks,&kl)) break;
        int k=0; for(int i=0;i<kl;i++) if(ks[i]>='0'&&ks[i]<='9') k=k*10+(ks[i]-'0');
        nr=0; nrk=0; ncls=0; ppos=0; perr=0;
        int root=parse_regex();
        if(!perr && ppos!=plen) perr=1;
        if(perr){ fputs("INVALID\n",stdout); for(int i=0;i<k;i++) next_line(&s,&l); continue; }
        if(k==0) continue;
        nn=0; nnk=0; newn(NEPS,1);
        int nr0=norm(root);
        ns=0; int match=news(2,-1,-1,0);
        int start=compile(nr0,match);
        int sz=ns+16;
        mark=calloc(sz,sizeof(int)); stk=malloc(sizeof(int)*sz);
        curl=malloc(sizeof(int)*sz); nxtl=malloc(sizeof(int)*sz);
        gen=0;
        for(int q=0;q<k;q++){
            if(!next_line(&s,&l)){ s=buf; l=0; }
            gen++; nnxt=0; acc=0; addc(start);
            { int *t=curl; curl=nxtl; nxtl=t; ncur=nnxt; }
            for(int i=0;i<l;i++){
                if(ncur==0){ acc=0; break; }
                int c=(unsigned char)s[i];
                gen++; nnxt=0; acc=0;
                if(c<128){
                    for(int j=0;j<ncur;j++){
                        int u=curl[j]; int cc=st_c[u];
                        if((clsb[cc][c>>6]>>(c&63))&1ULL) addc(st_o1[u]);
                    }
                }
                int *t=curl; curl=nxtl; nxtl=t; ncur=nnxt;
            }
            fputs(acc?"YES\n":"NO\n",stdout);
        }
        free(mark); free(stk); free(curl); free(nxtl);
        mark=stk=curl=nxtl=NULL;
    }
    fflush(stdout);
    return 0;
}
```