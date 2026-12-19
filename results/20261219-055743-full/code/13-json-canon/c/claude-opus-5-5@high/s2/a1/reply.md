The approach is a recursive-descent parser over the raw bytes, followed by the post-syntax checks in the required order.

**Syntax errors.**
- The grammar can be decided one byte ahead. So the parser can stop at the first byte that cannot continue the text and report that offset, which is exactly the required one.
- A NUL sentinel is placed after the input. Since real input never contains NUL, running off the end fails at offset `n`, the input length.

**Strings.**
- Each string is decoded into a byte arena as UTF-8.
- A high-surrogate `\u` escape is held as "pending" until the next item in the string:
  - If the next item is a low-surrogate escape, the two are combined into one character.
  - Anything else (another escape, a raw character, or the closing quote) marks the pending high surrogate as unpaired.
  - A low surrogate that arrives with nothing pending is unpaired.
- Strings are parsed in input order, so the first unpaired surrogate recorded has the smallest offset.

**Objects.**
- When an object closes, its members are sorted by decoded UTF-8 key bytes, which matches code-point order. Ties are broken by original position.
- In each group of equal keys, the second element in this order is that key's first repeat.
- The earliest such repeat across the whole document is kept. The sorted member order is then stored for output.

**Output.** Reporting follows the required priority: syntax error, then unpaired surrogate, then duplicate key. Otherwise the tree is printed in canonical form, using the string-escaping rules from the task.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <setjmp.h>

typedef struct { int type; long a, b; long keyoff; } Node;
/* types: 0 num,1 str,2 arr,3 obj,4 true,5 false,6 null */

static unsigned char *s; static long n, p;
static jmp_buf jb; static long errpos;
static unsigned char *arena; static long alen;
static Node *nodes; static long nn;
static long *ch; static long chn;
static long *stk; static long sp;
static long surr = -1;
static long dupoff = -1; static long dupkey = -1;

static void err(long q){ errpos=q; longjmp(jb,1); }
static void ws(void){ while(s[p]==' '||s[p]=='\t'||s[p]=='\n') p++; }

static void put_utf8(unsigned long c){
    if(c<0x80) arena[alen++]=c;
    else if(c<0x800){ arena[alen++]=0xC0|(c>>6); arena[alen++]=0x80|(c&63); }
    else if(c<0x10000){ arena[alen++]=0xE0|(c>>12); arena[alen++]=0x80|((c>>6)&63); arena[alen++]=0x80|(c&63); }
    else { arena[alen++]=0xF0|(c>>18); arena[alen++]=0x80|((c>>12)&63); arena[alen++]=0x80|((c>>6)&63); arena[alen++]=0x80|(c&63); }
}
static void rec_surr(long o){ if(surr<0) surr=o; }

static int hexv(int c){
    if(c>='0'&&c<='9') return c-'0';
    if(c>='a'&&c<='f') return c-'a'+10;
    if(c>='A'&&c<='F') return c-'A'+10;
    return -1;
}

static long parse_string(void){
    long start=p; p++;
    long off=alen;
    int pending=0; long pend_off=0; unsigned long pend_v=0;
    for(;;){
        int c=s[p];
        if(c=='"'){ p++; if(pending){ rec_surr(pend_off); put_utf8(pend_v);} break; }
        if(c=='\\'){
            long bs=p; p++;
            int e=s[p]; int simple=-1;
            switch(e){
                case '"': simple='"'; break; case '\\': simple='\\'; break;
                case '/': simple='/'; break; case 'b': simple=8; break;
                case 'f': simple=12; break; case 'n': simple=10; break;
                case 'r': simple=13; break; case 't': simple=9; break;
                case 'u': break;
                default: err(p);
            }
            if(simple>=0){
                p++;
                if(pending){ rec_surr(pend_off); put_utf8(pend_v); pending=0; }
                arena[alen++]=simple;
                continue;
            }
            p++;
            unsigned long v=0;
            for(int i=0;i<4;i++){ int h=hexv(s[p]); if(h<0) err(p); v=v*16+h; p++; }
            if(pending){
                if(v>=0xDC00&&v<=0xDFFF){
                    put_utf8(0x10000+(pend_v-0xD800)*0x400+(v-0xDC00));
                    pending=0; continue;
                }
                rec_surr(pend_off); put_utf8(pend_v); pending=0;
            }
            if(v>=0xD800&&v<=0xDBFF){ pending=1; pend_off=bs; pend_v=v; }
            else if(v>=0xDC00&&v<=0xDFFF){ rec_surr(bs); put_utf8(v); }
            else put_utf8(v);
            continue;
        }
        if(c<0x20) err(p);
        if(pending){ rec_surr(pend_off); put_utf8(pend_v); pending=0; }
        arena[alen++]=c; p++;
    }
    long id=nn++;
    nodes[id].type=1; nodes[id].a=off; nodes[id].b=alen-off; nodes[id].keyoff=start;
    return id;
}

typedef struct { long key, val, idx; } Pair;
static int cmpkey(long k1,long k2){
    Node *a=&nodes[k1],*b=&nodes[k2];
    long m=a->b<b->b?a->b:b->b;
    int r=memcmp(arena+a->a,arena+b->a,m);
    if(r) return r;
    if(a->b!=b->b) return a->b<b->b?-1:1;
    return 0;
}
static int cmppair(const void*x,const void*y){
    const Pair*a=x,*b=y;
    int r=cmpkey(a->key,b->key);
    if(r) return r;
    return a->idx<b->idx?-1:(a->idx>b->idx);
}

static long parse_value(void);

static void kw(const char*w){ for(;*w;w++){ if(s[p]!=(unsigned char)*w) err(p); p++; } }

static long parse_value(void){
    int c=s[p];
    long id;
    if(c=='{'){
        p++; ws();
        long base=sp;
        if(s[p]=='}'){ p++; }
        else for(;;){
            if(s[p]!='"') err(p);
            long k=parse_string();
            ws(); if(s[p]!=':') err(p); p++; ws();
            long v=parse_value();
            stk[sp++]=k; stk[sp++]=v;
            ws();
            if(s[p]==','){ p++; ws(); continue; }
            if(s[p]=='}'){ p++; break; }
            err(p);
        }
        long cnt=(sp-base)/2;
        Pair *pr=malloc(sizeof(Pair)*(cnt+1));
        for(long i=0;i<cnt;i++){ pr[i].key=stk[base+2*i]; pr[i].val=stk[base+2*i+1]; pr[i].idx=i; }
        qsort(pr,cnt,sizeof(Pair),cmppair);
        for(long i=1;i<cnt;i++){
            if(cmpkey(pr[i].key,pr[i-1].key)==0 && (i<2 || cmpkey(pr[i-1].key,pr[i-2].key)!=0)){
                long o=nodes[pr[i].key].keyoff;
                if(dupoff<0||o<dupoff){ dupoff=o; dupkey=pr[i].key; }
            }
        }
        id=nn++;
        nodes[id].type=3; nodes[id].a=chn; nodes[id].b=cnt;
        for(long i=0;i<cnt;i++){ ch[chn++]=pr[i].key; ch[chn++]=pr[i].val; }
        free(pr);
        sp=base;
        return id;
    }
    if(c=='['){
        p++; ws();
        long base=sp;
        if(s[p]==']'){ p++; }
        else for(;;){
            long v=parse_value();
            stk[sp++]=v;
            ws();
            if(s[p]==','){ p++; ws(); continue; }
            if(s[p]==']'){ p++; break; }
            err(p);
        }
        long cnt=sp-base;
        id=nn++;
        nodes[id].type=2; nodes[id].a=chn; nodes[id].b=cnt;
        for(long i=0;i<cnt;i++) ch[chn++]=stk[base+i];
        sp=base;
        return id;
    }
    if(c=='"') return parse_string();
    if(c=='-'||(c>='0'&&c<='9')){
        long st=p;
        if(s[p]=='-') p++;
        if(s[p]=='0') p++;
        else if(s[p]>='1'&&s[p]<='9'){ while(s[p]>='0'&&s[p]<='9') p++; }
        else err(p);
        if(s[p]=='.'){ p++; if(!(s[p]>='0'&&s[p]<='9')) err(p); while(s[p]>='0'&&s[p]<='9') p++; }
        if(s[p]=='e'||s[p]=='E'){ p++; if(s[p]=='+'||s[p]=='-') p++; if(!(s[p]>='0'&&s[p]<='9')) err(p); while(s[p]>='0'&&s[p]<='9') p++; }
        id=nn++; nodes[id].type=0; nodes[id].a=st; nodes[id].b=p-st;
        return id;
    }
    if(c=='t'){ kw("true"); id=nn++; nodes[id].type=4; return id; }
    if(c=='f'){ kw("false"); id=nn++; nodes[id].type=5; return id; }
    if(c=='n'){ kw("null"); id=nn++; nodes[id].type=6; return id; }
    err(p);
    return -1;
}

static char *out; static long olen, ocap;
static void oc(char c){ if(olen>=ocap){ ocap=ocap*2+1024; out=realloc(out,ocap);} out[olen++]=c; }
static void os(const char*t){ while(*t) oc(*t++); }

static void wstr(long id){
    Node*nd=&nodes[id];
    oc('"');
    for(long i=0;i<nd->b;i++){
        unsigned char c=arena[nd->a+i];
        switch(c){
            case '"': os("\\\""); break;
            case '\\': os("\\\\"); break;
            case 8: os("\\b"); break;
            case 12: os("\\f"); break;
            case 10: os("\\n"); break;
            case 13: os("\\r"); break;
            case 9: os("\\t"); break;
            default:
                if(c<0x20){ char b[8]; snprintf(b,sizeof b,"\\u%04x",c); os(b); }
                else oc(c);
        }
    }
    oc('"');
}

static void wval(long id){
    Node*nd=&nodes[id];
    switch(nd->type){
        case 0: for(long i=0;i<nd->b;i++) oc(s[nd->a+i]); break;
        case 1: wstr(id); break;
        case 2: oc('['); for(long i=0;i<nd->b;i++){ if(i) oc(','); wval(ch[nd->a+i]); } oc(']'); break;
        case 3: oc('{'); for(long i=0;i<nd->b;i++){ if(i) oc(','); wstr(ch[nd->a+2*i]); oc(':'); wval(ch[nd->a+2*i+1]); } oc('}'); break;
        case 4: os("true"); break;
        case 5: os("false"); break;
        case 6: os("null"); break;
    }
}

int main(void){
    long cap=1<<20; s=malloc(cap+16); n=0;
    size_t r;
    while((r=fread(s+n,1,cap-n,stdin))>0){ n+=r; if(n==cap){ cap*=2; s=realloc(s,cap+16);} }
    s[n]=0;
    arena=malloc(n+16);
    nodes=malloc(sizeof(Node)*(n+16));
    ch=malloc(sizeof(long)*(2*n+16));
    stk=malloc(sizeof(long)*(2*n+16));
    long root;
    if(setjmp(jb)){ printf("ERROR %ld\n",errpos); return 0; }
    p=0; ws();
    root=parse_value();
    ws();
    if(p!=n) err(p);
    if(surr>=0){ printf("SURROGATE %ld\n",surr); return 0; }
    if(dupoff>=0){ os("DUPLICATE "); wstr(dupkey); oc('\n'); fwrite(out,1,olen,stdout); return 0; }
    wval(root); oc('\n');
    fwrite(out,1,olen,stdout);
    return 0;
}
```