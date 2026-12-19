The program first lexes the whole input. It then parses it completely, which also applies the static checks. Only if that succeeds does it run the syntax tree.

**Lexing**
- Every token is read up front.
- A bad character or an integer literal above 9223372036854775807 becomes an `INVALID` token. It is not reported immediately.
- The parser never accepts an `INVALID` token, so it fails at the earliest point. That gives "first token that no valid program can start with".
- The end-of-input token carries the line of the last real token.

**Parsing**
- The parser is recursive descent and stops at the first token that cannot continue a valid program.
- The static rules are checked at the moment their token is read:
  - `break`/`continue` outside a loop body;
  - `return` outside a function;
  - a duplicate function name;
  - a duplicate parameter;
  - a duplicate `let` in the same block.
- A statement that starts with an identifier is parsed as an expression first. If an `=` follows, the expression must be a bare name with only `[...]` indexes, otherwise the error is at the `=`.

**Running**
- Variables live on one stack of (name, value) pairs. Each call records a frame base, so a name lookup only searches the current call's scopes.
- A block restores the stack top when it ends. The parameters share the scope of the function body.
- Call arguments are evaluated onto a separate value stack. This keeps them out of view of the caller's name lookups until the call starts.
- Arrays are references, and none are freed, since the input limits are small.
- Overflow is checked with the compiler's overflow builtins.
- A runtime error prints its line and exits. Output already printed stays in the buffer and is flushed on exit.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <limits.h>

enum { T_EOF, T_INT, T_IDENT, T_INVALID,
 K_FN, K_LET, K_IF, K_ELSE, K_WHILE, K_BREAK, K_CONTINUE, K_RETURN, K_PRINT, K_ARRAY, K_LEN,
 P_PLUS, P_MINUS, P_STAR, P_SLASH, P_PERCENT, P_EQ, P_NE, P_LT, P_LE, P_GT, P_GE, P_AND, P_OR, P_NOT,
 P_ASSIGN, P_LPAREN, P_RPAREN, P_LBRACK, P_RBRACK, P_LBRACE, P_RBRACE, P_COMMA, P_SEMI };

typedef struct { int type, line; long long ival; int id; } Token;

static Token *toks; static int ntoks, captoks;
static char **names; static int nnames;

static int intern(const char *s, int len){
    for(int i=0;i<nnames;i++) if((int)strlen(names[i])==len && memcmp(names[i],s,len)==0) return i;
    names=realloc(names,sizeof(char*)*(nnames+1));
    char *c=malloc(len+1); memcpy(c,s,len); c[len]=0; names[nnames]=c; return nnames++;
}
static void addtok(int type,int line,long long iv,int id){
    if(ntoks==captoks){captoks=captoks?captoks*2:256; toks=realloc(toks,sizeof(Token)*captoks);}
    toks[ntoks].type=type; toks[ntoks].line=line; toks[ntoks].ival=iv; toks[ntoks].id=id; ntoks++;
}

static void lex(const char *src, int n){
    int i=0,line=1;
    static const char *kw[]={"fn","let","if","else","while","break","continue","return","print","array","len"};
    static const int kwt[]={K_FN,K_LET,K_IF,K_ELSE,K_WHILE,K_BREAK,K_CONTINUE,K_RETURN,K_PRINT,K_ARRAY,K_LEN};
    while(i<n){
        char c=src[i];
        if(c=='\n'){line++;i++;continue;}
        if(c==' '||c=='\t'||c=='\r'){i++;continue;}
        if(c=='#'){while(i<n&&src[i]!='\n')i++;continue;}
        if(c>='0'&&c<='9'){
            unsigned long long v=0; int ov=0;
            while(i<n&&src[i]>='0'&&src[i]<='9'){
                int d=src[i]-'0';
                if(!ov){ if(v>(unsigned long long)(LLONG_MAX-d)/10) ov=1; else v=v*10+d; }
                i++;
            }
            if(ov) addtok(T_INVALID,line,0,0); else addtok(T_INT,line,(long long)v,0);
            continue;
        }
        if((c>='a'&&c<='z')||(c>='A'&&c<='Z')||c=='_'){
            int s=i;
            while(i<n&&((src[i]>='a'&&src[i]<='z')||(src[i]>='A'&&src[i]<='Z')||src[i]=='_'||(src[i]>='0'&&src[i]<='9')))i++;
            int len=i-s,k;
            for(k=0;k<11;k++) if((int)strlen(kw[k])==len&&memcmp(kw[k],src+s,len)==0) break;
            if(k<11) addtok(kwt[k],line,0,0);
            else addtok(T_IDENT,line,0,intern(src+s,len));
            continue;
        }
        char d=(i+1<n)?src[i+1]:0;
        int t=-1,l=1;
        if(c=='='&&d=='='){t=P_EQ;l=2;}
        else if(c=='!'&&d=='='){t=P_NE;l=2;}
        else if(c=='<'&&d=='='){t=P_LE;l=2;}
        else if(c=='>'&&d=='='){t=P_GE;l=2;}
        else if(c=='&'&&d=='&'){t=P_AND;l=2;}
        else if(c=='|'&&d=='|'){t=P_OR;l=2;}
        else switch(c){
            case '+':t=P_PLUS;break; case '-':t=P_MINUS;break; case '*':t=P_STAR;break;
            case '/':t=P_SLASH;break; case '%':t=P_PERCENT;break; case '<':t=P_LT;break;
            case '>':t=P_GT;break; case '!':t=P_NOT;break; case '=':t=P_ASSIGN;break;
            case '(':t=P_LPAREN;break; case ')':t=P_RPAREN;break; case '[':t=P_LBRACK;break;
            case ']':t=P_RBRACK;break; case '{':t=P_LBRACE;break; case '}':t=P_RBRACE;break;
            case ',':t=P_COMMA;break; case ';':t=P_SEMI;break;
            default: t=T_INVALID;
        }
        addtok(t,line,0,0); i+=l;
    }
    int ll = ntoks? toks[ntoks-1].line : 1;
    addtok(T_EOF,ll,0,0);
}

/* AST */
enum { N_INT, N_VAR, N_CALL, N_NEWARR, N_LEN, N_LIT, N_INDEX, N_NEG, N_NOT, N_AND, N_OR, N_BIN };
typedef struct Node Node;
struct Node { int kind, line, op; long long ival; int id; Node *a,*b; Node **list; int n; };
enum { S_LET, S_ASSIGN, S_EXPR, S_PRINT, S_IF, S_WHILE, S_BREAK, S_CONT, S_RET, S_BLOCK };
typedef struct Stmt Stmt;
struct Stmt { int kind, line, id; Node *e; Stmt **body; int nbody; Stmt *els; Node **idx; int *idxline; int nidx; };
typedef struct { int name, nparams; int *params; Stmt **body; int nbody; } Func;

static Func *funcs; static int nfuncs; static int *funcOf;
static Stmt **top; static int ntop;

static int pos, inFunc, loopDepth;
static int *declNames, declTop, declCap, declStart;

static Token *cur(void){return &toks[pos];}
static void synerr(Token *t){ printf("SYNTAX ERROR line %d\n",t->line); exit(0); }
static Token *expect(int type){ Token *t=&toks[pos]; if(t->type!=type) synerr(t); pos++; return t; }
static void declare(Token *t){
    for(int i=declStart;i<declTop;i++) if(declNames[i]==t->id) synerr(t);
    if(declTop==declCap){declCap=declCap?declCap*2:64; declNames=realloc(declNames,sizeof(int)*declCap);}
    declNames[declTop++]=t->id;
}
static Node *mk(int kind,int line){ Node *n=calloc(1,sizeof(Node)); n->kind=kind; n->line=line; return n; }
static void pushNode(Node ***l,int *n,Node *x){ *l=realloc(*l,sizeof(Node*)*(*n+1)); (*l)[(*n)++]=x; }
static void pushStmt(Stmt ***l,int *n,Stmt *x){ *l=realloc(*l,sizeof(Stmt*)*(*n+1)); (*l)[(*n)++]=x; }

static Node *parseExpr(void);
static void parseArgs(int close, Node ***l, int *n){
    if(cur()->type==close){pos++;return;}
    for(;;){
        pushNode(l,n,parseExpr());
        if(cur()->type==P_COMMA){pos++;continue;}
        expect(close); break;
    }
}
static Node *parsePrimary(void){
    Token *t=cur(); Node *n;
    switch(t->type){
    case T_INT: pos++; n=mk(N_INT,t->line); n->ival=t->ival; return n;
    case T_IDENT:
        pos++;
        if(cur()->type==P_LPAREN){ pos++; n=mk(N_CALL,t->line); n->id=t->id; parseArgs(P_RPAREN,&n->list,&n->n); return n; }
        n=mk(N_VAR,t->line); n->id=t->id; return n;
    case K_ARRAY: case K_LEN:
        pos++; n=mk(t->type==K_ARRAY?N_NEWARR:N_LEN,t->line);
        expect(P_LPAREN); n->a=parseExpr(); expect(P_RPAREN); return n;
    case P_LPAREN: pos++; n=parseExpr(); expect(P_RPAREN); return n;
    case P_LBRACK: pos++; n=mk(N_LIT,t->line); parseArgs(P_RBRACK,&n->list,&n->n); return n;
    default: synerr(t);
    }
    return NULL;
}
static Node *parsePostfix(void){
    Node *p=parsePrimary();
    while(cur()->type==P_LBRACK){
        int line=cur()->line; pos++;
        Node *i=parseExpr(); expect(P_RBRACK);
        Node *n=mk(N_INDEX,line); n->a=p; n->b=i; p=n;
    }
    return p;
}
static Node *parseUnary(void){
    Token *t=cur();
    if(t->type==P_MINUS||t->type==P_NOT){
        pos++; Node *n=mk(t->type==P_MINUS?N_NEG:N_NOT,t->line); n->a=parseUnary(); return n;
    }
    return parsePostfix();
}
static Node *bin(int op,int line,Node *l,Node *r){ Node *n=mk(N_BIN,line); n->op=op; n->a=l; n->b=r; return n; }
static Node *parseProduct(void){
    Node *l=parseUnary();
    while(cur()->type==P_STAR||cur()->type==P_SLASH||cur()->type==P_PERCENT){
        Token *t=cur(); pos++; l=bin(t->type,t->line,l,parseUnary());
    }
    return l;
}
static Node *parseSum(void){
    Node *l=parseProduct();
    while(cur()->type==P_PLUS||cur()->type==P_MINUS){
        Token *t=cur(); pos++; l=bin(t->type,t->line,l,parseProduct());
    }
    return l;
}
static Node *parseRel(void){
    Node *l=parseSum();
    int ty=cur()->type;
    if(ty==P_LT||ty==P_LE||ty==P_GT||ty==P_GE){ Token *t=cur(); pos++; l=bin(t->type,t->line,l,parseSum()); }
    return l;
}
static Node *parseEq(void){
    Node *l=parseRel();
    int ty=cur()->type;
    if(ty==P_EQ||ty==P_NE){ Token *t=cur(); pos++; l=bin(t->type,t->line,l,parseRel()); }
    return l;
}
static Node *parseAnd(void){
    Node *l=parseEq();
    while(cur()->type==P_AND){ Token *t=cur(); pos++; Node *n=mk(N_AND,t->line); n->a=l; n->b=parseEq(); l=n; }
    return l;
}
static Node *parseExpr(void){
    Node *l=parseAnd();
    while(cur()->type==P_OR){ Token *t=cur(); pos++; Node *n=mk(N_OR,t->line); n->a=l; n->b=parseAnd(); l=n; }
    return l;
}

static Stmt *parseStmt(void);
static void parseBlockInner(Stmt ***l,int *n){
    while(cur()->type!=P_RBRACE){
        if(cur()->type==T_EOF) synerr(cur());
        pushStmt(l,n,parseStmt());
    }
    pos++;
}
static void parseBlock(Stmt ***l,int *n){
    expect(P_LBRACE);
    int ss=declStart, st=declTop; declStart=declTop;
    parseBlockInner(l,n);
    declStart=ss; declTop=st;
}
static Stmt *mks(int kind,int line){ Stmt *s=calloc(1,sizeof(Stmt)); s->kind=kind; s->line=line; return s; }
static Stmt *parseIf(void){
    Token *t=expect(K_IF);
    Stmt *s=mks(S_IF,t->line);
    expect(P_LPAREN); s->e=parseExpr(); expect(P_RPAREN);
    parseBlock(&s->body,&s->nbody);
    if(cur()->type==K_ELSE){
        pos++;
        if(cur()->type==K_IF) s->els=parseIf();
        else { Stmt *b=mks(S_BLOCK,cur()->line); parseBlock(&b->body,&b->nbody); s->els=b; }
    }
    return s;
}
static Stmt *parseStmt(void){
    Token *t=cur(); Stmt *s;
    switch(t->type){
    case K_LET: {
        pos++; Token *nm=expect(T_IDENT); declare(nm);
        s=mks(S_LET,t->line); s->id=nm->id;
        expect(P_ASSIGN); s->e=parseExpr(); expect(P_SEMI); return s;
    }
    case K_PRINT: pos++; s=mks(S_PRINT,t->line); s->e=parseExpr(); expect(P_SEMI); return s;
    case K_IF: return parseIf();
    case K_WHILE:
        pos++; s=mks(S_WHILE,t->line);
        expect(P_LPAREN); s->e=parseExpr(); expect(P_RPAREN);
        loopDepth++; parseBlock(&s->body,&s->nbody); loopDepth--;
        return s;
    case K_BREAK: case K_CONTINUE:
        if(loopDepth==0) synerr(t);
        pos++; expect(P_SEMI); return mks(t->type==K_BREAK?S_BREAK:S_CONT,t->line);
    case K_RETURN:
        if(!inFunc) synerr(t);
        pos++; s=mks(S_RET,t->line);
        if(cur()->type!=P_SEMI) s->e=parseExpr();
        expect(P_SEMI); return s;
    case P_LBRACE:
        s=mks(S_BLOCK,t->line); parseBlock(&s->body,&s->nbody); return s;
    default: {
        int startIdent=(t->type==T_IDENT);
        Node *e=parseExpr();
        if(startIdent && cur()->type==P_ASSIGN){
            Node *p=e; int k=0;
            while(p->kind==N_INDEX){p=p->a;k++;}
            if(p->kind!=N_VAR) synerr(cur());
            s=mks(S_ASSIGN,t->line); s->id=p->id; s->nidx=k;
            s->idx=malloc(sizeof(Node*)*(k+1)); s->idxline=malloc(sizeof(int)*(k+1));
            p=e; int j=k-1;
            while(p->kind==N_INDEX){ s->idx[j]=p->b; s->idxline[j]=p->line; j--; p=p->a; }
            s->line=p->line;
            pos++; s->e=parseExpr(); expect(P_SEMI); return s;
        }
        expect(P_SEMI);
        s=mks(S_EXPR,t->line); s->e=e; return s;
    }
    }
}
static void parseFunc(void){
    expect(K_FN);
    Token *nm=expect(T_IDENT);
    if(funcOf[nm->id]>=0) synerr(nm);
    funcs=realloc(funcs,sizeof(Func)*(nfuncs+1));
    Func *f=&funcs[nfuncs]; memset(f,0,sizeof(Func)); f->name=nm->id;
    funcOf[nm->id]=nfuncs; int fi=nfuncs; nfuncs++;
    expect(P_LPAREN);
    int ss=declStart, st=declTop; declStart=declTop;
    int *params=NULL, np=0;
    if(cur()->type!=P_RPAREN){
        for(;;){
            Token *p=expect(T_IDENT); declare(p);
            params=realloc(params,sizeof(int)*(np+1)); params[np++]=p->id;
            if(cur()->type==P_COMMA){pos++;continue;}
            break;
        }
    }
    expect(P_RPAREN); expect(P_LBRACE);
    inFunc=1; loopDepth=0;
    Stmt **body=NULL; int nb=0;
    parseBlockInner(&body,&nb);
    inFunc=0;
    declStart=ss; declTop=st;
    funcs[fi].params=params; funcs[fi].nparams=np; funcs[fi].body=body; funcs[fi].nbody=nb;
}

/* runtime */
typedef struct Array Array;
typedef struct { int t; union { long long i; Array *a; }; } Value;
struct Array { long long len; Value *items; int printing; };
typedef struct { int name; Value v; } Var;
static Var *vars; static int nvars, capvars, base;
static Value *vst; static int vsp, vcap;
static int depth;
static Value retValue;

static void rterr(int line,const char *k){ printf("RUNTIME ERROR line %d: %s\n",line,k); exit(0); }
static Value mkint(long long i){ Value v; v.t=0; v.i=i; return v; }
static void pushVar(int name, Value v){
    if(nvars==capvars){capvars=capvars?capvars*2:256; vars=realloc(vars,sizeof(Var)*capvars);}
    vars[nvars].name=name; vars[nvars].v=v; nvars++;
}
static int lookup(int name,int line){
    for(int i=nvars-1;i>=base;i--) if(vars[i].name==name) return i;
    rterr(line,"undefined variable"); return -1;
}
static Array *newArr(long long n){
    Array *a=malloc(sizeof(Array)); a->len=n; a->printing=0;
    a->items=calloc(n>0?n:1,sizeof(Value)); return a;
}
static int execList(Stmt **l,int n);
static Value eval(Node *n);

static Value call(Node *n){
    int fi=funcOf[n->id];
    if(fi<0) rterr(n->line,"undefined function");
    Func *f=&funcs[fi];
    if(n->n!=f->nparams) rterr(n->line,"wrong argument count");
    int sb=vsp;
    for(int i=0;i<n->n;i++){
        Value v=eval(n->list[i]);
        if(vsp==vcap){vcap=vcap?vcap*2:256; vst=realloc(vst,sizeof(Value)*vcap);}
        vst[vsp++]=v;
    }
    if(depth>=1000) rterr(n->line,"stack overflow");
    depth++;
    int oldBase=base, nb=nvars;
    for(int i=0;i<n->n;i++) pushVar(f->params[i],vst[sb+i]);
    vsp=sb; base=nb;
    int r=execList(f->body,f->nbody);
    Value res = (r==3)? retValue : mkint(0);
    nvars=nb; base=oldBase; depth--;
    return res;
}

static Value eval(Node *n){
    switch(n->kind){
    case N_INT: return mkint(n->ival);
    case N_VAR: return vars[lookup(n->id,n->line)].v;
    case N_CALL: return call(n);
    case N_NEWARR: {
        Value v=eval(n->a);
        if(v.t) rterr(n->line,"type error");
        if(v.i<0) rterr(n->line,"negative size");
        Value r; r.t=1; r.a=newArr(v.i); return r;
    }
    case N_LEN: {
        Value v=eval(n->a);
        if(!v.t) rterr(n->line,"type error");
        return mkint(v.a->len);
    }
    case N_LIT: {
        Array *a=newArr(n->n);
        for(int i=0;i<n->n;i++) a->items[i]=eval(n->list[i]);
        Value r; r.t=1; r.a=a; return r;
    }
    case N_INDEX: {
        Value b=eval(n->a); Value i=eval(n->b);
        if(!b.t||i.t) rterr(n->line,"type error");
        if(i.i<0||i.i>=b.a->len) rterr(n->line,"index out of range");
        return b.a->items[i.i];
    }
    case N_NEG: {
        Value v=eval(n->a);
        if(v.t) rterr(n->line,"type error");
        if(v.i==LLONG_MIN) rterr(n->line,"overflow");
        return mkint(-v.i);
    }
    case N_NOT: {
        Value v=eval(n->a);
        if(v.t) rterr(n->line,"type error");
        return mkint(v.i==0);
    }
    case N_AND: {
        Value l=eval(n->a);
        if(l.t) rterr(n->line,"type error");
        if(l.i==0) return mkint(0);
        Value r=eval(n->b);
        if(r.t) rterr(n->line,"type error");
        return mkint(r.i!=0);
    }
    case N_OR: {
        Value l=eval(n->a);
        if(l.t) rterr(n->line,"type error");
        if(l.i!=0) return mkint(1);
        Value r=eval(n->b);
        if(r.t) rterr(n->line,"type error");
        return mkint(r.i!=0);
    }
    case N_BIN: {
        Value l=eval(n->a); Value r=eval(n->b);
        if(n->op==P_EQ||n->op==P_NE){
            if(l.t!=r.t) rterr(n->line,"type error");
            int eq = l.t ? (l.a==r.a) : (l.i==r.i);
            return mkint(n->op==P_EQ?eq:!eq);
        }
        if(l.t||r.t) rterr(n->line,"type error");
        long long a=l.i,b=r.i,res=0;
        switch(n->op){
        case P_PLUS: if(__builtin_add_overflow(a,b,&res)) rterr(n->line,"overflow"); return mkint(res);
        case P_MINUS: if(__builtin_sub_overflow(a,b,&res)) rterr(n->line,"overflow"); return mkint(res);
        case P_STAR: if(__builtin_mul_overflow(a,b,&res)) rterr(n->line,"overflow"); return mkint(res);
        case P_SLASH:
            if(b==0) rterr(n->line,"division by zero");
            if(a==LLONG_MIN&&b==-1) rterr(n->line,"overflow");
            return mkint(a/b);
        case P_PERCENT:
            if(b==0) rterr(n->line,"division by zero");
            if(b==-1) return mkint(0);
            return mkint(a%b);
        case P_LT: return mkint(a<b);
        case P_LE: return mkint(a<=b);
        case P_GT: return mkint(a>b);
        case P_GE: return mkint(a>=b);
        }
    }
    }
    return mkint(0);
}

static void printValue(Value v){
    if(!v.t){ printf("%lld",v.i); return; }
    Array *a=v.a;
    putchar('[');
    a->printing=1;
    for(long long i=0;i<a->len;i++){
        if(i) fputs(", ",stdout);
        Value e=a->items[i];
        if(e.t && e.a->printing) fputs("[...]",stdout);
        else printValue(e);
    }
    a->printing=0;
    putchar(']');
}

static int exec(Stmt *s);
static int execList(Stmt **l,int n){
    for(int i=0;i<n;i++){ int r=exec(l[i]); if(r) return r; }
    return 0;
}
static int execBlock(Stmt **l,int n){
    int save=nvars; int r=execList(l,n); nvars=save; return r;
}
static int exec(Stmt *s){
    switch(s->kind){
    case S_LET: { Value v=eval(s->e); pushVar(s->id,v); return 0; }
    case S_ASSIGN: {
        int vi=lookup(s->id,s->line);
        if(s->nidx==0){ Value v=eval(s->e); vars[vi].v=v; return 0; }
        Value c=vars[vi].v;
        for(int k=0;k<s->nidx-1;k++){
            Value i=eval(s->idx[k]);
            if(!c.t||i.t) rterr(s->idxline[k],"type error");
            if(i.i<0||i.i>=c.a->len) rterr(s->idxline[k],"index out of range");
            c=c.a->items[i.i];
        }
        Value last=eval(s->idx[s->nidx-1]);
        Value v=eval(s->e);
        int ln=s->idxline[s->nidx-1];
        if(!c.t||last.t) rterr(ln,"type error");
        if(last.i<0||last.i>=c.a->len) rterr(ln,"index out of range");
        c.a->items[last.i]=v;
        return 0;
    }
    case S_EXPR: eval(s->e); return 0;
    case S_PRINT: { Value v=eval(s->e); printValue(v); putchar('\n'); return 0; }
    case S_IF: {
        Value c=eval(s->e);
        if(c.t) rterr(s->line,"type error");
        if(c.i) return execBlock(s->body,s->nbody);
        if(s->els) return exec(s->els);
        return 0;
    }
    case S_WHILE:
        for(;;){
            Value c=eval(s->e);
            if(c.t) rterr(s->line,"type error");
            if(!c.i) break;
            int r=execBlock(s->body,s->nbody);
            if(r==1) break;
            if(r==3) return 3;
        }
        return 0;
    case S_BREAK: return 1;
    case S_CONT: return 2;
    case S_RET: retValue = s->e ? eval(s->e) : mkint(0); return 3;
    case S_BLOCK: return execBlock(s->body,s->nbody);
    }
    return 0;
}

int main(void){
    size_t cap=65536,len=0; char *src=malloc(cap); size_t r;
    while((r=fread(src+len,1,cap-len,stdin))>0){ len+=r; if(len==cap){cap*=2; src=realloc(src,cap);} }
    lex(src,(int)len);
    funcOf=malloc(sizeof(int)*(nnames+1));
    for(int i=0;i<=nnames;i++) funcOf[i]=-1;
    pos=0; declStart=0; declTop=0;
    while(cur()->type!=T_EOF){
        if(cur()->type==K_FN) parseFunc();
        else pushStmt(&top,&ntop,parseStmt());
    }
    base=0;
    for(int i=0;i<ntop;i++) exec(top[i]);
    fflush(stdout);
    return 0;
}
```