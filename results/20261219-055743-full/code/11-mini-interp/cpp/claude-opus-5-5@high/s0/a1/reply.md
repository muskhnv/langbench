The program has three stages: a lexer, a recursive-descent parser that also applies the static rules, and a tree-walking evaluator.

**Lexer**
- Each token records its line number.
- An integer literal larger than 9223372036854775807, or any unknown character, becomes an `INVALID` token, and lexing stops there. The parser must fail at or before that token anyway.
- The end-of-input token takes the line of the last real token. That is the line reported when the program ends too early.

**Parser**
- The grammar is LL(1) apart from assignment, so the parser fails at the first token that cannot continue any valid program.
- For assignment, the statement is parsed as an expression first. If the next token is `=`, the expression must be a bare identifier followed only by indexes, with no parentheses or calls. Otherwise the error is at the `=`.
- Comparisons allow at most one operator per level, so a chained `<` or `==` fails at the second operator.
- Each static rule is checked when its token is consumed:
  - `break`/`continue` outside a loop;
  - `return` outside a function;
  - duplicate function names;
  - duplicate parameters;
  - a duplicate `let` in the same block, where parameters count as declared in the body block.
- Because these checks happen in token order, the first error found is the earliest one.

**Evaluator**
- Variables live in a stack of scopes. Each function call records the index of its first scope, so name lookup never reaches the caller's or the top-level variables.
- Arrays are shared heap objects, so assignment and argument passing never copy them.
- Integer overflow is detected with `__builtin_*_overflow`.
- Indexed assignment follows the specified order. It finds the variable, then evaluates and applies each index except the last, then evaluates the last index, then the right-hand side, and only then checks and stores.
- A function call checks, in order: undefined function, wrong argument count, evaluating the arguments, then stack depth (at most 1000 active calls).
- When printing an array, the arrays on the current path are tracked. An element that is already on the path prints as `[...]`.
- Output is buffered and written at the end, followed by the runtime error line if one occurred.

```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;

enum TK {TINT, TID, TKW, TOP, TINV, TEND};
struct Tok { TK k; string s; ll v; int line; };
vector<Tok> toks;
unordered_map<string,int> nameIds; vector<string> names;
int intern(const string&s){auto it=nameIds.find(s);if(it!=nameIds.end())return it->second;int id=names.size();names.push_back(s);nameIds[s]=id;return id;}

enum EK {E_INT,E_VAR,E_CALL,E_ARRNEW,E_LEN,E_ARRLIT,E_INDEX,E_NEG,E_NOT,E_AND,E_OR,E_BIN};
enum BOP {B_ADD,B_SUB,B_MUL,B_DIV,B_MOD,B_EQ,B_NE,B_LT,B_LE,B_GT,B_GE};
struct Expr{EK k;int line;ll v=0;int name=-1;int op=0;vector<Expr*> kids;bool paren=false;};
enum SK {S_LET,S_ASSIGN,S_EXPR,S_PRINT,S_IF,S_WHILE,S_BREAK,S_CONT,S_RET,S_BLOCK};
struct Stmt{SK k;int line=0;int name=-1;int nameLine=0;Expr*e=nullptr;vector<Expr*> idx;vector<int> idxLines;vector<Stmt*> body;Stmt*els=nullptr;};
struct Func{vector<int> params;vector<Stmt*> body;};
map<int,Func*> funcMap;

struct Parser{
  int p=0; vector<set<int>> decls; int loopDepth=0; bool inFunc=false; set<int> fnNames; vector<Stmt*> top;
  Tok& c(){return toks[p];}
  [[noreturn]] void err(){throw c().line;}
  bool op(const char*s){return c().k==TOP&&c().s==s;}
  bool kw(const char*s){return c().k==TKW&&c().s==s;}
  void eop(const char*s){if(!op(s))err();p++;}
  Expr* mk(EK k,int line){auto e=new Expr;e->k=k;e->line=line;return e;}
  void program(){decls.push_back({});while(c().k!=TEND){if(kw("fn"))funcdef();else top.push_back(statement());}}
  void funcdef(){
    p++; if(c().k!=TID)err(); int nm=intern(c().s); if(fnNames.count(nm))err(); fnNames.insert(nm); p++;
    eop("("); Func*f=new Func; set<int> ps;
    if(!op(")")){while(true){if(c().k!=TID)err();int id=intern(c().s);if(ps.count(id))err();ps.insert(id);f->params.push_back(id);p++;if(op(",")){p++;continue;}break;}}
    eop(")"); inFunc=true; loopDepth=0; f->body=block(ps); inFunc=false; funcMap[nm]=f;
  }
  vector<Stmt*> block(set<int> pre){
    eop("{"); decls.push_back(pre); vector<Stmt*> v;
    while(!op("}")) v.push_back(statement());
    p++; decls.pop_back(); return v;
  }
  bool validTarget(Expr*e){ if(e->paren)return false; if(e->k==E_VAR)return true; if(e->k==E_INDEX)return validTarget(e->kids[0]); return false;}
  Stmt* statement(){
    Stmt*s=new Stmt; s->line=c().line;
    if(kw("let")){p++; if(c().k!=TID)err(); int id=intern(c().s); if(decls.back().count(id))err(); decls.back().insert(id); s->k=S_LET; s->name=id; p++; eop("="); s->e=expr(); eop(";"); return s;}
    if(kw("print")){p++; s->k=S_PRINT; s->e=expr(); eop(";"); return s;}
    if(kw("if")) return ifstmt();
    if(kw("while")){p++; s->k=S_WHILE; eop("("); s->e=expr(); eop(")"); loopDepth++; s->body=block({}); loopDepth--; return s;}
    if(kw("break")||kw("continue")){ if(loopDepth==0)err(); s->k=kw("break")?S_BREAK:S_CONT; p++; eop(";"); return s;}
    if(kw("return")){ if(!inFunc)err(); p++; s->k=S_RET; if(!op(";")) s->e=expr(); eop(";"); return s;}
    if(op("{")){ s->k=S_BLOCK; s->body=block({}); return s;}
    Expr*e=expr();
    if(op("=")){
      if(!validTarget(e))err(); p++; s->k=S_ASSIGN; s->e=expr(); eop(";");
      Expr*cur=e; while(cur->k==E_INDEX){s->idx.push_back(cur->kids[1]); s->idxLines.push_back(cur->line); cur=cur->kids[0];}
      reverse(s->idx.begin(),s->idx.end()); reverse(s->idxLines.begin(),s->idxLines.end());
      s->name=cur->name; s->nameLine=cur->line; return s;
    }
    eop(";"); s->k=S_EXPR; s->e=e; return s;
  }
  Stmt* ifstmt(){
    Stmt*s=new Stmt; s->k=S_IF; s->line=c().line; p++; eop("("); s->e=expr(); eop(")"); s->body=block({});
    if(kw("else")){p++; if(op("{")){Stmt*b=new Stmt; b->k=S_BLOCK; b->line=c().line; b->body=block({}); s->els=b;} else if(kw("if")) s->els=ifstmt(); else err();}
    return s;
  }
  Expr* bin(EK k,int line,Expr*l,Expr*r,int o=0){Expr*n=mk(k,line);n->kids={l,r};n->op=o;return n;}
  Expr* expr(){Expr*l=andE();while(op("||")){int ln=c().line;p++;Expr*r=andE();l=bin(E_OR,ln,l,r);}return l;}
  Expr* andE(){Expr*l=equality();while(op("&&")){int ln=c().line;p++;Expr*r=equality();l=bin(E_AND,ln,l,r);}return l;}
  Expr* equality(){Expr*l=relation();if(op("==")||op("!=")){int o=op("==")?B_EQ:B_NE;int ln=c().line;p++;Expr*r=relation();l=bin(E_BIN,ln,l,r,o);}return l;}
  Expr* relation(){Expr*l=sum();if(op("<")||op("<=")||op(">")||op(">=")){int o=op("<")?B_LT:op("<=")?B_LE:op(">")?B_GT:B_GE;int ln=c().line;p++;Expr*r=sum();l=bin(E_BIN,ln,l,r,o);}return l;}
  Expr* sum(){Expr*l=product();while(op("+")||op("-")){int o=op("+")?B_ADD:B_SUB;int ln=c().line;p++;Expr*r=product();l=bin(E_BIN,ln,l,r,o);}return l;}
  Expr* product(){Expr*l=unary();while(op("*")||op("/")||op("%")){int o=op("*")?B_MUL:op("/")?B_DIV:B_MOD;int ln=c().line;p++;Expr*r=unary();l=bin(E_BIN,ln,l,r,o);}return l;}
  Expr* unary(){if(op("-")||op("!")){EK k=op("-")?E_NEG:E_NOT;int ln=c().line;p++;Expr*u=unary();Expr*n=mk(k,ln);n->kids={u};return n;}return postfix();}
  Expr* postfix(){Expr*e=primary();while(op("[")){int ln=c().line;p++;Expr*i=expr();eop("]");e=bin(E_INDEX,ln,e,i);}return e;}
  void args(Expr*n){n->kids.push_back(expr());while(op(",")){p++;n->kids.push_back(expr());}}
  Expr* primary(){
    Tok&t=c();
    if(t.k==TINT){Expr*e=mk(E_INT,t.line);e->v=t.v;p++;return e;}
    if(t.k==TID){int id=intern(t.s);int ln=t.line;p++;
      if(op("(")){p++;Expr*e=mk(E_CALL,ln);e->name=id;if(!op(")"))args(e);eop(")");return e;}
      Expr*e=mk(E_VAR,ln);e->name=id;return e;}
    if(kw("array")||kw("len")){EK k=kw("array")?E_ARRNEW:E_LEN;int ln=t.line;p++;eop("(");Expr*x=expr();eop(")");Expr*e=mk(k,ln);e->kids={x};return e;}
    if(op("(")){p++;Expr*e=expr();eop(")");e->paren=true;return e;}
    if(op("[")){int ln=t.line;p++;Expr*e=mk(E_ARRLIT,ln);if(!op("]"))args(e);eop("]");return e;}
    err();
  }
};

struct Arr; struct Val{ll i;Arr*a;};
struct Arr{vector<Val> v;};
struct RtErr{int line;const char*kind;};
vector<Func*> funcs;
vector<vector<pair<int,Val>>> scopes; int nScopes=0; int frameBase=0; int depth=0; Val retVal{0,nullptr};
string out;
enum Flow{NORM,BRK,CONT,RET};
void pushScope(){if(nScopes==(int)scopes.size())scopes.emplace_back();else scopes[nScopes].clear();nScopes++;}
void popScope(){nScopes--;}
bool lookup(int name,int&si,int&ii){
  for(int s=nScopes-1;s>=frameBase;--s){auto&sc=scopes[s];for(int j=(int)sc.size()-1;j>=0;--j)if(sc[j].first==name){si=s;ii=j;return true;}}
  return false;
}
Flow exec(Stmt*s);
Val eval(Expr*e);
Val callF(Expr*e){
  Func*f=(e->name<(int)funcs.size())?funcs[e->name]:nullptr;
  if(!f)throw RtErr{e->line,"undefined function"};
  if(f->params.size()!=e->kids.size())throw RtErr{e->line,"wrong argument count"};
  vector<Val> a; a.reserve(e->kids.size());
  for(Expr*k:e->kids)a.push_back(eval(k));
  if(depth>=1000)throw RtErr{e->line,"stack overflow"};
  depth++; int sfb=frameBase; frameBase=nScopes; pushScope();
  for(size_t i=0;i<a.size();i++)scopes[nScopes-1].push_back({f->params[i],a[i]});
  Val r{0,nullptr};
  for(Stmt*s:f->body){Flow fl=exec(s);if(fl==RET){r=retVal;break;}}
  popScope(); frameBase=sfb; depth--; return r;
}
Val eval(Expr*e){
  switch(e->k){
  case E_INT: return {e->v,nullptr};
  case E_VAR:{int si,ii;if(!lookup(e->name,si,ii))throw RtErr{e->line,"undefined variable"};return scopes[si][ii].second;}
  case E_CALL: return callF(e);
  case E_ARRNEW:{Val v=eval(e->kids[0]);if(v.a)throw RtErr{e->line,"type error"};if(v.i<0)throw RtErr{e->line,"negative size"};Arr*a=new Arr;a->v.assign(v.i,Val{0,nullptr});return {0,a};}
  case E_LEN:{Val v=eval(e->kids[0]);if(!v.a)throw RtErr{e->line,"type error"};return {(ll)v.a->v.size(),nullptr};}
  case E_ARRLIT:{Arr*a=new Arr;for(Expr*k:e->kids)a->v.push_back(eval(k));return {0,a};}
  case E_INDEX:{Val a=eval(e->kids[0]);Val i=eval(e->kids[1]);if(!a.a||i.a)throw RtErr{e->line,"type error"};if(i.i<0||i.i>=(ll)a.a->v.size())throw RtErr{e->line,"index out of range"};return a.a->v[i.i];}
  case E_NEG:{Val v=eval(e->kids[0]);if(v.a)throw RtErr{e->line,"type error"};if(v.i==LLONG_MIN)throw RtErr{e->line,"overflow"};return {-v.i,nullptr};}
  case E_NOT:{Val v=eval(e->kids[0]);if(v.a)throw RtErr{e->line,"type error"};return {v.i==0?1:0,nullptr};}
  case E_AND:{Val a=eval(e->kids[0]);if(a.a)throw RtErr{e->line,"type error"};if(a.i==0)return {0,nullptr};Val b=eval(e->kids[1]);if(b.a)throw RtErr{e->line,"type error"};return {b.i!=0?1:0,nullptr};}
  case E_OR:{Val a=eval(e->kids[0]);if(a.a)throw RtErr{e->line,"type error"};if(a.i!=0)return {1,nullptr};Val b=eval(e->kids[1]);if(b.a)throw RtErr{e->line,"type error"};return {b.i!=0?1:0,nullptr};}
  case E_BIN:{
    Val a=eval(e->kids[0]);Val b=eval(e->kids[1]);int o=e->op;
    if(o==B_EQ||o==B_NE){bool eq;if(!a.a&&!b.a)eq=a.i==b.i;else if(a.a&&b.a)eq=a.a==b.a;else throw RtErr{e->line,"type error"};return {((o==B_EQ)==eq)?1:0,nullptr};}
    if(a.a||b.a)throw RtErr{e->line,"type error"};
    ll x=a.i,y=b.i,r=0;
    switch(o){
      case B_ADD: if(__builtin_add_overflow(x,y,&r))throw RtErr{e->line,"overflow"};break;
      case B_SUB: if(__builtin_sub_overflow(x,y,&r))throw RtErr{e->line,"overflow"};break;
      case B_MUL: if(__builtin_mul_overflow(x,y,&r))throw RtErr{e->line,"overflow"};break;
      case B_DIV: if(y==0)throw RtErr{e->line,"division by zero"};if(x==LLONG_MIN&&y==-1)throw RtErr{e->line,"overflow"};r=x/y;break;
      case B_MOD: if(y==0)throw RtErr{e->line,"division by zero"};if(y==-1)r=0;else r=x%y;break;
      case B_LT: r=x<y;break; case B_LE: r=x<=y;break; case B_GT: r=x>y;break; case B_GE: r=x>=y;break;
    }
    return {r,nullptr};
  }
  }
  return {0,nullptr};
}
void pr(const Val&v,vector<Arr*>&path){
  if(!v.a){out+=to_string(v.i);return;}
  path.push_back(v.a);out+='[';
  for(size_t k=0;k<v.a->v.size();k++){
    if(k)out+=", ";
    const Val&el=v.a->v[k];
    if(el.a&&find(path.begin(),path.end(),el.a)!=path.end())out+="[...]";
    else pr(el,path);
  }
  out+=']';path.pop_back();
}
Flow execBlock(vector<Stmt*>&b){
  pushScope();
  for(Stmt*s:b){Flow f=exec(s);if(f!=NORM){popScope();return f;}}
  popScope();return NORM;
}
Flow exec(Stmt*s){
  switch(s->k){
  case S_LET:{Val v=eval(s->e);scopes[nScopes-1].push_back({s->name,v});return NORM;}
  case S_ASSIGN:{
    int si,ii;if(!lookup(s->name,si,ii))throw RtErr{s->nameLine,"undefined variable"};
    if(s->idx.empty()){Val v=eval(s->e);scopes[si][ii].second=v;return NORM;}
    Val cur=scopes[si][ii].second;size_t k=s->idx.size();
    for(size_t j=0;j+1<k;j++){
      Val iv=eval(s->idx[j]);int ln=s->idxLines[j];
      if(!cur.a||iv.a)throw RtErr{ln,"type error"};
      if(iv.i<0||iv.i>=(ll)cur.a->v.size())throw RtErr{ln,"index out of range"};
      cur=cur.a->v[iv.i];
    }
    Val ik=eval(s->idx[k-1]);Val v=eval(s->e);int ln=s->idxLines[k-1];
    if(!cur.a||ik.a)throw RtErr{ln,"type error"};
    if(ik.i<0||ik.i>=(ll)cur.a->v.size())throw RtErr{ln,"index out of range"};
    cur.a->v[ik.i]=v;return NORM;
  }
  case S_EXPR: eval(s->e);return NORM;
  case S_PRINT:{Val v=eval(s->e);vector<Arr*> path;pr(v,path);out+='\n';return NORM;}
  case S_IF:{Val c=eval(s->e);if(c.a)throw RtErr{s->line,"type error"};
    if(c.i!=0)return execBlock(s->body);else if(s->els)return exec(s->els);return NORM;}
  case S_WHILE:{
    while(true){Val c=eval(s->e);if(c.a)throw RtErr{s->line,"type error"};if(c.i==0)break;
      Flow f=execBlock(s->body);if(f==BRK)break;if(f==RET)return RET;}
    return NORM;}
  case S_BREAK: return BRK;
  case S_CONT: return CONT;
  case S_RET: retVal=s->e?eval(s->e):Val{0,nullptr};return RET;
  case S_BLOCK: return execBlock(s->body);
  }
  return NORM;
}

int main(){
  string src((istreambuf_iterator<char>(cin)),istreambuf_iterator<char>());
  static const set<string> kws={"fn","let","if","else","while","break","continue","return","print","array","len"};
  size_t i=0,n=src.size();int line=1;
  while(i<n){
    char ch=src[i];
    if(ch=='\n'){line++;i++;continue;}
    if(ch==' '||ch=='\t'||ch=='\r'){i++;continue;}
    if(ch=='#'){while(i<n&&src[i]!='\n')i++;continue;}
    if(isdigit((unsigned char)ch)){
      size_t j=i;__int128 v=0;bool big=false;
      while(j<n&&isdigit((unsigned char)src[j])){if(!big){v=v*10+(src[j]-'0');if(v>(__int128)LLONG_MAX)big=true;}j++;}
      if(big){toks.push_back({TINV,"",0,line});break;}
      toks.push_back({TINT,"",(ll)v,line});i=j;continue;
    }
    if(isalpha((unsigned char)ch)||ch=='_'){
      size_t j=i;while(j<n&&(isalnum((unsigned char)src[j])||src[j]=='_'))j++;
      string w=src.substr(i,j-i);toks.push_back({kws.count(w)?TKW:TID,w,0,line});i=j;continue;
    }
    if(i+1<n){string two=src.substr(i,2);
      if(two=="=="||two=="!="||two=="<="||two==">="||two=="&&"||two=="||"){toks.push_back({TOP,two,0,line});i+=2;continue;}}
    if(strchr("+-*/%<>!=()[]{},;",ch)){toks.push_back({TOP,string(1,ch),0,line});i++;continue;}
    toks.push_back({TINV,"",0,line});break;
  }
  int endLine=toks.empty()?1:toks.back().line;
  toks.push_back({TEND,"",0,endLine});
  Parser P;
  try{P.program();}catch(int ln){printf("SYNTAX ERROR line %d\n",ln);return 0;}
  funcs.assign(names.size(),nullptr);
  for(auto&kv:funcMap)funcs[kv.first]=kv.second;
  try{
    pushScope();frameBase=0;
    for(Stmt*s:P.top)exec(s);
  }catch(RtErr&e){
    out+="RUNTIME ERROR line "+to_string(e.line)+": "+e.kind+"\n";
  }
  fwrite(out.data(),1,out.size(),stdout);
  return 0;
}
```