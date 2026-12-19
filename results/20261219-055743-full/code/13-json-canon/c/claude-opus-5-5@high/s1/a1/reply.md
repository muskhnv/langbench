The program reads all of stdin, parses it with a recursive-descent parser, and runs the checks in the required order: syntax, then unpaired surrogates, then duplicate keys, then canonical output.

**Syntax offsets.** JSON can be decided one byte at a time. Each decision is made by looking only at the current byte. So the first byte the parser rejects is exactly the end of the longest prefix that some valid JSON text could still extend.
- On an unexpected byte, the parser jumps out with `longjmp` and reports that byte's offset.
- If the input ends while the text is still incomplete, it reports the input length.
- Numbers are read greedily, so `01` stops after `0` and the `1` is rejected at offset 1.

**Strings.** Escapes are decoded into a separate buffer as UTF-8. Because decoded keys are UTF-8, comparing them byte by byte gives Unicode code point order. The decoded text is never longer than the input, so one buffer of input size is enough.
- A high-surrogate escape is held as "pending" until the next thing in the string is seen.
- If the next thing is a low-surrogate escape, the two form a pair and become one 4-byte character.
- Anything else (another character, another escape, or the closing quote) marks the pending high surrogate as unpaired.
- A low surrogate with nothing pending is unpaired.
- The first unpaired offset is recorded. Unpaired surrogates are found in input order, so this is the earliest one.

**Objects and duplicates.**
- Each object's members are sorted by decoded key, with ties broken by original position. Equal keys therefore end up next to each other, earliest first.
- In each group of equal keys, the second member is the first repeat. Its start offset is compared against a global minimum across all objects. That minimum picks the duplicate to report.
- The same sorted order is used for the canonical output.

**Output.** Numbers are copied exactly as written. Strings are re-escaped with only the allowed escapes, using lowercase hex for other control characters.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <setjmp.h>

static unsigned char *s; static long n, pos;
static jmp_buf jb; static long errpos;
static void fail(long p){ errpos=p; longjmp(jb,1); }

enum {T_NUM,T_STR,T_ARR,T_OBJ,T_TRUE,T_FALSE,T_NULL};
static int *ty; static long *na,*nb,*nsrc; static long nn=0;
static unsigned char *dec; static long dl=0;
typedef struct {long key,val;} Pair;
static long *tmpi; static long tmpn=0; static long *perm; static long permn=0;
static Pair *tmpp; static long tmppn=0; static Pair *pperm; static long ppermn=0;
static long surr=-1;
static long dupoff=-1, dupkey=-1;

static void ws(void){ while(pos<n&&(s[pos]==' '||s[pos]=='\t'||s[pos]=='\n'))pos++; }
static long newnode(int t,long src){ ty[nn]=t; nsrc[nn]=src; na[nn]=nb[nn]=0; return nn++; }
static void put8(unsigned long v){
    if(v<0x80) dec[dl++]=v;
    else if(v<0x800){dec[dl++]=0xC0|(v>>6);dec[dl++]=0x80|(v&63);}
    else if(v<0x10000){dec[dl++]=0xE0|(v>>12);dec[dl++]=0x80|((v>>6)&63);dec[dl++]=0x80|(v&63);}
    else {dec[dl++]=0xF0|(v>>18);dec[dl++]=0x80|((v>>12)&63);dec[dl++]=0x80|((v>>6)&63);dec[dl++]=0x80|(v&63);}
}
static int hexv(int c){ if(c>='0'&&c<='9')return c-'0'; if(c>='a'&&c<='f')return c-'a'+10; if(c>='A'&&c<='F')return c-'A'+10; return -1; }

static long parse_string(void){
    long nd=newnode(T_STR,pos); pos++;
    long st=dl; long pend=-1; unsigned long pendv=0;
    #define FLUSH do{ if(pend>=0){ if(surr<0)surr=pend; put8(pendv); pend=-1; } }while(0)
    for(;;){
        if(pos>=n) fail(n);
        int c=s[pos];
        if(c=='"'){ FLUSH; pos++; break; }
        if(c<0x20) fail(pos);
        if(c=='\\'){
            long esc=pos; pos++;
            if(pos>=n) fail(n);
            int e=s[pos]; int out=-1;
            switch(e){
                case '"': out='"'; break; case '\\': out='\\'; break; case '/': out='/'; break;
                case 'b': out=8; break; case 'f': out=12; break; case 'n': out=10; break;
                case 'r': out=13; break; case 't': out=9; break;
                case 'u': {
                    pos++; unsigned long v=0;
                    for(int i=0;i<4;i++){ if(pos>=n) fail(n); int h=hexv(s[pos]); if(h<0) fail(pos); v=v*16+h; pos++; }
                    if(v>=0xD800&&v<=0xDBFF){ FLUSH; pend=esc; pendv=v; }
                    else if(v>=0xDC00&&v<=0xDFFF){
                        if(pend>=0){ put8(0x10000+(pendv-0xD800)*0x400+(v-0xDC00)); pend=-1; }
                        else { if(surr<0)surr=esc; put8(v); }
                    } else { FLUSH; put8(v); }
                    continue;
                }
                default: fail(pos);
            }
            FLUSH; dec[dl++]=out; pos++;
        } else { FLUSH; dec[dl++]=c; pos++; }
    }
    na[nd]=st; nb[nd]=dl-st;
    return nd;
}

static int keycmp(long a,long b){
    long la=nb[a], lb=nb[b]; long m=la<lb?la:lb;
    int r=memcmp(dec+na[a],dec+na[b],m);
    if(r) return r;
    return la<lb?-1:(la>lb?1:0);
}
static int pcmp(const void*x,const void*y){
    const Pair*a=x,*b=y; int r=keycmp(a->key,b->key);
    if(r) return r;
    return nsrc[a->key]<nsrc[b->key]?-1:1;
}

static long parse_value(void){
    if(pos>=n) fail(n);
    int c=s[pos];
    if(c=='"') return parse_string();
    if(c=='{'){
        long nd=newnode(T_OBJ,pos); pos++; ws();
        long base=tmppn;
        if(pos>=n) fail(n);
        if(s[pos]=='}'){ pos++; }
        else for(;;){
            ws(); if(pos>=n) fail(n);
            if(s[pos]!='"') fail(pos);
            long k=parse_string(); ws();
            if(pos>=n) fail(n);
            if(s[pos]!=':') fail(pos);
            pos++; ws();
            long v=parse_value(); ws();
            tmpp[tmppn].key=k; tmpp[tmppn].val=v; tmppn++;
            if(pos>=n) fail(n);
            if(s[pos]==','){pos++; continue;}
            if(s[pos]=='}'){pos++; break;}
            fail(pos);
        }
        long cnt=tmppn-base;
        na[nd]=ppermn; nb[nd]=cnt;
        memcpy(pperm+ppermn,tmpp+base,cnt*sizeof(Pair)); tmppn=base;
        Pair*P=pperm+ppermn; ppermn+=cnt;
        qsort(P,cnt,sizeof(Pair),pcmp);
        for(long i=1;i<cnt;i++){
            if(keycmp(P[i].key,P[i-1].key)==0 && (i<2 || keycmp(P[i-1].key,P[i-2].key)!=0)){
                long off=nsrc[P[i].key];
                if(dupoff<0||off<dupoff){dupoff=off;dupkey=P[i].key;}
            }
        }
        return nd;
    }
    if(c=='['){
        long nd=newnode(T_ARR,pos); pos++; ws();
        long base=tmpn;
        if(pos>=n) fail(n);
        if(s[pos]==']'){ pos++; }
        else for(;;){
            ws();
            long v=parse_value(); ws();
            tmpi[tmpn++]=v;
            if(pos>=n) fail(n);
            if(s[pos]==','){pos++; continue;}
            if(s[pos]==']'){pos++; break;}
            fail(pos);
        }
        long cnt=tmpn-base;
        na[nd]=permn; nb[nd]=cnt;
        memcpy(perm+permn,tmpi+base,cnt*sizeof(long)); permn+=cnt; tmpn=base;
        return nd;
    }
    if(c=='t'||c=='f'||c=='n'){
        const char*kw=c=='t'?"true":c=='f'?"false":"null";
        int t=c=='t'?T_TRUE:c=='f'?T_FALSE:T_NULL;
        long nd=newnode(t,pos);
        for(int i=0;kw[i];i++){ if(pos>=n) fail(n); if(s[pos]!=(unsigned char)kw[i]) fail(pos); pos++; }
        return nd;
    }
    if(c=='-'||(c>='0'&&c<='9')){
        long st=pos; long nd=newnode(T_NUM,pos);
        if(s[pos]=='-'){ pos++; if(pos>=n) fail(n); }
        if(s[pos]=='0') pos++;
        else if(s[pos]>='1'&&s[pos]<='9'){ while(pos<n&&s[pos]>='0'&&s[pos]<='9')pos++; }
        else fail(pos);
        if(pos<n&&s[pos]=='.'){
            pos++; if(pos>=n) fail(n);
            if(!(s[pos]>='0'&&s[pos]<='9')) fail(pos);
            while(pos<n&&s[pos]>='0'&&s[pos]<='9')pos++;
        }
        if(pos<n&&(s[pos]=='e'||s[pos]=='E')){
            pos++; if(pos>=n) fail(n);
            if(s[pos]=='+'||s[pos]=='-'){ pos++; if(pos>=n) fail(n); }
            if(!(s[pos]>='0'&&s[pos]<='9')) fail(pos);
            while(pos<n&&s[pos]>='0'&&s[pos]<='9')pos++;
        }
        na[nd]=st; nb[nd]=pos-st;
        return nd;
    }
    fail(pos);
    return -1;
}

static void outstr(long nd){
    putchar('"');
    unsigned char*p=dec+na[nd]; long l=nb[nd];
    for(long i=0;i<l;i++){
        unsigned c=p[i];
        switch(c){
            case '"': fputs("\\\"",stdout); break;
            case '\\': fputs("\\\\",stdout); break;
            case 8: fputs("\\b",stdout); break;
            case 12: fputs("\\f",stdout); break;
            case 10: fputs("\\n",stdout); break;
            case 13: fputs("\\r",stdout); break;
            case 9: fputs("\\t",stdout); break;
            default:
                if(c<0x20) printf("\\u%04x",c);
                else putchar(c);
        }
    }
    putchar('"');
}
static void out(long nd){
    switch(ty[nd]){
        case T_NUM: fwrite(s+na[nd],1,nb[nd],stdout); break;
        case T_STR: outstr(nd); break;
        case T_TRUE: fputs("true",stdout); break;
        case T_FALSE: fputs("false",stdout); break;
        case T_NULL: fputs("null",stdout); break;
        case T_ARR:
            putchar('[');
            for(long i=0;i<nb[nd];i++){ if(i) putchar(','); out(perm[na[nd]+i]); }
            putchar(']'); break;
        case T_OBJ:
            putchar('{');
            for(long i=0;i<nb[nd];i++){ if(i) putchar(',');
                Pair*P=&pperm[na[nd]+i]; outstr(P->key); putchar(':'); out(P->val); }
            putchar('}'); break;
    }
}

int main(void){
    long cap=1<<20; s=malloc(cap+1); n=0;
    size_t r;
    while((r=fread(s+n,1,cap-n,stdin))>0){ n+=r; if(n==cap){ cap*=2; s=realloc(s,cap+1);} }
    long C=n+16;
    ty=malloc(C*sizeof(int)); na=malloc(C*sizeof(long)); nb=malloc(C*sizeof(long)); nsrc=malloc(C*sizeof(long));
    dec=malloc(C*4); tmpi=malloc(C*sizeof(long)); perm=malloc(C*sizeof(long));
    tmpp=malloc(C*sizeof(Pair)); pperm=malloc(C*sizeof(Pair));
    if(setjmp(jb)){ printf("ERROR %ld\n",errpos); return 0; }
    pos=0; ws();
    long root=parse_value();
    ws();
    if(pos<n) fail(pos);
    if(surr>=0){ printf("SURROGATE %ld\n",surr); return 0; }
    if(dupoff>=0){ fputs("DUPLICATE ",stdout); outstr(dupkey); putchar('\n'); return 0; }
    out(root); putchar('\n');
    return 0;
}
```