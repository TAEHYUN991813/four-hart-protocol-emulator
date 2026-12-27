# step_equiv.py 의 반례 하나를 다시 계산해 깨진 신호와 원하는 신호의 값(원본, 변이)을 보이는 도구
"""usage: st_look.py <work dir of the mutant> <a.json of the original> <spec.json> <mutant> <base|step> [regex of net names]"""
import json
import os
import re
import sys

sys.path.insert(0, "tools")
import step_equiv as T    # noqa: E402
w, a, sp, m, tag = sys.argv[1:6]
rx = re.compile(sys.argv[6]) if len(sys.argv) > 6 else None
spec = json.load(open(sp)).get(m, {})
top = lambda f: next(iter(json.load(open(f))["modules"].values())) if len(json.load(open(f))["modules"]) == 1 else max(json.load(open(f))["modules"].values(), key=lambda v: len(v["cells"]))
M = top(a)
T.add_flat(M, spec.get("flat", {}), w, int(os.environ.get("CORE", "18"))) if spec.get("flat") else None
A, B = T.Net(M), T.Net(top(w + "/b.json"))
pos, n, unk, (na, nb, nn) = T.build(w, tag, A, B, tag == "base", spec.get("flat", {}).get("free", ()))
show = []
if rx:
    for nm, v in A.M["netnames"].items():
        if rx.search(nm) and not nm.startswith("$"):
            show += [(f"{nm}[{j}] {k}", f(b)) for j, b in enumerate(v["bits"]) for k, f in (("now", na), ("later", nn))]
    for nm, v in B.M["netnames"].items():
        if rx.search(nm) and not nm.startswith("$"):
            show += [(f"{nm}[{j}] mut", nb(b)) for j, b in enumerate(v["bits"])]
for x in ("clock_level", "event", "rst_n"):
    p = [(k, v) for k, v in json.load(open(f"{w}/{tag}.json"))["modules"]["mit"]["ports"].items() if k.endswith("_" + x)]
    show += [(x, v["bits"][0]) for k, v in p[:1]]
bad, val = T.violated(w, tag, pos, show)
print(len(bad), "violated:", ", ".join(bad[:40]))
words = {}
for k, v in val.items():
    x = re.fullmatch(r"(.*)\[(\d+)\] (\w+)", k)
    if x:
        words.setdefault((x[1], x[3]), {})[int(x[2])] = v
    else:
        print(k, v)
for (nm, k), b in sorted(words.items()):
    print(f"{nm} {k} = {sum(v << j for j, v in b.items()):#x}")
