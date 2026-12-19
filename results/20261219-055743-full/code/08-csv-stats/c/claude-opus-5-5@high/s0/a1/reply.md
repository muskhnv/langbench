The program reads all of standard input into memory and parses it one field at a time.

**Parsing**
- A quoted field is read up to its closing quote. Each `""` inside it becomes one `"`, and commas and newlines in it are kept as part of the value.
- An unquoted field runs until the next `,` or `\n`.
- A `\n` ends a record. If the input ends right after that `\n`, parsing stops, so a trailing newline does not create an empty record.

**Per-column statistics**
- **count:** the number of non-empty values.
- **maxlen:** the longest unescaped length seen.
- **is-integer flag:** cleared as soon as any non-empty value fails the `^-?[0-9]+$` check.
- **min, max, sum:** kept for the integer case.

Each integer is converted with `strtoll`, so leading zeros and `-0` print as plain numbers. Unescaped values are written into a scratch buffer as large as the input, so no field can overflow it.

```c
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static char *s; static size_t n;

/* parse one field starting at *p into out, set *len; return terminator char: ',', '\n', or 0 for EOF */
static int parse_field(size_t *p, char *out, size_t *len){
    size_t i=*p, k=0;
    if(i<n && s[i]=='"'){
        i++;
        while(i<n){
            if(s[i]=='"'){
                if(i+1<n && s[i+1]=='"'){ out[k++]='"'; i+=2; }
                else { i++; break; }
            } else out[k++]=s[i++];
        }
    } else {
        while(i<n && s[i]!=',' && s[i]!='\n') out[k++]=s[i++];
    }
    out[k]=0; *len=k;
    int t=0;
    if(i<n){ t=s[i]; i++; }
    *p=i;
    return t;
}

static int is_int(const char *v, size_t len){
    size_t i=0;
    if(i<len && v[i]=='-') i++;
    if(i>=len) return 0;
    for(;i<len;i++) if(v[i]<'0'||v[i]>'9') return 0;
    return 1;
}

int main(void){
    size_t cap=1<<20; n=0; s=malloc(cap);
    size_t r;
    while((r=fread(s+n,1,cap-n,stdin))>0){ n+=r; if(n==cap){ cap*=2; s=realloc(s,cap);} }
    char *buf=malloc(n+2);
    size_t p=0, len;
    /* header */
    int ncol=0, capc=16;
    char **hdr=malloc(sizeof(char*)*capc);
    for(;;){
        int t=parse_field(&p,buf,&len);
        if(ncol==capc){ capc*=2; hdr=realloc(hdr,sizeof(char*)*capc); }
        hdr[ncol]=malloc(len+1); memcpy(hdr[ncol],buf,len+1); ncol++;
        if(t!=',') break;
    }
    long long *cnt=calloc(ncol,sizeof(long long)), *mn=calloc(ncol,sizeof(long long)),
              *mx=calloc(ncol,sizeof(long long)), *sm=calloc(ncol,sizeof(long long));
    size_t *ml=calloc(ncol,sizeof(size_t));
    int *isint=malloc(sizeof(int)*ncol);
    for(int c=0;c<ncol;c++) isint[c]=1;
    while(p<n){
        int c=0;
        for(;;){
            int t=parse_field(&p,buf,&len);
            if(c<ncol){
                if(len>ml[c]) ml[c]=len;
                if(len>0){
                    if(isint[c] && is_int(buf,len)){
                        long long v=strtoll(buf,NULL,10);
                        if(cnt[c]==0){ mn[c]=mx[c]=v; }
                        else { if(v<mn[c])mn[c]=v; if(v>mx[c])mx[c]=v; }
                        sm[c]+=v;
                    } else isint[c]=0;
                    cnt[c]++;
                }
            }
            c++;
            if(t!=',') break;
        }
    }
    for(int c=0;c<ncol;c++){
        if(cnt[c]==0) printf("%s: empty\n",hdr[c]);
        else if(isint[c]) printf("%s: int count=%lld min=%lld max=%lld sum=%lld\n",hdr[c],cnt[c],mn[c],mx[c],sm[c]);
        else printf("%s: text count=%lld maxlen=%zu\n",hdr[c],cnt[c],ml[c]);
    }
    return 0;
}
```