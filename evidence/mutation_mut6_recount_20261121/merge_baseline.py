# MUT6 baseline(789 pass)에 관문으로 통과한 빠진 41 case 를 덧붙여 work/baseline.json 을 쓰는 도구
import json, sys
JS = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102"
X = JS + "/36_MUT6_MISSED41_20261121"
b = json.load(open(JS + "/32_MUT6_20261119/work/baseline.json"))
g = json.load(open(X + "/gate/baseline.json"))["cases"]
have = {c["module"] + "." + c["name"] for c in b["cases"]}
want = {x["case"] for x in json.load(open(X + "/mut6_missed41.json"))}
new = [c for c in g if c["module"] + "." + c["name"] in want and c["module"] + "." + c["name"] not in have]
bad = [c["module"] + "." + c["name"] for c in new if c["verdict"] != "pass"]
print(len(g), "gate cases", len(new), "new", "not pass:", bad)
if bad or len(new) != 41:
    sys.exit(1)
for c in new:
    c["detail"] = "gate run in sandbox (mut6m41, 2026-11-21); " + c.get("detail", "")
b["cases"] += new
import os; os.makedirs(X + "/work", exist_ok=True)
json.dump(b, open(X + "/work/baseline.json", "w"), indent=1)
print(len(b["cases"]), "cases in merged baseline")
