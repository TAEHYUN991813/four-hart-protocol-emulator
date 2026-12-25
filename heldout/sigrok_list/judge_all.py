#!/usr/bin/env python3
# sigrok 목록 60 행의 마지막 판정: 저장소 커밋을 새로 풀어낸 깨끗한 사본에 행의 펌웨어·시험만 넣고, 새 행마다 시험·심은 오류·sigrok 판정을 다시 돌려 결과 표를 쓰는 스크립트(sub3 이 돌림)
"""usage: python3 judge_all.py [--ref <commit>] [--jobs N] [--rows a,b,...] [--out RESULT_judge_all.json]
The clean copy: `git archive <ref>` of src, test, firmware, tools, spec, macro, info.yaml (default ref 27e9ec60, the base of the
public upload), then from this folder only fw/, test/, judge_row.py, rows.tsv. Nothing of runs/ or notes/ is used.
For every new row whose fw/<row>.pe and test/test_<row>.py exist: the test (must PASS), the sigrok judgement of its record
(judge_row.py: AGREES), every fw/<row>_bug*.pe (the test must FAIL). Rows that are not new are reported from their basis
in rows.tsv, not run again here. Simulations on cores 5,6 (nice 19), N at a time."""
import argparse, concurrent.futures as cf, json, os, re, shutil, subprocess, sys, time
S = os.path.dirname(os.path.abspath(__file__)); WT = os.path.dirname(os.path.dirname(S))
REPO = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/01_DESIGN_REPO"
def sh(c, **k): return subprocess.run(c, shell=True, capture_output=True, text=True, **k)
def clean_copy(ref, dst):
    if os.path.exists(dst): shutil.rmtree(dst)
    os.makedirs(dst)
    r = sh(f"cd {REPO} && git archive {ref} src test firmware tools spec macro info.yaml | tar -x -C {dst}")
    if r.returncode: sys.exit("git archive failed: " + r.stderr)
    h = os.path.join(dst, "heldout", "sigrok_list"); os.makedirs(h)
    for x in ("fw", "test"): shutil.copytree(os.path.join(S, x), os.path.join(h, x))
    for x in ("judge_row.py", "rows.tsv"): shutil.copy(os.path.join(S, x), h)
def run_test(base, row, fwf, out):
    d = base + "_" + row + "_" + fwf.replace(".pe", ""); shutil.copytree(base, d)
    shutil.copy(os.path.join(d, "heldout", "sigrok_list", "test", f"test_{row}.py"), os.path.join(d, "test"))
    os.makedirs(out, exist_ok=True); env = dict(os.environ, ROW_FW=os.path.join(d, "heldout", "sigrok_list", "fw", fwf), ROW_OUT=out, PYTHONDONTWRITEBYTECODE="1")
    t0 = time.time()
    r = subprocess.run(f"cd {d}/test && taskset -c 5,6 nice -n 19 make -s -B NODUMP=1 COCOTB_TEST_MODULES=test_{row} EDGE_LOG={out}/edges.log COCOTB_RESULTS_FILE={out}/results.xml",
                       shell=True, capture_output=True, text=True, env=env)
    open(os.path.join(out, "sim.log"), "w").write(r.stdout + r.stderr); shutil.rmtree(d)
    m = re.findall(r"TESTS=(\d+) PASS=(\d+) FAIL=(\d+)", r.stdout); t = [int(x) for x in m[-1]] if m else [0, 0, 1]
    return {"fw": fwf, "tests": t[0], "pass": t[1], "fail": t[2], "ok": bool(m) and t[2] == 0 and t[1] > 0, "wall_s": round(time.time() - t0)}
def words(base, fwf):
    sys.path.insert(0, os.path.join(base, "tools"))
    from peasm import assemble
    try: return len(assemble(open(fwf, encoding="utf8").read(), {})[0])
    except Exception as e: return "asm error: %s" % e
def one(base, row, outdir):
    fwd = os.path.join(base, "heldout", "sigrok_list", "fw"); bugs = sorted(f for f in os.listdir(fwd) if re.match(rf"{re.escape(row)}_bug.*\.pe$", f))
    res = {"row": row, "words": words(base, os.path.join(fwd, row + ".pe"))}
    res["main"] = run_test(base, row, row + ".pe", os.path.join(outdir, row))
    j = subprocess.run([sys.executable, "-B", os.path.join(base, "heldout", "sigrok_list", "judge_row.py"), os.path.join(outdir, row)], capture_output=True, text=True)
    res["sigrok"] = (j.stdout.strip().splitlines() or ["ROW_JUDGE %s NO_OUTPUT %s" % (row, j.stderr[-200:])])[-1]
    res["bugs"] = [run_test(base, row, b, os.path.join(outdir, row + "_" + b[:-3])) for b in bugs]
    exp = os.path.join(outdir, row, "expect.json"); res["speed"] = json.load(open(exp)).get("speed") if os.path.exists(exp) else None
    res["verdict"] = "PASS" if res["main"]["ok"] and " AGREES " in res["sigrok"] + " " and res["bugs"] and all(not b["ok"] for b in res["bugs"]) else "FAIL"
    return res
def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--ref", default="27e9ec60"); ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--rows", default=""); ap.add_argument("--out", default=os.path.join(S, "RESULT_judge_all.json")); a = ap.parse_args()
    rows = [l.rstrip("\n").split("\t") for l in open(os.path.join(S, "rows.tsv")) if not l.startswith("#")]
    # one copy per run: two runs at once must not share (or delete) one copy
    base = f"/dev/shm/sigrok_clean_{a.ref}_{os.getpid()}"; clean_copy(a.ref, base); outdir = os.path.join(S, "runs_judge_all"); os.makedirs(outdir, exist_ok=True)
    want = set(a.rows.split(",")) if a.rows else None
    todo = [r[0] for r in rows if r[1] in ("new", "existing_nojudge") and (want is None or r[0] in want)
            and os.path.exists(os.path.join(base, "heldout", "sigrok_list", "fw", r[0] + ".pe")) and os.path.exists(os.path.join(base, "heldout", "sigrok_list", "test", f"test_{r[0]}.py"))]
    print("JUDGE_ALL_START %s rows to run: %s" % (base, " ".join(todo)), flush=True)
    if want and len(todo) != len(want): sys.exit("JUDGE_ALL_ERROR asked for %d rows, found fw and test for %d" % (len(want), len(todo)))
    out = {"ref": a.ref, "started": time.strftime("%F %T"), "sigrok": sh("sigrok-cli --version").stdout.splitlines()[:3], "rows": {}}
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for res in ex.map(lambda r: one(base, r, outdir), todo):
            out["rows"][res["row"]] = res; print("JUDGE_ALL %s %s (test %s, %s, bugs caught %d of %d, words %s)" % (res["row"], res["verdict"], res["main"]["ok"], res["sigrok"].split(" (")[0], sum(not b["ok"] for b in res["bugs"]), len(res["bugs"]), res["words"]), flush=True)
    for r in rows:
        if r[0] not in out["rows"]: out["rows"][r[0]] = {"row": r[0], "class": r[1], "basis": r[2], "verdict": {"new": "NOT_YET", "existing": "BASIS", "existing_nojudge": "NOT_YET", "tool": "TOOL", "pins": "PINS"}[r[1]]}
    out["finished"] = time.strftime("%F %T"); json.dump(out, open(a.out, "w"), ensure_ascii=False, indent=1)
    c = {}
    for v in out["rows"].values(): c[v["verdict"]] = c.get(v["verdict"], 0) + 1
    print("JUDGE_ALL_DONE ref %s %s" % (a.ref, " ".join("%s %d" % kv for kv in sorted(c.items())))); shutil.rmtree(base)
if __name__ == "__main__": main()
