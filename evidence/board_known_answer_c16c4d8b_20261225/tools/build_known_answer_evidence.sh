#!/bin/bash
# 정답을 아는 시험(known answer) 보드 실행 폴더를 저장소 증거 폴더 모양(board_clkfollow 와 같은 틀)과 receipt json 으로 옮기는 도구: 숫자는 판정기 출력과 원문에서 읽고, registration/ 밖의 사본에서 개인 문자열을 걸러 redactions.tsv 에 남김
# usage: bash build_known_answer_evidence.sh [<run folder known_answer_<md5 8>_<yyyymmdd>_<hhmm>> [<output dir>]]
#   defaults: the registered run of 2026-12-25 00:25 and the folder of this script.
#   writes <output dir>/evidence/board_known_answer_<md5 8>_<yyyymmdd>/ and <output dir>/evidence/receipts/<same>.json
#   (built in a .partial folder, renamed at the end). Inputs are only read.
# Environment (CF style):
#   KA_DIR       the director's folder (registration, judge, tools) [GATE/v3v4_20261222/board_known_answer_20261225]
#   KA_DEV       dev run folders, space separated [known_answer_dev_c16c4d8b_20261225_{0003,0009,0014}]
#   KA_SUB2      folder of the independent recount by another agent [GATE/v3v4_20261222/known_answer_recount_sub2];
#                taken when recount_sub2.py and REPORT_recount_sub2.md are both there, otherwise a slot note is written
#   KA_SUB2_REQUIRED=1  refuse (2) when the sub2 recount is not there
#   KA_CLAIMS    comma list for "claims" of the receipt (e.g. 4)
#   KA_CORES     cores [7,8,9]
# exit 0 done; 2 refused (input missing, judge re-run differs, registered hash differs, output exists);
#      3 a private string remains outside registration/ (the .partial folder is kept for inspection)
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
R=<work>
RUN=${1:-$R/40_BOARD_EVIDENCE_20261119/known_answer_c16c4d8b_20261225_0025}
OUT=${2:-$HERE}
exec taskset -c ${KA_CORES:-7,8,9} nice -n 19 python3 -B - "$HERE/$(basename "$0")" "$RUN" "$OUT" <<'PYEOF'
import datetime, gzip, hashlib, json, lzma, os, re, shutil, subprocess, sys

SELF, RUN, OUT = sys.argv[1], os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3])
R = "<work>"
G = R + "/GATE/v3v4_20261222"
KA = os.environ.get("KA_DIR", G + "/board_known_answer_20261225")
EVR = R + "/40_BOARD_EVIDENCE_20261119"
DEV = os.environ.get("KA_DEV", " ".join(f"{EVR}/known_answer_dev_c16c4d8b_20261225_{h}" for h in ("0003", "0009", "0014"))).split()
SUB2 = os.environ.get("KA_SUB2", G + "/known_answer_recount_sub2")
BITDIR = R + "/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03"
REGBASE = {"pel_auto/": R + "/07_WT/v4_pelper_20261222/fpga/zcu104_demo", "board_k3b_v4_20261224/": G,
           "zcu104_demo_v4k3b_8c316b21_y03/": R + "/02_FPGA_BUILD"}
# runner standard output of each run, in the director's folder (runs/)
STDOUTS = {"0025": "runs/run1_stdout.txt", "0003": "runs/dev1_stdout.txt", "0009": "runs/dev2_stdout.txt", "0014": "runs/dev3_stdout.txt"}
sha = lambda b: hashlib.sha256(b).hexdigest()
fsha = lambda p: sha(open(p, "rb").read())
PY = [sys.executable, "-B"]


def refuse(why, rc=2):
    print("KA_EVIDENCE_REFUSED", why)
    sys.exit(rc)


def isf(p):
    return os.path.isfile(p)


# ---- 1. inputs must be there, the judge re-run must give the recorded output byte for byte
for n in ["RESULT_lines.txt", "run_main/judge.txt", "run_main/trials.tsv", "run_main/vcp.txt.gz", "run_main/loop.out"]:
    if not isf(os.path.join(RUN, n)):
        refuse(f"{n} missing in {RUN}")
for n in ["PREREG_known_answer.md", "PREREG_known_answer.md.ots", "judge_ka.py", "ka_common.py", "recount.py",
          "selftest/result_20261225.txt", "sim/out/summary_37.txt", "fig/out/fig_known_answer_en.png",
          "fig/out/fig_known_answer_how_en.png"]:
    if not isf(os.path.join(KA, n)):
        refuse(f"{n} missing in {KA}")
for d in DEV:
    for n in ["RESULT_lines.txt", "run_main/judge.txt", "run_main/vcp.txt.gz", "05_scripts/judge_ka.py"]:
        if not isf(os.path.join(d, n)):
            refuse(f"dev run {d}: {n} missing")
m = re.search(r"known_answer_([0-9a-f]{8})_(\d{8})_(\d{4})$", RUN.rstrip("/"))
if not m:
    refuse("run folder name is not known_answer_<md5 8>_<yyyymmdd>_<hhmm>")
NAME = f"board_known_answer_{m.group(1)}_{m.group(2)}"
res = open(os.path.join(RUN, "RESULT_lines.txt"), errors="replace").read()
jtxt = open(os.path.join(RUN, "run_main/judge.txt"), errors="replace").read()
VCP = os.path.join(RUN, "run_main/vcp.txt.gz")
if not re.search(r"^KA_BOARD_DONE ", res, re.M):
    refuse("RESULT_lines.txt has no KA_BOARD_DONE line (the run did not finish)")
mv = re.findall(r"^KA_JUDGE (\w+) ?(.*)$", jtxt, re.M)
if not mv:
    refuse("judge.txt has no KA_JUDGE line")
verdict, vrest = mv[-1]
TMP = os.path.join(OUT, ".ka_tmp_%d" % os.getpid())
os.makedirs(TMP)
# the runner's command: judge_ka.py --tsv trials.tsv vcp.txt.gz > judge.txt 2>&1
rr = subprocess.run(PY + [os.path.join(KA, "judge_ka.py"), "--tsv", os.path.join(TMP, "trials.tsv"), VCP], capture_output=True, text=True)
rerun = rr.stdout + rr.stderr
tsv_same = open(os.path.join(TMP, "trials.tsv"), "rb").read() == open(os.path.join(RUN, "run_main/trials.tsv"), "rb").read()
shutil.rmtree(TMP)
if rerun != jtxt:
    refuse("judge_ka.py re-run on run_main/vcp.txt.gz differs from run_main/judge.txt")
if not tsv_same:
    refuse("judge_ka.py re-run gives another trials.tsv than run_main/trials.tsv")
# the run's copies of the judge and registration are the director's files
for f in ["judge_ka.py", "ka_common.py", "ka_loop.py", "run_ka.sh", "PREREG_known_answer.md", "PREREG_known_answer.md.ots"]:
    c = os.path.join(RUN, "05_scripts", f)
    if not isf(c) or fsha(c) != fsha(os.path.join(KA, f)):
        refuse(f"05_scripts/{f} of the run missing or not {f} of {KA}")
# the sha256 table of the registration (section 9) against the files today
prereg = open(os.path.join(KA, "PREREG_known_answer.md"), errors="replace").read()
regtab = re.findall(r"^\| `([^`]+)` \| `([0-9a-f]{64})` \|$", prereg, re.M)
if len(regtab) < 20:
    refuse("the sha256 table of PREREG_known_answer.md was not found")
regchk = []
for f, h in regtab:
    base = next((v for k, v in REGBASE.items() if f.startswith(k)), KA)
    p = os.path.join(base, f)
    got = fsha(p) if isf(p) else "missing"
    regchk.append((f, h, got))
    if got != h:
        refuse(f"registered file {f}: sha256 {got[:16]} is not the registered {h[:16]}")
reg_time = re.search(r"`(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)`", prereg)
reg_time = reg_time.group(1) if reg_time else "?"
# sub2 recount: present or a slot
sub2_ok = isf(os.path.join(SUB2, "recount_sub2.py")) and isf(os.path.join(SUB2, "REPORT_recount_sub2.md"))
if not sub2_ok and os.environ.get("KA_SUB2_REQUIRED") == "1":
    refuse(f"KA_SUB2_REQUIRED=1 and recount_sub2.py / REPORT_recount_sub2.md not both in {SUB2}")

EV = os.path.join(OUT, "evidence", NAME)
if os.path.exists(EV):
    refuse(f"{EV} exists")
P = EV + ".partial"
shutil.rmtree(P, ignore_errors=True)
os.makedirs(P)

# ---- 2. copies (originals hashed before any change)
orig = []                                  # (evidence path, sha256 of the original, where from)
SKIP = (".bin", ".ila", ".pyc", ".elf")     # the G474 flash backup is not ours to publish; .ila is Vivado's binary copy of s1_idle.csv


def put(src, dst, tag):
    d = os.path.join(P, dst)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(src, d)
    orig.append((dst, fsha(src), tag))


def put_run(src, dst, tag, scripts=False):
    for n in ["RESULT_lines.txt", "chip_guard.log"]:
        if isf(os.path.join(src, n)):
            put(os.path.join(src, n), f"{dst}/{n}", tag)
    subs = ["run_main", "03_logs", "04_capture_data"] + (["05_scripts"] if scripts else [])
    for sub in subs:
        dd = os.path.join(src, sub)
        for f in sorted(os.listdir(dd)) if os.path.isdir(dd) else []:
            if isf(os.path.join(dd, f)) and not f.endswith(SKIP):
                put(os.path.join(dd, f), f"{dst}/{sub}/{f}", tag)


reg = ["PREREG_known_answer.md", "PREREG_known_answer.md.ots"]
reg += sorted(f for f in os.listdir(KA) if re.match(r"(SHA256SUMS.*\.txt|PREREG_known_answer_ADD\d+\.md)(\.ots)?$", f))
for f in reg:
    put(os.path.join(KA, f), "registration/" + f, "registration")
with open(os.path.join(P, "registration_check.txt"), "w") as fh:
    fh.write(f"# sha256 table of registration/PREREG_known_answer.md (section 9) against the files at build time: {len(regchk)} of {len(regtab)} the same\n")
    for f, h, got in regchk:
        fh.write(f"{'OK  ' if got == h else 'BAD '} {h}  {f}\n")
put_run(RUN, "run", "run")
hm = m.group(3)
if isf(os.path.join(KA, STDOUTS.get(hm, "-"))):
    put(os.path.join(KA, STDOUTS[hm]), "run/runner_stdout.txt", "runner stdout")
open(os.path.join(P, "run/judge_rerun.txt"), "w").write(rerun)
# the director's recount, run again
rc_out = subprocess.run(PY + [os.path.join(KA, "recount.py"), VCP], capture_output=True, text=True)
os.makedirs(os.path.join(P, "recount"), exist_ok=True)
open(os.path.join(P, "recount/recount_out.txt"), "w").write(rc_out.stdout + rc_out.stderr)
# the independent recount by another agent (sub2), or a slot
sub2_out, sub2_rc = "", None
if sub2_ok:
    for f in sorted(os.listdir(SUB2)):
        q = os.path.join(SUB2, f)
        if isf(q) and not f.endswith(SKIP + (".gz", ".xz")):
            put(q, "recount/sub2/" + f, "sub2 recount")
    put(os.path.join(SUB2, "recount_sub2.py"), "tools/recount_sub2.py", "sub2 recount")
    s2 = subprocess.run(PY + [os.path.join(SUB2, "recount_sub2.py"), VCP], capture_output=True, text=True, timeout=1800)
    sub2_out, sub2_rc = s2.stdout + s2.stderr, s2.returncode
    open(os.path.join(P, "recount/sub2/recount_sub2_rerun.txt"), "w").write(sub2_out + f"# rc {sub2_rc}\n")
else:
    os.makedirs(os.path.join(P, "recount/sub2"), exist_ok=True)
    open(os.path.join(P, "recount/sub2/SLOT.txt"), "w").write(
        "The independent recount by another agent (recount_sub2.py, REPORT_recount_sub2.md) was not there when this folder "
        "was built. Build again with KA_SUB2=<its folder> (KA_SUB2_REQUIRED=1 refuses without it).\n")
# dev runs (open settings only; each judged by its own judge of that time)
dev_tab = []
for d in DEV:
    mm = re.search(r"_(\d{4})/?$", d.rstrip("/") + "/")
    fold = "dev_runs/dev_" + mm.group(1)
    put_run(d, fold, "dev run", scripts=True)
    if isf(os.path.join(KA, STDOUTS.get(mm.group(1), "-"))):
        put(os.path.join(KA, STDOUTS[mm.group(1)]), fold + "/runner_stdout.txt", "runner stdout")
    tmp = os.path.join(P, fold, ".t.tsv")
    r2 = subprocess.run(PY + [os.path.join(d, "05_scripts/judge_ka.py"), "--tsv", tmp, os.path.join(d, "run_main/vcp.txt.gz")], capture_output=True, text=True)
    os.remove(tmp)
    t2 = r2.stdout + r2.stderr
    open(os.path.join(P, fold, "judge_rerun.txt"), "w").write(t2)
    dj = open(os.path.join(d, "run_main/judge.txt"), errors="replace").read()
    dev_tab.append((mm.group(1), fold, t2 == dj, dj))
# self test, simulation, figures
put(os.path.join(KA, "selftest/result_20261225.txt"), "selftest/result_20261225.txt", "director folder")
for f in sorted(os.listdir(os.path.join(KA, "sim/out"))):
    put(os.path.join(KA, "sim/out", f), "prediction/" + f, "director folder")
for f in ["fig_known_answer_en.png", "fig_known_answer_en.drawio", "fig_known_answer_how_en.png", "fig_known_answer_how_en.drawio"]:
    if isf(os.path.join(KA, "fig/out", f)):
        put(os.path.join(KA, "fig/out", f), "fig/" + f, "director folder")
tools = ["judge_ka.py", "ka_common.py", "recount.py", "ka_loop.py", "run_ka.sh", "gen_runner.py", "make_prereg.py", "prereg_body.md",
         "dev_speed.py", "fig/gen_fig.py", "g474_ka/main_ka.c", "g474_ka/ka_core.h", "g474_ka/startup.c", "g474_ka/g474.ld",
         "g474_ka/build.sh", "g474_ka/g474_ka.bin", "g474_ka/test_core.c", "g474_ka/test_core.py",
         "selftest/fake_g474.py", "selftest/run_selftest.sh", "sim/test_ka.py", "sim/run_ka_sim.sh", "sim/summary.py"]
for t in tools:
    if isf(os.path.join(KA, t)):
        put(os.path.join(KA, t), "tools/" + t, "director folder")
put(os.path.join(G, "board_k3b_v4_20261224/k3b_board.py"), "tools/k3b_board.py", "K3b folder")
put(os.path.join(REGBASE["pel_auto/"], "pel_auto/images_pel_auto2.json"), "tools/images_pel_auto2.json", "chip images")
put(SELF, "tools/build_known_answer_evidence.sh", "this tool")
put(os.path.join(BITDIR, "built_from.txt"), "built_from.txt", "bit folder")
with open(os.path.join(P, "bitstream.sha256"), "w") as fh:
    raw = open(os.path.join(BITDIR, "zcu104_demo_e3_strip.bit"), "rb").read()
    fh.write(f"{sha(raw)}  zcu104_demo_e3_strip.bit\n{hashlib.md5(raw).hexdigest()}  zcu104_demo_e3_strip.bit (md5)\n")
with open(os.path.join(P, "original_files.sha256"), "w") as fh:
    for dst, h, tag in orig:
        fh.write(f"{h}  ./{dst}\n")

# ---- 3. filters (not registration/, not .ots); .gz and .xz are filtered inside
ACCT = b"auto" + b"nics"
NBK = b"Think" + b"Pad"
STL = b"<ST-LINK serial>"
SUBS = [
    (re.compile(rb"[A-Za-z0-9_.]+-" + NBK + rb"-P14s-Gen-6-AMD"), b"linux-notebook"),
    (re.compile(re.escape(R.encode())), b"<work>"),
    (re.compile(rb"/mnt" rb"/ext/60_CONTEST_WORK/[A-Za-z0-9_.-]+"), b"<other work>"),     # e.g. the tool folder of another project in a simulation log
    (re.compile(rb"<board home>\b"), b"<board home>"),
    (re.compile(rb"/home/[A-Za-z0-9_.-]+"), b"<home>"),
    (re.compile(rb"\b[A-Za-z0-9_.+-]+@(?:\d{1,3}\.){3}\d{1,3}\b"), b"<account>@<address>"),
    (re.compile(rb"\b[A-Za-z0-9_.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"), b"<account>@<address>"),
    (re.compile(rb"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b"), b"<private address>"),
    (re.compile(re.escape(STL)), b"<ST-LINK serial>"),
    (re.compile(rb"(xilinx_tcf/Xilinx/)[0-9A-Za-z]+"), rb"\1<JTAG cable serial>"),
    (re.compile(re.escape(ACCT)), b"linux-mini"),
]
CHECK = [re.compile(p) for p in (rb"/home/[A-Za-z0-9_]", NBK, re.escape(ACCT), rb"@(?:\d{1,3}\.){3}\d{1,3}",
                                 rb"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b",
                                 re.escape(STL), rb"xilinx_tcf/Xilinx/(?!<JTAG)[0-9A-Za-z]", rb"/mnt" rb"/ext/")]


def unpack(f, b):
    return lzma.decompress(b) if f.endswith(".xz") else gzip.decompress(b) if f.endswith(".gz") else b


def pack(f, b):
    return lzma.compress(b, preset=6) if f.endswith(".xz") else gzip.compress(b, 9, mtime=0) if f.endswith(".gz") else b


def walk():
    for root, _, fs in os.walk(P):
        for f in sorted(fs):
            p = os.path.join(root, f); rel = os.path.relpath(p, P)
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

# ---- 4. summary: numbers read from the judge output, the recount output and the raw text


def grab(rx, text, default="(not found)", grp=1):
    mm = list(re.finditer(rx, text, re.M))
    return mm[-1].group(grp) if mm else default


raw = gzip.open(VCP, "rt", errors="replace").read()
ep = [float(x) for x in re.findall(r"^# ([0-9]{9,}\.[0-9]+) ", raw, re.M)]
fmt = lambda x: datetime.datetime.fromtimestamp(x).strftime("%Y-%m-%d %H:%M:%S")
t0, t1 = (fmt(min(ep)), fmt(max(ep))) if ep else ("?", "?")
idl = grab(r"^(KA ID .*)$", raw)
n_seal = len(re.findall(r"^KA \d+ SEAL ", raw, re.M))
n_env = len(re.findall(r"^KA \d+ ENV ", raw, re.M))
cst = re.search(r"c_lo ([-+0-9.]+), c_hi ([-+0-9.]+) clock \(\D*(\d+)\D+([0-9.]+) clock\D*(\d+)\)", jtxt)
slope = re.search(r"위 끝 ([0-9.]+), 아래 끝 ([0-9.]+)\s*$", jtxt, re.M)
dist = grab(r"^쓴 설정에서 칩의 답까지 \[clock\]: (.*)$", jtxt)
errl = re.search(r"읽는 순간 최대 ([0-9.]+), 평균 ([0-9.]+); 주기 최대 ([0-9.]+), 평균 ([0-9.]+)", jtxt)
sets = re.search(r"서로 다른 값 (\d+) 가지, 주기 (\d+) ~ (\d+) tick, 읽는 순간 (\d+) ~ (\d+) tick", jtxt)
cnt = re.search(r"숨긴 시험 (\d+), 못 읽음 (\d+); 참인 봉투 (\d+) 가운데 맞음 (\d+); 가짜 봉투 (\d+) 가운데 알아챔 (\d+)", jtxt)
reads = re.findall(r"주기 (\d+) tick 에서 SCK 가 오른 것을 S = (\d+) 부터 읽음\(오르는 때는 (\d+)\), 섞인 구간 (\d+) tick, ERR (\d+)", jtxt)
if not (cst and slope and errl and sets and cnt):
    refuse("a number line of judge.txt was not found (the summary would be typed, not read)")
rco = rc_out.stdout
rc_order = grab(r"^in order (\d+) seals that open (\d+) maps equal (\d+)$", rco, "?", 0)
rc_main = grab(r"^(true seals .*)$", rco)
rc_err = grab(r"^(read moment: .*)$", rco)
rtl = grab(r"^(RTL_REV 0x[0-9a-f]+)", res)
restore = grab(r"^(G474_RESTORE \w+)", res)
pins = grab(r"^(G474_PINS .*)$", res)
loopend = grab(r"^(KA_LOOP_END .*)$", res)
so = open(os.path.join(KA, STDOUTS[hm]), errors="replace").read() if isf(os.path.join(KA, STDOUTS.get(hm, "-"))) else ""
gates = re.findall(r"^\S+ \S+ GATE_OK .*$", so, re.M)
st = open(os.path.join(KA, "selftest/result_20261225.txt"), errors="replace").read()
st_ok = len(re.findall(r"^ok ", st, re.M)); st_n = len(re.findall(r"^(?:ok|WRONG) ", st, re.M))
st_v = grab(r"^(KA_SELFTEST \w+)", st)
sim = open(os.path.join(KA, "sim/out/summary_37.txt"), errors="replace").read()
sim_l = grab(r"^(largest distance: .*)$", sim)
sim_map = grab(r"^(chip map equal .*)$", sim)
bitmd5 = open(os.path.join(P, "bitstream.sha256")).read().split("\n")[1].split()[0]
TICK = 1000 / 144

L = [f"# {NAME}\n"]
L.append("The submitted RTL (v4, `src/` `8c316b21`, `RTL_REV` 0x10; an FPGA emulation on the ZCU104, bit md5 "
         f"`{bitmd5[:8]}`, not a chip) runs the chip firmware of the K3b window search (`tools/images_pel_auto2.json`, byte for byte). "
         "The host is an NUCLEO-G474RE running our own firmware (`tools/g474_ka/`): an SPI master (mode 0) made from a timer and DMA. "
         "For each trial the host draws a random bit length T and read instant S, seals them with SHA-256 and prints the seal; the chip "
         "searches both ends of the host's sampling window without knowing T and S; the PC writes its estimate of T and S from the chip's "
         "two ends; only then is the seal opened. One seal in 16 (also random) holds a false setting, which must not fit. "
         f"The registration (`registration/`, written {reg_time}, OpenTimestamps proof beside it) fixed the rule, the limit and the "
         "files before the first sealed trial.\n")
L.append("## At a glance\n")
L.append(f"- **`KA_JUDGE {verdict}`** ({vrest}).")
L.append(f"- Sealed trials {cnt.group(1)}, unreadable {cnt.group(2)}; {sets.group(1)} different settings, T {sets.group(2)} to {sets.group(3)} ticks, "
         f"S {sets.group(4)} to {sets.group(5)} ticks (1 tick = {TICK:.3f} ns, 144 MHz timer on the Nucleo's 24 MHz crystal).")
L.append(f"- True seals: {cnt.group(4)} of {cnt.group(3)} matched (both ends within {cst.group(4)} clocks of the line). "
         f"False seals: {cnt.group(6)} of {cnt.group(5)} noticed.")
L.append(f"- Error of the estimated read instant (true seals, absolute difference): mean {errl.group(2)} ns, largest {errl.group(1)} ns; "
         f"of the estimated bit length: mean {errl.group(4)} ns, largest {errl.group(3)} ns. The chip's ends are whole clocks (20 ns), "
         "so most of the mean comes from that rounding; this is not a claim of precision finer than one clock.")
L.append(f"- Slopes (1 means one for one; fitted over all trials against the settings actually used, USED): upper end {slope.group(1)}, lower end {slope.group(2)}.")
L.append(f"- Two constants, fixed from {cst.group(3)} open settings before the first sealed trial: c_lo {cst.group(1)}, c_hi {cst.group(2)} clocks "
         f"({cst.group(5)} of the open settings within the limit).")
L.append(f"- Judge re-run by this tool on `run/run_main/vcp.txt.gz`: `run/run_main/judge.txt` byte for byte (`run/judge_rerun.txt`), "
         "and the same `trials.tsv`.")
L.append(f"- Recount without the judge or its module (`tools/recount.py`, run again here, `recount/recount_out.txt`): `{rc_order}`; `{rc_main}`.")
if sub2_ok:
    L.append(f"- Independent recount by another agent (`recount/sub2/`): run again here, rc {sub2_rc}; last line `{sub2_out.strip().splitlines()[-1] if sub2_out.strip() else '(no output)'}`.")
else:
    L.append("- Independent recount by another agent: **not included in this build** (`recount/sub2/SLOT.txt`).")
L.append("\n## Run\n")
L.append(f"- Run: {t0} to {t1} (first and last command in the raw text). `{idl}`.")
L.append(f"- Lines in the raw text: {n_seal} SEAL, {n_env} ENV. `{loopend}`.")
L.append(f"- {pins}; {rtl}; {restore}.")
for g_ in gates:
    L.append(f"- Pin gate: `{g_.strip()}`")
dm = re.search(r"아래 끝 ([-+0-9.]+) ~ ([-+0-9.]+), 절댓값 평균 ([0-9.]+); 위 끝 ([-+0-9.]+) ~ ([-+0-9.]+), 절댓값 평균 ([0-9.]+)", dist)
if not dm:
    refuse("the distance line of judge.txt was not found")
L.append(f"- Distance from the line of the used setting to the chip's answer (from the judge): lower end {dm.group(1)} to {dm.group(2)} clocks "
         f"(mean of the absolute value {dm.group(3)}), upper end {dm.group(4)} to {dm.group(5)} clocks (mean {dm.group(6)}).")
L.append("- Where the host really reads (from the judge, open settings at three periods):")
for T_, s_, rise, mix, e_ in reads:
    L.append(f"  - T {T_} ticks: SCK seen high from S = {s_} (the rise is at {rise}), mixed span {mix} ticks, ERR {e_}")
L.append("\n## The rule\n")
L.append("The two ends of the window found by the chip must follow two lines, RHO = 50/144 clock per tick (the ratio of two crystals, not fitted):\n")
L.append("    lo = RHO * (S - T) + c_lo")
L.append("    hi = RHO * S + c_hi\n")
L.append("c_lo and c_hi are the delays the wires, pins and the host's read path add. They were measured on open settings and fixed "
         "before the sealed trials; nothing else is fitted. So the test shows that the chip's answer follows the host's read instant "
         "one for one; it does not measure the absolute delay.\n")
L.append(f"Excluded from the experiment: read instants from 4 ticks before to 10 ticks after the host's own SCK rising edge "
         f"({4 * TICK:.0f} ns before to {10 * TICK:.0f} ns after). In the dev runs, near that edge the upper end did not follow S "
         "(the host's SCK rise pushes the slow MISO rise of the wire beside it over the threshold); the host still read right there, "
         "but the right answer cannot be computed from S. Registration sections 2.1, 7 and 8.2.\n")
L.append("## Before the registration: dev runs (open settings only, no seals)\n")
L.append("Each dev run is judged by its own judge of that time (`dev_runs/dev_*/05_scripts/judge_ka.py`); this tool ran it again on the run's raw text. "
         "Their verdict is not `AGREES` because they hold no sealed trials, by design.\n")
for h, fold, same, dj in dev_tab:
    dc = re.search(r"c_lo ([-+0-9.]+), c_hi ([-+0-9.]+) clock \(\D*(\d+)\D+([0-9.]+) clock\D*(\d+)\)", dj)
    dcs = (f"constants c_lo {dc.group(1)}, c_hi {dc.group(2)} clocks from {dc.group(3)} open settings, {dc.group(5)} of them within "
           f"{dc.group(4)} clocks of the line") if dc else "no constant line"
    L.append(f"- `{fold}/` ({h[:2]}:{h[2:]}): re-run {'byte for byte the same as' if same else 'NOT the same as'} its `run_main/judge.txt`; "
             f"{dcs}; `{grab(r'^(KA_JUDGE .*)$', dj, '(no verdict line)')}`.")
L.append("\n## Self test and simulation\n")
L.append(f"- Fake host (`tools/selftest/fake_g474.py`): {st_ok} of {st_n} cases as expected, `{st_v}` (`selftest/result_20261225.txt`; "
         "one case without faults, eleven with a planted fault).")
L.append(f"- Simulation of the chip RTL with 24 settings inside the range (`prediction/summary_37.txt`): {sim_l}; {sim_map}.")
L.append("\n## What it shows and what it does not\n")
L.append("- The chip's two window ends follow a host setting it is not told, one for one, with two constants fixed in advance. Not the absolute delay.")
L.append(f"- No read instant near the host's own SCK rising edge ({4 * TICK:.0f} ns before to {10 * TICK:.0f} ns after); a host that reads on its SCK rise was the earlier K3b run.")
L.append("- The FPGA emulation of the v4 RTL, not a made chip; one board, one host, one wiring, one room temperature.")
L.append("- The setting stays in the G474 and cannot change after the seal, but the record is written by our PC; others would have to run the published firmware and tools again.")
L.append("\n## Files\n")
L.append("- `registration/`: the registration and its OpenTimestamps proof, byte for byte. Its section 9 holds the sha256 of the registered files (there is no separate SHA256SUMS file); "
         "`registration_check.txt` compares that table with the files at build time.")
L.append("- `run/`: result lines, judge output and its re-run, trials table, raw text (`run_main/vcp.txt.gz`, as written by the runner), board and G474 logs, the runner's standard output. The G474 flash backup is not copied.")
L.append("- `recount/`: the director's recount output; `recount/sub2/`: the independent recount (or its slot).")
L.append("- `dev_runs/`: the three dev runs before the registration, with the scripts of that time.")
L.append("- `selftest/`, `prediction/`: the fake-host self test and the simulation.")
L.append("- `fig/`: the two figures (English) and their draw.io sources; `tools/fig/gen_fig.py` makes them.")
L.append("- `tools/`: judge, common module, recount, host loop, runner, G474 firmware and its binary, fake host, simulation, chip images, this tool.")
L.append("- `bitstream.sha256`, `built_from.txt`: the bit and its source. `original_files.sha256`: the hash of every original copied.")
L.append("- Check the copies: `LC_ALL=C sha256sum -c files.sha256 | grep -c ': OK'`.")
if rows:
    L.append("- Paths of the work machine are written as `<work>` and `<home>`, the board's home as `<board home>`, account@address as "
             "`<account>@<address>`, other folders of the work disk as `<other work>`, private addresses as `<private address>`, the ST-LINK serial as `<ST-LINK serial>`, the JTAG cable "
             "serial as `<JTAG cable serial>`, one account name as `linux-mini`, except in `registration/`, which is kept byte for byte so "
             "that its time stamp verifies; `redactions.tsv` gives the hash of each file before the change. So `tools/run_ka.sh` no longer "
             "has its registered sha256; `original_files.sha256` keeps the original's.")
sb = ("\n".join(L) + "\n").encode("utf-8")
for rx, new in SUBS:
    sb = rx.sub(new, sb)
# doclinks reads every `tools/...` path (also inside link text) from the repository root: write each one that exists in this folder with its full repository path
import re as _re
def _lnk(m):
    q = m.group(1)
    return "`evidence/%s/%s`" % (NAME, q) if os.path.exists(os.path.join(P, q.rstrip("/"))) else m.group(0)
sb = _re.sub(rb"(?<!\[)`(tools/[^`\s]+)`(?!\])", lambda m: _lnk(type("M", (), {"group": lambda self, i: m.group(i).decode()})()).encode(), sb)
open(os.path.join(P, "summary.md"), "wb").write(sb)
if rows:
    with open(os.path.join(P, "redactions.tsv"), "w") as fh:
        fh.write("file\tsha256_before\treplacements\tsha256_after\n")
        for r in rows:
            fh.write("%s\t%s\t%d\t%s\n" % r)

# ---- 5. nothing private left outside registration/
left = []
for p, rel, f in walk():
    b = unpack(f, open(p, "rb").read())
    for rx in CHECK:
        for mm in rx.finditer(b):
            left.append(f"{rel}: {mm.group(0)[:40]!r}")
if left:
    for l in left[:20]:
        print("PRIVATE_LEFT", l)
    refuse(f"{len(left)} private strings remain outside registration/ (kept {P})", 3)

# ---- 6. hash list, receipt, rename
files = sorted(os.path.relpath(os.path.join(r_, f), P) for r_, _, fs in os.walk(P) for f in fs)
files = [x for x in files if x != "files.sha256"]
with open(os.path.join(P, "files.sha256"), "w") as fh:
    for x in files:
        fh.write(f"{fsha(os.path.join(P, x))}  ./{x}\n")
files.append("files.sha256")
os.rename(P, EV)
rec = {
    "run": NAME,
    "claims": [c for c in os.environ.get("KA_CLAIMS", "").split(",") if c],
    "proves": "The submitted RTL (v4, src/ 8c316b21) as an FPGA emulation on the ZCU104 finds both ends of a host's sampling window "
              "that follow a bit length and read instant the host (an STM32G474, our own firmware) drew at random and sealed with SHA-256 "
              "before the search; two constants fixed beforehand from open settings, the absolute delay not measured; read instants "
              "from 28 ns before to 69 ns after the host's SCK rising edge excluded.",
    "date": m.group(2)[:4] + "-" + m.group(2)[4:6] + "-" + m.group(2)[6:],
    "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the K3b bit c16c4d8b built from it (built_from.txt)"},
    "artifact": {"kind": "FPGA board run", "bit": bitmd5},
    "result": {"summary": f"KA_JUDGE {verdict} ({vrest}); sealed trials {cnt.group(1)}, unreadable {cnt.group(2)}, settings {sets.group(1)}; "
                          f"read-instant error mean {errl.group(2)} ns, max {errl.group(1)} ns; slopes {slope.group(1)}, {slope.group(2)}; "
                          f"constants c_lo {cst.group(1)}, c_hi {cst.group(2)} clocks; {rtl}"},
    "reproduce": "run_ka.sh with the registered files (sha256 in registration/PREREG_known_answer.md section 9); "
                 "judge_ka.py --tsv trials.tsv run/run_main/vcp.txt.gz",
    "outside": [],
    "files": {f"{NAME}/{x}": fsha(os.path.join(EV, x)) for x in files},
}
os.makedirs(os.path.join(OUT, "evidence", "receipts"), exist_ok=True)
json.dump(rec, open(os.path.join(OUT, "evidence", "receipts", NAME + ".json"), "w"), indent=1, ensure_ascii=False)
print(f"KA_EVIDENCE_DONE {EV} files {len(files)} redacted {len(rows)} verdict KA_JUDGE {verdict} sub2 {'yes' if sub2_ok else 'slot'}")
PYEOF
