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
