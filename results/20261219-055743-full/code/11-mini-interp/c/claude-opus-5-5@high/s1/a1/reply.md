The program lexes the whole input, parses and checks it, and only then runs it as a tree-walking interpreter.

**Lexing**
- Every token records its line.
- Any bad character, or an integer literal above 9223372036854775807, becomes an `INVALID` token.
- A final `EOF` token takes the line of the last real token, so "program ends too early" reports that line.

**Parsing and static checks**
- A recursive-descent parser follows the grammar and looks one token ahead. It stops at the first token that cannot continue a valid program and prints `SYNTAX ERROR line N`. That token is also the first one that breaks the grammar.
- The static rules are checked at the moment the offending token is read:
  - loop depth for `break` and `continue`;
  - an "inside a function" flag for `return`;
  - a table of function names;
  - each function's parameter list;
  - a stack of names declared by `let` in each block.
- An assignment is parsed as an expression first. When an `=` follows, the expression must be a plain variable with zero or more indexes and no parentheses. Otherwise the error is at the `=`.

**Runtime**
- Variables live on one stack. Each function call has a base index, and name lookup never searches below it, so a function cannot see top-level or caller variables.
- Arguments are pushed with no name while they are evaluated and only named afterwards. This stops one argument from hiding a variable used by a later argument.
- Overflow is checked with the GCC `__builtin_*_overflow` builtins.
- While an array is being printed it is flagged, so a cycle prints as `[...]`.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>

enum { T_INT, T_IDENT, T_FN, T_LET, T_IF, T_ELSE, T_WHILE, T_BREAK, T_CONTINUE, T_RETURN, T_PRINT, T_ARRAY, T_LEN,
 T_PLUS, T_MINUS, T_STAR, T_SLASH, T_PCT, T_EQ, T_NE, T_LT, T_LE, T_GT, T_GE, T_AND, T_OR, T_NOT, T_ASSIGN,
 T_LP, T_RP, T_LB, T_RB, T_LC, T_RC, T_COMMA, T_SEMI, T_INVALID, T_EOF };

typedef struct { int t, line, id; long long v; } Tok;
static char *src; static int srclen;
static Tok *toks; static int ntok, tokcap;
static char **names; static int nnames, namecap;
#define HS 65536
static int htab[HS];

static int intern(const char *s, int len){
    unsigned h=5381; for(int i=0;i<len;i++) h=h*33+(unsigned char)s[i]; h&=HS-1;
    while(htab[h]){ int id=htab[h]-1; if((int)strlen(names[id])==len && !memcmp(names[id],s,len)) return id; h=(h+1)&(HS-1);}
    if(nnames==namecap){ namecap=namecap?namecap*2:64; names=realloc(names,sizeof(char*)*namecap);}
    char *c=malloc(len+1); memcpy(c,s,len); c[len]=0; names[nnames]=c; htab[h]=nnames+1; return nnames++;
}
static void addtok(int t,int line,long long v,int id){
    if(ntok==tokcap){ tokcap=tokcap?tokcap*2:256; toks=realloc(toks,sizeof(Tok)*tokcap);}
    toks[ntok].t=t; toks[ntok].line=line; toks[ntok].v=v; toks[ntok].id=id; ntok++;
}
static const char *kws[]={"fn","let","if","else","while","break","continue","return","print","array","len"};
static void lex(void){
    int line=1,i=0;
    while(i<srclen){
        char c=src[i];
        if(c=='\n'){line++;i++;continue;}
        if(c==' '||c=='\t'){i++;continue;}
        if(c=='#'){while(i<srclen&&src[i]!='\n')i++;continue;}
        if(c>='0'&&c<='9'){
            long long v=0; int bad=0;
            while(i<srclen&&src[i]>='0'&&src[i]<='9'){
                int d=src[i]-'0';
                if(!bad){ if(v>(LLONG_MAX-d)/10) bad=1; else v=v*10+d; }
                i++;
            }
            addtok(bad?T_INVALID:T_INT,line,v,0); continue;
        }
        if((c>='a'&&c<='z')||(c>='A'&&c<='Z')||c=='_'){
            int st=i;
            while(i<srclen&&((src[i]>='a'&&src[i]<='z')||(src[i]>='A'&&src[i]<='Z')||src[i]=='_'||(src[i]>='0'&&src[i]<='9'))) i++;
            int len=i-st, kw=-1;
            for(int k=0;k<11;k++) if((int)strlen(kws[k])==len && !memcmp(kws[k],src+st,len)) {kw=k;break;}
            if(kw>=0) addtok(T_FN+kw,line,0,0);
            else addtok(T_IDENT,line,0,intern(src+st,len));
            continue;
        }
        char n=(i+1<srclen)?src[i+1]:0;
        int t=T_INVALID,l=1;
        switch(c){
            case '+':t=T_PLUS;break; case '-':t=T_MINUS;break; case '*':t=T_STAR;break;
            case '/':t=T_SLASH;break; case '%':t=T_PCT;break;
            case '=': if(n=='='){t=T_EQ;l=2;} else t=T_ASSIGN; break;
            case '!': if(n=='='){t=T_NE;l=2;} else t=T_NOT; break;
            case '<': if(n=='='){t=T_LE;l=2;} else t=T_LT; break;
            case '>': if(n=='='){t=T_GE;l=2;} else t=T_GT; break;
            case '&': if(n=='&'){t=T_AND;l=2;} break;
            case '|': if(n=='|'){t=T_OR;l=2;} break;
            case '(':t=T_LP;break; case ')':t=T_RP;break; case '[':t=T_LB;break; case ']':t=T_RB;break;
            case '{':t=T_LC;break; case '}':t=T_RC;break; case ',':t=T_COMMA;break; case ';':t=T_SEMI;break;
        }
        addtok(t,line,0,0); i+=l;
    }
    addtok(T_EOF, ntok?toks[ntok-1].line:1,0,0);
}

/* AST */
enum { E_INT, E_VAR, E_CALL, E_NEWARR, E_LEN, E_LIT, E_INDEX, E_NEG, E_NOT, E_BIN, E_AND, E_OR };
typedef struct Expr Expr;
struct Expr { int k, line, paren, id; long long v; Expr *a,*b; Expr **args; int nargs, cap; };
enum { S_LET, S_ASSIGN, S_EXPR, S_PRINT, S_IF, S_WHILE, S_BREAK, S_CONTINUE, S_RETURN, S_BLOCK };
typedef struct Stmt Stmt;
struct Stmt { int k, line, id; Expr *e; Expr **idx; int *idxl; int nidx; Stmt **list; int n, cap; Stmt *a,*b; };
typedef struct { int np; int *params; Stmt *body; } Func;
static Func **funcs;

static int p;
static void synerr(int line){ printf("SYNTAX ERROR line %d\n",line); exit(0); }
static Tok *cur(void){ return &toks[p]; }
static void expect(int t){ if(toks[p].t!=t) synerr(toks[p].line); p++; }
static Expr *newexpr(int k,int line){ Expr *e=calloc(1,sizeof(Expr)); e->k=k; e->line=line; return e; }
static Stmt *newstmt(int k,int line){ Stmt *s=calloc(1,sizeof(Stmt)); s->k=k; s->line=line; return s; }
static void addarg(Expr *e, Expr *a){ if(e->nargs==e->cap){ e->cap=e->cap?e->cap*2:4; e->args=realloc(e->args,sizeof(Expr*)*e->cap);} e->args[e->nargs++]=a; }
static void addst(Stmt *s, Stmt *a){ if(s->n==s->cap){ s->cap=s->cap?s->cap*2:4; s->list=realloc(s->list,sizeof(Stmt*)*s->cap);} s->list[s->n++]=a; }

static int *decl; static int decltop, declcap, curbase;
static void declpush(int id){ if(decltop==declcap){ declcap=declcap?declcap*2:64; decl=realloc(decl,sizeof(int)*declcap);} decl[decltop++]=id; }
static int loopdepth, infunc;

static Expr *parse_expr(void);
static void parse_args(Expr *e,int close){
    if(cur()->t==close){p++;return;}
    for(;;){ addarg(e,parse_expr()); if(cur()->t==T_COMMA){p++;continue;} expect(close); break; }
}
static Expr *parse_primary(void){
    Tok *t=cur(); Expr *e;
    switch(t->t){
    case T_INT: e=newexpr(E_INT,t->line); e->v=t->v; p++; return e;
    case T_IDENT: p++;
        if(cur()->t==T_LP){ p++; e=newexpr(E_CALL,t->line); e->id=t->id; parse_args(e,T_RP); return e; }
        e=newexpr(E_VAR,t->line); e->id=t->id; return e;
    case T_ARRAY: case T_LEN:
        p++; e=newexpr(t->t==T_ARRAY?E_NEWARR:E_LEN,t->line); expect(T_LP); e->a=parse_expr(); expect(T_RP); return e;
    case T_LP: p++; e=parse_expr(); expect(T_RP); e->paren=1; return e;
    case T_LB: p++; e=newexpr(E_LIT,t->line); parse_args(e,T_RB); return e;
    default: synerr(t->line);
    }
    return NULL;
}
static Expr *parse_postfix(void){
    Expr *e=parse_primary();
    while(cur()->t==T_LB){ int line=cur()->line; p++; Expr *i=parse_expr(); expect(T_RB);
        Expr *n=newexpr(E_INDEX,line); n->a=e; n->b=i; e=n; }
    return e;
}
static Expr *parse_unary(void){
    Tok *t=cur();
    if(t->t==T_MINUS||t->t==T_NOT){ p++; Expr *o=parse_unary(); Expr *e=newexpr(t->t==T_MINUS?E_NEG:E_NOT,t->line); e->a=o; return e; }
    return parse_postfix();
}
static Expr *mkbin(int op,int line,Expr *l,Expr *r){ Expr *e=newexpr(E_BIN,line); e->id=op; e->a=l; e->b=r; return e; }
static Expr *parse_product(void){
    Expr *l=parse_unary();
    while(cur()->t==T_STAR||cur()->t==T_SLASH||cur()->t==T_PCT){ Tok *t=cur(); p++; Expr *r=parse_unary(); l=mkbin(t->t,t->line,l,r); }
    return l;
}
static Expr *parse_sum(void){
    Expr *l=parse_product();
    while(cur()->t==T_PLUS||cur()->t==T_MINUS){ Tok *t=cur(); p++; Expr *r=parse_product(); l=mkbin(t->t,t->line,l,r); }
    return l;
}
static Expr *parse_relation(void){
    Expr *l=parse_sum(); int t=cur()->t;
    if(t==T_LT||t==T_LE||t==T_GT||t==T_GE){ Tok *k=cur(); p++; Expr *r=parse_sum(); l=mkbin(k->t,k->line,l,r); }
    return l;
}
static Expr *parse_equality(void){
    Expr *l=parse_relation(); int t=cur()->t;
    if(t==T_EQ||t==T_NE){ Tok *k=cur(); p++; Expr *r=parse_relation(); l=mkbin(k->t,k->line,l,r); }
    return l;
}
static Expr *parse_and(void){
    Expr *l=parse_equality();
    while(cur()->t==T_AND){ int line=cur()->line; p++; Expr *r=parse_equality(); Expr *e=newexpr(E_AND,line); e->a=l; e->b=r; l=e; }
    return l;
}
static Expr *parse_expr(void){
    Expr *l=parse_and();
    while(cur()->t==T_OR){ int line=cur()->line; p++; Expr *r=parse_and(); Expr *e=newexpr(E_OR,line); e->a=l; e->b=r; l=e; }
    return l;
}
static Stmt *parse_stmt(void);
static Stmt *parse_block(int *pre,int npre){
    Tok *t=cur(); expect(T_LC);
    Stmt *s=newstmt(S_BLOCK,t->line);
    int sb=curbase, st=decltop;
    curbase=decltop;
    for(int i=0;i<npre;i++) declpush(pre[i]);
    while(cur()->t!=T_RC) addst(s,parse_stmt());
    p++;
    curbase=sb; decltop=st;
    return s;
}
static Stmt *parse_if(void){
    Tok *t=cur(); p++;
    Stmt *s=newstmt(S_IF,t->line);
    expect(T_LP); s->e=parse_expr(); expect(T_RP);
    s->a=parse_block(NULL,0);
    if(cur()->t==T_ELSE){
        p++;
        if(cur()->t==T_IF) s->b=parse_if();
        else if(cur()->t==T_LC) s->b=parse_block(NULL,0);
        else synerr(cur()->line);
    }
    return s;
}
static Stmt *parse_stmt(void){
    Tok *t=cur(); Stmt *s;
    switch(t->t){
    case T_LET: {
        p++; Tok *n=cur(); if(n->t!=T_IDENT) synerr(n->line);
        for(int i=curbase;i<decltop;i++) if(decl[i]==n->id) synerr(n->line);
        p++; s=newstmt(S_LET,t->line); s->id=n->id;
        expect(T_ASSIGN); s->e=parse_expr(); expect(T_SEMI);
        declpush(n->id);
        return s; }
    case T_PRINT: p++; s=newstmt(S_PRINT,t->line); s->e=parse_expr(); expect(T_SEMI); return s;
    case T_IF: return parse_if();
    case T_WHILE:
        p++; s=newstmt(S_WHILE,t->line); expect(T_LP); s->e=parse_expr(); expect(T_RP);
        loopdepth++; s->a=parse_block(NULL,0); loopdepth--; return s;
    case T_BREAK: case T_CONTINUE:
        if(!loopdepth) synerr(t->line);
        p++; s=newstmt(t->t==T_BREAK?S_BREAK:S_CONTINUE,t->line); expect(T_SEMI); return s;
    case T_RETURN:
        if(!infunc) synerr(t->line);
        p++; s=newstmt(S_RETURN,t->line);
        if(cur()->t!=T_SEMI) s->e=parse_expr();
        expect(T_SEMI); return s;
    case T_LC: return parse_block(NULL,0);
    default: {
        Expr *e=parse_expr();
        if(cur()->t==T_ASSIGN){
            int cnt=0; Expr *x=e;
            while(x->k==E_INDEX && !x->paren){ cnt++; x=x->a; }
            if(x->k!=E_VAR || x->paren) synerr(cur()->line);
            p++;
            s=newstmt(S_ASSIGN,x->line); s->id=x->id; s->nidx=cnt;
            s->idx=malloc(sizeof(Expr*)*(cnt+1)); s->idxl=malloc(sizeof(int)*(cnt+1));
            x=e; for(int i=cnt-1;i>=0;i--){ s->idx[i]=x->b; s->idxl[i]=x->line; x=x->a; }
            s->e=parse_expr(); expect(T_SEMI); return s;
        }
        expect(T_SEMI);
        s=newstmt(S_EXPR,t->line); s->e=e; return s; }
    }
}
static void parse_fn(void){
    p++; Tok *nt=cur(); if(nt->t!=T_IDENT) synerr(nt->line); p++;
    if(funcs[nt->id]) synerr(nt->line);
    Func *f=calloc(1,sizeof(Func)); funcs[nt->id]=f;
    f->params=malloc(sizeof(int)*(ntok+1));
    expect(T_LP);
    if(cur()->t==T_IDENT){
        f->params[f->np++]=cur()->id; p++;
        while(cur()->t==T_COMMA){
            p++; Tok *pt=cur(); if(pt->t!=T_IDENT) synerr(pt->line);
            for(int i=0;i<f->np;i++) if(f->params[i]==pt->id) synerr(pt->line);
            f->params[f->np++]=pt->id; p++;
        }
    }
    expect(T_RP);
    infunc=1; f->body=parse_block(f->params,f->np); infunc=0;
}

/* runtime */
typedef struct Arr Arr;
typedef struct { int tag; union { long long i; Arr *a; }; } Val;
struct Arr { long long n; Val *e; int printing; };
static int *vname; static Val *vval; static int vtop, vcap, fbase, depth;
static Val retval;
static void rterr(int line,const char *k){ printf("RUNTIME ERROR line %d: %s\n",line,k); exit(0); }
static void vpush(int id,Val v){
    if(vtop==vcap){ vcap=vcap?vcap*2:256; vname=realloc(vname,sizeof(int)*vcap); vval=realloc(vval,sizeof(Val)*vcap);}
    vname[vtop]=id; vval[vtop]=v; vtop++;
}
static int findvar(int id,int line){
    for(int i=vtop-1;i>=fbase;i--) if(vname[i]==id) return i;
    rterr(line,"undefined variable"); return -1;
}
static Val mkint(long long x){ Val v; v.tag=0; v.i=x; return v; }
static Val mkarr(Arr *a){ Val v; v.tag=1; v.a=a; return v; }
static Arr *newarr(long long n){ Arr *a=malloc(sizeof(Arr)); a->n=n; a->e=calloc(n?n:1,sizeof(Val)); a->printing=0; return a; }
static int exec(Stmt *s);
static int exec_list(Stmt **l,int n){ for(int i=0;i<n;i++){ int r=exec(l[i]); if(r) return r; } return 0; }
static int exec_block(Stmt *s){ int sv=vtop; int r=exec_list(s->list,s->n); vtop=sv; return r; }

static Val doindex(Val a,Val i,int line){
    if(a.tag!=1||i.tag!=0) rterr(line,"type error");
    if(i.i<0||i.i>=a.a->n) rterr(line,"index out of range");
    return a.a->e[i.i];
}
static Val eval(Expr *e){
    switch(e->k){
    case E_INT: return mkint(e->v);
    case E_VAR: return vval[findvar(e->id,e->line)];
    case E_CALL: {
        Func *f=funcs[e->id];
        if(!f) rterr(e->line,"undefined function");
        if(f->np!=e->nargs) rterr(e->line,"wrong argument count");
        int start=vtop;
        for(int i=0;i<e->nargs;i++){ Val v=eval(e->args[i]); vpush(-1,v); }
        if(depth>=1000) rterr(e->line,"stack overflow");
        for(int i=0;i<f->np;i++) vname[start+i]=f->params[i];
        int sb=fbase; fbase=start; depth++;
        int r=exec_list(f->body->list,f->body->n);
        depth--; fbase=sb; vtop=start;
        return r==3?retval:mkint(0);
    }
    case E_NEWARR: {
        Val v=eval(e->a);
        if(v.tag!=0) rterr(e->line,"type error");
        if(v.i<0) rterr(e->line,"negative size");
        return mkarr(newarr(v.i));
    }
    case E_LEN: {
        Val v=eval(e->a);
        if(v.tag!=1) rterr(e->line,"type error");
        return mkint(v.a->n);
    }
    case E_LIT: {
        Arr *a=newarr(e->nargs);
        for(int i=0;i<e->nargs;i++) a->e[i]=eval(e->args[i]);
        return mkarr(a);
    }
    case E_INDEX: { Val a=eval(e->a); Val i=eval(e->b); return doindex(a,i,e->line); }
    case E_NEG: { Val v=eval(e->a); if(v.tag) rterr(e->line,"type error"); if(v.i==LLONG_MIN) rterr(e->line,"overflow"); return mkint(-v.i); }
    case E_NOT: { Val v=eval(e->a); if(v.tag) rterr(e->line,"type error"); return mkint(v.i==0); }
    case E_AND: {
        Val l=eval(e->a); if(l.tag) rterr(e->line,"type error");
        if(!l.i) return mkint(0);
        Val r=eval(e->b); if(r.tag) rterr(e->line,"type error");
        return mkint(r.i!=0);
    }
    case E_OR: {
        Val l=eval(e->a); if(l.tag) rterr(e->line,"type error");
        if(l.i) return mkint(1);
        Val r=eval(e->b); if(r.tag) rterr(e->line,"type error");
        return mkint(r.i!=0);
    }
    case E_BIN: {
        Val l=eval(e->a); Val r=eval(e->b); int op=e->id;
        if(op==T_EQ||op==T_NE){
            if(l.tag!=r.tag) rterr(e->line,"type error");
            int eq=l.tag?(l.a==r.a):(l.i==r.i);
            return mkint(op==T_EQ?eq:!eq);
        }
        if(l.tag||r.tag) rterr(e->line,"type error");
        long long a=l.i,b=r.i,res;
        switch(op){
        case T_PLUS: if(__builtin_add_overflow(a,b,&res)) rterr(e->line,"overflow"); return mkint(res);
        case T_MINUS: if(__builtin_sub_overflow(a,b,&res)) rterr(e->line,"overflow"); return mkint(res);
        case T_STAR: if(__builtin_mul_overflow(a,b,&res)) rterr(e->line,"overflow"); return mkint(res);
        case T_SLASH: if(b==0) rterr(e->line,"division by zero"); if(a==LLONG_MIN&&b==-1) rterr(e->line,"overflow"); return mkint(a/b);
        case T_PCT: if(b==0) rterr(e->line,"division by zero"); if(b==-1) return mkint(0); return mkint(a%b);
        case T_LT: return mkint(a<b);
        case T_LE: return mkint(a<=b);
        case T_GT: return mkint(a>b);
        case T_GE: return mkint(a>=b);
        }
    }
    }
    return mkint(0);
}
static void printval(Val v){
    if(v.tag==0){ printf("%lld",v.i); return; }
    Arr *a=v.a;
    if(a->printing){ fputs("[...]",stdout); return; }
    a->printing=1; putchar('[');
    for(long long i=0;i<a->n;i++){ if(i) fputs(", ",stdout); printval(a->e[i]); }
    putchar(']'); a->printing=0;
}
static int exec(Stmt *s){
    switch(s->k){
    case S_LET: { Val v=eval(s->e); vpush(s->id,v); return 0; }
    case S_ASSIGN: {
        int vi=findvar(s->id,s->line);
        if(s->nidx==0){ Val v=eval(s->e); vval[vi]=v; return 0; }
        Val c=vval[vi];
        for(int j=0;j<s->nidx-1;j++){ Val iv=eval(s->idx[j]); c=doindex(c,iv,s->idxl[j]); }
        Val last=eval(s->idx[s->nidx-1]);
        Val v=eval(s->e);
        int ln=s->idxl[s->nidx-1];
        if(c.tag!=1||last.tag!=0) rterr(ln,"type error");
        if(last.i<0||last.i>=c.a->n) rterr(ln,"index out of range");
        c.a->e[last.i]=v; return 0;
    }
    case S_EXPR: eval(s->e); return 0;
    case S_PRINT: { Val v=eval(s->e); printval(v); putchar('\n'); return 0; }
    case S_IF: {
        Val c=eval(s->e); if(c.tag) rterr(s->line,"type error");
        if(c.i) return exec_block(s->a);
        if(s->b) return exec(s->b);
        return 0;
    }
    case S_WHILE:
        for(;;){
            Val c=eval(s->e); if(c.tag) rterr(s->line,"type error");
            if(!c.i) break;
            int r=exec_block(s->a);
            if(r==1) break;
            if(r==3) return 3;
        }
        return 0;
    case S_BREAK: return 1;
    case S_CONTINUE: return 2;
    case S_RETURN: retval=s->e?eval(s->e):mkint(0); return 3;
    case S_BLOCK: return exec_block(s);
    }
    return 0;
}

int main(void){
    size_t cap=1<<16,len=0; src=malloc(cap);
    for(;;){ if(len==cap){cap*=2;src=realloc(src,cap);} size_t r=fread(src+len,1,cap-len,stdin); if(!r) break; len+=r; }
    srclen=(int)len;
    lex();
    funcs=calloc(nnames+1,sizeof(Func*));
    Stmt *top=newstmt(S_BLOCK,1);
    curbase=0; decltop=0;
    while(cur()->t!=T_EOF){
        if(cur()->t==T_FN) parse_fn();
        else addst(top,parse_stmt());
    }
    static char obuf[1<<16];
    setvbuf(stdout,obuf,_IOFBF,sizeof obuf);
    fbase=0; depth=0;
    exec_list(top->list,top->n);
    fflush(stdout);
    return 0;
}
```