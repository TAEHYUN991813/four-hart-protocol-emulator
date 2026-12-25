#!/bin/bash
# PS I2C v2 ADD1 보드 시험(고친 자료 생성기, PS I2C0 + iicps 와 칩 eeprom24.pe)의 실행 폴더를 저장소 증거 폴더 모양과 receipt json 으로 옮기는 도구: 판정기 재실행 대조, 등록 해시 표 대조, 판정기를 쓰지 않는 재계산, 개인 문자열 거름, 작은 파일 묶음(tar.xz)
# usage: bash build_ps_i2c_v2_add1_evidence.sh [<run folder ps_i2c_v2_add1_<yyyymmdd>_<hhmm>> [<output dir>]]
#   default run folder: the newest 40_BOARD_EVIDENCE_20261119/ps_i2c_v2_add1_* ; writes <output dir>/evidence/board_ps_i2c_v2_add1_<bit md5 8>_<yyyymmdd>/
#   and <output dir>/evidence/receipts/<same>.json (built in a .partial folder, renamed at the end). Inputs are only read.
# Environment: PS_DIR (test folder), PS_CLAIMS, PS_CORES [7,8,9]
# exit 0 done; 2 refused (input missing, run not finished, judge re-run differs, registered hash differs, output exists);
#      3 a private string remains outside registration/ (the .partial folder is kept for inspection)
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
R=<work>
RUN=${1:-$(ls -d $R/40_BOARD_EVIDENCE_20261119/ps_i2c_v2_add1_2*_[0-9][0-9][0-9][0-9] 2>/dev/null | tail -1)}
OUT=${2:-$HERE}
[ -n "$RUN" ] || { echo "PS_EVIDENCE_REFUSED no run folder"; exit 2; }
exec taskset -c ${PS_CORES:-7,8,9} nice -n 19 python3 -B - "$HERE" "$RUN" "$OUT" <<'PYEOF'
import datetime, hashlib, io, json, os, re, shutil, subprocess, sys, tarfile

HERE, RUN, OUT = sys.argv[1], os.path.abspath(sys.argv[2]), os.path.abspath(sys.argv[3])
SELF = os.path.join(HERE, "build_ps_i2c_v2_add1_evidence.sh")
RECOUNT = os.path.join(HERE, "recount_ps_i2c_v2_add1.py")
R = "<work>"
G = R + "/GATE/v3v4_20261222"
E = R + "/40_BOARD_EVIDENCE_20261119"
P = os.environ.get("PS_DIR", G + "/board_ps_hosts_sub2")
RUNS = [("run", RUN, "i2c_v2_add1_stdout.txt")]
FIRSTRUN = "board_ps_i2c_v2_27f8cb46_20261225"          # the evidence folder of the first run
REG = ["PREREG_ps_i2c_v2_ADD1.md"]                # stamped
MAIN = "PREREG_ps_i2c_v2.md"                     # the registration it adds to (stamped; its copy is in the first run's folder)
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

# ---- 1. inputs, finished run, judge re-run
for n in ["RESULT_lines.txt", "judge.txt", "03_logs/i2c_100k_bm.txt", "03_logs/i2c_400k_bm.txt", "03_logs/c1.txt", "03_logs/c2.txt"]:
    if not isf(os.path.join(RUN, n)):
        refuse(f"{n} missing in {RUN}")
for x in [P + "/" + f for f in REG + [r + ".ots" for r in REG] + [MAIN]] + [P + "/runs/" + so for _, _, so in RUNS] + [RECOUNT]:
    if not isf(x):
        refuse(f"{x} missing")
res = open(RUN + "/RESULT_lines.txt", errors="replace").read()
mm = re.findall(r"^PS_I2C_V2_ADD1_DONE \S+ I2C_ADD1_JUDGE (\w+)$", res, re.M)
if not mm:
    refuse("RESULT_lines.txt has no PS_I2C_V2_ADD1_DONE line (the run did not finish)")
verdict = mm[-1]
rr = {}
x = subprocess.run(PY + [P + "/judge_i2c_v2_add1.py", RUN + "/03_logs"], capture_output=True, text=True)
rr["judge_i2c_v2_add1"] = x.stdout + x.stderr
if x.stdout != open(RUN + "/judge.txt", errors="replace").read():
    refuse("judge_i2c_v2_add1.py re-run differs from judge.txt")
for f in ["run_ps_i2c_v2_add1.sh", "judge_i2c_v2_add1.py", "i2c_pattern.py", "ps_i2c_board_v2_add1.py", "PREREG_ps_i2c_v2_ADD1.md", "PREREG_ps_i2c_v2_ADD1.md.ots"]:
    c = os.path.join(RUN, "05_scripts", f)
    src_ = next(q for q in (os.path.join(P, f), os.path.join(P, "board", f)) if isf(q))
    if not isf(c) or fsha(c) != fsha(src_):
        refuse(f"05_scripts/{f} of the run missing or not the file of {P}")
docs = {f: open(os.path.join(P, f), errors="replace").read() for f in REG}
chk = []
for f, t in docs.items():
    for h, path in re.findall(r"^([0-9a-f]{64})  (\S+)$", t, re.M):
        q = path if path.startswith("/") else os.path.join(P, path)
        chk.append((f, path, h, fsha(q) if isf(q) else "missing"))
for f in REG:
    bad = [(p_, h, g) for g_, p_, h, g in chk if g_ == f and g != h]
    if bad or not any(c[0] == f for c in chk):
        refuse(f"{f} table: {len(bad)} files differ {bad[:3]}")
qf = re.search(re.escape(MAIN) + r"`?\([^)]{0,40}?sha256 `?([0-9a-f]{6,64})", docs[REG[0]])
main_quoted = qf.group(1) if qf else None
if not main_quoted or not fsha(P + "/" + MAIN).startswith(main_quoted):
    refuse(f"PREREG_ps_i2c_v2_ADD1.md does not quote {MAIN} with the sha256 of the file")
bitraw = open(P + "/build/zcu104_demo_strip.bit", "rb").read()
bitmd5 = hashlib.md5(bitraw).hexdigest()
if not open(P + "/build/bit_md5.txt").read().startswith(bitmd5):
    refuse("build/bit_md5.txt does not hold the md5 of the bit")
day = re.search(r"_(\d{8})_\d{4}$", RUN).group(1)
NAME = f"board_ps_i2c_v2_add1_{bitmd5[:8]}_{day}"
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
                 + " (followed by the run: every file must be the same)\n")
        for _, path, h, got in rows_:
            fh.write(f"{'OK  ' if got == h else 'BAD '} {h}  {path}\n")
    fh.write(f"# PREREG_ps_i2c_v2_ADD1.md quotes {MAIN} as sha256 {main_quoted[:16]}...: the same (its copy: evidence/{FIRSTRUN}/registration/)\n")
for fold, src, so in RUNS:
    put_tree(src, fold, fold)
    put(P + "/runs/" + so, fold + "/runner_stdout.txt", "runner stdout")
os.makedirs(os.path.join(PP, "rerun"))
for k, v in rr.items():
    open(os.path.join(PP, "rerun", k + ".txt"), "w").write(v)
rc = subprocess.run([sys.executable, "-I", RECOUNT, RUN], capture_output=True, text=True)
rco = rc.stdout + rc.stderr
if rc.returncode:
    refuse("recount failed: " + rco[-300:])
os.makedirs(os.path.join(PP, "recount"))
open(os.path.join(PP, "recount/recount_out.txt"), "w").write(rco + f"# rc {rc.returncode}\n")
put(RECOUNT, "tools/recount_ps_i2c_v2_add1.py", "this folder")
named = sorted({path for f, path, h, got in chk if not path.startswith("/") and got != "missing"})
extra = ["run_ps_i2c_v2_add1.sh", "ps_common.sh", "judge_i2c_v2_add1.py", "board/i2c_pattern.py", "board/ps_i2c_board_v2_add1.py",
         "board/ps_i2c_board.py", "board/ps_regs_i2c_can.py", "board/images_i2c_can.json", "bm/ps_iic_bm.c", "bm/ps_bm_io.c", "bm/ps_bm_io.h",
         "bm/build_iic.sh", "bm/build/ps_iic_bm"]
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
put(SELF, "tools/build_ps_i2c_v2_add1_evidence.sh", "this tool")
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
    return b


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
arch_n = {}
for d in ["run/05_scripts"]:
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
rc2 = subprocess.run([sys.executable, "-I", RECOUNT, os.path.join(PP, "run")], capture_output=True, text=True)
if rc2.stdout + rc2.stderr != rco:
    refuse("the recount on the evidence copy differs from the recount on the run folder")

# ---- 4. summary


def lines(prefix, text):
    return [l for l in text.split("\n") if l.startswith(prefix)]


def grab(rx, text, default="(not found)", grp=1):
    mm_ = list(re.finditer(rx, text, re.M))
    return mm_[-1].group(grp) if mm_ else default


so = open(P + "/runs/i2c_v2_add1_stdout.txt", errors="replace").read()
L = [f"# {NAME}\n"]
L.append("Addendum 1 of the PS I2C v2 board test. The first run (`evidence/%s`) passed, but its data was one byte value repeated 256 times "
         "(the generator made a new random generator for every byte), so a read from a wrong address would have given the same value and "
         "address mixing could not be seen. This run repeats the same test with a corrected generator that gives distinct values, and a "
         "check that the data can tell address errors apart. Everything else is the first run's: the submitted RTL (v4, `src/` `8c316b21`, "
         f"bit md5 `{bitmd5[:8]}`, an FPGA emulation on the ZCU104, not a chip) runs `firmware/eeprom24.pe` unchanged as a 24LC02B; the host is "
         "the I2C controller of the processing system inside the same device with the vendor's bare-metal driver (embeddedsw `iicps`, "
         "unmodified), in the order of the Linux at24 driver; the bus is inside the programmable logic (EMIO).\n" % FIRSTRUN)
L.append(f"Registered in `registration/PREREG_ps_i2c_v2_ADD1.md` (OpenTimestamps proof of {mtime(P + '/PREREG_ps_i2c_v2_ADD1.md.ots')}); run folder `run/`, "
         f"runner output written {birth(P + '/runs/i2c_v2_add1_stdout.txt')} to {mtime(P + '/runs/i2c_v2_add1_stdout.txt')}.\n")
L.append("## Result\n")
L.append(f"- **`I2C_ADD1_JUDGE {verdict}`** (`run/judge.txt`, made again by this tool byte for byte: `rerun/judge_i2c_v2_add1.txt`).")
for l in lines("100k: ", res) + lines("400k: ", res) + lines("I2C_PG16", res) + lines("I2C_HOLD", res) + lines("CLK ", res):
    L.append(f"- `{l}`")
L.append("\nRecount from the raw files (`evidence/%s/tools/recount_ps_i2c_v2_add1.py`; no judge, no board program, the generator and the pattern "
         "check written out again):\n" % NAME)
for l in rco.strip().split("\n"):
    L.append(f"- {l}")
for l in re.findall(r"^\S+ \S+ GATE_OK .*$", so, re.M):
    L.append(f"- Pin gate: `{l}`")
L.append("\n**Control C2 (SDA held low)**, as in the first run: at the first detect address the PS driver did not return within 2 s and the program's "
         "watchdog cut it (`BM_TIMEOUT`); the driver did NOT return an error. The read that followed failed (`BM_DEAD`). No address answered.")
L.append("\n## What this shows and what it does not\n")
dist = [int(x) for x in re.findall(r"pattern check of fill\(\d+\): (\d+) distinct values", rco)]
L.append(f"- Shown: with data of {min(dist)} to {max(dist)} distinct values whose 25 alias images (each address bit stuck at 0, stuck at 1 or inverted, and a one-page "
         "shift) all differ from it, the I2C controller of the processing system and the vendor's driver (embeddedsw iicps, unmodified) read and wrote "
         "the unchanged `eeprom24.pe` at 100 and 400 kHz with every byte at its address; a 16-byte write wrapped in the 8-byte page, the last 8 bytes "
         "overwriting the first 8.")
L.append("- Not shown: a Linux driver (at24, i2cdetect), an external EEPROM or device, board wiring, pull-ups and rise times, silicon.")
L.append("\n## Files\n")
L.append("- `registration/`: addendum 1 with its OpenTimestamps proof, byte for byte (registration v2, which it adds to, is in the first run's folder); "
         "`registration_check.txt`: its sha256 list against the files at build time.")
L.append("- `run/`: the run folder (result lines, the chip side's lines, the PS driver's logs) and the runner's standard output. "
         "`rerun/`: the judge run again here. `recount/`: the recount's output.")
L.append("- Archives (`tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner`, xz): " + ", ".join(f"`{d}.tar.xz` ({n} files)" for d, n in arch_n.items())
         + " (the scripts the runner copied); beside it, `<name>.tar.xz.sha256` lists its members.")
L.append("- `tools/`: the files named in the addendum, the runner, the judge, the generator and pattern check, the board-side programs, the PS program and "
         "the shim around the vendor driver, the wrapper RTL, the bit gates, this tool. `bitstream.sha256`: the bit (not copied). "
         "`original_files.sha256`: the hash of every original copied.")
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
    "proves": "Addendum to board_ps_i2c_v2_27f8cb46_20261225, whose data was one repeated value: with distinct values that tell address errors "
              "apart, the PS I2C controller in the same device with the vendor's bare-metal driver (embeddedsw iicps, unmodified) reads and writes "
              "eeprom24.pe (v4, src/ 8c316b21, FPGA emulation) at 100 and 400 kHz with every byte at its address, and a 16-byte write wraps in the "
              "8-byte page; a bus inside the FPGA, no external EEPROM, wire or Linux driver.",
    "date": day[:4] + "-" + day[4:6] + "-" + day[6:],
    "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the PS-host bit built from it (tools/build/built_from.txt)"},
    "artifact": {"kind": "FPGA board run", "bit": bitmd5},
    "result": {"summary": f"I2C_ADD1_JUDGE {verdict}; " + "; ".join(lines("100k: I2C_", res) + lines("400k: I2C_", res) + lines("I2C_PG16", res) + lines("I2C_HOLD", res))[:1500]},
    "reproduce": "run_ps_i2c_v2_add1.sh with the registered files (sha256 in registration/PREREG_ps_i2c_v2_ADD1.md section 5); judge_i2c_v2_add1.py run/03_logs",
    "outside": [],
    "files": {f"{NAME}/{x_}": fsha(os.path.join(EV, x_)) for x_ in files},
}
os.makedirs(os.path.join(OUT, "evidence", "receipts"), exist_ok=True)
json.dump(rec, open(os.path.join(OUT, "evidence", "receipts", NAME + ".json"), "w"), indent=1, ensure_ascii=False)
print(f"PS_EVIDENCE_DONE {EV} files {len(files)} redacted {len(rows)} verdict I2C_ADD1_JUDGE {verdict}")
PYEOF
