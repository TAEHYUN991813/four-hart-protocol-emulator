#!/usr/bin/env python3
# 입력 대조군의 모의 캡처(변화 표본)에서, 주기 표본(8,192 clock 마다)의 위상 8,192 가지마다 판정기의 첫 불일치 clock 을 계산해 phase.json 을 쓰는 도구 (inv6g, sub2 12-27)
"""usage: phase.py <control capture csv> <t0 hex> <expected json of the unchanged row> <out phase.json>
Storage rule: a sample at every change of ui_in, uo_out, uio_oe or uio_in, and one more (a repeat) at every clock with ila_ts[12] rising. The changes and the judge's
result on them do not depend on the phase; a repeat can only show a mismatch earlier than the first change that shows one."""
import bisect,json,sys,importlib.util
sp=importlib.util.spec_from_file_location("j","<work>/GATE/allproto_board_20261216/add14b/own_replay_judge_d.py"); m=importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
src,t0,ej,out=sys.argv[1:5]; E=json.load(open(ej)); smp=m.read_csv(src,int(t0,16),None)
# stored for a change = a sample whose (ui_in, uo_out, uio_oe, uio_in) differs from the sample before it; a repeat is a heartbeat
import csv as _c,re as _r
R=list(_c.reader(open(src))); h=[x.strip() for x in R[0]]; ks=[next(i for i,x in enumerate(h) if _r.search(r"(^|/)%s(\[|$)"%k,x)) for k in("ui_in_w","uo_out","uio_oe","uio_in")]
R=[r for r in R[1:] if r and r[0].strip().isdigit()]; assert len(R)==len(smp)
ch=[smp[q] for q in range(len(R)) if q==0 or any(R[q][k]!=R[q-1][k] for k in ks)]
v,i=m.judge(ch,E,0xFFFF,True); F=i["first_mismatch"][0][0]; st=E["steps"]; ck=[s[0] for s in st]; cc=[c for c,_ in ch]
at=lambda c:(lambda k:st[k][1] if k>=0 else None)(bisect.bisect_right(ck,c)-1)
T=[F]*8192
for c in range(F-1,-1,-1):
    k=bisect.bisect_right(cc,c)-1
    if k>=0 and ch[k][1] not in (at(c-1),at(c),at(c+1)): T[c%8192]=c
json.dump({"capture":src.split("/")[-1],"first_change_mismatch":F,"changes_mismatch":i["mismatch"],"first_mismatch_by_phase":T},open(out,"w"))
print("PHASE",src.split("/")[-1][3:-4],"first on changes",F,"earliest",min(T),"phases more than 4 clocks earlier",sum(F-x>4 for x in T))
