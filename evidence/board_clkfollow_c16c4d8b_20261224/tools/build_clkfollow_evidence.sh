#!/bin/bash
# clkfollow 보드 실행 폴더를 저장소 증거 폴더(board_k3b_v4_c16c4d8b_20261224 와 같은 모양)와 receipt json 으로 옮기는 도구: 숫자는 판정기 출력과 VCP 원문에서 읽고, registration/ 밖의 사본에서 개인 문자열을 걸러 redactions.tsv 에 남김
# usage: bash build_clkfollow_evidence.sh <run folder 40_BOARD_EVIDENCE_.../clkfollow_*> <output dir> [<runner stdout file>]
#   writes <output dir>/evidence/board_clkfollow_<bit md5 8>_<yyyymmdd>/ and <output dir>/evidence/receipts/<same>.json
#   (built in a .partial folder, renamed at the end). Environment CF_CLAIMS (comma list, e.g. C7) fills "claims".
#   ADD1 (2026-12-24 22:23): when the run holds judge_add1_strict.py, judge_strict.txt is required and re-made too.
#   Earlier attempts go in beside the result (raw text only): CF_FIRST=<run folder of the attempt stopped at the
#   wiring gate> -> run_first_<hhmm>/, CF_DIAG="<diag run> <diag run> ..." -> diag_<hhmm>/ with the sources of
#   diag_echo_1224/ (main_diag*.c, read_diag*.py, run_cf_diag*.sh, runner*_stdout.txt, HYPOTHESIS.md with the second).
#   ADD2 (every period, 22:30): CF_SWEEP=<clkfollow_sweep_* run folder> -> sweep_add2/ (RESULT_lines, judge_sweep.txt and
#   its re-run, logs, the VCP text as vcp.txt.xz with the original's sha256 in vcp.txt.sha256); refused (2) without its
#   CF_BOARD_DONE line or judge_sweep.txt, or when judge_sweep.py on the original text does not give judge_sweep.txt
#   byte for byte. CF_SWEEP_STDOUT (default runner_sweep_stdout.txt of this folder) is its runner's standard output.
#   ADD3 (after the firmware fix, 22:59): CF_FIX=<clkfollow_fix_* run folder> -> fix_add3/ the same way (judge_add3.py,
#   judge_add3.txt, CF_ADD3; CF_FIX_STDOUT default runner_add3_stdout.txt), with chip_add3/ and sim_add3/ of this folder.
#   Notes the director added to the fix run folder (NOTE_*.txt) are copied into fix_add3/; the pin gate runs a note names
#   (<hhmmss>_gate) and the gate.log lines of the run's end are copied from CF_PINGATE (default pin_gate_20261224).
#   With CF_SWEEP the sweep diagnosis (sweep_diag_1224/: model_check.py run again on the sweep's text) goes in sweep_add2/diag/.
# exit 0 done; 2 refused (run incomplete, judge output missing, judge re-run differs, registration differs, output exists);
#      3 a private string remains outside registration/ (the .partial folder is kept for inspection)
# Pinned like every job of this folder: taskset -c ${CF_CORES:-7,8,9} nice -n 19 (fpga-work is shared).
set -u
KR=$(cd "$(dirname "$0")" && pwd)
[ $# -ge 2 ] || { sed -n 3,7p "$0"; exit 2; }
exec taskset -c ${CF_CORES:-7,8,9} nice -n 19 python3 -B - "$KR" "$@" <<'PYEOF'
import datetime, hashlib, json, lzma, os, re, shutil, subprocess, sys

KR, RUN, OUT = sys.argv[1], os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3])
STDOUT = sys.argv[4] if len(sys.argv) > 4 else None
R = "<work>"
BITDIR = R + "/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03"
K3B = R + "/GATE/v3v4_20261222/board_k3b_v4_20261224"
sha = lambda b: hashlib.sha256(b).hexdigest()
fsha = lambda p: sha(open(p, "rb").read())


def refuse(why, rc=2):
    print("CF_EVIDENCE_REFUSED", why)
    sys.exit(rc)


# ---- 1. the run must be complete and the judge output present
need = ["RESULT_lines.txt", "judge.txt", "04_capture_data/vcp.txt"]
for n in need:
    if not os.path.isfile(os.path.join(RUN, n)):
        refuse(f"{n} missing in {RUN}")
res = open(os.path.join(RUN, "RESULT_lines.txt"), errors="replace").read()
jtxt = open(os.path.join(RUN, "judge.txt"), errors="replace").read()
vcp = os.path.join(RUN, "04_capture_data/vcp.txt")
if not re.search(r"^CF_BOARD_DONE ", res, re.M):
    refuse("RESULT_lines.txt has no CF_BOARD_DONE line (the run did not finish)")
mv = re.findall(r"^CF_JUDGE (\w+)(.*)$", jtxt, re.M)
if not mv:
    refuse("judge.txt has no CF_JUDGE line")
verdict, vrest = mv[-1][0], mv[-1][1].strip()
# the judge is run again on the raw VCP text: its output must be the one the runner kept
rerun = subprocess.run([sys.executable, "-B", os.path.join(KR, "judge_board_clkfollow.py"), vcp], capture_output=True, text=True)
if rerun.stdout + rerun.stderr != jtxt:
    refuse("judge re-run on 04_capture_data/vcp.txt differs from judge.txt")
ADD1 = os.path.isfile(os.path.join(RUN, "05_scripts", "judge_add1_strict.py"))
srerun, stxt = None, ""
if ADD1:
    if not os.path.isfile(os.path.join(RUN, "judge_strict.txt")):
        refuse("judge_strict.txt missing (ADD1 run)")
    stxt = open(os.path.join(RUN, "judge_strict.txt"), errors="replace").read()
    if not re.search(r"^CF_STRICT \w+", stxt, re.M):
        refuse("judge_strict.txt has no CF_STRICT line")
    srerun = subprocess.run([sys.executable, "-B", os.path.join(KR, "judge_add1_strict.py"), vcp], capture_output=True, text=True)
    if srerun.stdout + srerun.stderr != stxt:
        refuse("judge_add1_strict.py re-run on 04_capture_data/vcp.txt differs from judge_strict.txt")
for j in ["judge_board_clkfollow.py", "cf_common.py"] + (["judge_add1_strict.py"] if ADD1 else []):
    c = os.path.join(RUN, "05_scripts", j)
    if os.path.isfile(c) and fsha(c) != fsha(os.path.join(KR, j)):
        refuse(f"05_scripts/{j} of the run differs from {j} of this folder (the re-run would use another judge)")
# registration: the stamped files of this folder, and the copy the runner took must be the same bytes
reg = [f for f in ["PREREG_board_clkfollow.md", "PREREG_board_clkfollow.md.ots"] if os.path.isfile(os.path.join(KR, f))]
reg += sorted(f for f in os.listdir(KR) if re.match(r"(SHA256SUMS_board_clkfollow.*\.txt|PREREG_board_clkfollow_ADD\d+\.md)(\.ots)?$", f))
if "PREREG_board_clkfollow.md.ots" not in reg:
    refuse("PREREG_board_clkfollow.md.ots missing (not stamped)")
for f in reg:
    c = os.path.join(RUN, "05_scripts", f)
    if os.path.isfile(c) and fsha(c) != fsha(os.path.join(KR, f)):
        refuse(f"05_scripts/{f} of the run differs from {f} of this folder")

# later registered runs judged by their own judge: (env, folder in the evidence, judge, judge output, verdict tag,
# files of 05_scripts that must be this folder's, runner stdout default)
LATER = [("CF_SWEEP", "sweep_add2", "judge_sweep.py", "judge_sweep.txt", "CF_SWEEP",
          ["judge_sweep.py", "sweep_lists.py", "judge_board_clkfollow.py", "cf_common.py", "PREREG_board_clkfollow_ADD2.md"],
          "runner_sweep_stdout.txt"),
         ("CF_FIX", "fix_add3", "judge_add3.py", "judge_add3.txt", "CF_ADD3",
          ["judge_add3.py", "near_lists.py", "judge_sweep.py", "sweep_lists.py", "judge_board_clkfollow.py", "cf_common.py",
           "PREREG_board_clkfollow_ADD3.md", ("images_board_clkfollow.json", "chip_add3/images_board_clkfollow.json")],
          "runner_add3_stdout.txt")]
later = {}                                 # folder -> dict(src, txt, rerun, tag, judge, out)
for env, fold, judge_py, jout, tag, scripts, sodef in LATER:
    src_ = os.environ.get(env)
    if not src_:
        continue
    for n in ["RESULT_lines.txt", jout, "04_capture_data/vcp.txt"]:
        if not os.path.isfile(os.path.join(src_, n)):
            refuse(f"{fold} run incomplete: {n} missing in {src_}")
    if not re.search(r"^CF_BOARD_DONE ", open(os.path.join(src_, "RESULT_lines.txt"), errors="replace").read(), re.M):
        refuse(f"{fold} run incomplete: RESULT_lines.txt has no CF_BOARD_DONE line")
    txt = open(os.path.join(src_, jout), errors="replace").read()
    if not re.search(rf"^{tag} \w+", txt, re.M):
        refuse(f"{fold} run incomplete: {jout} has no {tag} line")
    for j in scripts:
        a, b = (j, j) if isinstance(j, str) else j
        c = os.path.join(src_, "05_scripts", a)
        if not os.path.isfile(c) or fsha(c) != fsha(os.path.join(KR, b)):
            refuse(f"{fold}: 05_scripts/{a} missing or not {b} of this folder")
    rr = subprocess.run([sys.executable, "-B", os.path.join(KR, judge_py), os.path.join(src_, "04_capture_data/vcp.txt")],
                        capture_output=True, text=True)
    if rr.stdout + rr.stderr != txt:
        refuse(f"{judge_py} re-run on the {fold} vcp.txt differs from {jout}")
    later[fold] = dict(src=src_, txt=txt, rerun=rr.stdout, tag=tag, judge=judge_py, out=jout,
                       so=os.environ.get(env + "_STDOUT", os.path.join(KR, sodef)))
SW = later.get("sweep_add2", {}).get("src")
FIX = later.get("fix_add3", {}).get("src")
swtxt = later.get("sweep_add2", {}).get("txt", "")
fxtxt = later.get("fix_add3", {}).get("txt", "")


m = re.search(r"clkfollow_([0-9a-f]{8})_(\d{8})_\d{4}$", RUN.rstrip("/"))
if not m:
    refuse("run folder name is not clkfollow_<md5 8>_<yyyymmdd>_<hhmm>")
NAME = f"board_clkfollow_{m.group(1)}_{m.group(2)}"
EV = os.path.join(OUT, "evidence", NAME)
if os.path.exists(EV):
    refuse(f"{EV} exists")
P = EV + ".partial"
shutil.rmtree(P, ignore_errors=True)
os.makedirs(P)

# ---- 2. copies (originals hashed before any change)
orig = []                                  # (evidence path, sha256 of the original, original path relative to its root)


def put(src, dst, root_tag):
    d = os.path.join(P, dst)
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(src, d)
    orig.append((dst, fsha(src), root_tag))


for f in reg:
    put(os.path.join(KR, f), "registration/" + f, "registration")
for n in ["RESULT_lines.txt", "judge.txt", "judge_strict.txt", "chip_guard.log"]:
    if os.path.isfile(os.path.join(RUN, n)):
        put(os.path.join(RUN, n), "run/" + n, "run")
for sub in ["03_logs", "04_capture_data"]:
    for f in sorted(os.listdir(os.path.join(RUN, sub))) if os.path.isdir(os.path.join(RUN, sub)) else []:
        if f.endswith((".bin", ".gz", ".xz", ".ila")):   # .ila: Vivado's binary copy of s1_idle.csv      # the G474 flash image is not ours to publish; nothing compressed is written by the runner
            continue
        put(os.path.join(RUN, sub, f), f"run/{sub}/{f}", "run")
if STDOUT:
    put(STDOUT, "run/runner_stdout.txt", "runner stdout")
open(os.path.join(P, "run/judge_rerun.txt"), "w").write(rerun.stdout)
if srerun:
    open(os.path.join(P, "run/judge_strict_rerun.txt"), "w").write(srerun.stdout)
# earlier attempts: raw text only
DG = os.path.join(KR, "diag_echo_1224")
extra = []                                 # (folder, kind, run path, re-made text)
if os.environ.get("CF_FIRST"):
    extra.append(("first", os.environ["CF_FIRST"]))
for d in os.environ.get("CF_DIAG", "").split():
    extra.append(("diag", d))
first_gate, diag_tab = "", {}
for k, (kind, src) in enumerate(extra):
    mm = re.search(r"_(\d{4})/?$", src.rstrip("/") + "/")
    if not mm or not os.path.isfile(os.path.join(src, "RESULT_lines.txt")) or not os.path.isfile(os.path.join(src, "04_capture_data/vcp.txt")):
        refuse(f"{src}: not a run folder with RESULT_lines.txt and 04_capture_data/vcp.txt")
    fold = ("run_first_" if kind == "first" else "diag_") + mm.group(1)
    put(os.path.join(src, "RESULT_lines.txt"), fold + "/RESULT_lines.txt", "run")
    put(os.path.join(src, "04_capture_data/vcp.txt"), fold + "/vcp.txt", "run")
    for f in ["03_logs/g474_regs.log", "03_logs/g474_pins.txt", "03_logs/restore.txt", "03_logs/board_cf_echo.txt"]:
        if os.path.isfile(os.path.join(src, f)):
            put(os.path.join(src, f), fold + "/" + os.path.basename(f), "run")
    if kind == "first":
        g = subprocess.run([sys.executable, "-B", os.path.join(KR, "judge_board_clkfollow.py"), "--gate", "echo",
                            os.path.join(src, "04_capture_data/vcp.txt")], capture_output=True, text=True).stdout
        if g.strip() not in open(os.path.join(src, "RESULT_lines.txt"), errors="replace").read():
            refuse(f"{fold}: the echo gate re-made from vcp.txt is not the one in RESULT_lines.txt")
        open(os.path.join(P, fold, "echo_gate_rerun.txt"), "w").write(g)
        first_gate = (fold, mm.group(1), g)
    else:
        n = 2 if "diag2" in os.path.basename(src.rstrip("/")) else 1
        suf = "2" if n == 2 else ""
        for f in [f"main_diag{suf}.c", f"read_diag{suf}.py", f"run_cf_diag{suf}.sh", f"runner{suf}_stdout.txt"] + (["HYPOTHESIS.md"] if n == 2 else []):
            put(os.path.join(DG, f), fold + "/" + f, "diag_echo_1224")
        t = subprocess.run([sys.executable, "-B", os.path.join(DG, f"read_diag{suf}.py"), os.path.join(src, "04_capture_data/vcp.txt")],
                           capture_output=True, text=True).stdout
        open(os.path.join(P, fold, f"read_diag{suf}.txt"), "w").write(t)
        diag_tab[fold] = (mm.group(1), t)
for fold, d in later.items():
    s_ = d["src"]
    for n in ["RESULT_lines.txt", d["out"], "chip_guard.log"]:
        if os.path.isfile(os.path.join(s_, n)):
            put(os.path.join(s_, n), f"{fold}/{n}", fold + " run")
    for f in sorted(os.listdir(os.path.join(s_, "03_logs"))):
        if not f.endswith((".bin", ".gz", ".xz", ".ila")):
            put(os.path.join(s_, "03_logs", f), f"{fold}/03_logs/{f}", fold + " run")
    if os.path.isfile(os.path.join(s_, "04_capture_data/s1_idle.csv")):
        put(os.path.join(s_, "04_capture_data/s1_idle.csv"), f"{fold}/04_capture_data/s1_idle.csv", fold + " run")
    if os.path.isfile(d["so"]):
        put(d["so"], f"{fold}/runner_stdout.txt", "runner stdout")
    open(os.path.join(P, fold, d["out"].replace(".txt", "_rerun.txt")), "w").write(d["rerun"])
    raw = open(os.path.join(s_, "04_capture_data/vcp.txt"), "rb").read()
    xz = lzma.compress(raw, preset=6)
    if lzma.decompress(xz) != raw:
        refuse(f"xz of the {fold} vcp.txt does not give the original back")
    os.makedirs(os.path.join(P, fold, "04_capture_data"), exist_ok=True)
    open(os.path.join(P, fold, "04_capture_data/vcp.txt.xz"), "wb").write(xz)
    open(os.path.join(P, fold, "04_capture_data/vcp.txt.sha256"), "w").write(f"{sha(raw)}  vcp.txt\n")
    orig.append((f"{fold}/04_capture_data/vcp.txt (as vcp.txt.xz)", sha(raw), fold + " run"))
mc_same = None
if SW:                                     # the diagnosis of the sweep: the estimator model, run again on the sweep's text
    for f in ["model_check.py", "model_check_final.txt", "look_out.py"]:
        put(os.path.join(KR, "sweep_diag_1224", f), "sweep_add2/diag/" + f, "sweep_diag_1224")
    mc = subprocess.run([sys.executable, "-B", os.path.join(KR, "sweep_diag_1224", "model_check.py"),
                         os.path.join(SW, "04_capture_data/vcp.txt")], capture_output=True, text=True).stdout
    open(os.path.join(P, "sweep_add2/diag/model_check_rerun.txt"), "w").write(mc)
    mc_same = mc == open(os.path.join(KR, "sweep_diag_1224", "model_check_final.txt"), errors="replace").read()
def grab(rx, text, default="(not found)"):
    mm = re.findall(rx, text, re.M)
    return mm[-1] if mm else default


pin_note = None
if FIX:
    notes = sorted(f for f in os.listdir(FIX) if re.match(r"NOTE_.*\.txt$", f))
    for f in notes:
        put(os.path.join(FIX, f), "fix_add3/" + f, "fix_add3 run")
    PG = os.environ.get("CF_PINGATE", os.path.join(R, "40_BOARD_EVIDENCE_20261119", "pin_gate_20261224"))
    ntext = "".join(open(os.path.join(FIX, f), errors="replace").read() for f in notes)
    gates_ = sorted(set(re.findall(r"\b(\d{6}_gate)\b", ntext)))
    if notes and os.path.isdir(PG):
        for g_ in gates_:
            for f in ["pd.log", "pu.log"]:
                q = os.path.join(PG, "runs", g_, f)
                if os.path.isfile(q):
                    put(q, f"fix_add3/pin_gate/{g_}/{f}", "pin gate")
        gl = open(os.path.join(PG, "gate.log"), errors="replace").read().split("\n")
        rl = open(os.path.join(FIX, "RESULT_lines.txt"), errors="replace").read()
        t_end = grab(r"^(\d{4}-\d\d-\d\d \d\d:\d\d):\d\d (?:PIN_CHANGED|GATE_OK)", open(later["fix_add3"]["so"], errors="replace").read()) if os.path.isfile(later["fix_add3"]["so"]) else None
        exc = [l for l in gl if re.search(r"action: after clkfollow", l) and t_end and l.startswith(t_end)]
        i_ = max((gl.index(l) for l in exc), default=None)
        if i_ is not None:
            exc = [l for l in gl[gl.index(exc[0]):i_ + 4] if l.strip()]   # the after-lines of this run and the next runner's before-lines
            open(os.path.join(P, "fix_add3/pin_gate/gate_log_excerpt.txt"), "w").write("\n".join(exc) + "\n")
            pc = next((l for l in exc if " PIN_CHANGED " in l and "after clkfollow" in l), None)
            ok = next((l for l in exc if " GATE_OK " in l and "after clkfollow" not in l), None)
            end_ok = None
            for g_ in gates_:
                q = os.path.join(PG, "runs", g_, "pd.log")
                if ok and os.path.isfile(q) and re.search(r"in db9f|in [0-9a-f]{4}", open(q, errors="replace").read()):
                    end_ok = grab(r"Exiting Vivado at \w+ \w+ +\d+ (\d\d:\d\d:\d\d)", open(q, errors="replace").read(), None)
            if pc and ok:
                pin_note = (re.sub(r" key .*", "", pc), ok, end_ok, notes[0])
if FIX:
    for f in sorted(os.listdir(os.path.join(KR, "chip_add3"))):
        if os.path.isfile(os.path.join(KR, "chip_add3", f)):
            put(os.path.join(KR, "chip_add3", f), "fix_add3/chip_add3/" + f, "this folder")
    for root, _, fs in os.walk(os.path.join(KR, "sim_add3")):
        for f in sorted(fs):
            if "__pycache__" in root or "sim_build" in root or "/mod" in root:
                continue
            q = os.path.join(root, f)
            put(q, "fix_add3/sim_add3/" + os.path.relpath(q, os.path.join(KR, "sim_add3")), "this folder")

tools = ["judge_board_clkfollow.py", "cf_common.py", "cf_loop.py", "chip/make_images.py", "chip/cf_echo.pe", "chip/cf_cal.pe",
         "chip/clkfollow_tx_board.pe", "chip/clkfollow_tx_board_ctl.pe", "chip/images_board_clkfollow.json",
         "g474/main_clkfollow.c", "g474/startup.c", "g474/g474.ld", "g474/build_clkfollow.sh",
         "sim/test_board_clkfollow.py", "sim/run_sim.sh", "selftest/fake_g474.py", "selftest/run_selftest.sh",
         "build_clkfollow_evidence.sh"]
if ADD1:
    tools += ["judge_add1_strict.py", "run_clkfollow_board_add1.sh", "g474_add1/main_clkfollow.c", "g474_add1/startup.c", "g474_add1/g474.ld"]
if SW:
    tools += ["run_clkfollow_sweep.sh", "sweep_lists.py", "judge_sweep.py"]
if FIX:
    tools += ["run_clkfollow_add3.sh", "judge_add3.py", "near_lists.py"]
for t in tools:
    put(os.path.join(KR, t), "tools/" + t, "this folder")
put(os.path.join(K3B, "k3b_board.py"), "tools/k3b_board.py", "K3b folder")
for t in ["sim/out/prediction_table.txt", "sim/out/vcp_sim.txt", "sim/out/sim.log"]:
    put(os.path.join(KR, t), "prediction/" + os.path.basename(t), "this folder")
put(os.path.join(KR, "selftest/selftest.out"), "selftest/selftest.out", "this folder")
st = subprocess.run([sys.executable, "-B", os.path.join(KR, "judge_board_clkfollow.py"), "--selftest",
                     os.path.join(KR, "sim/out/vcp_sim.txt")], capture_output=True, text=True)
open(os.path.join(P, "selftest/judge_selftest.txt"), "w").write(st.stdout)
put(os.path.join(BITDIR, "built_from.txt"), "built_from.txt", "bit folder")
with open(os.path.join(P, "bitstream.sha256"), "w") as fh:
    for b in ["zcu104_demo_e3_strip.bit"]:
        raw = open(os.path.join(BITDIR, b), "rb").read()
        fh.write(f"{sha(raw)}  {b}\n{hashlib.md5(raw).hexdigest()}  {b} (md5)\n")
with open(os.path.join(P, "original_files.sha256"), "w") as fh:
    for dst, h, tag in orig:
        fh.write(f"{h}  ./{dst}\n")

# ---- 3. filters (not registration/, not .ots)
ACCT = b"auto" + b"nics"
NBK = b"Think" + b"Pad"                       # host name of the notebook, as redact_private.py (not written whole here)
SUBS = [
    (re.compile(rb"[A-Za-z0-9_.]+-" + NBK + rb"-P14s-Gen-6-AMD"), b"linux-notebook"),
    (re.compile(re.escape(R.encode())), b"<work>"),
    (re.compile(rb"<board home>\b"), b"<board home>"),
    (re.compile(rb"/home/[A-Za-z0-9_.-]+"), b"<home>"),
    (re.compile(rb"\b[A-Za-z0-9_.+-]+@(?:\d{1,3}\.){3}\d{1,3}\b"), b"<account>@<address>"),
    (re.compile(rb"\b[A-Za-z0-9_.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b"), b"<account>@<address>"),
    (re.compile(rb"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b"), b"<private address>"),
    (re.compile(rb"<ST-LINK serial>"), b"<ST-LINK serial>"),
    (re.compile(re.escape(ACCT)), b"linux-mini"),
]
CHECK = [re.compile(p) for p in (rb"/home/[A-Za-z0-9_]", NBK, re.escape(ACCT), rb"@(?:\d{1,3}\.){3}\d{1,3}",
                                 rb"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b")]
rows = []
for root, _, fs in os.walk(P):
    for f in sorted(fs):
        p = os.path.join(root, f); rel = os.path.relpath(p, P)
        if rel.startswith("registration" + os.sep) or f.endswith(".ots"):
            continue
        b = open(p, "rb").read()
        inner = lzma.decompress(b) if f.endswith(".xz") else b
        b2, n = inner, 0
        for rx, new in SUBS:
            b2, k = rx.subn(new, b2); n += k
        if n:
            out_b = lzma.compress(b2, preset=6) if f.endswith(".xz") else b2
            open(p, "wb").write(out_b); rows.append((rel, sha(b), n, sha(out_b)))

# ---- 4. numbers for the README, read from the judge output and the raw text
def grab(rx, text, default="(not found)"):
    mm = re.findall(rx, text, re.M)
    return mm[-1] if mm else default


vtext = open(vcp, errors="replace").read()
ep = [float(x) for x in re.findall(r"^# ([0-9]{9,}\.[0-9]+) ", vtext, re.M)]
t0 = datetime.datetime.fromtimestamp(min(ep)).strftime("%Y-%m-%d %H:%M:%S") if ep else "?"
t1 = datetime.datetime.fromtimestamp(max(ep)).strftime("%Y-%m-%d %H:%M:%S") if ep else "?"
clk = grab(r"^G474 clock: (.*)$", jtxt)
rho = grab(r"^(RHO .*)$", jtxt)
echo = grab(r"^(ECHO latency .*)$", jtxt)
lat = grab(r"^(LAT expected .*)$", jtxt)
echo_ok = len(re.findall(r"^ECHO p \d+: OK", jtxt, re.M)); echo_n = len(re.findall(r"^ECHO p \d+:", jtxt, re.M))
cal_ok = len(re.findall(r"^CAL [0-9.]+: OK", jtxt, re.M)); cal_n = len(re.findall(r"^CAL [0-9.]+:", jtxt, re.M))
main_rows = re.findall(r"^MAIN +(\d+) +([0-9.]+) +([0-9.]+) +(yes|no) +(\d+)/ *(\d+)/ *(\d+)/ *(\d+) +([0-9.]+) \((\d+), ([-+0-9.]+), ([0-9.]+)\) +([-+0-9.]+) \( *([0-9.]+)\) +([-0-9.]+)$", jtxt, re.M)
wrong = re.findall(r"^MAIN_WRONG .*$", jtxt, re.M)
ctl = re.findall(r"^CTL +(\d+) +([0-9.]+) +([0-9.]+) +(yes|no) .*?(EXCEEDS|INSIDE.*|not judged|WRONG.*|unreadable.*)$", jtxt, re.M)
rtl = grab(r"^(RTL_REV 0x[0-9a-f]+)", res)
restore = grab(r"^(G474_RESTORE .*)$", res)
pins = grab(r"^(G474_PINS .*)$", res)
idcl = grab(r"^(CF ID CLK \S+)", res)
stopped = grab(r"^(STOPPED early .*)$", res, "")
gates = re.findall(r"^.*GATE_OK.*$", open(STDOUT, errors="replace").read(), re.M) if STDOUT else []
loops = re.findall(r"^CF_LOOP_END .*$", res, re.M)
sim_v = grab(r"^(CF_JUDGE .*)$", open(os.path.join(KR, "sim/out/prediction_table.txt")).read())
fmt = lambda x: datetime.datetime.fromtimestamp(x).strftime("%Y-%m-%d %H:%M:%S")


def span(path):
    t = open(path, errors="replace").read()
    e = [float(x) for x in re.findall(r"^# ([0-9]{9,}\.[0-9]+) ", t, re.M)]
    return f"{fmt(min(e))} to {fmt(max(e))}" if e else "?"


def last(tag, text):
    v = [l for l in text.rstrip("\n").split("\n") if l.startswith(tag + " ")]
    return v[-1] if v else f"{tag} (no line)"


sv_strict = re.findall(r"^(CF_STRICT .*)$", stxt, re.M)[-1] if ADD1 else ""
sw_strict_worst = grab(r"^(STRICT worst .*)$", stxt, "") if ADD1 else ""
mcf = open(os.path.join(KR, "sweep_diag_1224", "model_check_final.txt"), errors="replace").read() if SW else ""
mc_last = mcf.rstrip("\n").split("\n")[-1] if mcf else ""
L = []
L.append(f"# {NAME}\n")
L.append("The submitted RTL (v4, `src/` `8c316b21`, `RTL_REV` 0x10; an FPGA emulation on the ZCU104, not a chip) running "
         "`firmware/clkfollow_tx.pe` (only `REF` = P2 and `OUT` = P1 changed) reads the period of a reference pulse train with "
         "`pelper`, loads it into its tick generator and answers at that period after the reference stops. The host is an "
         "STM32G474 running our own firmware: TIM2 sends 65 rising edges, TIM3 captures the 64 answer edges; it prints raw "
         "counts and judges nothing. Every step below was registered and stamped before it ran (`registration/`).\n")
L.append("## At a glance\n")
pin_line = ""
if pin_note:
    pc_, ok_, end_, nf_ = pin_note
    pin_line = (f"After the run, the pin check reported `{pc_}`; this was the next runner starting before this one's last check ended, "
                f"not a wiring change; the following check, `{ok_}`" + (f" (its pull-down read ended {end_})" if end_ else "")
                + f", gave the same pins as before the run; see `fix_add3/{nf_}` and `fix_add3/pin_gate/`.")
if FIX:
    L.append(f"- **After the firmware fix (ADD3): `{last('CF_ADD3', fxtxt)}`** (`fix_add3/`)." + (f" {pin_line}" if pin_line else ""))
if SW:
    L.append(f"- **Reached through a DIFFERS:** the sweep of every period (ADD2) gave `{last('CF_SWEEP', swtxt)}` (`sweep_add2/`). "
             + (f"The estimator model accounts for the outside bursts: `{mc_last}` (`sweep_add2/diag/`)." if mc_last else ""))
L.append(f"- The registered run (ADD1): `CF_JUDGE {verdict}` ({vrest})" + (f"; stricter check `{sv_strict}`" if sv_strict else "") + " (`run/`).")
if first_gate:
    L.append(f"- The first attempt ({first_gate[1][:2]}:{first_gate[1][2:]}) stopped at the wiring gate; the cause was the G474 program, not the chip (`{first_gate[0]}/`, `diag_*/`).")
if not FIX:
    L.append("- ADD3 (after the fix): not included in this build.")
L.append("\nThe sections follow the order of the work: first attempt, diagnostics, registered run, sweep, cause, fix.\n")
# 1, 2
if first_gate:
    fold, hm, g = first_gate
    L.append(f"## 1. First attempt ({hm[:2]}:{hm[2:]}): stopped at the wiring gate\n")
    L.append(f"The first run (`{fold}/`) stopped at the wiring gate, before any measurement, as the registration requires. "
             "The gate, made again by this tool from its VCP text (`echo_gate_rerun.txt`):\n")
    L += [f"    {l}" for l in g.strip().split("\n")]
    L.append("\nThe chip echoed one pulse more than the 65 the host meant to send. The cause was in the G474 program, not in the chip: "
             "the TIM2 counter value written right after the update-generation bit (UG) was cleared to 0 by UG's later re-initialization, "
             "so the first pulse went out early and 66 pulses were sent.\n")
    L.append("## 2. Diagnostics\n")
    L.append("Hypothesis written before the second diagnostic: `diag_2219/HYPOTHESIS.md`. Raw text and the sources of the diagnostic programs are beside each table.\n")
    for fold, (hm, t) in sorted(diag_tab.items()):
        nm = [x for x in os.listdir(os.path.join(P, fold)) if x.startswith("read_diag") and x.endswith(".txt")][0]
        L.append(f"`{fold}/` ({hm[:2]}:{hm[2:]}), table made again by this tool from its VCP text (`{nm}`):\n")
        L += [f"    {l}" for l in t.rstrip().split("\n")]
        L.append("")
    L.append("The fixed G474 program (`tools/g474_add1/main_clkfollow.c`: wait for UG's update, then write and read back the counter), "
             "its runner and a stricter check were registered in `registration/PREREG_board_clkfollow_ADD1.md` and the run was repeated; "
             "the registered judge, the bound and the images did not change. `tools/g474/main_clkfollow.c` is the program of the first attempt.\n")
# 3
L.append(f"## 3. Registered run (ADD1): `CF_JUDGE {verdict}`\n")
L.append(f"**`CF_JUDGE {verdict}`** ({vrest})." + (f" Stricter check of ADD1 (each edge against the first edge of its own direction, "
         f"no A_RF allowance): **`{sv_strict}`**" + (f"; {sw_strict_worst}" if sw_strict_worst else "") + "." if sv_strict else "") + "\n")
if stopped:
    L.append(f"- {stopped}\n")
L.append("Every number below is read by `tools/build_clkfollow_evidence.sh` from `run/judge.txt` (the judge's output, which the "
         "tool reproduced from `run/04_capture_data/vcp.txt`: `run/judge_rerun.txt`) and `run/RESULT_lines.txt`.\n")
L.append(f"- Run: {t0} to {t1} (first and last command in the VCP text). G474 clock: {clk}; {idcl}.")
L.append(f"- Wiring gate (echo image): {echo_ok} of {echo_n} bursts OK. {echo}. {lat}.")
L.append(f"- Clock ratio (cal image): {cal_ok} of {cal_n} sets OK. {rho}.")
L.append(f"- {pins}" if pins != "(not found)" else "- G474 pins: (not found)")
L.append(f"- {rtl}; {restore}.")
for g_ in gates:
    L.append(f"- Pin gate: `{g_.strip()}`")
L.append("\nMAIN (d_i = (e_j - e_0) - (i - 2) p, bound (i - 2) eps + 2 + 1 tick + A_RF on falling edges; clocks):\n")
L.append("| p (ticks) | P (clocks) | fraction | near an integer | ok / outside / wrong / unreadable | worst \\|d\\|/bound (i, d, bound) | ppm (bound) | latency (clocks, not judged) |")
L.append("|---|---|---|---|---|---|---|---|")
for r in main_rows:
    L.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} / {r[5]} / {r[6]} / {r[7]} | {r[8]} ({r[9]}, {r[10]}, {r[11]}) | {r[12]} ({r[13]}) | {r[14]} |")
if wrong:
    L.append("\nBursts outside the bound or wrong (first 20, from the judge):\n")
    L += [f"- `{w}`" for w in wrong]
cj = [c for c in ctl if c[3] == "yes"]
L.append(f"\nCTL (k = 0): {len(ctl)} bursts, {len(cj)} judged (fraction 0.20 to 0.85), "
         f"{sum(1 for c in cj if c[4] == 'EXCEEDS')} of them outside the bound as required; per burst in `run/judge.txt`.\n")
L.append(f"Prediction (simulation of the same images, `prediction/prediction_table.txt`): `{sim_v}`.\n")
L.append("Commands answered:\n")
L += [f"- `{l}`" for l in loops]
# 4, 5
if SW:
    swl = swtxt.rstrip("\n").split("\n")
    L.append(f"\n## 4. Every period (ADD2): `{last('CF_SWEEP', swtxt).split()[1]}`\n")
    L.append("Registered in `registration/PREREG_board_clkfollow_ADD2.md` before the run: every whole number of G474 "
             "ticks from 107 to 10,079 (37 to 3500 clocks), three passes in shuffled order, the k = 0 control at 1,000 periods; "
             "the same images and bit, the ADD1 G474 program. Judged by `tools/judge_sweep.py` (the registered rule of "
             "`judge_board_clkfollow.py` and the ADD1 strict rule per burst); this tool ran it again on the original VCP text "
             "and got `sweep_add2/judge_sweep.txt` byte for byte (`judge_sweep_rerun.txt`).\n")
    L.append(f"**`{last('CF_SWEEP', swtxt)}`**\n")
    L.append(f"- Run: {span(os.path.join(SW, '04_capture_data/vcp.txt'))} (first and last command in the VCP text).")
    L += [f"- {l}" for l in swl if l.startswith(("RHO ", "SWEEP bursts", "SWEEP worst", "SWEEP periods without"))]
    cnt = {k: sum(1 for l in swl if l.startswith(k + " ")) for k in ("SWEEP_WRONG", "SWEEP_OUT", "SWEEP_STRICT_OUT", "SWEEP_CTL_INSIDE")}
    L.append("- Listed bursts: " + ", ".join(f"{k} {v}" for k, v in cnt.items()) + " (the judge lists at most the first of each kind it meets; counts are in the verdict line).")
    lst = [l for l in swl if l.startswith(tuple(cnt))]
    if lst:
        L.append("\nFirst 20 listed bursts (from the judge):\n")
        L += [f"- `{l}`" for l in lst[:20]]
    L.append(f"\n- `{grab(r'^(CF_BOARD_DONE .*)$', open(os.path.join(SW, 'RESULT_lines.txt'), errors='replace').read())}`")
    L.append("- The VCP text is `sweep_add2/04_capture_data/vcp.txt.xz`; `vcp.txt.sha256` is the hash of the decompressed original.\n")
    L.append("## 5. Cause of the ADD2 outside bursts\n")
    L.append("`pelsel` does not clear the period estimate; only a soft reset does (`src/pe_pel.v`). The firmware answers, goes back "
             "to its start and waits for the next burst: the first edge of the next burst is a long interval (the estimate is kept), and "
             "the second edge starts a new estimate only when the new period is outside -8 to +7 clocks of the old one. A new period "
             "close to the previous one is followed with the gain of 1/16 from the old estimate, which can stay more than 1/16 clock "
             "off after 38 updates. The registered run had been ordered so that neighbouring bursts differ by 352 clocks or more for "
             "this reason (PREREG 2.4); the sweep's shuffled order put close periods next to each other.\n")
    L.append("`sweep_add2/diag/model_check.py` runs the RTL's integer update over the intervals of each burst, starting from the "
             "previous burst's estimate, and compares the period error it predicts with the measured one. Its output "
             + ("(made again by this tool from the sweep's VCP text, `model_check_rerun.txt`, the same as `model_check_final.txt`)" if mc_same
                else "(`model_check_final.txt`; this tool's re-run `model_check_rerun.txt` is NOT the same: see both)") + ", last lines:\n")
    L += [f"    {l}" for l in mcf.rstrip("\n").split("\n")[-3:]]
    L.append("")
else:
    L.append("\n## 4. Every period (ADD2): not included in this build\n")
# 6
if FIX:
    fl = fxtxt.rstrip("\n").split("\n")
    L.append(f"## 6. After the fix (ADD3): `{last('CF_ADD3', fxtxt).split()[1]}`\n")
    L.append("Registered in `registration/PREREG_board_clkfollow_ADD3.md` before the run: the corrected firmware (images in "
             "`fix_add3/chip_add3/`, simulation in `fix_add3/sim_add3/`), the same sweep, the close-period pairs of "
             "`tools/near_lists.py`, and the first firmware as the control on the same pairs. Judged by `tools/judge_add3.py`; this "
             "tool ran it again on the original VCP text and got `fix_add3/judge_add3.txt` byte for byte (`judge_add3_rerun.txt`).\n")
    L.append(f"**`{last('CF_ADD3', fxtxt)}`**\n")
    L.append(f"- Run: {span(os.path.join(FIX, '04_capture_data/vcp.txt'))} (first and last command in the VCP text).")
    L += [f"- {l}" for l in fl if l.startswith(("RHO ", "SWEEP bursts", "SWEEP worst", "SWEEP periods without", "CF_SWEEP ", "NEAR bursts"))]
    steps = [l for l in fl if l.startswith("STEP ")]
    if steps:
        L.append("\nBy step between the two periods of a pair (from the judge):\n")
        L += [f"    {l}" for l in steps]
    cnt = {k: sum(1 for l in fl if l.startswith(k + " ")) for k in ("SWEEP_WRONG", "SWEEP_OUT", "SWEEP_STRICT_OUT", "SWEEP_CTL_INSIDE", "NEAR_OUT", "OLD_INSIDE")}
    L.append("\n- Listed bursts: " + ", ".join(f"{k} {v}" for k, v in cnt.items()) + ".")
    lst = [l for l in fl if l.startswith(tuple(cnt))]
    if lst:
        L.append("\nFirst 20 listed bursts (from the judge):\n")
        L += [f"- `{l}`" for l in lst[:20]]
    L.append(f"\n- `{grab(r'^(CF_BOARD_DONE .*)$', open(os.path.join(FIX, 'RESULT_lines.txt'), errors='replace').read())}`")
    L.append("- The VCP text is `fix_add3/04_capture_data/vcp.txt.xz`; `vcp.txt.sha256` is the hash of the decompressed original.")
    if pin_line:
        L.append("- " + pin_line)
else:
    L.append("## 6. After the fix (ADD3): not included in this build\n")
L.append("\n## What it shows and what it does not\n")
L.append("- The FPGA emulation of the submitted RTL, not a chip; one board, one host, one wiring, one room temperature.")
if SW:
    L.append(f"- Periods: the 24 of the registered run, and every whole number of G474 ticks from 107 to 10079 (37 to 3500 clocks): "
             f"with the first firmware `{last('CF_SWEEP', swtxt).split()[1]}` (ADD2)" + (f", after the fix `{last('CF_ADD3', fxtxt).split()[1]}` (ADD3)" if FIX else "")
             + ". Not measured: periods that are not a whole number of ticks, duty cycles other than 50 %, a reference whose period changes.")
else:
    L.append("- A fixed-period reference with 50 % duty, periods 37 to 3500 clocks; drift, other duties and other periods are not tested.")
L.append("- The firmware reads the period once per burst: the result says the read is within 1/16 clock per period, nothing about following a moving reference.")
L.append("- The G474 is our own firmware; no unmodified vendor host.")
L.append("\n## Files\n")
L.append("- `registration/`: the registration, its addenda (ADD1, ADD2, ADD3 as present), the hash list and their OpenTimestamps proofs, byte for byte.")
L.append("- `run/`: the registered run (ADD1): result lines, the judges' outputs and their re-runs, the VCP text, the board and G474 logs; "
         "the G474 flash backup is not copied. `original_files.sha256` has the hash of every original.")
if extra:
    L.append("- `run_first_*/`, `diag_*/`: the first attempt and the diagnostics (result lines, VCP text, G474 and board logs, diagnostic sources).")
if SW:
    L.append("- `sweep_add2/`: the sweep (ADD2): result lines, the sweep judge's output and its re-run, logs, the VCP text (xz); `diag/`: the estimator model and its output.")
if FIX:
    L.append("- `fix_add3/`: the re-test after the fix (ADD3): the same kinds of files, the corrected images (`chip_add3/`) and their simulation (`sim_add3/`).")
L.append("- `prediction/`, `selftest/`: the simulation's text and table of the registered run, the self tests (`selftest/judge_selftest.txt` made again by this tool).")
L.append("- `tools/`: the judges, the host loop, the chip images and their builder, the G474 programs (`g474/` first attempt, `g474_add1/` after the G474 fix), "
         "the runners of ADD1, ADD2, ADD3 (addresses filtered), the simulation, the fake G474 and this tool.")
L.append("- `bitstream.sha256`, `built_from.txt`: the bit (md5 `c16c4d8b…`) and its source.")
L.append("- Check the copies: `LC_ALL=C sha256sum -c files.sha256 | grep -c ': OK'` (LC_ALL=C: other locales print another word for OK).")
if rows:
    L.append("- Paths of the work machine are written as `<work>` and `<home>`, the board's home as `<board home>`, account@address as "
             "`<account>@<address>`, private addresses as `<private address>`, the ST-LINK serial as `<ST-LINK serial>`, one account "
             "name as `linux-mini`, except in `registration/`, which is kept byte for byte so that its time stamps verify; "
             "`redactions.tsv` gives the hash of each file before the change.")

rb_ = ("\n".join(L) + "\n").encode("utf-8")
for rx, new in SUBS:                       # lines quoted from the logs (e.g. CF_BOARD_DONE with the run path) get the same filters
    rb_ = rx.sub(new, rb_)
open(os.path.join(P, "README.md"), "wb").write(rb_)
if rows:
    with open(os.path.join(P, "redactions.tsv"), "w") as fh:
        fh.write("file\tsha256_before\treplacements\tsha256_after\n")
        for r in rows:
            fh.write("%s\t%s\t%d\t%s\n" % r)

# ---- 5. nothing private left outside registration/
left = []
for root, _, fs in os.walk(P):
    for f in sorted(fs):
        p = os.path.join(root, f); rel = os.path.relpath(p, P)
        if rel.startswith("registration" + os.sep) or f.endswith(".ots"):
            continue
        b = open(p, "rb").read()
        if f.endswith(".xz"):
            b = lzma.decompress(b)
        for rx in CHECK:
            for mm in rx.finditer(b):
                left.append(f"{rel}: {mm.group(0)[:40]!r}")
if left:
    for l in left[:20]:
        print("PRIVATE_LEFT", l)
    refuse(f"{len(left)} private strings remain outside registration/ (kept {P})", 3)

# ---- 6. hash list, receipt, rename
files = []
for root, _, fs in os.walk(P):
    for f in sorted(fs):
        files.append(os.path.relpath(os.path.join(root, f), P))
files = sorted(x for x in files if x != "files.sha256")
with open(os.path.join(P, "files.sha256"), "w") as fh:
    for x in files:
        fh.write(f"{fsha(os.path.join(P, x))}  ./{x}\n")
files.append("files.sha256")
os.rename(P, EV)
nmain = sum(int(r[4]) + int(r[5]) + int(r[6]) for r in main_rows)
rec = {
    "run": NAME,
    "claims": [c for c in os.environ.get("CF_CLAIMS", "").split(",") if c],
    "proves": "The submitted RTL (v4, src/ 8c316b21) as an FPGA emulation on the ZCU104 reads the period of a host's reference "
              "pulse train with pelper, loads it into its tick generator and answers at that period for 64 periods after the "
              "reference stops; an STM32G474 (our own firmware) times both with one timer, and the k = 0 control drifts out of "
              "the registered bound.",
    "date": m.group(2)[:4] + "-" + m.group(2)[4:6] + "-" + m.group(2)[6:],
    "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the K3b bit c16c4d8b built from it (built_from.txt)"},
    "artifact": {"kind": "FPGA board run", "bit": open(os.path.join(EV, "bitstream.sha256")).read().split("\n")[1].split()[0]},
    "result": {"summary": f"CF_JUDGE {verdict} ({vrest}); " + (re.findall(r"^(CF_STRICT [A-Z_]+)", stxt, re.M)[-1] + "; " if ADD1 else "") + ("sweep (ADD2): " + [l for l in swtxt.split("\n") if l.startswith("CF_SWEEP ")][-1] + "; " if SW else "") + ("after the fix (ADD3): " + [l for l in fxtxt.split("\n") if l.startswith("CF_ADD3 ")][-1] + "; " if FIX else "") + f"{len(main_rows)} periods, {nmain} judged MAIN bursts; "
                          f"echo {echo_ok}/{echo_n}, cal {cal_ok}/{cal_n}; {rtl}"},
    "reproduce": ("run_clkfollow_board_add1.sh" if ADD1 else "run_clkfollow_board.sh") + " with the registered files (hashes in registration/PREREG_board_clkfollow.md" + (" and PREREG_board_clkfollow_ADD1.md)" if ADD1 else ")") + ("; run_clkfollow_sweep.sh with PREREG_board_clkfollow_ADD2.md for sweep_add2/" if SW else "") + ("; run_clkfollow_add3.sh with PREREG_board_clkfollow_ADD3.md for fix_add3/" if FIX else ""),
    "outside": [],
    "files": {f"{NAME}/{x}": fsha(os.path.join(EV, x)) for x in files},
}
os.makedirs(os.path.join(OUT, "evidence", "receipts"), exist_ok=True)
json.dump(rec, open(os.path.join(OUT, "evidence", "receipts", NAME + ".json"), "w"), indent=1, ensure_ascii=False)
print(f"CF_EVIDENCE_DONE {EV} files {len(files)} redacted {len(rows)} verdict CF_JUDGE {verdict}")
PYEOF
