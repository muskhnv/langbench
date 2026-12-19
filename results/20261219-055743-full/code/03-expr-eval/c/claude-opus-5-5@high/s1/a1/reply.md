The program is a recursive-descent parser that evaluates as it parses, with one function per grammar rule.

- **Whitespace:** spaces and tabs are skipped before each token.
- **Characters:** any other character, including `\r`, is a syntax error.
- **Syntax errors:** a syntax error sets a flag and unwinds the parse immediately. Since the parse stops there, `ERROR syntax` takes priority over division by zero.
- **Division by zero:** a zero right operand of `/` or `%` sets a separate flag and yields 0, and evaluation continues. The problem guarantees every intermediate value stays within ±10^18 whatever value a zero division produces, so 64-bit arithmetic cannot overflow.
- **Literals:** digits are accumulated into a 64-bit value. Leading zeros are harmless because every literal is at most 10^18.
- **Recursion depth:** it is bounded by roughly the line length (about 10 000 frames), which fits on the default stack.
- **Line splitting:** all of stdin is read at once and split on `\n`. A trailing piece with no final newline is still treated as a line.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *s;
static size_t pos, len;
static int synerr, diverr;

static void skip(void){
    while(pos<len && (s[pos]==' '||s[pos]=='\t')) pos++;
}

static long long expr(void);

static long long primary(void){
    skip();
    if(synerr) return 0;
    if(pos<len && s[pos]>='0' && s[pos]<='9'){
        long long v=0;
        while(pos<len && s[pos]>='0' && s[pos]<='9'){
            v=v*10+(s[pos]-'0');
            pos++;
        }
        return v;
    }
    if(pos<len && s[pos]=='('){
        pos++;
        long long v=expr();
        if(synerr) return 0;
        skip();
        if(pos<len && s[pos]==')'){ pos++; return v; }
        synerr=1; return 0;
    }
    synerr=1; return 0;
}

static long long unary(void){
    skip();
    if(synerr) return 0;
    if(pos<len && s[pos]=='-'){
        pos++;
        long long v=unary();
        if(synerr) return 0;
        return -v;
    }
    return primary();
}

static long long term(void){
    long long v=unary();
    if(synerr) return 0;
    for(;;){
        skip();
        if(pos<len && (s[pos]=='*'||s[pos]=='/'||s[pos]=='%')){
            char op=s[pos++];
            long long r=unary();
            if(synerr) return 0;
            if(op=='*') v=v*r;
            else if(r==0){ diverr=1; v=0; }
            else if(op=='/') v=v/r;
            else v=v%r;
        } else break;
    }
    return v;
}

static long long expr(void){
    long long v=term();
    if(synerr) return 0;
    for(;;){
        skip();
        if(pos<len && (s[pos]=='+'||s[pos]=='-')){
            char op=s[pos++];
            long long r=term();
            if(synerr) return 0;
            if(op=='+') v+=r; else v-=r;
        } else break;
    }
    return v;
}

int main(void){
    size_t cap=1<<16, n=0;
    char *buf=malloc(cap);
    size_t r;
    while((r=fread(buf+n,1,cap-n,stdin))>0){
        n+=r;
        if(n==cap){ cap*=2; buf=realloc(buf,cap); }
    }
    size_t i=0;
    while(i<n){
        size_t j=i;
        while(j<n && buf[j]!='\n') j++;
        s=buf+i; len=j-i; pos=0; synerr=0; diverr=0;
        long long v=expr();
        if(!synerr){
            skip();
            if(pos!=len) synerr=1;
        }
        if(synerr) printf("ERROR syntax\n");
        else if(diverr) printf("ERROR division by zero\n");
        else printf("%lld\n",v);
        i=j+1;
    }
    free(buf);
    return 0;
}
```