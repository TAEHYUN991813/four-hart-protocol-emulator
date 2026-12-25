#!/bin/bash
# PS SPI v2 보드 시험(PS SPI0 + spips 를 호스트로 한 K3b) 실행 폴더를 저장소 증거 폴더 모양과 receipt json 으로 옮기는 도구: 판정기를 원문에 다시 돌려 바이트 대조, 등록 해시 표 대조, 판정기를 쓰지 않는 재계산, 개인 문자열 거름
# usage: bash build_ps_spi_v2_evidence.sh [<run folder ps_spi_v2_<yyyymmdd>_<hhmm>> [<output dir>]]
#   defaults: the registered run of 2026-12-25 08:09 and the folder of this script.
#   writes <output dir>/evidence/board_ps_spi_v2_<bit md5 8>_<yyyymmdd>/ and <output dir>/evidence/receipts/<same>.json
#   (built in a .partial folder, renamed at the end). Inputs are only read.
# Environment (CF style):
#   PS_DIR       the test folder [GATE/v3v4_20261222/board_ps_hosts_sub2]
#   PS_FIRST     the stopped attempt of the first registration [40_BOARD_EVIDENCE_20261119/ps_spi_20261225_0751]
#   PS_DEVMEAS   the development measurement before the stamp [40_BOARD_EVIDENCE_20261119/ps_spi_devmeas_20261225_0804]
#   PS_CORES     cores [7,8,9]
# exit 0 done; 2 refused (input missing, run not finished, a judge re-run differs, registered hash differs, output exists);
#      3 a private string remains outside registration/ (the .partial folder is kept for inspection)
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
R=<work>
RUN=${1:-$R/40_BOARD_EVIDENCE_20261119/ps_spi_v2_20261225_0809}
OUT=${2:-$HERE}
exec taskset -c ${PS_CORES:-7,8,9} nice -n 19 python3 -B - "$HERE" "$RUN" "$OUT" <<'PYEOF'
import datetime, gzip, hashlib, json, lzma, os, re, shutil, subprocess, sys, tarfile

HERE, RUN, OUT = sys.argv[1], os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3])
SELF = os.path.join(HERE, "build_ps_spi_v2_evidence.sh")
RECOUNT = os.path.join(HERE, "recount_ps_spi_v2.py")
R = "<work>"
G = R + "/GATE/v3v4_20261222"
P = os.environ.get("PS_DIR", G + "/board_ps_hosts_sub2")
K = G + "/board_k3b_v4_20261224"
WI = R + "/07_WT/v2_docs_wip_20261222/fpga/zcu104_demo"
FIRST = os.environ.get("PS_FIRST", R + "/40_BOARD_EVIDENCE_20261119/ps_spi_20261225_0751")
DEVM = os.environ.get("PS_DEVMEAS", R + "/40_BOARD_EVIDENCE_20261119/ps_spi_devmeas_20261225_0804")
STDOUT = P + "/runs/spi_v2_stdout.txt"
REG = ["PREREG_ps_spi.md", "PREREG_ps_spi_ADD1.md", "PREREG_ps_spi_v2.md"]
KFILES = ["judge_auto2.py", "sweep_judge_k3b.py", "make_prediction.py", "wiring_judge_r3.py", "prediction_k3b_v4_stage1.json"]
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

# ---- 1. inputs, finished run, judge re-runs byte for byte
for n in ["RESULT_lines.txt", "judge_main.txt", "judge_c2_g474pred.txt", "prediction_ps.json", "run_sweep/judge.txt",
          "03_logs/main.txt", "03_logs/main.raw.txt", "03_logs/wire_for_judge.txt", "03_logs/c3_for_judge.txt",
          "03_logs/spread6.raw.txt", "03_logs/spread7.raw.txt", "04_capture_data/sck_edges.csv"]:
    if not isf(os.path.join(RUN, n)):
        refuse(f"{n} missing in {RUN}")
for f in REG:
    for x in (f, f + ".ots"):
        if not isf(os.path.join(P, x)):
            refuse(f"{x} missing in {P}")
for f in KFILES:
    if not isf(os.path.join(K, f)):
        refuse(f"{f} missing in {K}")
for d in (FIRST, DEVM):
    if not isf(os.path.join(d, "RESULT_lines.txt")):
        refuse(f"{d}/RESULT_lines.txt missing")
for x in (STDOUT, RECOUNT):
    if not isf(x):
        refuse(f"{x} missing")
res = open(os.path.join(RUN, "RESULT_lines.txt"), errors="replace").read()
mm = re.findall(r"^PS_SPI_DONE \S+ AUTO2_JUDGE (\w+)$", res, re.M)
if not mm:
    refuse("RESULT_lines.txt has no PS_SPI_DONE line (the run did not finish)")
verdict = mm[-1]
TMP = os.path.join(OUT, ".ps_tmp_%d" % os.getpid())
os.makedirs(TMP)
rr = {}


def run(name, args, cwd=None):
    x = subprocess.run(PY + args, capture_output=True, text=True, cwd=cwd)
    rr[name] = x.stdout + x.stderr
    return rr[name]


same = {}
same["run_sweep/judge.txt"] = run("sweep_judge", [K + "/sweep_judge_k3b.py", RUN + "/run_sweep"]) == open(RUN + "/run_sweep/judge.txt", errors="replace").read()
mp = run("make_prediction", ["make_prediction.py", RUN + "/run_sweep", TMP + "/prediction_ps.json"], cwd=K)
same["prediction_ps.json"] = isf(TMP + "/prediction_ps.json") and open(TMP + "/prediction_ps.json", "rb").read() == open(RUN + "/prediction_ps.json", "rb").read()
same["make_prediction stdout in RESULT_lines.txt"] = all(l in res.split("\n") for l in mp.strip().split("\n"))
same["judge_main.txt"] = run("judge_main", [K + "/judge_auto2.py", RUN + "/03_logs/main.txt", RUN + "/prediction_ps.json"]) == open(RUN + "/judge_main.txt", errors="replace").read()
same["judge_c2_g474pred.txt"] = run("judge_c2", [K + "/judge_auto2.py", RUN + "/03_logs/main.txt", K + "/prediction_k3b_v4_stage1.json"]) == open(RUN + "/judge_c2_g474pred.txt", errors="replace").read()
w = run("wiring", [K + "/wiring_judge_r3.py", RUN + "/03_logs/wire_for_judge.txt"]).strip()
same["wiring line in RESULT_lines.txt"] = w in res.split("\n")
c3 = run("c3", [K + "/wiring_judge_r3.py", RUN + "/03_logs/c3_for_judge.txt"]).strip()
same["C3 line in RESULT_lines.txt"] = ("C3 %s (expected WIRING FAIL)" % c3) in res.split("\n")
shutil.rmtree(TMP)
bad = [k for k, v in same.items() if not v]
if bad:
    refuse("judge re-run differs: " + ", ".join(bad))
# the run's copies are the registered files
for f in ["run_ps_spi_v2.sh", "ps_board_v2.py", "ps_regs.py", "r_readonly.sh", "libps_spi_bm.so", "ps_spi_bm.c", "ps_bm_io.c", "ps_bm_io.h",
          "PREREG_ps_spi_v2.md", "PREREG_ps_spi_v2.md.ots"]:
    src = next((q for q in (P + "/" + f, P + "/board/" + f, P + "/bm/" + f, P + "/bm/build/" + f) if isf(q)), None)
    c = os.path.join(RUN, "05_scripts", f)
    if src is None or not isf(c) or fsha(c) != fsha(src):
        refuse(f"05_scripts/{f} of the run missing or not the file of {P}")

# ---- registration tables
docs = {f: open(os.path.join(P, f), errors="replace").read() for f in REG}
tabs, chk = {}, []
for f, t in docs.items():
    tabs[f] = re.findall(r"^([0-9a-f]{64})  (\S+)$", t, re.M)
    for h, path in tabs[f]:
        q = path if path.startswith("/") else os.path.join(P, path)
        got = fsha(q) if isf(q) else "missing"
        chk.append((f, path, h, got))
v2bad = [(p_, h, g) for f, p_, h, g in chk if f == "PREREG_ps_spi_v2.md" and g != h]
if v2bad or not tabs["PREREG_ps_spi_v2.md"]:
    refuse(f"PREREG_ps_spi_v2.md table: {len(v2bad)} files differ ({v2bad[:3]})")
quoted = []                                 # sha256 of earlier documents quoted inside later ones
for f, t in docs.items():
    for g in REG:
        if g == f:
            continue
        for h in re.findall(re.escape(g) + r"`?\([^)]{0,40}?sha256 `?([0-9a-f]{64})", t):
            quoted.append((f, g, h, fsha(os.path.join(P, g))))
if any(h != got for _, _, h, got in quoted):
    refuse(f"a registration quotes another with a different sha256: {quoted}")
jpre = re.search(r"judge_auto2\.py`\(([0-9a-f]{8})", docs["PREREG_ps_spi_v2.md"])
if not jpre or not fsha(K + "/judge_auto2.py").startswith(jpre.group(1)):
    refuse("K/judge_auto2.py is not the one named in PREREG_ps_spi_v2.md section 11")
bitp = P + "/build/zcu104_demo_strip.bit"
bitraw = open(bitp, "rb").read()
bitmd5 = hashlib.md5(bitraw).hexdigest()
if not open(P + "/build/bit_md5.txt").read().startswith(bitmd5):
    refuse("build/bit_md5.txt does not hold the md5 of the bit")

m = re.search(r"ps_spi_v2_(\d{8})_\d{4}$", RUN.rstrip("/"))
if not m:
    refuse("run folder name is not ps_spi_v2_<yyyymmdd>_<hhmm>")
NAME = f"board_ps_spi_v2_{bitmd5[:8]}_{m.group(1)}"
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
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(src, d)
    orig.append((dst, fsha(src), tag))


def put_tree(src, dst, tag):
    for root, dirs, fs in os.walk(src):
        dirs[:] = sorted(x for x in dirs if x != "__pycache__")
        for f in sorted(fs):
            if not f.endswith(SKIP):
                q = os.path.join(root, f)
                put(q, os.path.join(dst, os.path.relpath(q, src)), tag)


for f in REG:
    for x in (f, f + ".ots"):
        put(os.path.join(P, x), "registration/" + x, "registration")
with open(os.path.join(PP, "registration_check.txt"), "w") as fh:
    for f in REG:
        rows_ = [c for c in chk if c[0] == f]
        fh.write(f"# {f}: {sum(1 for c in rows_ if c[2] == c[3])} of {len(rows_)} files of its sha256 list are the same at build time"
                 + (" (the run follows this document; every file must be the same)" if f.endswith("_v2.md") else
                    " (a file changed later for the v2 run is listed as BAD; this document was not run)") + "\n")
        for _, path, h, got in rows_:
            fh.write(f"{'OK  ' if got == h else 'BAD '} {h}  {path}\n")
    for f, g, h, got in quoted:
        fh.write(f"# {f} quotes {g} with sha256 {h[:16]}...: {'the same' if h == got else 'DIFFERENT'}\n")
    fh.write(f"# PREREG_ps_spi_v2.md names judge_auto2.py {jpre.group(1)}...: the same\n")
put_tree(RUN, "run", "run")
put(STDOUT, "run/runner_stdout.txt", "runner stdout")
os.makedirs(os.path.join(PP, "rerun"))
for k, v in rr.items():
    open(os.path.join(PP, "rerun", k + ".txt"), "w").write(v)
rc = subprocess.run([sys.executable, "-I", RECOUNT, RUN, K + "/prediction_k3b_v4_stage1.json"], capture_output=True, text=True)
rco = rc.stdout + rc.stderr
os.makedirs(os.path.join(PP, "recount"))
open(os.path.join(PP, "recount/recount_out.txt"), "w").write(rco + f"# rc {rc.returncode}\n")
put(RECOUNT, "tools/recount_ps_spi_v2.py", "this folder")
put_tree(FIRST, "attempt_0751", "first registration attempt")
for f in ["r_only_stdout.txt", "full_stdout.txt"]:
    if isf(P + "/runs/" + f):
        put(P + "/runs/" + f, "attempt_0751/" + f, "runner stdout")
put_tree(DEVM, "devmeas_0804", "development measurement")
if isf(P + "/runs/devmeas_stdout.txt"):
    put(P + "/runs/devmeas_stdout.txt", "devmeas_0804/runner_stdout.txt", "runner stdout")
# tools: every test-folder file named in the three lists, the sources and build of the vendor-driver shim, the wrapper RTL, the bit gates
named = sorted({path for f, path, h, got in chk if not path.startswith("/") and got != "missing"})
extra = ["run_ps_spi.sh", "run_ps_spi_v2.sh", "run_ps_spi_devmeas.sh", "ps_common.sh", "make_prediction_one.py",
         "board/ps_board.py", "board/ps_board_v2.py", "board/ps_regs.py", "board/r_readonly.sh", "board/ps_overlay.sh", "board/ps_spi_devmeas.py"]
for f in sorted(set(named) | set(extra)):
    if isf(os.path.join(P, f)) and not f.endswith(SKIP):
        put(os.path.join(P, f), "tools/" + f, "test folder")
for f in sorted(os.listdir(P + "/bm")):
    if isf(P + "/bm/" + f) and ("spi" in f or f.startswith("ps_bm_io")):
        put(P + "/bm/" + f, "tools/bm/" + f, "test folder") if not isf(os.path.join(PP, "tools/bm", f)) else None
for f in sorted(os.listdir(P + "/bm/shim")):
    if not isf(os.path.join(PP, "tools/bm/shim", f)):
        put(P + "/bm/shim/" + f, "tools/bm/shim/" + f, "test folder")
if not isf(os.path.join(PP, "tools/bm/build/libps_spi_bm.so")):
    put(P + "/bm/build/libps_spi_bm.so", "tools/bm/build/libps_spi_bm.so", "test folder")
for f in sorted(os.listdir(P + "/zcu104_demo_ps/rtl")):
    if not isf(os.path.join(PP, "tools/zcu104_demo_ps/rtl", f)):
        put(P + "/zcu104_demo_ps/rtl/" + f, "tools/zcu104_demo_ps/rtl/" + f, "test folder")
for f in sorted(os.listdir(P + "/build")):
    if isf(P + "/build/" + f) and not f.endswith(SKIP) and not isf(os.path.join(PP, "tools/build", f)):
        put(P + "/build/" + f, "tools/build/" + f, "test folder")
put(P + "/REVIEW_ps_hosts.md", "review/REVIEW_ps_hosts.md", "test folder")
for f in KFILES:
    put(os.path.join(K, f), "tools/k3b/" + f, "K3b folder")
put(WI + "/pel_auto/images_pel_auto2.json", "tools/k3b/images_pel_auto2.json", "chip images")
put(WI + "/pel_sweep/images_pel_sweep.json", "tools/k3b/images_pel_sweep.json", "chip images")
put(SELF, "tools/build_ps_spi_v2_evidence.sh", "this tool")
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
    (re.compile(re.escape(STL)), b"<ST-LINK serial>"),
    (re.compile(rb"(xilinx_tcf/Xilinx/)[0-9A-Za-z]+"), rb"\1<JTAG cable serial>"),
    (re.compile(re.escape(ACCT)), b"linux-mini"),
]
CHECK = [re.compile(p) for p in (rb"/home" rb"/[A-Za-z0-9_]", NBK, re.escape(ACCT), rb"@(?:\d{1,3}\.){3}\d{1,3}",
                                 rb"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b",
                                 re.escape(STL), rb"xilinx_tcf/Xilinx/(?!<JTAG)[0-9A-Za-z]", rb"/mnt" rb"/ext/")]


def unpack(f, b):
    if f.endswith(".tar.xz"):                   # every member, for the private-string check
        import io
        with tarfile.open(fileobj=io.BytesIO(b)) as t:
            return b"\n".join(t.extractfile(x).read() for x in t.getmembers() if x.isfile())
    return lzma.decompress(b) if f.endswith(".xz") else gzip.decompress(b) if f.endswith(".gz") else b


def pack(f, b):
    return lzma.compress(b, preset=6) if f.endswith(".xz") else gzip.compress(b, 9, mtime=0) if f.endswith(".gz") else b


def walk():
    for root, _, fs in os.walk(PP):
        for f in sorted(fs):
            p = os.path.join(root, f); rel = os.path.relpath(p, PP)
            if rel.startswith("registration" + os.sep) or f.endswith(".ots"):
                continue
            yield p, rel, f


rows = []
for p, rel, f in walk():
    b = open(p, "rb").read()
    b2, n = unpack(f, b), 0
    for rx, new in SUBS:
        b2, k = rx.subn(new, b2); n += k
    if n:
        out_b = pack(f, b2)
        open(p, "wb").write(out_b); rows.append((rel, sha(b), n, sha(out_b)))

# ---- 3b. many small files into deterministic archives (sorted names, mtime 0, owner 0); a hash list of the members beside each
ARCH = ["run/run_sweep", "run/run_sweep6", "run/run_sweep7", "tools/sim/points_add1", "attempt_0751/05_scripts"]
arch_n = {}
for d in ARCH:
    src = os.path.join(PP, d)
    if not os.path.isdir(src):
        continue
    parent, base = os.path.split(src)
    mem = sorted(os.path.relpath(os.path.join(r_, f), parent) for r_, _, fs in os.walk(src) for f in fs)
    with open(os.path.join(parent, base + ".tar.xz.sha256"), "w") as fh:
        for x in mem:
            fh.write(f"{fsha(os.path.join(parent, x))}  {x}\n")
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
# the recount reads the evidence copy too (the stage-1 files from the archives): it must give the same output
rc2 = subprocess.run([sys.executable, "-I", RECOUNT, os.path.join(PP, "run"), K + "/prediction_k3b_v4_stage1.json"], capture_output=True, text=True)
if rc2.stdout + rc2.stderr != rco:
    refuse("the recount on the evidence copy (archives) differs from the recount on the run folder")
open(os.path.join(PP, "recount/recount_on_evidence_copy.txt"), "w").write(rc2.stdout + rc2.stderr + f"# rc {rc2.returncode}\n")

# ---- 4. summary: numbers read from the result lines, the judges' outputs and the recount


def grab(rx, text, default="(not found)", grp=1):
    mm_ = list(re.finditer(rx, text, re.M))
    return mm_[-1].group(grp) if mm_ else default


def lines(prefix, text):
    return [l for l in text.split("\n") if l.startswith(prefix)]


jm = open(RUN + "/judge_main.txt", errors="replace").read()
sj = open(RUN + "/run_sweep/judge.txt", errors="replace").read()
first_res = open(FIRST + "/RESULT_lines.txt", errors="replace").read()
ovl = open(FIRST + "/03_logs/overlay.txt", errors="replace").read() if isf(FIRST + "/03_logs/overlay.txt") else ""
dres = open(DEVM + "/RESULT_lines.txt", errors="replace").read()
dev_right = sum(int(x) for x in re.findall(r"right (\d+)/\d+", dres))
dev_n = sum(int(x) for x in re.findall(r"right \d+/(\d+)", dres))
ots = {f: mtime(os.path.join(P, f + ".ots")) for f in REG}
node = grab(r"(request failed for node \d+: -\d+)", ovl)
divf = grab(r"(set divider failed for \S+, ret = -\d+)", ovl)
L = [f"# {NAME}\n"]
L.append("The submitted RTL (v4, `src/` `8c316b21`, `RTL_REV` 0x10; an FPGA emulation on the ZCU104, bit md5 "
         f"`{bitmd5[:8]}`, not a chip) runs the K3b self search firmware against a host inside the same device: the hard SPI "
         "controller of the Zynq UltraScale+ processing system (SPI0), driven by the vendor's bare-metal driver (embeddedsw "
         "`spips_v3_8`, unmodified) from a plain user program that reads and writes back what it read. The signals stay inside the "
         "programmable logic (EMIO). Stage 1: the host sweeps fixed offsets of the chip's reply and measures its own window. Stage 2: "
         "the chip finds lo, hi and offset itself; the registered judge compares the two.\n")
L.append("## At a glance\n")
L.append(f"- **`AUTO2_JUDGE {verdict}`** (`run/judge_main.txt`, made again by this tool byte for byte: `rerun/judge_main.txt`).")
for l in lines("STAGE1 ", rco):
    L.append(f"- {l}")
L.append("- Stage 2 (the chip), from `run/03_logs/main.raw.txt` by the recount:")
for l in lines("STAGE2 ", rco):
    if "against prediction" not in l:
        L.append(f"  - {l[7:]}")
L.append(f"- `{grab(r'^(RECOUNT .*)$', rco)}`; controls: `{grab(r'^(C2 AUTO2_JUDGE .*)$', res)}`, `{grab(r'^(C3 .*)$', res)}`.")
L.append("\n## Run\n")
L.append(f"- Runner standard output written {birth(STDOUT)} to {mtime(STDOUT)} (file birth and last change); run folder made {birth(RUN)}.")
for l in lines("SCK spi0_ref", res) + lines("WIRING ", res) + lines("SCK_INTERVALS", res) + lines("CLK start", res) + lines("RTL_REV", res) + lines("G474_RESTORE", res):
    L.append(f"- `{l}`")
for l in lines("CURRENT ", rco) + lines("SCK falls", rco) + lines("CLK ", rco) + lines("WIRING ", rco) + lines("C3 ", rco) + lines("C2 ", rco):
    L.append(f"- Recount: {l}")
for l in lines("PREDICTION ", res):
    L.append(f"- Stage-1 file `run/prediction_ps.json` (by `make_prediction.py`, made again byte for byte): `{l}`")
for l in re.findall(r"^\S+ \S+ GATE_OK .*$", open(STDOUT, errors="replace").read(), re.M):
    L.append(f"- Pin gate: `{l}`")
L.append("\n## Spread (information only, 50 searches per rate)\n")
for l in lines("SPREAD ", rco):
    L.append(f"- {l}")
L.append("\n## History\n")
L.append(f"1. The first registration (`registration/PREREG_ps_spi.md`, OpenTimestamps proof of {ots['PREREG_ps_spi.md']}) used the Linux driver "
         "(spi-cadence, spidev) and a device-tree overlay. It never ran a measurement.")
L.append(f"2. The director's addendum 1 (`registration/PREREG_ps_spi_ADD1.md`, proof of {ots['PREREG_ps_spi_ADD1.md']}) corrected the simulation "
         "numbers of the first registration (a doubled clock generator in the test bench).")
L.append(f"3. The attempt under the first registration (`attempt_0751/`, last result line {mtime(FIRST + '/RESULT_lines.txt')}) stopped before the "
         f"test: the kernel refused the overlay (`{node}`, `{divf}`); the boot image's PMU firmware has no access entry for SPI0 (node 35). "
         f"Last line: `{first_res.strip().split(chr(10))[-1][:160]}`.")
L.append(f"4. A development measurement before the stamp (`devmeas_0804/`, no window, no verdict): offset 0 only, {dev_right} of {dev_n} reads right. "
         "These reads are the same kind as the wiring check of the run, so that check had been seen before the stamp; the window "
         "(stage 1) and the chip's search (stage 2) had not.")
L.append(f"5. Registration v2 (`registration/PREREG_ps_spi_v2.md`, proof of {ots['PREREG_ps_spi_v2.md']}): the vendor's bare-metal driver instead of "
         "Linux, no clock register written, the same order, judges and controls. Then this run.")
L.append("\n## What this shows and what it does not (registration v2, section 10)\n")
L.append("- Shown: against the hard SPI controller inside the same device and the vendor's driver (embeddedsw spips, unmodified), used by a "
         f"plain user program, the window the chip found was the same as the window the host measured (`AUTO2_JUDGE {verdict}`).")
L.append("- Not shown: a Linux driver, an external device, board wiring, levels or rise times, silicon. The window positions are those of this host "
         "(the EMIO path). Registered limit: in simulation this self-search firmware returned every read one bit late at 29.9 clocks per bit; "
         "the two rates here (51.2 and 102.4 clocks) are longer.")
L.append("\n## Files\n")
L.append("- `registration/`: the first registration, the director's addendum 1 and registration v2, each with its OpenTimestamps proof, byte for byte. "
         "`registration_check.txt`: their sha256 lists against the files at build time (v2: every file the same).")
L.append("- `run/`: the registered run folder (result lines, judges' outputs, stage-1 files and their raw text, main and spread raw text, logs, "
         "the ILA SCK capture as CSV; the Vivado `.ila` copy left out) and the runner's standard output. `rerun/`: the judges run again here.")
L.append("- `recount/`: `evidence/%s/tools/recount_ps_spi_v2.py` (reads only raw files, imports no judge) and its output." % NAME)
L.append("- `attempt_0751/`, `devmeas_0804/`: the stopped attempt of the first registration and the development measurement, with their runner outputs.")
L.append("- `tools/`: the files named in the three registrations, the runner, the board-side programs, the shim around the vendor driver and its build, "
         "the wrapper RTL, the bit gates (`tools/build/`), the K3b judges, prediction and chip images (`tools/k3b/`), this tool. `review/`: the review of the plan.")
L.append("- Archives (`tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner`, xz): " + ", ".join(
    f"`{d}.tar.xz` ({n} files)" for d, n in arch_n.items()) + ". Beside each, `<name>.tar.xz.sha256` lists its members; check with "
    "`tar xJf <name>.tar.xz && LC_ALL=C sha256sum -c <name>.tar.xz.sha256` in that folder. The recount reads the stage-1 files from the "
    "archives (`recount/recount_on_evidence_copy.txt`, the same output as on the run folder).")
L.append("- `bitstream.sha256`: the bit (the bit itself is not copied). `original_files.sha256`: the hash of every original copied.")
L.append("- Check the copies: `LC_ALL=C sha256sum -c files.sha256 | grep -c ': OK'`.")
if rows:
    L.append("- Paths of the work machine are written as `<work>` and `<home>`, other folders of the work disk as `<other work>`, the board's home "
             "as `<board home>`, account@address as `<account>@<address>`, private addresses as `<private address>`, the ST-LINK serial as "
             "`<ST-LINK serial>`, the JTAG cable serial as `<JTAG cable serial>`, one account name as `linux-mini`, except in `registration/`; "
             "`redactions.tsv` gives the hash of each file before the change.")
sb = ("\n".join(L) + "\n").encode("utf-8")
for rx, new in SUBS:
    sb = rx.sub(new, sb)
# doclinks reads every `tools/...` path from the repository root: write each one that exists in this folder with its full repository path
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
for p, rel, f in walk():
    b = unpack(f, open(p, "rb").read())
    for rx in CHECK:
        for mo in rx.finditer(b):
            left.append(f"{rel}: {mo.group(0)[:40]!r}")
if left:
    for l in left[:20]:
        print("PRIVATE_LEFT", l)
    refuse(f"{len(left)} private strings remain outside registration/ (kept {PP})", 3)

# ---- 6. hash list, receipt, rename
files = sorted(os.path.relpath(os.path.join(r_, f), PP) for r_, _, fs in os.walk(PP) for f in fs)
files = [x for x in files if x != "files.sha256"]
with open(os.path.join(PP, "files.sha256"), "w") as fh:
    for x in files:
        fh.write(f"{fsha(os.path.join(PP, x))}  ./{x}\n")
files.append("files.sha256")
os.rename(PP, EV)
rec = {
    "run": NAME,
    "claims": [c for c in os.environ.get("PS_CLAIMS", "").split(",") if c],
    "proves": "The submitted RTL (v4, src/ 8c316b21) as an FPGA emulation on the ZCU104 finds by itself the same window as the host measured, "
              "where the host is the hard SPI controller (SPI0) of the same device driven by the vendor's bare-metal driver (embeddedsw "
              "spips_v3_8, unmodified) from a plain user program; no Linux driver, no external device, no wiring tested.",
    "date": m.group(1)[:4] + "-" + m.group(1)[4:6] + "-" + m.group(1)[6:],
    "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the PS-host bit built from it (tools/build/built_from.txt)"},
    "artifact": {"kind": "FPGA board run", "bit": bitmd5},
    "result": {"summary": f"AUTO2_JUDGE {verdict}; " + "; ".join(lines("STAGE1 ", rco)) + "; " + grab(r"^(RECOUNT .*)$", rco) + "; "
                          + grab(r"^(C2 AUTO2_JUDGE .*)$", res) + "; " + grab(r"^(C3 .*)$", res)},
    "reproduce": "run_ps_spi_v2.sh with the registered files (sha256 in registration/PREREG_ps_spi_v2.md section 11); "
                 "judge_auto2.py run/03_logs/main.txt run/prediction_ps.json",
    "outside": [],
    "files": {f"{NAME}/{x}": fsha(os.path.join(EV, x)) for x in files},
}
os.makedirs(os.path.join(OUT, "evidence", "receipts"), exist_ok=True)
json.dump(rec, open(os.path.join(OUT, "evidence", "receipts", NAME + ".json"), "w"), indent=1, ensure_ascii=False)
print(f"PS_EVIDENCE_DONE {EV} files {len(files)} redacted {len(rows)} verdict AUTO2_JUDGE {verdict}")
PYEOF
