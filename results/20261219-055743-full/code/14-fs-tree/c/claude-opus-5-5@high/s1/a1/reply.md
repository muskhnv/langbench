The program keeps the whole tree in an indexed table of entries:

- **Lookup:** a hash table keyed by (parent, name) finds a child in about constant time.
- **Children:** each directory keeps a doubly linked list of its children, so removal is O(1).
- **Sizes:** each directory caches the total size of the files below it. Any change is added along the ancestor chain, which is at most 100 levels deep, so `du` costs O(1).
- **Ordering:** children are sorted by name only when `ls` or `find` prints them, so sorting work is bounded by the output size.
- **Working directory:** it is stored as an entry index, so `mv` of it or an ancestor does not change it.
- **Checks along the parent chain:** the `into own subtree` and `busy` checks walk up the parent chain.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MAXE 100010
#define HB (1<<17)

typedef struct { char name[33]; char isdir; long long size; int parent, first, next, prev, hnext; } Ent;
static Ent E[MAXE];
static int ht[HB];
static int freel[MAXE], nfree = 0;
static int cwd = 0;

static unsigned hsh(int p, const char *s){ unsigned h = 2166136261u ^ (unsigned)p*2654435761u; while(*s){ h ^= (unsigned char)*s++; h *= 16777619u; } return h & (HB-1); }
static int lookup(int p, const char *name){ unsigned h = hsh(p,name); for(int x=ht[h]; x!=-1; x=E[x].hnext) if(E[x].parent==p && !strcmp(E[x].name,name)) return x; return -1; }
static void hremove(int id){ unsigned h = hsh(E[id].parent,E[id].name); int *pp=&ht[h]; while(*pp!=id) pp=&E[*pp].hnext; *pp=E[id].hnext; }
static void addup(int x, long long d){ while(x!=-1){ E[x].size+=d; x=E[x].parent; } }
static int newent(const char *name, int isdir, long long size){ int id=freel[--nfree]; strcpy(E[id].name,name); E[id].isdir=isdir; E[id].size=size; E[id].parent=-1; E[id].first=-1; E[id].next=E[id].prev=-1; E[id].hnext=-1; return id; }
static void linkto(int id, int p){ E[id].parent=p; unsigned h=hsh(p,E[id].name); E[id].hnext=ht[h]; ht[h]=id; E[id].prev=-1; E[id].next=E[p].first; if(E[p].first!=-1) E[E[p].first].prev=id; E[p].first=id; addup(p,E[id].size); }
static void unlinkent(int id){ int p=E[id].parent; hremove(id); if(E[id].prev!=-1) E[E[id].prev].next=E[id].next; else E[p].first=E[id].next; if(E[id].next!=-1) E[E[id].next].prev=E[id].prev; addup(p,-E[id].size); E[id].parent=-1; }
static void freesub(int id){ int c=E[id].first; while(c!=-1){ int nx=E[c].next; hremove(c); freesub(c); c=nx; } freel[nfree++]=id; }
static int copysub(int src, const char *name){ int n=newent(name,E[src].isdir,E[src].isdir?0:E[src].size); if(E[src].isdir){ for(int c=E[src].first;c!=-1;c=E[c].next){ int cc=copysub(c,E[c].name); linkto(cc,n);} } return n; }

static int validname(const char *s){ int n=strlen(s); if(n<1||n>32) return 0; if(s[0]=='-') return 0; if(!strcmp(s,".")||!strcmp(s,"..")) return 0; for(int i=0;i<n;i++){ char c=s[i]; if(!((c>='A'&&c<='Z')||(c>='a'&&c<='z')||(c>='0'&&c<='9')||c=='.'||c=='_'||c=='-')) return 0; } return 1; }
static char pbuf[8192]; static char *comps[4100]; static int ncomp;
static void split(const char *path){ strcpy(pbuf,path); ncomp=0; char *s=pbuf; while(*s){ while(*s=='/') s++; if(!*s) break; comps[ncomp++]=s; while(*s && *s!='/') s++; if(*s) *s++=0; } }
static int validpath(const char *path){ split(path); for(int i=0;i<ncomp;i++){ if(!strcmp(comps[i],".")||!strcmp(comps[i],"..")) continue; if(!validname(comps[i])) return 0; } return 1; }

enum { R_OK=0, R_NEW=1, R_ENOTDIR=-1, R_ENOENT=-2 };
typedef struct { int id, parent, trailing; char newname[33]; } Res;
static int resolve(const char *path, Res *r){ split(path); int len=strlen(path); r->trailing = path[len-1]=='/'; int cur = path[0]=='/' ? 0 : cwd;
  for(int i=0;i<ncomp;i++){ if(!E[cur].isdir) return R_ENOTDIR; char *c=comps[i]; if(!strcmp(c,".")) continue; if(!strcmp(c,"..")){ if(cur!=0) cur=E[cur].parent; continue; }
    int ch=lookup(cur,c); if(ch==-1){ if(i==ncomp-1){ r->parent=cur; strcpy(r->newname,c); return R_NEW; } return R_ENOENT; } cur=ch; }
  if(r->trailing && !E[cur].isdir) return R_ENOTDIR; r->id=cur; return R_OK; }

static const char *cmdname;
static void err(const char *m){ printf("error: %s: %s\n",cmdname,m); }
static void rerr(int st){ if(st==R_ENOTDIR) err("not a directory"); else err("no such file or directory"); }
static int resolve_existing(const char *p, Res *r){ int st=resolve(p,r); if(st==R_NEW){ err("no such file or directory"); return -1; } if(st<0){ rerr(st); return -1; } return r->id; }

static void abspath(int id, char *out, int *olen){ int st[200]; int n=0; int x=id; while(x!=0){ st[n++]=x; x=E[x].parent; } int l=0; for(int i=n-1;i>=0;i--){ out[l++]='/'; int k=strlen(E[st[i]].name); memcpy(out+l,E[st[i]].name,k); l+=k; } out[l]=0; *olen=l; }

static int cmpn(const void *a, const void *b){ return strcmp(E[*(const int*)a].name, E[*(const int*)b].name); }
static int stk[MAXE*2]; static int top=0;
static char fp[8192];
static void dfs(int id, int len){
  if(id==0) fputs("/\n",stdout); else { fp[len]=0; fputs(fp,stdout); if(E[id].isdir) fputs("/\n",stdout); else putchar('\n'); }
  if(!E[id].isdir) return;
  int base=top; for(int c=E[id].first;c!=-1;c=E[c].next) stk[top++]=c; int n=top-base;
  qsort(stk+base,n,sizeof(int),cmpn);
  for(int i=0;i<n;i++){ int c=stk[base+i]; fp[len]='/'; int k=strlen(E[c].name); memcpy(fp+len+1,E[c].name,k); dfs(c,len+1+k); }
  top=base; }

static char line[1<<16];
int main(void){
  for(int i=0;i<HB;i++) ht[i]=-1;
  for(int i=MAXE-1;i>=1;i--) freel[nfree++]=i;
  strcpy(E[0].name,""); E[0].isdir=1; E[0].size=0; E[0].parent=-1; E[0].first=-1; E[0].hnext=-1;
  static const char *cmds[]={"pwd","cd","mkdir","touch","rm","mv","cp","ls","du","find"};
  while(fgets(line,sizeof line,stdin)){
    char *tok[4100]; int nt=0; char *s=line;
    while(*s){ while(*s==' '||*s=='\t'||*s=='\n'||*s=='\r') s++; if(!*s) break; tok[nt++]=s; while(*s && *s!=' '&&*s!='\t'&&*s!='\n'&&*s!='\r') s++; if(*s) *s++=0; }
    if(nt==0) continue;
    cmdname=tok[0]; int ci=-1; for(int i=0;i<10;i++) if(!strcmp(cmdname,cmds[i])) ci=i;
    if(ci<0){ err("unknown command"); continue; }
    char **args=tok+1; int na=nt-1; int opt=0;
    if(na>=1 && ((ci==2 && !strcmp(args[0],"-p")) || ((ci==4||ci==6) && !strcmp(args[0],"-r")))){ opt=1; args++; na--; }
    int ok;
    switch(ci){ case 0: ok=na==0; break; case 1: case 2: case 4: ok=na==1; break; case 3: case 5: case 6: ok=na==2; break; default: ok=na<=1; }
    if(!ok){ err("usage"); continue; }
    int npath = (ci==3)?1:na; int bad=0;
    for(int i=0;i<npath;i++) if(!validpath(args[i])){ bad=1; break; }
    if(bad){ err("invalid path"); continue; }
    long long size=0;
    if(ci==3){ const char *z=args[1]; int l=strlen(z); int g=(l>=1&&l<=10); for(int i=0;g&&i<l;i++) if(z[i]<'0'||z[i]>'9') g=0; if(g){ for(int i=0;i<l;i++) size=size*10+(z[i]-'0'); if(size>1000000000LL) g=0; } if(!g){ err("invalid size"); continue; } }
    Res r, r2;
    if(ci==0){ char out[8192]; int l; abspath(cwd,out,&l); if(l==0) puts("/"); else puts(out); }
    else if(ci==1){ int id=resolve_existing(args[0],&r); if(id<0) continue; if(!E[id].isdir){ err("not a directory"); continue; } cwd=id; }
    else if(ci==2){
      if(opt){ split(args[0]); int cur= args[0][0]=='/'?0:cwd; int e=0;
        for(int i=0;i<ncomp;i++){ char *c=comps[i]; if(!strcmp(c,".")) continue; if(!strcmp(c,"..")){ if(cur!=0) cur=E[cur].parent; continue; }
          int ch=lookup(cur,c); if(ch==-1){ int n=newent(c,1,0); linkto(n,cur); cur=n; } else if(!E[ch].isdir){ e=1; break; } else cur=ch; }
        if(e) err("not a directory"); }
      else { int st=resolve(args[0],&r); if(st<0){ rerr(st); continue; } if(st==R_OK){ err("already exists"); continue; } int n=newent(r.newname,1,0); linkto(n,r.parent); }
    }
    else if(ci==3){ int st=resolve(args[0],&r); if(st<0){ rerr(st); continue; }
      if(st==R_NEW){ if(r.trailing){ err("no such file or directory"); continue; } int n=newent(r.newname,0,size); linkto(n,r.parent); }
      else { if(E[r.id].isdir){ err("is a directory"); continue; } long long d=size-E[r.id].size; E[r.id].size=size; addup(E[r.id].parent,d); } }
    else if(ci==4){ int id=resolve_existing(args[0],&r); if(id<0) continue;
      if(E[id].isdir){ if(!opt){ err("is a directory"); continue; } int x=cwd, busy=0; while(x!=-1){ if(x==id){busy=1;break;} x=E[x].parent; } if(busy){ err("busy"); continue; } }
      unlinkent(id); freesub(id); }
    else if(ci==5||ci==6){ int src=resolve_existing(args[0],&r); if(src<0) continue;
      if(ci==6 && !opt && E[src].isdir){ err("is a directory"); continue; }
      int st=resolve(args[1],&r2); if(st<0){ rerr(st); continue; }
      int T; char N[33];
      if(st==R_NEW){ if(r2.trailing){ err("no such file or directory"); continue; } T=r2.parent; strcpy(N,r2.newname); }
      else if(E[r2.id].isdir){ T=r2.id; strcpy(N,E[src].name); }
      else { T=E[r2.id].parent; strcpy(N,E[r2.id].name); }
      if(E[src].isdir){ int x=T, own=0; while(x!=-1){ if(x==src){own=1;break;} x=E[x].parent; } if(own){ err("into own subtree"); continue; } }
      int ex=lookup(T,N);
      if(ex!=-1){ if(ex==src) continue; if(E[ex].isdir||E[src].isdir){ err("already exists"); continue; } unlinkent(ex); freesub(ex); }
      if(ci==5){ unlinkent(src); strcpy(E[src].name,N); linkto(src,T); }
      else { int c=copysub(src,N); linkto(c,T); } }
    else { const char *p = na? args[0] : "."; int id=resolve_existing(p,&r); if(id<0) continue;
      if(ci==7){ if(!E[id].isdir){ printf("%s %lld\n",E[id].name,E[id].size); continue; }
        int base=top; for(int c=E[id].first;c!=-1;c=E[c].next) stk[top++]=c; int n=top-base; qsort(stk+base,n,sizeof(int),cmpn);
        for(int i=0;i<n;i++){ int c=stk[base+i]; if(E[c].isdir) printf("%s/\n",E[c].name); else printf("%s %lld\n",E[c].name,E[c].size); } top=base; }
      else if(ci==8){ printf("%lld\n",E[id].size); }
      else { int l; abspath(id,fp,&l); dfs(id,l); } }
  }
  return 0;
}
```