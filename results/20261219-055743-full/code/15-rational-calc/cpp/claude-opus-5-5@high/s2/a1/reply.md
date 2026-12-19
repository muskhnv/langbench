The program works in four layers:

**1. Big integers.** Magnitudes are stored as base 2^32 limbs. Addition, subtraction and multiplication are schoolbook; division is Knuth's Algorithm D.

**2. GCD.** Reducing fractions uses Lehmer's GCD.
- It takes the leading 62 bits of both operands and runs the cheap Euclid steps on those.
- It applies the accumulated cofactors to the full numbers in one linear pass.
- It falls back to a full division step when the leading bits do not decide the quotient.
- The total cost is roughly quadratic in the length, which meets the stated limit.

**3. Rationals.** Values are kept as sign, numerator and denominator, reduced after every operation.
- `^` is computed by repeated squaring. Powers of coprime numbers stay coprime, so no extra reduction is needed.
- `floor`, `ceil` and `round` come from one floor division. `round(a)` is computed as `sign · floor((2|n| + d) / (2d))`, which rounds halves away from zero.

**4. Statements.** Each line is tokenized and parsed completely into a syntax tree first, so syntax errors are found before anything is evaluated.
- Evaluation then goes depth first, left operand before right.
- The first error stops the line.
- A variable is only stored if evaluation succeeds.

```cpp
#include <bits/stdc++.h>
using namespace std;
typedef vector<uint32_t> N;
typedef unsigned long long u64;
typedef long long i64;
static const u64 B32=1ULL<<32;

void trim(N&a){while(!a.empty()&&a.back()==0)a.pop_back();}
int cmpN(const N&a,const N&b){
    if(a.size()!=b.size())return a.size()<b.size()?-1:1;
    for(size_t i=a.size();i-->0;) if(a[i]!=b[i]) return a[i]<b[i]?-1:1;
    return 0;
}
N addN(const N&a,const N&b){
    const N&x=a.size()>=b.size()?a:b; const N&y=a.size()>=b.size()?b:a;
    N r(x.size()+1); u64 c=0;
    for(size_t i=0;i<x.size();i++){c+=(u64)x[i]+(i<y.size()?y[i]:0);r[i]=(uint32_t)c;c>>=32;}
    r[x.size()]=(uint32_t)c; trim(r); return r;
}
N subN(const N&a,const N&b){ // a>=b
    N r(a.size()); i64 br=0;
    for(size_t i=0;i<a.size();i++){
        i64 t=(i64)a[i]-(i<b.size()?(i64)b[i]:0)-br;
        if(t<0){t+=(i64)B32;br=1;}else br=0;
        r[i]=(uint32_t)t;
    }
    trim(r);return r;
}
N mulN(const N&a,const N&b){
    if(a.empty()||b.empty())return {};
    N r(a.size()+b.size(),0);
    for(size_t i=0;i<a.size();i++){
        u64 c=0,ai=a[i];
        for(size_t j=0;j<b.size();j++){
            u64 t=ai*b[j]+r[i+j]+c; r[i+j]=(uint32_t)t;c=t>>32;
        }
        r[i+b.size()]=(uint32_t)c;
    }
    trim(r);return r;
}
N mulSmall(const N&a,uint32_t m,uint32_t add){
    N r(a.size()+1);u64 c=add;
    for(size_t i=0;i<a.size();i++){u64 t=(u64)a[i]*m+c;r[i]=(uint32_t)t;c=t>>32;}
    r[a.size()]=(uint32_t)c;trim(r);return r;
}
N divSmall(const N&a,uint32_t m,uint32_t&rem){
    N q(a.size());u64 r=0;
    for(size_t i=a.size();i-->0;){u64 cur=(r<<32)|a[i];q[i]=(uint32_t)(cur/m);r=cur%m;}
    rem=(uint32_t)r;trim(q);return q;
}
N shlBits(const N&x,int s,size_t outSize){
    N o(outSize,0);
    for(size_t i=0;i<x.size();i++){
        o[i]|=x[i]<<s;
        if(s&&i+1<outSize)o[i+1]|=x[i]>>(32-s);
    }
    return o;
}
void divmodN(const N&a,const N&b,N&q,N&r){
    if(cmpN(a,b)<0){q.clear();r=a;return;}
    if(b.size()==1){uint32_t rem;q=divSmall(a,b[0],rem);r.clear();if(rem)r.push_back(rem);return;}
    int s=__builtin_clz(b.back());
    size_t n=b.size(),m=a.size()-n;
    N vn=shlBits(b,s,n);
    N un=shlBits(a,s,a.size()+1);
    q.assign(m+1,0);
    for(int j=(int)m;j>=0;j--){
        u64 num=((u64)un[j+n]<<32)|un[j+n-1];
        u64 qhat=num/vn[n-1],rhat=num%vn[n-1];
        while(qhat>=B32||qhat*vn[n-2]>((rhat<<32)|un[j+n-2])){
            qhat--;rhat+=vn[n-1];if(rhat>=B32)break;
        }
        i64 k=0,t;
        for(size_t i=0;i<n;i++){
            u64 p=qhat*vn[i];
            t=(i64)un[i+j]-k-(i64)(p&0xFFFFFFFFULL);
            un[i+j]=(uint32_t)t;
            k=(i64)(p>>32)-(t>>32);
        }
        t=(i64)un[j+n]-k;un[j+n]=(uint32_t)t;
        q[j]=(uint32_t)qhat;
        if(t<0){
            q[j]--;
            u64 c=0;
            for(size_t i=0;i<n;i++){u64 tt=(u64)un[i+j]+vn[i]+c;un[i+j]=(uint32_t)tt;c=tt>>32;}
            un[j+n]=(uint32_t)(un[j+n]+c);
        }
    }
    trim(q);
    r.assign(n,0);
    for(size_t i=0;i<n;i++){
        r[i]=un[i]>>s;
        if(s)r[i]|=un[i+1]<<(32-s);
    }
    trim(r);
}
N modN(const N&a,const N&b){N q,r;divmodN(a,b,q,r);return r;}
N divExact(const N&a,const N&b){N q,r;divmodN(a,b,q,r);return q;}
int bitlen(const N&a){if(a.empty())return 0;return (int)(a.size()-1)*32+(32-__builtin_clz(a.back()));}
u64 getbits(const N&a,int s){
    int w=s/32,off=s%32;
    unsigned __int128 v=0;
    for(int k=2;k>=0;k--){v<<=32;size_t idx=w+k;if(idx<a.size())v|=a[idx];}
    v>>=off;
    return (u64)v;
}
N lincomb(i64 A,const N&a,i64 B,const N&b){
    size_t n=max(a.size(),b.size());
    N r(n);__int128 c=0;
    for(size_t i=0;i<n;i++){
        c+=(__int128)A*(i<a.size()?a[i]:0)+(__int128)B*(i<b.size()?b[i]:0);
        r[i]=(uint32_t)(u64)(c&(__int128)0xFFFFFFFFULL);
        c>>=32;
    }
    trim(r);return r;
}
u64 toU64(const N&a){u64 v=0;for(size_t i=a.size();i-->0;)v=(v<<32)|a[i];return v;}
N fromU64(u64 x){N r;while(x){r.push_back((uint32_t)x);x>>=32;}return r;}
N gcdN(N a,N b){
    if(cmpN(a,b)<0)swap(a,b);
    while(!b.empty()){
        if(a.size()<=2){
            u64 x=toU64(a),y=toU64(b);
            while(y){u64 t=x%y;x=y;y=t;}
            return fromU64(x);
        }
        if(a.size()-b.size()>=2){a=modN(a,b);swap(a,b);continue;}
        int bl=bitlen(a);int s=bl-62;
        __int128 ah=getbits(a,s),bh=getbits(b,s);
        __int128 A=1,B=0,C=0,D=1;
        while(true){
            __int128 d1=bh+C,d2=bh+D,n1=ah+A,n2=ah+B;
            if(d1<=0||d2<=0||n1<0||n2<0)break;
            __int128 q=n1/d1,q2=n2/d2;
            if(q!=q2)break;
            __int128 T=A-q*C;A=C;C=T;
            T=B-q*D;B=D;D=T;
            T=ah-q*bh;ah=bh;bh=T;
        }
        if(B==0){a=modN(a,b);swap(a,b);}
        else{
            N na=lincomb((i64)A,a,(i64)B,b);
            N nb=lincomb((i64)C,a,(i64)D,b);
            a=na;b=nb;
        }
    }
    return a;
}
string dec(const N&a){
    if(a.empty())return "0";
    vector<uint32_t> parts;N x=a;
    while(!x.empty()){uint32_t r;x=divSmall(x,1000000000u,r);parts.push_back(r);}
    string s=to_string(parts.back());
    char buf[16];
    for(size_t i=parts.size()-1;i-->0;){snprintf(buf,sizeof buf,"%09u",parts[i]);s+=buf;}
    return s;
}
N fromDec(const string&s){
    N r;size_t i=0;
    size_t first=s.size()%9;if(first==0)first=9;
    while(i<s.size()){
        size_t len=(i==0)?first:9;
        uint32_t v=0,m=1;
        for(size_t k=0;k<len;k++){v=v*10+(s[i+k]-'0');m*=10;}
        r=mulSmall(r,m,v);
        i+=len;
    }
    return r;
}
N pow10N(int k){N p={1};for(int i=0;i<k;i++)p=mulSmall(p,10,0);return p;}

struct Q{bool neg=false;N n;N d{1};};
Q make(bool neg,N n,N d){
    Q r;
    if(n.empty()){r.neg=false;r.n.clear();r.d={1};return r;}
    N g=gcdN(n,d);
    if(!(g.size()==1&&g[0]==1)){n=divExact(n,g);d=divExact(d,g);}
    r.neg=neg;r.n=n;r.d=d;return r;
}
void signedAdd(bool an,const N&a,bool bn,const N&b,bool&rn,N&r){
    if(an==bn){r=addN(a,b);rn=an;}
    else{
        int c=cmpN(a,b);
        if(c>=0){r=subN(a,b);rn=an;}else{r=subN(b,a);rn=bn;}
    }
    if(r.empty())rn=false;
}
Q qadd(const Q&x,const Q&y){
    N t1=mulN(x.n,y.d),t2=mulN(y.n,x.d);bool rn;N r;
    signedAdd(x.neg,t1,y.neg,t2,rn,r);
    return make(rn,r,mulN(x.d,y.d));
}
Q qneg(Q x){if(!x.n.empty())x.neg=!x.neg;return x;}
Q qmul(const Q&x,const Q&y){return make(x.neg!=y.neg,mulN(x.n,y.n),mulN(x.d,y.d));}
Q qdiv(const Q&x,const Q&y){
    if(y.n.empty())throw string("division by zero");
    return make(x.neg!=y.neg,mulN(x.n,y.d),mulN(x.d,y.n));
}
N powN(N b,unsigned e){N r={1};while(e){if(e&1)r=mulN(r,b);e>>=1;if(e)b=mulN(b,b);}return r;}
Q qpow(const Q&a,const Q&b){
    if(!(b.d.size()==1&&b.d[0]==1))throw string("non-integer exponent");
    if(b.n.size()>1||(b.n.size()==1&&b.n[0]>1000))throw string("exponent too large");
    unsigned e=b.n.empty()?0:b.n[0];
    if(e==0){Q r;r.n={1};return r;}
    if(b.neg&&a.n.empty())throw string("division by zero");
    Q r;
    r.neg=a.neg&&(e&1);
    N pn=powN(a.n,e),pd=powN(a.d,e);
    if(a.n.empty()){r.neg=false;r.n.clear();r.d={1};return r;}
    if(b.neg){r.n=pd;r.d=pn;}else{r.n=pn;r.d=pd;}
    return r;
}
Q qfloor(const Q&x){
    N q,r;divmodN(x.n,x.d,q,r);
    if(x.neg&&!r.empty())q=addN(q,N{1});
    Q res;res.n=q;res.neg=x.neg&&!q.empty();return res;
}
N roundMag(const N&n,const N&d){
    N num=addN(mulSmall(n,2,0),d);N den=mulSmall(d,2,0);
    return divExact(num,den);
}
Q qround(const Q&x){Q r;r.n=roundMag(x.n,x.d);r.neg=x.neg&&!r.n.empty();return r;}
string qstr(const Q&x){
    string s=(x.neg?"-":"")+dec(x.n);
    if(!(x.d.size()==1&&x.d[0]==1))s+="/"+dec(x.d);
    return s;
}
string qfixed(const Q&x,int K){
    N m=mulN(x.n,pow10N(K));
    N q=roundMag(m,x.d);
    string s=dec(q);
    if(K>0){
        if((int)s.size()<K+1)s=string(K+1-s.size(),'0')+s;
        s.insert(s.size()-K,".");
    }
    if(x.neg&&!q.empty())s="-"+s;
    return s;
}

struct Tok{char t;string s;bool dot=false;};
static const set<string> FUNCS={"floor","ceil","round","abs","num","den"};
struct Node{int type;char op;string name;Q val;int l=-1,r=-1;};
struct Parser{
    vector<Tok> t;size_t p=0;vector<Node> nodes;
    Tok&cur(){return t[p];}
    int add(Node n){nodes.push_back(n);return (int)nodes.size()-1;}
    int expr(){
        int l=term();
        while(cur().t=='+'||cur().t=='-'){char op=cur().t;p++;int r=term();Node n;n.type=3;n.op=op;n.l=l;n.r=r;l=add(n);}
        return l;
    }
    int term(){
        int l=factor();
        while(cur().t=='*'||cur().t=='/'){char op=cur().t;p++;int r=factor();Node n;n.type=3;n.op=op;n.l=l;n.r=r;l=add(n);}
        return l;
    }
    int factor(){
        if(cur().t=='-'){p++;int c=factor();Node n;n.type=2;n.l=c;return add(n);}
        return power();
    }
    int power(){
        int a=atom();
        if(cur().t=='^'){p++;int r=factor();Node n;n.type=3;n.op='^';n.l=a;n.r=r;return add(n);}
        return a;
    }
    int atom(){
        Tok&k=cur();
        if(k.t=='n'){
            p++;
            string ip,fp;size_t d=k.s.find('.');
            if(d==string::npos)ip=k.s;else{ip=k.s.substr(0,d);fp=k.s.substr(d+1);}
            N nn=fromDec(ip+fp);
            Node n;n.type=0;n.val=make(false,nn,pow10N((int)fp.size()));return add(n);
        }
        if(k.t=='a'){
            string name=k.s;p++;
            if(FUNCS.count(name)){
                if(cur().t!='(')throw 1;
                p++;int e=expr();
                if(cur().t!=')')throw 1;
                p++;
                Node n;n.type=4;n.name=name;n.l=e;return add(n);
            }
            Node n;n.type=1;n.name=name;return add(n);
        }
        if(k.t=='('){
            p++;int e=expr();
            if(cur().t!=')')throw 1;
            p++;return e;
        }
        throw 1;
    }
};
unordered_map<string,Q> vars;
Q eval(const vector<Node>&nd,int i){
    const Node&n=nd[i];
    switch(n.type){
        case 0:return n.val;
        case 1:{auto it=vars.find(n.name);if(it==vars.end())throw string("undefined variable "+n.name);return it->second;}
        case 2:return qneg(eval(nd,n.l));
        case 3:{
            Q a=eval(nd,n.l);Q b=eval(nd,n.r);
            switch(n.op){
                case '+':return qadd(a,b);
                case '-':return qadd(a,qneg(b));
                case '*':return qmul(a,b);
                case '/':return qdiv(a,b);
                default:return qpow(a,b);
            }
        }
        default:{
            Q a=eval(nd,n.l);
            if(n.name=="floor")return qfloor(a);
            if(n.name=="ceil")return qneg(qfloor(qneg(a)));
            if(n.name=="round")return qround(a);
            if(n.name=="abs"){a.neg=false;return a;}
            if(n.name=="num"){Q r;r.neg=a.neg;r.n=a.n;return r;}
            Q r;r.n=a.d;return r;
        }
    }
}
int main(){
    ios::sync_with_stdio(false);
    string line;string out;
    while(getline(cin,line)){
        if(!line.empty()&&line.back()=='\r')line.pop_back();
        bool blank=true;for(char c:line)if(c!=' '&&c!='\t'){blank=false;break;}
        if(blank)continue;
        try{
            vector<Tok> toks;size_t i=0;
            while(i<line.size()){
                char c=line[i];
                if(c==' '||c=='\t'){i++;continue;}
                if(isdigit((unsigned char)c)){
                    size_t j=i;while(j<line.size()&&isdigit((unsigned char)line[j]))j++;
                    bool dot=false;
                    if(j+1<line.size()&&line[j]=='.'&&isdigit((unsigned char)line[j+1])){
                        dot=true;j++;while(j<line.size()&&isdigit((unsigned char)line[j]))j++;
                    }
                    Tok t;t.t='n';t.s=line.substr(i,j-i);t.dot=dot;toks.push_back(t);i=j;continue;
                }
                if(isalpha((unsigned char)c)||c=='_'){
                    size_t j=i;while(j<line.size()&&(isalnum((unsigned char)line[j])||line[j]=='_'))j++;
                    Tok t;t.t='a';t.s=line.substr(i,j-i);toks.push_back(t);i=j;continue;
                }
                if(strchr("+-*/^()=:",c)&&c!=0){Tok t;t.t=c;toks.push_back(t);i++;continue;}
                throw 1;
            }
            Tok e;e.t=0;toks.push_back(e);
            Parser P;P.t=toks;
            string assignVar;int K=-1;int root;
            if(toks.size()>=3&&toks[0].t=='a'&&!FUNCS.count(toks[0].s)&&toks[1].t=='='){
                assignVar=toks[0].s;P.p=2;root=P.expr();
                if(P.cur().t!=0)throw 1;
            }else{
                root=P.expr();
                if(P.cur().t==':'){
                    P.p++;
                    Tok&k=P.cur();
                    if(k.t!='n'||k.dot)throw 1;
                    string s=k.s;size_t z=0;while(z+1<s.size()&&s[z]=='0')z++;s=s.substr(z);
                    if(s.size()>3)throw 1;
                    int v=stoi(s);if(v>100)throw 1;
                    K=v;P.p++;
                }
                if(P.cur().t!=0)throw 1;
            }
            try{
                Q v=eval(P.nodes,root);
                if(!assignVar.empty()){vars[assignVar]=v;out+=qstr(v);}
                else if(K>=0)out+=qfixed(v,K);
                else out+=qstr(v);
                out+="\n";
            }catch(string&err){
                out+="ERROR "+err+"\n";
            }
        }catch(int){
            out+="ERROR syntax\n";
        }
    }
    cout<<out;
    return 0;
}
```