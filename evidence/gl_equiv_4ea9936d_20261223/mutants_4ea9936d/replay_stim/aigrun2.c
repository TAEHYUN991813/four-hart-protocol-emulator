// (aigrun.c 사본: 줄마다 찍지 않고 bad 와 cons 가 처음 1 이 되는 step 과 요약만 찍음, sub2 12-23) binary AIGER(aig) 을 읽어 step 별 입력 벡터 파일로 시뮬하고 각 step 의 출력 비트를 찍는 작은 시뮬레이터 (sub2, aigsim 대조용; latch 초기값은 0 또는 파일의 init)
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static unsigned getd(FILE *f){unsigned x=0,i=0;int c;while((c=getc(f))&0x80){x|=(c&0x7f)<<(7*i++);}return x|(c<<(7*i));}
int main(int argc,char**argv){
  FILE*f=fopen(argv[1],"rb"); unsigned M,I,L,O,A; char h[256];
  if(fscanf(f,"aig %u %u %u %u %u",&M,&I,&L,&O,&A)!=5){fprintf(stderr,"bad header\n");return 2;}
  fgets(h,sizeof h,f);
  unsigned *ln=malloc(L*4),*li=malloc(L*4),*on=malloc(O*4),*a0=malloc(A*4),*a1=malloc(A*4);
  for(unsigned i=0;i<L;i++){char b[64];fgets(b,64,f);unsigned x,y;int k=sscanf(b,"%u %u",&x,&y);ln[i]=x;li[i]=(k==2)?y:0;}
  for(unsigned i=0;i<O;i++){char b[64];fgets(b,64,f);on[i]=atoi(b);}
  for(unsigned i=0;i<A;i++){unsigned lhs=2*(I+L+i+1);unsigned d0=getd(f),d1=getd(f);a0[i]=lhs-d0;a1[i]=a0[i]-d1;}
  unsigned char*v=calloc(M+1,1); // value of variable
  for(unsigned i=0;i<L;i++) v[I+1+i]=(li[i]==1);
  long first[8]={-1,-1,-1,-1,-1,-1,-1,-1}; unsigned long ones[8]={0};
  FILE*s=fopen(argv[2],"r"); char*line=malloc(I+16); unsigned step=0; unsigned char*nx=malloc(L);
  #define LIT(l) (v[(l)>>1]^((l)&1))
  while(fgets(line,I+16,s)){ if(strlen(line)<I) continue;
    for(unsigned i=0;i<I;i++) v[i+1]=line[i]=='1';
    for(unsigned i=0;i<A;i++) v[I+L+i+1]=LIT(a0[i])&LIT(a1[i]);
    for(unsigned i=0;i<O;i++){ if(LIT(on[i])){ if(first[i]<0) first[i]=step; ones[i]++; } }
    for(unsigned i=0;i<L;i++) nx[i]=LIT(ln[i]);
    for(unsigned i=0;i<L;i++) v[I+1+i]=nx[i];
    step++; }
  printf("steps %u",step); for(unsigned i=0;i<O&&i<8;i++) printf("  out%u first_1 %ld ones %lu",i,first[i],ones[i]); putchar('\n');
  return 0; }
