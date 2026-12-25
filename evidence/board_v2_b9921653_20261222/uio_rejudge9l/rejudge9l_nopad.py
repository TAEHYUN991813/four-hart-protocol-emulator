#!/usr/bin/env python3
# ADD9l 오프라인 재판정 도구(add9j/rejudge9j.py 사본): 재생 시작 앞 표본을 뺀(ADD9j) 캡처를 그대로 또는 선 레벨(uio_oe ? uio_out : uio_in, add9l/line_level.py)로 바꿔 다시 판정
"""usage: rejudge9j.py <run folder> <job> <out dir> <mode> [<other expect json>]
mode: crop   = ADD9j rule only (the rule in force)
      line   = ADD9j rule, then the ADD9l line level: uio_in := (uio_out & uio_oe) | (uio_in & ~uio_oe)
      invout = negative control: line with uio_out inverted (a wrong chip value on the driven bits)
      otherexp = negative control: line, judged against another row's expected value (5th argument)
      (the line modes print R9L ... NA when the capture has no uio_out column)
prints one line: R9L <mode> <job> <verdict> expected=<n> got=<n> run=<run>"""
import csv, json, os, re, subprocess, sys

G = '<work>/GATE/allproto_board_20261216'
run, job, out, mode = sys.argv[1:5]
os.makedirs(out, exist_ok=True)
rn = os.path.basename(run.rstrip("/"))
src = os.path.join(run, "04_capture_data", job + ".csv")
rowtsv = os.path.join(run, "rows", job + ".tsv")
scale = os.path.exists(os.path.join(run, "05_scripts", "apply_scale.py"))
OFF = os.path.join(run, "add9g_c_rejudge_r3")   # ADD9g-c r3: the summary takes these rows from the offline re-judge folder
if os.path.exists(os.path.join(OFF, job + ".csv")):
    src, rowtsv, scale, tin = os.path.join(OFF, job + ".csv"), os.path.join(OFF, job + ".tsv"), True, 0x10000001
else:
    tin = int(open(os.path.join(run, "03_logs", job + ".t0.txt")).read().split()[3], 16)
# reference: the run's row table copy in 05_scripts names the expected value; its sha must match the run log
rows = [r for f in os.listdir(os.path.join(run, "05_scripts")) if f.endswith(".tsv") and "rows" in f
        for r in csv.reader(open(os.path.join(run, "05_scripts", f)), delimiter="\t") if r and r[0] == job]
fw, ej = rows[-1][1], os.path.join(G, rows[-1][4])
if mode == "otherexp":
    ej = sys.argv[5]
lines = open(src).read().split("\n")
hdr = [x.strip() for x in lines[0].split(",")]
cts = next(i for i, x in enumerate(hdr) if re.match(r"^ila_ts(\[|$)", x))
data = [l for l in lines[2:] if l and l[0].isdigit()]
ts = [int(l.split(",")[cts], 16) for l in data]
cut = tin
if cut is not None:
    k = max([i for i, t in enumerate(ts) if t < cut] or [-1])
    keep = []
    if k >= 0:
        f = data[k].split(",")
        f[cts] = "%0*x" % (len(f[cts]), cut - 1)
        keep.append(",".join(f))
    keep += [l for l, t in zip(data, ts) if t >= cut]
    data = keep
csvo = os.path.join(out, "%s.%s.csv" % (job, mode))
if mode in ("line", "invout", "otherexp"):
    cu = next((i for i, x in enumerate(hdr) if re.match(r"^(.*/)?uio_out(\[|$)", x)), None)
    if cu is None:
        print("R9L %s %s NA expected=- got=- run=%s samples=%d cut=%x no uio_out column" % (mode, job, rn, len(data), cut))
        sys.exit(0)
    ci = next(i for i, x in enumerate(hdr) if re.match(r"^(.*/)?uio_in(\[|$)", x))
    co = next(i for i, x in enumerate(hdr) if re.match(r"^(.*/)?uio_oe(\[|$)", x))
    nd = []
    for l in data:
        f = l.split(",")
        i, e, u = int(f[ci], 16), int(f[co], 16), int(f[cu], 16)
        if mode == "invout":
            u = ~u & 0xff
        f[ci] = "%0*x" % (len(f[ci]), (u & e) | (i & ~e & 0xff))
        nd.append(",".join(f))
    data = nd
open(csvo, "w").write("\n".join(lines[:2] + data) + "\n")
nv = os.path.join(out, "%s.%s_ila.vcd" % (job, mode))
subprocess.run(["python3", '<work>/GATE/v2_20261220/zcu104_g_y03/norm13_nopad.py', csvo, nv, "--pcol", "uio_in"], check=True, capture_output=True)
if scale:
    subprocess.run(["python3", G + "/add9f/apply_scale.py", ej, nv], check=True, capture_output=True)
env = dict(os.environ, SIGROKDECODE_DIR=G + "/decoders")
p = subprocess.run(["python3", G + "/run_allproto_v2.py", "judge", fw, nv, rowtsv, ej,
                    "--run", job, "--evidence", run], capture_output=True, text=True, env=env, timeout=1500)
j = [l for l in p.stdout.splitlines() if l.startswith("ALLPROTO")]
v = re.search(r"^ALLPROTO \S+ (\S+)", j[-1]).group(1) if j else "NOJUDGE"
e = re.search(r"expected=(\S+) got=(\S+)", j[-1]) if j else None
print("R9L %s %s %s expected=%s got=%s run=%s samples=%d cut=%s" % (mode, job, v, e.group(1) if e else "-", e.group(2) if e else "-", rn,
                                                                    len(data), "%x" % cut if cut is not None else "-"))
os.remove(csvo)
