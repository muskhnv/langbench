The program parses the whole input first, then applies the four checks in the required order.

1. **Syntax.** A recursive-descent parser reads the input and fails at the first byte that cannot continue any valid JSON text. If the input ends while the text is still incomplete, it fails at the input length.
   - Numbers are consumed as far as possible. Any following character that is not a valid follower is reported by the caller at its own offset.
   - Keywords are matched byte by byte, so `nul` followed by `x` fails at the `x`.
2. **Surrogates.** While decoding a string, a high-surrogate escape looks ahead for a complete low-surrogate escape. If one follows, the two are decoded as one character. Every other surrogate escape is unpaired, and the offset of the first one in the input is recorded.
3. **Duplicates.** Each object's members are sorted by their decoded UTF-8 key bytes, with input position as the tie-break. Within a run of equal keys, every member after the first is a repeat. The repeat with the smallest offset across all objects is the one reported.
4. **Output.** The sorted member order is reused for the canonical output. Numbers and keywords are copied from the source. Strings are re-escaped by the canonical rules.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <setjmp.h>

typedef struct { int type; int a, b; int kpos, koff, klen; int first, next; } Node;

static unsigned char *s; static int n;
static unsigned char *dec; static int decn;
static Node *nodes; static int nn;
static jmp_buf jb; static int errpos;
static int surr = -1;
static int duppos = -1, dupoff, duplen;
static int *tmp;
static char *out; static long on;

static void err(int p){ errpos = p; longjmp(jb,1); }
static int peek(int i){ return i<n ? s[i] : -1; }
static void ws(int *i){ while(*i<n && (s[*i]==' '||s[*i]=='\t'||s[*i]=='\n')) (*i)++; }
static int hexv(int c){
    if(c>='0'&&c<='9') return c-'0';
    if(c>='a'&&c<='f') return c-'a'+10;
    if(c>='A'&&c<='F') return c-'A'+10;
    return -1;
}
static void enc(unsigned cp){
    if(cp<0x80) dec[decn++]=cp;
    else if(cp<0x800){ dec[decn++]=0xC0|(cp>>6); dec[decn++]=0x80|(cp&63); }
    else if(cp<0x10000){ dec[decn++]=0xE0|(cp>>12); dec[decn++]=0x80|((cp>>6)&63); dec[decn++]=0x80|(cp&63); }
    else { dec[decn++]=0xF0|(cp>>18); dec[decn++]=0x80|((cp>>12)&63); dec[decn++]=0x80|((cp>>6)&63); dec[decn++]=0x80|(cp&63); }
}
static int peekhex4(int j){ /* returns value or -1, no error */
    if(j+3>=n) return -1;
    int v=0; for(int k=0;k<4;k++){ int h=hexv(s[j+k]); if(h<0) return -1; v=v*16+h; } return v;
}
static void pstring(int *ip, int *off, int *len){
    int j=*ip+1; *off=decn;
    for(;;){
        if(j>=n) err(n);
        int c=s[j];
        if(c=='"'){ j++; break; }
        if(c<0x20) err(j);
        if(c=='\\'){
            int e=peek(j+1); if(e<0) err(n);
            switch(e){
                case '"': dec[decn++]='"'; j+=2; break;
                case '\\': dec[decn++]='\\'; j+=2; break;
                case '/': dec[decn++]='/'; j+=2; break;
                case 'b': dec[decn++]=8; j+=2; break;
                case 'f': dec[decn++]=12; j+=2; break;
                case 'n': dec[decn++]=10; j+=2; break;
                case 'r': dec[decn++]=13; j+=2; break;
                case 't': dec[decn++]=9; j+=2; break;
                case 'u': {
                    int v=0;
                    for(int k=0;k<4;k++){ int p=j+2+k; if(p>=n) err(n); int h=hexv(s[p]); if(h<0) err(p); v=v*16+h; }
                    if(v>=0xD800 && v<=0xDBFF){
                        int lo=-1;
                        if(peek(j+6)=='\\' && peek(j+7)=='u') lo=peekhex4(j+8);
                        if(lo>=0xDC00 && lo<=0xDFFF){
                            enc(0x10000 + (unsigned)(v-0xD800)*0x400 + (unsigned)(lo-0xDC00));
                            j+=12;
                        } else {
                            if(surr<0) surr=j;
                            enc(v); j+=6;
                        }
                    } else if(v>=0xDC00 && v<=0xDFFF){
                        if(surr<0) surr=j;
                        enc(v); j+=6;
                    } else { enc(v); j+=6; }
                    break;
                }
                default: err(j+1);
            }
        } else { dec[decn++]=c; j++; }
    }
    *len=decn-*off; *ip=j;
}
static int newnode(int t){ Node *x=&nodes[nn]; memset(x,0,sizeof *x); x->type=t; x->first=-1; x->next=-1; return nn++; }
static void kw(int *ip, const char *w){
    int i=*ip; for(int k=0;w[k];k++){ if(i>=n) err(n); if(s[i]!=(unsigned char)w[k]) err(i); i++; } *ip=i;
}
static int isd(int c){ return c>='0'&&c<='9'; }
static int pvalue(int *ip){
    int i=*ip; int c=peek(i);
    if(c<0) err(n);
    if(c=='{'){
        int me=newnode(4); i++; ws(&i);
        if(peek(i)=='}'){ *ip=i+1; return me; }
        int last=-1;
        for(;;){
            if(peek(i)!='"') err(i);
            int kp=i,ko,kl; pstring(&i,&ko,&kl);
            ws(&i); if(peek(i)!=':') err(i); i++; ws(&i);
            int v=pvalue(&i);
            nodes[v].kpos=kp; nodes[v].koff=ko; nodes[v].klen=kl;
            if(last<0) nodes[me].first=v; else nodes[last].next=v; last=v;
            ws(&i);
            int d=peek(i);
            if(d==','){ i++; ws(&i); continue; }
            if(d=='}'){ i++; break; }
            err(i);
        }
        *ip=i; return me;
    }
    if(c=='['){
        int me=newnode(3); i++; ws(&i);
        if(peek(i)==']'){ *ip=i+1; return me; }
        int last=-1;
        for(;;){
            int v=pvalue(&i);
            if(last<0) nodes[me].first=v; else nodes[last].next=v; last=v;
            ws(&i);
            int d=peek(i);
            if(d==','){ i++; ws(&i); continue; }
            if(d==']'){ i++; break; }
            err(i);
        }
        *ip=i; return me;
    }
    if(c=='"'){
        int me=newnode(2); int o,l; pstring(&i,&o,&l); nodes[me].a=o; nodes[me].b=l; *ip=i; return me;
    }
    if(c=='t'||c=='f'||c=='n'){
        int me=newnode(0); int st=i;
        kw(&i, c=='t'?"true":c=='f'?"false":"null");
        nodes[me].a=st; nodes[me].b=i-st; *ip=i; return me;
    }
    if(c=='-'||isd(c)){
        int me=newnode(0); int st=i;
        if(c=='-') i++;
        int d=peek(i);
        if(d<0) err(n);
        if(d=='0') i++;
        else if(d>='1'&&d<='9'){ while(isd(peek(i))) i++; }
        else err(i);
        if(peek(i)=='.'){
            i++; if(i>=n) err(n); if(!isd(s[i])) err(i);
            while(isd(peek(i))) i++;
        }
        if(peek(i)=='e'||peek(i)=='E'){
            i++; if(peek(i)=='+'||peek(i)=='-') i++;
            if(i>=n) err(n); if(!isd(s[i])) err(i);
            while(isd(peek(i))) i++;
        }
        nodes[me].a=st; nodes[me].b=i-st; *ip=i; return me;
    }
    err(i); return -1;
}
static int kcmp(const void *x, const void *y){
    const Node *A=&nodes[*(const int*)x], *B=&nodes[*(const int*)y];
    int m=A->klen<B->klen?A->klen:B->klen;
    int r=memcmp(dec+A->koff, dec+B->koff, m);
    if(r) return r;
    if(A->klen!=B->klen) return A->klen<B->klen?-1:1;
    return A->kpos<B->kpos?-1:(A->kpos>B->kpos);
}
static void prep(int v){
    Node *x=&nodes[v];
    if(x->type==4){
        int c=0; for(int k=x->first;k>=0;k=nodes[k].next) tmp[c++]=k;
        if(c>1){
            qsort(tmp,c,sizeof(int),kcmp);
            for(int k=1;k<c;k++){
                Node *A=&nodes[tmp[k-1]], *B=&nodes[tmp[k]];
                if(A->klen==B->klen && memcmp(dec+A->koff,dec+B->koff,A->klen)==0){
                    if(duppos<0 || B->kpos<duppos){ duppos=B->kpos; dupoff=B->koff; duplen=B->klen; }
                }
            }
            x->first=tmp[0];
            for(int k=0;k<c;k++) nodes[tmp[k]].next = k+1<c?tmp[k+1]:-1;
        }
    }
    if(x->type>=3) for(int k=x->first;k>=0;k=nodes[k].next) prep(k);
}
static void putstr(int off,int len){
    out[on++]='"';
    for(int k=0;k<len;k++){
        unsigned char c=dec[off+k];
        if(c=='"'){ out[on++]='\\'; out[on++]='"'; }
        else if(c=='\\'){ out[on++]='\\'; out[on++]='\\'; }
        else if(c==8){ out[on++]='\\'; out[on++]='b'; }
        else if(c==12){ out[on++]='\\'; out[on++]='f'; }
        else if(c==10){ out[on++]='\\'; out[on++]='n'; }
        else if(c==13){ out[on++]='\\'; out[on++]='r'; }
        else if(c==9){ out[on++]='\\'; out[on++]='t'; }
        else if(c<0x20){ on+=sprintf(out+on,"\\u%04x",c); }
        else out[on++]=c;
    }
    out[on++]='"';
}
static void emit(int v){
    Node *x=&nodes[v];
    if(x->type==0){ memcpy(out+on,s+x->a,x->b); on+=x->b; }
    else if(x->type==2) putstr(x->a,x->b);
    else if(x->type==3){
        out[on++]='['; int f=1;
        for(int k=x->first;k>=0;k=nodes[k].next){ if(!f) out[on++]=','; f=0; emit(k); }
        out[on++]=']';
    } else {
        out[on++]='{'; int f=1;
        for(int k=x->first;k>=0;k=nodes[k].next){
            if(!f) out[on++]=','; f=0;
            putstr(nodes[k].koff,nodes[k].klen); out[on++]=':'; emit(k);
        }
        out[on++]='}';
    }
}
int main(void){
    size_t cap=1<<20, len=0; s=malloc(cap+1);
    for(;;){ if(len==cap){ cap*=2; s=realloc(s,cap+1);} size_t r=fread(s+len,1,cap-len,stdin); if(r==0) break; len+=r; }
    n=(int)len;
    dec=malloc(n+16);
    nodes=malloc(sizeof(Node)*(size_t)(n+2));
    tmp=malloc(sizeof(int)*(size_t)(n+2));
    int root;
    if(setjmp(jb)){ printf("ERROR %d\n",errpos); return 0; }
    int i=0; ws(&i); root=pvalue(&i); ws(&i); if(i<n) err(i);
    if(surr>=0){ printf("SURROGATE %d\n",surr); return 0; }
    prep(root);
    out=malloc((size_t)n*2+64);
    if(duppos>=0){
        on=0; putstr(dupoff,duplen); out[on]=0;
        printf("DUPLICATE "); fwrite(out,1,on,stdout); printf("\n"); return 0;
    }
    on=0; emit(root); out[on++]='\n';
    fwrite(out,1,on,stdout);
    return 0;
}
```