# 한 걸음 귀납 증명의 대조군을 고르는 스크립트: 증명할 변이의 마스크를 그대로 쓰되, 시험이 잡은 가장 가까운 변이에 붙임 (EQUAL 이 나오면 안 됨)
"""usage: mk_controls.py spec.json final.ids mutants.json status.json caught.txt out.json out.ids
For every mutant of final.ids: the nearest mutant (by line, then by id) of the same file that a test has caught, each one used once,
gets the masks and facts of that mutant. A mask only says what the proof does not compare, so a wrong mask must end in NOT PROVED,
never in EQUAL. caught.txt: mutants caught after the campaign, one id in each line."""
import json
import sys

spec, ids = json.load(open(sys.argv[1])), open(sys.argv[2]).read().split()
M = {m["id"]: m for m in json.load(open(sys.argv[3], encoding="utf-8"))["mutants"]}
st = json.load(open(sys.argv[4]))
caught = {i for i, s in st.items() if s == "killed"} | set(open(sys.argv[5]).read().split())
used, out = set(), {}
for i in ids:
    m = M[i]
    c = min((x for x in caught if x in M and M[x]["file"] == m["file"] and M[x]["module"] == m["module"] and x not in used),
            key=lambda x: (abs(M[x]["line"] - m["line"]), x))
    used.add(c)
    out[c] = spec.get(i, {})
    print(i, m["line"], "->", c, M[c]["line"], M[c]["desc"], sep="\t")
json.dump(out, open(sys.argv[6], "w"), indent=1)
open(sys.argv[7], "w").write("\n".join(out) + "\n")
