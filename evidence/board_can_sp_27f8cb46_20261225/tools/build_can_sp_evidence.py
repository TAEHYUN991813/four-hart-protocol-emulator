#!/usr/bin/env python3
# CAN ACK 탐색 등록 시험의 실행 폴더를 저장소 증거 폴더와 receipt 로 옮기는 도구(build_i2c_window_evidence.py 를 본보기로): 판정기 재실행 대조, 등록 해시 대조, 따로 센 재계수, 개발·예행은 이름과 판정 줄만, 개인 문자열 가림
"""usage: python3 -B build_can_sp_evidence.py <run folder> <output dir>      (refuses if anything differs or the output exists)
   Writes <output dir>/evidence/board_can_sp_<bit md5 8>_<date>/ and <output dir>/evidence/receipts/<that name>.json.
   Inputs: the run folder; W/reg (the registration PREREG_can_sp.md and its .ots, the registered files of its section 9);
   W/bm (the transmitter's program and its build); W/fast (the simulation's test bench); W/evidence/sim_out and
   W/evidence/fig/out (when present); the recount (recount_can_sp.py, run here).
   CANSP_TEST=1: the test of this tool on a rehearsal folder (REHEARSAL=1 runs: 20 searches, plan_rehearsal.tsv, no
   registration yet): PREREG_body.md stands for the registration, its table and stamp are not checked, the name ends in
   _TEST. Never for evidence."""
import hashlib, io, json, os, re, shutil, subprocess, sys, tarfile, time
H = os.path.dirname(os.path.abspath(__file__)); W = os.path.dirname(H); REG = W + "/reg"; J = "<work>"; P2 = J + "/GATE/v3v4_20261222/board_ps_hosts_sub2"; EB = J + "/40_BOARD_EVIDENCE_20261119"
RUN, OUT = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2]); sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read(); txt = lambda p: open(p, encoding="utf8", errors="replace").read()
stamp = lambda p: time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.stat(p).st_mtime))
PREREG = "PREREG_can_sp.md"; N, N1 = "100", "100"; BIT8 = "27f8cb46"; TEST = os.environ.get("CANSP_TEST") == "1"; PLAN = "plan.tsv"; KIND = "can_sp"
if TEST: PREREG, N, N1, PLAN, KIND = "PREREG_body.md", "20", "20", "plan_rehearsal.tsv", "can_sp_rehearsal"
EARLY = ["ps_can_sp_dev_20261225_1640", "ps_can_sp_dev_20261225_1644", "ps_can_sp_dev_20261225_1649", "ps_can_sp_rehearsal_20261225_1655",
         "ps_can_sp_rehearsal_20261225_1700", "ps_can_sp_rehearsal_20261225_1706", "ps_can_sp_rehearsal_20261225_1710"]
def refuse(why): print("EVIDENCE_REFUSED", why); sys.exit(2)
def run(*a): return subprocess.run(a, capture_output=True, text=True)
# 1. the run is finished, the judge gives the same text again, the registered files are the ones that ran
res = txt(RUN + "/RESULT_lines.txt"); m = re.search(r"^CAN_SP_RUN_DONE %s \S+ CAN_SP_JUDGE (\w+)$" % KIND, res, re.M) or refuse("the run did not finish (no CAN_SP_RUN_DONE can_sp line)"); verdict = m.group(1)
logs = RUN + "/03_logs/"; parts = sorted((f for f in os.listdir(logs) if re.fullmatch(r"cansp_run\d+\.txt", f)), key=lambda f: int(re.search(r"\d+", f).group(0)))
if len(parts) != 9 and not TEST: refuse("%d run parts, 9 expected" % len(parts))
again = run(sys.executable, "-B", REG + "/judge_can_sp.py", REG + "/" + PLAN, N, logs + "cansp_c1.txt", N1, logs + "cansp_c2.txt", *[logs + p for p in parts])
if again.stdout != txt(RUN + "/judge.txt") and not TEST: refuse("the judge's text differs from judge.txt")   # TEST: the judge of a rehearsal was changed at the registration
pre = txt(REG + "/" + PREREG); table = re.findall(r"^\| `([^`]+)` \| `([0-9a-f]{64})` \|$", pre, re.M)
def here(n):
    for base, cut in ((P2, "P2/"), (W, "W/")):
        if n.startswith(cut): return base + "/" + n[len(cut):]
    for c in (REG + "/" + n, W + "/" + n):
        if os.path.exists(c): return c
    return REG + "/" + n
bad = [n for n, h in table if not os.path.isfile(here(n)) or sha(rd(here(n))) != h]; ran = [n for n, h in table if os.path.isfile(RUN + "/05_scripts/" + os.path.basename(n)) and sha(rd(RUN + "/05_scripts/" + os.path.basename(n))) != h]
if not TEST and (len(table) < 13 or bad or ran): refuse("registered files: %d, changed since %s, not the ones that ran %s" % (len(table), bad, ran))
if not TEST and rd(RUN + "/05_scripts/" + PREREG) != rd(REG + "/" + PREREG) or not TEST and os.stat(REG + "/" + PREREG + ".ots").st_mtime > os.stat(logs + "load.txt").st_mtime: refuse("the registration is not the stamped one, or the stamp is later than the run")
bit = rd(P2 + "/build/zcu104_demo_strip.bit"); md5 = hashlib.md5(bit).hexdigest()
if md5[:8] != BIT8: refuse("bit md5 %s, not %s" % (md5[:8], BIT8))
NAME = "board_can_sp_%s_%s" % (md5[:8], re.search(r"_(\d{8})_\d{4}$", RUN).group(1)) + ("_TEST" if TEST else ""); EV = OUT + "/evidence/" + NAME
if os.path.exists(EV): refuse(EV + " exists")
PP = EV + ".partial"; shutil.rmtree(PP, ignore_errors=True); os.makedirs(PP); orig = []
# 2. copies
def put(src, dst): d = PP + "/" + dst; os.makedirs(os.path.dirname(d), exist_ok=True); shutil.copyfile(src, d); orig.append((dst, sha(rd(src))))
NOCOPY = ("ps_can_flood",)   # the aarch64 binary the runner copied: its hash is in tools/bm/build/, the replacement of private strings would break it
def put_tree(src, dst, skip=(".ila", ".pyc", ".bit", ".elf", ".vcd", ".o")):
    for r, ds, fs in os.walk(src):
        ds[:] = sorted(x for x in ds if x not in ("__pycache__", "obj_dir", "bak_1700"))
        for f in sorted(fs):
            if not f.endswith(skip) and f not in NOCOPY: put(os.path.join(r, f), os.path.join(dst, os.path.relpath(os.path.join(r, f), src)))
def write(dst, s): d = PP + "/" + dst; os.makedirs(os.path.dirname(d), exist_ok=True); open(d, "w", encoding="utf8").write(s)
for f in (PREREG, PREREG + ".ots"):
    if not (TEST and f.endswith(".ots")): put(REG + "/" + f, "registration/" + f)
write("registration_check.txt", "# %d of %d files of the registration's table are the same at build time, and the ones that ran are the same\n" % (len(table), len(table)) + "".join("OK  %s  %s\n" % (h, n) for n, h in table))
put_tree(RUN, "run"); write("rerun/judge.txt", again.stdout)
if os.path.isfile(REG + "/run1_stdout.txt"): put(REG + "/run1_stdout.txt", "run/runner_stdout.txt")
os.makedirs(PP + "/recount", exist_ok=True)
rc = subprocess.run([sys.executable, "-I", H + "/recount_can_sp.py", RUN, "--searches", N, "--c1-searches", N1, "--images", REG + "/images_can_sp.json", "--tsv", "recount/rows.tsv"], capture_output=True, text=True, cwd=PP)
if rc.returncode: refuse("recount: " + rc.stderr[-300:])
write("recount/recount_out.txt", rc.stdout)
for n, h in table:
    if not n.endswith((".bit", ".ltx")) and "/build/ps_can_flood" not in n: put(here(n), "tools/" + re.sub(r"^(P2|W)/", "", n))
for f in ("ps_can_flood.c", "ps_bm_io.c", "ps_bm_io.h", "fake_can_flood.c", "build_flood.sh"): put(W + "/bm/" + f, "tools/bm/" + f)
put_tree(W + "/bm/shim", "tools/bm/shim"); put_tree(W + "/fast", "tools/fast"); put_tree(P2 + "/zcu104_demo_ps/rtl", "tools/zcu104_demo_ps/rtl")
write("tools/bm/build/ps_can_flood.sha256", "%s  ps_can_flood (aarch64, static, built by tools/bm/build_flood.sh; not copied here, nor the runner's copy in run/05_scripts)\n" % sha(rd(W + "/bm/build/ps_can_flood")))
for f in ("bit_md5.txt", "built_from.txt", "strip.out", "emio_rows.txt", "contention.txt", "oe_check_e3.txt", "bank_ports.txt", "bitgen_props.txt", "utilization.rpt", "timing_summary.rpt"):
    if os.path.isfile(P2 + "/build/" + f): put(P2 + "/build/" + f, "tools/build/" + f)
for f in ("plan_rehearsal.tsv", "plan_other.tsv"):   # the settings of the rehearsals (registration section 2: 1655 to 1706, and 1710)
    if os.path.isfile(REG + "/" + f): put(REG + "/" + f, "tools/earlier/" + f)
put(H + "/recount_can_sp.py", "tools/recount_can_sp.py"); put(H + "/build_can_sp_evidence.py", "tools/build_can_sp_evidence.py"); put(H + "/summary_template.md", "tools/summary_template.md.txt")   # .txt: its links are for the folder above
if os.path.isdir(H + "/sim_out"): put_tree(H + "/sim_out", "sim/out")
if os.path.isdir(H + "/fig/out"): put_tree(H + "/fig/out", "fig")
write("bitstream.sha256", "%s  zcu104_demo_strip.bit\n%s  zcu104_demo_strip.bit (md5)\n" % (sha(bit), md5)); write("original_files.sha256", "".join("%s  ./%s\n" % (h, d) for d, h in orig))
# 3. private strings (the registration and the proofs stay as they are); the same rules as the I2C window evidence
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
notsv = lambda o: [l for l in o.split("\n") if not l.startswith("TSV ")]   # the run here wrote the table, the run on the copy does not
if notsv(run(sys.executable, "-I", H + "/recount_can_sp.py", PP + "/run", "--searches", N, "--c1-searches", N1, "--images", REG + "/images_can_sp.json").stdout) != notsv(rc.stdout): refuse("the recount on the copy differs")
# 4. the archive of the copied scripts, a list of the members beside it
arch = {}
for d in ("run/05_scripts",):
    if not os.path.isdir(PP + "/" + d): arch[d] = 0; continue
    par, base = os.path.split(PP + "/" + d); mem = sorted(os.path.relpath(os.path.join(r, f), par) for r, _, fs in os.walk(PP + "/" + d) for f in fs); arch[d] = len(mem)
    open(par + "/" + base + ".tar.xz.sha256", "w").write("".join("%s  %s\n" % (sha(rd(par + "/" + x)), x) for x in mem))
    x = subprocess.run(["tar", "--sort=name", "--mtime=@0", "--owner=0", "--group=0", "--numeric-owner", "-C", par, "-cJf", par + "/" + base + ".tar.xz", base], env=dict(os.environ, XZ_OPT="-6 -T1", LC_ALL="C"), capture_output=True, text=True)
    if x.returncode: refuse("tar: " + x.stderr)
    shutil.rmtree(PP + "/" + d)
# 5. the summary from its template (the earlier runs: names and judge lines only), the list of files, the receipt
def judge_line(e):
    for f in ("judge.txt", "RESULT_lines.txt"):
        p = EB + "/" + e + "/" + f
        if os.path.isfile(p):
            ls = [l for l in txt(p).split("\n") if l.startswith("CAN_SP_JUDGE")]
            if ls: return ls[-1].strip()
    p = EB + "/" + e + "/RESULT_lines.txt"
    last = ([l for l in txt(p).split("\n") if l.strip()] or ["(empty)"])[-1].strip() if os.path.isfile(p) else "no RESULT_lines.txt"
    return "no judge line; last line: " + re.sub(r"\S*/(ps_can_sp_\w+)", r"\1", last)[:140]
earlier = "".join("- `%s`: `%s`\n" % (e, judge_line(e)) for e in EARLY if os.path.isdir(EB + "/" + e)).rstrip()
sims = txt(H + "/sim_out/hosts.txt").strip() if os.path.isfile(H + "/sim_out/hosts.txt") else ("The test bench is among the tools (folder fast); its output is in the folder sim/out." if os.path.isdir(H + "/sim_out") else "The test bench is among the tools (folder fast); no simulation output was added.")   # no path in backticks: doclinks reads them as paths of the repository
t = txt(H + "/summary_template.md"); gates = re.findall(r"^\S+ \S+ GATE_OK .*$", txt(REG + "/run1_stdout.txt"), re.M) if os.path.isfile(REG + "/run1_stdout.txt") else []
fill = {"NAME": NAME, "MD5": md5[:8], "VERDICT": verdict, "JUDGE": "".join("- `%s`\n" % l.strip() for l in again.stdout.strip().split("\n")).rstrip(), "RECOUNT": "".join("- %s\n" % l for l in rc.stdout.strip().split("\n")).rstrip(),
        "STAMP": stamp(REG + "/" + PREREG + (".ots" if not TEST else "")), "START": stamp(logs + "load.txt"), "END": stamp(RUN + "/judge.txt"), "GATES": "".join("- Pin gate: `%s`\n" % g for g in gates).rstrip(),
        "CURRENT": "".join("- `%s`\n" % l for l in res.split("\n") if l.startswith(("CURRENT", "CLK "))).rstrip(), "SIM": sims, "EARLIER": earlier, "NSCR": str(arch["run/05_scripts"])}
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
rec = {"run": NAME, "claims": ["C7"], "proves": "The chip as a CAN receiver finds by itself, moving only its own acknowledge bit, when the hard CAN controller of the Zynq device around the FPGA reads the bus, its time quantum and its resynchronisation jump: the vendor's unmodified driver sends ordinary frames, at 72 controller settings the chip had never met (103 to 335 kbit/s), 100 searches each, against predictions from the controller's registers written down before; v4 RTL (src/ 8c316b21), an FPGA emulation, a bus inside the device.",
    "date": "2026-12-25", "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit with the processing system's controllers built from it (tools/build/built_from.txt)"}, "artifact": {"kind": "FPGA board run", "bit": md5},
    "result": {"summary": "CAN_SP_JUDGE %s; " % verdict + "; ".join(l.strip() for l in rc.stdout.strip().split("\n") if not l.startswith(("  ", "TSV ", "FILES ")))},
    "reproduce": "tools/run_can_sp.sh with the registered files (registration/PREREG_can_sp.md section 9); tools/judge_can_sp.py on run/03_logs; tools/recount_can_sp.py run",
    "outside": [], "files": {"%s/%s" % (NAME, f): sha(rd(EV + "/" + f)) for f in fl}}
os.makedirs(OUT + "/evidence/receipts", exist_ok=True); json.dump(rec, open(OUT + "/evidence/receipts/" + NAME + ".json", "w"), indent=1, ensure_ascii=False)
print("EVIDENCE_DONE", EV, "files", len(fl), "redacted", len(red), "verdict", verdict)
