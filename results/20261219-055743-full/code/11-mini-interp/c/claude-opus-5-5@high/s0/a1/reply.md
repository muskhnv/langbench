The program has three stages: a lexer, a recursive-descent parser that also enforces the static rules, and a tree-walking interpreter.

**Lexing and syntax errors**
- The lexer always takes the longest token. An over-large integer literal or an unknown character becomes an `INVALID` token, and lexing stops there.
- The parser is LL(1) and reads tokens left to right. It fails at the first token that cannot continue any valid program, so that token gives the error line. This also covers `INVALID` tokens, since no grammar rule accepts them.
- The end-of-input token carries the line of the last real token. A program that ends too early is therefore reported on that line.
- The static rules are checked at the moment the offending token is consumed:
  - `break`/`continue` outside a loop body;
  - `return` outside a function;
  - a duplicate function name;
  - a duplicate parameter;
  - a duplicate `let` in the same block.
- Assignments are parsed as an expression first. If `=` follows, the expression must be a plain identifier with zero or more indexes and no parentheses anywhere in that chain. Otherwise the `=` is the error token.

**Running**
- Variables live on one stack of (name, value) pairs. A block saves the stack height and restores it on exit.
- A function call sets a frame base, and variable lookup never searches below it. This is what hides top-level and caller variables.
- Call arguments (and array-literal elements) are first evaluated onto a separate value stack. They are copied into the new frame only after all have been evaluated, so they cannot be seen as variables while later arguments run.
- A call checks, in order: undefined function, wrong argument count, evaluate arguments, then the 1000-call limit.
- Overflow is detected with the compiler's checked-arithmetic built-ins. `/` and `%` check division by zero first, then the `INT64_MIN / -1` case (`%` gives 0 there).
- Arrays carry a "currently printing" flag, which produces `[...]` for cycles.
- A runtime error prints its line on stdout after all earlier output and exits with status 0.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>

enum { T_INT, T_IDENT, T_FN, T_LET, T_IF, T_ELSE, T_WHILE, T_BREAK, T_CONTINUE, T_RETURN, T_PRINT, T_ARRAY, T_LEN,
 T_PLUS, T_MINUS, T_STAR, T_SLASH, T_PERCENT, T_EQ, T_NE, T_LT, T_LE, T_GT, T_GE, T_AND, T_OR, T_NOT, T_ASSIGN,
 T_LP, T_RP, T_LB, T_RB, T_LC, T_RC, T_COMMA, T_SEMI, T_INVALID, T_EOF };

typedef struct { int k, line, name; long long v; } Tok;
static char *src; static int srclen;
static Tok *toks; static int ntok, captok;

static void addtok(int k,int line,long long v,int name){
    if(ntok==captok){captok=captok?captok*2:1024;toks=realloc(toks,sizeof(Tok)*captok);}
    toks[ntok].k=k;toks[ntok].line=line;toks[ntok].v=v;toks[ntok].name=name;ntok++;
}
#define HSZ 65536
static char *hstr[HSZ]; static int hid[HSZ]; static int nnames;
static int intern(const char *s,int len){
    unsigned h=5381; for(int i=0;i<len;i++) h=h*33+(unsigned char)s[i];
    h&=HSZ-1;
    while(hstr[h]){ if((int)strlen(hstr[h])==len && !memcmp(hstr[h],s,len)) return hid[h]; h=(h+1)&(HSZ-1);}
    hstr[h]=malloc(len+1); memcpy(hstr[h],s,len); hstr[h][len]=0; hid[h]=nnames++; return hid[h];
}
static const char *kws[]={"fn","let","if","else","while","break","continue","return","print","array","len"};
static int isal(char c){return (c>='a'&&c<='z')||(c>='A'&&c<='Z')||c=='_';}
static int isdg(char c){return c>='0'&&c<='9';}

static void lex(void){
    int i=0,line=1,lastline=1;
    while(1){
        while(i<srclen){ char c=src[i]; if(c=='\n'){line++;i++;} else if(c==' '||c=='\t'||c=='\r') i++;
            else if(c=='#'){ while(i<srclen&&src[i]!='\n') i++; } else break; }
        if(i>=srclen) break;
        char c=src[i]; lastline=line;
        if(isdg(c)){
            long long v=0; int of=0;
            while(i<srclen&&isdg(src[i])){ int d=src[i]-'0'; if(!of){ if(v>(LLONG_MAX-d)/10) of=1; else v=v*10+d; } i++; }
            if(of){ addtok(T_INVALID,line,0,0); addtok(T_EOF,line,0,0); return; }
            addtok(T_INT,line,v,0); continue;
        }
        if(isal(c)){
            int s=i; while(i<srclen&&(isal(src[i])||isdg(src[i]))) i++;
            int len=i-s, kw=-1;
            for(int k=0;k<11;k++) if((int)strlen(kws[k])==len && !memcmp(kws[k],src+s,len)){kw=k;break;}
            if(kw>=0) addtok(T_FN+kw,line,0,0); else addtok(T_IDENT,line,0,intern(src+s,len));
            continue;
        }
        char n=(i+1<srclen)?src[i+1]:0; int k=-1, l=1;
        switch(c){
            case '+':k=T_PLUS;break; case '-':k=T_MINUS;break; case '*':k=T_STAR;break; case '/':k=T_SLASH;break;
            case '%':k=T_PERCENT;break; case '(':k=T_LP;break; case ')':k=T_RP;break; case '[':k=T_LB;break;
            case ']':k=T_RB;break; case '{':k=T_LC;break; case '}':k=T_RC;break; case ',':k=T_COMMA;break; case ';':k=T_SEMI;break;
            case '=': if(n=='='){k=T_EQ;l=2;} else k=T_ASSIGN; break;
            case '!': if(n=='='){k=T_NE;l=2;} else k=T_NOT; break;
            case '<': if(n=='='){k=T_LE;l=2;} else k=T_LT; break;
            case '>': if(n=='='){k=T_GE;l=2;} else k=T_GT; break;
            case '&': if(n=='&'){k=T_AND;l=2;} break;
            case '|': if(n=='|'){k=T_OR;l=2;} break;
        }
        if(k<0){ addtok(T_INVALID,line,0,0); addtok(T_EOF,line,0,0); return; }
        addtok(k,line,0,0); i+=l;
    }
    addtok(T_EOF,lastline,0,0);
}

enum { E_INT, E_VAR, E_CALL, E_ARRK, E_LEN, E_LIST, E_INDEX, E_NEG, E_NOT, E_AND, E_OR, E_BIN };
typedef struct Expr Expr;
struct Expr { int kind, line, op, paren, name, nargs, fidx; long long ival; Expr *a,*b; Expr **args; };
enum { S_LET, S_ASSIGN, S_EXPR, S_PRINT, S_IF, S_WHILE, S_BREAK, S_CONTINUE, S_RETURN, S_BLOCK };
typedef struct Stmt Stmt;
struct Stmt { int kind, line, name, nidx, nb; Expr *e; Expr **idx; int *idxLines; Stmt **body; Stmt *els; };

typedef struct { int name, np; int *params; Stmt **body; int nb; } Func;
static Func *funcs; static int nfuncs, capfuncs;

typedef struct { void **p; int n, cap; } PVec;
static void pv_push(PVec *v, void *x){ if(v->n==v->cap){v->cap=v->cap?v->cap*2:4; v->p=realloc(v->p,sizeof(void*)*v->cap);} v->p[v->n++]=x; }

static int pos;
static void synerr(Tok *t){ printf("SYNTAX ERROR line %d\n",t->line); exit(0); }
static Tok *expect(int k){ if(toks[pos].k!=k) synerr(&toks[pos]); return &toks[pos++]; }
#define CUR (toks[pos].k)

typedef struct { int *names; int n, cap; } NameSet;
static NameSet *scopes; static int nscopes, capscopes;
static void push_scope(void){ if(nscopes==capscopes){capscopes=capscopes?capscopes*2:64; scopes=realloc(scopes,sizeof(NameSet)*capscopes);} scopes[nscopes].names=NULL; scopes[nscopes].n=0; scopes[nscopes].cap=0; nscopes++; }
static void pop_scope(void){ nscopes--; free(scopes[nscopes].names); }
static void declare(int name, Tok *t){
    NameSet *s=&scopes[nscopes-1];
    for(int i=0;i<s->n;i++) if(s->names[i]==name) synerr(t);
    if(s->n==s->cap){s->cap=s->cap?s->cap*2:8; s->names=realloc(s->names,sizeof(int)*s->cap);}
    s->names[s->n++]=name;
}
static int loopDepth, inFunc;

static Expr *newE(int kind,int line){ Expr *e=calloc(1,sizeof(Expr)); e->kind=kind; e->line=line; e->fidx=-2; return e; }
static Expr *parse_expr(void);

static void parse_args(Expr *e,int close){
    PVec v={0};
    if(CUR!=close){
        while(1){ pv_push(&v,parse_expr()); if(CUR==T_COMMA){pos++;continue;} break; }
    }
    expect(close);
    e->args=(Expr**)v.p; e->nargs=v.n;
}
static Expr *parse_primary(void){
    Tok *t=&toks[pos];
    switch(t->k){
    case T_INT: { pos++; Expr *e=newE(E_INT,t->line); e->ival=t->v; return e; }
    case T_IDENT: {
        pos++;
        if(CUR==T_LP){ pos++; Expr *e=newE(E_CALL,t->line); e->name=t->name; parse_args(e,T_RP); return e; }
        Expr *e=newE(E_VAR,t->line); e->name=t->name; return e;
    }
    case T_ARRAY: case T_LEN: {
        pos++; expect(T_LP); Expr *e=newE(t->k==T_ARRAY?E_ARRK:E_LEN,t->line); e->a=parse_expr(); expect(T_RP); return e;
    }
    case T_LP: { pos++; Expr *e=parse_expr(); expect(T_RP); e->paren=1; return e; }
    case T_LB: { pos++; Expr *e=newE(E_LIST,t->line); parse_args(e,T_RB); return e; }
    default: synerr(t);
    }
    return NULL;
}
static Expr *parse_postfix(void){
    Expr *e=parse_primary();
    while(CUR==T_LB){ Tok *t=&toks[pos++]; Expr *n=newE(E_INDEX,t->line); n->a=e; n->b=parse_expr(); expect(T_RB); e=n; }
    return e;
}
static Expr *parse_unary(void){
    if(CUR==T_MINUS||CUR==T_NOT){ Tok *t=&toks[pos++]; Expr *e=newE(t->k==T_MINUS?E_NEG:E_NOT,t->line); e->a=parse_unary(); return e; }
    return parse_postfix();
}
static Expr *mkbin(int kind,int op,int line,Expr *a,Expr *b){ Expr *e=newE(kind,line); e->op=op; e->a=a; e->b=b; return e; }
static Expr *parse_product(void){
    Expr *a=parse_unary();
    while(CUR==T_STAR||CUR==T_SLASH||CUR==T_PERCENT){ Tok *t=&toks[pos++]; Expr *b=parse_unary(); a=mkbin(E_BIN,t->k,t->line,a,b); }
    return a;
}
static Expr *parse_sum(void){
    Expr *a=parse_product();
    while(CUR==T_PLUS||CUR==T_MINUS){ Tok *t=&toks[pos++]; Expr *b=parse_product(); a=mkbin(E_BIN,t->k,t->line,a,b); }
    return a;
}
static Expr *parse_rel(void){
    Expr *a=parse_sum();
    if(CUR==T_LT||CUR==T_LE||CUR==T_GT||CUR==T_GE){ Tok *t=&toks[pos++]; Expr *b=parse_sum(); a=mkbin(E_BIN,t->k,t->line,a,b); }
    return a;
}
static Expr *parse_eq(void){
    Expr *a=parse_rel();
    if(CUR==T_EQ||CUR==T_NE){ Tok *t=&toks[pos++]; Expr *b=parse_rel(); a=mkbin(E_BIN,t->k,t->line,a,b); }
    return a;
}
static Expr *parse_and(void){
    Expr *a=parse_eq();
    while(CUR==T_AND){ Tok *t=&toks[pos++]; Expr *b=parse_eq(); a=mkbin(E_AND,t->k,t->line,a,b); }
    return a;
}
static Expr *parse_expr(void){
    Expr *a=parse_and();
    while(CUR==T_OR){ Tok *t=&toks[pos++]; Expr *b=parse_and(); a=mkbin(E_OR,t->k,t->line,a,b); }
    return a;
}

static Stmt *newS(int kind,int line){ Stmt *s=calloc(1,sizeof(Stmt)); s->kind=kind; s->line=line; return s; }
static Stmt *parse_statement(void);
static void parse_block(Stmt ***out,int *n,int *params,int np){
    expect(T_LC);
    push_scope();
    for(int i=0;i<np;i++) declare(params[i],&toks[pos]);
    PVec v={0};
    while(CUR!=T_RC){ if(CUR==T_EOF) synerr(&toks[pos]); pv_push(&v,parse_statement()); }
    pos++;
    pop_scope();
    *out=(Stmt**)v.p; *n=v.n;
}
static Stmt *parse_if(void){
    Tok *t=&toks[pos++];
    Stmt *s=newS(S_IF,t->line);
    expect(T_LP); s->e=parse_expr(); expect(T_RP);
    parse_block(&s->body,&s->nb,NULL,0);
    if(CUR==T_ELSE){
        pos++;
        if(CUR==T_LC){ Stmt *b=newS(S_BLOCK,toks[pos].line); parse_block(&b->body,&b->nb,NULL,0); s->els=b; }
        else if(CUR==T_IF) s->els=parse_if();
        else synerr(&toks[pos]);
    }
    return s;
}
static int is_target(Expr *e){ while(e->kind==E_INDEX && !e->paren) e=e->a; return e->kind==E_VAR && !e->paren; }
static Stmt *parse_statement(void){
    Tok *t=&toks[pos];
    switch(t->k){
    case T_LET: {
        pos++; Tok *nt=expect(T_IDENT); declare(nt->name,nt); expect(T_ASSIGN);
        Stmt *s=newS(S_LET,t->line); s->name=nt->name; s->e=parse_expr(); expect(T_SEMI); return s;
    }
    case T_PRINT: { pos++; Stmt *s=newS(S_PRINT,t->line); s->e=parse_expr(); expect(T_SEMI); return s; }
    case T_IF: return parse_if();
    case T_WHILE: {
        pos++; Stmt *s=newS(S_WHILE,t->line); expect(T_LP); s->e=parse_expr(); expect(T_RP);
        loopDepth++; parse_block(&s->body,&s->nb,NULL,0); loopDepth--; return s;
    }
    case T_BREAK: case T_CONTINUE: {
        if(loopDepth==0) synerr(t);
        pos++; expect(T_SEMI); return newS(t->k==T_BREAK?S_BREAK:S_CONTINUE,t->line);
    }
    case T_RETURN: {
        if(!inFunc) synerr(t);
        pos++; Stmt *s=newS(S_RETURN,t->line);
        if(CUR!=T_SEMI) s->e=parse_expr();
        expect(T_SEMI); return s;
    }
    case T_LC: { Stmt *s=newS(S_BLOCK,t->line); parse_block(&s->body,&s->nb,NULL,0); return s; }
    default: {
        Expr *e=parse_expr();
        if(CUR==T_ASSIGN){
            if(!is_target(e)) synerr(&toks[pos]);
            pos++;
            Stmt *s=newS(S_ASSIGN,t->line);
            int k=0; Expr *x=e; while(x->kind==E_INDEX){k++; x=x->a;}
            s->name=x->name; s->line=x->line; s->nidx=k;
            s->idx=malloc(sizeof(Expr*)*(k+1)); s->idxLines=malloc(sizeof(int)*(k+1));
            x=e; for(int j=k-1;j>=0;j--){ s->idx[j]=x->b; s->idxLines[j]=x->line; x=x->a; }
            s->e=parse_expr(); expect(T_SEMI); return s;
        }
        expect(T_SEMI);
        Stmt *s=newS(S_EXPR,t->line); s->e=e; return s;
    }
    }
}
static int find_func(int name){ for(int i=0;i<nfuncs;i++) if(funcs[i].name==name) return i; return -1; }
static void parse_funcdef(void){
    pos++;
    Tok *nt=expect(T_IDENT);
    if(find_func(nt->name)>=0) synerr(nt);
    expect(T_LP);
    int *params=NULL, np=0, cap=0;
    if(CUR!=T_RP){
        while(1){
            Tok *p=expect(T_IDENT);
            for(int i=0;i<np;i++) if(params[i]==p->name) synerr(p);
            if(np==cap){cap=cap?cap*2:4; params=realloc(params,sizeof(int)*cap);}
            params[np++]=p->name;
            if(CUR==T_COMMA){pos++;continue;}
            break;
        }
    }
    expect(T_RP);
    if(nfuncs==capfuncs){capfuncs=capfuncs?capfuncs*2:8; funcs=realloc(funcs,sizeof(Func)*capfuncs);}
    int fi=nfuncs++;
    funcs[fi].name=nt->name; funcs[fi].np=np; funcs[fi].params=params;
    inFunc=1; loopDepth=0;
    Stmt **body; int nb;
    parse_block(&body,&nb,params,np);
    inFunc=0;
    funcs[fi].body=body; funcs[fi].nb=nb;
}

/* runtime */
typedef struct Arr Arr;
typedef struct { int t; long long i; Arr *a; } Val;
struct Arr { int n; int printing; Val *d; };
static Val mkint(long long x){ Val v; v.t=0; v.i=x; v.a=NULL; return v; }

static void rterr(int line,const char *k){ printf("RUNTIME ERROR line %d: %s\n",line,k); fflush(stdout); exit(0); }

static int *vnames; static Val *vvals; static int nvars, capvars, frameBase;
static void vpush(int name,Val v){
    if(nvars==capvars){capvars=capvars?capvars*2:256; vnames=realloc(vnames,sizeof(int)*capvars); vvals=realloc(vvals,sizeof(Val)*capvars);}
    vnames[nvars]=name; vvals[nvars]=v; nvars++;
}
static int lookup(int name){ for(int i=nvars-1;i>=frameBase;i--) if(vnames[i]==name) return i; return -1; }
static Val *astack; static int asTop, asCap;
static void apush(Val v){ if(asTop==asCap){asCap=asCap?asCap*2:256; astack=realloc(astack,sizeof(Val)*asCap);} astack[asTop++]=v; }
static int depth;
static Val retval;
enum { C_NORM, C_BRK, C_CONT, C_RET };

static Val eval(Expr *e);
static int exec_list(Stmt **s,int n);

static Val call(Expr *e){
    if(e->fidx==-2) e->fidx=find_func(e->name);
    if(e->fidx<0) rterr(e->line,"undefined function");
    Func *f=&funcs[e->fidx];
    if(e->nargs!=f->np) rterr(e->line,"wrong argument count");
    int base=asTop;
    for(int i=0;i<e->nargs;i++){ Val v=eval(e->args[i]); apush(v); }
    if(depth>=1000) rterr(e->line,"stack overflow");
    depth++;
    int sb=frameBase, sn=nvars;
    frameBase=nvars;
    for(int i=0;i<f->np;i++) vpush(f->params[i],astack[base+i]);
    asTop=base;
    Val r=mkint(0);
    int c=exec_list(f->body,f->nb);
    if(c==C_RET) r=retval;
    nvars=sn; frameBase=sb; depth--;
    return r;
}

static Val eval(Expr *e){
    switch(e->kind){
    case E_INT: return mkint(e->ival);
    case E_VAR: { int i=lookup(e->name); if(i<0) rterr(e->line,"undefined variable"); return vvals[i]; }
    case E_CALL: return call(e);
    case E_ARRK: {
        Val v=eval(e->a);
        if(v.t!=0) rterr(e->line,"type error");
        if(v.i<0) rterr(e->line,"negative size");
        Arr *a=malloc(sizeof(Arr)); a->n=(int)v.i; a->printing=0; a->d=calloc(v.i>0?v.i:1,sizeof(Val));
        Val r; r.t=1; r.i=0; r.a=a; return r;
    }
    case E_LEN: {
        Val v=eval(e->a);
        if(v.t!=1) rterr(e->line,"type error");
        return mkint(v.a->n);
    }
    case E_LIST: {
        int base=asTop;
        for(int i=0;i<e->nargs;i++){ Val v=eval(e->args[i]); apush(v); }
        Arr *a=malloc(sizeof(Arr)); a->n=e->nargs; a->printing=0; a->d=calloc(e->nargs>0?e->nargs:1,sizeof(Val));
        for(int i=0;i<e->nargs;i++) a->d[i]=astack[base+i];
        asTop=base;
        Val r; r.t=1; r.i=0; r.a=a; return r;
    }
    case E_INDEX: {
        Val a=eval(e->a);
        Val i=eval(e->b);
        if(a.t!=1||i.t!=0) rterr(e->line,"type error");
        if(i.i<0||i.i>=a.a->n) rterr(e->line,"index out of range");
        return a.a->d[i.i];
    }
    case E_NEG: {
        Val v=eval(e->a);
        if(v.t!=0) rterr(e->line,"type error");
        if(v.i==LLONG_MIN) rterr(e->line,"overflow");
        return mkint(-v.i);
    }
    case E_NOT: {
        Val v=eval(e->a);
        if(v.t!=0) rterr(e->line,"type error");
        return mkint(v.i==0);
    }
    case E_AND: case E_OR: {
        Val a=eval(e->a);
        if(a.t!=0) rterr(e->line,"type error");
        if(e->kind==E_AND && a.i==0) return mkint(0);
        if(e->kind==E_OR && a.i!=0) return mkint(1);
        Val b=eval(e->b);
        if(b.t!=0) rterr(e->line,"type error");
        return mkint(b.i!=0);
    }
    case E_BIN: {
        Val a=eval(e->a);
        Val b=eval(e->b);
        if(e->op==T_EQ||e->op==T_NE){
            int eq=0;
            if(a.t==0&&b.t==0) eq=a.i==b.i;
            else if(a.t==1&&b.t==1) eq=a.a==b.a;
            else rterr(e->line,"type error");
            return mkint(e->op==T_EQ?eq:!eq);
        }
        if(a.t||b.t) rterr(e->line,"type error");
        long long x=a.i,y=b.i,r=0;
        switch(e->op){
        case T_PLUS: if(__builtin_add_overflow(x,y,&r)) rterr(e->line,"overflow"); break;
        case T_MINUS: if(__builtin_sub_overflow(x,y,&r)) rterr(e->line,"overflow"); break;
        case T_STAR: if(__builtin_mul_overflow(x,y,&r)) rterr(e->line,"overflow"); break;
        case T_SLASH: if(y==0) rterr(e->line,"division by zero"); if(x==LLONG_MIN&&y==-1) rterr(e->line,"overflow"); r=x/y; break;
        case T_PERCENT: if(y==0) rterr(e->line,"division by zero"); if(y==-1) r=0; else r=x%y; break;
        case T_LT: r=x<y; break;
        case T_LE: r=x<=y; break;
        case T_GT: r=x>y; break;
        case T_GE: r=x>=y; break;
        }
        return mkint(r);
    }
    }
    return mkint(0);
}

static void print_val(Val v){
    if(v.t==0){ printf("%lld",v.i); return; }
    Arr *a=v.a;
    if(a->printing){ fputs("[...]",stdout); return; }
    a->printing=1;
    putchar('[');
    for(int i=0;i<a->n;i++){ if(i) fputs(", ",stdout); print_val(a->d[i]); }
    putchar(']');
    a->printing=0;
}

static int exec(Stmt *s);
static int exec_list(Stmt **s,int n){
    for(int i=0;i<n;i++){ int c=exec(s[i]); if(c!=C_NORM) return c; }
    return C_NORM;
}
static int exec_block(Stmt **s,int n){
    int sn=nvars; int c=exec_list(s,n); nvars=sn; return c;
}
static int exec(Stmt *s){
    switch(s->kind){
    case S_LET: { Val v=eval(s->e); vpush(s->name,v); return C_NORM; }
    case S_ASSIGN: {
        int vi=lookup(s->name);
        if(vi<0) rterr(s->line,"undefined variable");
        if(s->nidx==0){ Val v=eval(s->e); vvals[vi]=v; return C_NORM; }
        Val cur=vvals[vi];
        for(int j=0;j<s->nidx-1;j++){
            Val i=eval(s->idx[j]);
            if(cur.t!=1||i.t!=0) rterr(s->idxLines[j],"type error");
            if(i.i<0||i.i>=cur.a->n) rterr(s->idxLines[j],"index out of range");
            cur=cur.a->d[i.i];
        }
        int L=s->nidx-1;
        Val ik=eval(s->idx[L]);
        Val v=eval(s->e);
        if(cur.t!=1||ik.t!=0) rterr(s->idxLines[L],"type error");
        if(ik.i<0||ik.i>=cur.a->n) rterr(s->idxLines[L],"index out of range");
        cur.a->d[ik.i]=v;
        return C_NORM;
    }
    case S_EXPR: eval(s->e); return C_NORM;
    case S_PRINT: { Val v=eval(s->e); print_val(v); putchar('\n'); return C_NORM; }
    case S_IF: {
        Val c=eval(s->e);
        if(c.t!=0) rterr(s->line,"type error");
        if(c.i) return exec_block(s->body,s->nb);
        if(s->els) return exec(s->els);
        return C_NORM;
    }
    case S_WHILE: {
        for(;;){
            Val c=eval(s->e);
            if(c.t!=0) rterr(s->line,"type error");
            if(!c.i) break;
            int r=exec_block(s->body,s->nb);
            if(r==C_BRK) break;
            if(r==C_RET) return r;
        }
        return C_NORM;
    }
    case S_BREAK: return C_BRK;
    case S_CONTINUE: return C_CONT;
    case S_RETURN: retval = s->e ? eval(s->e) : mkint(0); return C_RET;
    case S_BLOCK: return exec_block(s->body,s->nb);
    }
    return C_NORM;
}

int main(void){
    static char obuf[1<<16];
    setvbuf(stdout,obuf,_IOFBF,sizeof obuf);
    int cap=65536; src=malloc(cap); srclen=0;
    size_t r;
    while((r=fread(src+srclen,1,cap-srclen,stdin))>0){ srclen+=(int)r; if(srclen==cap){cap*=2; src=realloc(src,cap);} }
    lex();
    pos=0;
    push_scope();
    PVec top={0};
    while(CUR!=T_EOF){
        if(CUR==T_FN) parse_funcdef();
        else pv_push(&top,parse_statement());
    }
    exec_list((Stmt**)top.p,top.n);
    fflush(stdout);
    return 0;
}
```