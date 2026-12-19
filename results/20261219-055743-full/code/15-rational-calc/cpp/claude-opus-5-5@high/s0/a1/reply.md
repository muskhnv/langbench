The program stores each value as an exact fraction of arbitrary-precision integers kept in lowest terms. It checks each line against the grammar first, then evaluates the expression.

**Number representation**
- Magnitudes are little-endian vectors of 32-bit limbs.
- Multiplication is schoolbook.
- Division uses Knuth's Algorithm D. Divisors of one limb take a fast single-limb path.
- Decimal output repeatedly divides by 10^9.

**GCD (the performance-critical part)**
- It first does one Euclidean step (`a mod b`), so operands of very different sizes are handled cheaply.
- It then runs binary GCD on 64-bit limbs. Each subtraction and shift is linear in the length, so the whole GCD is about quadratic in the number of digits.
- Addition uses Knuth's trick:
  - Compute `g = gcd(b, d)` of the two denominators.
  - If `g = 1`, the result is already in lowest terms and needs no further GCD.
  - Otherwise only a GCD with the usually small `g` is needed.
- Multiplication cross-reduces first: `gcd(a, d)` and `gcd(c, b)`. These GCDs are on 1000-digit numbers rather than 2000-digit products.

**Parsing and evaluation**
- The tokenizer rejects any invalid character.
- A recursive-descent parser follows the grammar exactly and builds a syntax tree. Only after the whole line parses is the tree evaluated, left operand first.
- Evaluation errors are thrown and printed. An assignment stores its variable only when evaluation succeeds.
- For `^`, the checks run in the required order: non-integer exponent, then exponent too large, then division by zero.
- For `: K` output, the value is computed as `|p|·10^K` divided by `q`, rounding exact halves away from zero. A minus sign is printed only if the rounded value is nonzero.

```cpp
#include <bits/stdc++.h>
#include <bit>
using namespace std;
typedef uint32_t u32; typedef uint64_t u64; typedef int64_t i64;
typedef vector<u32> Mag;

static void trim(Mag&a){while(!a.empty()&&a.back()==0)a.pop_back();}
static int cmpM(const Mag&a,const Mag&b){
    if(a.size()!=b.size())return a.size()<b.size()?-1:1;
    for(int i=(int)a.size()-1;i>=0;i--) if(a[i]!=b[i]) return a[i]<b[i]?-1:1;
    return 0;
}
static bool isOne(const Mag&a){return a.size()==1&&a[0]==1;}
static Mag addM(const Mag&a,const Mag&b){
    const Mag&x=a.size()>=b.size()?a:b; const Mag&y=a.size()>=b.size()?b:a;
    Mag r(x.size()+1); u64 c=0;
    for(size_t i=0;i<x.size();i++){u64 t=(u64)x[i]+(i<y.size()?y[i]:0)+c;r[i]=(u32)t;c=t>>32;}
    r[x.size()]=(u32)c; trim(r); return r;
}
static Mag subM(const Mag&a,const Mag&b){ // a>=b
    Mag r(a.size()); i64 br=0;
    for(size_t i=0;i<a.size();i++){i64 t=(i64)a[i]-(i<b.size()?b[i]:0)-br; if(t<0){t+=(1LL<<32);br=1;}else br=0; r[i]=(u32)t;}
    trim(r); return r;
}
static Mag mulM(const Mag&a,const Mag&b){
    if(a.empty()||b.empty())return {};
    size_t n=a.size(),m=b.size(); Mag r(n+m,0);
    for(size_t i=0;i<n;i++){u64 c=0; u64 ai=a[i];
        for(size_t j=0;j<m;j++){u64 t=ai*b[j]+r[i+j]+c;r[i+j]=(u32)t;c=t>>32;}
        r[i+m]=(u32)c;}
    trim(r); return r;
}
static Mag mulSmallAdd(const Mag&a,u32 m,u32 ad){
    Mag r; r.reserve(a.size()+1); u64 c=ad;
    for(u32 x:a){u64 t=(u64)x*m+c;r.push_back((u32)t);c=t>>32;}
    if(c)r.push_back((u32)c); trim(r); return r;
}
static Mag divSmall(const Mag&a,u32 d,u32&rem){
    Mag q(a.size()); u64 r=0;
    for(int i=(int)a.size()-1;i>=0;i--){u64 cur=(r<<32)|a[i];q[i]=(u32)(cur/d);r=cur%d;}
    rem=(u32)r; trim(q); return q;
}
static void divmodM(const Mag&a,const Mag&b,Mag&q,Mag&r){
    if(cmpM(a,b)<0){q.clear();r=a;return;}
    if(b.size()==1){u32 rem;q=divSmall(a,b[0],rem);r.clear();if(rem)r.push_back(rem);return;}
    int m=a.size(),n=b.size(); int s=countl_zero(b.back());
    vector<u32> vn(n),un(m+1);
    for(int i=n-1;i>0;i--) vn[i]=(b[i]<<s)|(s?(b[i-1]>>(32-s)):0);
    vn[0]=b[0]<<s;
    un[m]=s?(a[m-1]>>(32-s)):0;
    for(int i=m-1;i>0;i--) un[i]=(a[i]<<s)|(s?(a[i-1]>>(32-s)):0);
    un[0]=a[0]<<s;
    q.assign(m-n+1,0);
    const u64 B=1ULL<<32;
    for(int j=m-n;j>=0;j--){
        u64 num=((u64)un[j+n]<<32)|un[j+n-1];
        u64 qhat=num/vn[n-1],rhat=num%vn[n-1];
        while(qhat>=B||qhat*vn[n-2]>((rhat<<32)|un[j+n-2])){qhat--;rhat+=vn[n-1];if(rhat>=B)break;}
        i64 k=0,t;
        for(int i=0;i<n;i++){u64 p=qhat*vn[i];t=(i64)un[i+j]-k-(i64)(p&0xFFFFFFFFULL);un[i+j]=(u32)t;k=(i64)(p>>32)-(t>>32);}
        t=(i64)un[j+n]-k;un[j+n]=(u32)t;
        q[j]=(u32)qhat;
        if(t<0){q[j]--;k=0;for(int i=0;i<n;i++){t=(i64)un[i+j]+vn[i]+k;un[i+j]=(u32)t;k=t>>32;}un[j+n]+=(u32)k;}
    }
    r.assign(n,0);
    for(int i=0;i<n;i++) r[i]=(un[i]>>s)|(s?(un[i+1]<<(32-s)):0);
    trim(q);trim(r);
}
static Mag divq(const Mag&a,const Mag&b){ if(isOne(b))return a; Mag q,r;divmodM(a,b,q,r);return q;}
static Mag modM(const Mag&a,const Mag&b){Mag q,r;divmodM(a,b,q,r);return r;}

typedef vector<u64> V64;
static V64 to64(const Mag&a){V64 v((a.size()+1)/2,0);for(size_t i=0;i<a.size();i++)v[i/2]|=(u64)a[i]<<(32*(i&1));while(!v.empty()&&v.back()==0)v.pop_back();return v;}
static Mag from64(const V64&v){Mag a(v.size()*2);for(size_t i=0;i<v.size();i++){a[2*i]=(u32)v[i];a[2*i+1]=(u32)(v[i]>>32);}trim(a);return a;}
static int cmp64(const V64&a,const V64&b){
    if(a.size()!=b.size())return a.size()<b.size()?-1:1;
    for(int i=(int)a.size()-1;i>=0;i--) if(a[i]!=b[i]) return a[i]<b[i]?-1:1;
    return 0;
}
static size_t ctz64v(const V64&v){size_t i=0;while(v[i]==0)i++;return 64*i+countr_zero(v[i]);}
static void shr64(V64&v,size_t bits){
    size_t w=bits/64; int b=bits%64; size_t n=v.size();
    if(w>=n){v.clear();return;}
    for(size_t i=0;i+w<n;i++){
        u64 lo=v[i+w]>>b; u64 hi=(b&&i+w+1<n)?(v[i+w+1]<<(64-b)):0;
        v[i]=lo|hi;
    }
    v.resize(n-w); while(!v.empty()&&v.back()==0)v.pop_back();
}
static void sub64(V64&a,const V64&b){
    u64 br=0;
    for(size_t i=0;i<a.size();i++){
        u64 bi=i<b.size()?b[i]:0;
        if(i>=b.size()&&br==0)break;
        u64 x=a[i]; u64 d=x-bi; u64 nb=(x<bi); u64 d2=d-br; if(d<br)nb=1; a[i]=d2; br=nb;
    }
    while(!a.empty()&&a.back()==0)a.pop_back();
}
static Mag shlM(const Mag&a,size_t bits){
    if(a.empty())return a;
    size_t w=bits/32;int b=bits%32;
    Mag r(a.size()+w+1,0);
    for(size_t i=0;i<a.size();i++){
        r[i+w]|=a[i]<<b;
        if(b) r[i+w+1]|=a[i]>>(32-b);
    }
    trim(r);return r;
}
static Mag gcdM(Mag a,Mag b){
    if(a.empty())return b; if(b.empty())return a;
    if(cmpM(a,b)<0)swap(a,b);
    a=modM(a,b);
    if(a.empty())return b;
    if(isOne(b)||isOne(a))return Mag{1};
    V64 x=to64(a),y=to64(b);
    size_t za=ctz64v(x),zb=ctz64v(y); size_t k=min(za,zb);
    shr64(x,za);shr64(y,zb);
    while(true){
        int c=cmp64(x,y);
        if(c==0)break;
        if(c<0)swap(x,y);
        sub64(x,y);
        shr64(x,ctz64v(x));
    }
    return shlM(from64(y),k);
}
static Mag fromDec(const string&s){Mag r;for(char c:s)r=mulSmallAdd(r,10,c-'0');return r;}
static string toDec(Mag a){
    if(a.empty())return "0";
    vector<u32> ch;
    while(!a.empty()){u32 rem;a=divSmall(a,1000000000u,rem);ch.push_back(rem);}
    string s=to_string(ch.back());
    for(int i=(int)ch.size()-2;i>=0;i--){string t=to_string(ch[i]);s+=string(9-t.size(),'0')+t;}
    return s;
}
static Mag powM(Mag b,int e){Mag r{1};while(e){if(e&1)r=mulM(r,b);e>>=1;if(e)b=mulM(b,b);}return r;}

struct SInt{bool neg;Mag m;};
static SInt sadd(const SInt&x,const SInt&y){
    if(x.neg==y.neg){SInt r{x.neg,addM(x.m,y.m)};if(r.m.empty())r.neg=false;return r;}
    int c=cmpM(x.m,y.m);
    if(c==0)return SInt{false,{}};
    if(c>0)return SInt{x.neg,subM(x.m,y.m)};
    return SInt{y.neg,subM(y.m,x.m)};
}
struct Rat{bool neg=false;Mag n;Mag d{1};};
static Rat zeroR(){return Rat();}
static Rat addR(const Rat&x,const Rat&y){
    if(x.n.empty())return y; if(y.n.empty())return x;
    Mag g=gcdM(x.d,y.d);
    Rat r;
    if(isOne(g)){
        SInt t=sadd(SInt{x.neg,mulM(x.n,y.d)},SInt{y.neg,mulM(y.n,x.d)});
        if(t.m.empty())return zeroR();
        r.neg=t.neg;r.n=t.m;r.d=mulM(x.d,y.d);return r;
    }
    Mag xd=divq(x.d,g),yd=divq(y.d,g);
    SInt t=sadd(SInt{x.neg,mulM(x.n,yd)},SInt{y.neg,mulM(y.n,xd)});
    if(t.m.empty())return zeroR();
    Mag g2=gcdM(t.m,g);
    r.neg=t.neg;r.n=divq(t.m,g2);r.d=mulM(xd,divq(y.d,g2));return r;
}
static Rat negR(Rat x){if(!x.n.empty())x.neg=!x.neg;return x;}
static Rat mulR(const Rat&x,const Rat&y){
    if(x.n.empty()||y.n.empty())return zeroR();
    Mag g1=gcdM(x.n,y.d),g2=gcdM(y.n,x.d);
    Rat r;r.neg=x.neg!=y.neg;
    r.n=mulM(divq(x.n,g1),divq(y.n,g2));
    r.d=mulM(divq(x.d,g2),divq(y.d,g1));
    return r;
}
static Rat intR(bool neg,Mag m){Rat r;r.n=m;r.neg=neg&&!m.empty();r.d={1};return r;}

// tokens
struct Tok{int type;string s,frac;bool dot=false;char op=0;};
static bool isFunc(const string&s){return s=="floor"||s=="ceil"||s=="round"||s=="abs"||s=="num"||s=="den";}
struct Node{int type;char op;Rat val;string name;int a=-1,b=-1;};
// type: 0 num,1 var,2 neg,3 bin,4 func
static vector<Node> nodes;
static vector<Tok> toks; static size_t pos;
static bool peekOp(char c){return pos<toks.size()&&toks[pos].type==2&&toks[pos].op==c;}
static int mk(Node n){nodes.push_back(n);return nodes.size()-1;}
static int pExpr();
static int pFactor();
static int pAtom(){
    if(pos>=toks.size())throw 1;
    Tok&t=toks[pos];
    if(t.type==0){
        pos++;
        Mag n=fromDec(t.s+t.frac);
        Mag d{1}; for(size_t i=0;i<t.frac.size();i++)d=mulSmallAdd(d,10,0);
        Rat r; if(!n.empty()){Mag g=gcdM(n,d);r.n=divq(n,g);r.d=divq(d,g);}
        Node nd;nd.type=0;nd.val=r;return mk(nd);
    }
    if(t.type==1){
        pos++;
        if(isFunc(t.s)){
            if(!peekOp('('))throw 1; pos++;
            int e=pExpr();
            if(!peekOp(')'))throw 1; pos++;
            Node nd;nd.type=4;nd.name=t.s;nd.a=e;return mk(nd);
        }
        Node nd;nd.type=1;nd.name=t.s;return mk(nd);
    }
    if(peekOp('(')){pos++;int e=pExpr();if(!peekOp(')'))throw 1;pos++;return e;}
    throw 1;
}
static int pPower(){
    int a=pAtom();
    if(peekOp('^')){pos++;int e=pFactor();Node nd;nd.type=3;nd.op='^';nd.a=a;nd.b=e;return mk(nd);}
    return a;
}
static int pFactor(){
    if(peekOp('-')){pos++;int f=pFactor();Node nd;nd.type=2;nd.a=f;return mk(nd);}
    return pPower();
}
static int pTerm(){
    int a=pFactor();
    while(peekOp('*')||peekOp('/')){char o=toks[pos].op;pos++;int b=pFactor();Node nd;nd.type=3;nd.op=o;nd.a=a;nd.b=b;a=mk(nd);}
    return a;
}
static int pExpr(){
    int a=pTerm();
    while(peekOp('+')||peekOp('-')){char o=toks[pos].op;pos++;int b=pTerm();Node nd;nd.type=3;nd.op=o;nd.a=a;nd.b=b;a=mk(nd);}
    return a;
}
static unordered_map<string,Rat> vars;
static Rat ev(int id){
    const Node&nd=nodes[id];
    switch(nd.type){
    case 0: return nd.val;
    case 1:{auto it=vars.find(nd.name);if(it==vars.end())throw string("undefined variable "+nd.name);return it->second;}
    case 2: return negR(ev(nd.a));
    case 3:{
        Rat x=ev(nd.a); Rat y=ev(nd.b);
        char o=nd.op;
        if(o=='+')return addR(x,y);
        if(o=='-')return addR(x,negR(y));
        if(o=='*')return mulR(x,y);
        if(o=='/'){
            if(y.n.empty())throw string("division by zero");
            Rat yi;yi.neg=y.neg;yi.n=y.d;yi.d=y.n;return mulR(x,yi);
        }
        // ^
        if(!isOne(y.d))throw string("non-integer exponent");
        if(y.n.size()>1||(y.n.size()==1&&y.n[0]>1000))throw string("exponent too large");
        int e=y.n.empty()?0:(int)y.n[0];
        if(e==0){Rat r;r.n={1};return r;}
        if(y.neg&&x.n.empty())throw string("division by zero");
        if(x.n.empty())return zeroR();
        Rat r;r.neg=x.neg&&(e&1);r.n=powM(x.n,e);r.d=powM(x.d,e);
        if(y.neg)swap(r.n,r.d);
        return r;
    }
    case 4:{
        Rat x=ev(nd.a);
        const string&f=nd.name;
        if(f=="abs"){x.neg=false;return x;}
        if(f=="num"){return intR(x.neg,x.n);}
        if(f=="den"){return intR(false,x.d);}
        if(isOne(x.d))return x;
        Mag q,r;divmodM(x.n,x.d,q,r);
        if(f=="floor"){ if(x.neg)return intR(true,addM(q,Mag{1})); return intR(false,q);}
        if(f=="ceil"){ if(x.neg)return intR(true,q); return intR(false,addM(q,Mag{1}));}
        // round
        if(cmpM(addM(r,r),x.d)>=0)q=addM(q,Mag{1});
        return intR(x.neg,q);
    }
    }
    return zeroR();
}
static string fmtR(const Rat&r){
    string s=(r.neg?"-":"")+toDec(r.n);
    if(!isOne(r.d))s+="/"+toDec(r.d);
    return s;
}
static string fmtK(const Rat&x,int K){
    Mag sc=x.n; for(int i=0;i<K;i++)sc=mulSmallAdd(sc,10,0);
    Mag q,r;divmodM(sc,x.d,q,r);
    if(cmpM(addM(r,r),x.d)>=0)q=addM(q,Mag{1});
    string s=toDec(q);
    if(K>0){
        if((int)s.size()<K+1)s=string(K+1-s.size(),'0')+s;
        s=s.substr(0,s.size()-K)+"."+s.substr(s.size()-K);
    }
    if(x.neg&&!q.empty())s="-"+s;
    return s;
}
int main(){
    ios::sync_with_stdio(false);
    string line;
    string out;
    while(getline(cin,line)){
        if(!line.empty()&&line.back()=='\r')line.pop_back();
        toks.clear();
        bool bad=false;
        size_t i=0,L=line.size();
        while(i<L){
            char c=line[i];
            if(c==' '||c=='\t'){i++;continue;}
            if(isdigit((unsigned char)c)){
                Tok t;t.type=0;size_t j=i;while(j<L&&isdigit((unsigned char)line[j]))j++;
                t.s=line.substr(i,j-i);
                if(j+1<L&&line[j]=='.'&&isdigit((unsigned char)line[j+1])){
                    size_t k=j+1;while(k<L&&isdigit((unsigned char)line[k]))k++;
                    t.frac=line.substr(j+1,k-j-1);t.dot=true;j=k;
                }
                toks.push_back(t);i=j;continue;
            }
            if(isalpha((unsigned char)c)||c=='_'){
                size_t j=i;while(j<L&&(isalnum((unsigned char)line[j])||line[j]=='_'))j++;
                Tok t;t.type=1;t.s=line.substr(i,j-i);toks.push_back(t);i=j;continue;
            }
            if(strchr("+-*/^()=:",c)&&c!=0){Tok t;t.type=2;t.op=c;toks.push_back(t);i++;continue;}
            bad=true;break;
        }
        if(!bad&&toks.empty())continue;
        if(bad){out+="ERROR syntax\n";continue;}
        nodes.clear();pos=0;
        int root=-1;bool assign=false;string var;int K=-1;
        try{
            if(toks.size()>=2&&toks[0].type==1&&!isFunc(toks[0].s)&&toks[1].type==2&&toks[1].op=='='){
                assign=true;var=toks[0].s;pos=2;root=pExpr();
                if(pos!=toks.size())throw 1;
            }else{
                root=pExpr();
                if(pos<toks.size()&&peekOp(':')){
                    pos++;
                    if(pos>=toks.size()||toks[pos].type!=0||toks[pos].dot)throw 1;
                    string s=toks[pos].s;size_t z=0;while(z+1<s.size()&&s[z]=='0')z++;s=s.substr(z);
                    if(s.size()>3)throw 1;
                    int v=stoi(s);if(v>100)throw 1;
                    K=v;pos++;
                }
                if(pos!=toks.size())throw 1;
            }
        }catch(int){out+="ERROR syntax\n";continue;}
        try{
            Rat v=ev(root);
            if(assign){vars[var]=v;out+=fmtR(v)+"\n";}
            else if(K>=0)out+=fmtK(v,K)+"\n";
            else out+=fmtR(v)+"\n";
        }catch(string&e){out+="ERROR "+e+"\n";}
    }
    fwrite(out.data(),1,out.size(),stdout);
    return 0;
}
```