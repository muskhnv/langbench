The program is a recursive-descent parser that follows the grammar directly and evaluates while it parses.

**Syntax errors come first.** A syntax error must be reported even if a division by zero appears earlier in the line. So a division or modulo by zero does not stop parsing:
- it sets a flag and yields `0`;
- the rest of the line is still parsed;
- after the whole line is consumed, a syntax error is reported if there was one, otherwise the division-by-zero error, otherwise the value.

**No overflow.** The statement guarantees every intermediate value stays in [-10^18, 10^18] whatever value a division by zero gets. A literal's digit prefixes are never larger than the literal itself, which is at most 10^18. So plain `long long` arithmetic cannot overflow. This includes `-10^18 / -1` and building a literal one digit at a time even with leading zeros.

**C semantics come for free.** C++ `/` and `%` already truncate toward zero, and the remainder takes the sign of the dividend.

**Whitespace.** Only spaces and tabs are skipped between tokens. Any other character, including `\r`, is a syntax error, as the statement requires. Empty or whitespace-only lines are syntax errors.

**Recursion depth.** Depth is bounded by the 10,000-byte line length, which is well within the default stack.

```cpp
#include <bits/stdc++.h>
using namespace std;

static const string* S;
static size_t p;
static bool synErr, divErr;

static void ws(){ while(p<S->size() && ((*S)[p]==' '||(*S)[p]=='\t')) p++; }
static char peek(){ ws(); return p<S->size()?(*S)[p]:'\0'; }

static long long expr();

static long long primary(){
    if(synErr) return 0;
    char c=peek();
    if(c=='('){
        p++;
        long long v=expr();
        if(synErr) return 0;
        if(peek()!=')'){ synErr=true; return 0; }
        p++;
        return v;
    }
    if(c>='0'&&c<='9'){
        long long v=0;
        while(p<S->size() && (*S)[p]>='0'&&(*S)[p]<='9'){
            v=v*10+((*S)[p]-'0');
            p++;
        }
        return v;
    }
    synErr=true; return 0;
}

static long long unary(){
    if(synErr) return 0;
    if(peek()=='-'){ p++; long long v=unary(); return -v; }
    return primary();
}

static long long term(){
    long long v=unary();
    while(!synErr){
        char c=peek();
        if(c=='*'||c=='/'||c=='%'){
            p++;
            long long r=unary();
            if(synErr) return 0;
            if(c=='*') v=v*r;
            else if(r==0){ divErr=true; v=0; }
            else if(c=='/') v=v/r;
            else v=v%r;
        } else break;
    }
    return v;
}

static long long expr(){
    long long v=term();
    while(!synErr){
        char c=peek();
        if(c=='+'||c=='-'){
            p++;
            long long r=term();
            if(synErr) return 0;
            if(c=='+') v+=r; else v-=r;
        } else break;
    }
    return v;
}

int main(){
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    string line;
    string out;
    while(getline(cin,line)){
        S=&line; p=0; synErr=false; divErr=false;
        long long v=expr();
        if(!synErr){ ws(); if(p!=line.size()) synErr=true; }
        if(synErr) out+="ERROR syntax\n";
        else if(divErr) out+="ERROR division by zero\n";
        else { out+=to_string(v); out+='\n'; }
    }
    cout<<out;
    return 0;
}
```