# 보드 캡처(또는 모의)에서 등록 판정기가 틀렸다고 한 표본과 그 주변의 기대값·재생표 행을 보여 주는 분석 도구 (sub2 12-27)
import sys, json, importlib.util, bisect
J="<work>"
sp=importlib.util.spec_from_file_location("j",J+"/GATE/allproto_board_20261216/add14b/own_replay_judge_d.py"); m=importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
b,ev,job=sys.argv[1:4]
E=json.load(open(f"{b}/rexp/{job}.json")); s=m.read_csv(f"{ev}/04_capture_data/{job}.csv",0x10000004,None)
st=E["steps"]; ck=[x[0] for x in st]
at=lambda c: st[bisect.bisect_right(ck,c)-1][1]
P=json.load(open(f"{b}/play/{job}.json")); T=P["table"]; sh=P["shift_clk"]; tk=[r[0]-sh for r in T]
for i,(c,v) in enumerate(s):
    if not 0<=c<=E["end_clk"]: continue
    late = i and s[i-1][1]!=v and s[i-1][1] not in (at(c-2),at(c-1),at(c))
    if v not in (at(c-1),at(c),at(c+1)) or late:
        print("clock",c,"board",v,"expected",at(c-1),at(c),at(c+1),"LATE" if late else "")
        k=bisect.bisect_left(ck,c-4); print("   expected steps",[x for x in st[k:k+8] if x[0]<=c+4])
        k=bisect.bisect_left(tk,c-4); print("   input rows (exact clock, drive P7..P0, enable)",[(round(tk[q],4),format(T[q][2],"08b"),format(T[q][3],"08b")) for q in range(k,min(k+8,len(tk))) if tk[q]<=c+4])
        print("   board samples",[x for x in s[max(0,i-4):i+5]])
