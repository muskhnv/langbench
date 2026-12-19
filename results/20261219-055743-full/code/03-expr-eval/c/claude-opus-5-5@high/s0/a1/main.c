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
