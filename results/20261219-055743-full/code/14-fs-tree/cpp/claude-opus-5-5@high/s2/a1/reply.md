The program keeps the file system as a tree of nodes and checks each command in the order the statement gives.

**Data structure.** Each node stores:
- its parent, name, and whether it is a directory;
- its size (for files) and the total size of all files below it;
- its children in a `std::map`, so they are always in byte order of their names.

Node slots of removed entries are reused through a free list.

**Keeping `du` fast.** Every change to a file size, and every attach or detach of a subtree, adds the change to all ancestors. Since no entry is more than 100 levels deep, each update is cheap, and `du` just reads the stored total.

**Path resolution.** One function walks the components from `/` or from the working directory. It returns one of three results:
- an existing entry;
- a *new path* (a parent directory plus a new name), only when the caller allows it;
- an error.

A new path ending in `/` is accepted only by `mkdir`; for every other command it becomes `no such file or directory`.

**Order of checks.** For every command:
1. Unknown command name.
2. Recognize the option, but only as the first argument.
3. Check the argument count (`usage`).
4. Check that path arguments are valid and that the `touch` size is valid.
5. Run the command's own steps.

**`mv` and `cp`.**
1. Find the target directory T and target name N.
2. Check "into own subtree" by walking up from T.
3. If T already has an entry N: it is SRC itself (do nothing), `already exists`, or a file to be replaced.
4. `mv` detaches SRC and re-attaches it under T, so the working directory stays the same entry even if it moves.
5. `cp` builds an independent copy of the subtree and attaches it.

```cpp
#include <bits/stdc++.h>
using namespace std;

vector<int> par_;
vector<string> nm;
vector<char> isDir;
vector<long long> sz, sum_;
vector<map<string,int>> ch;
vector<int> freeList;
int cwd=0;
string out;

int newNode(){
    int id;
    if(!freeList.empty()){id=freeList.back();freeList.pop_back();}
    else{id=par_.size();par_.push_back(-1);nm.push_back("");isDir.push_back(0);sz.push_back(0);sum_.push_back(0);ch.emplace_back();}
    par_[id]=-1;nm[id].clear();isDir[id]=0;sz[id]=0;sum_[id]=0;ch[id].clear();
    return id;
}
void addUp(int p,long long d){while(p!=-1){sum_[p]+=d;p=par_[p];}}
void detach(int n){int p=par_[n];ch[p].erase(nm[n]);addUp(p,-sum_[n]);par_[n]=-1;}
void attach(int n,int p,const string&name){nm[n]=name;par_[n]=p;ch[p][name]=n;addUp(p,sum_[n]);}
void freeTree(int n){for(auto&kv:ch[n])freeTree(kv.second);ch[n].clear();freeList.push_back(n);}
int cloneTree(int s){
    int id=newNode();
    isDir[id]=isDir[s];sz[id]=sz[s];sum_[id]=sum_[s];nm[id]=nm[s];
    for(auto&kv:ch[s]){int c=cloneTree(kv.second);par_[c]=id;ch[id][kv.first]=c;}
    return id;
}
bool ancOrSelf(int a,int b){while(b!=-1){if(b==a)return true;b=par_[b];}return false;}

bool validName(const string&c){
    if(c.empty()||c.size()>32)return false;
    if(c=="."||c=="..")return false;
    if(c[0]=='-')return false;
    for(char x:c){if(!(isalnum((unsigned char)x)||x=='.'||x=='_'||x=='-'))return false;}
    return true;
}
vector<string> splitPath(const string&p){
    vector<string> r;string cur;
    for(char c:p){if(c=='/'){if(!cur.empty())r.push_back(cur);cur.clear();}else cur+=c;}
    if(!cur.empty())r.push_back(cur);
    return r;
}
bool validPath(const string&p){
    for(auto&c:splitPath(p)){if(c=="."||c=="..")continue;if(!validName(c))return false;}
    return true;
}
struct Res{string err;int node=-1;int par=-1;string name;bool isNew=false;};
Res resolve(const string&p,bool allowNew,bool allowNewSlash){
    Res r;auto comps=splitPath(p);bool trailing=p.back()=='/';
    int cur=(p[0]=='/')?0:cwd;
    for(size_t i=0;i<comps.size();i++){
        if(!isDir[cur]){r.err="not a directory";return r;}
        const string&c=comps[i];
        if(c==".")continue;
        if(c==".."){cur=par_[cur]==-1?0:par_[cur];continue;}
        auto it=ch[cur].find(c);
        if(it==ch[cur].end()){
            if(allowNew&&i+1==comps.size()){
                if(trailing&&!allowNewSlash){r.err="no such file or directory";return r;}
                r.isNew=true;r.par=cur;r.name=c;return r;
            }
            r.err="no such file or directory";return r;
        }
        cur=it->second;
    }
    if(trailing&&!isDir[cur]){r.err="not a directory";return r;}
    r.node=cur;return r;
}
string absPath(int n){
    if(n==0)return "/";
    vector<string> parts;while(n!=0){parts.push_back(nm[n]);n=par_[n];}
    string s;for(int i=parts.size()-1;i>=0;i--){s+="/";s+=parts[i];}
    return s;
}
void findRec(int n,string&path){
    if(n==0)out+="/\n";
    else{out+=path;if(isDir[n])out+="/";out+="\n";}
    for(auto&kv:ch[n]){
        size_t L=path.size();
        path+="/";path+=kv.first;
        findRec(kv.second,path);
        path.resize(L);
    }
}

int main(){
    ios::sync_with_stdio(false);cin.tie(nullptr);
    int root=newNode();isDir[root]=1;(void)root;
    set<string> known={"pwd","cd","mkdir","touch","rm","mv","cp","ls","du","find"};
    string line;
    while(getline(cin,line)){
        if(!line.empty()&&line.back()=='\r')line.pop_back();
        vector<string> tok;string cur;
        for(char c:line){if(c==' '||c=='\t'){if(!cur.empty())tok.push_back(cur);cur.clear();}else cur+=c;}
        if(!cur.empty())tok.push_back(cur);
        if(tok.empty())continue;
        string cmd=tok[0];
        vector<string> args(tok.begin()+1,tok.end());
        auto err=[&](const string&r){out+="error: "+cmd+": "+r+"\n";};
        if(!known.count(cmd)){err("unknown command");continue;}
        bool opt=false;
        if(cmd=="mkdir"&&!args.empty()&&args[0]=="-p"){opt=true;args.erase(args.begin());}
        else if((cmd=="rm"||cmd=="cp")&&!args.empty()&&args[0]=="-r"){opt=true;args.erase(args.begin());}
        size_t n=args.size();bool ok;
        if(cmd=="pwd")ok=n==0;
        else if(cmd=="cd"||cmd=="mkdir"||cmd=="rm")ok=n==1;
        else if(cmd=="touch"||cmd=="mv"||cmd=="cp")ok=n==2;
        else ok=n<=1;
        if(!ok){err("usage");continue;}
        // validate
        bool bad=false;
        size_t npaths=(cmd=="touch")?1:n;
        for(size_t i=0;i<npaths;i++)if(!validPath(args[i])){err("invalid path");bad=true;break;}
        if(bad)continue;
        long long sizeVal=0;
        if(cmd=="touch"){
            const string&s=args[1];
            bool good=s.size()>=1&&s.size()<=10;
            for(char c:s)if(!isdigit((unsigned char)c))good=false;
            if(good){sizeVal=stoll(s);if(sizeVal>1000000000LL)good=false;}
            if(!good){err("invalid size");continue;}
        }
        if(cmd=="pwd"){out+=absPath(cwd)+"\n";}
        else if(cmd=="cd"){
            Res r=resolve(args[0],false,false);
            if(!r.err.empty()){err(r.err);continue;}
            if(!isDir[r.node]){err("not a directory");continue;}
            cwd=r.node;
        }
        else if(cmd=="mkdir"){
            if(!opt){
                Res r=resolve(args[0],true,true);
                if(!r.err.empty()){err(r.err);continue;}
                if(!r.isNew){err("already exists");continue;}
                int d=newNode();isDir[d]=1;attach(d,r.par,r.name);
            }else{
                const string&p=args[0];auto comps=splitPath(p);
                int c=(p[0]=='/')?0:cwd;
                for(auto&x:comps){
                    if(x==".")continue;
                    if(x==".."){c=par_[c]==-1?0:par_[c];continue;}
                    auto it=ch[c].find(x);
                    if(it==ch[c].end()){int d=newNode();isDir[d]=1;attach(d,c,x);c=d;}
                    else if(!isDir[it->second]){err("not a directory");bad=true;break;}
                    else c=it->second;
                }
            }
        }
        else if(cmd=="touch"){
            Res r=resolve(args[0],true,false);
            if(!r.err.empty()){err(r.err);continue;}
            if(r.isNew){int f=newNode();isDir[f]=0;sz[f]=sizeVal;sum_[f]=sizeVal;attach(f,r.par,r.name);}
            else{
                if(isDir[r.node]){err("is a directory");continue;}
                long long d=sizeVal-sz[r.node];sz[r.node]=sizeVal;sum_[r.node]=sizeVal;addUp(par_[r.node],d);
            }
        }
        else if(cmd=="rm"){
            Res r=resolve(args[0],false,false);
            if(!r.err.empty()){err(r.err);continue;}
            int x=r.node;
            if(isDir[x]){
                if(!opt){err("is a directory");continue;}
                if(ancOrSelf(x,cwd)){err("busy");continue;}
            }
            detach(x);freeTree(x);
        }
        else if(cmd=="mv"||cmd=="cp"){
            Res rs=resolve(args[0],false,false);
            if(!rs.err.empty()){err(rs.err);continue;}
            int s=rs.node;
            if(cmd=="cp"&&!opt&&isDir[s]){err("is a directory");continue;}
            Res rd=resolve(args[1],true,false);
            if(!rd.err.empty()){err(rd.err);continue;}
            int T;string N;
            if(rd.isNew){T=rd.par;N=rd.name;}
            else if(isDir[rd.node]){T=rd.node;N=nm[s];}
            else{T=par_[rd.node];N=nm[rd.node];}
            if(isDir[s]&&ancOrSelf(s,T)){err("into own subtree");continue;}
            auto it=ch[T].find(N);
            if(it!=ch[T].end()){
                int e=it->second;
                if(e==s)continue;
                if(isDir[e]||isDir[s]){err("already exists");continue;}
                detach(e);freeTree(e);
            }
            if(cmd=="mv"){detach(s);attach(s,T,N);}
            else{int c=cloneTree(s);par_[c]=-1;attach(c,T,N);}
        }
        else if(cmd=="ls"){
            string p=n?args[0]:".";
            Res r=resolve(p,false,false);
            if(!r.err.empty()){err(r.err);continue;}
            int x=r.node;
            if(isDir[x]){
                for(auto&kv:ch[x]){
                    if(isDir[kv.second])out+=kv.first+"/\n";
                    else out+=kv.first+" "+to_string(sz[kv.second])+"\n";
                }
            }else out+=nm[x]+" "+to_string(sz[x])+"\n";
        }
        else if(cmd=="du"){
            string p=n?args[0]:".";
            Res r=resolve(p,false,false);
            if(!r.err.empty()){err(r.err);continue;}
            out+=to_string(sum_[r.node])+"\n";
        }
        else if(cmd=="find"){
            string p=n?args[0]:".";
            Res r=resolve(p,false,false);
            if(!r.err.empty()){err(r.err);continue;}
            string path=(r.node==0)?"":absPath(r.node);
            findRec(r.node,path);
        }
        if(out.size()>(1<<22)){fwrite(out.data(),1,out.size(),stdout);out.clear();}
    }
    fwrite(out.data(),1,out.size(),stdout);
    return 0;
}
```