#!/usr/bin/env python3
# 8시간 시험의 라운드 묶음을 하나씩 풀어 판정기와 둘째 세기를 다시 돌리고, 라운드 기록(SOAK_lines.txt)과 견주는 도구
"""usage: check_rounds.py <evidence folder> [--json out.json]
For each round: unpack rounds/<round>.tar.xz into a temporary folder, call tools/judge_units.py and tools/recount_units.py with
plans/<round>.tsv, and compare both with each other and with the line of run/SOAK_lines.txt. A row that both call wrong is named and
counted. Last line: CHECK_ROUNDS AGREE|DIFFER with the counts."""
import json, os, re, subprocess, sys, tarfile, tempfile
E = sys.argv[1]; J = sys.argv[sys.argv.index("--json") + 1] if "--json" in sys.argv else None
lines = [m.groups() for m in (re.match(r"SOAK_ROUND (round_\d+) from_s (\d+) to_s (\d+) folder (\S+) (.*)", l) for l in open(E + "/run/SOAK_lines.txt", encoding="utf8")) if m]
kinds, rounds, bad, ctl, ctl_ok, a_round, wrong = {}, {}, 0, 0, 0, 0, []
for name, s, e, folder, rest in lines:
    if folder == "-":
        print(f"{name} did not finish: {rest.replace('NOT_FINISHED', '').strip()}"); continue
    with tempfile.TemporaryDirectory() as t:
        with tarfile.open(f"{E}/rounds/{name}.tar.xz") as a:
            for i in a.getmembers():
                p = os.path.normpath(i.name)
                if not i.isfile() or p.startswith(("/", "..")): sys.exit(f"CHECK_ROUNDS FAIL unexpected entry {i.name} in {name}")
                os.makedirs(os.path.dirname(f"{t}/{p}") or t, exist_ok=True); open(f"{t}/{p}", "wb").write(a.extractfile(i).read())
        plan = f"{E}/plans/{name}.tsv"
        j = subprocess.run([sys.executable, "-B", E + "/tools/judge_units.py", plan, t], capture_output=True, text=True).stdout
        subprocess.run([sys.executable, "-I", "-B", E + "/tools/recount_units.py", plan, t + "/run_main", t + "/03_logs", "--json", t + "/r.json"], capture_output=True, text=True)
        F = json.load(open(t + "/r.json"))
    row = {l.split()[1]: l.split()[2] for l in j.splitlines() if l.startswith("ROW ")}; last = j.strip().split("\n")[-1]
    same = row == {x["row"]: x["verdict"] for x in F["rows"]} and last.strip() == rest.strip(); bad += not same
    c = [x for x in F["rows"] if x["row"].startswith("ctl_")]; ctl += len(c); ctl_ok += sum(x["verdict"] == "PASS" for x in c); a_round = len(c)
    rounds[name] = {"pass": sum(v == "PASS" for v in row.values()), "of": len(row)}
    for x in F["rows"]:
        if not x["row"].startswith("ctl_"):
            k = kinds.setdefault(x["row"].split("_")[0], {"rows": 0, "all": 0, "right": 0}); k["rows"] += 1; k["all"] += x["all"] or 0; k["right"] += x["right"] or 0; k["rows_wrong"] = k.get("rows_wrong", 0) + (x["verdict"] != "PASS")
        if x["verdict"] != "PASS": wrong.append({"round": name, "row": x["row"], "judge": next(l for l in j.splitlines() if l.startswith("ROW " + x["row"] + " ")), "count": x["note"]})
    print(f"{name} judge and second count agree: {'yes' if same else 'NO'}; {last}")
for w in wrong: print(f"wrong in {w['round']}: {w['judge']}")
print(f"CHECK_ROUNDS {'AGREE' if not bad and rounds else 'DIFFER'} rounds {len(rounds)}, rows {sum(k['rows'] for k in kinds.values())}, wrong {sum(not w['row'].startswith('ctl_') for w in wrong)}, controls noticed {ctl_ok} of {ctl}")
if J:
    d = re.search(r"board_g474_units_c16c4d8b_(\d{8})", open(E + "/registration/PREREG_soak.md", encoding="utf8").read())
    json.dump({"kinds": kinds, "rounds": rounds, "controls": ctl, "controls_ok": ctl_ok, "controls_a_round": a_round, "wrong": wrong, "units_day": d[1] if d else "?"}, open(J, "w"), indent=1)
sys.exit(0 if not bad and rounds else 1)
