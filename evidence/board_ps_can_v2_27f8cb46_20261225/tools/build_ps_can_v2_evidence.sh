#!/bin/bash
# PS CAN v2 보드 시험(PS CAN0 + canps 와 칩 can_gen.pe)의 첫 실행·ADD1 실행 폴더를 저장소 증거 폴더 모양과 receipt json 으로 옮기는 도구: 판정기 재실행 대조, 등록 해시 표 대조, 판정기를 쓰지 않는 재계산, 개인 문자열 거름, 작은 파일 묶음(tar.xz)
# usage: bash build_ps_can_v2_evidence.sh [<output dir>]
#   writes <output dir>/evidence/board_ps_can_v2_<bit md5 8>_<yyyymmdd>/ and <output dir>/evidence/receipts/<same>.json
#   (built in a .partial folder, renamed at the end). Inputs are only read.
# Environment: PS_DIR (test folder), PS_FIRST, PS_ADD1, PS_DEVMEAS, PS_ATTEMPT (run folders), PS_CLAIMS, PS_CORES [7,8,9]
# exit 0 done; 2 refused (input missing, run not finished, judge re-run differs, registered hash differs, output exists);
#      3 a private string remains outside registration/ (the .partial folder is kept for inspection)
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=${1:-$HERE}
exec taskset -c ${PS_CORES:-7,8,9} nice -n 19 python3 -B - "$HERE" "$OUT" <<'PYEOF'
import datetime, gzip, hashlib, io, json, lzma, os, re, shutil, subprocess, sys, tarfile

HERE, OUT = sys.argv[1], os.path.abspath(sys.argv[2])
SELF = os.path.join(HERE, "build_ps_can_v2_evidence.sh")
RECOUNT = os.path.join(HERE, "recount_ps_can_v2.py")
R = "<work>"
G = R + "/GATE/v3v4_20261222"
E = R + "/40_BOARD_EVIDENCE_20261119"
P = os.environ.get("PS_DIR", G + "/board_ps_hosts_sub2")
FIRST = os.environ.get("PS_FIRST", E + "/ps_can_v2_20261225_0822")
ADD1 = os.environ.get("PS_ADD1", E + "/ps_can_v2_add1_20261225_0900")
DEVM = os.environ.get("PS_DEVMEAS", E + "/ps_can_devmeas_20261225_0815")
ATT = os.environ.get("PS_ATTEMPT", E + "/ps_can_20261225_0745")
RUNS = [("run_first", FIRST, "can_v2_stdout.txt"), ("run_add1", ADD1, "can_v2_add1_stdout.txt"),
        ("devmeas_0815", DEVM, "can_devmeas_stdout.txt"), ("attempt_0745", ATT, "can_stdout.txt")]
REG = ["PREREG_ps_can.md", "PREREG_ps_can_v2.md", "PREREG_ps_can_v2_ADD1.md"]
SIMS = ["sim/run_071825.log", "sim/run_081038c19_can125.log", "sim/run_084851c19_add1.log", "sim/test_ps_can_gen.py",
        "sim/test_ps_can_add1.py", "sim/run_sim_tip_core.sh", "sim/sim_summary_071825.txt", "sim/sim_summary_081038c19.txt",
        "sim/sim_summary_084851c19.txt"]
sha = lambda b: hashlib.sha256(b).hexdigest()
fsha = lambda p: sha(open(p, "rb").read())
PY = [sys.executable, "-B"]
isf = os.path.isfile


def refuse(why, rc=2):
    print("PS_EVIDENCE_REFUSED", why)
    sys.exit(rc)


def birth(p):
    t = subprocess.run(["stat", "-c", "%W", p], capture_output=True, text=True).stdout.strip()
    return datetime.datetime.fromtimestamp(int(t)).strftime("%Y-%m-%d %H:%M:%S") if t.isdigit() and t != "0" else "?"


mtime = lambda p: datetime.datetime.fromtimestamp(os.path.getmtime(p)).strftime("%Y-%m-%d %H:%M:%S")

# ---- 1. inputs, finished runs, judge re-run
for d, n in [(FIRST, "RESULT_lines.txt"), (FIRST, "03_logs/can_125.txt"), (FIRST, "03_logs/can_250_bm.txt"), (ADD1, "RESULT_lines.txt"),
             (ADD1, "judge.txt"), (ADD1, "03_logs/c1.txt"), (ADD1, "03_logs/c2_bm.txt"), (DEVM, "RESULT_lines.txt"), (ATT, "RESULT_lines.txt")]:
    if not isf(os.path.join(d, n)):
        refuse(f"{n} missing in {d}")
for f in REG:
    for x in (f, f + ".ots"):
        if not isf(os.path.join(P, x)):
            refuse(f"{x} missing in {P}")
for _, _, so in RUNS:
    if not isf(P + "/runs/" + so):
        refuse(f"runner stdout {so} missing")
for x in [RECOUNT] + [P + "/" + s for s in SIMS]:
    if not isf(x):
        refuse(f"{x} missing")
resF = open(FIRST + "/RESULT_lines.txt", errors="replace").read()
resA = open(ADD1 + "/RESULT_lines.txt", errors="replace").read()
mA = re.findall(r"^PS_CAN_V2_ADD1_DONE \S+ CAN_ADD1_JUDGE (\w+)$", resA, re.M)
if not mA:
    refuse("ADD1 RESULT_lines.txt has no PS_CAN_V2_ADD1_DONE line")
verdict_add1 = mA[-1]
rr = {}
x = subprocess.run(PY + [P + "/judge_can_v2_add1.py", ADD1 + "/03_logs"], capture_output=True, text=True)
rr["judge_can_v2_add1"] = x.stdout + x.stderr
if x.stdout != open(ADD1 + "/judge.txt", errors="replace").read():
    refuse("judge_can_v2_add1.py re-run differs from the ADD1 judge.txt")
x = subprocess.run(PY + [P + "/judge_can_v2.py", FIRST + "/03_logs", "20"], capture_output=True, text=True)
rr["judge_can_v2_on_first_run_information"] = x.stdout + x.stderr + f"# rc {x.returncode} (the first run had no judge output: it stopped before C2; information only)\n"
for d, scripts in ((FIRST, ["run_ps_can_v2.sh", "judge_can_v2.py", "PREREG_ps_can_v2.md", "PREREG_ps_can_v2.md.ots"]),
                   (ADD1, ["run_ps_can_v2_add1.sh", "judge_can_v2_add1.py", "PREREG_ps_can_v2_ADD1.md", "PREREG_ps_can_v2_ADD1.md.ots"])):
    for f in scripts:
        c = os.path.join(d, "05_scripts", f)
        if not isf(c) or fsha(c) != fsha(os.path.join(P, f)):
            refuse(f"{d}/05_scripts/{f} missing or not the file of {P}")
# registration tables and quoted hashes
docs = {f: open(os.path.join(P, f), errors="replace").read() for f in REG}
chk = []
for f, t in docs.items():
    for h, path in re.findall(r"^([0-9a-f]{64})  (\S+)$", t, re.M):
        q = path if path.startswith("/") else os.path.join(P, path)
        chk.append((f, path, h, fsha(q) if isf(q) else "missing"))
for f in REG[1:]:
    bad = [(p_, h, g) for g_, p_, h, g in chk if g_ == f and g != h]
    if bad or not any(c[0] == f for c in chk):
        refuse(f"{f} table: {len(bad)} files differ {bad[:3]}")
quoted = []
for f, t in docs.items():
    for g in REG:
        if g != f:
            for h in re.findall(re.escape(g) + r"`?\([^)]{0,40}?sha256 `?([0-9a-f]{64})", t):
                quoted.append((f, g, h, fsha(os.path.join(P, g))))
if any(h != got for _, _, h, got in quoted):
    refuse(f"a registration quotes another with a different sha256: {quoted}")
bitraw = open(P + "/build/zcu104_demo_strip.bit", "rb").read()
bitmd5 = hashlib.md5(bitraw).hexdigest()
if not open(P + "/build/bit_md5.txt").read().startswith(bitmd5):
    refuse("build/bit_md5.txt does not hold the md5 of the bit")
day = re.search(r"_(\d{8})_\d{4}$", FIRST).group(1)
NAME = f"board_ps_can_v2_{bitmd5[:8]}_{day}"
EV = os.path.join(OUT, "evidence", NAME)
if os.path.exists(EV):
    refuse(f"{EV} exists")
PP = EV + ".partial"
shutil.rmtree(PP, ignore_errors=True)
os.makedirs(PP)

# ---- 2. copies
orig = []
SKIP = (".ila", ".pyc", ".bit", ".xsa", ".elf")


def put(src, dst, tag):
    d = os.path.join(PP, dst)
    if isf(d):
        return
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(src, d)
    orig.append((dst, fsha(src), tag))


def put_tree(src, dst, tag):
    for root, dirs, fs in os.walk(src):
        dirs[:] = sorted(x_ for x_ in dirs if x_ != "__pycache__")
        for f in sorted(fs):
            if not f.endswith(SKIP):
                q = os.path.join(root, f)
                put(q, os.path.join(dst, os.path.relpath(q, src)), tag)


for f in REG:
    for x_ in (f, f + ".ots"):
        put(os.path.join(P, x_), "registration/" + x_, "registration")
with open(os.path.join(PP, "registration_check.txt"), "w") as fh:
    for f in REG:
        rows_ = [c for c in chk if c[0] == f]
        fh.write(f"# {f}: {sum(1 for c in rows_ if c[2] == c[3])} of {len(rows_)} files of its sha256 list are the same at build time"
                 + (" (followed by a run: every file must be the same)" if f != REG[0] else " (not run: a file changed later is listed as BAD)") + "\n")
        for _, path, h, got in rows_:
            fh.write(f"{'OK  ' if got == h else 'BAD '} {h}  {path}\n")
    for f, g, h, got in quoted:
        fh.write(f"# {f} quotes {g} with sha256 {h[:16]}...: {'the same' if h == got else 'DIFFERENT'}\n")
for fold, src, so in RUNS:
    put_tree(src, fold, fold)
    put(P + "/runs/" + so, fold + "/runner_stdout.txt", "runner stdout")
os.makedirs(os.path.join(PP, "rerun"))
for k, v in rr.items():
    open(os.path.join(PP, "rerun", k + ".txt"), "w").write(v)
rc = subprocess.run([sys.executable, "-I", RECOUNT, FIRST, ADD1], capture_output=True, text=True)
rco = rc.stdout + rc.stderr
if rc.returncode:
    refuse("recount failed: " + rco[-300:])
os.makedirs(os.path.join(PP, "recount"))
open(os.path.join(PP, "recount/recount_out.txt"), "w").write(rco + f"# rc {rc.returncode}\n")
put(RECOUNT, "tools/recount_ps_can_v2.py", "this folder")
named = sorted({path for f, path, h, got in chk if not path.startswith("/") and got != "missing"})
extra = ["run_ps_can.sh", "run_ps_can_v2.sh", "run_ps_can_v2_add1.sh", "run_ps_can_devmeas.sh", "ps_common.sh",
         "judge_can.py", "judge_can_v2.py", "judge_can_v2_add1.py", "board/ps_can_board.py", "board/ps_can_board_v2.py",
         "board/ps_can_board_v2_add1.py", "board/ps_can_devmeas.py", "board/ps_regs_i2c_can.py", "board/images_i2c_can.json",
         "board/make_images_i2c_can.py", "board/ps_overlay_i2c_can.sh", "bm/ps_can_bm.c", "bm/ps_bm_io.c", "bm/ps_bm_io.h",
         "bm/build_can.sh", "bm/fake_can.c", "bm/build/ps_can_bm", "bm/build/build_can.out"] + SIMS
for f in sorted(set(named) | set(extra)):
    if isf(os.path.join(P, f)) and not f.endswith(SKIP):
        put(os.path.join(P, f), "tools/" + f, "test folder")
for f in sorted(os.listdir(P + "/bm/shim")):
    put(P + "/bm/shim/" + f, "tools/bm/shim/" + f, "test folder")
for f in sorted(os.listdir(P + "/zcu104_demo_ps/rtl")):
    put(P + "/zcu104_demo_ps/rtl/" + f, "tools/zcu104_demo_ps/rtl/" + f, "test folder")
for f in ["bit_md5.txt", "built_from.txt", "strip.out", "emio_rows.txt", "contention.txt", "oe_check_e3.txt", "bank_ports.txt",
          "bitgen_props.txt", "zcu104_demo.ltx", "utilization.rpt", "timing_summary.rpt"]:
    put(P + "/build/" + f, "tools/build/" + f, "test folder")
put(SELF, "tools/build_ps_can_v2_evidence.sh", "this tool")
with open(os.path.join(PP, "bitstream.sha256"), "w") as fh:
    fh.write(f"{sha(bitraw)}  zcu104_demo_strip.bit\n{bitmd5}  zcu104_demo_strip.bit (md5)\n")
with open(os.path.join(PP, "original_files.sha256"), "w") as fh:
    for dst, h, tag in orig:
        fh.write(f"{h}  ./{dst}\n")

# ---- 3. filters (not registration/, not .ots)
ACCT = b"auto" + b"nics"
NBK = b"Think" + b"Pad"
STL = b"003A0050" + b"3233511739363634"
SUBS = [
    (re.compile(rb"[A-Za-z0-9_.]+-" + NBK + rb"-P14s-Gen-6-AMD"), b"linux-notebook"),
    (re.compile(re.escape(R.encode())), b"<work>"),
    (re.compile(rb"/mnt" rb"/ext/60_CONTEST_WORK/[A-Za-z0-9_.-]+"), b"<other work>"),
    (re.compile(rb"/home" rb"/xilinx\b"), b"<board home>"),
    (re.compile(rb"/home" rb"/[A-Za-z0-9_.-]+"), b"<home>"),
    (re.compile(rb"\b[A-Za-z0-9_.+-]+@(?:\d{1,3}\.){3}\d{1,3}\b"), b"<account>@<address>"),
    (re.compile(rb"\b[A-Za-z0-9_.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"), b"<account>@<address>"),
    (re.compile(rb"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b"), b"<private address>"),
    (re.compile(rb"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b"), b"<private address>"),
    (re.compile(re.escape(STL)), b"<ST-LINK serial>"),
    (re.compile(rb"(xilinx_tcf/Xilinx/)[0-9A-Za-z]+"), rb"\1<JTAG cable serial>"),
    (re.compile(re.escape(ACCT)), b"linux-mini"),
]
CHECK = [re.compile(p_) for p_ in (rb"/home" rb"/[A-Za-z0-9_]", NBK, re.escape(ACCT), rb"@(?:\d{1,3}\.){3}\d{1,3}",
                                   rb"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b",
                                   rb"\b100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}\b",
                                   re.escape(STL), rb"xilinx_tcf/Xilinx/(?!<JTAG)[0-9A-Za-z]", rb"/mnt" rb"/ext/")]


def unpack(f, b):
    if f.endswith(".tar.xz"):
        with tarfile.open(fileobj=io.BytesIO(b)) as t:
            return b"\n".join(t.extractfile(m_).read() for m_ in t.getmembers() if m_.isfile())
    return lzma.decompress(b) if f.endswith(".xz") else gzip.decompress(b) if f.endswith(".gz") else b


def walk():
    for root, _, fs in os.walk(PP):
        for f in sorted(fs):
            p_ = os.path.join(root, f); rel = os.path.relpath(p_, PP)
            if rel.startswith("registration" + os.sep) or f.endswith(".ots"):
                continue
            yield p_, rel, f


rows = []
for p_, rel, f in walk():
    b = open(p_, "rb").read()
    b2, n = b, 0
    for rx, new in SUBS:
        b2, k = rx.subn(new, b2); n += k
    if n:
        open(p_, "wb").write(b2); rows.append((rel, sha(b), n, sha(b2)))

# ---- 3b. the copied scripts of each run folder into deterministic archives, a hash list of the members beside each
ARCH = ["run_first/05_scripts", "run_add1/05_scripts", "devmeas_0815/05_scripts", "attempt_0745/05_scripts"]
arch_n = {}
for d in ARCH:
    src = os.path.join(PP, d)
    if not os.path.isdir(src):
        continue
    parent, base = os.path.split(src)
    mem = sorted(os.path.relpath(os.path.join(r_, f), parent) for r_, _, fs in os.walk(src) for f in fs)
    with open(os.path.join(parent, base + ".tar.xz.sha256"), "w") as fh:
        for x_ in mem:
            fh.write(f"{fsha(os.path.join(parent, x_))}  {x_}\n")
    env = dict(os.environ, XZ_OPT="-6 -T1", LC_ALL="C")
    x = subprocess.run(["tar", "--sort=name", "--mtime=@0", "--owner=0", "--group=0", "--numeric-owner", "-C", parent,
                        "-cJf", os.path.join(parent, base + ".tar.xz"), base], env=env, capture_output=True, text=True)
    if x.returncode:
        refuse(f"tar of {d}: {x.stderr.strip()}")
    with tarfile.open(os.path.join(parent, base + ".tar.xz")) as t:
        if sorted(m_.name for m_ in t.getmembers() if m_.isfile()) != mem:
            refuse(f"the archive of {d} does not hold its files")
    shutil.rmtree(src)
    arch_n[d] = len(mem)
# the recount on the evidence copy gives the same output
rc2 = subprocess.run([sys.executable, "-I", RECOUNT, os.path.join(PP, "run_first"), os.path.join(PP, "run_add1")], capture_output=True, text=True)
if rc2.stdout + rc2.stderr != rco:
    refuse("the recount on the evidence copy differs from the recount on the run folders")

# ---- 4. summary


def grab(rx, text, default="(not found)", grp=1):
    mm_ = list(re.finditer(rx, text, re.M))
    return mm_[-1].group(grp) if mm_ else default


def lines(prefix, text):
    return [l for l in text.split("\n") if l.startswith(prefix)]


ots = {f: mtime(os.path.join(P, f + ".ots")) for f in REG}
soF = open(P + "/runs/can_v2_stdout.txt", errors="replace").read()
soA = open(P + "/runs/can_v2_add1_stdout.txt", errors="replace").read()
attres = open(ATT + "/RESULT_lines.txt", errors="replace").read()
ovl = "".join(open(os.path.join(ATT, "03_logs", f), errors="replace").read() for f in os.listdir(ATT + "/03_logs") if f.startswith("overlay"))
node = grab(r"(request failed for node \d+: -\d+)", ovl)
L = [f"# {NAME}\n"]
L.append("The submitted RTL (v4, `src/` `8c316b21`, `RTL_REV` 0x10; an FPGA emulation on the ZCU104, bit md5 "
         f"`{bitmd5[:8]}`, not a chip) runs `firmware/can_gen.pe` unchanged as one CAN node. The other node is the CAN controller of the "
         "Zynq UltraScale+ processing system inside the same device (CAN0), driven by the vendor's bare-metal driver (embeddedsw "
         "`canps`, unmodified, built into the user program `ps_can_bm`). The bus is two wires inside the programmable logic (EMIO).\n")
L.append("## 1. Main measurement (first run): 40 of 40 frames at each rate\n")
L.append(f"Registered in `registration/PREREG_ps_can_v2.md` (OpenTimestamps proof of {ots['PREREG_ps_can_v2.md']}); run folder `run_first/`, "
         f"runner output written {birth(P + '/runs/can_v2_stdout.txt')} to {mtime(P + '/runs/can_v2_stdout.txt')}. "
         "20 frames each way per rate, standard and extended identifiers:\n")
for l in lines("125: ", resF) + lines("250: ", resF):
    L.append(f"- `{l}`")
L.append("\nRecount from the raw files (`evidence/%s/tools/recount_ps_can_v2.py`; the chip's records and the PS driver's own log, no judge):\n" % NAME)
for l in lines("MAIN ", rco):
    L.append(f"- {l}")
L.append("\n## 2. The first run's controls were empty because of a time limit\n")
L.append("Control C1 (chip at 125 kbit/s, PS at 250 kbit/s) never finished, and control C2 did not start. From the raw files: "
         f"`{grab(r'^FIRST RUN C1: (.*)$', rco)}`. The runner stopped with `{grab(r'^(PS_STOP .*)$', resF)}`, so the registered judge gave no verdict "
         "(`rerun/judge_can_v2_on_first_run_information.txt` runs it on this folder for information only).")
L.append("\nThe cause, found in the code (`registration/PREREG_ps_can_v2_ADD1.md` section 2): the chip re-sends a frame that gets no ACK until it is "
         "acknowledged, and sends a record of every attempt to the host; the host's write of the next request then waited without end. The board-side "
         "time limit (1,800 s) was longer than the PC side (900 s), so the board command kept the board lock after the PC gave up, and the next step "
         "timed out waiting for it.\n")
L.append("## 3. Addendum: only the two controls again, both differ\n")
L.append(f"`registration/PREREG_ps_can_v2_ADD1.md` (proof of {ots['PREREG_ps_can_v2_ADD1.md']}) re-ran only C1 (one frame, time limits of 5 s) and C2, "
         f"with the board-side limit shorter than the PC side; run folder `run_add1/`, runner output written {birth(P + '/runs/can_v2_add1_stdout.txt')} "
         f"to {mtime(P + '/runs/can_v2_add1_stdout.txt')}. **`CAN_ADD1_JUDGE {verdict_add1}`** (`run_add1/judge.txt`, made again by this tool byte for byte: "
         "`rerun/judge_can_v2_add1.txt`).\n")
for l in lines("C1: CAN_C1", resA) + lines("C1: CAN_SUMMARY", resA) + lines("C2: ", resA) + lines("after_c", resA):
    L.append(f"- `{l}`")
L.append("\nRecount:\n")
for l in lines("ADD1 ", rco) + lines("CURRENT ", rco) + lines("CLK ", rco):
    L.append(f"- {l}")
L.append("\nThe chip's record status 0x22 (its frame lost arbitration, then a stuff error) is the status the simulation of the same shape gave "
         "(`evidence/%s/tools/sim/run_084851c19_add1.log`).\n" % NAME)
for so, tag in ((soF, "first run"), (soA, "ADD1")):
    for l in re.findall(r"^\S+ \S+ GATE_OK .*$", so, re.M):
        L.append(f"- Pin gate ({tag}): `{l}`")
L.append("\n## 4. Before these runs\n")
L.append(f"- The first registration (`registration/PREREG_ps_can.md`, proof of {ots['PREREG_ps_can.md']}) used the Linux driver and a device-tree overlay. "
         f"Its attempt (`attempt_0745/`) stopped before the test: the kernel refused the overlay (`{node}`); the boot image's PMU firmware has no access entry for CAN0.")
dv = open(DEVM + "/RESULT_lines.txt", errors="replace").read()
dvl = re.findall(r"^CANDEV (\d+) kbit/s loopback: .*?sent ok (\d+)/(\d+); received right (\d+)/(\d+)", dv, re.M)
L.append("- A development measurement before the v2 stamp (`devmeas_0815/`, no chip, no verdict): the PS CAN controller alone in its internal loopback, "
         + "; ".join(f"{k} kbit/s sent {a_}/{b_}, received right {c_}/{d_}" for k, a_, b_, c_, d_ in dvl) + ".")
L.append("\n## What this shows and what it does not (registration v2, section 6)\n")
L.append("- Shown: the CAN controller of the processing system inside the same device and the vendor's driver (embeddedsw canps, unmodified) exchanged standard "
         "and extended frames both ways with the unchanged `can_gen.pe` at 125 and 250 kbit/s, with error counters 0 (two nodes, a bus inside the FPGA); "
         "the two controls (wrong bit rate, no partner to acknowledge) differ as they must.")
L.append("- Not shown: a transceiver, an external wire or bus, propagation delay and the synchronisation margin of a real bus, an external device, a Linux "
         "driver, silicon.")
L.append("\n## Files\n")
L.append("- `registration/`: the first registration, registration v2 and its addendum 1, each with its OpenTimestamps proof, byte for byte; "
         "`registration_check.txt`: their sha256 lists against the files at build time.")
L.append("- `run_first/`, `run_add1/`, `devmeas_0815/`, `attempt_0745/`: the run folders (result lines, logs of the chip side and of the PS driver) "
         "and each runner's standard output. `rerun/`: the judges run again here. `recount/`: the recount's output.")
L.append("- Archives (`tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner`, xz): " + ", ".join(f"`{d}.tar.xz` ({n} files)" for d, n in arch_n.items())
         + " (the scripts each runner copied); beside each, `<name>.tar.xz.sha256` lists its members.")
L.append("- `tools/`: the files named in the three registrations, the runners, judges, board-side programs, the PS program and the shim around the vendor "
         "driver, the wrapper RTL, the bit gates, the simulations (`evidence/%s/tools/sim/`), this tool. `bitstream.sha256`: the bit (not copied). "
         "`original_files.sha256`: the hash of every original copied." % NAME)
L.append("- Check the copies: `LC_ALL=C sha256sum -c files.sha256 | grep -c ': OK'`.")
if rows:
    L.append("- Paths of the work machine are written as `<work>` and `<home>`, other folders of the work disk as `<other work>`, the board's home as "
             "`<board home>`, account@address as `<account>@<address>`, private addresses as `<private address>`, the JTAG cable serial as "
             "`<JTAG cable serial>`, one account name as `linux-mini`, except in `registration/`; `redactions.tsv` gives the hash of each file before the change.")
sb = ("\n".join(L) + "\n").encode("utf-8")
for rx, new in SUBS:
    sb = rx.sub(new, sb)


def _lnk(mo):
    q = mo.group(1).decode()
    return ("`evidence/%s/%s`" % (NAME, q)).encode() if os.path.exists(os.path.join(PP, q.rstrip("/"))) else mo.group(0)


sb = re.sub(rb"(?<!\[)`(tools/[^`\s]+)`(?!\])", _lnk, sb)
open(os.path.join(PP, "summary.md"), "wb").write(sb)
if rows:
    with open(os.path.join(PP, "redactions.tsv"), "w") as fh:
        fh.write("file\tsha256_before\treplacements\tsha256_after\n")
        for r_ in rows:
            fh.write("%s\t%s\t%d\t%s\n" % r_)

# ---- 5. nothing private left outside registration/
left = []
for p_, rel, f in walk():
    b = unpack(f, open(p_, "rb").read())
    for rx in CHECK:
        for mo in rx.finditer(b):
            left.append(f"{rel}: {mo.group(0)[:40]!r}")
if left:
    for l in left[:20]:
        print("PRIVATE_LEFT", l)
    refuse(f"{len(left)} private strings remain outside registration/ (kept {PP})", 3)

# ---- 6. hash list, receipt, rename
files = sorted(os.path.relpath(os.path.join(r_, f), PP) for r_, _, fs in os.walk(PP) for f in fs)
files = [x_ for x_ in files if x_ != "files.sha256"]
with open(os.path.join(PP, "files.sha256"), "w") as fh:
    for x_ in files:
        fh.write(f"{fsha(os.path.join(PP, x_))}  ./{x_}\n")
files.append("files.sha256")
os.rename(PP, EV)
rec = {
    "run": NAME,
    "claims": [c for c in os.environ.get("PS_CLAIMS", "").split(",") if c],
    "proves": "The submitted RTL (v4, src/ 8c316b21) as an FPGA emulation on the ZCU104 runs can_gen.pe unchanged as a CAN node against the CAN "
              "controller of the processing system in the same device, driven by the vendor's bare-metal driver (embeddedsw canps, unmodified): "
              "40 of 40 frames both ways at 125 and 250 kbit/s with error counters 0, and the two controls (wrong rate, no ACK) differ; a bus inside "
              "the FPGA, no transceiver, external wire or Linux driver.",
    "date": day[:4] + "-" + day[4:6] + "-" + day[6:],
    "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the PS-host bit built from it (tools/build/built_from.txt)"},
    "artifact": {"kind": "FPGA board run", "bit": bitmd5},
    "result": {"summary": "; ".join(lines("125: CAN_SUMMARY", resF) + lines("250: CAN_SUMMARY", resF))
                          + f"; first run controls empty (time limit); ADD1: CAN_ADD1_JUDGE {verdict_add1}; "
                          + grab(r"^(C1: CAN_C1_VERDICT .*)$", resA) + "; " + grab(r"^(C2: .*)$", resA)},
    "reproduce": "run_ps_can_v2.sh (registration/PREREG_ps_can_v2.md section 7) and run_ps_can_v2_add1.sh (PREREG_ps_can_v2_ADD1.md section 6) "
                 "with the registered files; judge_can_v2_add1.py run_add1/03_logs",
    "outside": [],
    "files": {f"{NAME}/{x_}": fsha(os.path.join(EV, x_)) for x_ in files},
}
os.makedirs(os.path.join(OUT, "evidence", "receipts"), exist_ok=True)
json.dump(rec, open(os.path.join(OUT, "evidence", "receipts", NAME + ".json"), "w"), indent=1, ensure_ascii=False)
print(f"PS_EVIDENCE_DONE {EV} files {len(files)} redacted {len(rows)} verdict CAN_ADD1_JUDGE {verdict_add1}")
PYEOF
