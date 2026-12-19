The program keeps the file system as an explicit tree. Each entry stores a flag for directory or file, its name, its parent, and a sorted `map` of children. A free list lets slots be reused after removals.

**Directory totals for `du`**
- Every entry also stores the total size of its subtree.
- When a file is created, resized or removed, the change is added to every ancestor. Depth is at most 100, so this is cheap.
- `mv` and `cp` update the totals the same way.
- `du` then just prints the stored total.

**Path resolution**
- One `resolve` function has three modes: no new path allowed, new path allowed without a trailing `/`, and new path allowed with a trailing `/` (used only by `mkdir`).
- It walks the real tree, so `..` and `.` on a file give `not a directory`.
- `missing/..` gives `no such file or directory`.

**Command checks**
Each command applies the checks in the order the statement gives:
1. Unknown command.
2. Option recognition (only as the first argument) and argument count.
3. Path and size validation, left to right.
4. The command's own steps.

**Commands with special rules**
- `mkdir -p` creates directories one at a time and keeps them even if a later component fails.
- `rm -r` reports `busy` if the target is the working directory or one of its ancestors.
- `mv` and `cp` work out the target directory T and name N from DST.
- Before changing anything, `mv` and `cp` check for moving into the source's own subtree, the "same entry" no-op, `already exists`, and file replacement.
- `cp -r` makes a full deep copy, so the copy and the original are independent.

**Output**
- `ls` and `find` iterate the sorted child maps, so names come out in byte order.
- `find` builds absolute paths while walking down the tree.
- All output is collected in one buffer and written at the end.

```cpp
#include <bits/stdc++.h>
using namespace std;

struct Node{bool dir; long long sum; int par; string name; map<string,int> ch;};
vector<Node> nd; vector<int> freeL; int wd=0;
string out;

int newNode(bool dir,const string&name,long long sz){
    int id;
    if(!freeL.empty()){id=freeL.back();freeL.pop_back();}
    else {id=nd.size();nd.emplace_back();}
    nd[id].dir=dir;nd[id].sum=dir?0:sz;nd[id].par=-1;nd[id].name=name;nd[id].ch.clear();
    return id;
}
void addSum(int x,long long d){while(true){nd[x].sum+=d;if(x==0)break;x=nd[x].par;}}
void attach(int c,int p){nd[p].ch[nd[c].name]=c;nd[c].par=p;addSum(p,nd[c].sum);}
void detach(int c){int p=nd[c].par;nd[p].ch.erase(nd[c].name);addSum(p,-nd[c].sum);nd[c].par=-1;}
void freeTree(int c){for(auto&kv:nd[c].ch)freeTree(kv.second);nd[c].ch.clear();freeL.push_back(c);}
int copyTree(int s,const string&name){
    int id=newNode(nd[s].dir,name,nd[s].sum);
    nd[id].sum=nd[s].sum;
    vector<pair<string,int>> kids(nd[s].ch.begin(),nd[s].ch.end());
    for(auto&kv:kids){int c=copyTree(kv.second,kv.first);nd[c].par=id;nd[id].ch[kv.first]=c;}
    return id;
}
bool isName(const string&s){
    if(s.empty()||s.size()>32)return false;
    if(s=="."||s=="..")return false;
    if(s[0]=='-')return false;
    for(char c:s){if(!(isalnum((unsigned char)c)||c=='.'||c=='_'||c=='-'))return false;}
    return true;
}
vector<string> splitP(const string&p){
    vector<string> r;string cur;
    for(char c:p){if(c=='/'){if(!cur.empty())r.push_back(cur);cur.clear();}else cur+=c;}
    if(!cur.empty())r.push_back(cur);
    return r;
}
bool validPath(const string&p){
    for(auto&c:splitP(p)) if(!(c=="."||c==".."||isName(c)))return false;
    return true;
}
const int OK=0,NOTDIR=1,NOSUCH=2;
struct Res{int err=0;int node=-1;bool isNew=false;int parent=-1;string newName;};
Res resolve(const string&p,int mode){
    Res r;auto comps=splitP(p);bool trailing=p.back()=='/';
    int cur=(p[0]=='/')?0:wd;
    for(size_t i=0;i<comps.size();i++){
        if(!nd[cur].dir){r.err=NOTDIR;return r;}
        const string&c=comps[i];
        if(c==".")continue;
        if(c==".."){if(cur!=0)cur=nd[cur].par;continue;}
        auto it=nd[cur].ch.find(c);
        if(it==nd[cur].ch.end()){
            if(i+1==comps.size()&&mode>0&&!(trailing&&mode==1)){
                r.isNew=true;r.parent=cur;r.newName=c;return r;
            }
            r.err=NOSUCH;return r;
        }
        cur=it->second;
    }
    if(trailing&&!nd[cur].dir){r.err=NOTDIR;return r;}
    r.node=cur;return r;
}
string absPath(int n){
    if(n==0)return "/";
    vector<string> parts;
    while(n!=0){parts.push_back(nd[n].name);n=nd[n].par;}
    string s;
    for(int i=parts.size()-1;i>=0;i--){s+='/';s+=parts[i];}
    return s;
}
void fnd(int n,string&path){
    if(n==0)out+="/\n";
    else{out+=path;if(nd[n].dir)out+='/';out+='\n';}
    size_t L=path.size();
    for(auto&kv:nd[n].ch){
        path+='/';path+=kv.first;
        fnd(kv.second,path);
        path.resize(L);
    }
}
int main(){
    ios::sync_with_stdio(false);cin.tie(nullptr);
    newNode(true,"",0);nd[0].par=0;
    set<string> known={"pwd","cd","mkdir","touch","rm","mv","cp","ls","du","find"};
    string line;
    while(getline(cin,line)){
        vector<string> tok;string cur;
        for(char c:line){if(c==' '||c=='\t'||c=='\r'){if(!cur.empty())tok.push_back(cur);cur.clear();}else cur+=c;}
        if(!cur.empty())tok.push_back(cur);
        if(tok.empty())continue;
        string cmd=tok[0];
        vector<string> a(tok.begin()+1,tok.end());
        auto err=[&](const string&r){out+="error: "+cmd+": "+r+"\n";};
        if(!known.count(cmd)){err("unknown command");continue;}
        bool opt=false;
        if(!a.empty()){
            if((cmd=="mkdir"&&a[0]=="-p")||((cmd=="rm"||cmd=="cp")&&a[0]=="-r")){opt=true;a.erase(a.begin());}
        }
        int n=a.size();bool okc;
        if(cmd=="pwd")okc=n==0;
        else if(cmd=="cd"||cmd=="mkdir"||cmd=="rm")okc=n==1;
        else if(cmd=="touch"||cmd=="mv"||cmd=="cp")okc=n==2;
        else okc=n<=1;
        if(!okc){err("usage");continue;}
        bool bad=false;long long sz=0;
        for(int i=0;i<n;i++){
            if(cmd=="touch"&&i==1){
                const string&s=a[1];
                bool g=!s.empty()&&s.size()<=10;
                for(char c:s)if(!isdigit((unsigned char)c))g=false;
                if(g){sz=stoll(s);if(sz>1000000000LL)g=false;}
                if(!g){err("invalid size");bad=true;break;}
            } else if(!validPath(a[i])){err("invalid path");bad=true;break;}
        }
        if(bad)continue;
        auto rerr=[&](int e){err(e==NOTDIR?"not a directory":"no such file or directory");};
        if(cmd=="pwd"){out+=absPath(wd)+"\n";}
        else if(cmd=="cd"){
            Res r=resolve(a[0],0);
            if(r.err){rerr(r.err);continue;}
            if(!nd[r.node].dir){err("not a directory");continue;}
            wd=r.node;
        }
        else if(cmd=="mkdir"&&!opt){
            Res r=resolve(a[0],2);
            if(r.err){rerr(r.err);continue;}
            if(!r.isNew){err("already exists");continue;}
            int id=newNode(true,r.newName,0);attach(id,r.parent);
        }
        else if(cmd=="mkdir"){
            auto comps=splitP(a[0]);int c=(a[0][0]=='/')?0:wd;
            for(auto&s:comps){
                if(s==".")continue;
                if(s==".."){if(c!=0)c=nd[c].par;continue;}
                auto it=nd[c].ch.find(s);
                if(it==nd[c].ch.end()){int id=newNode(true,s,0);attach(id,c);c=id;}
                else{
                    if(!nd[it->second].dir){err("not a directory");bad=true;break;}
                    c=it->second;
                }
            }
        }
        else if(cmd=="touch"){
            Res r=resolve(a[0],1);
            if(r.err){rerr(r.err);continue;}
            if(r.isNew){int id=newNode(false,r.newName,sz);attach(id,r.parent);}
            else{
                int x=r.node;
                if(nd[x].dir){err("is a directory");continue;}
                long long d=sz-nd[x].sum;
                nd[x].sum=sz;addSum(nd[x].par,d);
            }
        }
        else if(cmd=="rm"){
            Res r=resolve(a[0],0);
            if(r.err){rerr(r.err);continue;}
            int x=r.node;
            if(nd[x].dir){
                if(!opt){err("is a directory");continue;}
                bool busy=false;int y=wd;
                while(true){if(y==x){busy=true;break;}if(y==0)break;y=nd[y].par;}
                if(busy){err("busy");continue;}
            }
            detach(x);freeTree(x);
        }
        else if(cmd=="mv"||cmd=="cp"){
            Res rs=resolve(a[0],0);
            if(rs.err){rerr(rs.err);continue;}
            int S=rs.node;
            if(cmd=="cp"&&!opt&&nd[S].dir){err("is a directory");continue;}
            Res rd=resolve(a[1],1);
            if(rd.err){rerr(rd.err);continue;}
            int T;string N;
            if(rd.isNew){T=rd.parent;N=rd.newName;}
            else if(nd[rd.node].dir){T=rd.node;N=nd[S].name;}
            else{T=nd[rd.node].par;N=nd[rd.node].name;}
            if(nd[S].dir){
                bool own=false;int y=T;
                while(true){if(y==S){own=true;break;}if(y==0)break;y=nd[y].par;}
                if(own){err("into own subtree");continue;}
            }
            auto it=nd[T].ch.find(N);
            if(it!=nd[T].ch.end()){
                int E=it->second;
                if(E==S)continue;
                if(nd[E].dir||nd[S].dir){err("already exists");continue;}
                detach(E);freeTree(E);
            }
            if(cmd=="mv"){
                detach(S);nd[S].name=N;attach(S,T);
            } else {
                int c=copyTree(S,N);attach(c,T);
            }
        }
        else{
            string p=n?a[0]:".";
            Res r=resolve(p,0);
            if(r.err){rerr(r.err);continue;}
            int x=r.node;
            if(cmd=="ls"){
                if(nd[x].dir){
                    for(auto&kv:nd[x].ch){
                        int c=kv.second;
                        if(nd[c].dir)out+=kv.first+"/\n";
                        else out+=kv.first+" "+to_string(nd[c].sum)+"\n";
                    }
                } else out+=nd[x].name+" "+to_string(nd[x].sum)+"\n";
            } else if(cmd=="du"){
                out+=to_string(nd[x].sum)+"\n";
            } else {
                string path=(x==0)?"":absPath(x);
                fnd(x,path);
            }
        }
    }
    fwrite(out.data(),1,out.size(),stdout);
    return 0;
}
```