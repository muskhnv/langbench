The program first checks the whole input and only runs it if that check passes. It works in three stages:

**1. Lexer**
- Tokens are read longest-match first, and each token records its line.
- An integer literal larger than 9223372036854775807 becomes an invalid token. So does any unknown character, including a lone `&` or `|`.

**2. Parser and static rules**
- A recursive-descent parser stops at the first token that cannot continue a valid program and reports its line.
- If the input ends early, the error is reported on the line of the last token.
- Statements that start with an expression are parsed as an expression first. If an `=` follows, the expression must be a plain variable with zero or more indexes and no parentheses. Otherwise the `=` is the error token.
- The five static rules are checked at the token that breaks them:
  - a loop-depth counter for `break` and `continue`;
  - an "inside a function" flag for `return`;
  - a table of function names for duplicate definitions;
  - a set per function for duplicate parameters;
  - a set of `let` names per block, with the top level counting as one block.

**3. Tree-walking interpreter**
- All variables live in one flat list. Entering a block remembers the list's size, and leaving it cuts the list back to that size.
- Each function call only searches the part of the list that it added, so it cannot see top-level variables or its caller's variables.
- Arrays are shared references and are never freed.
- Arithmetic uses overflow-checked builtins.
- Runtime errors stop the program through an exception that carries the line and the error kind.
- Printing keeps the chain of arrays currently being printed, so an array that contains itself prints as `[...]`.

```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;

enum Tok { T_INT, T_IDENT, T_FN, T_LET, T_IF, T_ELSE, T_WHILE, T_BREAK, T_CONTINUE, T_RETURN, T_PRINT, T_ARRAY, T_LEN,
  T_PLUS, T_MINUS, T_STAR, T_SLASH, T_PCT, T_EQ, T_NE, T_LT, T_LE, T_GT, T_GE, T_AND, T_OR, T_NOT, T_ASSIGN,
  T_LP, T_RP, T_LB, T_RB, T_LC, T_RC, T_COMMA, T_SEMI, T_INVALID, T_END };
struct Token{Tok k;int line;ll v;string s;};

vector<Token> lexAll(const string& src){
    vector<Token> r; int line=1; size_t i=0,n=src.size();
    static map<string,Tok> kw={{"fn",T_FN},{"let",T_LET},{"if",T_IF},{"else",T_ELSE},{"while",T_WHILE},{"break",T_BREAK},
        {"continue",T_CONTINUE},{"return",T_RETURN},{"print",T_PRINT},{"array",T_ARRAY},{"len",T_LEN}};
    while(i<n){
        char c=src[i];
        if(c=='\n'){line++;i++;continue;}
        if(c==' '||c=='\t'||c=='\r'){i++;continue;}
        if(c=='#'){while(i<n&&src[i]!='\n')i++;continue;}
        Token t; t.line=line; t.v=0;
        if(c>='0'&&c<='9'){
            size_t j=i; while(j<n&&src[j]>='0'&&src[j]<='9')j++;
            string d=src.substr(i,j-i); i=j;
            size_t z=0; while(z+1<d.size()&&d[z]=='0')z++; d=d.substr(z);
            if(d.size()>19||(d.size()==19&&d>"9223372036854775807")) t.k=T_INVALID;
            else {t.k=T_INT;t.v=stoll(d);}
        } else if(isalpha((unsigned char)c)||c=='_'){
            size_t j=i; while(j<n&&(isalnum((unsigned char)src[j])||src[j]=='_'))j++;
            t.s=src.substr(i,j-i); i=j;
            auto it=kw.find(t.s); t.k = it==kw.end()?T_IDENT:it->second;
        } else {
            char d = i+1<n?src[i+1]:0;
            Tok k=T_INVALID; int len=1;
            if(c=='='&&d=='='){k=T_EQ;len=2;}
            else if(c=='!'&&d=='='){k=T_NE;len=2;}
            else if(c=='<'&&d=='='){k=T_LE;len=2;}
            else if(c=='>'&&d=='='){k=T_GE;len=2;}
            else if(c=='&'&&d=='&'){k=T_AND;len=2;}
            else if(c=='|'&&d=='|'){k=T_OR;len=2;}
            else switch(c){
                case '+':k=T_PLUS;break; case '-':k=T_MINUS;break; case '*':k=T_STAR;break;
                case '/':k=T_SLASH;break; case '%':k=T_PCT;break; case '<':k=T_LT;break; case '>':k=T_GT;break;
                case '!':k=T_NOT;break; case '=':k=T_ASSIGN;break; case '(':k=T_LP;break; case ')':k=T_RP;break;
                case '[':k=T_LB;break; case ']':k=T_RB;break; case '{':k=T_LC;break; case '}':k=T_RC;break;
                case ',':k=T_COMMA;break; case ';':k=T_SEMI;break; default: k=T_INVALID;
            }
            t.k=k; i+=len;
        }
        r.push_back(t);
    }
    r.push_back({T_END,line,0,""});
    return r;
}

enum EK{E_INT,E_VAR,E_CALL,E_ARRNEW,E_LEN,E_LIT,E_INDEX,E_NEG,E_NOT,E_AND,E_OR,E_BIN};
struct Expr{EK k;int line;bool paren=false;ll v=0;int name=-1;int op=0;int fidx=-1;string fname;vector<Expr*> kids;};
enum SK{S_LET,S_ASSIGN,S_EXPR,S_PRINT,S_IF,S_WHILE,S_BREAK,S_CONT,S_RET,S_BLOCK};
struct Stmt{SK k;int line=0;int name=-1;Expr* e=nullptr;vector<Expr*> idx;vector<int> idxLines;Stmt* body=nullptr;Stmt* els=nullptr;vector<Stmt*> stmts;};
struct Func{string name;vector<int> params;Stmt* body;};

struct SynErr{int line;};
map<string,int> names;
int intern(const string& s){auto it=names.find(s); if(it!=names.end())return it->second; int id=names.size(); names[s]=id; return id;}

vector<Func> funcs; map<string,int> funcIdx; vector<Expr*> callNodes;
vector<Stmt*> topStmts;

struct Parser{
    vector<Token> t; size_t p=0; int lastLine=1;
    int loopDepth=0; bool inFunc=false;
    vector<set<string>> declStack;
    [[noreturn]] void err(const Token& tk){ throw SynErr{tk.k==T_END?lastLine:tk.line}; }
    const Token& cur(){return t[p];}
    Token expect(Tok k){ if(t[p].k!=k) err(t[p]); return t[p++]; }
    Expr* mk(EK k,int line){Expr* e=new Expr(); e->k=k; e->line=line; return e;}

    void program(){
        declStack.push_back({});
        while(cur().k!=T_END){
            if(cur().k==T_FN) funcdef();
            else topStmts.push_back(statement());
        }
    }
    void funcdef(){
        p++;
        Token nm=expect(T_IDENT);
        if(funcIdx.count(nm.s)) err(nm);
        funcIdx[nm.s]=funcs.size();
        funcs.push_back({nm.s,{},nullptr});
        int fi=funcs.size()-1;
        expect(T_LP);
        set<string> ps; vector<int> params;
        if(cur().k==T_IDENT){
            while(true){
                Token pt=expect(T_IDENT);
                if(ps.count(pt.s)) err(pt);
                ps.insert(pt.s); params.push_back(intern(pt.s));
                if(cur().k==T_COMMA){p++;continue;}
                break;
            }
        }
        expect(T_RP);
        inFunc=true; loopDepth=0;
        Stmt* b=block(ps);
        inFunc=false; loopDepth=0;
        funcs[fi].params=params; funcs[fi].body=b;
    }
    Stmt* block(const set<string>& init={}){
        Token lc=expect(T_LC);
        declStack.push_back(init);
        Stmt* s=new Stmt(); s->k=S_BLOCK; s->line=lc.line;
        while(cur().k!=T_RC){
            if(cur().k==T_END) err(cur());
            s->stmts.push_back(statement());
        }
        p++;
        declStack.pop_back();
        return s;
    }
    Stmt* ifstmt(){
        Token kw=expect(T_IF); expect(T_LP); Expr* c=expr(); expect(T_RP);
        Stmt* b=block();
        Stmt* s=new Stmt(); s->k=S_IF; s->line=kw.line; s->e=c; s->body=b;
        if(cur().k==T_ELSE){
            p++;
            if(cur().k==T_IF) s->els=ifstmt();
            else if(cur().k==T_LC) s->els=block();
            else err(cur());
        }
        return s;
    }
    Stmt* statement(){
        Token tk=cur();
        Stmt* s=new Stmt(); s->line=tk.line;
        switch(tk.k){
        case T_FN: err(tk);
        case T_LET:{
            p++; Token nm=expect(T_IDENT);
            auto& ds=declStack.back();
            if(ds.count(nm.s)) err(nm);
            ds.insert(nm.s);
            expect(T_ASSIGN);
            s->k=S_LET; s->name=intern(nm.s); s->e=expr(); expect(T_SEMI); return s;
        }
        case T_PRINT:{
            p++; s->k=S_PRINT; s->e=expr(); expect(T_SEMI); return s;
        }
        case T_IF: delete s; return ifstmt();
        case T_WHILE:{
            p++; expect(T_LP); s->e=expr(); expect(T_RP);
            loopDepth++; s->body=block(); loopDepth--;
            s->k=S_WHILE; return s;
        }
        case T_BREAK: case T_CONTINUE:{
            if(loopDepth==0) err(tk);
            p++; expect(T_SEMI); s->k= tk.k==T_BREAK?S_BREAK:S_CONT; return s;
        }
        case T_RETURN:{
            if(!inFunc) err(tk);
            p++; s->k=S_RET;
            if(cur().k!=T_SEMI) s->e=expr();
            expect(T_SEMI); return s;
        }
        case T_LC: delete s; return block();
        default: break;
        }
        Expr* e=expr();
        if(cur().k==T_ASSIGN){
            Token eq=cur();
            vector<Expr*> idx; vector<int> lines;
            Expr* x=e;
            while(x->k==E_INDEX&&!x->paren){ idx.push_back(x->kids[1]); lines.push_back(x->line); x=x->kids[0]; }
            if(x->k!=E_VAR||x->paren) err(eq);
            reverse(idx.begin(),idx.end()); reverse(lines.begin(),lines.end());
            p++;
            Expr* rhs=expr(); expect(T_SEMI);
            s->k=S_ASSIGN; s->name=x->name; s->line=x->line; s->idx=idx; s->idxLines=lines; s->e=rhs;
            return s;
        }
        expect(T_SEMI);
        s->k=S_EXPR; s->e=e; return s;
    }
    Expr* expr(){
        Expr* l=andE();
        while(cur().k==T_OR){ int ln=cur().line; p++; Expr* r=andE(); Expr* n=mk(E_OR,ln); n->kids={l,r}; l=n; }
        return l;
    }
    Expr* andE(){
        Expr* l=equality();
        while(cur().k==T_AND){ int ln=cur().line; p++; Expr* r=equality(); Expr* n=mk(E_AND,ln); n->kids={l,r}; l=n; }
        return l;
    }
    Expr* equality(){
        Expr* l=relation();
        if(cur().k==T_EQ||cur().k==T_NE){ int ln=cur().line; int op=cur().k; p++; Expr* r=relation(); Expr* n=mk(E_BIN,ln); n->op=op; n->kids={l,r}; l=n; }
        return l;
    }
    Expr* relation(){
        Expr* l=sum();
        Tok k=cur().k;
        if(k==T_LT||k==T_LE||k==T_GT||k==T_GE){ int ln=cur().line; p++; Expr* r=sum(); Expr* n=mk(E_BIN,ln); n->op=k; n->kids={l,r}; l=n; }
        return l;
    }
    Expr* sum(){
        Expr* l=product();
        while(cur().k==T_PLUS||cur().k==T_MINUS){ int ln=cur().line; int op=cur().k; p++; Expr* r=product(); Expr* n=mk(E_BIN,ln); n->op=op; n->kids={l,r}; l=n; }
        return l;
    }
    Expr* product(){
        Expr* l=unary();
        while(cur().k==T_STAR||cur().k==T_SLASH||cur().k==T_PCT){ int ln=cur().line; int op=cur().k; p++; Expr* r=unary(); Expr* n=mk(E_BIN,ln); n->op=op; n->kids={l,r}; l=n; }
        return l;
    }
    Expr* unary(){
        if(cur().k==T_MINUS||cur().k==T_NOT){
            Expr* n=mk(cur().k==T_MINUS?E_NEG:E_NOT,cur().line); p++;
            n->kids={unary()}; return n;
        }
        return postfix();
    }
    Expr* postfix(){
        Expr* e=primary();
        while(cur().k==T_LB){
            int ln=cur().line; p++;
            Expr* i=expr(); expect(T_RB);
            Expr* n=mk(E_INDEX,ln); n->kids={e,i}; e=n;
        }
        return e;
    }
    void args(Expr* n,Tok close){
        if(cur().k==close){p++;return;}
        while(true){
            n->kids.push_back(expr());
            if(cur().k==T_COMMA){p++;continue;}
            break;
        }
        expect(close);
    }
    Expr* primary(){
        Token tk=cur();
        switch(tk.k){
        case T_INT:{p++; Expr* n=mk(E_INT,tk.line); n->v=tk.v; return n;}
        case T_IDENT:{
            p++;
            if(cur().k==T_LP){
                p++; Expr* n=mk(E_CALL,tk.line); n->fname=tk.s; args(n,T_RP); callNodes.push_back(n); return n;
            }
            Expr* n=mk(E_VAR,tk.line); n->name=intern(tk.s); return n;
        }
        case T_ARRAY: case T_LEN:{
            p++; expect(T_LP); Expr* n=mk(tk.k==T_ARRAY?E_ARRNEW:E_LEN,tk.line);
            n->kids={expr()}; expect(T_RP); return n;
        }
        case T_LP:{
            p++; Expr* e=expr(); expect(T_RP); e->paren=true; return e;
        }
        case T_LB:{
            p++; Expr* n=mk(E_LIT,tk.line); args(n,T_RB); return n;
        }
        default: err(tk);
        }
    }
};

// ---------- runtime
struct Arr;
struct Value{ll i=0;Arr* a=nullptr;};
struct Arr{vector<Value> v;};
struct RtErr{int line;const char* kind;};
vector<pair<int,Value>> vars; size_t base_=0; int depth=0; Value retVal;
string out;
enum {R_NORMAL,R_BREAK,R_CONT,R_RET};

[[noreturn]] void rt(int line,const char* k){throw RtErr{line,k};}
size_t lookup(int name,int line){
    for(size_t j=vars.size();j-->base_;) if(vars[j].first==name) return j;
    rt(line,"undefined variable");
}
Value indexVal(const Value& a,const Value& i,int line){
    if(!a.a||i.a) rt(line,"type error");
    if(i.i<0||i.i>=(ll)a.a->v.size()) rt(line,"index out of range");
    return a.a->v[i.i];
}
Value eval(Expr* e);
int execStmts(const vector<Stmt*>& ss);

__attribute__((noinline)) Value binop(int op,Value a,Value b,int line){
    if(op==T_EQ||op==T_NE){
        bool eq;
        if(!a.a&&!b.a) eq=a.i==b.i;
        else if(a.a&&b.a) eq=a.a==b.a;
        else rt(line,"type error");
        Value r; r.i = (op==T_EQ)?eq:!eq; return r;
    }
    if(a.a||b.a) rt(line,"type error");
    ll x=a.i,y=b.i,z=0;
    switch(op){
        case T_PLUS: if(__builtin_add_overflow(x,y,&z)) rt(line,"overflow"); break;
        case T_MINUS: if(__builtin_sub_overflow(x,y,&z)) rt(line,"overflow"); break;
        case T_STAR: if(__builtin_mul_overflow(x,y,&z)) rt(line,"overflow"); break;
        case T_SLASH: if(y==0) rt(line,"division by zero"); if(x==LLONG_MIN&&y==-1) rt(line,"overflow"); z=x/y; break;
        case T_PCT: if(y==0) rt(line,"division by zero"); if(y==-1) z=0; else z=x%y; break;
        case T_LT: z=x<y; break;
        case T_LE: z=x<=y; break;
        case T_GT: z=x>y; break;
        case T_GE: z=x>=y; break;
    }
    Value r; r.i=z; return r;
}

__attribute__((noinline)) Value callFunc(Expr* e){
    if(e->fidx<0) rt(e->line,"undefined function");
    Func& f=funcs[e->fidx];
    if(f.params.size()!=e->kids.size()) rt(e->line,"wrong argument count");
    vector<Value> args; args.reserve(e->kids.size());
    for(Expr* k:e->kids) args.push_back(eval(k));
    if(depth>=1000) rt(e->line,"stack overflow");
    depth++;
    size_t saved=base_, nb=vars.size();
    for(size_t i=0;i<args.size();i++) vars.push_back({f.params[i],args[i]});
    base_=nb;
    int r=execStmts(f.body->stmts);
    Value res; if(r==R_RET) res=retVal;
    vars.resize(nb);
    base_=saved; depth--;
    return res;
}
__attribute__((noinline)) Value arrLit(Expr* e){
    Arr* a=new Arr();
    for(Expr* k:e->kids){ Value v=eval(k); a->v.push_back(v); }
    Value r; r.a=a; return r;
}

Value eval(Expr* e){
    switch(e->k){
    case E_INT:{Value r; r.i=e->v; return r;}
    case E_VAR: return vars[lookup(e->name,e->line)].second;
    case E_INDEX:{ Value a=eval(e->kids[0]); Value i=eval(e->kids[1]); return indexVal(a,i,e->line);}
    case E_NEG:{ Value a=eval(e->kids[0]); if(a.a) rt(e->line,"type error"); if(a.i==LLONG_MIN) rt(e->line,"overflow"); a.i=-a.i; return a;}
    case E_NOT:{ Value a=eval(e->kids[0]); if(a.a) rt(e->line,"type error"); a.i=!a.i; return a;}
    case E_AND:{
        Value a=eval(e->kids[0]); if(a.a) rt(e->line,"type error");
        if(a.i==0) return Value();
        Value b=eval(e->kids[1]); if(b.a) rt(e->line,"type error");
        Value r; r.i=b.i!=0; return r;
    }
    case E_OR:{
        Value a=eval(e->kids[0]); if(a.a) rt(e->line,"type error");
        if(a.i!=0){Value r; r.i=1; return r;}
        Value b=eval(e->kids[1]); if(b.a) rt(e->line,"type error");
        Value r; r.i=b.i!=0; return r;
    }
    case E_BIN:{ Value a=eval(e->kids[0]); Value b=eval(e->kids[1]); return binop(e->op,a,b,e->line);}
    case E_CALL: return callFunc(e);
    case E_ARRNEW:{
        Value a=eval(e->kids[0]); if(a.a) rt(e->line,"type error"); if(a.i<0) rt(e->line,"negative size");
        Arr* ar=new Arr(); ar->v.assign(a.i,Value()); Value r; r.a=ar; return r;
    }
    case E_LEN:{
        Value a=eval(e->kids[0]); if(!a.a) rt(e->line,"type error");
        Value r; r.i=a.a->v.size(); return r;
    }
    case E_LIT: return arrLit(e);
    }
    return Value();
}

void printVal(const Value& v,vector<Arr*>& path){
    if(!v.a){ out+=to_string(v.i); return; }
    for(Arr* p:path) if(p==v.a){ out+="[...]"; return; }
    path.push_back(v.a);
    out+='[';
    for(size_t i=0;i<v.a->v.size();i++){
        if(i) out+=", ";
        printVal(v.a->v[i],path);
    }
    out+=']';
    path.pop_back();
}

int exec(Stmt* s);
int execBlock(Stmt* s){
    size_t mark=vars.size();
    int r=execStmts(s->stmts);
    vars.resize(mark);
    return r;
}
int execStmts(const vector<Stmt*>& ss){
    for(Stmt* s:ss){ int r=exec(s); if(r!=R_NORMAL) return r; }
    return R_NORMAL;
}
__attribute__((noinline)) void execAssign(Stmt* s){
    size_t j=lookup(s->name,s->line);
    if(s->idx.empty()){ Value v=eval(s->e); vars[j].second=v; return; }
    Value cur=vars[j].second;
    size_t k=s->idx.size();
    for(size_t t=0;t+1<k;t++){ Value i=eval(s->idx[t]); cur=indexVal(cur,i,s->idxLines[t]); }
    Value iv=eval(s->idx[k-1]);
    Value v=eval(s->e);
    int ln=s->idxLines[k-1];
    if(!cur.a||iv.a) rt(ln,"type error");
    if(iv.i<0||iv.i>=(ll)cur.a->v.size()) rt(ln,"index out of range");
    cur.a->v[iv.i]=v;
}
int exec(Stmt* s){
    switch(s->k){
    case S_LET:{ Value v=eval(s->e); vars.push_back({s->name,v}); return R_NORMAL; }
    case S_ASSIGN: execAssign(s); return R_NORMAL;
    case S_EXPR: eval(s->e); return R_NORMAL;
    case S_PRINT:{ Value v=eval(s->e); vector<Arr*> path; printVal(v,path); out+='\n'; return R_NORMAL; }
    case S_IF:{
        Value c=eval(s->e); if(c.a) rt(s->line,"type error");
        if(c.i) return execBlock(s->body);
        if(s->els) return exec(s->els);
        return R_NORMAL;
    }
    case S_WHILE:{
        while(true){
            Value c=eval(s->e); if(c.a) rt(s->line,"type error");
            if(c.i==0) break;
            int r=execBlock(s->body);
            if(r==R_BREAK) break;
            if(r==R_RET) return R_RET;
        }
        return R_NORMAL;
    }
    case S_BREAK: return R_BREAK;
    case S_CONT: return R_CONT;
    case S_RET:{ Value v; if(s->e) v=eval(s->e); retVal=v; return R_RET; }
    case S_BLOCK: return execBlock(s);
    }
    return R_NORMAL;
}

int main(){
    string src((istreambuf_iterator<char>(cin)),istreambuf_iterator<char>());
    Parser ps;
    ps.t=lexAll(src);
    if(ps.t.size()>=2) ps.lastLine=ps.t[ps.t.size()-2].line;
    try{ ps.program(); }
    catch(SynErr& e){ printf("SYNTAX ERROR line %d\n",e.line); return 0; }
    for(Expr* c:callNodes){ auto it=funcIdx.find(c->fname); c->fidx= it==funcIdx.end()?-1:it->second; }
    try{
        for(Stmt* s:topStmts) exec(s);
    } catch(RtErr& e){
        fwrite(out.data(),1,out.size(),stdout);
        printf("RUNTIME ERROR line %d: %s\n",e.line,e.kind);
        return 0;
    }
    fwrite(out.data(),1,out.size(),stdout);
    return 0;
}
```