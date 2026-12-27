# 첫 실행의 보드 대조군과 새 모의 캡처의 전체 불일치 수를, 보드의 주기 표본 위상을 맞춰 견주는 분석 (sub2 12-27)
import glob,json,bisect,collections,importlib.util
A="<work>"; R=A+"/40_BOARD_EVIDENCE_20261119/board_inv5_v4_8ead8296_20261227_1806/run1/04_capture_data/"
sp=importlib.util.spec_from_file_location("j",A+"/GATE/allproto_board_20261216/add14b/own_replay_judge_d.py"); m=importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
def changes(s):
    o=[]
    for c,v in s:
        if not o or o[-1][1]!=v:o.append((c,v))
    return o
same=0;n=0
for f in sorted(glob.glob("rexp/*__in.phase.json")):
    k=f[5:-11]; E=json.load(open(f"rexp/{k[:-4]}.json"))
    try: b=m.read_csv(R+k+".csv",0x10000004,None)
    except FileNotFoundError: continue
    s=m.read_csv(f"ctlcsv/{k}.csv",int(open(f"ctlcsv/{k}.t0").read(),16),None); w=lambda x:[y for y in x if 0<=y[0]<=E["end_clk"]]
    cb,cs=changes(w(b)),changes(w(s)); n+=1; same+=cb==cs
    ph=collections.Counter(c%8192 for (c,v),(_,p) in zip(b[1:],b) if v==p and c>0).most_common(1)[0][0]
    import csv as _c
    Q=[r for r in list(_c.reader(open(f"ctlcsv/{k}.csv")))[1:] if r and r[0].strip().isdigit()]; ch=[s[q] for q in range(len(Q)) if q==0 or Q[q][4:8]!=Q[q-1][4:8]]; cc=[c for c,_ in ch]; have=set(cc); s2=sorted(ch+[(c,ch[bisect.bisect_right(cc,c)-1][1]) for c in range(ph-8192*3,E["end_clk"]+8192,8192) if c not in have and c>cc[0]])
    d=next((i for i,(x,y) in enumerate(zip(cb,cs)) if x!=y),None)
    print(k[7:],"board mismatches",m.judge(b,E,65535,True)[1]["mismatch"],"| RTL at its own phase",m.judge(s,E,65535,True)[1]["mismatch"],"| RTL at the board's phase",m.judge(s2,E,65535,True)[1]["mismatch"],"| change lists",len(cb),len(cs),"same" if cb==cs else f"first difference {cb[d]} {cs[d]}" if d is not None else "length differs",flush=True)
print("change lists the same:",same,"of",n)
