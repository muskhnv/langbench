The program reads all of standard input and evaluates each line with a recursive-descent parser that follows the grammar.

- **Whitespace and syntax errors:** only spaces and tabs are skipped. Any other character, including `\r`, makes the line `ERROR syntax`. Empty and whitespace-only lines are also syntax errors.
- **Division by zero:** a zero right operand of `/` or `%` sets a flag, and that operation yields 0. Parsing continues so later syntax errors are still found, and a syntax error takes priority over division by zero.
- **Unary minus:** consecutive minus signs are counted in a loop and applied by negating the result, so long runs do not add recursion depth.
- **Recursion depth:** a line is at most 10 000 bytes, so nesting and recursion are bounded.
- **Overflow:** the statement guarantees every intermediate value stays within ±10^18, so 64-bit arithmetic is safe. Integer literals keep their leading zeros without overflowing for the same reason.
- **Missing final newline:** a non-empty last line without a trailing `\n` is still evaluated.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *s;
static size_t pos, len;
static int synerr, divzero;

static void skip(void){ while(pos<len && (s[pos]==' '||s[pos]=='\t')) pos++; }

static long long expr(void);

static long long primary(void){
    skip();
    if(pos>=len){ synerr=1; return 0; }
    if(s[pos]=='('){
        pos++;
        long long v=expr();
        if(synerr) return 0;
        skip();
        if(pos<len && s[pos]==')'){ pos++; return v; }
        synerr=1; return 0;
    }
    if(s[pos]>='0'&&s[pos]<='9'){
        long long v=0;
        while(pos<len && s[pos]>='0'&&s[pos]<='9'){ v=v*10+(s[pos]-'0'); pos++; }
        return v;
    }
    synerr=1; return 0;
}

static long long unary(void){
    int cnt=0;
    for(;;){
        skip();
        if(pos<len && s[pos]=='-'){ cnt++; pos++; }
        else break;
    }
    long long v=primary();
    if(synerr) return 0;
    if(cnt&1) v=-v;
    return v;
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
            else if(r==0){ divzero=1; v=0; }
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
        s=buf+i; len=j-i; pos=0; synerr=0; divzero=0;
        long long v=expr();
        if(!synerr){ skip(); if(pos!=len) synerr=1; }
        if(synerr) puts("ERROR syntax");
        else if(divzero) puts("ERROR division by zero");
        else printf("%lld\n",v);
        i=j+1;
    }
    return 0;
}
```