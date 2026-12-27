# 틀린 clock 주변에서 tb 의 핀 방향, 시험 쪽 구동, 칩 출력을 시뮬레이션 파형에서 읽어 프레임 안의 자리를 보여 주는 도구 (sub2 12-27)
import sys
vcd=sys.argv[1]; want=[int(x) for x in sys.argv[2:]]
N=("uo_out","uio_oe","uio_out","ext_oe_m","ext_out_m","bus","rst_n"); ids={};d=0;cur={n:"0" for n in N};t=0;t0=None;ev=[];scale=None
f=open(vcd)
for l in f:
    if l.startswith("$timescale"):
        x=(l+next(f)).replace("$timescale","").replace("$end","").split(); u="".join(x); n="".join(c for c in u if c.isdigit()); scale=int(n)*{"ns":1,"ps":1e-3,"fs":1e-6}[u[len(n):]]
    elif l.startswith("$scope"): d+=1
    elif l.startswith("$upscope"): d-=1
    elif l.startswith("$var") and d==1 and l.split()[4] in N: ids[l.split()[3]]=l.split()[4]
    elif l.startswith("$enddef"): break
for l in f:
    if l[0]=="#": t=int(l[1:])*scale
    else:
        k=l[1:].split() if l[0]=="b" else [l[0],l[1:].strip()]
        n=ids.get(k[-1])
        if n:
            cur[n]=k[0]
            if n=="rst_n" and k[0]=="1" and t0 is None: t0=t
            if t0 is not None: ev.append(((t-t0)/20,dict(cur)))
p=lambda s:int(s.replace("x","0").replace("z","1"),2)
bus=[];last=None;oe=set()
for c,s in ev:
    b=p(s["bus"])&3; o=p(s["uio_oe"])&3; e=p(s["ext_oe_m"])&3
    if (b,o,e)!=last: bus.append((c,b&1,b>>1,o,e)); last=(b,o,e)
for w in want:
    i=max(k for k,x in enumerate(bus) if x[0]<=w+1.5)
    s=i                                   # 프레임의 시작 = 앞서 두 선이 2 us(100 clock) 넘게 high 였던 뒤의 첫 변화
    while s>0 and not (bus[s-1][1]==bus[s-1][2]==1 and bus[s][0]-bus[s-1][0]>25): s-=1
    st=bus[s][0]
    print("clock %d: chip drives P1P0 %s, test drives %s; frame started at clock %.3f, so %.1f bits of 150 ns into it"%(w,format(bus[i][3],"02b"),format(bus[i][4],"02b"),st,(w+1-st)*20/150))
    print("   exact changes (clock, P, N):",[(round(c,4),a,b) for c,a,b,_,_ in bus[i-3:i+3]])
