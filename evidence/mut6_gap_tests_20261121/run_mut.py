#!/usr/bin/env python3
# MUT6 에서 살아남은 변이(모듈 하나)를 원본 소스 사본에 하나씩 넣고 새 단위 시험이 잡는지 세는 스크립트
"""Usage: run_mut.py <tree> <module> <Makefile> <SRCVAR> <out dir> [jobs] [ids file]"""
import concurrent.futures as cf, json, os, re, shutil, subprocess, sys, time

tree, module, mk, srcvar, out = sys.argv[1:6]
jobs = int(sys.argv[6]) if len(sys.argv) > 6 else 6
E = os.path.join(tree, "evidence/mutation_mut6_c74b3267")
muts = {m["id"]: m for m in json.load(open(os.path.join(E, "data/mutants.json")))["mutants"]}
rep = open(os.path.join(E, "report_final.md"), encoding="utf8", errors="replace").read()
ids = re.findall(r"^\| (\w+) \| (\S+?):\d+ \| \w+ \| .*?\| (survived[^|]*|equivalent) \|", rep, re.M)
surv = [i for i, f, v in ids if muts[i]["module"] == module and v.startswith("survived")]
if len(sys.argv) > 7:
    surv = open(sys.argv[7]).read().split()
os.makedirs(out, exist_ok=True)
test_dir = os.path.join(tree, "test")


def run(i):
    m = muts[i]
    d = os.path.join(out, i)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    src = open(os.path.join(tree, "src", m["file"]), encoding="utf8").read()
    for a, b, new in sorted(m["edits"], reverse=True):
        src = src[:a] + new + src[b:]
    for f in os.listdir(os.path.join(tree, "src")):
        if f.endswith(".v") and f != m["file"]:
            os.symlink(os.path.join(tree, "src", f), os.path.join(d, f))
    open(os.path.join(d, m["file"]), "w", encoding="utf8").write(src)
    res = os.path.join(d, "results.xml")
    cmd = ["make", "-f", mk, "-B", f"{srcvar}={d}", f"SIM_BUILD={d}/build", f"COCOTB_RESULTS_FILE={res}"] + os.environ.get("MAKE_EXTRA", "").split()
    t = time.time()
    try:
        p = subprocess.run(cmd, cwd=test_dir, capture_output=True, text=True, timeout=900)
        log = p.stdout + p.stderr
    except subprocess.TimeoutExpired as e:
        log = (e.stdout or b"").decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        log += "\nTIMEOUT"
    open(os.path.join(d, "run.log"), "w").write(log)
    mm = re.search(r"TESTS=(\d+) PASS=(\d+) FAIL=(\d+)", log)
    fails = re.findall(r"(test_\w+) failed", log)
    if "TIMEOUT" in log:
        v = "killed(timeout)"
    elif not mm:
        v = "no-result"
    elif int(mm.group(3)) > 0:
        v = "killed"
    else:
        v = "survived"
    shutil.rmtree(os.path.join(d, "build"), ignore_errors=True)
    return i, v, ",".join(sorted(set(fails))), round(time.time() - t), m["line"], m["desc"]


with cf.ThreadPoolExecutor(jobs) as ex:
    rows = list(ex.map(run, surv))
with open(os.path.join(out, "summary.tsv"), "w") as fh:
    fh.write("id\tverdict\tfailed_tests\tseconds\tline\tchange\n")
    for r in rows:
        fh.write("\t".join(map(str, r)) + "\n")
from collections import Counter
print(module, len(rows), Counter(r[1] for r in rows))
