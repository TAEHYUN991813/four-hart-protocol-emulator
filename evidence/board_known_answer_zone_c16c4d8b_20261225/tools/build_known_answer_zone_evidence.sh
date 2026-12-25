#!/bin/bash
# 둘째 정답 시험(호스트의 SCK 상승 근처 자리, known_answer_zone) 보드 실행 폴더를 저장소 증거 폴더 모양과 receipt json 으로 옮기는 도구: 숫자는 판정기 출력, 재계산 출력, 등록문에서 읽고, registration/ 밖의 사본에서 개인 문자열을 걸러 redactions.tsv 에 남김
# Adapted from board_known_answer_evidence_sub2/build_known_answer_evidence.sh (the first known-answer folder).
# usage: bash build_known_answer_zone_evidence.sh [<run folder known_answer_zone_<md5 8>_<yyyymmdd>_<hhmm>> [<output dir>]]
#   defaults: the registered run of 2026-12-25 01:21 and the folder of this script.
#   writes <output dir>/evidence/board_known_answer_zone_<md5 8>_<yyyymmdd>/ and <output dir>/evidence/receipts/<same>.json
#   (built in a .partial folder, renamed at the end). Inputs are only read.
# Environment (CF style):
#   KA_DIR       the director's folder of this test (registration, judge, tools) [GATE/v3v4_20261222/board_known_answer_zone_20261225]
#   KA_RECOUNT   folder with the director's independent recount recount_zone.py and its output runs_zone_recount.txt
#                [GATE/v3v4_20261222/board_known_answer_20261225]
#   KA_STDOUT    the runner's standard output [<KA_DIR>/runs/run1_stdout.txt]
#   KA_CLAIMS    comma list for "claims" of the receipt
#   KA_CORES     cores [7,8,9]
# exit 0 done; 2 refused (input missing, run not finished, judge or recount re-run differs, registered hash differs, output exists);
#      3 a private string remains outside registration/ (the .partial folder is kept for inspection)
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
R=<work>
RUN=${1:-$R/40_BOARD_EVIDENCE_20261119/known_answer_zone_c16c4d8b_20261225_0121}
OUT=${2:-$HERE}
exec taskset -c ${KA_CORES:-7,8,9} nice -n 19 python3 -B - "$HERE/$(basename "$0")" "$RUN" "$OUT" <<'PYEOF'
import datetime, gzip, hashlib, json, lzma, os, re, shutil, subprocess, sys

SELF, RUN, OUT = sys.argv[1], os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3])
R = "<work>"
G = R + "/GATE/v3v4_20261222"
KA = os.environ.get("KA_DIR", G + "/board_known_answer_zone_20261225")
RC = os.environ.get("KA_RECOUNT", G + "/board_known_answer_20261225")
STDOUT = os.environ.get("KA_STDOUT", KA + "/runs/run1_stdout.txt")
BITDIR = R + "/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03"
REGBASE = {"pel_auto/": R + "/07_WT/v4_pelper_20261222/fpga/zcu104_demo", "board_k3b_v4_20261224/": G,
           "zcu104_demo_v4k3b_8c316b21_y03/": R + "/02_FPGA_BUILD"}
PRE = "PREREG_known_answer_zone.md"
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
for n in [PRE, PRE + ".ots", "judge_ka.py", "ka_common.py", "recount.py", "selftest/result_20261225.txt", "RESULT_SENTENCES_zone.md"]:
    if not isf(os.path.join(KA, n)):
        refuse(f"{n} missing in {KA}")
for n in ["recount_zone.py", "runs_zone_recount.txt"]:
    if not isf(os.path.join(RC, n)):
        refuse(f"{n} missing in {RC}")
if not isf(STDOUT):
    refuse(f"runner stdout {STDOUT} missing")
m = re.search(r"known_answer_zone_([0-9a-f]{8})_(\d{8})_(\d{4})$", RUN.rstrip("/"))
if not m:
    refuse("run folder name is not known_answer_zone_<md5 8>_<yyyymmdd>_<hhmm>")
NAME = f"board_known_answer_zone_{m.group(1)}_{m.group(2)}"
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
rr = subprocess.run(PY + [os.path.join(KA, "judge_ka.py"), "--tsv", os.path.join(TMP, "trials.tsv"), VCP], capture_output=True, text=True)
rerun = rr.stdout + rr.stderr
tsv_same = open(os.path.join(TMP, "trials.tsv"), "rb").read() == open(os.path.join(RUN, "run_main/trials.tsv"), "rb").read()
shutil.rmtree(TMP)
if rerun != jtxt:
    refuse("judge_ka.py re-run on run_main/vcp.txt.gz differs from run_main/judge.txt")
if not tsv_same:
    refuse("judge_ka.py re-run gives another trials.tsv than run_main/trials.tsv")
for f in ["judge_ka.py", "ka_common.py", "ka_loop.py", "run_ka.sh", PRE, PRE + ".ots"]:
    c = os.path.join(RUN, "05_scripts", f)
    if not isf(c) or fsha(c) != fsha(os.path.join(KA, f)):
        refuse(f"05_scripts/{f} of the run missing or not {f} of {KA}")
prereg = open(os.path.join(KA, PRE), errors="replace").read()
regtab = re.findall(r"^\| `([^`]+)` \| `([0-9a-f]{64})` \|$", prereg, re.M)
if len(regtab) != 30:
    refuse(f"the sha256 table of {PRE} has {len(regtab)} files, not 30")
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
ots_time = datetime.datetime.fromtimestamp(os.path.getmtime(os.path.join(KA, PRE + ".ots"))).strftime("%Y-%m-%d %H:%M:%S")
# the director's independent recount (no judge, no common module), run again: must equal its recorded output
rcx = subprocess.run(PY + [os.path.join(RC, "recount_zone.py"), VCP], capture_output=True, text=True)
rc_txt = rcx.stdout + rcx.stderr
if rc_txt != open(os.path.join(RC, "runs_zone_recount.txt"), errors="replace").read():
    refuse("recount_zone.py re-run differs from runs_zone_recount.txt")
# the registered recount.py of this test folder, run too (recorded, not gated)
rcy = subprocess.run(PY + [os.path.join(KA, "recount.py"), VCP], capture_output=True, text=True)

EV = os.path.join(OUT, "evidence", NAME)
if os.path.exists(EV):
    refuse(f"{EV} exists")
P = EV + ".partial"
shutil.rmtree(P, ignore_errors=True)
os.makedirs(P)

# ---- 2. copies (originals hashed before any change)
orig = []
SKIP = (".bin", ".ila", ".pyc", ".elf")     # the G474 flash backup is not ours to publish; .ila is Vivado's binary copy of s1_idle.csv


def put(src, dst, tag):
    d = os.path.join(P, dst)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(src, d)
    orig.append((dst, fsha(src), tag))


for f in [PRE, PRE + ".ots"]:
    put(os.path.join(KA, f), "registration/" + f, "registration")
with open(os.path.join(P, "registration_check.txt"), "w") as fh:
    fh.write(f"# sha256 table of registration/{PRE} (section 10) against the files at build time: "
             f"{sum(1 for f, h, g in regchk if g == h)} of {len(regtab)} the same\n")
    for f, h, got in regchk:
        fh.write(f"{'OK  ' if got == h else 'BAD '} {h}  {f}\n")
for n in ["RESULT_lines.txt", "chip_guard.log"]:
    if isf(os.path.join(RUN, n)):
        put(os.path.join(RUN, n), f"run/{n}", "run")
for sub in ["run_main", "03_logs", "04_capture_data"]:
    dd = os.path.join(RUN, sub)
    for f in sorted(os.listdir(dd)) if os.path.isdir(dd) else []:
        if isf(os.path.join(dd, f)) and not f.endswith(SKIP):
            put(os.path.join(dd, f), f"run/{sub}/{f}", "run")
put(STDOUT, "run/runner_stdout.txt", "runner stdout")
open(os.path.join(P, "run/judge_rerun.txt"), "w").write(rerun)
os.makedirs(os.path.join(P, "recount"), exist_ok=True)
put(os.path.join(RC, "runs_zone_recount.txt"), "recount/runs_zone_recount.txt", "director recount")
open(os.path.join(P, "recount/recount_zone_rerun.txt"), "w").write(rc_txt)
open(os.path.join(P, "recount/recount_rerun.txt"), "w").write(rcy.stdout + rcy.stderr + f"# rc {rcy.returncode}\n")
put(os.path.join(RC, "recount_zone.py"), "tools/recount_zone.py", "director recount")
# the files of the director's folder in the registered table
for f, h, got in regchk:
    base = next((v for k, v in REGBASE.items() if f.startswith(k)), None)
    if base is None and not f.endswith(SKIP):
        put(os.path.join(KA, f), "tools/" + f, "director folder")
put(os.path.join(KA, "g474_ka/g474_ka.bin"), "tools/g474_ka/g474_ka.bin", "director folder")   # our own host firmware, registered
put(os.path.join(KA, "selftest/result_20261225.txt"), "selftest/result_20261225.txt", "director folder")
put(os.path.join(G, "board_k3b_v4_20261224/k3b_board.py"), "tools/k3b_board.py", "K3b folder")
put(os.path.join(REGBASE["pel_auto/"], "pel_auto/images_pel_auto2.json"), "tools/images_pel_auto2.json", "chip images")
put(SELF, "tools/build_known_answer_zone_evidence.sh", "this tool")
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

# ---- 4. summary: numbers read from the judge output, the recount output, the registration and the raw text


def grab(rx, text, default="(not found)", grp=1):
    mm = list(re.finditer(rx, text, re.M))
    return mm[-1].group(grp) if mm else default


def need(rx, text, what):
    mm = re.search(rx, text, re.M)
    if not mm:
        refuse(f"{what} was not found (the summary would be typed, not read)")
    return mm


raw = gzip.open(VCP, "rt", errors="replace").read()
ep = [float(x) for x in re.findall(r"^# ([0-9]{9,}\.[0-9]+) ", raw, re.M)]
fmt = lambda x: datetime.datetime.fromtimestamp(x).strftime("%Y-%m-%d %H:%M:%S")
t0, t1 = (fmt(min(ep)), fmt(max(ep))) if ep else ("?", "?")
idl = grab(r"^(KA ID .*)$", raw)
n_seal = len(re.findall(r"^KA \d+ SEAL ", raw, re.M))
n_env = len(re.findall(r"^KA \d+ ENV ", raw, re.M))
cst = need(r"c_lo ([-+0-9.]+), c_hi ([-+0-9.]+) clock \(\D*(\d+)\D+?(\d+)\)", jtxt, "constant line")
slope = need(r"아래 끝 ([0-9.]+) \(판정\), 위 끝 ([0-9.]+)", jtxt, "slope line")
dist = need(r"아래 끝 ([-+0-9.]+) ~ ([-+0-9.]+), 절댓값 평균 ([0-9.]+); 위 끝 ([-+0-9.]+) ~ ([-+0-9.]+), 절댓값 평균 ([0-9.]+)", jtxt, "distance line")
hit = need(r"참인 봉투의 위 끝 \[clock\]: ([-+0-9.]+) ~ ([-+0-9.]+), \+3\.5 초과 (\d+), \+4\.0 초과 (\d+), \+4\.5 초과 (\d+), -2\.5 미만 (\d+); 아래 끝 \|거리\| 최대 ([0-9.]+)", jtxt, "late-end line")
err = need(r"아래 끝으로 부호 평균 ([-+0-9.]+), 절댓값 평균 ([0-9.]+), 절댓값 최대 ([0-9.]+); 위 끝으로 부호 평균 ([-+0-9.]+), 절댓값 평균 ([0-9.]+), 절댓값 최대 ([0-9.]+)", jtxt, "read-instant error line")
fm = need(r"읽는 순간 최대 ([0-9.]+), 평균 ([0-9.]+); 주기 최대 ([0-9.]+), 평균 ([0-9.]+)", jtxt, "first-method line")
sets = need(r"서로 다른 값 (\d+) 가지, 주기 (\d+) ~ (\d+) tick, 읽는 순간 (\d+) ~ (\d+) tick", jtxt, "settings line")
cnt = need(r"숨긴 시험 (\d+), 못 읽음 (\d+); 참인 봉투 (\d+) 가운데 맞음 (\d+); 가짜 봉투 (\d+) 가운데 알아챔 (\d+)", jtxt, "count line")
# the registration's predictions and limit
pr_hi = need(r"위 끝으로 하면 부호 평균 약 ([-+0-9.]+) ~ ([-+0-9.]+) ns, 절댓값 최대 약 ([0-9.]+) ~ ([0-9.]+) ns", prereg, "prediction of the late-end read instant")
pr_lo = need(r"\(아래 끝으로, T 를 앎, 참인 봉투\):\*\* 부호 평균 약 ([-+0-9.]+) ns, 절댓값 평균 ([0-9.]+) ~ ([0-9.]+) ns, 절댓값 최대 ([0-9.]+) ~ ([0-9.]+) ns", prereg, "prediction of the early-end read instant")
lim = need(r"이 한도는 열린 개발 설정 (\d+) 개로 정했습니다: 최댓값 ([-+0-9.]+)", prereg, "basis of the late-end limit")
lim_first = need(r"처음 지시는 ([-+0-9.]+) 이었고, 개발 데이터를 본 뒤 도장 전에 ([-+0-9.]+) 로 바꿨습니다", prereg, "first late-end limit")
zone = need(r"(-?\d+) ≤ 2S - T ≤ (\d+)", prereg, "zone definition")
nzone = need(r"→ ([0-9,]+) 가지", prereg, "number of zone settings")
late = need(r"^late end: mean ([-+0-9.]+), min ([-+0-9.]+), max ([-+0-9.]+)$", rc_txt, "late-end mean of the recount")
rc_ord = grab(r"^(in order .*)$", rc_txt)
rc_tf = grab(r"^(true envelopes .*)$", rc_txt)
rtl = grab(r"^(RTL_REV 0x[0-9a-f]+)", res)
restore = grab(r"^(G474_RESTORE \w+)", res)
pins = grab(r"^(G474_PINS .*)$", res)
loopend = grab(r"^(KA_LOOP_END .*)$", res)
so = open(STDOUT, errors="replace").read()
gates = re.findall(r"^\S+ \S+ GATE_OK .*$", so, re.M)
st = open(os.path.join(KA, "selftest/result_20261225.txt"), errors="replace").read()
st_ok = len(re.findall(r"^ok ", st, re.M)); st_n = len(re.findall(r"^(?:ok|WRONG) ", st, re.M))
st_v = grab(r"^(KA_SELFTEST \w+)", st)
bitmd5 = open(os.path.join(P, "bitstream.sha256")).read().split("\n")[1].split()[0]
TICK = 1000 / 144
lo_ns, hi_ns = int(zone.group(1)) / 2 * TICK, int(zone.group(2)) / 2 * TICK

L = [f"# {NAME}\n"]
L.append("The second sealed test on the submitted RTL (v4, `src/` `8c316b21`, `RTL_REV` 0x10; an FPGA emulation on the ZCU104, bit md5 "
         f"`{bitmd5[:8]}`, not a chip). The first sealed test (`evidence/board_known_answer_c16c4d8b_20261225`) left out the read instants near "
         "the host's own SCK rising edge. This one hides settings only there: "
         f"{zone.group(1)} ≤ 2S - T ≤ {zone.group(2)} ticks, that is the host reads from {abs(lo_ns):.0f} ns before to {hi_ns:.0f} ns after its SCK "
         f"rise ({nzone.group(1)} settings), where an ordinary SPI host reads. Host, wiring, bit, chip firmware and the way a trial runs are those of the "
         "first test: an STM32G474 running our own firmware draws T and S at random, seals them with SHA-256, the chip searches both ends of the "
         "window without being told, and only then is the seal opened; one seal in 16 holds a false setting. "
         f"Registration `registration/{PRE}` (written {reg_time}, OpenTimestamps proof `.ots` of {ots_time}).\n")
L.append("## At a glance\n")
L.append(f"- **`KA_JUDGE {verdict}`** ({vrest}).")
L.append(f"- Sealed trials {cnt.group(1)}, unreadable {cnt.group(2)}; {sets.group(1)} different settings, T {sets.group(2)} to {sets.group(3)} ticks, "
         f"S {sets.group(4)} to {sets.group(5)} ticks (1 tick = {TICK:.3f} ns).")
L.append(f"- True seals: {cnt.group(4)} of {cnt.group(3)} matched (early end within 2.5 clocks of its line, late end within -2.5 to +4.5 clocks). "
         f"False seals: {cnt.group(6)} of {cnt.group(5)} noticed.")
L.append(f"- Early end: {dist.group(1)} to {dist.group(2)} clocks from its line; slope {slope.group(1)} (judged; fitted over all trials against the "
         f"settings actually used). Late end (true seals): {hit.group(1)} to {hit.group(2)} clocks, mean +{late.group(1)} (from the recount); slope "
         f"{slope.group(2)} (measured only).")
L.append(f"- Read instant from the early end, bit length known (true seals): mean absolute difference {err.group(2)} ns, largest {err.group(3)} ns "
         f"(signed mean {err.group(1)} ns). The chip's ends are whole clocks (20 ns), so most of the mean comes from that rounding; this is not a claim "
         "of precision finer than one clock.")
L.append(f"- Read instant from the late end: signed mean {err.group(4)} ns late, largest {err.group(6)} ns. Estimating the bit length from both ends "
         f"as in the first test (reference only): read instant mean {fm.group(2)}, largest {fm.group(1)} ns; bit length mean {fm.group(4)}, largest {fm.group(3)} ns.")
L.append(f"- Two constants, fixed from {cst.group(3)} open settings before the first sealed trial: c_lo {cst.group(1)}, c_hi {cst.group(2)} clocks.")
L.append(f"- Judge re-run by this tool on `run/run_main/vcp.txt.gz`: `run/run_main/judge.txt` byte for byte (`run/judge_rerun.txt`), and the same `trials.tsv`.")
L.append(f"- The director's independent recount (`tools/recount_zone.py`, no judge, no common module), run again here: the same as its recorded "
         f"output (`recount/runs_zone_recount.txt`, `recount/recount_zone_rerun.txt`): `{rc_ord}`; `{rc_tf}`.")
L.append("\n## Predictions that missed, and the late-end limit\n")
L.append(f"- Every prediction used by the judge held. Two predictions not used by the judge missed: the read instant from the late end, "
         f"predicted signed mean {pr_hi.group(1)} to {pr_hi.group(2)} ns, measured {err.group(4)} ns; predicted largest {pr_hi.group(3)} to "
         f"{pr_hi.group(4)} ns, measured {err.group(6)} ns. (Early end, predicted: signed mean about {pr_lo.group(1)} ns, mean absolute "
         f"{pr_lo.group(2)} to {pr_lo.group(3)} ns, largest {pr_lo.group(4)} to {pr_lo.group(5)} ns; measured {err.group(1)}, {err.group(2)}, {err.group(3)} ns.)")
L.append(f"- The late-end limit {lim_first.group(2)} clocks was set before the stamp from {lim.group(1)} development trials (largest "
         f"{lim.group(2)}); the limit first named was {lim_first.group(1)}. In this run {hit.group(4)} true seals had the late end above +4.0 "
         f"(largest {hit.group(2)}), {hit.group(3)} above +3.5, {hit.group(5)} above +4.5. With the limit at {lim_first.group(1)} the verdict "
         f"would have been DIFFERS.")
L.append("\n## Run\n")
L.append(f"- Run: {t0} to {t1} (first and last command in the raw text). `{idl}`.")
L.append(f"- Lines in the raw text: {n_seal} SEAL, {n_env} ENV. `{loopend}`.")
L.append(f"- {pins}; {rtl}; {restore}.")
for g_ in gates:
    L.append(f"- Pin gate: `{g_.strip()}`")
L.append("\n## The rule\n")
L.append("RHO = 50/144 clock per tick (the ratio of two crystals, not fitted):\n")
L.append("    lo = RHO * (S - T) + c_lo      judged: |distance| <= 2.5 clocks")
L.append("    hi = RHO * S + c_hi            judged: -2.5 to +4.5 clocks (near the SCK rise the late end comes late)\n")
L.append("c_lo and c_hi are the delays the wires, pins and the host's read path add. They were measured on open settings and fixed "
         "before the sealed trials; nothing else is fitted. So the test shows that the chip's early end follows the host's read instant "
         "one for one; it does not measure the absolute delay.\n")
L.append("## Self test\n")
L.append(f"- Fake host (`tools/selftest/fake_g474.py`): {st_ok} of {st_n} cases as expected, `{st_v}` (`selftest/result_20261225.txt`).")
L.append("- Development checks of the zone before the stamp: `tools/devcheck/` (scripts and outputs, on the open trials of the first test's dev runs, "
         "which are in `evidence/board_known_answer_c16c4d8b_20261225/dev_runs/`).")
L.append("\n## What it shows and what it does not\n")
L.append("- Near the host's own SCK rise, the chip's early end still follows a host setting it is not told, one for one, with two constants fixed in advance. Not the absolute delay.")
L.append(f"- The late end comes late there, up to {hit.group(2)} clocks; inside the registered limit, but the limit was chosen from development data, and a limit of {lim_first.group(1)} would have failed.")
L.append("- The read instant can be told from the early end only when the bit length is known; from both ends the error is larger (see above).")
L.append("- The FPGA emulation of the v4 RTL, not a made chip; one board, one host, one wiring, one room temperature. The host runs our own firmware.")
L.append("\n## Files\n")
L.append(f"- `registration/`: the registration and its OpenTimestamps proof, byte for byte. Its section 10 holds the sha256 of 30 files; "
         "`registration_check.txt` compares that table with the files at build time.")
L.append("- `run/`: result lines, judge output and its re-run, trials table, raw text (`run_main/vcp.txt.gz`, as written by the runner), board and G474 logs, the runner's standard output. The G474 flash backup is not copied.")
L.append("- `recount/`: the director's recount output and its re-run; the re-run of the registered `recount.py` of this test.")
L.append("- `selftest/`: the fake-host self test. `tools/`: the registered files of this test (judge, common module, recount, host loop, runner, G474 firmware, fake host, development checks, the result sentences written before the run), the director's recount, the chip images, this tool.")
L.append("- `bitstream.sha256`, `built_from.txt`: the bit and its source. `original_files.sha256`: the hash of every original copied.")
L.append("- Check the copies: `LC_ALL=C sha256sum -c files.sha256 | grep -c ': OK'`.")
if rows:
    L.append("- Paths of the work machine are written as `<work>` and `<home>`, other folders of the work disk as `<other work>`, the board's home "
             "as `<board home>`, account@address as `<account>@<address>`, private addresses as `<private address>`, the ST-LINK serial as "
             "`<ST-LINK serial>`, the JTAG cable serial as `<JTAG cable serial>`, one account name as `linux-mini`, except in `registration/`, "
             "which is kept byte for byte so that its time stamp verifies; `redactions.tsv` gives the hash of each file before the change. "
             "A redacted registered file no longer has its registered sha256; `original_files.sha256` keeps the original's.")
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
    "proves": "The submitted RTL (v4, src/ 8c316b21) as an FPGA emulation on the ZCU104, against a host (an STM32G474, our own firmware) "
              "that reads near its own SCK rising edge and draws its bit length and read instant at random, sealed with SHA-256 before the "
              "search: the early end of the window the chip finds follows the hidden read instant one for one, the late end comes late "
              "within the registered limit; two constants fixed beforehand from open settings, the absolute delay not measured.",
    "date": m.group(2)[:4] + "-" + m.group(2)[4:6] + "-" + m.group(2)[6:],
    "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the K3b bit c16c4d8b built from it (built_from.txt)"},
    "artifact": {"kind": "FPGA board run", "bit": bitmd5},
    "result": {"summary": f"KA_JUDGE {verdict} ({vrest}); sealed trials {cnt.group(1)}, unreadable {cnt.group(2)}, settings {sets.group(1)}; "
                          f"early-end slope {slope.group(1)}; read instant from the early end mean |error| {err.group(2)} ns, max {err.group(3)} ns; "
                          f"late end {hit.group(1)} to {hit.group(2)} clocks (limit -2.5 to +4.5); constants c_lo {cst.group(1)}, c_hi {cst.group(2)} clocks; {rtl}"},
    "reproduce": f"run_ka.sh with the registered files (sha256 in registration/{PRE} section 10); "
                 "judge_ka.py --tsv trials.tsv run/run_main/vcp.txt.gz",
    "outside": [],
    "files": {f"{NAME}/{x}": fsha(os.path.join(EV, x)) for x in files},
}
os.makedirs(os.path.join(OUT, "evidence", "receipts"), exist_ok=True)
json.dump(rec, open(os.path.join(OUT, "evidence", "receipts", NAME + ".json"), "w"), indent=1, ensure_ascii=False)
print(f"KA_EVIDENCE_DONE {EV} files {len(files)} redacted {len(rows)} verdict KA_JUDGE {verdict}")
PYEOF
