#!/usr/bin/env python3
# 바깥 G474 의 I2C2 를 호스트로 한 창 시험의 실행 폴더, 개발 측정 폴더, 등록 파일로 저장소의 증거 폴더와 receipt 를 만드는 도구(보드 주소, 홈 폴더, 일련번호를 가림)
# usage: build_evidence.py <repository> <run folder> <development folders, joined by commas: the attempt without values, the first, the second> [<runner stdout>]
import datetime, gzip, hashlib, json, os, re, shutil, subprocess, sys
repo, run, devs = os.path.abspath(sys.argv[1]), sys.argv[2].rstrip("/"), [x.rstrip("/") for x in sys.argv[3].split(",")]; assert len(devs) == 3
J = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/"; GB = J + "GATE/v3v4_20261222/board_g474_buses_20261225"; P = os.environ.get("I2C_KIT", GB + "/i2c"); H = os.path.dirname(os.path.abspath(__file__))
DAY = re.search(r"_(\d{8})_\d{4}$", run).group(1); NAME = "board_i2c_g474_c16c4d8b_" + DAY; EV = f"{repo}/evidence/{NAME}"
if os.path.exists(EV): shutil.rmtree(EV)
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read()
SUBS = [(re.compile(rb"<board home>"), b"<board home>"), (re.compile(rb"(xilinx_tcf/Xilinx/)[0-9A-Z]+"), rb"\1<JTAG cable serial>"), (re.compile(rb"xilinx@[0-9.]+"), b"<board>"), (re.compile(rb"<bench PC>"), b"<bench PC>"),
        (re.compile(rb"(ST-?LINK SN\s*:\s*|/usb-[^ ]*_|\bSN=|sn=)[0-9A-F]{16,}"), rb"\1<ST-LINK serial>")]
orig, red = [], []
def put(src, dst, subs=True, gz=False):
    b = rd(src); a = b; n = 0
    if subs:
        for p, r in SUBS: a, k = p.subn(r, a); n += k
    os.makedirs(os.path.dirname(f"{EV}/{dst}"), exist_ok=True); orig.append(f"{sha(b)}  ./{dst}"); n and red.append(f"{dst}\t{sha(b)}\t{n}\t{sha(a)}")
    if gz: dst += ".gz"; a = gzip.compress(a, 9, mtime=0)
    open(f"{EV}/{dst}", "wb").write(a)
for f in ("PREREG_i2c_g474.md", "PREREG_i2c_g474.md.ots"): put(f"{P}/{f}", "registration/" + f, False)
for base, dst in ((run, "run"), (devs[0], "development/attempt"), (devs[1], "development/first"), (devs[2], "development/second")):
    for f in ("RESULT_lines.txt", "judge.txt", "chip_guard.log"):
        if os.path.exists(f"{base}/{f}"): put(f"{base}/{f}", f"{dst}/{f}")
    for sub in ("03_logs", "run_main", "04_capture_data"):
        for f in sorted(os.listdir(f"{base}/{sub}")) if os.path.isdir(f"{base}/{sub}") else ():
            q = f"{base}/{sub}/{f}"
            if f == "g474_flash_before.bin": orig.append(f"{sha(rd(q))}  ./{dst}/{sub}/{f}   (the program that was in the G474 before, 512 KiB: not copied)"); continue
            if os.path.isfile(q): put(q, f"{dst}/{sub}/{f}", gz=os.path.getsize(q) > 200_000 or sub == "04_capture_data")
if len(sys.argv) > 4: put(sys.argv[4], "run/runner_stdout.txt")
T = ["run_i2c_g474.sh", "i2c_g474_pc.py", "judge_i2c_g474.py", "make_plan_i2c_g474.py", "make_images_i2c_g474.py", "images_i2c_g474.json", "plan_i2c_g474.tsv", "i2c_target_g474.pe", "g474_i2c_host.c", "common.h", "k3b_board.py", "g474_i2c_host_flash.bin"]
for f in T: put(f"{run}/05_scripts/{f}", "tools/" + f)
put(f"{P}/dev_constants_i2c_g474.py", "tools/dev_constants_i2c_g474.py"); put(f"{P}/dev_constants.txt", "development/constants.txt"); put(H + "/recount_i2c_g474.py", "tools/recount_i2c_g474.py"); put(H + "/build_evidence.py", "tools/build_evidence.py")
for f in ("g474_flash.ld", "startup_flash.c", "build.sh"): put(f"{GB}/g474/{f}", "tools/" + f)
for f in ("test_i2c_pel_auto.py", "run_sim.sh", "summ_i2c.py", "out/g474v3_tr200a/cocotb.log"): put(f"{GB}/sim/i2c/{f}", "sim/" + f)
bit = rd(J + "02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit"); m = hashlib.md5(bit).hexdigest(); assert m.startswith("c16c4d8b")
open(EV + "/bitstream.sha256", "w").write(f"{sha(bit)}  zcu104_demo_e3_strip.bit\n{m}  zcu104_demo_e3_strip.bit (md5)\n")
# the judge and the recount once more, on this copy
raw = [f"{EV}/run/run_main/{x}.txt" for x in ("run", "c1", "c2")]; os.makedirs(EV + "/rerun"); os.makedirs(EV + "/recount")
for q in raw:
    if not os.path.exists(q): open(q, "wb").write(gzip.decompress(rd(q + ".gz"))); os.remove(q + ".gz")
r = subprocess.run([sys.executable, "-B", EV + "/tools/judge_i2c_g474.py", EV + "/tools/plan_i2c_g474.tsv", "40", "20", "10"] + raw, capture_output=True, text=True); assert r.stdout == open(run + "/judge.txt").read(), "the judge says something else on the copy: " + r.stderr[-300:]
open(EV + "/rerun/judge.txt", "w").write(r.stdout)
c = subprocess.run([sys.executable, "-I", "-B", EV + "/tools/recount_i2c_g474.py", EV, "--json", EV + "/recount/recount.json", "--tsv", EV + "/recount/rows.tsv"], capture_output=True, text=True); assert c.returncode == 0, c.stderr
open(EV + "/recount/recount_out.txt", "w").write(c.stdout); F = json.load(open(EV + "/recount/recount.json")); verdict = re.search(r"I2C_WINDOW_JUDGE (\w+)", r.stdout).group(1)
# registration table against the files that ran
tab = re.findall(r"^\| ([^|`]+) \| `([0-9a-f]{64})` \|$", open(P + "/PREREG_i2c_g474.md", encoding="utf8").read(), re.M); out, ok = [], 0
for n, h in tab:
    n = n.strip(); q = f"{run}/05_scripts/{os.path.basename(n)}"; good = sha(bit if n.endswith(".bit") else rd(q)) == h; ok += good; out.append(f"{'OK ' if good else 'BAD'} {h}  {n}")
open(EV + "/registration_check.txt", "w").write(f"# {ok} of {len(tab)} files of the registration are the ones that ran\n" + "\n".join(out) + "\n")
open(EV + "/original_files.sha256", "w").write("\n".join(sorted(orig, key=lambda x: x[66:])) + "\n"); open(EV + "/redactions.tsv", "w").write("file\tsha256_before\treplacements\tsha256_after\n" + "\n".join(red) + "\n")
stamp = datetime.datetime.fromtimestamp(os.stat(P + "/PREREG_i2c_g474.md.ots").st_mtime).strftime("%H:%M:%S on %Y-%m-%d"); t = [datetime.datetime.fromtimestamp(os.stat(f"{run}/{f}").st_mtime).strftime("%H:%M") for f in ("03_logs/load.txt", "judge.txt")]; day = f"{DAY[:4]}-{DAY[4:6]}-{DAY[6:]}"
dc = open(P + "/dev_constants.txt").read(); K1, K2, K3 = re.search(r"DEV_CONSTANTS KP (-?[\d.]+) KLO (-?[\d.]+) KHI (-?[\d.]+)", dc).groups(); W = "../board_i2c_window_27f8cb46_20261225/summary.md"
one = max(abs(int(k)) for k in F["dlo"]); q = r.stdout.strip().split("\n")
open(EV + "/summary.md", "w", encoding="utf8").write(f"""# {NAME}

The chip, as an I2C device, finds by itself the two ends of the time in which its answer may switch, this time over wires. The host is the I2C controller (I2C2) of an STM32G474 microcontroller on a NUCLEO board, run by our own program. SCL and SDA are two lines of a breadboard with 1.5 kOhm pull-ups. The chip is the submitted RTL (v4, `src/` `8c316b21`, bit md5 `c16c4d8b`), an FPGA emulation on the ZCU104, not a chip. An [earlier run]({W}) did the same against the I2C controller of the Zynq device around the FPGA; there no wire left the device.

**Result: `I2C_WINDOW_JUDGE {verdict}`.**

- {F['settings']} settings of the host's clock, {F['khz_lo']:.0f} to {F['khz_hi']:.0f} kHz as measured by the chip, and {F['searches']:,} searches of the chip.
- The early end: the chip's answer minus the end of the host's own sweep is {', '.join(f"{v:,} times {int(k):+d}" if int(k) else f"{v:,} times 0" for k, v in F['dlo'].items())} (in clocks of 20 ns).
- The late end is within the chip's reach at {F['reach']} settings; there the difference is {', '.join(f"{v:,} times {int(k):+d}" if int(k) else f"{v:,} times 0" for k, v in F['dhi'].items()) or 'not measured'}. At the others the chip reported the end as out of reach in {F['far_ok']:,} of {F['far_n']:,} searches.
- **This host is stricter than the first one.** The controller of the Zynq reads SDA once while SCL is high, so there the early end marks that moment and moves with the high time of SCL. This one takes no change of SDA while SCL is high: it reports a bus error and returns wrong bits later in the byte. So its early end lies {F['before'][0]:.0f}{'' if round(F['before'][0]) == round(F['before'][1]) else ' to %.0f' % F['before'][1]} ns before the fall of SCL whether SCL is high for {F['high'][0]:.0f} or {F['high'][1]:.0f} ns, and its late end lies at the rise of SCL. The same firmware found that out.
- {F['transfers']:,} transfers, {F['nak'] or 'none'} left unacknowledged (the judge's number has those of the controls as well).
- Controls: when the host spoiled some of the bytes it wrote back, the upper end moved to {', '.join(F['c1_hi'])} in {F['c1']} of {F['c1']} searches; with the launcher left unused the chip is an ordinary I2C device, and all 48 rounds were right in {F['c2_all']} of {F['c2']} searches, so it finds no end.

The judge's text (`run/judge.txt`, the same when it runs again on this copy, `rerun/judge.txt`):

{chr(10).join('- `' + x.strip() + '`' for x in q)}

Counted again by a script that shares no code with the judge ([`recount_i2c_g474.py`](tools/recount_i2c_g474.py), output in `recount/`). Its last line uses the registered rule: every search within 2 clocks, and at most 1 of 100 beyond 1. The first version of this script, written before the run, asked for 1 clock in every search; the run does not meet that, {F['wide']} searches are 2 clocks off.

{chr(10).join('- ' + x for x in c.stdout.strip().split(chr(10)))}

## How it was done

- What the host does: it reads eight registers and writes back what it read, 48 times. What the chip does is described [there]({W}). Its firmware is the same but for the two pin numbers ([`i2c_target_g474.pe`](tools/i2c_target_g474.pe)).
- The settings: the script [`make_plan_i2c_g474.py`](tools/make_plan_i2c_g474.py) drew {F['planned']} values of the controller's timing register with the hash of the chip's firmware as the seed.
- The prediction, in clocks of 20 ns: the early end at {K2}, counted from the fall of SCL; the late end one low time of SCL after the fall, plus {K3}; the period as set in the register, plus {K1}. The three numbers come from twelve other settings measured before the registration (`development/`).
- What went wrong before the registration: a first attempt gave no value, because our program on the host took the bus errors for failures. In the next measurement the prediction taken over from the Zynq (the early end one high time of SCL before the fall) was wrong for this host. It was replaced by the one above and measured again at eight new settings. The judge's rules and the chip's firmware stayed as they were.
- The registration (Korean) and its OpenTimestamps proof were made at {stamp}: the settings, the predicted ends, the judge, the controls. The bit was loaded at {t[0]} and the judge spoke at {t[1]} on {day} (KST). Run once.
- The chip searched before the host swept, so it was never given an offset before it answered.

## What it does not show

- No silicon, no I2C above 400 kHz, no Linux driver, no clock stretching. The program on the host is ours.
- The lines are short (a breadboard), and other pins that do not drive hang on them.
- The three numbers of the prediction belong to this host and this wiring. The chip does not use them; they only say beforehand where the host's own sweep should end.
- At this host the early end does not tell when the bit is read, only from when on a change is no longer seen as one during SCL high.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof; `registration_check.txt`: {ok} of {len(tab)} files of its table are the ones that ran |
| `run/` | the run: every raw line of the host (`run_main/`), the runner's lines, what the board and the debugger printed |
| `development/` | what was measured before the registration, and the three constants; not used for any claim |
| `rerun/`, `recount/` | the judge run again here; the second count and its table |
| `tools/` | the registered files, the host's program and the scripts behind this folder |
| `sim/` | the chip's firmware in simulation with a model of the host |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again: `python3 tools/recount_i2c_g474.py .` The bit is not copied (`bitstream.sha256`).
""")
fl = sorted(os.path.relpath(os.path.join(d, f), EV) for d, _, fs in os.walk(EV) for f in fs)
rec = {"run": NAME, "claims": ["C7"], "proves": f"The submitted RTL as an FPGA emulation, in the place of an I2C device, finds over wires the two ends of the time in which its answer may switch, against an outside host (the I2C2 controller of an STM32G474): {F['searches']:,} searches at {F['settings']} settings, the early end within {one} clock(s) of the host's own sweep" if verdict == "PASS" else "The registered run of the search on I2C against an outside host did not pass; the lines say in which rule",
       "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit is an FPGA emulation of it"}, "artifact": {"kind": "FPGA board run", "bit": m}, "result": {"summary": f"I2C_WINDOW_JUDGE {verdict}; " + q[-3].strip()},
       "reproduce": "tools/run_i2c_g474.sh with the registered files; python3 tools/recount_i2c_g474.py .", "outside": [], "files": {f"{NAME}/{f}": sha(rd(f"{EV}/{f}")) for f in fl}}
open(f"{repo}/evidence/receipts/{NAME}.json", "w", encoding="utf8").write(json.dumps(rec, indent=1, ensure_ascii=False))
big = [f for f in fl if os.path.getsize(f"{EV}/{f}") > 1_000_000]; print("EVIDENCE_DONE", NAME, "files", len(fl), "redacted", len(red), "verdict", verdict, "registration", f"{ok}/{len(tab)}", "over 1 MB:", big or "none")
