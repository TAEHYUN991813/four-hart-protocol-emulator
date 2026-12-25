#!/usr/bin/env python3
# evidence/ 의 해시 목록, 영수증, 회귀 요약 표가 함께 든 원본 로그와 맞는지 확인하는 검사 도구
"""Check the evidence folder against itself. Python 3 and xz, no other package.

  evidence_check.py check      MANIFEST.sha256 lists every file with its SHA-256; every
                               receipt's file hashes are the files'; every regression
                               summary (summary.tsv beside logs.tar.xz and
                               results_xml.tar.xz) is what the archived results.xml files
                               give, and its log hashes are those of the archived logs
                               (and the formal stamps below)
  evidence_check.py formal     the src stamps of the formal logs (formal/logs/*/src_stamp.txt,
                               written by formal/src_stamp.py from the run_formal_*.sh
                               scripts): the src tree a run read must be the src of the
                               commit that cites it, the commit that added the log (or the
                               working tree for a log not committed yet), src clean, every
                               md5 of a src file that file's md5 in that commit, and the
                               summary.txt beside it, if any, must carry the same tree. A log
                               folder dated from 2026-11-15 on without a stamp is an error;
                               older folders are counted, and the last runs before the stamp
                               are listed in NO_STAMP with what links them to their src
  evidence_check.py manifest   write MANIFEST.sha256 again (after adding a run)
  evidence_check.py selftest   controls: a copy with one changed log byte, one with a
                               changed pass count and one with an unlisted file must fail;
                               a formal stamp with one changed src md5 and one with another
                               src tree must fail; a planted simulator error line in a log,
                               one more error line in an allowed log, and a script whose
                               `| tee ... ||` decides on tee's status must be reported

  check also (6) counts the simulator error lines (SDF ERROR, VPI error, No tests left) of
  every log of evidence/ (plain .log/.out/.txt files and the members of logs.tar.xz); a log
  with such lines must be in LOG_ERRORS_ALLOWED with the same count and a reason, and (7)
  in evidence/ itself, every tracked shell script outside evidence/ that decides with || or
  && on a pipeline whose last command is tee, tail, head, cut, sort, uniq or wc, without
  `pipefail`, is an error (the status is that last command's, always 0). It lists the runs
  with no log file at all (NO_LOG): their result cannot be checked against a log here.

Exit status 0 only if nothing is wrong.
"""
import hashlib
import importlib.util
import io
import json
import lzma
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
EVIDENCE = os.path.join(HERE, "..", "evidence")
REPO = os.path.join(HERE, "..")
sys.path.insert(0, HERE)
import git_record  # noqa: E402  (answers about older commits in a clone without them)
STAMP_FROM = "20261115"   # formal/run_formal_*.sh write src_stamp.txt from this day on
# Runs from before the stamp that the documents cite as the proofs of the src they ran on.
NO_STAMP = {
    "coreiso_m2_20261115_003309": "no stamp; planted bug 2 alone with a longer limit on branch int7_relay before its merge into int7 (commit b08d1eb), not a run of the int7 src",
    "por_20261114_230257": "no stamp; commit 6a66a20 added it and records that the copy folder's src md5 equals its src (b737a7a)",
    "iso_20261114_230257": "no stamp; commit 87f8937 added it (src b737a7a), commit 6a66a20 records the src md5 check",
    "usb_fs_20261114_230257": "no stamp; commit b81231f added it, pe_usb_fs.v there is the blob of b737a7a (6a66a20 records the md5 check)",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def files_of(root):
    out = []
    for d, _, names in os.walk(root):
        for n in names:
            p = os.path.relpath(os.path.join(d, n), root)
            if p != "MANIFEST.sha256":
                out.append(p)
    return sorted(out)


def manifest_text(root):
    return "".join(f"{sha(open(os.path.join(root, p), 'rb').read())}  ./{p}\n" for p in files_of(root))


def members(path):
    """name -> bytes of a .tar.xz"""
    with lzma.open(path) as f:
        data = f.read()
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        return {m.name: t.extractfile(m).read() for m in t.getmembers() if m.isfile()}


def counts(xml_bytes):
    n = p = f = s = 0
    t = 0.0
    failed = []
    for tc in ET.fromstring(xml_bytes).iter("testcase"):
        n += 1
        t += float(tc.get("time", 0))
        if tc.find("skipped") is not None:
            s += 1
        elif tc.find("failure") is not None or tc.find("error") is not None:
            f += 1
            failed.append(tc.get("name"))
        else:
            p += 1
    return n, p, f, s, t, failed


def counts_picked(xml_bytes, names):
    """((tests, pass, fail, skip) over the testcases a COCOTB_TESTCASE list picked (name, or name/<param>),
    the picked names that are no testcase)"""
    n = p = f = s = 0
    seen = set()
    for tc in ET.fromstring(xml_bytes).iter("testcase"):
        nm = tc.get("name") or ""
        base = nm if nm in names else nm.split("/")[0]
        if base not in names:
            continue
        seen.add(base)
        n += 1
        if tc.find("skipped") is not None:
            s += 1
        elif tc.find("failure") is not None or tc.find("error") is not None:
            f += 1
        else:
            p += 1
    return (n, p, f, s), names - seen


def check_regression(folder, errors):
    """summary.tsv against the archives beside it. Returns the totals."""
    name = os.path.basename(folder)
    rows = [l.rstrip("\n").split("\t") for l in open(os.path.join(folder, "summary.tsv"))]
    head, rows = rows[0], rows[1:]
    col = {h: i for i, h in enumerate(head)}
    logs = members(os.path.join(folder, "logs.tar.xz"))
    xmls = members(os.path.join(folder, "results_xml.tar.xz"))
    tot = [0, 0, 0, 0, 0.0]
    for r in rows:
        m = r[col["module"]]
        if m + ".xml" not in xmls or m + ".log" not in logs:
            errors.append(f"{name}: {m} has no archived log or results.xml")
            continue
        n, p, f, s, t, failed = counts(xmls[m + ".xml"])
        # other_part (added with the r6 regression): tests of a split module that another of its runs ran; cocotb writes
        # them as skipped in this run's results.xml, the summary leaves them out of tests and skip
        o = int(r[col["other_part"]]) if "other_part" in col else 0
        if o > s:
            errors.append(f"{name}: {m} other_part {o} is more than the skipped tests of results.xml ({s})")
        want = [str(n - o), str(p), str(f), str(s - o)]
        got = [r[col[k]] for k in ("tests", "pass", "fail", "skip")]
        if want != got:
            errors.append(f"{name}: {m} summary says tests/pass/fail/skip {got}, results.xml gives {want}")
        if r[col["failed_tests"]] != ",".join(failed):
            errors.append(f"{name}: {m} failed test names differ from results.xml")
        if r[col["results_xml_sha256"]] != sha(xmls[m + ".xml"]):
            errors.append(f"{name}: {m} results.xml hash differs")
        if r[col["log_sha256"]] != sha(logs[m + ".log"]):
            errors.append(f"{name}: {m} log hash differs")
        # the log's own summary line, where cocotb printed one
        line = [l for l in logs[m + ".log"].decode("utf8", "replace").splitlines() if "TESTS=" in l and "PASS=" in l]
        # a run that picks tests (COCOTB_TESTCASE, the split runs of tools/ci_shards.py) lists the other tests of its
        # module as skipped in results.xml, while cocotb's summary line counts only the tests it picked
        ln = (n, p, f, s)
        pick = re.search(r"(?:^|\s)COCOTB_TESTCASE=(\S+)", r[col["make_args"]]) if "make_args" in col else None
        if pick:
            names = set(pick.group(1).split(","))
            ln, missing = counts_picked(xmls[m + ".xml"], names)
            if missing:
                errors.append(f"{name}: {m} picked test(s) not in results.xml: {', '.join(sorted(missing))}")
        if line:
            last = line[-1]
            for key, v in zip(("TESTS", "PASS", "FAIL", "SKIP"), ln):
                if f"{key}={v} " not in last + " ":
                    errors.append(f"{name}: {m} log line '{last.strip()[:60]}' disagrees with results.xml ({key}={v})")
        for i, v in enumerate((n - o, p, f, s - o, t)):
            tot[i] += v
    extra = set(x[:-4] for x in xmls) ^ set(r[col["module"]] for r in rows)
    if extra:
        errors.append(f"{name}: modules only in the archive or only in the summary: {sorted(extra)}")
    return len(rows), tot


def tree_on_disk(path):
    """The git tree hash of a folder as it is on disk (formal/src_stamp.py)."""
    spec = importlib.util.spec_from_file_location("src_stamp", os.path.join(REPO, "formal", "src_stamp.py"))
    mod = importlib.util.module_from_spec(spec)
    keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True   # no __pycache__ in formal/
    spec.loader.exec_module(mod)
    sys.dont_write_bytecode = keep
    return mod.tree_hash(path)


def read_stamp(fn):
    st = {"md5": {}}
    for line in open(fn):
        m = re.match(r"md5 (.+): ([0-9a-f]{32})$", line.strip())
        if m:
            st["md5"][m.group(1)] = m.group(2)
        elif ": " in line:
            k, v = line.strip().split(": ", 1)
            st[k] = v
    return st


def compare_stamp(name, st, want_tree, src_md5, where):
    """Errors of one stamp against the src tree and the md5 of each src file (path relative
    to src) of the commit that cites it."""
    errors = []
    if st.get("src_tree") != want_tree:
        errors.append(f"formal {name}: the run read src {str(st.get('src_tree'))[:12]}, {where} has src {want_tree[:12]}")
    if st.get("src_dirty") == "y":
        errors.append(f"formal {name}: src had uncommitted changes when it ran")
    for path, h in st["md5"].items():
        if not path.startswith("../src/"):
            continue
        rel = path[len("../src/"):]
        if src_md5.get(rel) != h:
            errors.append(f"formal {name}: md5 of src/{rel} {h[:8]} is not that of {where} ({str(src_md5.get(rel))[:8]})")
    return errors


def check_formal(errors, quiet=False):
    logs = os.path.join(REPO, "formal", "logs")
    n_ok = n_old = 0
    for d in sorted(os.listdir(logs)):
        folder = os.path.join(logs, d)
        if not os.path.isdir(folder):
            continue
        stamp = os.path.join(folder, "src_stamp.txt")
        if not os.path.exists(stamp):
            day = re.search(r"_(\d{8})(?:_\d{6})?$", d)
            if d in NO_STAMP:
                if not quiet:
                    print(f"formal {d}: {NO_STAMP[d]}")
            elif day and day.group(1) >= STAMP_FROM:
                errors.append(f"formal {d}: no src_stamp.txt (runs from {STAMP_FROM} on are stamped)")
            else:
                n_old += 1
            continue
        st = read_stamp(stamp)
        rel = os.path.relpath(stamp, REPO)
        rc, added = git_record.git(REPO, "log", "--diff-filter=A", "--format=%H", "-1", "--", rel)
        added = added.strip() if rc == 0 else ""
        if added:
            where = f"commit {added[:12]} that added it"
            src = git_record.src_md5(REPO, added)
            if src is None:
                errors.append(f"formal {d}: commit {added[:12]} that added it has no src")
                continue
            want, src_md5 = src
        else:
            where = "the working tree (log not committed yet)"
            src = os.path.join(REPO, "src")
            want = tree_on_disk(src)
            src_md5 = {os.path.relpath(os.path.join(r, f), src): hashlib.md5(open(os.path.join(r, f), "rb").read()).hexdigest()
                       for r, _, fs in os.walk(src) for f in fs}
        e = compare_stamp(d, st, want, src_md5, where)
        summ = os.path.join(folder, "summary.txt")
        if os.path.exists(summ) and f"src_tree: {st.get('src_tree')}" not in open(summ).read():
            e.append(f"formal {d}: summary.txt does not carry the stamp's src_tree")
        if not e:
            n_ok += 1
            if not quiet:
                print(f"formal {d}: src {st['src_tree'][:12]} = src of {where}, {len(st['md5'])} md5")
        errors += e
    if not quiet:
        print(f"formal logs: {n_ok} stamped runs match their commit, {len(NO_STAMP)} listed without stamp, "
              f"{n_old} older runs without stamp (before {STAMP_FROM})")


LOG_ERROR_RE = re.compile(rb"SDF ERROR|VPI error|No tests left")
# Logs with simulator error lines that are known and explained: path -> (lines, reason).
_INT8SU = ("2: one INTERCONNECT, wire11833.X -> uo_out[1] (4 ps in all three corners, annot.sdf "
           "line 70487), could not be inserted by Icarus (VPI error + SDF ERROR), so the 4 ps "
           "wire delay to that pin was not simulated; the 19/19 and 1/1 test results stand for "
           "the netlist without it (int8_su, 2026-11-20, not the submitted netlist); written in "
           "its receipt (result and notes) and in docs/revisions.md (int8_su row)")
LOG_ERRORS_ALLOWED = {
    f"physical_int8su_tdr_20261120/chain/sdf/{c}_{t}_excerpt.log": (2, _INT8SU)
    for c in ("slow", "typ", "fast") for t in ("test_20000", "test_usb_fs_20000_test_usb_fs_fine_sdf")
}
PIPE_RC_RE = re.compile(r"\|\s*(tee|tail|head|cut|sort|uniq|wc)\b[^|;&#]*?(\|\||&&)(?!\s*true\b)")


def log_error_lines(root):
    """{path: number of simulator error lines} for every log with at least one."""
    out = {}
    for p in files_of(root):
        f = os.path.join(root, p)
        if p.endswith("logs.tar.xz"):
            for k, v in members(f).items():
                n = sum(1 for l in v.split(b"\n") if LOG_ERROR_RE.search(l))
                if n:
                    out[p + ":" + k] = n
        elif re.search(r"\.(log|out|txt)$", p):
            n = sum(1 for l in open(f, "rb").read().split(b"\n") if LOG_ERROR_RE.search(l))
            if n:
                out[p] = n
    return out


def _strip_subst(line):
    """The line without its $( ... ) parts (balanced), whose status is not the line's."""
    out, depth, i = [], 0, 0
    while i < len(line):
        if line.startswith("$(", i):
            depth += 1; i += 2; continue
        if depth and line[i] == "(":
            depth += 1
        elif depth and line[i] == ")":
            depth -= 1; i += 1; continue
        if not depth:
            out.append(line[i])
        i += 1
    return "".join(out)


def pipe_rc_issues(paths):
    """Lines that decide with || or && on a pipeline ending in an always-0 command, in files
    without pipefail."""
    bad = []
    for f in paths:
        t = open(f, errors="replace").read()
        if "pipefail" in t:
            continue
        for i, l in enumerate(t.split("\n"), 1):
            if l.lstrip().startswith("#"):
                continue
            if PIPE_RC_RE.search(_strip_subst(l.split(" #")[0])):
                bad.append(f"{f}:{i}: {l.strip()[:100]}")
    return bad


def check(root, quiet=False):
    errors = []
    # 1. manifest
    want = manifest_text(root)
    have = open(os.path.join(root, "MANIFEST.sha256")).read()
    if want != have:
        w = dict(l.split("  ", 1)[::-1] for l in want.splitlines())
        h = dict(l.split("  ", 1)[::-1] for l in have.splitlines())
        for p in sorted(set(w) | set(h)):
            if w.get(p) != h.get(p):
                errors.append(f"MANIFEST: {p}: {'not listed' if p not in h else 'missing' if p not in w else 'hash differs'}")
    # 2. receipts
    rdir = os.path.join(root, "receipts")
    for n in sorted(os.listdir(rdir)):
        r = json.load(open(os.path.join(rdir, n)))
        if not os.path.isdir(os.path.join(root, r["run"])):
            errors.append(f"receipt {n}: no folder {r['run']}")
            continue
        listed = set()
        for p, h in r["files"].items():
            listed.add(p)
            f = os.path.join(root, p)
            if not os.path.exists(f):
                errors.append(f"receipt {n}: {p} missing")
            elif sha(open(f, "rb").read()) != h:
                errors.append(f"receipt {n}: {p} hash differs")
        on_disk = set(os.path.join(r["run"], p) for p in files_of(os.path.join(root, r["run"])))
        for p in sorted(on_disk - listed):
            errors.append(f"receipt {n}: {p} is in the folder but not in the receipt")
    runs = set(d for d in os.listdir(root) if os.path.isdir(os.path.join(root, d)) and d != "receipts")
    for d in sorted(runs - set(n[:-5] for n in os.listdir(rdir))):
        errors.append(f"folder {d} has no receipt")
    # 3. regression summaries
    for d in sorted(runs):
        folder = os.path.join(root, d)
        if os.path.exists(os.path.join(folder, "summary.tsv")) and os.path.exists(os.path.join(folder, "logs.tar.xz")):
            n, tot = check_regression(folder, errors)
            if not quiet:
                print(f"{d}: {n} modules, tests={tot[0]} pass={tot[1]} fail={tot[2]} skip={tot[3]}, test time {tot[4]:.0f} s")
    # 4. src stamps of the formal logs (outside evidence/, the same verdict)
    if root == EVIDENCE:
        check_formal(errors, quiet)
    # 5. files that git would never commit: untracked and matched by .gitignore (2026-11-25:
    # twelve formal_batch_*.out of c4c867b8 and 76f00ccb passed here in the working tree and
    # were missing from the commits)
    if root == EVIDENCE:
        r = subprocess.run(["git", "-C", REPO, "check-ignore", "--stdin"], capture_output=True,
                           input="".join(os.path.join(root, p) + "\n" for p in files_of(root)).encode())
        for p in r.stdout.decode().split():
            errors.append(f"IGNORED: {os.path.relpath(p, root)} is ignored by .gitignore and not tracked (git add -f)")
    # 6. simulator error lines in the logs
    found = log_error_lines(root)
    for p, n in sorted(found.items()):
        if p not in LOG_ERRORS_ALLOWED:
            errors.append(f"LOG_ERROR: {p}: {n} simulator error line(s) (SDF ERROR, VPI error, No tests left)")
        elif LOG_ERRORS_ALLOWED[p][0] != n:
            errors.append(f"LOG_ERROR: {p}: {n} error line(s), {LOG_ERRORS_ALLOWED[p][0]} allowed")
    for p in sorted(set(LOG_ERRORS_ALLOWED) - set(found)):
        if os.path.exists(os.path.join(root, p.split(":")[0])):
            errors.append(f"LOG_ERROR: {p}: allowed with {LOG_ERRORS_ALLOWED[p][0]} error lines, found none")
    # 7. pipelines whose || or && sees an always-0 status (repository scripts)
    if root == EVIDENCE:
        r = subprocess.run(["git", "-C", REPO, "ls-files", "*.sh"], capture_output=True, text=True)
        paths = [os.path.join(REPO, f) for f in r.stdout.split() if not f.startswith("evidence/")]
        for b in pipe_rc_issues(paths):
            errors.append(f"PIPE_RC: {os.path.relpath(b, REPO)}")
    if not quiet:
        runs_nolog = [d for d in sorted(runs) if not any(
            re.search(r"(\.(log|out|txt)|logs\.tar\.xz)$", p) for p in files_of(os.path.join(root, d)))]
        print(f"LOG_ERRORS {sum(found.values())} line(s) in {len(found)} log(s), {len(LOG_ERRORS_ALLOWED)} allowed")
        print(f"NO_LOG {len(runs_nolog)} run folder(s) without a log: " + " ".join(runs_nolog))
        for e in errors:
            print("ERROR", e)
        print(f"EVIDENCE_CHECK {'PASS' if not errors else 'FAIL'} ({len(files_of(root))} files, {len(errors)} errors)")
    return errors


def selftest(root):
    """Each broken copy must be reported, and the clean copy must pass."""
    reg = [d for d in sorted(os.listdir(root)) if os.path.exists(os.path.join(root, d, "summary.tsv"))][0]
    results = []
    with tempfile.TemporaryDirectory() as tmp:
        def copy(tag):
            dst = os.path.join(tmp, tag)
            shutil.copytree(root, dst)
            return dst

        results.append(("clean copy passes", not check(copy("clean"), quiet=True)))

        c = copy("log_byte")  # one byte of one archived log changed, manifest and receipt refreshed
        p = os.path.join(c, reg, "logs.tar.xz")
        m = members(p)
        k = sorted(m)[0]
        m[k] = m[k][:-1] + (b"X" if m[k][-1:] != b"X" else b"Y")
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as t:
            for name in sorted(m):
                ti = tarfile.TarInfo(name)
                ti.size = len(m[name])
                t.addfile(ti, io.BytesIO(m[name]))
        open(p, "wb").write(lzma.compress(buf.getvalue()))
        refresh(c, reg)
        e = check(c, quiet=True)
        results.append(("changed log byte caught by the summary hash", any("log hash differs" in x for x in e)))

        c = copy("pass_count")  # a pass count raised in the summary, manifest and receipt refreshed
        p = os.path.join(c, reg, "summary.tsv")
        lines = open(p).read().splitlines()
        f = lines[1].split("\t")
        f[2] = str(int(f[2]) + 1)
        lines[1] = "\t".join(f)
        open(p, "w").write("\n".join(lines) + "\n")
        refresh(c, reg)
        e = check(c, quiet=True)
        results.append(("raised pass count caught against results.xml", any("results.xml gives" in x for x in e)))

        # split runs (COCOTB_TESTCASE): the log line against the picked tests (added with the r5 regression)
        sp = os.path.join(root, reg, "summary.tsv")
        sl = open(sp).read().splitlines()
        hd = sl[0].split("\t")
        lg = members(os.path.join(root, reg, "logs.tar.xz"))
        xm = members(os.path.join(root, reg, "results_xml.tar.xz"))
        k = next(i for i in range(1, len(sl)) if any("TESTS=" in x and "PASS=" in x for x in
                 lg.get(sl[i].split("\t")[hd.index("module")] + ".log", b"").decode("utf8", "replace").splitlines()))
        run_k = sl[k].split("\t")[hd.index("module")]
        all_names = ",".join(sorted({(tc.get("name") or "").split("/")[0] for tc in ET.fromstring(xm[run_k + ".xml"]).iter("testcase")}))

        def split_copy(tag, pick, log_edit=None):
            c = copy(tag)
            p = os.path.join(c, reg, "summary.tsv")
            rows = [x.split("\t") for x in open(p).read().splitlines()]
            if "make_args" not in rows[0]:
                rows = [x + (["make_args"] if i == 0 else [""]) for i, x in enumerate(rows)]
            ci = rows[0].index("make_args")
            rows[k][ci] = (rows[k][ci] + " COCOTB_TESTCASE=" + pick).strip()
            if log_edit:
                lp = os.path.join(c, reg, "logs.tar.xz")
                m = members(lp)
                m[run_k + ".log"] = log_edit(m[run_k + ".log"])
                buf = io.BytesIO()
                with tarfile.open(fileobj=buf, mode="w") as t:
                    for name in sorted(m):
                        ti = tarfile.TarInfo(name)
                        ti.size = len(m[name])
                        t.addfile(ti, io.BytesIO(m[name]))
                open(lp, "wb").write(lzma.compress(buf.getvalue()))
                rows[k][rows[0].index("log_sha256")] = sha(m[run_k + ".log"])
            open(p, "w").write("\n".join("\t".join(x) for x in rows) + "\n")
            refresh(c, reg)
            return check(c, quiet=True)
        e = split_copy("split_clean", all_names)
        results.append(("split run: log line against its picked tests passes", not any(run_k in x for x in e)))
        e = split_copy("split_missing", all_names + ",no_such_test_r5")
        results.append(("split run: a picked test missing from results.xml caught", any("not in results.xml" in x and "no_such_test_r5" in x for x in e)))
        e = split_copy("split_tests", all_names, lambda b: re.sub(rb"TESTS=(\d+)", lambda mm: b"TESTS=%d" % (int(mm.group(1)) + 1), b))
        results.append(("split run: a changed log line caught", any("disagrees with results.xml" in x and run_k in x for x in e)))
        c = copy("other_part")   # an other_part column with a count the skipped tests do not back
        p_ = os.path.join(c, reg, "summary.tsv")
        rows = [x.split("\t") for x in open(p_).read().splitlines()]
        rows = [x + (["other_part"] if i == 0 else ["0"]) for i, x in enumerate(rows)]
        rows[k][-1] = "1"
        open(p_, "w").write("\n".join("\t".join(x) for x in rows) + "\n")
        refresh(c, reg)
        e = check(c, quiet=True)
        results.append(("other_part: a count not taken out of tests and skip caught", any(run_k in x and ("summary says" in x or "other_part" in x) for x in e)))

        c = copy("unlisted")  # a file nobody listed
        open(os.path.join(c, reg, "extra.log"), "w").write("x\n")
        e = check(c, quiet=True)
        results.append(("unlisted file caught", any("not listed" in x for x in e) and any("not in the receipt" in x for x in e)))

        c = copy("sdf_error")  # a simulator error line planted in a log that has none
        plain = [p for p in sorted(files_of(c)) if p.endswith(".log") and p not in LOG_ERRORS_ALLOWED
                 and not LOG_ERROR_RE.search(open(os.path.join(c, p), "rb").read())][0]
        open(os.path.join(c, plain), "ab").write(b"\nSDF ERROR: annot.sdf:1: Could not find intermodpath!\n")
        run = plain.split("/")[0]
        refresh(c, run)
        e = check(c, quiet=True)
        results.append(("planted SDF ERROR line caught", any("LOG_ERROR" in x and plain in x for x in e)))

        allowed = [p for p in sorted(LOG_ERRORS_ALLOWED) if os.path.exists(os.path.join(root, p))]
        if allowed:
            c = copy("more_errors")  # one more error line in an allowed log
            open(os.path.join(c, allowed[0]), "ab").write(b"\nVPI error: Could not insert intermodpath!\n")
            refresh(c, allowed[0].split("/")[0])
            e = check(c, quiet=True)
            results.append(("one more error line in an allowed log caught", any("allowed" in x and allowed[0] in x for x in e)))

        sh_bad = os.path.join(tmp, "bad.sh")
        open(sh_bad, "w").write("#!/bin/bash\npython3 gate.py | tee out.txt || exit 1\n")
        sh_good = os.path.join(tmp, "good.sh")
        open(sh_good, "w").write("#!/bin/bash\nset -o pipefail\npython3 gate.py | tee out.txt || exit 1\nn=$(ls | wc -l) || true\n")
        results.append(("pipeline decided on tee's status caught", bool(pipe_rc_issues([sh_bad])) and not pipe_rc_issues([sh_good])))

    # formal stamps: the newest stamped log against its own src, then two broken copies
    logs = os.path.join(REPO, "formal", "logs")
    stamped = sorted(d for d in os.listdir(logs) if os.path.exists(os.path.join(logs, d, "src_stamp.txt")))
    if stamped:
        st = read_stamp(os.path.join(logs, stamped[-1], "src_stamp.txt"))
        src_md5 = {p[len("../src/"):]: h for p, h in st["md5"].items() if p.startswith("../src/")}
        results.append(("formal stamp against its own src passes", not compare_stamp("t", st, st["src_tree"], src_md5, "t")))
        k = sorted(src_md5)[0]
        bad = dict(src_md5, **{k: "0" * 32})
        results.append(("formal stamp: one changed src md5 caught", bool(compare_stamp("t", st, st["src_tree"], bad, "t"))))
        results.append(("formal stamp: another src tree caught", bool(compare_stamp("t", st, "0" * 40, src_md5, "t"))))
    ok = True
    for name, r in results:
        print(f"SELFTEST {'ok  ' if r else 'FAIL'} {name}")
        ok &= r
    print(f"EVIDENCE_SELFTEST {'PASS' if ok else 'FAIL'} ({sum(r for _, r in results)} of {len(results)})")
    return ok


def refresh(root, run):
    """Make the manifest and the receipt of one run match the files again (selftest only)."""
    rp = os.path.join(root, "receipts", run + ".json")
    r = json.load(open(rp))
    r["files"] = {os.path.join(run, p): sha(open(os.path.join(root, run, p), "rb").read()) for p in files_of(os.path.join(root, run))}
    json.dump(r, open(rp, "w"), indent=2)
    open(os.path.join(root, "MANIFEST.sha256"), "w").write(manifest_text(root))


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "check"
    if cmd == "manifest":
        open(os.path.join(EVIDENCE, "MANIFEST.sha256"), "w").write(manifest_text(EVIDENCE))
        print(f"MANIFEST.sha256: {len(files_of(EVIDENCE))} files")
    elif cmd == "check":
        sys.exit(1 if check(EVIDENCE) else 0)
    elif cmd == "selftest":
        sys.exit(0 if selftest(EVIDENCE) else 1)
    elif cmd == "formal":
        errors = []
        check_formal(errors)
        for e in errors:
            print("ERROR", e)
        print(f"FORMAL_STAMPS {'PASS' if not errors else 'FAIL'} ({len(errors)} errors)")
        sys.exit(1 if errors else 0)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
