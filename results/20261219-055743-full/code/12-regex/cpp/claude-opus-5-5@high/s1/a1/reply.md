The approach is to validate and parse each pattern, then build a position (Glushkov) automaton and simulate it on every subject. This avoids backtracking, so inputs like `(a*)*b` stay fast.

**Parsing and validation.** A recursive-descent parser follows the grammar exactly. Any violation sets an error flag and the group prints `INVALID`:
- unbalanced or stray `(`, `)`;
- a stray `]` or `}`, or a quantifier with nothing to repeat;
- a malformed or over-100 bound, or `m > n`;
- a bad escape or a trailing `\`;
- an empty or unterminated class, or a reversed range.

The parser produces an AST with nodes for literals (character sets), concatenation, alternation, and repetition `{m,n}` (with `n = ∞` for `*` and `{m,}`).

**Automaton construction.** Rewritten quantifiers are expanded on the fly:
- `X{m,n}` becomes m copies of X plus n−m copies of `X?`.
- `X{m,}` becomes m copies of X plus `X*`.

Each expanded leaf gets a fresh position, and there are at most 1000 positions. For each node I compute `nullable`, `first` and `last` as bitsets, and fill in `follow` sets.
- **Concatenation** is handled n-ary from right to left. It keeps a running bitset F of the first positions reachable in the remaining suffix. For each child, `follow[p] |= F` for every p in that child's `last`, so prefix `last` sets never grow quadratically.
- **Star** adds `first(X)` to the follow set of every position in `last(X)`.

**Matching.** The state is the set of positions just consumed, starting with a virtual start position 0 whose follow set is `first(root)`. For each subject character c, the new state is the union of `follow[p]` over the current state, intersected with the set of positions that accept c (precomputed per character).

The subject matches if the final state hits `last(root)`, or if the state still contains position 0 and the root is nullable. The cost per character is about |state| × size/64, which fits the stated (size+1) × length budget.

```cpp
#include <bits/stdc++.h>
using namespace std;
typedef uint64_t u64;
const int INF=-1;
struct Node{int type;int cs;vector<int> ch;int m,n;}; // 0 LIT,1 ALT,2 CAT,3 REP
vector<Node> nodes; vector<array<u64,2>> sets;
string s; size_t I,L; bool err;
static const string ESC="\\.[]()|*+?{}^-";
int mk(Node nd){nodes.push_back(nd);return nodes.size()-1;}
int mkLit(array<u64,2> a){sets.push_back(a);Node nd;nd.type=0;nd.cs=sets.size()-1;return mk(nd);}
int parseRegex();
bool readClassChar(int&x){
    if(I>=L){err=true;return false;}
    if(s[I]=='\\'){ if(I+1>=L||ESC.find(s[I+1])==string::npos){err=true;return false;} x=(unsigned char)s[I+1];I+=2;return true;}
    x=(unsigned char)s[I];I++;return true;
}
int parseClass(){
    I++; bool neg=false; if(I<L&&s[I]=='^'){neg=true;I++;}
    array<u64,2> a={0,0}; int items=0;
    while(true){
        if(I>=L){err=true;return -1;}
        if(s[I]==']'){I++;break;}
        int x; if(!readClassChar(x))return -1;
        int y=x;
        if(I+1<L&&s[I]=='-'&&s[I+1]!=']'){
            I++; if(!readClassChar(y))return -1;
            if(x>y){err=true;return -1;}
        }
        for(int c=x;c<=y;c++) if(c<128) a[c>>6]|=1ULL<<(c&63);
        items++;
    }
    if(items==0){err=true;return -1;}
    if(neg){a[0]=~a[0];a[1]=~a[1];}
    return mkLit(a);
}
bool parseNum(int&v){
    if(I>=L||!isdigit((unsigned char)s[I]))return false;
    long long x=0; while(I<L&&isdigit((unsigned char)s[I])){x=min(x*10+(s[I]-'0'),100000LL);I++;}
    v=(int)x; return true;
}
int parseBranch(){
    vector<int> pcs;
    while(I<L&&s[I]!='|'&&s[I]!=')'){
        char c=s[I]; int at=-1;
        if(c=='('){I++;at=parseRegex();if(err)return -1;if(I>=L||s[I]!=')'){err=true;return -1;}I++;}
        else if(c=='.'){at=mkLit({~0ULL,~0ULL});I++;}
        else if(c=='\\'){ if(I+1>=L||ESC.find(s[I+1])==string::npos){err=true;return -1;} int ch=(unsigned char)s[I+1]; array<u64,2> a={0,0}; a[ch>>6]|=1ULL<<(ch&63); at=mkLit(a); I+=2;}
        else if(c=='['){at=parseClass();if(err)return -1;}
        else if(c==']'||c=='}'||c=='*'||c=='+'||c=='?'||c=='{'){err=true;return -1;}
        else { int ch=(unsigned char)c; array<u64,2> a={0,0}; a[ch>>6]|=1ULL<<(ch&63); at=mkLit(a); I++;}
        while(I<L&&(s[I]=='*'||s[I]=='+'||s[I]=='?'||s[I]=='{')){
            int m,n; char q=s[I];
            if(q=='*'){m=0;n=INF;I++;}
            else if(q=='+'){m=1;n=INF;I++;}
            else if(q=='?'){m=0;n=1;I++;}
            else{
                I++; if(!parseNum(m)){err=true;return -1;}
                if(m>100){err=true;return -1;}
                if(I<L&&s[I]=='}'){n=m;I++;}
                else if(I<L&&s[I]==','){
                    I++;
                    if(I<L&&s[I]=='}'){n=INF;I++;}
                    else{ if(!parseNum(n)){err=true;return -1;} if(n>100||m>n){err=true;return -1;} if(I>=L||s[I]!='}'){err=true;return -1;} I++;}
                } else {err=true;return -1;}
            }
            Node nd;nd.type=3;nd.ch={at};nd.m=m;nd.n=n;at=mk(nd);
        }
        pcs.push_back(at);
    }
    if(pcs.size()==1)return pcs[0];
    Node nd;nd.type=2;nd.ch=pcs;return mk(nd);
}
int parseRegex(){
    vector<int> br; br.push_back(parseBranch()); if(err)return -1;
    while(I<L&&s[I]=='|'){I++;br.push_back(parseBranch());if(err)return -1;}
    if(br.size()==1)return br[0];
    Node nd;nd.type=1;nd.ch=br;return mk(nd);
}
long long sizeOf(int v){
    Node&nd=nodes[v];
    if(nd.type==0)return 1;
    if(nd.type==1||nd.type==2){long long t=0;for(int c:nd.ch)t=min(t+sizeOf(c),(long long)1e9);return t;}
    long long sc=sizeOf(nd.ch[0]);
    if(nd.n==INF)return min((long long)1e9,(long long)nd.m*sc+sc);
    return min((long long)1e9,(long long)nd.n*sc);
}
int W,cnt; vector<vector<u64>> follow; vector<int> posSet;
struct Res{bool nul;vector<u64> first,last;};
Res emptyRes(){Res r;r.nul=true;r.first.assign(W,0);r.last.assign(W,0);return r;}
void addFollowLast(const vector<u64>&last,const vector<u64>&F){
    bool any=false;for(int w=0;w<W;w++)if(F[w]){any=true;break;}
    if(!any)return;
    for(int w=0;w<W;w++){u64 x=last[w];while(x){int b=__builtin_ctzll(x);x&=x-1;int p=w*64+b;auto&f=follow[p];for(int k=0;k<W;k++)f[k]|=F[k];}}
}
Res cat(vector<Res>&rs){
    Res r=emptyRes(); if(rs.empty())return r;
    vector<u64> F(W,0); bool sn=true;
    for(int i=(int)rs.size()-1;i>=0;i--){
        addFollowLast(rs[i].last,F);
        if(rs[i].nul){for(int w=0;w<W;w++)F[w]|=rs[i].first[w];}
        else F=rs[i].first;
        sn=sn&&rs[i].nul;
    }
    r.first=F;r.nul=sn;
    for(int i=(int)rs.size()-1;i>=0;i--){for(int w=0;w<W;w++)r.last[w]|=rs[i].last[w]; if(!rs[i].nul)break;}
    return r;
}
Res comp(int v){
    const Node&nd=nodes[v];
    if(nd.type==0){
        int p=++cnt; posSet[p]=nd.cs; Res r=emptyRes(); r.nul=false;
        r.first[p>>6]|=1ULL<<(p&63); r.last[p>>6]|=1ULL<<(p&63); return r;
    }
    if(nd.type==1){
        Res r=emptyRes(); r.nul=false;
        for(int c:nd.ch){Res x=comp(c);r.nul=r.nul||x.nul;for(int w=0;w<W;w++){r.first[w]|=x.first[w];r.last[w]|=x.last[w];}}
        return r;
    }
    if(nd.type==2){
        vector<Res> rs; for(int c:nd.ch)rs.push_back(comp(c)); return cat(rs);
    }
    vector<Res> rs; int child=nd.ch[0];
    for(int i=0;i<nd.m;i++)rs.push_back(comp(child));
    if(nd.n==INF){
        Res x=comp(child); addFollowLast(x.last,x.first); x.nul=true; rs.push_back(std::move(x));
    } else {
        for(int i=nd.m;i<nd.n;i++){Res x=comp(child);x.nul=true;rs.push_back(std::move(x));}
    }
    return cat(rs);
}
int main(){
    ios::sync_with_stdio(false);cin.tie(nullptr);
    string out; string pat,line;
    auto strip=[](string&x){if(!x.empty()&&x.back()=='\r')x.pop_back();};
    while(getline(cin,pat)){
        strip(pat);
        if(!getline(cin,line))break; strip(line);
        int k=stoi(line);
        vector<string> subs(k);
        for(int i=0;i<k;i++){getline(cin,subs[i]);strip(subs[i]);}
        nodes.clear();sets.clear();s=pat;I=0;L=s.size();err=false;
        int root=parseRegex();
        if(!err&&I!=L)err=true;
        if(err){out+="INVALID\n";continue;}
        if(k==0)continue;
        long long sz=sizeOf(root);
        int N=(int)sz;
        W=(N+1+63)/64; cnt=0;
        follow.assign(N+1,vector<u64>(W,0)); posSet.assign(N+1,-1);
        Res R=comp(root);
        follow[0]=R.first;
        vector<vector<u64>> match(128,vector<u64>(W,0));
        for(int p=1;p<=cnt;p++){auto&a=sets[posSet[p]];for(int c=0;c<128;c++)if((a[c>>6]>>(c&63))&1)match[c][p>>6]|=1ULL<<(p&63);}
        vector<u64> S(W),T(W);
        for(auto&sub:subs){
            fill(S.begin(),S.end(),0);S[0]=1;
            bool alive=true;
            for(char ch:sub){
                int c=(unsigned char)ch; if(c>=128)c=0;
                fill(T.begin(),T.end(),0);
                for(int w=0;w<W;w++){u64 x=S[w];while(x){int b=__builtin_ctzll(x);x&=x-1;auto&f=follow[w*64+b];for(int q=0;q<W;q++)T[q]|=f[q];}}
                bool any=false;
                auto&mc=match[c];
                for(int w=0;w<W;w++){S[w]=T[w]&mc[w];if(S[w])any=true;}
                if(!any){alive=false;break;}
            }
            bool ok=false;
            if(alive){
                for(int w=0;w<W;w++)if(S[w]&R.last[w]){ok=true;break;}
                if(!ok&&R.nul&&(S[0]&1))ok=true;
            }
            out+=ok?"YES\n":"NO\n";
        }
    }
    fwrite(out.data(),1,out.size(),stdout);
    return 0;
}
```