#include <bits/stdc++.h>
using namespace std;
int main(){
    ios::sync_with_stdio(false);
    cin.tie(nullptr);
    string line;
    string out;
    while(getline(cin,line)){
        if(!line.empty()&&line.back()=='\r') line.pop_back();
        vector<pair<char,int>> st;
        bool inStr=false; int strCol=0;
        bool err=false;
        size_t n=line.size();
        for(size_t i=0;i<n;i++){
            char c=line[i];
            if(inStr){
                if(c=='\\'){ if(i+1<n) i++; }
                else if(c=='"') inStr=false;
                continue;
            }
            if(c=='"'){inStr=true;strCol=i+1;continue;}
            if(c=='('||c=='['||c=='{'){st.push_back({c,(int)i+1});continue;}
            if(c==')'||c==']'||c=='}'){
                char need = c==')'?'(':(c==']'?'[':'{');
                if(st.empty()||st.back().first!=need){
                    out+="ERR "+to_string(i+1)+" unexpected "+c+"\n";
                    err=true;break;
                }
                st.pop_back();
            }
        }
        if(err) continue;
        if(inStr){ out+="ERR "+to_string(strCol)+" unterminated string\n"; continue;}
        if(!st.empty()){ out+="ERR "+to_string(st[0].second)+" unclosed "+st[0].first+"\n"; continue;}
        out+="OK\n";
    }
    cout<<out;
    return 0;
}
