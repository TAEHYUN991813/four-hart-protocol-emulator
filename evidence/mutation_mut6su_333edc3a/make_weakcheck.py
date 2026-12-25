# MUT6-SU weak-check 표본: 죽은 변이를 모듈과 killing case 별로 고르고, 그 case 들을 weak 로 돌릴 id/case 목록을 쓰는 도구
import json, random, re, collections
rows = [json.loads(l) for l in open("work/records.jsonl") if l.strip()]
base = {c["module"] + "." + c["name"]: c["time"] for c in json.load(open("work/baseline.json"))["cases"] if c["verdict"] == "pass"}
muts = {m["id"]: m for m in json.load(open("mutants_main.json"))["mutants"]}
fin = {}
for r in rows:
    if r["kind"] == "final":
        fin[r["id"]] = r
kill = [(i, r["killer"]) for i, r in fin.items() if r["verdict"] == "killed" and r.get("killer") in base
        and base[r["killer"]] <= 30 and not i.startswith("c_")]
random.seed(6)
random.shuffle(kill)
by = collections.defaultdict(list)
for i, c in kill:
    by[(muts[i]["module"], c)].append(i)
pick = []
for k in sorted(by):
    pick += by[k][:3]
# pe_su 쪽이 너무 많으면 줄이고, 다른 모듈은 모두 둔다
su = [i for i in pick if muts[i]["module"] == "pe_su"]
oth = [i for i in pick if muts[i]["module"] != "pe_su"]
random.shuffle(su)
pick = sorted(su[:70] + oth)
cases = sorted({fin[i]["killer"] for i in pick})
open("weakcheck_ids.txt", "w").write(" ".join(pick) + "\n")
open("weakcheck_cases.txt", "w").write("^(" + "|".join(re.escape(c) for c in cases) + ")$\n")
print(len(pick), collections.Counter(muts[i]["module"] for i in pick), len(cases), round(sum(base[c] for c in cases)), "s per run")
