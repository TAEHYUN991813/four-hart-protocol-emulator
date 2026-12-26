#!/usr/bin/env python3
# 8시간 바깥 장치 시험의 라운드 폴더들로 저장소의 증거 폴더와 receipt 를 만드는 도구(라운드마다 묶음 하나, 주소와 일련번호를 가림)
"""usage: build_evidence_soak.py <repository> <soak folder> [first=<soak folder of a first attempt that a tool ended>]"""
import collections, datetime, hashlib, io, json, os, re, shutil, subprocess, sys, tarfile, tempfile
a = [x for x in sys.argv[1:] if "=" not in x]; opt = dict(x.split("=", 1) for x in sys.argv[1:] if "=" in x)
repo, SK = os.path.abspath(a[0]), a[1].rstrip("/")
H = os.path.dirname(os.path.abspath(__file__)); UE = H + "/../board_g474_units_evidence_director_20261226"
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read(); txt = lambda p: open(p, encoding="utf8").read()
SUBS = [(re.compile(rb"<board home>"), b"<board home>"), (re.compile(rb"(xilinx_tcf/Xilinx/)[0-9A-Z]+"), rb"\1<JTAG cable serial>"), (re.compile(rb"xilinx@[0-9.]+"), b"<board>"), (re.compile(rb"<bench PC>"), b"<bench PC>"),
        (re.compile(rb"(ST-?LINK SN\s*:\s*|/usb-[^ ]*_|STLINK-V3_|\bSN=|sn=)[0-9A-F]{16,}"), rb"\1<ST-LINK serial>")]
lines = txt(SK + "/SOAK_lines.txt").splitlines()
DAY = lines[0].split()[1].replace("-", ""); NAME = "board_g474_soak_c16c4d8b_" + DAY; EV = f"{repo}/evidence/{NAME}"
if os.path.exists(EV): shutil.rmtree(EV)
orig, red = [], []


def clean(b, name):
    c, n = b, 0
    for p, r in SUBS: c, k = p.subn(r, c); n += k
    orig.append(f"{sha(b)}  ./{name}")
    if n: red.append(f"{name}\t{sha(b)}\t{n}\t{sha(c)}")
    return c


def put(src, dst, keep=False):
    b = rd(src); os.makedirs(os.path.dirname(f"{EV}/{dst}"), exist_ok=True)
    if keep: orig.append(f"{sha(b)}  ./{dst}")
    open(f"{EV}/{dst}", "wb").write(b if keep else clean(b, dst))


def pack(folder, dst):
    """one archive a round: what the judge and the second count read, and the logs of the programming steps"""
    os.makedirs(os.path.dirname(f"{EV}/{dst}"), exist_ok=True); n = 0
    with tarfile.open(f"{EV}/{dst}", "w:xz", format=tarfile.USTAR_FORMAT) as t:
        for sub in ("", "03_logs", "run_main"):
            for f in sorted(os.listdir(f"{folder}/{sub}")):
                q = f"{folder}/{sub}/{f}"
                if not os.path.isfile(q) or (not sub and f not in ("judge.txt", "RESULT_lines.txt", "chip_guard.log")): continue
                p = f"{sub}/{f}" if sub else f
                if f == "g474_flash_before.bin": orig.append(f"{sha(rd(q))}  ./{dst}: {p}   (the program that was in the G474 before, 512 KiB: not copied)"); continue
                b = clean(rd(q), f"{dst}: {p}"); i = tarfile.TarInfo(p); i.size = len(b); i.mtime = int(os.stat(q).st_mtime); t.addfile(i, io.BytesIO(b)); n += 1
    return n


for f in ("PREREG_soak.md", "PREREG_soak.md.ots"): put(f"{SK}/{f}", "registration/" + f, keep=True)
for f in ("SOAK_lines.txt", "JUDGE_soak.txt"): put(f"{SK}/{f}", "run/" + f)
for f in sorted(os.listdir(SK + "/plans")): put(f"{SK}/plans/{f}", "plans/" + f)
for f in ("run_soak.sh", "judge_soak.py", "run_units.sh", "judge_units.py", "make_plan_units.py"): put(f"{SK}/{f}", "tools/" + f)
put(UE + "/recount_units.py", "tools/recount_units.py"); put(H + "/build_evidence_soak.py", "tools/build_evidence_soak.py"); put(H + "/check_rounds.py", "tools/check_rounds.py")
R = [re.match(r"SOAK_ROUND (round_\d+) from_s (\d+) to_s (\d+) folder (\S+) (.*)", l) for l in lines]; R = [m.groups() for m in R if m]
for n, s, e, d, rest in R:
    if d != "-": pack(d, f"rounds/{n}.tar.xz")
    out = f"{SK}/out/{n}.txt"
    if d == "-" and os.path.exists(out): put(out, f"rounds/{n}_not_finished.txt")
if "first" in opt:
    F1 = opt["first"].rstrip("/")
    for f in ("PREREG_soak.md", "PREREG_soak.md.ots", "SOAK_lines.txt", "JUDGE_soak.txt"):
        if os.path.exists(f"{F1}/{f}"): put(f"{F1}/{f}", "first_attempt/" + f, keep=f.startswith("PREREG"))

# the registration against the files that ran
tab = re.findall(r"^\| ([^|`]+) \| `([0-9a-f]{64})` \|$", txt(SK + "/PREREG_soak.md"), re.M); out, ok = [], 0
BIT = H + "/../../../02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit"; bit = rd(BIT); m5 = hashlib.md5(bit).hexdigest(); assert m5.startswith("c16c4d8b")
for n, h in tab:
    n = n.strip(); good = sha(bit if n.endswith(".bit") else rd(f"{SK}/{n}")) == h; ok += good; out.append(f"{'OK ' if good else 'BAD'} {h}  {n}")
n_registered = len(tab)
open(EV + "/registration_check.txt", "w").write(f"# {ok} of {n_registered} files of the registration are the ones that ran\n" + "\n".join(out) + "\n")
assert ok == len(tab), "a registered file differs"
open(EV + "/original_files.sha256", "w").write("\n".join(sorted(orig, key=lambda x: x[66:])) + "\n"); open(EV + "/redactions.tsv", "w").write("file\tsha256_before\treplacements\tsha256_after\n" + "\n".join(red) + "\n")

# judge and second count on the copy; the totals of the text come from it
c = subprocess.run([sys.executable, "-B", EV + "/tools/check_rounds.py", EV, "--json", EV + "/recount.json"], capture_output=True, text=True); open(EV + "/check_out.txt", "w").write(c.stdout)
if c.returncode: sys.exit("REFUSED: check_rounds.py: " + (c.stdout + c.stderr)[-600:])
T = json.load(open(EV + "/recount.json")); verdict = re.search(r"SOAK_JUDGE (\w+) (.*)", txt(SK + "/JUDGE_soak.txt"))
G = collections.OrderedDict((("uart", ("UART", "characters, sent and sent back")), ("can", ("CAN, both ends", "frames in both directions")), ("i2c", ("I2C controller", "messages")), ("smb", ("SMBus host", "messages")), ("smbt", ("SMBus device", "messages")),
    ("spi", ("SPI device, by a program", "transfers")), ("pbspi", ("SPI device, by the Protocol Block", "transfers")), ("spic", ("SPI controller, by a program", "transfers of 16 bytes")), ("pbspic", ("SPI controller, by the Protocol Block", "transfers of 16 bytes")),
    ("lin", ("LIN slave", "frames")), ("card", ("Smart card", "commands and answers to reset")), ("dmx", ("DMX512, sender and receiver", "packets of 512 slots")), ("modbus", ("Modbus RTU device", "requests")), ("enc", ("Encoder signals A and B", "edges")), ("pwm", ("Servo pulse", "pulses"))))
K = T["kinds"]; hours = float(re.search(r"([\d.]+) hours", verdict[2])[1]); fin = [r for r in R if r[3] != "-"]; bad = [r for r in R if r[3] == "-"]
rows = "\n".join(f"| {G[k][0]} | {K[k]['rows']} | {K[k]['all']:,} {G[k][1]} | {K[k]['rows_wrong']} |" for k in G if k in K)
when = "\n".join(f"| {n[6:]} | {int(s) / 3600:.2f} to {int(e) / 3600:.2f} | " + (f"{T['rounds'][n]['pass']} of {T['rounds'][n]['of']} rows as wanted" if d != "-" else "not finished: " + rest.replace("NOT_FINISHED", "").strip()) + " |" for n, s, e, d, rest in R)
stamp = datetime.datetime.fromtimestamp(os.stat(SK + "/PREREG_soak.md.ots").st_mtime).strftime("%H:%M:%S on %Y-%m-%d")
W = T["wrong"]; FAILED = ""
if W:
    CAUSE = json.load(open(H + "/cause.json", encoding="utf8")); FOLD = {r[0]: r[3] for r in R}; tab, more = [], []
    for w in W:
        raw = txt(FOLD[w["round"]] + "/run_main/" + w["row"] + ".txt"); n = int(w["round"][6:])
        if w["row"].startswith("uart_"):
            e = [dict(x.split("=") for x in l.split("U_ECHO ")[1].split()) for l in raw.splitlines() if "U_ECHO sent=" in l]; t = lambda k: sum(int(x[k]) for x in e); miss = t("sent") - t("got")
            what = f"{t('sent'):,} characters sent and sent back by the chip; " + (f"{miss} did not come back, in {sum(x['bad'] != '0' for x in e)} of {len(e)} parts" if miss else f"{t('bad')} came back wrong") + f"; {t('fe')} framing and {t('pe')} parity errors at the microcontroller, none at the chip"
            assert re.search(r"chip ovr=0 framing=0 parity=0 both=0 break=0 late=0000", w["judge"]), w
        else:
            g = dict(x.split("=") for x in re.search(r"Y_SERVE (ms=.*)", raw)[1].split()); b, q = int(g["rx_bad"]), int(g["partial"]); assert re.search(r"wrong bytes of the answers at the chip 0;", w["judge"]), w
            what = f"{int(g['xfers']) + q:,} transfers of 16 bytes sent by the chip; " + "; ".join(x for x in (f"{b} bytes counted as wrong" + (f", 15 in each of {b // 15} transfers" if b % 15 == 0 else "") if b else "", f"{q} transfer{'s' if q > 1 else ''} arrived with {16 * (int(g['xfers']) + q) - int(g['rx_bytes'])} of {16 * q} bytes missing" if q else "") if x) + "; the answers were right at the chip"
        tab.append(f"| {n} | `{w['row']}` | {what} |")
    FAILED = f"""## The rows that failed

By the rule written before, one row with an error makes the whole run fail.

| Round | Row | What was counted |
|---:|---|---|
{chr(10).join(tab)}

- In each of these rows some of what the chip sent did not arrive, or arrived wrong. In the other direction nothing was wrong.
- The same rows were right in the other rounds and in the registered run before them.
- A transfer of the SPI rows carries its number in the first byte, and the microcontroller works out the other 15 from it. If the first one is wrong, all 15 count as wrong.

{CAUSE['summary']}

"""
open(EV + "/summary.md", "w", encoding="utf8").write(f"""# {NAME}

Does everything that was right once stay right? The chip, as an FPGA emulation of the submitted RTL, worked for {hours:.1f} hours with an STM32G474 microcontroller, whose hardware units look for errors; our program beside them compares the data. It was the list of the [registered test](../board_g474_units_c16c4d8b_{T['units_day']}/summary.md) again and again, each time with new data.

**Result: `{verdict[0]}`**

| The chip as | Rows | Amount | Rows with an error |
|---|---:|---|---:|
{rows}

In each round {T['controls_a_round']} more rows had something wrong on purpose, {T['controls']} in all. {'Each one showed.' if T['controls_ok'] == T['controls'] else str(T['controls_ok']) + ' of them showed.'}

## The rounds

| Round | Hours | |
|---|---|---|
{when}

{'Every round finished.' if not bad else 'A round that did not finish counts for nothing; the registration allows one, and only for a tool that failed.'}

{FAILED}## How it was done

- The rows, the seeds, the rules and the end were fixed in the [registration](registration/PREREG_soak.md) before the run. Its time stamp was made at {stamp} (KST); the run began at {lines[0].split()[2]}{'.' if 'first' not in opt else ', after a first attempt that a tool ended (`first_attempt/`).'}
- After eight hours no round starts, and the one that runs then is finished.
- The judge is the one of the registered test with one rule corrected, the one that had failed there ([why](../board_g474_units_c16c4d8b_{T['units_day']}/summary.md#the-row-that-failed)).
- A second script, which shares no code with the judge, counts the same lines again and says the same for each row.

## What it does not show

- No silicon, and one microcontroller with one set of wires.
- Every row loads its program anew. No single program ran for eight hours without a pause.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof; `registration_check.txt`: {ok} of {n_registered} files of its table are the ones that ran |
| `run/` | one line for each round, and the judge |
| `rounds/` | one archive for each round: the raw lines of the microcontroller and of the board |
| `plans/` | the list of each round, with its seeds |
| `tools/` | the scripts. The programs of both sides are those of the registered test, `../board_g474_units_c16c4d8b_{T['units_day']}/tools/` |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/check_rounds.py .` It unpacks every round into a temporary folder and calls the judge and the second count.
""")
fl = sorted(os.path.relpath(os.path.join(d, f), EV) for d, _, fs in os.walk(EV) for f in fs)
rec = {"run": NAME, "claims": ["C7"], "proves": f"The submitted RTL as an FPGA emulation worked for {hours:.1f} hours with the hardware units of an STM32G474: {verdict[0]}", "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit is an FPGA emulation of it"},
       "artifact": {"kind": "FPGA board run", "bit": m5}, "result": {"summary": verdict[0]}, "reproduce": "python3 tools/check_rounds.py . counts every round again", "outside": [], "files": {f"{NAME}/{f}": sha(rd(f"{EV}/{f}")) for f in fl}}
open(f"{repo}/evidence/receipts/{NAME}.json", "w", encoding="utf8").write(json.dumps(rec, indent=1, ensure_ascii=False))
big = [f for f in fl if os.path.getsize(f"{EV}/{f}") > 1_000_000]
print("EVIDENCE_DONE", NAME, "files", len(fl), "bytes", sum(os.path.getsize(f"{EV}/{f}") for f in fl), "redacted", len(red), "verdict", verdict[1], "registration", f"{ok}/{len(tab)}", "over 1 MB:", big or "none")
