The program keeps the tree as a vector of nodes. Freed slots are reused, so the node count stays near the 50,000 live-entry limit. Each node stores its children in a `std::map`, which keeps them in byte order for `ls` and `find`.

- **Resolution:** one `resolve` function walks the components and returns one of three results: an existing entry, a new path (parent directory plus new name), or an error. Each command then applies its own rule for new paths and trailing slashes.
- **`du`:** every directory stores the total size of the files below it. Any change (resize, create, remove, move, copy) adds the difference to the parent and every ancestor up to `/`. This takes at most 100 steps because of the depth limit, so `du` answers immediately.
- **Working directory:** it is kept as a node index, not a string, so `mv` of it or an ancestor does not change it. `pwd` rebuilds the path by walking up the parents.
- **Error order:** checks run as specified: unknown command, then argument count, then path and size validity, then the command's own steps.

```cpp
#include <bits/stdc++.h>
using namespace std;

struct Node{ string name; bool dir; long long size; int parent; map<string,int> ch; };
vector<Node> nodes; vector<int> freel; int cwd=0;
string out;

int alloc(){ int id; if(!freel.empty()){id=freel.back();freel.pop_back();nodes[id].ch.clear();} else {nodes.push_back(Node());id=nodes.size()-1;} return id; }
void addSize(int d,long long delta){ while(true){ nodes[d].size+=delta; if(d==0)break; d=nodes[d].parent; } }
void freeSub(int id){ for(auto&p:nodes[id].ch) freeSub(p.second); nodes[id].ch.clear(); freel.push_back(id); }
void removeNode(int id){ int p=nodes[id].parent; addSize(p,-nodes[id].size); nodes[p].ch.erase(nodes[id].name); freeSub(id); }
int create(int parent,const string&name,bool dir,long long size){ int id=alloc(); nodes[id].name=name; nodes[id].dir=dir; nodes[id].size=size; nodes[id].parent=parent; nodes[parent].ch[name]=id; if(size) addSize(parent,size); return id; }
int copyRec(int src,int parent,const string&name){ int id=alloc(); nodes[id].name=name; nodes[id].dir=nodes[src].dir; nodes[id].size=nodes[src].size; nodes[id].parent=parent; nodes[parent].ch[name]=id;
    vector<pair<string,int>> kids(nodes[src].ch.begin(),nodes[src].ch.end());
    for(auto&k:kids) copyRec(k.second,id,k.first); return id; }

bool isName(const string&s){ if(s.empty()||s.size()>32) return false; if(s[0]=='-')return false; if(s=="."||s=="..")return false;
    for(char c:s){ if(!(isalnum((unsigned char)c)||c=='.'||c=='_'||c=='-')) return false;} return true; }
struct P{ bool abs,trailing,valid; vector<string> comps; };
P parseP(const string&s){ P p; p.abs=s[0]=='/'; p.trailing=s.back()=='/'; p.valid=true; string cur; for(size_t i=0;i<=s.size();i++){ if(i==s.size()||s[i]=='/'){ if(!cur.empty()){ if(!(cur=="."||cur==".."||isName(cur))) p.valid=false; p.comps.push_back(cur);} cur.clear(); } else cur+=s[i]; } return p; }
struct R{ int kind; int node; string name; string err; };
const string NOTDIR="not a directory", NOSUCH="no such file or directory";
R resolve(const P&p,bool allowNew){ int cur=p.abs?0:cwd; R r; for(size_t i=0;i<p.comps.size();i++){ const string&c=p.comps[i];
        if(!nodes[cur].dir){ r.kind=2; r.err=NOTDIR; return r; }
        if(c==".") continue; if(c==".."){ cur=cur==0?0:nodes[cur].parent; continue; }
        auto it=nodes[cur].ch.find(c); if(it==nodes[cur].ch.end()){ if(allowNew&&i+1==p.comps.size()){ r.kind=1; r.node=cur; r.name=c; return r;} r.kind=2; r.err=NOSUCH; return r; }
        cur=it->second; }
    if(p.trailing&&!nodes[cur].dir){ r.kind=2; r.err=NOTDIR; return r; }
    r.kind=0; r.node=cur; return r; }
string absPath(int id){ if(id==0) return "/"; vector<string> v; while(id!=0){ v.push_back(nodes[id].name); id=nodes[id].parent; } string s; for(int i=v.size()-1;i>=0;i--){ s+="/"; s+=v[i]; } return s; }
void findRec(int id,const string&path){ out+=path; if(id!=0&&nodes[id].dir) out+="/"; out+="\n"; for(auto&k:nodes[id].ch){ string cp=(id==0?string():path)+"/"+k.first; findRec(k.second,cp);} }

int main(){ ios::sync_with_stdio(false); cin.tie(nullptr);
    nodes.reserve(60000); nodes.push_back(Node()); nodes[0].dir=true; nodes[0].size=0; nodes[0].parent=0;
    string line; set<string> known={"pwd","cd","mkdir","touch","rm","mv","cp","ls","du","find"};
    while(getline(cin,line)){ vector<string> t; string cur; for(char c:line){ if(c==' '||c=='\t'||c=='\r'||c=='\n'){ if(!cur.empty()){t.push_back(cur);cur.clear();} } else cur+=c; } if(!cur.empty())t.push_back(cur);
        if(t.empty()) continue; string cmd=t[0]; vector<string> a(t.begin()+1,t.end());
        auto E=[&](const string&r){ out+="error: "+cmd+": "+r+"\n"; };
        if(!known.count(cmd)){ E("unknown command"); continue; }
        bool opt=false;
        if(cmd=="mkdir"&&!a.empty()&&a[0]=="-p"){opt=true;a.erase(a.begin());}
        if((cmd=="rm"||cmd=="cp")&&!a.empty()&&a[0]=="-r"){opt=true;a.erase(a.begin());}
        size_t n=a.size(); bool ok;
        if(cmd=="pwd") ok=n==0; else if(cmd=="cd"||cmd=="mkdir"||cmd=="rm") ok=n==1; else if(cmd=="touch"||cmd=="mv"||cmd=="cp") ok=n==2; else ok=n<=1;
        if(!ok){ E("usage"); continue; }
        if((cmd=="ls"||cmd=="du"||cmd=="find")&&n==0) a.push_back(".");
        vector<P> ps; bool bad=false; long long sz=0;
        for(size_t i=0;i<a.size();i++){ if(cmd=="touch"&&i==1){ const string&s=a[1]; bool g=s.size()>=1&&s.size()<=10; for(char c:s) if(!isdigit((unsigned char)c)) g=false; if(g){ sz=stoll(s); if(sz>1000000000LL) g=false; } if(!g){ E("invalid size"); bad=true; break; } }
            else { P p=parseP(a[i]); if(!p.valid){ E("invalid path"); bad=true; break; } ps.push_back(p); } }
        if(bad) continue;
        if(cmd=="pwd"){ out+=absPath(cwd)+"\n"; }
        else if(cmd=="cd"){ R r=resolve(ps[0],false); if(r.kind==2){E(r.err);continue;} if(!nodes[r.node].dir){E(NOTDIR);continue;} cwd=r.node; }
        else if(cmd=="mkdir"){
            if(opt){ int c=ps[0].abs?0:cwd; for(auto&x:ps[0].comps){ if(x==".")continue; if(x==".."){c=c==0?0:nodes[c].parent;continue;} auto it=nodes[c].ch.find(x); if(it==nodes[c].ch.end()){ c=create(c,x,true,0);} else { if(!nodes[it->second].dir){E(NOTDIR);break;} c=it->second; } } }
            else { R r=resolve(ps[0],true); if(r.kind==2){E(r.err);continue;} if(r.kind==0){E("already exists");continue;} create(r.node,r.name,true,0); }
        }
        else if(cmd=="touch"){ R r=resolve(ps[0],true); if(r.kind==2){E(r.err);continue;} if(r.kind==1){ if(ps[0].trailing){E(NOSUCH);continue;} create(r.node,r.name,false,sz); continue; }
            if(nodes[r.node].dir){E("is a directory");continue;} long long d=sz-nodes[r.node].size; nodes[r.node].size=sz; addSize(nodes[r.node].parent,d); }
        else if(cmd=="rm"){ R r=resolve(ps[0],false); if(r.kind==2){E(r.err);continue;} if(r.kind==1){E(NOSUCH);continue;} int id=r.node;
            if(nodes[id].dir){ if(!opt){E("is a directory");continue;} bool busy=false; int c=cwd; while(true){ if(c==id){busy=true;break;} if(c==0)break; c=nodes[c].parent; } if(busy){E("busy");continue;} }
            removeNode(id); }
        else if(cmd=="mv"||cmd=="cp"){ R r=resolve(ps[0],false); if(r.kind!=0){E(r.kind==2?r.err:NOSUCH);continue;} int src=r.node;
            if(cmd=="cp"&&!opt&&nodes[src].dir){E("is a directory");continue;}
            R d=resolve(ps[1],true); if(d.kind==2){E(d.err);continue;} int T; string N;
            if(d.kind==1){ if(ps[1].trailing){E(NOSUCH);continue;} T=d.node; N=d.name; }
            else if(nodes[d.node].dir){ T=d.node; N=nodes[src].name; } else { T=nodes[d.node].parent; N=nodes[d.node].name; }
            if(nodes[src].dir){ bool own=false; int c=T; while(true){ if(c==src){own=true;break;} if(c==0)break; c=nodes[c].parent; } if(own){E("into own subtree");continue;} }
            auto it=nodes[T].ch.find(N); if(it!=nodes[T].ch.end()){ int e=it->second; if(e==src) continue; if(nodes[e].dir||nodes[src].dir){E("already exists");continue;} removeNode(e); }
            if(cmd=="mv"){ int op=nodes[src].parent; long long s=nodes[src].size; addSize(op,-s); nodes[op].ch.erase(nodes[src].name); nodes[src].name=N; nodes[src].parent=T; nodes[T].ch[N]=src; addSize(T,s); }
            else { long long s=nodes[src].size; copyRec(src,T,N); addSize(T,s); }
        }
        else { R r=resolve(ps[0],false); if(r.kind!=0){E(r.kind==2?r.err:NOSUCH);continue;} int id=r.node;
            if(cmd=="ls"){ if(nodes[id].dir){ for(auto&k:nodes[id].ch){ out+=k.first; if(nodes[k.second].dir) out+="/\n"; else out+=" "+to_string(nodes[k.second].size)+"\n"; } } else out+=nodes[id].name+" "+to_string(nodes[id].size)+"\n"; }
            else if(cmd=="du"){ out+=to_string(nodes[id].size)+"\n"; }
            else findRec(id,absPath(id));
        }
    }
    cout<<out; return 0; }
```