The approach is to parse the pattern into a syntax tree, build a Glushkov (position) automaton, and simulate it with bitsets.

**Parsing.** A recursive-descent parser follows the grammar and rejects invalid patterns:
- unbalanced parentheses;
- a quantifier with nothing to repeat;
- a malformed or out-of-range `{m,n}`;
- a stray `}` or `]`;
- a bad escape or a trailing `\`;
- an empty or unterminated class, or a reversed range.

Every literal, escape, dot and class becomes a set of allowed characters, stored as a 128-bit mask.

**Glushkov construction.** Quantifiers are expanded on the fly using the rewriting from the statement:
- `X{m,n}` becomes m copies of `X` followed by n−m optional copies;
- `X{m,}` becomes m copies followed by `X*`;
- `X+` becomes `X X*`.

Each expanded character set gets its own position, so there are at most 1000 positions. For every subexpression the builder computes:
- whether it matches the empty string;
- its `first` and `last` position sets;
- the `follow` set of each position, kept in a global table.

Combination rules:
- **Concatenation `AB`:** every position in `last(A)` gets `first(B)` added to its follow set.
- **Star `X*`:** every position in `last(X)` gets `first(X)` added to its follow set.

The total number of expanded nodes is capped at 5000 by the limits, so building is cheap.

**Matching.** The current state is the set of positions that could have consumed the last character. For each new character, the next state is the union of the follow sets of the active positions, intersected with the positions that accept that character. A subject matches if the final state intersects `last`, or, for an empty subject, if the pattern matches the empty string.

**Cost.** One step costs about size × 16 machine words. With the limit on size × subject length, the total work is about 2M × 1000 / 64 ≈ 31M word operations. Since no backtracking happens, patterns like `(a*)*b` cannot blow up.

```cpp
#include <bits/stdc++.h>
using namespace std;

typedef bitset<1024> BS;
struct Mask { uint64_t w[2]; };
struct Node { int type; Mask m; vector<int> ch; int mn, mx; }; // 0 charset,1 concat,2 alt,3 repeat
vector<Node> nodes;
string s; size_t P, N; bool bad;
const string ESC = "\\.[]()|*+?{}^-";

int newNode(int t){ nodes.push_back(Node()); nodes.back().type=t; nodes.back().m.w[0]=nodes.back().m.w[1]=0; return nodes.size()-1; }
void setBit(Mask&m,int c){ m.w[c>>6]|=1ULL<<(c&63); }

int parseRegex();
int readClassChar(){
    if(P>=N){bad=true;return 0;}
    char c=s[P];
    if(c=='\\'){
        if(P+1>=N||ESC.find(s[P+1])==string::npos){bad=true;return 0;}
        P+=2; return (unsigned char)s[P-1];
    }
    P++; return (unsigned char)c;
}
bool parseNum(int &v){
    if(P>=N||!isdigit((unsigned char)s[P])) return false;
    long long x=0;
    while(P<N&&isdigit((unsigned char)s[P])){ x=min(x*10+(s[P]-'0'),1000LL); P++; }
    v=(int)x; return true;
}
int parseAtom(){
    char c=s[P];
    if(c=='('){
        P++; int r=parseRegex(); if(bad) return 0;
        if(P>=N||s[P]!=')'){bad=true;return 0;}
        P++; return r;
    }
    if(c=='*'||c=='+'||c=='?'||c=='{'||c==']'||c=='}'){bad=true;return 0;}
    int id=newNode(0);
    Mask m; m.w[0]=m.w[1]=0;
    if(c=='.'){ for(int i=0;i<128;i++) setBit(m,i); P++; }
    else if(c=='\\'){
        if(P+1>=N||ESC.find(s[P+1])==string::npos){bad=true;return 0;}
        setBit(m,(unsigned char)s[P+1]); P+=2;
    } else if(c=='['){
        P++; bool neg=false;
        if(P<N&&s[P]=='^'){neg=true;P++;}
        int items=0;
        while(true){
            if(P>=N){bad=true;return 0;}
            if(s[P]==']'){ if(items==0){bad=true;return 0;} P++; break; }
            int x=readClassChar(); if(bad) return 0;
            if(P<N&&s[P]=='-'&&P+1<N&&s[P+1]!=']'){
                P++; int y=readClassChar(); if(bad) return 0;
                if(x>y){bad=true;return 0;}
                for(int i=x;i<=y;i++) setBit(m,i);
            } else setBit(m,x);
            items++;
        }
        if(neg){ m.w[0]=~m.w[0]; m.w[1]=~m.w[1]; }
    } else { setBit(m,(unsigned char)c); P++; }
    nodes[id].m=m;
    return id;
}
int parsePiece(){
    int a=parseAtom(); if(bad) return 0;
    while(P<N){
        char c=s[P]; int mn,mx;
        if(c=='*'){mn=0;mx=-1;P++;}
        else if(c=='+'){mn=1;mx=-1;P++;}
        else if(c=='?'){mn=0;mx=1;P++;}
        else if(c=='{'){
            P++;
            if(!parseNum(mn)){bad=true;return 0;}
            if(P>=N){bad=true;return 0;}
            if(s[P]=='}'){P++;mx=mn;}
            else if(s[P]==','){
                P++;
                if(P<N&&s[P]=='}'){P++;mx=-1;}
                else{
                    if(!parseNum(mx)){bad=true;return 0;}
                    if(P>=N||s[P]!='}'){bad=true;return 0;}
                    P++;
                    if(mx>100||mn>mx){bad=true;return 0;}
                }
            } else {bad=true;return 0;}
            if(mn>100){bad=true;return 0;}
        } else break;
        int r=newNode(3); nodes[r].ch.push_back(a); nodes[r].mn=mn; nodes[r].mx=mx; a=r;
    }
    return a;
}
int parseBranch(){
    int id=newNode(1);
    while(!bad&&P<N&&s[P]!='|'&&s[P]!=')'){
        int x=parsePiece(); if(bad) return 0;
        nodes[id].ch.push_back(x);
    }
    return id;
}
int parseRegex(){
    int id=newNode(2);
    int b=parseBranch(); if(bad) return 0;
    nodes[id].ch.push_back(b);
    while(!bad&&P<N&&s[P]=='|'){ P++; b=parseBranch(); if(bad) return 0; nodes[id].ch.push_back(b); }
    return id;
}

struct Info{ bool nul; BS first,last; };
vector<BS> follow; vector<Mask> posMask;

void concatInto(Info&A,const Info&B){
    for(size_t p=A.last._Find_first();p<A.last.size();p=A.last._Find_next(p)) follow[p]|=B.first;
    if(A.nul) A.first|=B.first;
    if(B.nul) A.last|=B.last; else A.last=B.last;
    A.nul=A.nul&&B.nul;
}
Info build(int id){
    Node &nd=nodes[id];
    Info R; R.nul=true;
    if(nd.type==0){
        int p=posMask.size(); posMask.push_back(nd.m); follow.push_back(BS());
        R.nul=false; R.first.set(p); R.last.set(p); return R;
    }
    if(nd.type==1){
        for(int c:nodes[id].ch){ Info B=build(c); concatInto(R,B); }
        return R;
    }
    if(nd.type==2){
        R.nul=false;
        for(int c:nodes[id].ch){ Info B=build(c); R.nul|=B.nul; R.first|=B.first; R.last|=B.last; }
        return R;
    }
    int child=nd.ch[0], mn=nd.mn, mx=nd.mx;
    for(int i=0;i<mn;i++){ Info B=build(child); concatInto(R,B); }
    if(mx==-1){
        Info B=build(child);
        for(size_t p=B.last._Find_first();p<B.last.size();p=B.last._Find_next(p)) follow[p]|=B.first;
        B.nul=true; concatInto(R,B);
    } else {
        for(int i=mn;i<mx;i++){ Info B=build(child); B.nul=true; concatInto(R,B); }
    }
    return R;
}

int main(){
    ios::sync_with_stdio(false); cin.tie(nullptr);
    string out; string line;
    auto gl=[&](string&l)->bool{ if(!getline(cin,l)) return false; if(!l.empty()&&l.back()=='\r') l.pop_back(); return true; };
    while(gl(s)){
        string kl; if(!gl(kl)) break;
        int k=atoi(kl.c_str());
        nodes.clear(); P=0; N=s.size(); bad=false;
        int root=parseRegex();
        if(!bad&&P<N) bad=true;
        if(bad){
            out+="INVALID\n";
            for(int i=0;i<k;i++) gl(line);
            continue;
        }
        follow.clear(); posMask.clear();
        Info I=build(root);
        int np=posMask.size();
        vector<BS> D(128);
        for(int p=0;p<np;p++) for(int c=0;c<128;c++) if(posMask[p].w[c>>6]>>(c&63)&1) D[c].set(p);
        for(int i=0;i<k;i++){
            gl(line);
            bool ok;
            if(line.empty()) ok=I.nul;
            else{
                BS S=I.first&D[(unsigned char)line[0]&127];
                for(size_t j=1;j<line.size()&&S.any();j++){
                    BS Nx;
                    for(size_t p=S._Find_first();p<S.size();p=S._Find_next(p)) Nx|=follow[p];
                    Nx&=D[(unsigned char)line[j]&127];
                    S=Nx;
                }
                ok=(S&I.last).any();
            }
            out+=ok?"YES\n":"NO\n";
        }
    }
    fwrite(out.data(),1,out.size(),stdout);
    return 0;
}
```