# 결정 2 대상: MUT6 최종 표의 생존(공백·미도달·판정 불가) 236 에서 sub2 공백 시험이 잡은 109 를 뺀 변이 목록을 쓰는 도구
import json, os, sys, collections, io, contextlib
JS = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102"
M, G, X = JS + "/32_MUT6_20261119", JS + "/35_MUT6GAP_20261121", JS + "/36_MUT6_MISSED41_20261121"
os.chdir(M)
sys.argv = ["final_tables.py", JS + "/07_WT/mut6/tools/mutation"]
src = open("final_tables.py").read().split("\nout = []")[0]
src = src.replace('mr.report(', 'None and mr.report(')
g = {"__file__": M + "/final_tables.py"}
with contextlib.redirect_stdout(io.StringIO()):
    exec(src, g)
rows = g["rows"]
surv = sorted(i for i, (m, s) in rows.items() if s in ("gap", "unreached", "undetermined") and m["tier"] != "control")
gk = set(json.load(open(G + "/gap_result.json"))["killed"])
tg = [i for i in surv if i not in gk]
print(len(surv), len(gk & set(surv)), len(tg), collections.Counter(rows[i][1] for i in tg))
json.dump({"targets": tg, "status": {i: rows[i][1] for i in tg}}, open(X + "/targets.json", "w"), indent=1)
