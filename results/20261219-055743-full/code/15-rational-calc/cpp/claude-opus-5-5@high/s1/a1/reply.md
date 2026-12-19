The calculator has three parts: an arbitrary-precision integer type, exact rational arithmetic built on it, and a parser that checks the whole line before anything is evaluated.

**Integers.** Magnitudes are stored as little-endian vectors of 32-bit limbs.
- Multiplication is schoolbook.
- Division uses Knuth's Algorithm D.
- The GCD uses Lehmer's algorithm. It works on the leading 62 bits with 128-bit cofactors, so each pass over the full numbers removes roughly 30 bits. The total cost is about quadratic in the number of digits, which meets the stated time requirement.

**Rationals.** A value is a sign plus a numerator and denominator, reduced by their GCD after every operation.
- Powers use square-and-multiply on the numerator and denominator separately. Their powers stay coprime, so no extra reduction is needed.
- `round` and the `: K` form both use `floor((2|n| + d) / (2d))` and then reapply the sign. This rounds exact halves away from zero.

**Parsing and evaluation.**
- The line is tokenized first; any invalid character, including a stray `.`, is a syntax error.
- A recursive-descent parser follows the grammar exactly and builds a tree. The line must be fully consumed, and `: PLACES` must be a NUMBER without a `.` and at most 100.
- Evaluation then walks the tree left to right. The first runtime error stops the line, and a failed assignment leaves the variable unchanged.

```cpp
#include <bits/stdc++.h>
using namespace std;
typedef vector<uint32_t> Big;
typedef unsigned long long u64;
typedef long long i64;
typedef __int128 i128;

static void trim(Big&a){while(!a.empty()&&a.back()==0)a.pop_back();}
static int cmp(const Big&a,const Big&b){
    if(a.size()!=b.size()) return a.size()<b.size()?-1:1;
    for(size_t i=a.size();i-->0;) if(a[i]!=b[i]) return a[i]<b[i]?-1:1;
    return 0;
}
static Big add(const Big&a,const Big&b){
    const Big&x=a.size()>=b.size()?a:b; const Big&y=a.size()>=b.size()?b:a;
    Big r(x.size()+1); u64 c=0;
    for(size_t i=0;i<x.size();i++){c+=(u64)x[i]+(i<y.size()?y[i]:0);r[i]=(uint32_t)c;c>>=32;}
    r[x.size()]=(uint32_t)c; trim(r); return r;
}
static Big sub(const Big&a,const Big&b){ // a>=b
    Big r(a.size()); i64 br=0;
    for(size_t i=0;i<a.size();i++){
        i64 t=(i64)a[i]-br-(i<b.size()?(i64)b[i]:0);
        if(t<0){t+=(1LL<<32);br=1;}else br=0;
        r[i]=(uint32_t)t;
    }
    trim(r); return r;
}
static Big mul(const Big&a,const Big&b){
    if(a.empty()||b.empty()) return {};
    Big r(a.size()+b.size(),0);
    for(size_t i=0;i<a.size();i++){
        u64 c=0; u64 ai=a[i];
        for(size_t j=0;j<b.size();j++){
            u64 t=ai*b[j]+r[i+j]+c; r[i+j]=(uint32_t)t; c=t>>32;
        }
        r[i+b.size()]=(uint32_t)c;
    }
    trim(r); return r;
}
static Big divSmall(const Big&a,uint32_t m,u64&rem){
    Big q(a.size()); rem=0;
    for(size_t i=a.size();i-->0;){
        u64 cur=(rem<<32)|a[i]; q[i]=(uint32_t)(cur/m); rem=cur%m;
    }
    trim(q); return q;
}
static void divmod(const Big&u,const Big&v,Big&q,Big&r){
    if(cmp(u,v)<0){q={};r=u;return;}
    if(v.size()==1){u64 rem;q=divSmall(u,v[0],rem);r.clear();if(rem)r.push_back((uint32_t)rem);return;}
    const u64 B=1ULL<<32;
    int s=__builtin_clz(v.back());
    size_t n=v.size(), m=u.size()-n;
    vector<uint32_t> vn(n), un(u.size()+1);
    for(size_t i=n-1;i>0;i--) vn[i]=(v[i]<<s)|(s?(uint32_t)((u64)v[i-1]>>(32-s)):0);
    vn[0]=v[0]<<s;
    un[u.size()]=s?(uint32_t)((u64)u.back()>>(32-s)):0;
    for(size_t i=u.size()-1;i>0;i--) un[i]=(u[i]<<s)|(s?(uint32_t)((u64)u[i-1]>>(32-s)):0);
    un[0]=u[0]<<s;
    q.assign(m+1,0);
    for(i64 j=(i64)m;j>=0;j--){
        u64 num=((u64)un[j+n]<<32)|un[j+n-1];
        u64 qhat=num/vn[n-1], rhat=num%vn[n-1];
        while(qhat>=B || qhat*vn[n-2] > ((rhat<<32)|un[j+n-2])){
            qhat--; rhat+=vn[n-1]; if(rhat>=B) break;
        }
        i64 br=0; u64 carry=0;
        for(size_t i=0;i<n;i++){
            u64 p=qhat*vn[i]+carry; carry=p>>32;
            i64 t=(i64)un[i+j]-br-(i64)(p&0xffffffffULL);
            if(t<0){t+=(1LL<<32);br=1;}else br=0;
            un[i+j]=(uint32_t)t;
        }
        i64 t=(i64)un[j+n]-br-(i64)carry;
        un[j+n]=(uint32_t)t;
        if(t<0){
            qhat--; u64 c=0;
            for(size_t i=0;i<n;i++){u64 s2=(u64)un[i+j]+vn[i]+c;un[i+j]=(uint32_t)s2;c=s2>>32;}
            un[j+n]+=(uint32_t)c;
        }
        q[j]=(uint32_t)qhat;
    }
    trim(q);
    r.assign(n,0);
    for(size_t i=0;i<n;i++) r[i]=(un[i]>>s)|(s?(uint32_t)((u64)un[i+1]<<(32-s)):0);
    trim(r);
}
static Big bmod(const Big&a,const Big&b){Big q,r;divmod(a,b,q,r);return r;}
static Big bdiv(const Big&a,const Big&b){Big q,r;divmod(a,b,q,r);return q;}
static int bitlen(const Big&a){ if(a.empty())return 0; return (int)(a.size()-1)*32+32-__builtin_clz(a.back());}
static u64 getBits(const Big&a,int sh){
    size_t idx=sh/32; int off=sh%32; unsigned __int128 w=0;
    for(int k=0;k<3;k++) if(idx+k<a.size()) w|=(unsigned __int128)a[idx+k]<<(32*k);
    return (u64)(w>>off);
}
static Big lin(const Big&a,const Big&b,i128 A,i128 Bc){
    size_t n=max(a.size(),b.size()); Big r(n); i128 carry=0;
    for(size_t i=0;i<n;i++){
        carry+=A*(i128)(i<a.size()?a[i]:0)+Bc*(i128)(i<b.size()?b[i]:0);
        r[i]=(uint32_t)(u64)(carry&(i128)0xffffffffULL);
        carry>>=32;
    }
    while(carry>0){r.push_back((uint32_t)(u64)(carry&(i128)0xffffffffULL));carry>>=32;}
    trim(r); return r;
}
static u64 toU64(const Big&a){u64 v=0;for(size_t i=a.size();i-->0;)v=(v<<32)|a[i];return v;}
static Big fromU64(u64 v){Big r;while(v){r.push_back((uint32_t)v);v>>=32;}return r;}
static Big gcd(Big a,Big b){
    if(cmp(a,b)<0) swap(a,b);
    while(b.size()>2){
        int n=bitlen(a); int sh=n-62;
        i128 x=getBits(a,sh), y=getBits(b,sh);
        i128 A=1,Bc=0,C=0,D=1;
        while(true){
            if(y+C<=0||y+D<=0) break;
            i128 q1=(x+A)/(y+C), q2=(x+Bc)/(y+D);
            if(q1!=q2) break;
            i128 T=A-q1*C;A=C;C=T;
            T=Bc-q1*D;Bc=D;D=T;
            T=x-q1*y;x=y;y=T;
        }
        if(Bc==0){Big r=bmod(a,b);a=std::move(b);b=std::move(r);}
        else{Big na=lin(a,b,A,Bc);Big nb=lin(a,b,C,D);a=std::move(na);b=std::move(nb);}
    }
    if(b.empty()) return a;
    Big r=bmod(a,b);
    u64 x=toU64(b), y=toU64(r);
    while(y){u64 t=x%y;x=y;y=t;}
    return fromU64(x);
}
static bool isOne(const Big&a){return a.size()==1&&a[0]==1;}
static string toDec(const Big&a){
    if(a.empty()) return "0";
    vector<uint32_t> parts; Big c=a;
    while(!c.empty()){u64 rem;c=divSmall(c,1000000000u,rem);parts.push_back((uint32_t)rem);}
    string s=to_string(parts.back());
    char buf[16];
    for(size_t i=parts.size()-1;i-->0;){snprintf(buf,sizeof buf,"%09u",parts[i]);s+=buf;}
    return s;
}
static Big bpow(Big b,unsigned e){Big r{1};while(e){if(e&1)r=mul(r,b);e>>=1;if(e)b=mul(b,b);}return r;}

struct Rat{bool neg=false;Big n;Big d{1};};
static void reduce(Rat&r){
    trim(r.n);trim(r.d);
    if(r.n.empty()){r.neg=false;r.d={1};return;}
    Big g=gcd(r.n,r.d);
    if(!isOne(g)){r.n=bdiv(r.n,g);r.d=bdiv(r.d,g);}
}
struct EvalErr{string m;};
static Rat radd(const Rat&x,const Rat&y){
    Big p=mul(x.n,y.d),q=mul(y.n,x.d);
    Rat r;
    if(x.neg==y.neg){r.n=add(p,q);r.neg=x.neg;}
    else if(cmp(p,q)>=0){r.n=sub(p,q);r.neg=x.neg;}
    else{r.n=sub(q,p);r.neg=y.neg;}
    r.d=mul(x.d,y.d); reduce(r); return r;
}
static Rat rneg(Rat x){if(!x.n.empty())x.neg=!x.neg;return x;}
static Rat rmul(const Rat&x,const Rat&y){
    Rat r; r.neg=x.neg^y.neg; r.n=mul(x.n,y.n); r.d=mul(x.d,y.d); reduce(r); return r;
}
static Rat rdiv(const Rat&x,const Rat&y){
    if(y.n.empty()) throw EvalErr{"division by zero"};
    Rat r; r.neg=x.neg^y.neg; r.n=mul(x.n,y.d); r.d=mul(x.d,y.n); reduce(r); return r;
}
static Rat rpow(const Rat&x,const Rat&y){
    if(!isOne(y.d)) throw EvalErr{"non-integer exponent"};
    if(y.n.size()>1||(y.n.size()==1&&y.n[0]>1000)) throw EvalErr{"exponent too large"};
    unsigned e=y.n.empty()?0:y.n[0];
    if(e==0){Rat r;r.n={1};return r;}
    if(y.neg&&x.n.empty()) throw EvalErr{"division by zero"};
    Rat r; r.n=bpow(x.n,e); r.d=bpow(x.d,e); r.neg=x.neg&&(e&1);
    if(y.neg) swap(r.n,r.d);
    if(r.n.empty()){r.neg=false;r.d={1};}
    return r;
}
static Rat mkInt(bool neg,Big n){Rat r;r.neg=neg;trim(n);r.n=n;r.d={1};if(r.n.empty())r.neg=false;return r;}
static Rat rfloor(const Rat&x){
    if(isOne(x.d)) return x;
    Big q,r;divmod(x.n,x.d,q,r);
    if(!x.neg) return mkInt(false,q);
    return mkInt(true,add(q,Big{1}));
}
static Rat rceil(const Rat&x){
    if(isOne(x.d)) return x;
    Big q,r;divmod(x.n,x.d,q,r);
    if(!x.neg) return mkInt(false,add(q,Big{1}));
    return mkInt(true,q);
}
static Rat rround(const Rat&x){
    if(isOne(x.d)) return x;
    Big num2=add(add(x.n,x.n),x.d), den2=add(x.d,x.d);
    return mkInt(x.neg,bdiv(num2,den2));
}
static string rstr(const Rat&x){
    string s; if(x.neg&&!x.n.empty()) s="-";
    s+=toDec(x.n);
    if(!isOne(x.d)){s+="/";s+=toDec(x.d);}
    return s;
}

// Tokens
struct Tok{int type;string text;bool dot;char op;}; // type 0 num,1 name,2 op
static const char* FUNCS[]={"floor","ceil","round","abs","num","den"};
static int funcId(const string&s){for(int i=0;i<6;i++)if(s==FUNCS[i])return i;return -1;}

struct Node{int kind;Rat val;string name;char op;int func;int l,r;};
static vector<Node> nodes;
static vector<Tok> toks; static size_t pos;
struct SynErr{};
static bool isOp(char c){return pos<toks.size()&&toks[pos].type==2&&toks[pos].op==c;}
static int newNode(Node n){nodes.push_back(n);return (int)nodes.size()-1;}
static int parseExpr();
static int parseFactor();
static int parseAtom(){
    if(pos>=toks.size()) throw SynErr{};
    Tok&t=toks[pos];
    if(t.type==0){
        pos++;
        string ip,fp; size_t d=t.text.find('.');
        if(d==string::npos) ip=t.text; else {ip=t.text.substr(0,d);fp=t.text.substr(d+1);}
        Big n; string all=ip+fp;
        for(char c:all){
            // n = n*10 + c
            Big r(n.size()+1); u64 carry=c-'0';
            for(size_t i=0;i<n.size();i++){u64 v=(u64)n[i]*10+carry;r[i]=(uint32_t)v;carry=v>>32;}
            r[n.size()]=(uint32_t)carry; trim(r); n=r;
        }
        Rat v; v.n=n; v.d=bpow(Big{10},(unsigned)fp.size()); reduce(v);
        Node nd{}; nd.kind=0; nd.val=v; return newNode(nd);
    }
    if(t.type==1){
        int f=funcId(t.text);
        if(f<0){pos++;Node nd{};nd.kind=1;nd.name=t.text;return newNode(nd);}
        pos++;
        if(!isOp('(')) throw SynErr{};
        pos++;
        int e=parseExpr();
        if(!isOp(')')) throw SynErr{};
        pos++;
        Node nd{};nd.kind=4;nd.func=f;nd.l=e;return newNode(nd);
    }
    if(isOp('(')){
        pos++; int e=parseExpr();
        if(!isOp(')')) throw SynErr{};
        pos++; return e;
    }
    throw SynErr{};
}
static int parsePower(){
    int a=parseAtom();
    if(isOp('^')){pos++;int e=parseFactor();Node nd{};nd.kind=3;nd.op='^';nd.l=a;nd.r=e;return newNode(nd);}
    return a;
}
static int parseFactor(){
    if(isOp('-')){pos++;int f=parseFactor();Node nd{};nd.kind=2;nd.l=f;return newNode(nd);}
    return parsePower();
}
static int parseTerm(){
    int a=parseFactor();
    while(isOp('*')||isOp('/')){char o=toks[pos].op;pos++;int b=parseFactor();Node nd{};nd.kind=3;nd.op=o;nd.l=a;nd.r=b;a=newNode(nd);}
    return a;
}
static int parseExpr(){
    int a=parseTerm();
    while(isOp('+')||isOp('-')){char o=toks[pos].op;pos++;int b=parseTerm();Node nd{};nd.kind=3;nd.op=o;nd.l=a;nd.r=b;a=newNode(nd);}
    return a;
}
static unordered_map<string,Rat> vars;
static Rat eval(int id){
    const Node&nd=nodes[id];
    switch(nd.kind){
        case 0: return nd.val;
        case 1:{auto it=vars.find(nd.name);if(it==vars.end())throw EvalErr{"undefined variable "+nd.name};return it->second;}
        case 2: return rneg(eval(nd.l));
        case 3:{
            Rat a=eval(nd.l); Rat b=eval(nd.r);
            switch(nd.op){
                case '+': return radd(a,b);
                case '-': return radd(a,rneg(b));
                case '*': return rmul(a,b);
                case '/': return rdiv(a,b);
                default: return rpow(a,b);
            }
        }
        default:{
            Rat a=eval(nd.l);
            switch(nd.func){
                case 0: return rfloor(a);
                case 1: return rceil(a);
                case 2: return rround(a);
                case 3: a.neg=false; return a;
                case 4: return mkInt(a.neg,a.n);
                default: return mkInt(false,a.d);
            }
        }
    }
}
static bool tokenize(const string&s){
    toks.clear(); size_t i=0;
    while(i<s.size()){
        char c=s[i];
        if(c==' '||c=='\t'){i++;continue;}
        if(isdigit((unsigned char)c)){
            size_t j=i; while(j<s.size()&&isdigit((unsigned char)s[j]))j++;
            bool dot=false;
            if(j+1<s.size()&&s[j]=='.'&&isdigit((unsigned char)s[j+1])){dot=true;j++;while(j<s.size()&&isdigit((unsigned char)s[j]))j++;}
            toks.push_back({0,s.substr(i,j-i),dot,0}); i=j; continue;
        }
        if(isalpha((unsigned char)c)||c=='_'){
            size_t j=i; while(j<s.size()&&(isalnum((unsigned char)s[j])||s[j]=='_'))j++;
            toks.push_back({1,s.substr(i,j-i),false,0}); i=j; continue;
        }
        if(strchr("+-*/^()=:",c)&&c!=0){toks.push_back({2,"",false,c});i++;continue;}
        return false;
    }
    return true;
}
int main(){
    ios::sync_with_stdio(false);
    string line; string out;
    while(getline(cin,line)){
        if(!line.empty()&&line.back()=='\r') line.pop_back();
        bool blank=true; for(char c:line) if(c!=' '&&c!='\t'){blank=false;break;}
        if(blank) continue;
        nodes.clear();
        if(!tokenize(line)){out+="ERROR syntax\n";continue;}
        int root=-1; string assignVar; int places=-1;
        try{
            pos=0;
            if(toks.size()>=2&&toks[0].type==1&&funcId(toks[0].text)<0&&toks[1].type==2&&toks[1].op=='='){
                assignVar=toks[0].text; pos=2;
                root=parseExpr();
                if(pos!=toks.size()) throw SynErr{};
            } else {
                root=parseExpr();
                if(pos<toks.size()){
                    if(!isOp(':')) throw SynErr{};
                    pos++;
                    if(pos>=toks.size()||toks[pos].type!=0||toks[pos].dot) throw SynErr{};
                    string t=toks[pos].text; size_t k=0; while(k+1<t.size()&&t[k]=='0')k++; t=t.substr(k);
                    if(t.size()>3) throw SynErr{};
                    int v=stoi(t); if(v>100) throw SynErr{};
                    places=v; pos++;
                    if(pos!=toks.size()) throw SynErr{};
                }
            }
        }catch(SynErr&){out+="ERROR syntax\n";continue;}
        try{
            Rat v=eval(root);
            if(!assignVar.empty()){vars[assignVar]=v;out+=rstr(v)+"\n";}
            else if(places<0){out+=rstr(v)+"\n";}
            else{
                Big p10=bpow(Big{10},(unsigned)places);
                Rat w; w.neg=v.neg; w.n=mul(v.n,p10); w.d=v.d; reduce(w);
                Rat r=rround(w);
                string s=toDec(r.n);
                if(places>0){
                    if((int)s.size()<=places) s=string(places+1-s.size(),'0')+s;
                    s.insert(s.size()-places,".");
                }
                if(r.neg&&!r.n.empty()) s="-"+s;
                out+=s+"\n";
            }
        }catch(EvalErr&e){out+="ERROR "+e.m+"\n";}
    }
    fputs(out.c_str(),stdout);
    return 0;
}
```