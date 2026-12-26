#!/usr/bin/env python3
# G474 하드웨어 장치 시험의 실행 폴더, 개발 측정 폴더, 등록 문서로 저장소의 증거 폴더와 receipt 를 만드는 도구(보드 주소, 홈 폴더, 일련번호를 가림)
"""usage: build_evidence_units.py <repository> <run folder> <development folders, joined by commas> [<runner stdout>] [first=<run folder of a first attempt that a tool ended>]"""
import collections, datetime, gzip, hashlib, json, os, re, shutil, subprocess, sys
a = [x for x in sys.argv[1:] if "=" not in x]; opt = dict(x.split("=", 1) for x in sys.argv[1:] if "=" in x)
repo, run, devs = os.path.abspath(a[0]), a[1].rstrip("/"), [x.rstrip("/") for x in a[2].split(",") if x]
J = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/"; UN = J + "GATE/v3v4_20261222/board_g474_units_director_20261226"; H = os.path.dirname(os.path.abspath(__file__))
DAY = re.search(r"_(\d{8})_\d{4}$", run).group(1); NAME = "board_g474_units_c16c4d8b_" + DAY; EV = f"{repo}/evidence/{NAME}"
if os.path.exists(EV): shutil.rmtree(EV)
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, "rb").read()
SUBS = [(re.compile(rb"<board home>"), b"<board home>"), (re.compile(rb"(xilinx_tcf/Xilinx/)[0-9A-Z]+"), rb"\1<JTAG cable serial>"), (re.compile(rb"xilinx@[0-9.]+"), b"<board>"), (re.compile(rb"<bench PC>"), b"<bench PC>"),
        (re.compile(rb"(ST-?LINK SN\s*:\s*|/usb-[^ ]*_|STLINK-V3_|\bSN=|sn=)[0-9A-F]{16,}"), rb"\1<ST-LINK serial>")]
orig, red = [], []


def put(src, dst, gz=False):
    b = rd(src); c, n = b, 0
    if not dst.startswith("registration/"):
        for p, r in SUBS: c, k = p.subn(r, c); n += k
    os.makedirs(os.path.dirname(f"{EV}/{dst}"), exist_ok=True); orig.append(f"{sha(b)}  ./{dst}")
    if n: red.append(f"{dst}\t{sha(b)}\t{n}\t{sha(c)}")
    if gz: dst += ".gz"; c = gzip.compress(c, 9, mtime=0)
    open(f"{EV}/{dst}", "wb").write(c)


def folder(base, dst, full=True):
    for f in ("RESULT_lines.txt", "judge.txt", "chip_guard.log"):
        if os.path.exists(f"{base}/{f}"): put(f"{base}/{f}", f"{dst}/{f}")
    for sub in ("03_logs", "run_main") + (("04_capture_data",) if full else ()):
        for f in sorted(os.listdir(f"{base}/{sub}")) if os.path.isdir(f"{base}/{sub}") else ():
            q = f"{base}/{sub}/{f}"
            if f == "g474_flash_before.bin": orig.append(f"{sha(rd(q))}  ./{dst}/{sub}/{f}   (the program that was in the G474 before, 512 KiB: not copied)"); continue
            if os.path.isfile(q) and (full or f.startswith("board_") or sub == "run_main"): put(q, f"{dst}/{sub}/{f}", gz=sub == "04_capture_data" or os.path.getsize(q) > 400_000)


for f in ("PREREG_units.md", "PREREG_units.md.ots"): put(f"{UN}/{f}", "registration/" + f)
folder(run, "run")
if "first" in opt: folder(opt["first"].rstrip("/"), "first_attempt")
for d in devs: folder(d, "development/" + re.sub(r"^g474_units2?_dev_c16c4d8b_", "", os.path.basename(d)), full=False)
if len(a) > 3: put(a[3], "run/runner_stdout.txt")
for f in sorted(os.listdir(run + "/05_scripts")): put(f"{run}/05_scripts/{f}", "tools/" + f)
for f in ("make_plan_units.py", "make_images_uart.py", "make_images_can.py", "make_images_i2c.py", "make_images_spi.py", "make_images_lin.py", "make_images_card.py", "make_images_smbt.py", "make_images_spidpb.py", "make_images_spic.py", "make_images_dmx.py", "make_images_modbus.py", "sim/test_can_join.py", "sim/test_can_join3.py", "sim/test_can_b500j.py", "sim/run_can_join.sh", "g474/g474_flash.ld", "g474/startup_flash.c", "g474/build.sh", "can_agent/FRAMES.md", "judge_test/test_judge.py", "judge_test/fake_spi.py"):
    if os.path.exists(f"{UN}/{f}"): put(f"{UN}/{f}", "tools/" + os.path.basename(f))
SOAK = J + "GATE/v3v4_20261222/board_g474_soak_director_20261226/judge_units.py"; put(SOAK, "tools/judge_units_corrected.py")          # the judge of the run of eight hours after it
put(H + "/recount_units.py", "tools/recount_units.py"); put(H + "/build_evidence_units.py", "tools/build_evidence_units.py")
bit = rd(J + "02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit"); m = hashlib.md5(bit).hexdigest(); assert m.startswith("c16c4d8b")
open(EV + "/bitstream.sha256", "w").write(f"{sha(bit)}  zcu104_demo_e3_strip.bit\n{m}  zcu104_demo_e3_strip.bit (md5)\n")

# the judge and the second count once more, on this copy
plan = [f for f in os.listdir(EV + "/tools") if f.startswith("plan_")]; assert len(plan) == 1, plan
plan = f"{EV}/tools/{plan[0]}"; os.makedirs(EV + "/rerun"); os.makedirs(EV + "/recount")
r = subprocess.run([sys.executable, "-B", EV + "/tools/judge_units.py", plan, EV + "/run"], capture_output=True, text=True)
assert r.stdout == open(run + "/judge.txt").read(), "the judge says something else on the copy"
open(EV + "/rerun/judge.txt", "w").write(r.stdout)
c = subprocess.run([sys.executable, "-I", "-B", EV + "/tools/recount_units.py", plan, EV + "/run/run_main", EV + "/run/03_logs", "--json", EV + "/recount/recount.json"], capture_output=True, text=True)
open(EV + "/recount/recount_out.txt", "w").write(c.stdout + c.stderr); F = json.load(open(EV + "/recount/recount.json")); verdict = re.search(r"UNITS_JUDGE (\w+)", r.stdout).group(1)
table = lambda o: {x.split()[1]: x.split()[2] for x in o.split("\n") if x.startswith("ROW ")}
r2 = subprocess.run([sys.executable, "-B", EV + "/tools/judge_units_corrected.py", plan, EV + "/run"], capture_output=True, text=True); os.makedirs(EV + "/corrected"); open(EV + "/corrected/judge.txt", "w").write(r2.stdout)
assert table(r2.stdout) == {x["row"]: x["verdict"] for x in F["rows"]}, "judge and second count differ"
BAD = [k for k, v in table(r.stdout).items() if v != "PASS"]; assert BAD in ([], ["ctl_smb_poly"]) and r2.stdout.strip().split("\n")[-1].startswith("UNITS_JUDGE PASS "), BAD
NOTE = "" if not BAD else f""" {sum(v == "PASS" for v in table(r.stdout).values())} of the {len(F["rows"])} rows passed. Every setting was right. One control did not pass, because our rule for it was wrong ([below](#the-row-that-failed)); with the rule corrected, all rows pass on the same data."""
WHY = "" if not BAD else """## The row that failed

In the control with the wrong polynomial the chip makes the packet error code of each SMBus message with another polynomial than the standard one. Our rule wanted every one of these codes to be refused. But the code has only 8 bits, so in about one message of 256 the wrong polynomial gives the right code. Here this happened in two of the 40 messages that the chip wrote, `84 30 04 d1 6b 08 ba` and `84 10 d8`. The microcontroller took these two and refused the other 38, as it should. (The 120 codes in the table are these 40 and those of 80 messages with which the chip looks for the microcontroller before the list starts. All 80 were refused.)

The registration says that a wrong count stays a failure, so the verdict stays FAIL. The rule was corrected before the run of eight hours that came next: the judge now finds from the seed which codes are right by chance, and wants exactly these to be taken and all the others to be refused. That judge is [`tools/judge_units_corrected.py`](tools/judge_units_corrected.py); nothing else in it is changed. On the data of this run it says PASS for every row ([`corrected/judge.txt`](corrected/judge.txt)).

"""

# registration table against the files that ran
tab = re.findall(r"^\| ([^|`]+) \| `([0-9a-f]{64})` \|$", open(UN + "/PREREG_units.md", encoding="utf8").read(), re.M); out, ok = [], 0
for n, h in tab:
    n = n.strip(); good = sha(bit if n.endswith(".bit") else rd(f"{run}/05_scripts/{os.path.basename(n)}")) == h; ok += good; out.append(f"{'OK ' if good else 'BAD'} {h}  {n}")
open(EV + "/registration_check.txt", "w").write(f"# {ok} of {len(tab)} files of the registration are the ones that ran\n" + "\n".join(out) + "\n")
open(EV + "/original_files.sha256", "w").write("\n".join(sorted(orig, key=lambda x: x[66:])) + "\n"); open(EV + "/redactions.tsv", "w").write("file\tsha256_before\treplacements\tsha256_after\n" + "\n".join(red) + "\n")

# the text
stamp = datetime.datetime.fromtimestamp(os.stat(UN + "/PREREG_units.md.ots").st_mtime).strftime("%H:%M:%S on %Y-%m-%d")
t = [datetime.datetime.fromtimestamp(os.stat(f"{run}/{f}").st_mtime).strftime("%H:%M") for f in ("03_logs/load.txt", "judge.txt")]
G = collections.OrderedDict((
    ("uart", ("UART, both ways", "115,200 bit/s, 1 and 3.125 Mbaud", "USART1: parity, stop bit, noise", "new: `uart_echo.pe`", "characters, sent and sent back")),
    ("can", ("CAN, both ends", "125, 250 and 500 kbit/s", "FDCAN3: stuffing, form, CRC, acknowledge", "`can_gen.pe`; on a full bus a changed copy", "frames in both directions")),
    ("i2c", ("I2C controller", "100 and 417 kHz", "I2C2 as a target that stretches the clock at random: address, start and stop, acknowledge", "`i2c_master.pe`", "messages")),
    ("smb", ("SMBus host", "417 kHz", "I2C2: the CRC-8 of each message", "`smbus_host.pe`", "messages")),
    ("smbt", ("SMBus device", "100 and 400 kHz", "I2C2 as host: the CRC-8 of each message, the acknowledge of each byte", "`smbus_target.pe`, other pins", "messages")),
    ("spi", ("SPI device", "1.125 MHz, modes 0 to 3", "SPI1: the CRC of each transfer", "`spi_device_mode.pe`, other pins", "transfers")),
    ("pbspi", ("SPI device, by the Protocol Block", "1.125 and 2.25 MHz, modes 0 to 3", "SPI1: the CRC of each transfer", "test program `su_spi_slave.pe`", "transfers")),
    ("spic", ("SPI controller, without a select line", "0.5 and 1.04 MHz, modes 0 to 3", "USART1 as synchronous slave: a lost byte. Our program there compares the bytes; a timer and a DMA channel send the reply", "`spi_master_gen.pe`, other pins", "transfers of 16 bytes")),
    ("pbspic", ("The same, by the Protocol Block", "0.5 and 1 MHz, modes 2 and 3", "as in the row above", "test program, other pins", "transfers of 16 bytes")),
    ("lin", ("LIN slave", "9,600 and 19,200 bit/s", "USART1 as LIN master: the break, stop bit, noise. Our program there checks the checksum", "`lin.pe`; at 9,600 with other times", "frames")),
    ("card", ("Smart card, ISO 7816-3 T=0", "11,200 bit/s", "USART1 as terminal: the parity of each character; it refuses a wrong one on the wire", "`iso7816.pe`, other pins", "commands and answers to reset")),
    ("dmx", ("DMX512, sender and receiver", "250 kbit/s", "USART1: the break, the first stop bit, noise. Our program there compares the 512 slots", "`dmx512_tx.pe`, `dmx512_rx.pe`", "packets of 512 slots")),
    ("modbus", ("Modbus RTU device", "19,200 and 115,200 bit/s", "USART1 and the CRC unit: parity, stop bit, noise, the CRC-16 of each answer, the silence after it", "`modbus.pe`; at 115,200 with other times", "requests")),
    ("enc", ("Encoder signals A and B", "25,000 edges a second", "TIM3: counts every edge with its direction", "`abz.pe`", "edges")),
    ("pwm", ("PWM signal of the servo program", "25 kHz", "TIM2: period and high time, in steps of 6.94 ns", "`servo.pe`", "pulses"))))
rows = [x for x in F["rows"] if not x["row"].startswith("ctl_")]; ctl = [x for x in F["rows"] if x["row"].startswith("ctl_")]; T = []
for k, (what, speed, unit, prog, word) in G.items():
    s = [x for x in rows if x["row"].split("_")[0] == k]
    if s: T.append(f"| {what} | {speed} | {unit} | {prog} | {len(s)} | {sum(x['all'] or 0 for x in s):,} {word} | {sum((x['all'] or 0) - (x['right'] or 0) for x in s):,}{'' if all(x['verdict'] == 'PASS' for x in s) else ' (FAIL: ' + ', '.join(x['row'] for x in s if x['verdict'] != 'PASS') + ')'} |")
CT = {"ctl_uart_parity": "a program that sends every parity bit wrong", "ctl_uart_bit": "a program that turns one data bit", "ctl_uart_speed": "the chip at 1.25 Mbaud, the unit at 1 Mbaud", "ctl_can_crc": "a program with one wrong step in the CRC of the frames it sends",
      "ctl_can_speed": "the chip at 500 kbit/s, the unit at 250", "ctl_can_yield": "the program of the repository, which never competes with a node that starts first, so both counts must stay 0", "ctl_i2c_addr": "the unit listens at another address", "ctl_i2c_nack": "a program that refuses every byte it reads", "ctl_smb_pec": "one message with one wrong bit in its code",
      "ctl_smb_poly": "a program with the wrong polynomial", "ctl_spi_mode": "the two sides in different clock modes", "ctl_spi_level": "a program that always takes the wrong clock level",
      "ctl_lin_carry": "a program that leaves the carry out of the checksum", "ctl_card_parity": "a card that leaves one data bit out of the parity",
      "ctl_smbt_addr": "the unit calls another address", "ctl_dmx_slot": "one wrong slot in each packet", "ctl_dmx_bit": "a sender whose bits last 4.4 us instead of 4", "ctl_modbus_parity": "a device that sends every parity bit wrong",
      "ctl_pbspi_crc": "one answer with one wrong bit in its code", "ctl_pbspi_mode": "the two sides in different clock modes", "ctl_spic_mode": "the chip as controller in another clock mode than the unit", "ctl_spic_order": "a controller that sends the bits of each byte in the wrong order"}
arb = [(x["row"].split("_")[1], *map(int, re.search(r"first_low=(\d+)", rd(f"{EV}/run/run_main/{x['row']}.txt").decode()).groups()), *map(int, re.search(r"LOST=(\d+)", rd(f"{EV}/run/03_logs/board_{x['row']}.txt").decode()).groups())) for x in rows if x["row"].endswith("_arb")]
ARB = "" if not arb else f"""
On a CAN bus without a pause both sides often start together, and the lower identifier has to win. In these contests the chip lost {', '.join(f'{z[2]:,}' for z in arb[:-1])} and {arb[-1][2]:,} times at {', '.join(z[0] for z in arb[:-1])} and {arb[-1][0]} kbit/s, and it won at least {', '.join(f'{z[1]:,}' for z in arb[:-1])} and {arb[-1][1]:,} times. The lower identifier won each time: the microcontroller checked that for the frames of the chip, and our host for the losses that it saw.
"""
notes = open(UN + "/PREREG_units.md", encoding="utf8").read().split("## What was measured before")[1].split("## What it cannot show")[0].strip()
open(EV + "/summary.md", "w", encoding="utf8").write(f"""# {NAME}

Can a hardware unit of another maker find an error in what the chip puts on a wire? The chip runs its programs in an FPGA; at the other end of the wires are the hardware units of an STM32G474 microcontroller, which find errors by themselves. Our program there starts the units, reads their flags, and checks what a unit does not: it compares the data, the DMX512 slots and the LIN checksum.

**Result: `UNITS_JUDGE {verdict}`**, {len(rows)} settings and {len(ctl)} controls.{NOTE}

| The chip as | Speed | The unit, and what it checks in hardware | Program of the chip | Settings | Amount | Wrong |
|---|---|---|---|---:|---|---:|
{chr(10).join(T)}
{ARB}
## The controls

Something is wrong on purpose: a planted error, two sides set differently, or, on a full CAN bus, the program that never competes for the bus. The control passes if the other side notices: the unit, or our comparison of the data.

| Wrong on purpose | What the unit reported | |
|---|---|---|
{chr(10).join(f"| {CT.get(x['row'], x['row'])} | {x['note']} | {'noticed' if x['verdict'] == 'PASS' else x['verdict']} |" for x in ctl)}

{WHY}## How it was done

- The rows, their amounts and the rules were fixed in the [registration](registration/PREREG_units.md) before the run. Its time stamp was made at {stamp}; the bit was loaded at {t[0]} and the judge spoke at {t[1]} (KST). Run once{', after a first attempt that a tool ended (`first_attempt/`)' if 'first' in opt else ''}.
- Both sides make the characters, frames or bytes from the same seed, so each knows what has to come. The seeds come from a hash.
- The bit is the submitted RTL (`src/` 8c316b21). The programs of the chip are those of `firmware/`. Unchanged are CAN with pauses, I2C, SMBus as host, DMX512, the Protocol Block as SPI device, encoder, servo, and LIN and Modbus at 19,200 bit/s; LIN at 9,600 and Modbus at 115,200 bit/s have other times. The other SPI device, the smart card and the SMBus device have two or three pin numbers changed, that SPI device also a fixed answer delay (on this board the input that sets it is wired to a data line). The SPI controllers have other pin numbers; the one for the Protocol Block comes from the repository's test for it. Two programs are new: a UART that sends back what it receives, and for the full CAN bus a copy of the CAN program that starts together with a node that starts first. For CAN and LIN harts of the second core join the two wires to one bus.
- The test program of the Protocol Block as SPI device moves one transfer and stops, and our script on the board loads its data again each time. So these rows are short.
- A second script, which shares no code with the judge, counts the same lines again and says the same for each row ([`recount/`](recount/recount_out.txt)){', with the corrected rule' if BAD else ''}.

## What was measured before

{notes}

## What it does not show

- No silicon. One microcontroller, one set of wires on a breadboard.
- A unit that finds no error says nothing about how close to its limits a signal was.
- The program on the microcontroller is ours. The controls show that it notices parity, speed, CRC, acknowledge and data errors; not every flag that it reads was raised once.
- Wrong data came to the chip in three kinds of rows only: SMBus writes with a wrong code, Modbus requests with a wrong CRC, and DMX512 packets with a break that is too short. How the other programs take errors was tested in simulation.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its proof; `registration_check.txt`: {ok} of {len(tab)} files of its table are the ones that ran |
| `run/` | the run: the raw lines of the microcontroller (`run_main/`), of the board (`03_logs/`), the judge |
| `development/` | what was measured before the registration; not used for any claim |
| `rerun/`, `corrected/`, `recount/` | the registered judge run again on this copy; the judge with the corrected rule; the second count |
| `tools/` | the registered files, the programs of both sides and the scripts behind this folder |
| `redactions.tsv`, `original_files.sha256` | addresses, home folders and serial numbers were replaced; SHA-256 of every file before that |

Count again, in this folder: `python3 tools/judge_units.py tools/{os.path.basename(plan)} run` and `python3 tools/recount_units.py tools/{os.path.basename(plan)} run/run_main run/03_logs`. The bit is not copied (`bitstream.sha256`).
""")
fl = sorted(os.path.relpath(os.path.join(d, f), EV) for d, _, fs in os.walk(EV) for f in fs); tail = r.stdout.strip().split("\n")[-1]
rec = {"run": NAME, "claims": ["C2", "C7"], "proves": f"Programs of the chip (the submitted RTL as an FPGA emulation) exchange data over wires with hardware units of an STM32G474, which check parity, CRC, acknowledge and edges by themselves: {tail}{'; every setting right, the row that failed is a control with a wrong rule of the judge (summary.md)' if BAD else ''}",
       "commit": {"id": "8c316b21", "note": "src/ tree of the submitted RTL; the bit is an FPGA emulation of it"}, "artifact": {"kind": "FPGA board run", "bit": m}, "result": {"summary": tail},
       "reproduce": "tools/run_units.sh with the registered files; python3 tools/recount_units.py", "outside": [], "files": {f"{NAME}/{f}": sha(rd(f"{EV}/{f}")) for f in fl}}
open(f"{repo}/evidence/receipts/{NAME}.json", "w", encoding="utf8").write(json.dumps(rec, indent=1, ensure_ascii=False))
big = [f for f in fl if os.path.getsize(f"{EV}/{f}") > 1_000_000]
print("EVIDENCE_DONE", NAME, "files", len(fl), "redacted", len(red), "verdict", verdict, "registration", f"{ok}/{len(tab)}", "over 1 MB:", big or "none")
