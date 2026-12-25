# RESULT.tmpl.md 의 자리표시를 final_tables.md 와 open_cases.json 의 최종 수치로 채워 RESULT.md 를 쓰는 도구
import json, os, re, sys
M = os.path.dirname(os.path.abspath(__file__))
tab = open(os.path.join(M, "final_tables.md")).read()
tot = re.search(r"^\| \*\*합계\*\* \| 1126 \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| ([\d.]+ %) \| ([\d.]+ %) \|$",
                tab, re.M)
inv, kil, tmo, eq, gap, unr, und, raw, adj = tot.groups()
assert (inv, tmo, eq) == ("2", "45", "11"), (inv, tmo, eq)
o = json.load(open(os.path.join(M, "open_cases.json")))
rows = [json.loads(l) for l in open(os.path.join(M, "work", "records.jsonl")) if l.strip()]
feq = {r["id"] for r in rows if r["kind"] == "equiv" and r["result"] == "equivalent"}
undt = sum(d["open_time"] for i, d in o.items() if not d["killed"] and d["open"] and i not in feq)
s = open(os.path.join(M, "RESULT.tmpl.md")).read().split("\n", 1)[1]
for k, v in (("KILLED", kil), ("GAP", gap), ("UNR", unr), ("UND", und), ("RAW", raw), ("ADJ", adj),
             ("UNDH", f"{undt / 3600:,.0f}"), ("TABLES", tab.strip()), ("REST2", sys.argv[1])):
    s = s.replace(f"__{k}__", v)
assert "__" not in re.sub(r"`[^`]*`", "", s), re.findall(r"__\w+__", s)
open(os.path.join(M, "RESULT.md"), "w").write(s)
print(kil, gap, unr, und, raw, adj, f"{undt / 3600:,.0f} h")
