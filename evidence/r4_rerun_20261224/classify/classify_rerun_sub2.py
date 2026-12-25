#!/usr/bin/env python3
# 다음 묶음의 재실행을 (가) 입력이 바뀐 run 과 (나) 입력이 근거 커밋과 모두 같은 run 으로 나누고 run·파일·두 커밋의 md5 표를 쓰는 도구 (sub2, v2: run 마다 근거 커밋, FWLOAD 대조)
# usage: classify_rerun_sub2.py <worktree at the new commit> <out prefix>
# base of a run: a run of the r3 regression -> 1eecfff2 (evidence regression_r3_8c316b21_20261224, its logs in GATE r3_full);
#   a run of a fourth-blind-round module -> eb4ff994 (the v4 logs of its x64 jobs and its r3 blind-73 logs; that every test has
#   evidence is what tools/sim_gap_check checks on the base);
#   any other run (new) -> A.
# inputs: tools/sim_gap_check.read_files (the test module, every test/ and tools/ module it imports, firmware named in their
#   strings, its Makefile), host/pehost/*.py when one of those files names pehost, every test/*.v and *.sv, src/ and macro/.
# B also needs the FWLOAD lines of the base logs: every single-file name hashes (sha256 of the text, 16 hex) to the file in
#   the new tree, every "<files>+test text" part has the same md5 at both commits; no FWLOAD line -> A, unless r3's rule 2'(b)
#   table says the run loads no firmware ("none").
import glob, hashlib, importlib.util, os, re, subprocess, sys
W, OUT = sys.argv[1], sys.argv[2]
GATE = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/v3v4_20261222"
R3 = GATE + "/r3_full"; X64 = GATE + "/x64"
def load(name, path):
    s = importlib.util.spec_from_file_location(name + str(abs(hash(path))), path); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
sgc = load("sgc", os.path.join(W, "tools", "sim_gap_check.py")); ci = load("ci", os.path.join(W, "tools", "ci_shards.py"))
def g(*a): return subprocess.run(["git", "-C", W, *a], capture_output=True, text=True).stdout
def blob(rev, path):
    r = subprocess.run(["git", "-C", W, "cat-file", "blob", f"{rev}:{path}"], capture_output=True)
    return r.stdout if r.returncode == 0 else None
def md5(rev, path):
    b = blob(rev, path); return hashlib.md5(b).hexdigest() if b is not None else "absent"
def tree(rev, path): return (g("rev-parse", f"{rev}:{path}").strip() or "absent")[:12]
r3runs = {l.split("\t")[0] for l in open(R3 + "/expected_runs.tsv") if not l.startswith("#")}
none = {l.split("\t")[0] for l in open(R3 + "/RULE2B_words.tsv") if not l.startswith("#") and l.split("\t")[1] == "none"}
blind = {}                                   # r3's blind 73 (eb4ff994): module -> test logs
for l in open(GATE + "/blind4_on_v4/expected.tsv"):
    if l.startswith("#"): continue
    pp, t = l.split("\t")[:2]; blind.setdefault("test_" + pp, []).append(f"{R3}/blind/logs/{t}.log")
x64tests = {}
for l in open(X64 + "/jobs.tsv"):
    if l.startswith("#") or not l.strip(): continue
    j = l.split("\t")[0]
    if j.endswith("@v4"):
        m = re.search(r"COCOTB_TEST_MODULES=(\S+)", l).group(1); x64tests.setdefault(m, []).append(j)
def base(run):
    mod = run.split(".")[0]
    if run in r3runs:
        logs = [p for d in ("runs_pc", "runs_wm") for p in [f"{R3}/{d}/logs/{run}.log"]] + glob.glob(f"{R3}/fetched/*/logs/{run}.log")
        return "1eecfff2", "regression_r3_8c316b21_20261224", [p for p in logs if os.path.exists(p)]
    if mod in x64tests or mod in blind:
        logs = [p for p in blind.get(mod, []) if os.path.exists(p)]
        for j in x64tests.get(mod, []):
            logs += [p for p in [f"{X64}/runs_pc/logs/{j}.log"] + glob.glob(f"{X64}/fetched/*/logs/{j}.log") if os.path.exists(p)]
        return "eb4ff994", "x64_8c316b21_a3aca5e2_20261224 + r3 blind 73 (regression_r3_8c316b21_20261224)", logs
    return None, None, []
common = sorted(os.path.relpath(p, W) for p in glob.glob(os.path.join(W, "test", "*.v")) + glob.glob(os.path.join(W, "test", "*.sv")))
peh = sorted(os.path.relpath(p, W) for p in glob.glob(os.path.join(W, "host", "pehost", "*.py")))
rows, cls = [], []
runs = [(n, a) for m in ci.modules() for n, a in ci.runs(m)]
for name, args in runs:
    B, folder, logs = base(name)
    fs = set(sgc.read_files(name, args))
    if any("pehost" in open(os.path.join(W, f), encoding="utf8", errors="replace").read() for f in fs if f.endswith(".py") and os.path.exists(os.path.join(W, f))):
        fs |= set(peh)
    fs |= set(common)
    why = []
    if B is None:
        why.append("new run (no earlier result)")
    else:
        for f in sorted(fs):
            a, b = md5(B, f), md5("HEAD", f)
            rows.append(f"{name}\t{B}\t{f}\t{a}\t{b}\t{'same' if a == b else 'CHANGED'}")
            if a != b: why.append(f)
        for t in ("src", "macro"):
            a, b = tree(B, t), tree("HEAD", t)
            rows.append(f"{name}\t{B}\t{t}/ (tree)\t{a}\t{b}\t{'same' if a == b else 'CHANGED'}")
            if a != b: why.append(t + "/")
        fw = set()
        for p in logs:
            fw |= set(re.findall(r"FWLOAD name=(.+?) sha256=([0-9a-f]{16})", open(p, errors="replace").read()))
        if not logs: why.append("no base log")
        elif not fw and name not in none: why.append("no FWLOAD line in the base log")
        for n_, h in sorted(fw):
            if n_ == "test text": continue
            if n_.endswith("+test text"):
                bad = [x for x in n_[:-len("+test text")].split("+") if md5(B, x) != md5("HEAD", x)]
                rows.append(f"{name}\t{B}\tFWLOAD {n_}\t(parts)\t(parts)\t{'same' if not bad else 'CHANGED'}")
                if bad: why.append("FWLOAD " + "+".join(bad))
            else:
                b = blob("HEAD", n_); now = hashlib.sha256(b).hexdigest()[:16] if b is not None else "absent"
                rows.append(f"{name}\t{B}\tFWLOAD {n_}\t{h}\t{now}\t{'same' if h == now else 'CHANGED'}")
                if h != now: why.append("FWLOAD " + n_)
    note = "loads no firmware (r3 rule 2'(b) none)" if name in none else ""
    cls.append(f"{name}\t{'A' if why else 'B'}\t{B or '-'}\t{folder or '-'}\t{len(logs)}\t{'; '.join(why)}\t{note}\t{args}")
open(OUT + "_inputs.tsv", "w").write("run\tbase\tinput\told\tnew\tsame\n" + "\n".join(rows) + "\n")
open(OUT + "_class.tsv", "w").write("run\tclass\tbase commit\tbase evidence\tbase logs\twhy A\tnote\tmake args\n" + "\n".join(cls) + "\n")
na = sum(1 for c in cls if c.split("\t")[1] == "A")
print(f"CLASSIFY {len(cls)} runs: A {na}, B {len(cls) - na} (new {g('rev-parse', '--short', 'HEAD').strip()})")
