The interpreter works in three stages: a lexer, a recursive-descent parser that also applies the static rules, and a tree-walking evaluator.

**Syntax errors**
- The lexer stops at the first invalid token. That token can only be reached if everything before it parsed correctly, so the parser reports it in source order like any other bad token.
- The parser never accepts a token that cannot lead to a valid program, so the token where it fails is the required error token.
- At end of input, the EOF token carries the line of the last real token.
- The static rules are checked at the exact token that breaks them:
  - `break`/`continue` outside a loop, and `return` outside a function, at the keyword.
  - A duplicate function name, at the name in the later definition.
  - A duplicate parameter, at the later parameter.
  - A duplicate `let` in the same block, at the name after `let`. Parameters are pre-loaded into the body block's name set.
- An assignment is recognised after parsing a full expression. If the next token is `=`, the expression must be a bare identifier followed only by indexes, with no parentheses anywhere in it. Otherwise the error is at the `=`.

**Running the program**
- Variables live on one stack of (name, value) pairs. A call records a frame base, and lookups search only from the top of the stack down to that base. A block saves the stack size on entry and cuts the stack back to it on exit.
- Assignments keep an index into the stack, not a pointer, because calls inside the right-hand side may grow the stack.
- Arrays are heap-allocated references and are never freed.
- Printing tracks the arrays currently being printed and prints `[...]` when it meets one of them again.
- `break`, `continue` and `return` are passed back as result codes. Runtime errors are thrown as exceptions carrying the line and kind.
- Integer overflow is detected with `__builtin_*_overflow`, a compiler builtin rather than a library function.
- Call frames are kept lean so that 1000 nested calls fit in the stack.

```cpp
#include <bits/stdc++.h>
using namespace std;

enum TK { T_INT, T_IDENT, T_FN, T_LET, T_IF, T_ELSE, T_WHILE, T_BREAK, T_CONTINUE, T_RETURN, T_PRINT, T_ARRAY, T_LEN,
 T_PLUS, T_MINUS, T_STAR, T_SLASH, T_PCT, T_EQ, T_NE, T_LT, T_LE, T_GT, T_GE, T_AND, T_OR, T_NOT, T_ASSIGN,
 T_LP, T_RP, T_LB, T_RB, T_LC, T_RC, T_COMMA, T_SEMI, T_INVALID, T_EOF };
struct Token { TK k; int line; long long v; int name; };
struct SynErr { int line; };
struct RtErr { int line; const char* kind; };

unordered_map<string,int> internMap;
int intern(const string& s){ auto it=internMap.find(s); if(it!=internMap.end()) return it->second; int id=internMap.size(); internMap[s]=id; return id; }

enum EK { E_INT, E_VAR, E_CALL, E_ARRAYNEW, E_LEN, E_LIST, E_INDEX, E_UN, E_BIN, E_AND, E_OR };
struct Expr { int k=0; int line=0; int op=0; long long v=0; int name=-1; bool paren=false; Expr*a=nullptr; Expr*b=nullptr; vector<Expr*> args; };
enum SK { S_LET, S_ASSIGN, S_IDX, S_EXPR, S_PRINT, S_IF, S_WHILE, S_BREAK, S_CONT, S_RET, S_BLOCK };
struct Stmt { int k=0; int line=0; int name=-1; Expr* e=nullptr; vector<Expr*> idx; vector<int> idxLines; vector<Stmt*> body; Stmt* thenB=nullptr; Stmt* elseS=nullptr; };
struct Func { int name; vector<int> params; Stmt* body; };

vector<Token> toks;
vector<Func> funcs;
vector<Stmt*> topStmts;

struct Parser {
    size_t pos=0; int loopDepth=0; bool inFunc=false;
    set<int> funcNames;
    Token& cur(){ return toks[pos]; }
    void adv(){ if(toks[pos].k!=T_EOF) pos++; }
    [[noreturn]] void err(const Token& t){ throw SynErr{t.line}; }
    void expect(TK k){ if(cur().k!=k) err(cur()); adv(); }
    Expr* mk(int k,int line){ Expr* e=new Expr(); e->k=k; e->line=line; return e; }
    void parseArgs(vector<Expr*>& v){ v.push_back(parseExpr()); while(cur().k==T_COMMA){ adv(); v.push_back(parseExpr()); } }
    Expr* parsePrimary(){
        Token t=cur();
        switch(t.k){
        case T_INT:{ adv(); Expr*e=mk(E_INT,t.line); e->v=t.v; return e; }
        case T_IDENT:{ adv();
            if(cur().k==T_LP){ adv(); Expr*e=mk(E_CALL,t.line); e->name=t.name; if(cur().k!=T_RP) parseArgs(e->args); expect(T_RP); return e; }
            Expr*e=mk(E_VAR,t.line); e->name=t.name; return e; }
        case T_ARRAY: case T_LEN:{ adv(); expect(T_LP); Expr*a=parseExpr(); expect(T_RP); Expr*e=mk(t.k==T_ARRAY?E_ARRAYNEW:E_LEN,t.line); e->a=a; return e; }
        case T_LP:{ adv(); Expr*e=parseExpr(); expect(T_RP); e->paren=true; return e; }
        case T_LB:{ adv(); Expr*e=mk(E_LIST,t.line); if(cur().k!=T_RB) parseArgs(e->args); expect(T_RB); return e; }
        default: err(t);
        }
    }
    Expr* parsePostfix(){
        Expr* p=parsePrimary();
        while(cur().k==T_LB){ int line=cur().line; adv(); Expr* i=parseExpr(); expect(T_RB); Expr*e=mk(E_INDEX,line); e->a=p; e->b=i; p=e; }
        return p;
    }
    Expr* parseUnary(){
        if(cur().k==T_MINUS||cur().k==T_NOT){ Token t=cur(); adv(); Expr*a=parseUnary(); Expr*e=mk(E_UN,t.line); e->op=t.k; e->a=a; return e; }
        return parsePostfix();
    }
    Expr* bin(int k,int op,int line,Expr*a,Expr*b){ Expr*e=mk(k,line); e->op=op; e->a=a; e->b=b; return e; }
    Expr* parseProd(){ Expr*a=parseUnary(); while(cur().k==T_STAR||cur().k==T_SLASH||cur().k==T_PCT){ Token t=cur(); adv(); Expr*b=parseUnary(); a=bin(E_BIN,t.k,t.line,a,b);} return a; }
    Expr* parseSum(){ Expr*a=parseProd(); while(cur().k==T_PLUS||cur().k==T_MINUS){ Token t=cur(); adv(); Expr*b=parseProd(); a=bin(E_BIN,t.k,t.line,a,b);} return a; }
    Expr* parseRel(){ Expr*a=parseSum(); TK k=cur().k; if(k==T_LT||k==T_LE||k==T_GT||k==T_GE){ Token t=cur(); adv(); Expr*b=parseSum(); a=bin(E_BIN,t.k,t.line,a,b);} return a; }
    Expr* parseEq(){ Expr*a=parseRel(); TK k=cur().k; if(k==T_EQ||k==T_NE){ Token t=cur(); adv(); Expr*b=parseRel(); a=bin(E_BIN,t.k,t.line,a,b);} return a; }
    Expr* parseAnd(){ Expr*a=parseEq(); while(cur().k==T_AND){ Token t=cur(); adv(); Expr*b=parseEq(); a=bin(E_AND,t.k,t.line,a,b);} return a; }
    Expr* parseExpr(){ Expr*a=parseAnd(); while(cur().k==T_OR){ Token t=cur(); adv(); Expr*b=parseAnd(); a=bin(E_OR,t.k,t.line,a,b);} return a; }
    static bool isTarget(Expr*e){ if(e->paren) return false; if(e->k==E_VAR) return true; if(e->k==E_INDEX) return isTarget(e->a); return false; }
    Stmt* mks(int k,int line){ Stmt*s=new Stmt(); s->k=k; s->line=line; return s; }
    Stmt* parseBlock(const vector<int>* params){
        int line=cur().line;
        expect(T_LC);
        set<int> names; if(params) for(int p:params[0]) names.insert(p);
        Stmt* b=mks(S_BLOCK,line);
        while(cur().k!=T_RC){ if(cur().k==T_EOF) err(cur()); b->body.push_back(parseStatement(names)); }
        adv();
        return b;
    }
    Stmt* parseIf(){
        Token t=cur(); adv(); expect(T_LP); Expr*c=parseExpr(); expect(T_RP);
        Stmt*s=mks(S_IF,t.line); s->e=c; s->thenB=parseBlock(nullptr);
        if(cur().k==T_ELSE){ adv(); if(cur().k==T_IF) s->elseS=parseIf(); else if(cur().k==T_LC) s->elseS=parseBlock(nullptr); else err(cur()); }
        return s;
    }
    Stmt* parseStatement(set<int>& names){
        Token t=cur();
        switch(t.k){
        case T_LET:{ adv(); if(cur().k!=T_IDENT) err(cur()); int nm=cur().name; if(names.count(nm)) err(cur()); names.insert(nm); adv(); expect(T_ASSIGN); Expr*e=parseExpr(); expect(T_SEMI); Stmt*s=mks(S_LET,t.line); s->name=nm; s->e=e; return s; }
        case T_PRINT:{ adv(); Expr*e=parseExpr(); expect(T_SEMI); Stmt*s=mks(S_PRINT,t.line); s->e=e; return s; }
        case T_IF: return parseIf();
        case T_WHILE:{ adv(); expect(T_LP); Expr*c=parseExpr(); expect(T_RP); loopDepth++; Stmt*b=parseBlock(nullptr); loopDepth--; Stmt*s=mks(S_WHILE,t.line); s->e=c; s->thenB=b; return s; }
        case T_BREAK: case T_CONTINUE:{ if(loopDepth==0) err(t); adv(); expect(T_SEMI); return mks(t.k==T_BREAK?S_BREAK:S_CONT,t.line); }
        case T_RETURN:{ if(!inFunc) err(t); adv(); Stmt*s=mks(S_RET,t.line); if(cur().k==T_SEMI){ adv(); } else { s->e=parseExpr(); expect(T_SEMI);} return s; }
        case T_LC: return parseBlock(nullptr);
        default:{
            Expr*e=parseExpr();
            if(cur().k==T_ASSIGN){
                if(!isTarget(e)) err(cur());
                adv(); Expr*rhs=parseExpr(); expect(T_SEMI);
                vector<Expr*> idx; vector<int> lines; Expr*x=e;
                while(x->k==E_INDEX){ idx.push_back(x->b); lines.push_back(x->line); x=x->a; }
                reverse(idx.begin(),idx.end()); reverse(lines.begin(),lines.end());
                Stmt*s=mks(idx.empty()?S_ASSIGN:S_IDX,x->line); s->name=x->name; s->e=rhs; s->idx=idx; s->idxLines=lines; return s;
            }
            expect(T_SEMI);
            Stmt*s=mks(S_EXPR,t.line); s->e=e; return s;
        }
        }
    }
    void parseFunc(){
        adv();
        if(cur().k!=T_IDENT) err(cur());
        int nm=cur().name; if(funcNames.count(nm)) err(cur()); funcNames.insert(nm); adv();
        expect(T_LP);
        vector<int> params;
        if(cur().k!=T_RP){
            while(true){
                if(cur().k!=T_IDENT) err(cur());
                int p=cur().name; for(int q:params) if(q==p) err(cur());
                params.push_back(p); adv();
                if(cur().k==T_COMMA){ adv(); continue; }
                break;
            }
        }
        expect(T_RP);
        inFunc=true; Stmt*b=parseBlock(&params); inFunc=false;
        funcs.push_back({nm,params,b});
    }
    void parseProgram(){
        set<int> names;
        while(cur().k!=T_EOF){
            if(cur().k==T_FN) parseFunc();
            else topStmts.push_back(parseStatement(names));
        }
    }
};

struct Arr;
struct Value { long long i=0; Arr* a=nullptr; };
struct Arr { vector<Value> v; };

vector<pair<int,Value>> vars;
size_t frameBase=0; int depth=0; string out; vector<int> funcOf; Value retVal;
enum { R_NORM=0, R_BREAK, R_CONT, R_RET };

[[noreturn]] void rerr(int line,const char* k){ throw RtErr{line,k}; }

size_t lookup(int name,int line){
    for(size_t i=vars.size(); i-- > frameBase;) if(vars[i].first==name) return i;
    rerr(line,"undefined variable");
}
Value eval(Expr*e);
int execStmts(vector<Stmt*>& v);

__attribute__((noinline)) Value evalCall(Expr*e){
    int fi = (size_t)e->name < funcOf.size() ? funcOf[e->name] : -1;
    if(fi<0) rerr(e->line,"undefined function");
    Func& f=funcs[fi];
    if(f.params.size()!=e->args.size()) rerr(e->line,"wrong argument count");
    vector<Value> av; av.reserve(e->args.size());
    for(Expr*a:e->args) av.push_back(eval(a));
    if(depth>=1000) rerr(e->line,"stack overflow");
    depth++; size_t sb=frameBase, ss=vars.size(); frameBase=ss;
    for(size_t i=0;i<av.size();i++) vars.push_back({f.params[i],av[i]});
    Value r;
    int res=execStmts(f.body->body);
    if(res==R_RET) r=retVal;
    vars.resize(ss); frameBase=sb; depth--;
    return r;
}
__attribute__((noinline)) Value evalList(Expr*e){
    Arr* a=new Arr(); a->v.reserve(e->args.size());
    for(Expr*x:e->args) a->v.push_back(eval(x));
    Value r; r.a=a; return r;
}
const long long MN=LLONG_MIN;
__attribute__((noinline)) Value evalBin(Expr*e){
    Value a=eval(e->a); Value b=eval(e->b);
    Value r; int op=e->op; int L=e->line;
    if(op==T_EQ||op==T_NE){
        bool eq;
        if(!a.a&&!b.a) eq=a.i==b.i; else if(a.a&&b.a) eq=a.a==b.a; else rerr(L,"type error");
        r.i = (op==T_EQ)?eq:!eq; return r;
    }
    if(a.a||b.a) rerr(L,"type error");
    long long x=a.i,y=b.i,z;
    switch(op){
    case T_PLUS: if(__builtin_add_overflow(x,y,&z)) rerr(L,"overflow"); r.i=z; break;
    case T_MINUS: if(__builtin_sub_overflow(x,y,&z)) rerr(L,"overflow"); r.i=z; break;
    case T_STAR: if(__builtin_mul_overflow(x,y,&z)) rerr(L,"overflow"); r.i=z; break;
    case T_SLASH: if(y==0) rerr(L,"division by zero"); if(x==MN&&y==-1) rerr(L,"overflow"); r.i=x/y; break;
    case T_PCT: if(y==0) rerr(L,"division by zero"); r.i = (y==-1)?0:x%y; break;
    case T_LT: r.i=x<y; break;
    case T_LE: r.i=x<=y; break;
    case T_GT: r.i=x>y; break;
    case T_GE: r.i=x>=y; break;
    }
    return r;
}
Value eval(Expr*e){
    switch(e->k){
    case E_INT:{ Value r; r.i=e->v; return r; }
    case E_VAR: return vars[lookup(e->name,e->line)].second;
    case E_CALL: return evalCall(e);
    case E_LIST: return evalList(e);
    case E_BIN: return evalBin(e);
    case E_AND: case E_OR:{
        Value a=eval(e->a); if(a.a) rerr(e->line,"type error");
        Value r;
        if(e->k==E_AND){ if(a.i==0){ r.i=0; return r; } }
        else { if(a.i!=0){ r.i=1; return r; } }
        Value b=eval(e->b); if(b.a) rerr(e->line,"type error");
        r.i = b.i!=0; return r;
    }
    case E_UN:{
        Value a=eval(e->a); if(a.a) rerr(e->line,"type error");
        Value r;
        if(e->op==T_MINUS){ if(a.i==MN) rerr(e->line,"overflow"); r.i=-a.i; }
        else r.i = a.i==0;
        return r;
    }
    case E_INDEX:{
        Value a=eval(e->a); Value i=eval(e->b);
        if(!a.a||i.a) rerr(e->line,"type error");
        if(i.i<0||i.i>=(long long)a.a->v.size()) rerr(e->line,"index out of range");
        return a.a->v[i.i];
    }
    case E_ARRAYNEW:{
        Value a=eval(e->a); if(a.a) rerr(e->line,"type error");
        if(a.i<0) rerr(e->line,"negative size");
        Arr* ar=new Arr(); ar->v.resize(a.i); Value r; r.a=ar; return r;
    }
    case E_LEN:{
        Value a=eval(e->a); if(!a.a) rerr(e->line,"type error");
        Value r; r.i=a.a->v.size(); return r;
    }
    }
    return Value();
}
vector<Arr*> pst;
void printVal(const Value& v){
    if(!v.a){ out+=to_string(v.i); return; }
    for(Arr* p:pst) if(p==v.a){ out+="[...]"; return; }
    pst.push_back(v.a); out+='[';
    for(size_t i=0;i<v.a->v.size();i++){ if(i) out+=", "; printVal(v.a->v[i]); }
    out+=']'; pst.pop_back();
}
__attribute__((noinline)) int execIdx(Stmt*s){
    size_t idx=lookup(s->name,s->line);
    Value cur=vars[idx].second;
    size_t k=s->idx.size();
    for(size_t j=0;j+1<k;j++){
        Value iv=eval(s->idx[j]);
        if(!cur.a||iv.a) rerr(s->idxLines[j],"type error");
        if(iv.i<0||iv.i>=(long long)cur.a->v.size()) rerr(s->idxLines[j],"index out of range");
        cur=cur.a->v[iv.i];
    }
    Value ik=eval(s->idx[k-1]);
    Value v=eval(s->e);
    int L=s->idxLines[k-1];
    if(!cur.a||ik.a) rerr(L,"type error");
    if(ik.i<0||ik.i>=(long long)cur.a->v.size()) rerr(L,"index out of range");
    cur.a->v[ik.i]=v;
    return R_NORM;
}
int exec(Stmt*s);
int execBlock(Stmt*s){
    size_t saved=vars.size();
    int r=execStmts(s->body);
    vars.resize(saved);
    return r;
}
int exec(Stmt*s){
    switch(s->k){
    case S_LET:{ Value v=eval(s->e); vars.push_back({s->name,v}); return R_NORM; }
    case S_ASSIGN:{ size_t idx=lookup(s->name,s->line); Value v=eval(s->e); vars[idx].second=v; return R_NORM; }
    case S_IDX: return execIdx(s);
    case S_EXPR: eval(s->e); return R_NORM;
    case S_PRINT:{ Value v=eval(s->e); printVal(v); out+='\n'; return R_NORM; }
    case S_IF:{ Value c=eval(s->e); if(c.a) rerr(s->line,"type error");
        if(c.i) return execBlock(s->thenB); else if(s->elseS) return exec(s->elseS); return R_NORM; }
    case S_WHILE:{
        for(;;){
            Value c=eval(s->e); if(c.a) rerr(s->line,"type error");
            if(!c.i) break;
            int r=execBlock(s->thenB);
            if(r==R_BREAK) break;
            if(r==R_RET) return r;
        }
        return R_NORM;
    }
    case S_BREAK: return R_BREAK;
    case S_CONT: return R_CONT;
    case S_RET: if(s->e) retVal=eval(s->e); else retVal=Value(); return R_RET;
    case S_BLOCK: return execBlock(s);
    }
    return R_NORM;
}
int execStmts(vector<Stmt*>& v){
    for(Stmt*s:v){ int r=exec(s); if(r) return r; }
    return R_NORM;
}

int main(){
    string src((istreambuf_iterator<char>(cin)), istreambuf_iterator<char>());
    static const unordered_map<string,TK> kw={{"fn",T_FN},{"let",T_LET},{"if",T_IF},{"else",T_ELSE},{"while",T_WHILE},{"break",T_BREAK},{"continue",T_CONTINUE},{"return",T_RETURN},{"print",T_PRINT},{"array",T_ARRAY},{"len",T_LEN}};
    int line=1; size_t i=0, n=src.size();
    while(i<n){
        char c=src[i];
        if(c=='\n'){ line++; i++; continue; }
        if(c==' '||c=='\t'||c=='\r'){ i++; continue; }
        if(c=='#'){ while(i<n&&src[i]!='\n') i++; continue; }
        Token t; t.line=line; t.v=0; t.name=-1;
        if(isdigit((unsigned char)c)){
            bool ovf=false; long long v=0;
            while(i<n&&isdigit((unsigned char)src[i])){
                int d=src[i]-'0';
                if(!ovf){ if(v>(LLONG_MAX-d)/10) ovf=true; else v=v*10+d; }
                i++;
            }
            if(ovf){ t.k=T_INVALID; toks.push_back(t); break; }
            t.k=T_INT; t.v=v; toks.push_back(t); continue;
        }
        if(isalpha((unsigned char)c)||c=='_'){
            size_t j=i; while(j<n&&(isalnum((unsigned char)src[j])||src[j]=='_')) j++;
            string w=src.substr(i,j-i); i=j;
            auto it=kw.find(w);
            if(it!=kw.end()) t.k=it->second; else { t.k=T_IDENT; t.name=intern(w); }
            toks.push_back(t); continue;
        }
        char d = i+1<n?src[i+1]:0;
        TK k=T_INVALID; int len=1;
        switch(c){
        case '+': k=T_PLUS; break; case '-': k=T_MINUS; break; case '*': k=T_STAR; break;
        case '/': k=T_SLASH; break; case '%': k=T_PCT; break;
        case '=': if(d=='='){k=T_EQ;len=2;} else k=T_ASSIGN; break;
        case '!': if(d=='='){k=T_NE;len=2;} else k=T_NOT; break;
        case '<': if(d=='='){k=T_LE;len=2;} else k=T_LT; break;
        case '>': if(d=='='){k=T_GE;len=2;} else k=T_GT; break;
        case '&': if(d=='&'){k=T_AND;len=2;} break;
        case '|': if(d=='|'){k=T_OR;len=2;} break;
        case '(': k=T_LP; break; case ')': k=T_RP; break;
        case '[': k=T_LB; break; case ']': k=T_RB; break;
        case '{': k=T_LC; break; case '}': k=T_RC; break;
        case ',': k=T_COMMA; break; case ';': k=T_SEMI; break;
        }
        t.k=k; toks.push_back(t); i+=len;
        if(k==T_INVALID) break;
    }
    Token eof; eof.k=T_EOF; eof.line= toks.empty()?1:toks.back().line; eof.v=0; eof.name=-1;
    toks.push_back(eof);
    try{
        Parser p; p.parseProgram();
    } catch(SynErr& e){
        printf("SYNTAX ERROR line %d\n", e.line);
        return 0;
    }
    funcOf.assign(internMap.size()+1,-1);
    for(size_t f=0;f<funcs.size();f++) funcOf[funcs[f].name]=f;
    try{
        execStmts(topStmts);
    } catch(RtErr& e){
        fwrite(out.data(),1,out.size(),stdout);
        printf("RUNTIME ERROR line %d: %s\n", e.line, e.kind);
        return 0;
    }
    fwrite(out.data(),1,out.size(),stdout);
    return 0;
}
```