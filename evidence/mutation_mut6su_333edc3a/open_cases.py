# MUT6-SU 생존 변이마다 아직 확인하지 않은 case(실행도 안 했고 weak 미감염도 아닌 case)와 그 기준 시간을 집계하는 도구
import json, sys, os, collections
M = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, sys.argv[1])
from mutrun import load_shadow
W = os.path.join(M, "work")
rows = [json.loads(l) for l in open(os.path.join(W, "records.jsonl")) if l.strip()]
base = {c["module"] + "." + c["name"]: c["time"] for c in json.load(open(os.path.join(W, "baseline.json")))["cases"] if c["verdict"] == "pass"}
muts = {m["id"]: m for m in json.load(open(os.path.join(M, "mutants_main.json")))["mutants"]}
surv = open(os.path.join(M, "survivors_for_weak.txt")).read().split()
real, killed = {}, set()
for r in rows:
    if r["kind"] == "reset":
        real.pop(r["id"], None); killed.discard(r["id"])
    if r["kind"] == "case" and r["verdict"] != "cancelled":
        real.setdefault(r["id"], set()).add(r["case"])
        if r["verdict"] in ("fail", "timeout", "error"):
            killed.add(r["id"])
sh = load_shadow(rows)
weakmon = set()
for r in rows:
    if r["kind"] == "weakgroup":
        weakmon |= set(r.get("always", []))
out = {}
for i in surv:
    rc = real.get(i, set())
    inf = {c for c, d in sh.get(i, {}).items() if d}
    unin = {c for c, d in sh.get(i, {}).items() if d is False}
    left = set(base) - rc - unin
    out[i] = {"module": muts[i]["module"], "killed": i in killed, "run": len(rc), "uninfected": len(unin),
              "infected_cases": sorted(inf), "open": sorted(left), "open_time": round(sum(base[c] for c in left), 1),
              "weak_seen": i in sh}
json.dump(out, open(os.path.join(M, "open_cases.json"), "w"), indent=1)
cnt = collections.Counter()
for i, d in out.items():
    k = "killed?" if d["killed"] else ("no_weak" if not d["weak_seen"] else ("closed" if not d["open"] else "open"))
    cnt[k] += 1
print(cnt)
bins = collections.Counter()
for i, d in out.items():
    if d["open"]:
        t = d["open_time"]; bins["<=60s" if t <= 60 else "<=600s" if t <= 600 else "<=3600s" if t <= 3600 else ">3600s"] += 1
print(bins, "total open time", round(sum(d["open_time"] for d in out.values())), "s")
print("always", sorted(weakmon), [i for i, d in out.items() if not d["weak_seen"]])
