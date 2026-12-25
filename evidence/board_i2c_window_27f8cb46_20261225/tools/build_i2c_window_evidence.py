#!/usr/bin/env python3
# I2C 창 등록 시험의 실행 폴더를 저장소 증거 폴더와 receipt 로 옮기는 도구: 판정기 재실행 대조, 등록 해시 대조, 따로 센 재계수, 개발 측정과 예행의 원문, 개인 문자열 가림
"""usage: python3 -B build_i2c_window_evidence.py <run folder> <output dir>      (refuses if anything differs or the output exists)"""
import hashlib, io, json, os, re, shutil, subprocess, sys, tarfile, time
H = os.path.dirname(os.path.abspath(__file__)); IW = os.path.dirname(H); REG = IW + "/reg"; J = "<work>"; P2 = J + "/GATE/v3v4_20261222/board_ps_hosts_sub2"; EB = J + "/40_BOARD_EVIDENCE_20261119"
RUN, OUT = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]); sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read(); txt = lambda p: open(p, encoding="utf8", errors="replace").read()
stamp = lambda p: time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.stat(p).st_mtime))
EARLY = ["ps_i2c_win_dev_20261225_1506", "ps_i2c_win_dev_20261225_1509", "ps_i2c_win_dev_20261225_1513", "ps_i2c_auto_dev_20261225_1531", "ps_i2c_auto_dev_20261225_1535", "ps_i2c_auto_dev_20261225_1539", "ps_i2c_window_rehearsal_20261225_1546", "ps_i2c_window_rehearsal_20261225_1550"]
def refuse(why): print("EVIDENCE_REFUSED", why); sys.exit(2)
def run(*a): return subprocess.run(a, capture_output=True, text=True)
# 1. the run is finished, the judge gives the same text again, the registered files are the ones that ran
res = txt(RUN + "/RESULT_lines.txt"); m = re.search(r"^I2C_WINDOW_RUN_DONE i2c_window \S+ I2C_WINDOW_JUDGE (\w+)$", res, re.M) or refuse("the run did not finish"); verdict = m.group(1)
logs = RUN + "/03_logs/"; parts = [logs + "i2cw_run%d.txt" % k for k in range(6)]
again = run(sys.executable, "-B", REG + "/judge_i2c_window.py", REG + "/plan.tsv", "100", "100", "20", *parts, logs + "i2cw_c1.txt", logs + "i2cw_c2.txt")
if again.stdout != txt(RUN + "/judge.txt"): refuse("the judge's text differs from judge.txt")
pre = txt(REG + "/PREREG_i2c_window.md"); table = re.findall(r"^\| `([^`]+)` \| `([0-9a-f]{64})` \|$", pre, re.M); here = lambda n: n.replace("P2/", P2 + "/", 1) if n.startswith("P2/") else REG + "/" + n
bad = [n for n, h in table if sha(rd(here(n))) != h]; ran = [n for n, h in table if os.path.isfile(RUN + "/05_scripts/" + os.path.basename(n)) and sha(rd(RUN + "/05_scripts/" + os.path.basename(n))) != h]
if len(table) != 14 or bad or ran: refuse("registered files: %d, changed since %s, not the ones that ran %s" % (len(table), bad, ran))
if rd(RUN + "/05_scripts/PREREG_i2c_window.md") != rd(REG + "/PREREG_i2c_window.md") or os.stat(REG + "/PREREG_i2c_window.md.ots").st_mtime > os.stat(logs + "load.txt").st_mtime: refuse("the registration is not the stamped one, or the stamp is later than the run")
bit = rd(P2 + "/build/zcu104_demo_strip.bit"); md5 = hashlib.md5(bit).hexdigest(); NAME = "board_i2c_window_%s_%s" % (md5[:8], re.search(r"_(\d{8})_\d{4}$", RUN).group(1)); EV = OUT + "/evidence/" + NAME
if os.path.exists(EV): refuse(EV + " exists")
PP = EV + ".partial"; shutil.rmtree(PP, ignore_errors=True); os.makedirs(PP); orig = []
# 2. copies
def put(src, dst): d = PP + "/" + dst; os.makedirs(os.path.dirname(d), exist_ok=True); shutil.copyfile(src, d); orig.append((dst, sha(rd(src))))
def put_tree(src, dst, skip=(".ila", ".pyc", ".bit", ".elf", ".vcd")):
    for r, ds, fs in os.walk(src):
        ds[:] = sorted(x for x in ds if x != "__pycache__")
        for f in sorted(fs):
            if not f.endswith(skip): put(os.path.join(r, f), os.path.join(dst, os.path.relpath(os.path.join(r, f), src)))
def write(dst, s): d = PP + "/" + dst; os.makedirs(os.path.dirname(d), exist_ok=True); open(d, "w", encoding="utf8").write(s)
for f in ("PREREG_i2c_window.md", "PREREG_i2c_window.md.ots"): put(REG + "/" + f, "registration/" + f)
write("registration_check.txt", "# %d of %d files of the registration's table are the same at build time, and the ones that ran are the same\n" % (len(table), len(table)) + "".join("OK  %s  %s\n" % (h, n) for n, h in table))
put_tree(RUN, "run"); put(REG + "/run1_stdout.txt", "run/runner_stdout.txt"); write("rerun/judge.txt", again.stdout)
rc = run(sys.executable, "-I", H + "/recount_i2c_window.py", RUN, PP + "/recount_rows.tsv")
if rc.returncode: refuse("recount: " + rc.stderr[-300:])
write("recount/recount_out.txt", rc.stdout); os.rename(PP + "/recount_rows.tsv", PP + "/recount/rows.tsv")
for e in EARLY: put_tree(EB + "/" + e, "earlier/" + e)
for f in sorted(os.listdir(IW + "/dev")):
    if os.path.isfile(IW + "/dev/" + f): put(IW + "/dev/" + f, "earlier/scripts/" + f)
for f in ("rehearsal1_stdout.txt", "rehearsal2_stdout.txt", "plan_rehearsal.tsv"): put(REG + "/" + f, "earlier/scripts/" + f)
for n, h in table:
    if not n.endswith((".bit", ".ltx")): put(here(n), "tools/" + n.replace("P2/", "", 1))
for f in ("bm/ps_bm_io.c", "bm/ps_bm_io.h", "bm/build_iic.sh"): put(P2 + "/" + f, "tools/" + f)
put_tree(P2 + "/bm/shim", "tools/bm/shim"); put_tree(P2 + "/zcu104_demo_ps/rtl", "tools/zcu104_demo_ps/rtl")
for f in ("bit_md5.txt", "built_from.txt", "strip.out", "emio_rows.txt", "contention.txt", "oe_check_e3.txt", "bank_ports.txt", "bitgen_props.txt", "utilization.rpt", "timing_summary.rpt"): put(P2 + "/build/" + f, "tools/build/" + f)
put(H + "/recount_i2c_window.py", "tools/recount_i2c_window.py"); put(H + "/build_i2c_window_evidence.py", "tools/build_i2c_window_evidence.py"); put(H + "/fig/gen_fig_i2c.py", "tools/fig/gen_fig_i2c.py")
for f in ("test_i2c_pel_auto.py", "run_sim.sh"): put(IW + "/i2c_auto/" + f, "sim/" + f)
put_tree(H + "/sim_out", "sim/out")
write("bitstream.sha256", "%s  zcu104_demo_strip.bit\n%s  zcu104_demo_strip.bit (md5)\n" % (sha(bit), md5)); write("original_files.sha256", "".join("%s  ./%s\n" % (h, d) for d, h in orig))
# 3. private strings (the registration and the proofs stay as they are)
A, B, S = b"auto" + b"nics", b"Think" + b"Pad", b"003A0050" + b"3233511739363634"; ADDR = rb"(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}"; TS = rb"100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}"
SUBS = [(re.compile(a), b) for a, b in ((rb"[A-Za-z0-9_.]+-" + B + rb"-P14s-Gen-6-AMD", b"linux-notebook"), (re.escape(J.encode()), b"<work>"), (rb"/mnt" rb"/ext/60_CONTEST_WORK/[A-Za-z0-9_.-]+", b"<other work>"), (rb"/home" rb"/xilinx\b", b"<board home>"),
        (rb"/home" rb"/[A-Za-z0-9_.-]+", b"<home>"), (rb"\b[A-Za-z0-9_.+-]+@(?:\d{1,3}\.){3}\d{1,3}\b", b"<account>@<address>"), (rb"\b[A-Za-z0-9_.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b", b"<account>@<address>"),
        (rb"\b" + ADDR + rb"\b", b"<private address>"), (rb"\b" + TS + rb"\b", b"<private address>"), (re.escape(S), b"<ST-LINK serial>"), (rb"(xilinx_tcf/Xilinx/)[0-9A-Za-z]+", rb"\1<JTAG cable serial>"), (re.escape(A), b"linux-mini"))]
LEFT = [re.compile(x) for x in (rb"/home" rb"/[A-Za-z0-9_]", B, re.escape(A), rb"@(?:\d{1,3}\.){3}\d{1,3}", rb"\b" + ADDR + rb"\b", rb"\b" + TS + rb"\b", re.escape(S), rb"xilinx_tcf/Xilinx/(?!<JTAG)[0-9A-Za-z]", rb"/mnt" rb"/ext/")]
def files(): return sorted(os.path.relpath(os.path.join(r, f), PP) for r, _, fs in os.walk(PP) for f in fs)
def clean(b):
    n = 0
    for rx, new in SUBS: b, k = rx.subn(new, b); n += k
    return b, n
red = []
for f in files():
    if f.startswith("registration/"): continue
    b = rd(PP + "/" + f); c, n = clean(b)
    if n: open(PP + "/" + f, "wb").write(c); red.append("%s\t%s\t%d\t%s\n" % (f, sha(b), n, sha(c)))
write("redactions.tsv", "file\tsha256_before\treplacements\tsha256_after\n" + "".join(red))
if run(sys.executable, "-I", H + "/recount_i2c_window.py", PP + "/run").stdout != rc.stdout: refuse("the recount on the copy differs")
# 4. archives of the copied scripts and of the earlier runs, a list of the members beside each
arch = {}
for d in ("run/05_scripts", "earlier"):
    par, base = os.path.split(PP + "/" + d); mem = sorted(os.path.relpath(os.path.join(r, f), par) for r, _, fs in os.walk(PP + "/" + d) for f in fs); arch[d] = len(mem)
    open(par + "/" + base + ".tar.xz.sha256", "w").write("".join("%s  %s\n" % (sha(rd(par + "/" + x)), x) for x in mem))
    x = subprocess.run(["tar", "--sort=name", "--mtime=@0", "--owner=0", "--group=0", "--numeric-owner", "-C", par, "-cJf", par + "/" + base + ".tar.xz", base], env=dict(os.environ, XZ_OPT="-6 -T1", LC_ALL="C"), capture_output=True, text=True)
    if x.returncode: refuse("tar: " + x.stderr)
    shutil.rmtree(PP + "/" + d)
# 5. the summary from its template, the list of files, the receipt
sims = txt(H + "/sim_out/hosts.txt").strip(); t = txt(H + "/summary_template.md"); gates = re.findall(r"^\S+ \S+ GATE_OK .*$", txt(REG + "/run1_stdout.txt"), re.M)
fill = {"NAME": NAME, "MD5": md5[:8], "VERDICT": verdict, "JUDGE": "".join("- `%s`\n" % l.strip() for l in again.stdout.strip().split("\n")).rstrip(), "RECOUNT": "".join("- %s\n" % l for l in rc.stdout.strip().split("\n")).rstrip(), "STAMP": stamp(REG + "/PREREG_i2c_window.md.ots"), "START": stamp(logs + "load.txt"), "END": stamp(RUN + "/judge.txt"),
        "GATES": "".join("- Pin gate: `%s`\n" % g for g in gates).rstrip(), "CURRENT": "".join("- `%s`\n" % l for l in res.split("\n") if l.startswith(("CURRENT", "CLK "))).rstrip(), "SIM": sims, "NEARLY": str(arch["earlier"]), "NSCR": str(arch["run/05_scripts"])}
for k, v in fill.items(): assert t.count("@%s@" % k) >= 1, k; t = t.replace("@%s@" % k, v)
assert not re.search(r"@[A-Z]+@", t); open(PP + "/summary.md", "wb").write(clean(t.encode())[0])
left = []
for f in files():
    if f.startswith("registration/") or f.endswith(".ots"): continue
    b = rd(PP + "/" + f)
    if f.endswith(".tar.xz"):
        with tarfile.open(fileobj=io.BytesIO(b)) as tf: b = b"\n".join(tf.extractfile(q).read() for q in tf.getmembers() if q.isfile())
    left += ["%s: %r" % (f, x.group(0)[:40]) for rx in LEFT for x in rx.finditer(b)]
if left: print("\n".join(left[:20])); refuse("%d private strings left" % len(left))
fl = [f for f in files() if f != "files.sha256"]; write("files.sha256", "".join("%s  ./%s\n" % (sha(rd(PP + "/" + f)), f) for f in fl)); os.rename(PP, EV); fl.append("files.sha256"); big = [f for f in fl if os.path.getsize(EV + "/" + f) > 1000000]
if big: print("LARGER THAN 1 MB:", big)
one = lambda rx: re.search(rx, rc.stdout).group(1); rec = {"run": NAME, "claims": ["C7"], "proves": "The chip as an I2C device finds by itself when the host reads SDA: the hard I2C controller of the Zynq device around the FPGA, run by the vendor's unmodified driver, at 72 SCL rates the two had never met before (101 to 379 kHz), 100 searches each, against the host's own sweep and a rule written down before; v4 RTL (src/ 8c316b21), an FPGA emulation, a bus inside the device.",
    "date": "2026-12-25", "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit with the processing system's controllers built from it (tools/build/built_from.txt)"}, "artifact": {"kind": "FPGA board run", "bit": md5},
    "result": {"summary": "I2C_WINDOW_JUDGE %s; " % verdict + "; ".join(l.strip() for l in rc.stdout.strip().split("\n"))}, "reproduce": "tools/run_i2c_window.sh with the registered files (registration/PREREG_i2c_window.md section 9); tools/judge_i2c_window.py on run/03_logs; tools/recount_i2c_window.py run",
    "outside": [], "files": {"%s/%s" % (NAME, f): sha(rd(EV + "/" + f)) for f in fl}}
os.makedirs(OUT + "/evidence/receipts", exist_ok=True); json.dump(rec, open(OUT + "/evidence/receipts/" + NAME + ".json", "w"), indent=1, ensure_ascii=False)
print("EVIDENCE_DONE", EV, "files", len(fl), "redacted", len(red), "verdict", verdict)
