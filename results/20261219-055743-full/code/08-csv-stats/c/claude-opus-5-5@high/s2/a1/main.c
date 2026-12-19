#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static char *in; static size_t n, p;
static char *buf; static size_t bl, bc;

static void push(char c){
    if(bl+1>=bc){bc=bc?bc*2:256;buf=realloc(buf,bc);}
    buf[bl++]=c;
}

/* parse one field into buf; returns terminator: ',' or '\n' or 0 (EOF) */
static int field(void){
    bl=0;
    if(p<n && in[p]=='"'){
        p++;
        while(p<n){
            if(in[p]=='"'){
                if(p+1<n && in[p+1]=='"'){push('"');p+=2;}
                else {p++;break;}
            } else push(in[p++]);
        }
    } else {
        while(p<n && in[p]!=',' && in[p]!='\n') push(in[p++]);
    }
    if(p<n){char c=in[p++];buf[bl]=0;return c;}
    if(bc==0)push(0),bl=0;
    buf[bl]=0;
    return 0;
}

int main(void){
    size_t cap=1<<20; in=malloc(cap);
    size_t r;
    while((r=fread(in+n,1,cap-n,stdin))>0){n+=r;if(n==cap){cap*=2;in=realloc(in,cap);}}
    char **hdr=NULL; int nc=0,hc=0;
    for(;;){
        int t=field();
        if(nc>=hc){hc=hc?hc*2:8;hdr=realloc(hdr,hc*sizeof(char*));}
        hdr[nc]=malloc(bl+1);memcpy(hdr[nc],buf,bl);hdr[nc][bl]=0;nc++;
        if(t!=',')break;
    }
    long long *cnt=calloc(nc,sizeof(long long)),*mn=calloc(nc,sizeof(long long)),
              *mx=calloc(nc,sizeof(long long)),*sm=calloc(nc,sizeof(long long));
    size_t *ml=calloc(nc,sizeof(size_t));
    int *isint=malloc(nc*sizeof(int));
    for(int i=0;i<nc;i++)isint[i]=1;
    while(p<n){
        int col=0;
        for(;;){
            int t=field();
            if(col<nc && bl>0){
                cnt[col]++;
                if(bl>ml[col])ml[col]=bl;
                if(isint[col]){
                    size_t i=0;int neg=0;
                    if(buf[0]=='-'){neg=1;i=1;}
                    int ok=(i<bl);
                    long long v=0;
                    for(;i<bl;i++){
                        if(buf[i]<'0'||buf[i]>'9'){ok=0;break;}
                        if(v<(long long)4e17) v=v*10+(buf[i]-'0');
                    }
                    if(!ok)isint[col]=0;
                    else{
                        if(neg)v=-v;
                        if(cnt[col]==1){mn[col]=mx[col]=v;}
                        else{if(v<mn[col])mn[col]=v;if(v>mx[col])mx[col]=v;}
                        sm[col]+=v;
                    }
                }
            }
            col++;
            if(t!=',')break;
        }
    }
    for(int i=0;i<nc;i++){
        if(cnt[i]==0) printf("%s: empty\n",hdr[i]);
        else if(isint[i]) printf("%s: int count=%lld min=%lld max=%lld sum=%lld\n",hdr[i],cnt[i],mn[i],mx[i],sm[i]);
        else printf("%s: text count=%lld maxlen=%zu\n",hdr[i],cnt[i],ml[i]);
    }
    return 0;
}
