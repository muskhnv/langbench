#include <bits/stdc++.h>
using namespace std;

int main(){
    std::ios::sync_with_stdio(false);
    string s((istreambuf_iterator<char>(cin)), istreambuf_iterator<char>());
    if(!s.empty() && s.back()=='\n') s.pop_back();
    size_t n=s.size(), pos=0;
    vector<vector<string>> recs;
    vector<string> cur;
    while(true){
        string f;
        if(pos<n && s[pos]=='"'){
            pos++;
            while(pos<n){
                if(s[pos]=='"'){
                    if(pos+1<n && s[pos+1]=='"'){ f+='"'; pos+=2; }
                    else { pos++; break; }
                } else f+=s[pos++];
            }
        } else {
            while(pos<n && s[pos]!=',' && s[pos]!='\n') f+=s[pos++];
        }
        cur.push_back(move(f));
        if(pos>=n){ recs.push_back(move(cur)); break; }
        if(s[pos]==','){ pos++; continue; }
        if(s[pos]=='\n'){ pos++; recs.push_back(move(cur)); cur.clear(); continue; }
        pos++;
    }
    if(recs.empty()) return 0;
    vector<string>& hdr=recs[0];
    size_t m=hdr.size();
    string out;
    for(size_t c=0;c<m;c++){
        long long cnt=0, mn=LLONG_MAX, mx=LLONG_MIN, sum=0;
        size_t maxlen=0;
        bool allInt=true;
        for(size_t r=1;r<recs.size();r++){
            if(c>=recs[r].size()) continue;
            const string& v=recs[r][c];
            maxlen=max(maxlen,v.size());
            if(v.empty()) continue;
            cnt++;
            if(allInt){
                size_t i=0; bool neg=false;
                if(v[0]=='-'){neg=true;i=1;}
                if(i>=v.size()){allInt=false;continue;}
                long long val=0; bool ok=true;
                for(;i<v.size();i++){
                    if(v[i]<'0'||v[i]>'9'){ok=false;break;}
                    if(val<(long long)4e17) val=val*10+(v[i]-'0');
                }
                if(!ok){allInt=false;continue;}
                if(neg) val=-val;
                mn=min(mn,val); mx=max(mx,val); sum+=val;
            }
        }
        out+=hdr[c]+": ";
        if(cnt==0) out+="empty\n";
        else if(allInt) out+="int count="+to_string(cnt)+" min="+to_string(mn)+" max="+to_string(mx)+" sum="+to_string(sum)+"\n";
        else out+="text count="+to_string(cnt)+" maxlen="+to_string(maxlen)+"\n";
    }
    cout<<out;
    return 0;
}
