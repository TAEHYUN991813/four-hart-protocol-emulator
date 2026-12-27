#!/usr/bin/env python3
# 보드 전 검사: own 행마다 RTL 모의 캡처가 등록 기대값에 PASS 인지, 입력 대조군마다 반응이 진짜 행과 구별되는지, 대조군 수가 기대한 수와 같은지 보는 도구 (inv6g, sub2 12-27)
"""usage: inv6g_mockcheck.py <bundle folder>      reads replay/inv5_rows.tsv, replay/expected_counts.tsv, log/<job>.pipe.txt, rexp/
own row: the log says REPLAY <job> SAME and BOARD_OWN_JUDGE:PASS for the RTL capture, and the expected-value control FAIL.
input control: at least 10 mismatches in the RTL capture (the unchanged row has 0), <job>.predict and <job>.phase.json agree with the log.
counts: own rows and input controls are those of expected_counts.tsv, and every own row has its control. Last line MOCKCHECK PASS or FAIL."""
import json,os,re,sys
D=sys.argv[1]; bad=[]; rows=[l.rstrip("\n").split("\t") for l in open(D+"/replay/inv5_rows.tsv") if l[0]!="#"][1:]
own=[r[0] for r in rows if r[2]=="own"]; inn=[r[0] for r in rows if r[2]=="ownin"]; want=dict(l.split() for l in open(D+"/replay/expected_counts.tsv"))
if len(own)!=int(want["own"]) or len(inn)!=int(want["ownin"]): bad.append("rows own %d ownin %d, expected %s %s"%(len(own),len(inn),want["own"],want["ownin"]))
bad+=["no input control for "+j for j in own if j+"__in" not in inn]
least=None
for j in own:
    t=open(f"{D}/log/{j}.pipe.txt",errors="replace").read()
    if not re.search(rf"^REPLAY {j} SAME ",t,re.M): bad.append(j+": replay not SAME")
    v=re.findall(rf"^ALLPROTO {j} BOARD_OWN_JUDGE:(\w+) run={j} ",t,re.M)
    if v!=["PASS"]: bad.append(f"{j}: RTL capture {v}")
    if re.findall(rf"^ALLPROTO {j} BOARD_OWN_JUDGE:(\w+) run={j}_neg ",t,re.M)!=["FAIL"]: bad.append(j+": expected-value control not FAIL")
    if j+"__in" in inn:
        m=re.findall(rf"^PREDICT {j}__in first mismatch \[(\d+), .*\] count (\d+)",t,re.M); p=int(open(f"{D}/rexp/{j}__in.predict").read().split()[1]); h=json.load(open(f"{D}/rexp/{j}__in.phase.json"))
        if len(m)!=1 or int(m[0][0])!=p or int(m[0][1])<10: bad.append(f"{j}__in: prediction {m} against {p}"); continue
        T=h["first_mismatch_by_phase"]; least=min(least or 1<<30,int(m[0][1]))
        if len(T)!=8192 or max(T)!=h["first_change_mismatch"] or p not in T: bad.append(j+"__in: phase table")
for b in bad: print("BAD",b)
print("MOCKCHECK %s own %d input controls %d, fewest mismatches of a control %s, problems %d"%("PASS" if not bad else "FAIL",len(own),len(inn),least,len(bad)))
sys.exit(bool(bad))
