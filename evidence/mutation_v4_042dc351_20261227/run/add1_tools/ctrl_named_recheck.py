# 변이 시험 대조군 관문 재확인(ADD1): 실행기 차례에서 벽시계 시간 초과나 오류로 잡힌 대조군을 controls_su.sh 의 지정 시험만으로 다시 돌려 판정하는 도구
# 사용: python -B ctrl_named_recheck.py <run_mut_v4.sh 의 출력 폴더>   (ctrl_named_recheck.sh 가 코어와 PATH 를 맞춰 부름)
# 종료 코드: 0 = 다시 돌린 대조군이 모두 지정 시험의 fail 로 잡힘, 1 = 그렇지 않음, 2 = 판정할 수 없는 상태
import json, os, re, subprocess, sys, time

OUT = sys.argv[1]
M, tree = OUT + "/mut", OUT + "/tree"
D = M + "/ctrl_named"


def rows(p):   # stage_v4.py 의 rows 와 같다: 줄바꿈 없이 잘린 마지막 줄은 세지 않는다
    ls = open(p, encoding="utf8").read().split("\n")
    if ls.pop():
        print(f"WARNING {p}: 잘린 마지막 줄을 세지 않습니다", file=sys.stderr)
    return [json.loads(l) for l in ls if l.strip()]


# 1. 실행기 차례의 결과를 관문(stage_v4.py controls-gate)과 같은 식으로 읽는다
rs = rows(M + "/ctrl/records.jsonl")
cv = {(x["id"], x["case"]): x["verdict"] for x in rs if x["kind"] == "case" and x["verdict"] != "cancelled"}
r = {x["id"]: cv.get((x["id"], x["killer"]), "none") if x["verdict"] == "killed" else x["verdict"] for x in rs if x["kind"] == "final"}
killer = {x["id"]: x.get("killer") for x in rs if x["kind"] == "final"}
ms = {m["id"]: m for m in json.load(open(M + "/controls.json"))["mutants"]}
bad = {i: r.get(i, "no final") for i in ms if r.get(i) != "fail"}
n_fail = len(ms) - len(bad)
print(f"controls {len(ms)}: killed by a failing case in the runner's order {n_fail}, otherwise {len(bad)} {bad}", flush=True)

# 2. 다시 돌릴 수 있는 것은 timeout 과 error 뿐이다. 끝나지 않았거나 잡히지 않은 대조군이 있으면 여기서 멈춘다
other = {i: v for i, v in bad.items() if v not in ("timeout", "error")}
if other:
    print(f"ADD1 GATE FAIL: not a timeout or an error, so no recheck: {other}")
    sys.exit(1 if all(v != "no final" for v in other.values()) else 2)

# 3. 지정 시험: controls_su.sh 의 LIST (stage_v4.py controls-cases 와 같은 읽기), 기준 시간은 관문 실행이 쓴 baseline.json
lines = open(tree + "/test/controls_su.sh", encoding="utf8").read().split("<<'LIST'", 1)[1].split("\n", 1)[1].split("\nLIST", 1)[0]
flt = {"c_su_" + ln.split("@", 1)[0]: ln.rsplit("@", 1)[1] for ln in lines.splitlines() if ln.strip() and not ln.startswith("#")}
base = [c for c in json.load(open(M + "/ctrl/baseline.json"))["cases"] if re.match(r"test_su\w*:unit$", c["module"])]

out, t0 = [], time.time()
for i in sorted(bad):
    cs = [c for c in base if i in flt and re.search(flt[i], c["name"])]
    row = {"id": i, "runner_verdict": bad[i], "runner_killer": killer.get(i),
           "designated": [f'{c["module"]}.{c["name"]}' for c in cs], "designated_base_s": round(sum(c["time"] for c in cs), 1)}
    if cs:
        d = f"{D}/{i}"
        os.makedirs(d, exist_ok=True)
        json.dump({"cases": cs}, open(d + "/baseline.json", "w"))
        json.dump({"mutants": [ms[i]]}, open(d + "/m.json", "w"))
        # 같은 mutrun.py, 같은 시간 한도(기준의 4 배 + 60 s). 같은 폴더로 다시 부르면 끝난 것은 건너뛴다
        p = subprocess.run([sys.executable, "-B", tree + "/tools/mutation/mutrun.py", "run", "--work", d, "--mutants", d + "/m.json",
                            "--jobs", "1", "--no-rest", "--no-formal"], stdout=open(d + "/run.out", "a"), stderr=subprocess.STDOUT)
        rr = rows(d + "/records.jsonl") if os.path.exists(d + "/records.jsonl") else []
        f = ([x for x in rr if x["kind"] in ("final", "parked")] or [{}])[-1]
        kv = [x["verdict"] for x in rr if x["kind"] == "case" and x["case"] == f.get("killer")]
        row.update(alone=f.get("verdict", f.get("kind", "no record")), alone_killer=f.get("killer"),
                   alone_killer_verdict=kv[-1] if kv else None, mutrun_rc=p.returncode,
                   alone_cases={x["case"]: [x["verdict"], x.get("time")] for x in rr if x["kind"] == "case"})
    else:
        row.update(alone="no designated case", alone_killer=None, alone_killer_verdict=None)
    row["ok"] = row["alone"] == "killed" and row["alone_killer_verdict"] == "fail"
    out.append(row)
    print(f'{i}: runner order {row["runner_verdict"]} by {row["runner_killer"]}; designated {row["designated"]} alone: '
          f'{row["alone"]} by {row["alone_killer"]} ({row["alone_killer_verdict"]}) {time.time() - t0:.0f} s', flush=True)

n_ok = sum(x["ok"] for x in out)
res = {"controls": len(ms), "runner_fail": n_fail, "rechecked": len(out), "designated_fail": n_ok, "rows": out,
       "pass": n_ok == len(out), "when": time.strftime("%Y-%m-%d %H:%M:%S")}
os.makedirs(D, exist_ok=True)
json.dump(res, open(D + "/RECHECK.json", "w"), indent=1)
print(f"ADD1 gate: runner order fail {n_fail} + designated test alone fail {n_ok} = {n_fail + n_ok} of {len(ms)}; "
      + ("PASS" if res["pass"] else "FAIL"))
sys.exit(0 if res["pass"] else 1)
