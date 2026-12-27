#!/usr/bin/env python3
# 보드에 달린 완제품 부품(FT4232H, M24C08, INA226, TCA6416A, TCA9548A)과 칩의 통신 시험의 실행 폴더(I2C, UART)·등록 문서로 저장소의 증거 폴더, receipt, evidence/README.md 의 표 한 줄을 만드는 도구(EEPROM 내용은 넣지 않고 해시만, 개인 정보를 가리고 판정기를 다시 돌림)
"""usage: build_evidence_parts.py <repository> [i2c=<run folder>] [uart=<run folder>] [devs=<development folders, joined by commas>] [kit=<folder with PREREG_parts.md and its .ots>]

Run folders are those of board_parts_director_20261227/run_parts.sh: 40_BOARD_EVIDENCE_20261119/parts_<i2c|uart>_<bit md5>_<YYYYmmdd_HHMM>.
A part that is not given, or whose run stopped before the judge (no judge.txt), is told as "not run" or "stopped"; the folder is made all the same.
The EEPROM image (04_capture_data/raw.jsonl) is not copied: raw_public.jsonl has every field but the EEPROM bytes, which become their SHA-256 and counts.
The judge of I2C is run again on the original raw.jsonl (outside the repository); the one of UART on the copy. Name: board_parts_8c316b21_<day of the first run>.
Stops with REFUSED (exit 7, the folder removed) if any file still holds EEPROM bytes, the board number of the serial port or an address.
Last line: EVIDENCE_DONE <name> ..."""
import datetime, gzip, hashlib, json, os, re, shutil, subprocess, sys

a = [x for x in sys.argv[1:] if "=" not in x]; opt = dict(x.split("=", 1) for x in sys.argv[1:] if "=" in x)
if len(a) < 1 or not (opt.get("i2c") or opt.get("uart")):
    sys.exit(__doc__)
repo = os.path.abspath(a[0])
RUN = {p: opt[p].rstrip("/") for p in ("i2c", "uart") if opt.get(p)}
devs = [x.rstrip("/") for x in opt.get("devs", "").split(",") if x]
J = "<work>/"; G = J + "GATE/v3v4_20261222/"
KIT = opt.get("kit", G + "board_parts_director_20261227").rstrip("/"); H = os.path.dirname(os.path.abspath(__file__)); PRE = "PREREG_parts.md"
OB = J + "02_FPGA_BUILD/zcu104_demo_v4parts_8c316b21_y03_20261227"
PAT_RUN = re.compile(r"parts_(i2c|uart)_([0-9a-f]{8})_(\d{8})_\d{4}$")
for p, r in RUN.items():
    m_ = PAT_RUN.search(os.path.basename(r))
    if not m_ or m_.group(1) != p:
        sys.exit(f"the {p} run folder is not named parts_{p}_<bit md5>_<YYYYmmdd_HHMM>: {r}")
DAY = min(PAT_RUN.search(os.path.basename(r)).group(3) for r in RUN.values())
NAME = "board_parts_8c316b21_" + DAY; EV = f"{repo}/evidence/{NAME}"
if os.path.exists(EV):
    shutil.rmtree(EV)
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read()
SUBS = [(re.compile(rb"<board home>"), b"<board home>"), (re.compile(rb"(xilinx_tcf/Xilinx/)[0-9A-Z]+"), rb"\1<JTAG cable serial>"), (re.compile(rb"xilinx@[0-9.]+"), b"<board>"),
        (re.compile(rb"<bench PC>"), b"<bench PC>"), (re.compile(rb"<work>"), b"<work>"), (re.compile(rb"<home>\b"), b"<home>"),
        (re.compile(rb"(ST-?LINK SN\s*:\s*|/usb-[^ ]*_|STLINK-V3_|\bSN=|sn=)[0-9A-F]{16,}"), rb"\1<ST-LINK serial>"),
        (re.compile(rb"(JTAG\+3Serial_)[0-9A-Za-z]+"), rb"\1<board number>"), (re.compile(rb"\b[0-9a-fA-F]{128,}\b"), b"<long hex not published>"),
        (re.compile(rb"(?<![0-9.])(10\.\d{1,3}|192\.168|172\.(1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?![0-9.])"), b"<address>")]
# the board number in the name of the serial port of run_parts.sh (five digits), wherever it stands
BOARDNO = sorted({x for q in [KIT + "/run_parts.sh"] + [r + "/05_scripts/run_parts.sh" for r in list(RUN.values()) + devs] if os.path.exists(q) for x in re.findall(r"JTAG\+3Serial_(\d{5})", open(q, errors="replace").read())})
SUBS += [(re.compile(rb"(?<!\d)" + x.encode() + rb"(?!\d)"), b"<board number>") for x in BOARDNO]
LIMIT = 1_000_000
orig, red = [], []


def put(src, dst, data=None):
    b = data if data is not None else rd(src); c, n = b, 0
    if not dst.startswith("registration/"):
        for p, r in SUBS: c, k = p.subn(r, c); n += k
    os.makedirs(os.path.dirname(f"{EV}/{dst}"), exist_ok=True); orig.append(f"{sha(b)}  ./{dst}")
    if n: red.append(f"{dst}\t{sha(b)}\t{n}\t{sha(c)}")
    if len(c) > LIMIT:
        dst += ".gz"; c = gzip.compress(c, 9, mtime=0)
    open(f"{EV}/{dst}", "wb").write(c)


def public(raw):
    """raw.jsonl without the EEPROM bytes: each "ee" becomes its SHA-256, its length and the bytes that are not 0xff"""
    def walk(x):
        if isinstance(x, dict):
            return {k: ({"sha256": sha(bytes.fromhex(v)), "bytes": len(v) // 2, "not_ff": sum(c != 0xFF for c in bytes.fromhex(v))} if k == "ee" and isinstance(v, str) else walk(v)) for k, v in x.items()}
        return [walk(v) for v in x] if isinstance(x, list) else x
    return "".join(json.dumps(walk(json.loads(l)), sort_keys=True) + "\n" for l in raw.decode().split("\n") if l.strip()).encode()


def folder(base, dst):
    for f in ("RESULT_lines.txt", "judge.txt", "chip_guard.log", "plan.tsv"):
        if os.path.exists(f"{base}/{f}"): put(f"{base}/{f}", f"{dst}/{f}")
    for sub in ("03_logs", "run_main", "04_capture_data", "05_scripts"):
        for f in sorted(os.listdir(f"{base}/{sub}")) if os.path.isdir(f"{base}/{sub}") else ():
            q = f"{base}/{sub}/{f}"
            if not os.path.isfile(q):
                continue
            if f == "raw.jsonl":
                orig.append(f"{sha(rd(q))}  ./{dst}/{sub}/{f}   (the raw data with the EEPROM image: not copied; raw_public.jsonl has it without the EEPROM bytes)")
                put(None, f"{dst}/{sub}/raw_public.jsonl", public(rd(q))); continue
            if f.endswith((".ila", ".bit")):
                orig.append(f"{sha(rd(q))}  ./{dst}/{sub}/{f}   (not copied)"); continue
            put(q, f"{dst}/{sub}/{f}")


for f in (PRE, PRE + ".ots"):
    if os.path.exists(f"{KIT}/{f}"): put(f"{KIT}/{f}", "registration/" + f)
STAMPED = os.path.exists(f"{KIT}/{PRE}.ots")
for p, r in RUN.items(): folder(r, "run_" + p)
for d in devs: folder(d, "development/" + os.path.basename(d).replace("FAKE_", ""))
put(H + "/build_evidence_parts.py", "tools/build_evidence_parts.py")
BITS = {}
for p, r in RUN.items():
    md5 = PAT_RUN.search(os.path.basename(r)).group(2)
    for cand in sorted(x for x in (f"{OB}/{p}/{y}" for y in os.listdir(f"{OB}/{p}")) if x.endswith("_strip.bit")) if os.path.isdir(f"{OB}/{p}") else ():
        if hashlib.md5(rd(cand)).hexdigest().startswith(md5): BITS[p] = cand
    assert p in BITS, f"no bit with md5 {md5} in {OB}/{p}"
open(EV + "/bitstream.sha256", "w").write("".join(f"{sha(rd(b))}  {p}/{os.path.basename(b)}\n{hashlib.md5(rd(b)).hexdigest()}  {p}/{os.path.basename(b)} (md5)\n" for p, b in BITS.items()))

# the judge once more
os.makedirs(EV + "/rerun")
JOUT, SAME, STATE = {}, {}, {}
for p, r in RUN.items():
    jf = f"{r}/05_scripts/judge_parts.py"
    if p == "i2c":
        win = 20
        args = ["i2c", f"{r}/04_capture_data/raw.jsonl", str(win)] if os.path.exists(f"{r}/04_capture_data/raw.jsonl") else None
    else:
        args = ["uart", f"{EV}/run_uart"]
    JOUT[p] = subprocess.run([sys.executable, "-B", jf] + args, capture_output=True, text=True, cwd=r).stdout if args and os.path.exists(jf) else ""
    open(f"{EV}/rerun/judge_{p}.txt", "w").write(JOUT[p])
    orig_j = open(f"{r}/judge.txt").read() if os.path.exists(f"{r}/judge.txt") else None
    SAME[p] = orig_j is not None and orig_j == JOUT[p]
    v = (re.search(rf"^PARTS_JUDGE {p} (PASS|FAIL)$", orig_j or "", re.M) or re.search("()", "")).group(1)
    STATE[p] = v or ("stopped" if os.path.exists(f"{r}/RESULT_lines.txt") else "not run")
for p in ("i2c", "uart"):
    STATE.setdefault(p, "not run")
open(EV + "/rerun/same.txt", "w").write("".join(f"{p}: {'yes, the same lines as' if SAME.get(p) else 'NO, other lines than (or no)'} run_{p}/judge.txt" + (" (run on the original raw.jsonl, which is not published)" if p == "i2c" else " (run on this copy)") + "\n" for p in RUN))

# registration table against the files that ran (05_scripts, flat) and the bits
tab = re.findall(r"^\| (\S+) \| ([0-9a-f]{64}) \|$", open(f"{KIT}/{PRE}", encoding="utf8").read(), re.M) if os.path.exists(f"{KIT}/{PRE}") else []
out, ok = [], 0
for n, h in tab:
    if n.endswith(".bit"):
        q = J + n
        got = sha(rd(q)) if os.path.exists(q) else ""
    else:
        got = ""
        for r in RUN.values():
            q = f"{r}/05_scripts/{os.path.basename(n)}"
            if os.path.exists(q): got = sha(rd(q)); break
    good = got == h; ok += good; out.append(f"{'OK ' if good else 'BAD'} {h}  {n}")
open(EV + "/registration_check.txt", "w").write(f"# {ok} of {len(tab)} files of the registration are the ones that ran; stamped {'yes' if STAMPED else 'NO'}\n" + "\n".join(out) + f"\nstamped {'yes' if STAMPED else 'NO'}\n")
open(EV + "/original_files.sha256", "w").write("\n".join(sorted(orig, key=lambda x: x[66:])) + "\n"); open(EV + "/redactions.tsv", "w").write("file\tsha256_before\treplacements\tsha256_after\n" + "\n".join(red) + "\n")

# the text: every number comes from the judge's lines
RES = {p: open(f"{r}/RESULT_lines.txt", errors="replace").read() if os.path.exists(f"{r}/RESULT_lines.txt") else "" for p, r in RUN.items()}
RTL = {p: (re.search(r"^RTL_REV (0x[0-9a-f]+)", t, re.M) or re.search("()", "")).group(1) or "none" for p, t in RES.items()}
STOPLINE = {p: (re.search(r"^PARTS_STOP (.*)$", t, re.M) or re.search("()", "")).group(1) for p, t in RES.items()}
for p in RUN:
    if STATE[p] == "PASS" and RTL[p] != "0x10":
        STATE[p] = "FAIL"
ANS = {"PASS": "yes", "FAIL": "no", "stopped": "not told: the run stopped", "not run": "not told: not run"}
pre = open(f"{KIT}/{PRE}", encoding="utf8").read() if os.path.exists(f"{KIT}/{PRE}") else ""
part = lambda h: pre.split(h)[1].split("\n## ")[0].strip() if h in pre else ""
jl = lambda p: "\n".join(x for x in JOUT.get(p, "").split("\n") if x.strip())
stamp = datetime.datetime.fromtimestamp(os.stat(f"{KIT}/{PRE}.ots").st_mtime).strftime("%H:%M:%S on %Y-%m-%d") if STAMPED else "**not stamped**"
open(EV + "/summary.md", "w", encoding="utf8").write(f"""# {NAME}

{part("## The question")}

**The answer.** I2C (EEPROM, power monitor, port expander, switch): {ANS[STATE['i2c']]}. UART (the FT4232H and the Linux driver of the PC): {ANS[STATE['uart']]}.

**Result:** `PARTS_JUDGE i2c {STATE['i2c']}`, `PARTS_JUDGE uart {STATE['uart']}`. The circuit reported `RTL_REV {RTL.get('i2c', '-')}` (I2C bit) and `RTL_REV {RTL.get('uart', '-')}` (UART bit). The chip is the submitted design in an FPGA, not silicon.
{''.join(f"{chr(10)}The {p.upper()} run stopped: `{STOPLINE[p]}`. Its logs are in `run_{p}/`; nothing of it is judged.{chr(10)}" for p in RUN if STATE[p] == 'stopped')}
## I2C, the judge's lines

```
{jl('i2c') or 'no judge lines'}
```

## UART, the judge's lines

```
{jl('uart') or 'no judge lines'}
```

## What it cannot show

{part("## What it cannot show")}

## How it was done

- The rows, the rules and the files were fixed in the [registration](registration/{PRE}) before the run. Its time stamp: {stamp}. The table of files: {ok} of {len(tab)} are the ones that ran ([registration_check.txt](registration_check.txt)).
- The bits are the submitted RTL (`src/` 8c316b21) in an FPGA at 50 MHz, one for each part ([bitstream.sha256](bitstream.sha256)).
- The judge run again prints {', '.join(f"for {p.upper()} {'the same lines' if SAME[p] else '**other lines**'}" for p in RUN)} ([`rerun/`](rerun/same.txt)). The I2C judge needs the EEPROM image, which is not published, so it was run again on the original data; `run_i2c/04_capture_data/raw_public.jsonl` has every other field.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof, byte for byte |
| `run_i2c/`, `run_uart/` | the runs: the runner's lines, the judge, the board's and the PC's logs, the files that ran (`05_scripts/`) |
| `rerun/` | the judge run again |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that, the raw I2C data included |
""")
fl = sorted(os.path.relpath(os.path.join(d, f), EV) for d, _, fs in os.walk(EV) for f in fs)
summ = f"PARTS_JUDGE i2c {STATE['i2c']}; PARTS_JUDGE uart {STATE['uart']}; RTL_REV {'/'.join(RTL.values())}"
rec = {"run": NAME, "claims": ["C7"], "proves": "The chip (the submitted RTL as an FPGA emulation) talks to finished parts of the FPGA board that we did not make: a USB serial converter (UART echo, the PC's driver counts errors) and four I2C parts that it only reads, compared with Linux's readings: " + summ,
       "date": f"{DAY[:4]}-{DAY[4:6]}-{DAY[6:]}", "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bits are FPGA emulations of it"}, "artifact": {"kind": "FPGA board run", "bits": {p: hashlib.md5(rd(b)).hexdigest() for p, b in BITS.items()}},
       "result": {"summary": summ}, "reproduce": "run_parts.sh with the registered files; python3 run_uart/05_scripts/judge_parts.py uart run_uart", "files": {f"{NAME}/{f}": sha(rd(f"{EV}/{f}")) for f in fl}}
open(f"{repo}/evidence/receipts/{NAME}.json", "w", encoding="utf8").write(json.dumps(rec, indent=1, ensure_ascii=False))
line = (f"| `{NAME}` | C7 | The submitted RTL (v4) as an FPGA emulation talks to finished parts of the FPGA board: the FT4232H (UART echo, errors counted by the PC's driver) and an EEPROM, a power monitor, a port expander and an I2C switch, "
        f"which it only reads and compares with Linux's readings; rows, rules and files registered before the run | bits {', '.join(f'`{hashlib.md5(rd(b)).hexdigest()[:8]}`' for b in BITS.values())}, `src/` `8c316b21` | {summ} |")
R = open(f"{repo}/evidence/README.md", encoding="utf8").read().split("\n")
R = [x for x in R if not x.startswith(f"| `{NAME}` |")]
at = [i for i, x in enumerate(R) if x.startswith("| `board_")]
R.insert(at[-1] + 1, line)
open(f"{repo}/evidence/README.md", "w", encoding="utf8").write("\n".join(R))
# last: nothing that must stay out may be in the folder: the EEPROM bytes (any 32 hex characters of an image), the board number, an address
EEHEX = set()
for r in RUN.values():
    q = f"{r}/04_capture_data/raw.jsonl"
    for l in (open(q).read().split("\n") if os.path.exists(q) else []):
        if l.strip():
            x = json.loads(l)
            for v in (x.get("ee"), x.get("linux", {}).get("before", {}).get("ee"), x.get("linux", {}).get("after", {}).get("ee")):
                if isinstance(v, str) and len(v) >= 64 and set(v.lower()) - set("f"):
                    EEHEX.update(v.lower()[i:i + 32] for i in range(0, len(v) - 32, 32) if set(v.lower()[i:i + 32]) - set("f"))
LEFT = []
for f in fl:
    b = rd(f"{EV}/{f}")
    b = gzip.decompress(b) if f.endswith(".gz") else b
    low = b.lower()
    why = [w for w, hit in (("EEPROM bytes", any(h.encode() in low for h in EEHEX)), ("board number", any(re.search(rb"(?<!\d)" + x.encode() + rb"(?!\d)", b) for x in BOARDNO)),
                            ("address", bool(SUBS[-1 - len(BOARDNO)][0].search(b)))) if hit]
    if why: LEFT.append(f"{f}: {', '.join(why)}")
if LEFT:
    shutil.rmtree(EV); os.remove(f"{repo}/evidence/receipts/{NAME}.json")
    open(f"{repo}/evidence/README.md", "w", encoding="utf8").write("\n".join(x for x in R if not x.startswith(f"| `{NAME}` |")))
    print("\n".join(LEFT[:20])); print(f"REFUSED {NAME}: {len(LEFT)} files still hold what must stay out; the folder, its receipt and its row were removed"); sys.exit(7)
print("EVIDENCE_DONE", NAME, "files", len(fl), "redacted", len(red), "i2c", STATE["i2c"], "uart", STATE["uart"], "rtl_rev", "/".join(RTL.values()), "rerun_same", ",".join(f"{p}:{'yes' if SAME[p] else 'NO'}" for p in RUN),
      "registration", f"{ok}/{len(tab)}", "stamped", "yes" if STAMPED else "NO", "eeprom", "not copied", "refused_check", f"0 files ({len(EEHEX)} EEPROM pieces, board number {len(BOARDNO)})")
