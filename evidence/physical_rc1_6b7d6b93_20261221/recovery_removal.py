# 최종 run stapostpnr max/min.rpt 에서 recovery/removal 검사 경로의 가장 작은 slack 을 corner 별로 뽑는 스크립트
import re, sys, os
S = sys.argv[1]
print("corner check paths worst_slack_ns endpoint startpoint (report line)")
for c in ("nom_fast_1p32V_m40C", "nom_typ_1p20V_25C", "nom_slow_1p08V_125C"):
    for f, chk in (("max", "recovery"), ("min", "removal")):
        lines = open(os.path.join(S, c, f + ".rpt")).read().split("\n")
        paths = []; cur = None
        for i, l in enumerate(lines):
            if l.startswith("Startpoint:"): cur = {"sp": l.split(":", 1)[1].strip(), "ln": i + 1}
            elif l.startswith("Endpoint:") and cur is not None: cur["ep"] = l.split(":", 1)[1].strip()
            elif cur is not None and re.search(r"slack \((MET|VIOLATED)\)", l):
                cur["slack"] = float(l.split()[0]); paths.append(cur); cur = None
        sel = [p for p in paths if f"({chk} check" in p.get("ep", "")]
        if not sel:
            print(f"{c} {chk} 0 - not in the report"); continue
        w = min(sel, key=lambda p: p["slack"])
        print(f"{c} {chk} {len(sel)} {w['slack']:.6f} {w['ep']} | {w['sp']} ({f}.rpt:{w['ln']})")
