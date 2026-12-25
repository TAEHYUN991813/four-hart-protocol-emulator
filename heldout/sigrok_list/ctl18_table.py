#!/usr/bin/env python3
# 18 행 대조군의 ctl.json 을 읽어 행마다 조건 3·4 의 판정과 다섯 조건 충족 여부를 표(ctl18_summary.tsv, CONTROLS18_RESULT.md)로 쓰는 스크립트
"""usage: python3 ctl18_table.py [runs_ctl18 folder]
Counting rule: PLAN_controls18.md section 4 (a row reaches all five only if every condition it lacked is DETECTED / CAUGHT)."""
import json, os, sys
S = os.path.dirname(os.path.abspath(__file__)); R = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(S)), "evidence", "controls18_ff431522_20261226", "runs")
spec = [l.rstrip("\n").split("\t") for l in open(os.path.join(S, "controls18.tsv")) if not l.startswith("#")]
rows, md = [], []
for f in spec:
    row, need = f[0], f[7].split(",")
    d = json.load(open(os.path.join(R, row, "ctl.json")))
    fl, bg = d.get("flip", {}), d.get("bug", {})
    v3 = fl.get("verdict3", "-") if "3" in need else "on record"
    if "3" not in need and row == "graycode": dec = "sigrok-cli crashed (free(): invalid pointer) on this record"
    else: dec = "%s decoded" % fl.get("decoded_n", "-")
    v4 = bg.get("verdict4", "-") if "4" in need else "on record"
    ok = (v3 in ("DETECTED", "on record")) and (v4 in ("CAUGHT", "on record"))
    notes = []
    if "flip_first" in d: notes.append("first verdict %s, see AMEND" % d["flip_first"].get("verdict3"))
    if row == "ir_nec": notes.append("bug in gen/nec_ir.json (AMEND 1); the .pe copy does not reach the test")
    rows.append([row, ",".join(need), v3, v4, "yes" if ok else "no", dec, "; ".join(notes)])
open(os.path.join(S, "ctl18_summary.tsv"), "w").write("#row\tneed\tcondition3\tcondition4\tall_five\tdecode\tnotes\n" + "\n".join("\t".join(r) for r in rows) + "\n")
md.append("# Controls for the 18 existing rows: results\n")
md.append("Plan and tool stamped 2026-12-26 03:25 KST (PLAN_controls18.md, SHA256SUMS_controls18.txt.ots); amendments 1-3 stamped before the runs they change. Clean copy of ff431522 for every run; nothing in firmware/, test/, src/ changed.\n")
md.append("| Row | Lacked | Condition 3 (flipped record) | Condition 4 (planted bug) | All five now | Decode | Notes |")
md.append("|---|---|---|---|---|---|---|")
for r in rows: md.append("| `%s` | %s | %s | %s | %s | %s | %s |" % tuple(r))
n = sum(r[4] == "yes" for r in rows)
md.append("\n%d of 18 rows now have all five conditions; %s do not." % (n, ", ".join("`%s`" % r[0] for r in rows if r[4] != "yes") or "none"))
open(os.path.join(S, "CONTROLS18_RESULT.md"), "w").write("\n".join(md) + "\n")
print("CTL18_TABLE %d of 18 all five; not: %s" % (n, " ".join(r[0] for r in rows if r[4] != "yes")))
