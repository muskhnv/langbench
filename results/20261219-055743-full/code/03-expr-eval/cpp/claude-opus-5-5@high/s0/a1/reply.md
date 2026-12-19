The program is a recursive-descent parser that evaluates each line while it parses it.

- **Tokens:** spaces and tabs are skipped before every token. Any other unexpected character, an empty line, or leftover input after a full `expr` sets a syntax flag.
- **Division by zero:** when a `/` or `%` has a zero right operand, a separate flag is set and the result is taken as 0. Parsing continues, so a syntax error later in the line can still be found. Syntax errors therefore take priority over division by zero, as the task requires. The statement guarantees that substituting 0 keeps every intermediate value in range, so no overflow occurs.
- **Unary minus:** consecutive `-` signs are counted in a loop, and the operand is negated if the count is odd. This keeps up to 1000 minus signs from each adding a stack frame.
- **Recursion depth:** recursion only grows with parenthesis nesting, which is at most 1000 levels. That fits on the default stack.
- **Literals:** values are at most 10^18, and leading zeros are allowed. The accumulated value is capped while reading digits as a safety measure.
- **Arithmetic:** C++ `/` and `%` on 64-bit integers already truncate toward zero and give the remainder the dividend's sign, matching the required semantics.

```cpp
#include <bits/stdc++.h>
using namespace std;
typedef long long ll;

static string s;
static size_t p;
static bool synErr, divErr;

static void ws(){ while(p<s.size() && (s[p]==' '||s[p]=='\t')) p++; }

static ll expr();

static ll primary(){
    ws();
    if(synErr) return 0;
    if(p<s.size() && s[p]=='('){
        p++;
        ll v=expr();
        if(synErr) return 0;
        ws();
        if(p<s.size() && s[p]==')'){ p++; return v; }
        synErr=true; return 0;
    }
    if(p<s.size() && isdigit((unsigned char)s[p])){
        ll v=0;
        while(p<s.size() && isdigit((unsigned char)s[p])){
            if(v<(ll)4e18/10) v=v*10+(s[p]-'0');
            p++;
        }
        return v;
    }
    synErr=true; return 0;
}

static ll unary(){
    int cnt=0;
    while(true){
        ws();
        if(p<s.size() && s[p]=='-'){ cnt++; p++; }
        else break;
    }
    ll v=primary();
    if(cnt&1) v=-v;
    return v;
}

static ll term(){
    ll v=unary();
    while(!synErr){
        ws();
        if(p<s.size() && (s[p]=='*'||s[p]=='/'||s[p]=='%')){
            char op=s[p++];
            ll r=unary();
            if(synErr) return 0;
            if(op=='*') v=v*r;
            else if(r==0){ divErr=true; v=0; }
            else if(op=='/') v=v/r;
            else v=v%r;
        } else break;
    }
    return v;
}

static ll expr(){
    ll v=term();
    while(!synErr){
        ws();
        if(p<s.size() && (s[p]=='+'||s[p]=='-')){
            char op=s[p++];
            ll r=term();
            if(synErr) return 0;
            if(op=='+') v+=r; else v-=r;
        } else break;
    }
    return v;
}

int main(){
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    string out;
    while(getline(cin,s)){
        p=0; synErr=false; divErr=false;
        ll v=expr();
        if(!synErr){ ws(); if(p!=s.size()) synErr=true; }
        if(synErr) out+="ERROR syntax\n";
        else if(divErr) out+="ERROR division by zero\n";
        else { out+=to_string(v); out+='\n'; }
    }
    fwrite(out.data(),1,out.size(),stdout);
    return 0;
}
```