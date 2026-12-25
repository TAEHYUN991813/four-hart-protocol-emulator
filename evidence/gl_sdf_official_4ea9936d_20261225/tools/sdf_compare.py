# 두 SDF 의 지연 항목을 줄 단위로 비교해 바뀐 수와 최대 차를 내는 일회용 스크립트
import re,sys
a=open(sys.argv[1]).read().splitlines(); b=open(sys.argv[2]).read().splitlines()
num=re.compile(r'-?\d+\.\d+|-?\d+')
ch=0; mx=0; mxl=None; tot=0; struct=0
for x,y in zip(a,b):
    if x==y: continue
    if ('IOPATH' in x or 'INTERCONNECT' in x) and ('IOPATH' in y or 'INTERCONNECT' in y):
        p=[float(v) for v in re.findall(r'\(([^()]*)\)',x) for v in v.split(':') if v]; q=[float(v) for v in re.findall(r'\(([^()]*)\)',y) for v in v.split(':') if v]
        if len(p)!=len(q): struct+=1; continue
        d=max(abs(i-j) for i,j in zip(p,q)) if p else 0
        ch+=1; tot+=d
        if d>mx: mx=d; mxl=(x.strip(),y.strip())
    else: struct+=1
print(f"lines {len(a)} {len(b)} delay entries changed {ch}, max abs delta {mx:.3f} ns, mean of changed {tot/max(ch,1):.4f} ns, other changed lines {struct}")
print(" max at:", mxl)
