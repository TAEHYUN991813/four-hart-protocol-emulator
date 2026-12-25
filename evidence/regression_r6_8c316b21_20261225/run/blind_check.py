#!/usr/bin/env python3
# 블라인드 73 의 과제 모듈마다 r3 블라인드 커밋(eb4ff994)과 r5 커밋의 입력 해시를 대조해 다시 돌릴지 뺄지 정하는 도구 (r5_full 초안, 등록 때 실행)
"""usage: blind_check.py COMMIT [--blind-commit eb4ff994] [--repo DIR] [--out DIR] [--control]

For each of the six task modules of the frozen 73 (test_<pick> of blind4_on_v4/expected.tsv):
inputs = tools/sim_gap_check.read_files of COMMIT, evaluated on both trees (union: a file the module
read at eb4ff994 and no longer reads still counts) + test/Makefile + test/*.v, *.sv + host/pehost/*.py
when one of those files names pehost + the src/ and macro/ trees. The md5 of each file blob (git
cat-file) and the tree ids of src/ and macro/ are compared between the blind commit and COMMIT.
The FWLOAD lines of r3's blind logs (r3_full/blind/logs/<test>.log) are also compared with the
firmware file at COMMIT (sha256 of the text, first 16 hex), as r4's classify_rerun_sub2.py did.

Rule (PREREG_r5_full_DRAFT.md, rule 3): a module with any changed input -> its frozen tests run again
(the registered command, official seed); a module with none -> its tests are excluded, the reason is
this table. Not compared: the simulator and cocotb on each PC (the dispatcher's `check` records them).

--control also runs the same comparison for two fixed pairs and checks the tool's answer:
  eb4ff994 vs eb4ff994: every module unchanged; eb4ff994 vs 1eecfff2 (its parent without the 48
  files): every module changed.

Writes blind_inputs_r5.tsv, blind_decision_r5.tsv, blind_jobs_r5.tsv (rows only for modules to run).
"""
import argparse, collections, glob, hashlib, importlib.util, os, re, subprocess, sys, tempfile
R = os.path.dirname(os.path.abspath(__file__))
G = os.path.dirname(R)
REPO = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/01_DESIGN_REPO"
EXP = G + "/blind4_on_v4/expected.tsv"
LOGS = G + "/r3_full/blind/logs"


def git(repo, *a, binary=False):
    r = subprocess.run(["git", "-C", repo, *a], capture_output=True)
    return r.stdout if binary else r.stdout.decode().strip()


def blob(repo, rev, path):
    r = subprocess.run(["git", "-C", repo, "cat-file", "blob", f"{rev}:{path}"], capture_output=True)
    return r.stdout if r.returncode == 0 else None


def md5(repo, rev, path):
    b = blob(repo, rev, path)
    return hashlib.md5(b).hexdigest() if b is not None else "absent"


def extract(repo, rev, d):
    tar = subprocess.run(["git", "-C", repo, "archive", rev, "--", "test", "tools", "firmware", "host"], capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", d], input=tar, check=True)


def load_sgc(tools_dir):
    sys.path[:0] = [os.path.join(os.path.dirname(tools_dir), "test"), tools_dir]
    s = importlib.util.spec_from_file_location("sgc_r5", os.path.join(tools_dir, "sim_gap_check.py"))
    m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    return m


def compare(repo, old, new, sgc, trees):
    """{module: (changed list, rows)} for the six blind modules"""
    picks = collections.OrderedDict()
    for l in open(EXP):
        if not l.startswith("#"):
            p, t, seed, ns, real = l.rstrip("\n").split("\t")
            picks.setdefault(p, []).append((t, seed, float(real)))
    out = {}
    for p, tests in picks.items():
        mod = "test_" + p; args = f"COCOTB_TEST_MODULES={mod}"
        files = set()
        for d in trees:
            sgc.ROOT = d
            files |= set(sgc.read_files(mod, args))
        files |= {"test/Makefile"}
        for d in trees:
            files |= {os.path.relpath(x, d) for x in glob.glob(d + "/test/*.v") + glob.glob(d + "/test/*.sv")}
        if any(os.path.exists(os.path.join(d, f)) and "pehost" in open(os.path.join(d, f), errors="replace").read()
               for d in trees for f in files if f.endswith(".py")):
            for d in trees:
                files |= {os.path.relpath(x, d) for x in glob.glob(d + "/host/pehost/*.py")}
        rows, why = [], []
        for f in sorted(files):
            a, b = md5(repo, old, f), md5(repo, new, f)
            rows.append((f, a, b))
            if a != b:
                why.append(f)
        for t in ("src", "macro"):
            a = git(repo, "rev-parse", f"{old}:{t}")[:12] or "absent"; b = git(repo, "rev-parse", f"{new}:{t}")[:12] or "absent"
            rows.append((t + "/ (tree)", a, b))
            if a != b:
                why.append(t + "/")
        fw = set()
        for t, _, _ in tests:
            lp = f"{LOGS}/{t}.log"
            if os.path.exists(lp):
                fw |= set(re.findall(r"FWLOAD name=(.+?) sha256=([0-9a-f]{16})", open(lp, errors="replace").read()))
        for name, h in sorted(fw):
            if name == "test text":
                continue
            if name.endswith("+test text"):
                bad = [x for x in name[:-len("+test text")].split("+") if md5(repo, old, x) != md5(repo, new, x)]
                rows.append((f"FWLOAD {name}", "(parts)", "(parts)"))
                why += [f"FWLOAD part {x}" for x in bad]
            else:
                b = blob(repo, new, name)
                now = hashlib.sha256(b).hexdigest()[:16] if b is not None else "absent"
                rows.append((f"FWLOAD {name}", h, now))
                if h != now:
                    why.append(f"FWLOAD {name}")
        out[mod] = (sorted(set(why)), rows, p, tests, len(fw))
    return out


def run_pair(repo, old, new):
    with tempfile.TemporaryDirectory(prefix="r5bc_") as tmp:
        do, dn = os.path.join(tmp, "old"), os.path.join(tmp, "new")
        os.mkdir(do); os.mkdir(dn)
        extract(repo, old, do); extract(repo, new, dn)
        sgc = load_sgc(os.path.join(dn, "tools"))
        return compare(repo, old, new, sgc, [dn, do])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("commit"); ap.add_argument("--blind-commit", default="eb4ff994"); ap.add_argument("--repo", default=REPO)
    ap.add_argument("--out", default=R); ap.add_argument("--control", action="store_true")
    a = ap.parse_args()
    old = git(a.repo, "rev-parse", a.blind_commit); new = git(a.repo, "rev-parse", a.commit)
    if not old or not new:
        sys.exit("unknown commit")
    res = run_pair(a.repo, old, new)
    with open(os.path.join(a.out, "blind_inputs_r5.tsv"), "w") as f:
        f.write(f"# commit {new}\n# inputs of the blind task modules: {old[:8]} (r3 blind) vs {new[:8]}; md5 of the blob, tree id, or FWLOAD sha256/16\n# module\tinput\told\tnew\tsame\n")
        for mod, (why, rows, *_ ) in res.items():
            for x, o, n in rows:
                f.write(f"{mod}\t{x}\t{o}\t{n}\t{'same' if o == n else 'CHANGED'}\n")
    nrun = ntest = 0; est = 0.0
    with open(os.path.join(a.out, "blind_decision_r5.tsv"), "w") as fd, open(os.path.join(a.out, "blind_jobs_r5.tsv"), "w") as fj:
        fd.write(f"# commit {new}\n# blind 73 rule at {new[:8]} against {old[:8]}: rerun a module's frozen tests when any input changed, else exclude\n# module\tdecision\ttests\tinputs compared\tFWLOAD names in r3 logs\tchanged inputs\n")
        fj.write(f"# commit {new}\n# blind tests to run again at {new[:8]} (blind_check.py); run name blind.<test>; est_fw_s = real time of the official v2 run (blind4_on_v4/expected.tsv)\n# run\tmake args\test_fw_s\thosts\n")
        for mod, (why, rows, p, tests, nfw) in res.items():
            dec = "RERUN" if why else "EXCLUDE"
            fd.write(f"{mod}\t{dec}\t{len(tests)}\t{len(rows)}\t{nfw}\t{'; '.join(why) if why else 'none (every input identical)'}\n")
            print(f"  {mod}: {dec} ({len(tests)} tests; {len(rows)} inputs compared; changed: {', '.join(why) if why else 'none'})")
            if why:
                nrun += 1
                for t, seed, real in tests:
                    ntest += 1; est += real
                    fj.write(f"blind.{t}\tCOCOTB_TEST_MODULES=test_{p} COCOTB_TESTCASE={t} COCOTB_RANDOM_SEED={seed}\t{round(real)}\tany\n")
    print(f"BLIND_CHECK {new[:8]} vs {old[:8]}: rerun {nrun} of {len(res)} modules ({ntest} tests, {est / 3600:.1f} h official real time), exclude {len(res) - nrun}")
    if a.control:
        ok = True
        same = run_pair(a.repo, old, old)
        c1 = [m for m, v in same.items() if v[0]]
        print(f"CONTROL {old[:8]} vs itself: changed modules {len(c1)} (expected 0) -> {'ok' if not c1 else 'WRONG ' + str(c1)}")
        ok &= not c1
        parent = git(a.repo, "rev-parse", f"{old}^")
        diff = run_pair(a.repo, old, parent)
        c2 = [m for m, v in diff.items() if not v[0]]
        print(f"CONTROL {old[:8]} vs its parent {parent[:8]} (without the 48 files): unchanged modules {len(c2)} (expected 0) -> {'ok' if not c2 else 'WRONG ' + str(c2)}")
        ok &= not c2
        print("BLIND_CHECK_CONTROL", "PASS" if ok else "FAIL")


if __name__ == "__main__":
    main()
