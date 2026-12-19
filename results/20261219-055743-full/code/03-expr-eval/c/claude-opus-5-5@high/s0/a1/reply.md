The program reads each line and parses it with a recursive-descent parser that follows the grammar's four rules: `expr`, `term`, `unary` and `primary`.

- **Whitespace and syntax:** spaces and tabs are skipped before every token. Any other character, a missing token, an unclosed `(` or trailing input sets the syntax-error flag. Empty and whitespace-only lines fall into this case too.
- **Division by zero:** a zero right operand of `/` or `%` sets a separate flag and yields 0, and evaluation carries on. This means every subexpression is still evaluated, as required.
- **Precedence of errors:** a syntax error is reported ahead of division by zero.
- **Arithmetic:** `int64_t` with C's `/` and `%` gives truncation toward zero and the dividend's sign. Literals are at most 10^18, so accumulating digits cannot overflow, even with leading zeros.
- **Recursion depth:** at most 1000 nested parentheses and at most 1000 unary minus signs in a row keep recursion depth small enough for the default stack.
- **Line endings:** lines are read into a growing buffer. A final line without `\n` is also handled. A `\r` is treated like any other foreign character, i.e. a syntax error.

```c
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>

static const char *s;
static size_t pos, len;
static int synerr, diverr;

static void ws(void){ while(pos<len && (s[pos]==' '||s[pos]=='\t')) pos++; }

static int64_t expr(void);

static int64_t primary(void){
    if(synerr) return 0;
    ws();
    if(pos>=len){ synerr=1; return 0; }
    char c=s[pos];
    if(c>='0'&&c<='9'){
        int64_t v=0;
        while(pos<len && s[pos]>='0'&&s[pos]<='9'){ v=v*10+(s[pos]-'0'); pos++; }
        return v;
    }
    if(c=='('){
        pos++;
        int64_t v=expr();
        if(synerr) return 0;
        ws();
        if(pos<len && s[pos]==')'){ pos++; return v; }
        synerr=1; return 0;
    }
    synerr=1; return 0;
}

static int64_t unary(void){
    if(synerr) return 0;
    ws();
    if(pos<len && s[pos]=='-'){ pos++; int64_t v=unary(); return -v; }
    return primary();
}

static int64_t term(void){
    int64_t v=unary();
    while(!synerr){
        ws();
        if(pos<len && (s[pos]=='*'||s[pos]=='/'||s[pos]=='%')){
            char op=s[pos++];
            int64_t r=unary();
            if(synerr) return 0;
            if(op=='*') v=v*r;
            else if(r==0){ diverr=1; v=0; }
            else if(op=='/') v=v/r;
            else v=v%r;
        } else break;
    }
    return v;
}

static int64_t expr(void){
    int64_t v=term();
    while(!synerr){
        ws();
        if(pos<len && (s[pos]=='+'||s[pos]=='-')){
            char op=s[pos++];
            int64_t r=term();
            if(synerr) return 0;
            if(op=='+') v+=r; else v-=r;
        } else break;
    }
    return v;
}

int main(void){
    size_t cap=1<<16; char *buf=malloc(cap);
    int c;
    for(;;){
        size_t n=0; int got=0;
        while((c=getchar())!=EOF){
            got=1;
            if(c=='\n') break;
            if(n+1>=cap){ cap*=2; buf=realloc(buf,cap); }
            buf[n++]=(char)c;
        }
        if(!got) break;
        s=buf; len=n; pos=0; synerr=0; diverr=0;
        int64_t v=expr();
        if(!synerr){ ws(); if(pos!=len) synerr=1; }
        if(synerr) puts("ERROR syntax");
        else if(diverr) puts("ERROR division by zero");
        else printf("%lld\n",(long long)v);
        if(c==EOF) break;
    }
    free(buf);
    return 0;
}
```