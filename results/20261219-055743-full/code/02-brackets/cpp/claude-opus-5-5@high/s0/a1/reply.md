Each line is scanned once, left to right, with a stack of the open brackets.

**Outside a string**
- A `"` starts a string; remember its column.
- An opening bracket is pushed onto the stack together with its column.
- A closing bracket must match the top of the stack. If the stack is empty or the top doesn't match, print `ERR <col> unexpected <char>` and stop scanning that line.
- Any other character, including a backslash, is ignored.

**Inside a string**
- A backslash skips the next character. If the backslash is the last character on the line, there is nothing to escape, and the string simply stays unterminated.
- A `"` ends the string.

**At the end of the line**, the checks run in this order:
1. If we are still inside a string, report `unterminated string` at the column of the opening quote.
2. Otherwise, if the stack is not empty, report `unclosed` for the bottom of the stack. The bottom entry is the leftmost bracket still open.
3. Otherwise, print `OK`.

**Input handling**
- Lines are read with `getline`. If the input ends without a final newline, that last partial line still counts as a line, which is fine.
- Any `\r` is stripped from the line. The input is stated to be printable ASCII, so this does no harm.

```cpp
#include <bits/stdc++.h>
using namespace std;
int main(){
    ios::sync_with_stdio(false);cin.tie(nullptr);
    string line; string out;
    vector<pair<char,int>> st;
    while(getline(cin,line)){
        if(!line.empty()&&line.back()=='\r') line.pop_back();
        st.clear();
        bool inStr=false; int strCol=0; bool done=false;
        size_t n=line.size();
        for(size_t i=0;i<n;i++){
            char c=line[i];
            int col=(int)i+1;
            if(inStr){
                if(c=='\\'){ if(i+1<n) i++; }
                else if(c=='"') inStr=false;
                continue;
            }
            if(c=='"'){inStr=true;strCol=col;}
            else if(c=='('||c=='['||c=='{') st.push_back({c,col});
            else if(c==')'||c==']'||c=='}'){
                char o = c==')'?'(':(c==']'?'[':'{');
                if(st.empty()||st.back().first!=o){
                    out+="ERR "+to_string(col)+" unexpected "+c+"\n";
                    done=true;break;
                }
                st.pop_back();
            }
        }
        if(done) continue;
        if(inStr) out+="ERR "+to_string(strCol)+" unterminated string\n";
        else if(!st.empty()) out+="ERR "+to_string(st[0].second)+" unclosed "+st[0].first+"\n";
        else out+="OK\n";
    }
    cout<<out;
}
```