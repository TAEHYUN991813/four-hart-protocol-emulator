#!/usr/bin/env python3
# Verilator 커버리지 측정(142 run) 결과를 증거 폴더(run 표, 파일별 표, 합친 dat, 로그 묶음)와 저장소 밖 dat 묶음으로 만드는 조립 스크립트
import hashlib, os, re, shutil, subprocess, sys, tarfile, lzma

S = os.path.dirname(os.path.abspath(__file__)) + "/cov"
out, outside = sys.argv[1], sys.argv[2]
OSS = "/mnt/ext/60_CONTEST_WORK/61_ISPD2027_CONTEST_20261102/rootfs/opt/oss-cad-suite"
EXCLUDED = ["test_mbist.pdk", "test_mbist.fault", "test_su", "test_su_model", "test_tickgen", "test_usb_fs_unit"]

cmds = dict(l.rstrip("\n").split("\t", 1) for l in open(S + "/runs.tsv"))
cmds["test_sht1x"] = "make -B NODUMP=1 COCOTB_TEST_MODULES=test_sht1x"
cmds["test_zacwire"] = "make -B NODUMP=1 COCOTB_TEST_MODULES=test_zacwire"
rows = []
for l in open(S + "/results.tsv"):
    run, rc, sec, rest = l.rstrip("\n").split("\t")
    m = re.search(r"TESTS=(\d+) PASS=(\d+) FAIL=(\d+) SKIP=(\d+)", rest)
    t, p, f, s = m.groups() if m else ("", "", "", "")
    rows.append((run, rc[3:], sec.split()[0], t, p, f, s, cmds[run]))
rows.sort()
assert len({r[0] for r in rows}) == len(rows)
assert not set(EXCLUDED) & {r[0] for r in rows}
os.makedirs(out + "/run", exist_ok=True)
with open(out + "/runs.tsv", "w") as fh:
    fh.write("run\trc\tseconds\ttests\tpass\tfail\tskip\tcommand\n")
    for r in rows:
        fh.write("\t".join(r) + "\n")

dats = sorted(S + "/out/%s.dat" % r[0] for r in rows if os.path.exists(S + "/out/%s.dat" % r[0]))
by_file = subprocess.run([sys.executable, S + "/cov_summary.py"] + dats, capture_output=True, text=True, check=True).stdout
open(out + "/coverage_by_file.tsv", "w").write(by_file)

# one coverage file for all runs: the worker folder of each path cut down to src/, macro/ or test/
# (the same rule as cov_summary.py), the counts of a point added over the runs
pts = {}
for fn in dats:
    for ln in open(fn, encoding="latin-1"):
        if ln.startswith("C '"):
            key, cnt = ln[3:].rstrip("\n").rsplit("' ", 1)
            key = re.sub(r"(^|\x01)f(\x02)?[^\x01]*/(src|macro|test)/", lambda m: m.group(1) + "f" + (m.group(2) or "") + m.group(3) + "/", key)
            key = re.sub(r"(^|\x01)f(\x02)?test/\.\./", lambda m: m.group(1) + "f" + (m.group(2) or ""), key)
            pts[key] = pts.get(key, 0) + int(cnt)
with lzma.open(out + "/merged_coverage.dat.xz", "wt", encoding="latin-1", preset=9) as b:
    b.write("# SystemC::Coverage-3\n")
    for key in sorted(pts):
        b.write("C '%s' %d\n" % (key, pts[key]))
# the merged file is read back by verilator_coverage as a check of its format
env = dict(os.environ, PATH=OSS + "/bin:" + os.environ["PATH"], VERILATOR_ROOT=OSS + "/share/verilator")
chk = S + "/merged_check.dat"
with lzma.open(out + "/merged_coverage.dat.xz", "rb") as a, open(chk, "wb") as b:
    b.write(a.read())
r = subprocess.run(["verilator_coverage", "--rank", chk], env=env, capture_output=True, text=True)
print("verilator_coverage reads the merged file:", r.returncode == 0, len(pts), "points")
again = subprocess.run([sys.executable, S + "/cov_summary.py", chk], capture_output=True, text=True, check=True).stdout
assert r.returncode == 0 and again == by_file, "the merged file does not give the table of the runs"

with tarfile.open(out + "/logs.tar.xz", "w:xz", preset=9) as t:
    for r in rows:
        t.add(S + "/out/%s.log" % r[0], arcname="logs/%s.log" % r[0])

for f in ("worker.sh", "all.sh", "cov_summary.py"):
    shutil.copy2(S + "/" + f, out + "/run/" + f)
shutil.copy2(os.path.abspath(__file__), out + "/run/covpack.py")
with open(out + "/run/excluded.txt", "w") as fh:
    for e in EXCLUDED:
        fh.write("%s\t%s\n" % (e, cmds[e]))

os.makedirs(outside, exist_ok=True)
tar = outside + "/coverage_dat_per_run.tar"
with tarfile.open(tar, "w") as t:
    for d in dats:
        t.add(d, arcname=os.path.basename(d))
h = hashlib.sha256(open(tar, "rb").read()).hexdigest()
print(len(rows), "runs;", len(dats), "dat;", "fail", sum(r[1] != "0" for r in rows), "; outside", tar, os.path.getsize(tar), h)
for f in sorted(os.listdir(out)):
    p = out + "/" + f
    if os.path.isfile(p):
        print(f, os.path.getsize(p))
