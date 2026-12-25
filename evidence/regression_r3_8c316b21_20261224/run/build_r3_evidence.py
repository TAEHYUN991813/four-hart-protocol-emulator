#!/usr/bin/env python3
# r3_full(통합 트리 1eecfff2 의 전체 재실행)의 results.xml·로그를 evidence 회귀 형식으로 묶는 도구, 기대 run 이 빠지면 FAIL
"""usage: build_r3_evidence.py <out dir>

Builds evidence/regression_r3_8c316b21_20261224 in the layout of regression_src_8c316b21:
summary.tsv (one row per run of expected_runs.tsv, with the host, make status, wall time, the
counts from results.xml and the number of FWLOAD lines of the log), results_xml.tar.xz and
logs.tar.xz, plus blind/ (the 73 blind tests: results, logs, the judge script and its output),
the registrations with their stamps, and the scripts that ran it in run/.

A run of expected_runs.tsv without a line in q/summary_all.tsv, without results.xml or without
a log is listed, and the tool exits 1 after writing what it has (the folder is then not
complete). The verdict of the registration (PREREG_r3_full.md, section "판정") is the director's;
this tool only gathers and counts.
"""
import hashlib, io, lzma, os, shutil, sys, tarfile, xml.etree.ElementTree as ET

G = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/v3v4_20261222/r3_full"
HOST = {"fpga-work": G + "/runs_pc", "linux-mini": G + "/fetched/linux-mini",
        "taehyun": G + "/fetched/taehyun", "window-mini": G + "/runs_wm"}
TREE = "integration tree 1eecfff2 (src 8c316b21), %s"
out = sys.argv[1]
sha = lambda b: hashlib.sha256(b).hexdigest()

exp = [l.rstrip("\n").split("\t") for l in open(G + "/expected_runs.tsv") if l.strip() and not l.startswith("#")]
have = {}
for l in open(G + "/q/summary_all.tsv"):
    r = l.rstrip("\n").split("\t")
    have.setdefault(r[1], []).append(r)

head = ("module make_args host make_rc wall_s tests pass fail skip test_time_s fwload_lines expected_tests "
        "expected_skip tree log_sha256 results_xml_sha256 failed_tests skip_reasons").split()
rows, xmls, logs, missing, notes = [], {}, {}, [], []
for e in exp:
    run, args, etests, eskip = e[0], e[1], e[2], e[3]
    if run not in have:
        missing.append(f"{run}: no line in q/summary_all.tsv")
        continue
    if len(have[run]) > 1:
        notes.append(f"{run}: {len(have[run])} lines in q/summary_all.tsv ({', '.join(x[0] for x in have[run])}); the first is used here")
    s = have[run][0]
    host = s[0]
    d = HOST[host]
    xp, lp = os.path.join(d, "results", run + ".xml"), os.path.join(d, "logs", run + ".log")
    if not os.path.exists(xp):
        missing.append(f"{run}: no results.xml at {host}")
        continue
    xb = open(xp, "rb").read()
    lb = open(lp, "rb").read() if os.path.exists(lp) else b""
    if not lb:
        missing.append(f"{run}: no log at {host}")
    n = p = f = sk = 0; t = 0.0; failed, skips = [], []
    for tc in ET.fromstring(xb).iter("testcase"):
        n += 1; t += float(tc.get("time", 0))
        if tc.find("skipped") is not None:
            sk += 1; skips.append(f"{tc.get('name')}: {(tc.find('skipped').get('message') or '').strip()}")
        elif tc.find("failure") is not None or tc.find("error") is not None:
            f += 1; failed.append(tc.get("name"))
        else:
            p += 1
    if [str(n), str(p), str(f), str(sk)] != s[2:6]:
        notes.append(f"{run}: results.xml counts {n}/{p}/{f}/{sk} differ from q/summary_all.tsv {'/'.join(s[2:6])}")
    fw = lb.count(b"FWLOAD name=")
    rows.append([run, args, host, s[6], s[7], n, p, f, sk, f"{t:.0f}", fw, etests, eskip, TREE % host,
                 sha(lb) if lb else "", sha(xb), ",".join(failed), " | ".join(skips)])
    xmls[run + ".xml"] = xb
    if lb:
        logs[run + ".log"] = lb


def tar_xz(path, files):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tf:
        for name in sorted(files):
            ti = tarfile.TarInfo(name); ti.size = len(files[name]); ti.mtime = 0; ti.mode = 0o644
            tf.addfile(ti, io.BytesIO(files[name]))
    open(path, "wb").write(lzma.compress(buf.getvalue(), preset=9))


def tar_dir_xz(path, root, empty_note=None):
    files = {}
    for dp, _, fs in os.walk(root):
        for fn in fs:
            full = os.path.join(dp, fn)
            rel = os.path.relpath(full, root)
            data = open(full, "rb").read()
            if not data and rel.endswith(".xml"):
                rel += ".empty"            # an empty results file of a stopped run: not a results file
                if empty_note is not None:
                    empty_note.append(rel)
            files[rel] = data
    tar_xz(path, files)
    return len(files)


os.makedirs(out, exist_ok=True)
with open(os.path.join(out, "summary.tsv"), "w") as fo:
    fo.write("\t".join(head) + "\n")
    for r in sorted(rows, key=lambda r: r[0]):
        fo.write("\t".join(str(x) for x in r) + "\n")
tar_xz(os.path.join(out, "results_xml.tar.xz"), xmls)
tar_xz(os.path.join(out, "logs.tar.xz"), logs)

# blind 73
b = os.path.join(out, "blind"); os.makedirs(b, exist_ok=True)
nb = tar_dir_xz(os.path.join(b, "results.tar.xz"), G + "/blind/results")
nl = tar_dir_xz(os.path.join(b, "logs.tar.xz"), G + "/blind/logs")
empties = []
ni = tar_dir_xz(os.path.join(b, "interrupted.tar.xz"), G + "/blind/interrupted", empties)
for fn in ("judge_r3_blind.py", "jobs.tsv", "jobs3.tsv"):
    shutil.copy2(os.path.join(G, "blind", fn), b)

# registrations and scripts
reg = os.path.join(out, "registration"); os.makedirs(reg, exist_ok=True)
for fn in sorted(os.listdir(G)):
    if fn.startswith(("PREREG_r3_full", "SHA256SUMS_r3_full")) or fn in ("expected_runs.tsv", "expected_tests.tsv", "expected_extra64.tsv"):
        shutil.copy2(os.path.join(G, fn), reg)
run = os.path.join(out, "run"); os.makedirs(run, exist_ok=True)
for fn in ("r3_dispatch.sh", "r3_dispatch2.sh", "r3_launch.sh", "r3_wm.sh", "jobs.tsv", "jobs_extra.tsv", "build_r3_evidence.py"):
    if os.path.exists(os.path.join(G, fn)):
        shutil.copy2(os.path.join(G, fn), run)
shutil.copy2(G + "/q/summary_all.tsv", os.path.join(run, "q_summary_all.tsv"))
# the director's verdict and its notes
ver = os.path.join(out, "verdict"); os.makedirs(ver, exist_ok=True)
for fn in ("VERDICT_r3.txt", "VERDICT_r3_withdrawn.txt", "VERDICT_r3_NOTE.txt", "RULE2B_words.tsv"):
    if os.path.exists(os.path.join(G, fn)):
        shutil.copy2(os.path.join(G, fn), ver)
# make arguments of the blind results (named after the test), for tools/sim_gap_check.py
blind_args = {}
for jf in ("jobs.tsv", "jobs3.tsv"):
    for l in open(os.path.join(G, "blind", jf)):
        f = l.rstrip("\n").split("\t")
        if len(f) >= 3 and not l.startswith("#"):
            blind_args[f[1]] = f"COCOTB_TEST_MODULES=test_{f[0]} COCOTB_TESTCASE={f[1]} COCOTB_RANDOM_SEED={f[2]}"
import json as _json
open(os.path.join(out, "blind", "make_args.json"), "w").write(_json.dumps(dict(sorted(blind_args.items())), indent=1) + "\n")

tot = [sum(int(r[i]) for r in rows) for i in (5, 6, 7, 8)]
with open(os.path.join(out, "build_report.txt"), "w") as fo:
    fo.write(f"expected runs {len(exp)}; gathered {len(rows)}; missing {len(missing)}\n")
    fo.write(f"tests {tot[0]}, pass {tot[1]}, fail {tot[2]}, skipped {tot[3]} (over the gathered runs)\n")
    fo.write(f"runs with make status not 0: {sum(1 for r in rows if r[3] not in ('0',))}\n")
    fo.write(f"runs with fwload 1 in expected_runs.tsv and no FWLOAD line: "
             f"{sum(1 for e, r in ((e, next((x for x in rows if x[0] == e[0]), None)) for e in exp) if r and e[4] == '1' and r[10] == 0)}\n")
    fo.write(f"blind: {nb} result files, {nl} log files, {ni} files of interrupted runs (not judged, ADD7; {len(empties)} empty results files stored as .xml.empty)\n")
    for m in missing:
        fo.write("MISSING " + m + "\n")
    for n_ in notes:
        fo.write("NOTE " + n_ + "\n")
print(open(os.path.join(out, "build_report.txt")).read(), end="")
print("BUILD_R3_EVIDENCE", "COMPLETE" if not missing else f"INCOMPLETE ({len(missing)} missing)")
sys.exit(1 if missing else 0)
