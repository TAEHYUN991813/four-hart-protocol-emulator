# 보드 host ILA CSV 에서 CS/SCK edge 시각과 byte 사이 간격을 재는 판독 스크립트
import csv, sys
T = 1000/300
for path in sys.argv[1:]:
    rows = list(csv.reader(open(path)))[2:]
    pad = [int(r[3],16) for r in rows]; drv=[int(r[4],16) for r in rows]
    b = lambda v,k: (v>>k)&1
    ev=[]
    for i in range(1,len(pad)):
        for k,name in ((5,'CS'),(2,'SCK')):
            if b(pad[i],k)!=b(pad[i-1],k): ev.append((i,name,b(pad[i],k)))
    cs=[e for e in ev if e[1]=='CS']; sck=[e for e in ev if e[1]=='SCK']
    rises=[e[0] for e in sck if e[2]==1]; falls=[e[0] for e in sck if e[2]==0]
    per=[ (rises[i+1]-rises[i])*T for i in range(len(rises)-1)]
    print(path, 'n=',len(pad),'CS edges', [(round(e[0]*T),e[2]) for e in cs], 'rises',len(rises))
    if rises:
        print('  first rise at %.0f ns, last fall %.0f ns'%(rises[0]*T, falls[-1]*T if falls else -1))
        from collections import Counter
        print('  rise-rise periods (ns) histogram', sorted(Counter(round(p,-1) for p in per).items()))
        hi=[(falls[j]-rises[j])*T for j in range(min(len(rises),len(falls))) if falls[j]>rises[j]]
        print('  high widths', sorted(Counter(round(x,-1) for x in hi).items()))
        if cs:
            for e in cs:
                if e[2]==0:
                    nxt=[r for r in rises if r>e[0]]
                    if nxt: print('  CS fall -> first SCK rise %.0f ns'%((nxt[0]-e[0])*T))
                else:
                    prv=[f for f in falls if f<e[0]]
                    if prv: print('  last SCK fall -> CS rise %.0f ns'%((e[0]-prv[-1])*T))
