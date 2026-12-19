The program keeps the tree in memory. Each node stores its name, type, size and parent, plus a sorted array of children.

- **Lookups:** a child is found by binary search on its name.
- **Listing order:** `ls` and `find` walk the child arrays directly, so entries come out in byte order with no extra sorting.
- **Fast `du`:** every node keeps the total size of the files below it. Each change (`touch`, `rm`, `mv`, `cp`) adds or subtracts the difference along the ancestor chain, which is at most 100 levels. `du` then just prints the stored total.
- **Working directory:** it is a pointer to a node, so `pwd` stays correct after an ancestor is moved or renamed.
- **Memory:** removed subtrees are freed, so repeated `cp -r` / `rm -r` cycles do not keep growing memory.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct Node {
    char name[33]; int dir; long long size; unsigned long long tot;
    struct Node *par; struct Node **ch; int n, cap;
} Node;

static Node *root, *cwd;
static char obuf[1 << 16]; static int olen = 0;
static void oflush(void){ fwrite(obuf,1,olen,stdout); olen=0; }
static void outs(const char *s){ int l=strlen(s); if(olen+l>(int)sizeof(obuf)){ oflush(); if(l>(int)sizeof(obuf)){fwrite(s,1,l,stdout);return;} } memcpy(obuf+olen,s,l); olen+=l; }
static void outull(unsigned long long v){ char b[32]; sprintf(b,"%llu",v); outs(b); }
static const char *CMD;
static void err(const char *r){ outs("error: "); outs(CMD); outs(": "); outs(r); outs("\n"); }

static Node *newnode(const char *name,int dir){
    Node *x=calloc(1,sizeof(Node)); strcpy(x->name,name); x->dir=dir; return x;
}
static int lb(Node *d,const char *nm,int *found){
    int lo=0,hi=d->n; *found=0;
    while(lo<hi){ int m=(lo+hi)/2; int c=strcmp(d->ch[m]->name,nm); if(c<0) lo=m+1; else { if(c==0) *found=1; hi=m; } }
    if(lo<d->n && strcmp(d->ch[lo]->name,nm)==0) *found=1; else *found=0;
    return lo;
}
static Node *lookup(Node *d,const char *nm){ int f; int i=lb(d,nm,&f); return f? d->ch[i]:NULL; }
static void insert_child(Node *d, Node *c){
    int f; int i=lb(d,c->name,&f);
    if(d->n==d->cap){ d->cap=d->cap? d->cap*2:4; d->ch=realloc(d->ch,sizeof(Node*)*d->cap); }
    memmove(d->ch+i+1,d->ch+i,sizeof(Node*)*(d->n-i)); d->ch[i]=c; d->n++; c->par=d;
    for(Node *x=d;x;x=x->par) x->tot+=c->tot;
}
static void remove_child(Node *d, Node *c){
    int f; int i=lb(d,c->name,&f);
    memmove(d->ch+i,d->ch+i+1,sizeof(Node*)*(d->n-i-1)); d->n--;
    for(Node *x=d;x;x=x->par) x->tot-=c->tot;
    c->par=NULL;
}
static void free_tree(Node *x){ for(int i=0;i<x->n;i++) free_tree(x->ch[i]); free(x->ch); free(x); }
static Node *copy_tree(Node *x){
    Node *y=newnode(x->name,x->dir); y->size=x->size; y->tot=x->tot;
    if(x->n){ y->cap=x->n; y->n=x->n; y->ch=malloc(sizeof(Node*)*x->n);
        for(int i=0;i<x->n;i++){ y->ch[i]=copy_tree(x->ch[i]); y->ch[i]->par=y; } }
    return y;
}

static int isnamech(char c){ return (c>='A'&&c<='Z')||(c>='a'&&c<='z')||(c>='0'&&c<='9')||c=='.'||c=='_'||c=='-'; }
static int valid_path(const char *p){
    int L=strlen(p), i=0;
    while(i<L){
        if(p[i]=='/'){i++;continue;}
        int s=i; while(i<L&&p[i]!='/') i++;
        int l=i-s; const char *c=p+s;
        if(l==1&&c[0]=='.') continue;
        if(l==2&&c[0]=='.'&&c[1]=='.') continue;
        if(l>32) return 0;
        if(c[0]=='-') return 0;
        for(int k=0;k<l;k++) if(!isnamech(c[k])) return 0;
    }
    return 1;
}
static int cst[5000], clen[5000];
static int split(const char *p){
    int L=strlen(p), i=0, nc=0;
    while(i<L){ if(p[i]=='/'){i++;continue;} int s=i; while(i<L&&p[i]!='/') i++; cst[nc]=s; clen[nc]=i-s; nc++; }
    return nc;
}
enum { R_OK, R_NEW, R_ERR };
static int resolve(const char *p,int an,Node **out,Node **par,char *nn,const char **e){
    int L=strlen(p); int nc=split(p);
    int trailing = L>0 && p[L-1]=='/';
    Node *cur = p[0]=='/'? root: cwd;
    for(int k=0;k<nc;k++){
        if(!cur->dir){ *e="not a directory"; return R_ERR; }
        const char *c=p+cst[k]; int l=clen[k];
        if(l==1&&c[0]=='.') continue;
        if(l==2&&c[0]=='.'&&c[1]=='.'){ if(cur->par) cur=cur->par; continue; }
        char nm[40]; memcpy(nm,c,l); nm[l]=0;
        Node *ch=lookup(cur,nm);
        if(!ch){
            if(k==nc-1 && an){
                if(trailing && an==1){ *e="no such file or directory"; return R_ERR; }
                *par=cur; strcpy(nn,nm); return R_NEW;
            }
            *e="no such file or directory"; return R_ERR;
        }
        cur=ch;
    }
    if(trailing && !cur->dir){ *e="not a directory"; return R_ERR; }
    *out=cur; return R_OK;
}
static char pbuf[16384];
static void print_abs(Node *x){
    Node *st[200]; int k=0;
    while(x->par){ st[k++]=x; x=x->par; }
    if(k==0){ outs("/"); return; }
    for(int i=k-1;i>=0;i--){ outs("/"); outs(st[i]->name); }
}
static void find_rec(Node *x,int len){
    if(x==root) outs("/");
    else { pbuf[len]=0; outs(pbuf); if(x->dir) outs("/"); }
    outs("\n");
    for(int i=0;i<x->n;i++){
        Node *c=x->ch[i]; int l=strlen(c->name);
        pbuf[len]='/'; memcpy(pbuf+len+1,c->name,l);
        find_rec(c,len+1+l);
    }
}
static int build_abs(Node *x){
    Node *st[200]; int k=0;
    while(x->par){ st[k++]=x; x=x->par; }
    int len=0;
    for(int i=k-1;i>=0;i--){ pbuf[len++]='/'; int l=strlen(st[i]->name); memcpy(pbuf+len,st[i]->name,l); len+=l; }
    return len;
}

static char line[10000];
static char *tok[6000];

int main(void){
    root=newnode("",1); cwd=root;
    const char *cmds[]={"pwd","cd","mkdir","touch","rm","mv","cp","ls","du","find"};
    while(fgets(line,sizeof(line),stdin)){
        int nt=0; char *s=line;
        while(*s){
            while(*s==' '||*s=='\t'||*s=='\n'||*s=='\r') *s++=0;
            if(!*s) break;
            tok[nt++]=s;
            while(*s && *s!=' '&&*s!='\t'&&*s!='\n'&&*s!='\r') s++;
        }
        if(nt==0) continue;
        CMD=tok[0];
        int ci=-1; for(int i=0;i<10;i++) if(strcmp(CMD,cmds[i])==0) ci=i;
        if(ci<0){ err("unknown command"); continue; }
        char **a=tok+1; int na=nt-1; int opt=0;
        if(na>=1){
            if(ci==2 && strcmp(a[0],"-p")==0){opt=1;a++;na--;}
            else if((ci==4||ci==6) && strcmp(a[0],"-r")==0){opt=1;a++;na--;}
        }
        int ok;
        switch(ci){
            case 0: ok= na==0; break;
            case 1: case 2: case 4: ok= na==1; break;
            case 3: case 5: case 6: ok= na==2; break;
            default: ok= na<=1;
        }
        if(!ok){ err("usage"); continue; }
        int bad=0;
        if(ci==3){
            if(!valid_path(a[0])){ err("invalid path"); continue; }
            const char *z=a[1]; int l=strlen(z);
            if(l<1||l>10) bad=1;
            for(int i=0;i<l&&!bad;i++) if(z[i]<'0'||z[i]>'9') bad=1;
            if(!bad && atoll(z)>1000000000LL) bad=1;
            if(bad){ err("invalid size"); continue; }
        } else {
            for(int i=0;i<na;i++) if(!valid_path(a[i])){ bad=1; break; }
            if(bad){ err("invalid path"); continue; }
        }
        Node *nd=NULL,*par=NULL; char nn[40]; const char *e=NULL; int r;
        switch(ci){
        case 0: print_abs(cwd); outs("\n"); break;
        case 1:
            r=resolve(a[0],0,&nd,&par,nn,&e);
            if(r==R_ERR){ err(e); break; }
            if(!nd->dir){ err("not a directory"); break; }
            cwd=nd; break;
        case 2:
            if(!opt){
                r=resolve(a[0],2,&nd,&par,nn,&e);
                if(r==R_ERR){ err(e); break; }
                if(r==R_OK){ err("already exists"); break; }
                insert_child(par,newnode(nn,1));
            } else {
                const char *p=a[0]; int nc=split(p);
                Node *cur= p[0]=='/'? root: cwd;
                for(int k=0;k<nc;k++){
                    const char *c=p+cst[k]; int l=clen[k];
                    if(l==1&&c[0]=='.') continue;
                    if(l==2&&c[0]=='.'&&c[1]=='.'){ if(cur->par) cur=cur->par; continue; }
                    char nm[40]; memcpy(nm,c,l); nm[l]=0;
                    Node *ch=lookup(cur,nm);
                    if(ch){ if(!ch->dir){ err("not a directory"); break; } cur=ch; }
                    else { ch=newnode(nm,1); insert_child(cur,ch); cur=ch; }
                }
            }
            break;
        case 3: {
            long long sz=atoll(a[1]);
            r=resolve(a[0],1,&nd,&par,nn,&e);
            if(r==R_ERR){ err(e); break; }
            if(r==R_OK){
                if(nd->dir){ err("is a directory"); break; }
                long long d=sz-nd->size; nd->size=sz;
                for(Node *x=nd;x;x=x->par) x->tot+=(unsigned long long)d;
            } else {
                Node *f=newnode(nn,0); f->size=sz; f->tot=sz; insert_child(par,f);
            }
            break; }
        case 4:
            r=resolve(a[0],0,&nd,&par,nn,&e);
            if(r==R_ERR){ err(e); break; }
            if(nd->dir){
                if(!opt){ err("is a directory"); break; }
                int busy=0; for(Node *x=cwd;x;x=x->par) if(x==nd){busy=1;break;}
                if(busy){ err("busy"); break; }
            }
            remove_child(nd->par,nd); free_tree(nd);
            break;
        case 5: case 6: {
            Node *src;
            r=resolve(a[0],0,&src,&par,nn,&e);
            if(r==R_ERR){ err(e); break; }
            if(ci==6 && !opt && src->dir){ err("is a directory"); break; }
            r=resolve(a[1],1,&nd,&par,nn,&e);
            if(r==R_ERR){ err(e); break; }
            Node *T; char N[40];
            if(r==R_OK){
                if(nd->dir){ T=nd; strcpy(N,src->name); }
                else { T=nd->par; strcpy(N,nd->name); }
            } else { T=par; strcpy(N,nn); }
            if(src->dir){
                int own=0; for(Node *x=T;x;x=x->par) if(x==src){own=1;break;}
                if(own){ err("into own subtree"); break; }
            }
            Node *E=lookup(T,N);
            if(E){
                if(E==src) break;
                if(E->dir||src->dir){ err("already exists"); break; }
                remove_child(T,E); free_tree(E);
            }
            if(ci==5){
                remove_child(src->par,src); strcpy(src->name,N); insert_child(T,src);
            } else {
                Node *cp=copy_tree(src); strcpy(cp->name,N); insert_child(T,cp);
            }
            break; }
        default: {
            const char *p= na? a[0]: ".";
            r=resolve(p,0,&nd,&par,nn,&e);
            if(r==R_ERR){ err(e); break; }
            if(ci==7){
                if(nd->dir){
                    for(int i=0;i<nd->n;i++){ Node *c=nd->ch[i]; outs(c->name);
                        if(c->dir) outs("/"); else { outs(" "); outull(c->size); } outs("\n"); }
                } else { outs(nd->name); outs(" "); outull(nd->size); outs("\n"); }
            } else if(ci==8){ outull(nd->tot); outs("\n"); }
            else { int len=build_abs(nd); find_rec(nd,len); }
            break; }
        }
    }
    oflush();
    return 0;
}
```