The program reads input line by line and scans each line once, left to right, with a stack of open brackets.

- **Brackets outside strings:**
  - An opening bracket is pushed onto the stack together with its column.
  - A closing bracket is checked against the top of the stack. If the stack is empty or the brackets don't match, the program prints `ERR <col> unexpected <char>` and stops scanning that line.
- **Strings:** a `"` outside a string starts a string, and its column is recorded.
  - Inside the string, a backslash skips the next character. A backslash at the end of the line skips nothing.
  - The next unescaped `"` ends the string.
  - Outside strings, a backslash is treated as an ordinary character.
- **End of line:** the checks run in this priority order.
  1. If the line ended inside a string, print `ERR <col> unterminated string` with the column of the opening `"`.
  2. Otherwise, if brackets are still open, report the bottom of the stack. That is the leftmost unclosed bracket.
  3. Otherwise print `OK`.
- **Input handling:** `getline` does not produce an extra empty line when the input ends with `\n`. A stray trailing `\r` is stripped, since it cannot be part of valid input.

```cpp
#include <bits/stdc++.h>
using namespace std;
int main(){
    ios::sync_with_stdio(false);cin.tie(nullptr);
    string line;
    string out;
    while(getline(cin,line)){
        if(!line.empty()&&line.back()=='\r')line.pop_back();
        vector<pair<char,int>> st;
        bool inStr=false;int strCol=0;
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
                char o = c==')'?'(':(c==']'?'[':'{');
                if(st.empty()||st.back().first!=o){
                    out+="ERR "+to_string(i+1)+" unexpected "+c+"\n";
                    err=true;break;
                }
                st.pop_back();
            }
        }
        if(err)continue;
        if(inStr){out+="ERR "+to_string(strCol)+" unterminated string\n";continue;}
        if(!st.empty()){out+="ERR "+to_string(st[0].second)+" unclosed "+st[0].first+"\n";continue;}
        out+="OK\n";
    }
    cout<<out;
    return 0;
}
```