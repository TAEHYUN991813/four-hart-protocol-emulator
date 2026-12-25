# 결정 2: 41 case weak 결과에서 대상 127 의 감염 (변이, case) 쌍과 실변이 비용(기준 시간 합)을 세는 도구
import json, collections
rows = [json.loads(l) for l in open("work/records.jsonl") if l.strip()]
b = json.load(open("work/baseline.json"))["cases"]
base = {c["module"] + "." + c["name"]: c["time"] for c in b}
gr = [r for r in rows if r["kind"] == "weakgroup"][-1]
wc = [r for r in rows if r["kind"] == "weakcase" and r["group"] == gr["group"]]
print("weak cases", len(wc), collections.Counter(r["verdict"] for r in wc), "always", gr["always"])
pairs = collections.defaultdict(list)
for r in wc:
    for i in r["infected"]:
        pairs[i].append(r["case"])
for i in gr["always"]:
    pairs[i] = [r["case"] for r in wc]
st = json.load(open("targets.json"))["status"]
tot = sum(base[c] for cs in pairs.values() for c in cs)
print("infected mutants", len(pairs), "of", len(st), "pairs", sum(map(len, pairs.values())), "cpu_h", round(tot / 3600, 2))
print("by status", collections.Counter(st[i] for i in pairs), "uninfected by status", collections.Counter(st[i] for i in st if i not in pairs))
print("cases", collections.Counter(c for cs in pairs.values() for c in cs).most_common(12))
json.dump({i: sorted(cs) for i, cs in pairs.items()}, open("infected_pairs.json", "w"), indent=1)
print("n baseline entries", len(b), sum(c["verdict"] == "pass" for c in b))
