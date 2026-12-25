# MUT6 최종 집계: mutreport 를 모든 모듈 순서로 다시 돌리고, 대조군을 뺀 모듈별·층별 표(생존 분류 포함)를 쓰는 도구
import json, os, sys, collections
M = os.path.dirname(os.path.abspath(__file__))
T = sys.argv[1]
sys.path.insert(0, T)
import mutreport as mr

W = os.path.join(M, "work")
muts = json.load(open(os.path.join(M, "mutants.json")))["mutants"]
cnt = collections.Counter(m["module"] for m in muts)
mr.ORDER = [k for k, _ in cnt.most_common()]
mr.report(W, os.path.join(M, "mutants.json"), out=os.path.join(M, "report_final.md"),
          classes=os.path.join(M, "classes.json"))

fin = mr.finals(W)
per_case = mr.cases(W)
n_cases = sum(1 for c in json.load(open(os.path.join(W, "baseline.json")))["cases"] if c["verdict"] == "pass")
cov = mr.coverage(W, n_cases)
cls = json.load(open(os.path.join(M, "classes.json")))


def status(m):
    i = m["id"]
    f = fin.get(i)
    c = cov.get(i)
    if f and f["verdict"] == "invalid":
        return "invalid"
    if (f and f["verdict"] == "killed") or (c and c[2]):
        k = (f or {}).get("killer") or ""
        if k and any(r["verdict"] == "timeout" for r in per_case.get(i, []) if r["case"] == k):
            return "killed_timeout"
        return "killed"
    if (c and c[4]) or (f and f["verdict"] == "equivalent"):
        return "equiv_formal"
    k = cls.get(i, {}).get("class")
    if k == "equivalent":
        return "equiv_manual"
    if k in ("gap", "unreached"):
        return k
    if f is None and c is None:
        return "pending"
    return "undetermined"


rows = {m["id"]: (m, status(m)) for m in muts}
COLS = ["mutants", "invalid", "killed", "timeout", "equiv", "gap", "unreached", "undetermined", "raw", "adjusted"]


def line(name, sel):
    st = collections.Counter(s for _, s in sel)
    n = len(sel)
    inv = st["invalid"]
    kil = st["killed"] + st["killed_timeout"]
    eq = st["equiv_formal"] + st["equiv_manual"]
    pct = lambda a, b: f"{100.0 * a / b:.1f} %" if b else "-"
    return (f"| {name} | {n} | {inv} | {kil} | {st['killed_timeout']} | {eq} | {st['gap']} | {st['unreached']} | "
            f"{st['undetermined']} | {pct(kil, n - inv)} | {pct(kil, n - inv - eq)} |"), st


out = []
hdr = ("| | 변이 | invalid | 잡힘 | (timeout) | 등가 | 공백(gap) | 미도달 | 판정 불가 | 원점수 | 보정 점수 |\n"
       "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
real = [v for v in rows.values() if v[0]["tier"] != "control"]
for title, key, order in (("모듈별", lambda m: m["module"], mr.ORDER),
                          ("층별", lambda m: m["tier"], ["t1", "t2", "t3"])):
    out.append(f"### {title}(대조군 제외)\n\n{hdr}")
    for k in order:
        sel = [v for v in real if key(v[0]) == k]
        if sel:
            out.append(line(k, sel)[0])
    t, st = line("**합계**", real)
    out.append(t + "\n")
ctl = [v for v in rows.values() if v[0]["tier"] == "control"]
out.append(f"대조군 {len(ctl)}개: 이 work 상태 {dict(collections.Counter(s for _, s in ctl))}\n")
open(os.path.join(M, "final_tables.md"), "w").write("\n".join(out) + "\n")
print("\n".join(out))
print("totals", dict(st))
