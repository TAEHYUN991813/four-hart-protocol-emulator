# 늦은 핀 시험의 실행 폴더와 등록 파일로 저장소 증거 폴더와 receipt 를 만드는 도구(보드 주소, 홈 폴더, 케이블 일련번호를 가림): build_evidence.py <저장소> <실행 폴더> [실행기의 화면 출력]
import collections, datetime, gzip, hashlib, importlib.util, json, os, re, shutil, subprocess, sys
repo, run = os.path.abspath(sys.argv[1]), sys.argv[2].rstrip('/')
J = '/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/'; P = J + 'GATE/v3v4_20261222/board_pin_late_20261225'
DAY = re.search(r'_(\d{8})_\d{4}$', run).group(1); NAME = 'board_pin_late_29a6e79a_' + DAY; EV = f'{repo}/evidence/{NAME}'
if os.path.exists(EV): shutil.rmtree(EV)
sha = lambda b: hashlib.sha256(b).hexdigest(); rd = lambda p: open(p, 'rb').read()
SUBS = [(re.compile(rb'<board home>'), b'<board home>'), (re.compile(rb'(xilinx_tcf/Xilinx/)[0-9A-Z]+'), rb'\1<JTAG cable serial>'), (re.compile(rb'xilinx@[0-9.]+'), b'<board>'), (re.compile(rb'<pc>'), b'<pc>'),
        (re.compile(rb'(ST-?LINK SN\s*:\s*|/usb-[^ ]*_)[0-9A-F]{16,}'), rb'\1<ST-LINK serial>')]
orig, red = [], []
def put(src, dst, subs=True):
    b = rd(src); a = b; n = 0
    if subs:
        for p, r in SUBS: a, k = p.subn(r, a); n += k
    os.makedirs(os.path.dirname(f'{EV}/{dst}'), exist_ok=True); open(f'{EV}/{dst}', 'wb').write(a)
    orig.append(f'{sha(b)}  ./{dst}'); n and red.append(f'{dst}\t{sha(b)}\t{n}\t{sha(a)}')
for f in ('PREREG_pin_late.md', 'PREREG_pin_late.md.ots'): put(f'{P}/{f}', 'registration/' + f, False)
for f in ('RESULT_lines.txt', 'judge.txt', 'chip_guard.log'): put(f'{run}/{f}', 'run/' + f)
if len(sys.argv) > 3: put(sys.argv[3], 'run/runner_stdout.txt')
for f in sorted(os.listdir(run + '/03_logs')): put(f'{run}/03_logs/{f}', 'run/03_logs/' + f)
for f in sorted(os.listdir(run + '/04_capture_data')):
    if f.endswith('.csv'): put(f'{run}/04_capture_data/{f}', 'run/04_capture_data/' + f, False)
for f in ('run_pin_late.sh', 'pin_board.py', 'pin_late.py', 'pin_edges.pe', 'make_images.py', 'images_pin.json'): put(f'{P}/{f}', 'tools/' + f)
put(J + 'MORNING_RETEST_20261126/ila_cap3.tcl', 'tools/ila_cap3.tcl'); put(P + '/evidence/build_evidence.py', 'tools/build_evidence.py')
for f in ('test_pin_edges.py', 'run_J55_8.txt', 'run_J87_2.txt', 'run_J87_4.txt'): put(f'{P}/sim/{f}', 'sim/' + f)
for f in ('pin_delay.tcl', 'delay.txt'): put(f'{P}/delay/{f}', 'delay/' + f)
E = J + '40_BOARD_EVIDENCE_20261119/'
OLD = [('b1_0ffd4f03_20261126_1928', 'b1_pair'), ('b1_0ffd4f03_20261126_1928', 'b1_pulse'), ('b1_0ffd4f03_20261126_1928', 'b1_raw'), ('regress_7f406b1a_f446_tdo_20261127_0249', 'tdo_C_tdi_rise'),
       ('regress_a84646a5_f446_tdo_20261127_0256', 'tdo_A_in3_fall'), ('regress_a84646a5_f446_tdo_20261127_0256', 'tdo_C_tdi_rise')]
os.makedirs(EV + '/before_the_damage'); put(P + '/evidence/old_captures.py', 'before_the_damage/old_captures.py')
for d, f in OLD:
    b = rd(f'{E}{d}/04_capture_data/{f}.csv'); g = f'before_the_damage/{d}_{f}.csv.gz'; z = gzip.compress(b, 9, mtime=0); open(f'{EV}/{g}', 'wb').write(z); orig.append(f'{sha(b)}  ./{g[:-3]}')
old = subprocess.run([sys.executable, '-I', '-B', EV + '/before_the_damage/old_captures.py'], capture_output=True, text=True, check=True).stdout; open(EV + '/before_the_damage/old_captures.txt', 'w').write(old)
assert 'J55-8 ALL rises {0:24} falls {0:23}\n' in old and 'J87-4 ALL rises {0:44} falls {0:43}\n' in old, old
os.makedirs(EV + '/pc_edges'); put(P + '/evidence/pc_edges/pc_edges.py', 'pc_edges/pc_edges.py')          # the edges of the PC in the second USB run, looked at after the verdict
pce = subprocess.run([sys.executable, '-I', '-B', EV + '/pc_edges/pc_edges.py'], capture_output=True, text=True, check=True).stdout; open(EV + '/pc_edges/pc_edges.txt', 'w').write(pce)
assert 'D- against D+: rise +2.6 ns, fall +1.5 ns' in pce.split('second USB run')[1], pce
bit = rd(J + '02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03_dm/zcu104_demo_dm_strip.bit')
open(EV + '/bitstream.sha256', 'w').write(f'{sha(bit)}  zcu104_demo_dm_strip.bit\n{hashlib.md5(bit).hexdigest()}  zcu104_demo_dm_strip.bit (md5)\n')
# the judge once more, on this copy
r = subprocess.run([sys.executable, '-I', '-B', EV + '/tools/pin_late.py', EV + '/run'], capture_output=True, text=True); assert r.stdout == open(run + '/judge.txt').read(), 'the judge says something else on the copy'
os.makedirs(EV + '/rerun'); open(EV + '/rerun/judge.txt', 'w').write(r.stdout)
# registration table against the files that ran
tab = re.findall(r'^\| `([^`]+)` \| `([0-9a-f]{64})` \|$', open(P + '/PREREG_pin_late.md', encoding='utf-8').read(), re.M); out, ok = [], 0
for n, h in tab:
    q = f'{run}/05_scripts/{os.path.basename(n)}'; now = sha(rd(J + n)) == h; ran = sha(rd(q)) == h if os.path.exists(q) else None
    ok += now and ran is not False; out.append(f"{'OK ' if now and ran is not False else 'BAD'} {h}  {n}")
open(EV + '/registration_check.txt', 'w').write(f'# {ok} of {len(tab)} files of the registration are the same at build time, and the copies that ran are the same\n' + '\n'.join(out) + '\n')
open(EV + '/original_files.sha256', 'w').write('\n'.join(sorted(orig, key=lambda x: x[66:])) + '\n')
open(EV + '/redactions.tsv', 'w').write('file\tsha256_before\treplacements\tsha256_after\n' + '\n'.join(red) + '\n')
# numbers, from the captures through the registered judge
sp = importlib.util.spec_from_file_location('pin_late', P + '/pin_late.py'); pl = importlib.util.module_from_spec(sp); sys.dont_write_bytecode = True; sp.loader.exec_module(pl)
tot = {p: {1: collections.Counter(), 0: collections.Counter()} for p in pl.PINS}
for q in pl.ROUNDS:
    for p in pl.PINS:
        f = f'{EV}/run/04_capture_data/r{q}_{p}.csv'
        for part, y, lag in (pl.edges(pl.load(f), p) if os.path.exists(f) else ()): tot[p][y][lag] += 1
W = {0: 'in the same sample', 1: 'one sample later', None: 'never'}
def say(c): return ', '.join(f"{'all ' if len(c) == 1 else ''}{c[k]} {W.get(k, f'{k} samples later')}" for k in sorted(c, key=lambda v: 99 if v is None else v)) or 'no capture'
verdict = re.search(r'PIN_LATE_JUDGE (\w+)', r.stdout).group(1); rl = open(run + '/RESULT_lines.txt').read(); t = re.findall(r'^(\d\d:\d\d:\d\d) CAPTURE', rl, re.M)
stamp = datetime.datetime.fromtimestamp(os.stat(P + '/PREREG_pin_late.md.ots').st_mtime).strftime('%H:%M:%S on %Y-%m-%d')
day = f'{DAY[:4]}-{DAY[4:6]}-{DAY[6:]}'; U2 = '../board_usb_reenum2_29a6e79a_20261225/summary.md'
MEAN = {
 'LATE': f'''**What it means.** A second pin whose drive and slew settings read back as ones rises later than the pins whose settings read back as written, and no USB cable hangs on it. Neither of the two was late before the damage of 2026-12-22. This supports the inference made after [the second USB run]({U2}): the damaged settings make the D- pin slow, not the chip, the wire or the cable. It is not a proof. We cannot write the right settings into the damaged part and see the pin become fast again.

**What follows.** D- can be moved to J87-4, a pin whose settings read back as written and which was in time here. That needs one change of wires on the breadboard and a new bit.''',
 'NOT_LATE': f'''**What it means.** Damaged settings alone do not make a pin late: J55-8 and J87-4, a healthy pin with a route of the same length, followed the chip alike in every edge. So the inference made after [the second USB run]({U2}), that the damaged settings make the D- pin slow, is not supported here. It is not ruled out either: J55-8 drives 220 ohms and two microcontroller pins, D- drives a USB cable.

**Looked at afterwards, not registered.** In the second USB run the edges that the PC drives reach the FPGA on D- hardly later than on D+: 2.6 ns for the rises and 1.5 ns for the falls, averaged over 110 edges or more of each kind ([`pc_edges/pc_edges.py`](pc_edges/pc_edges.py), output `pc_edges/pc_edges.txt`). So the wire, the connector and the input of the pin pass edges in time, and only the rises that the FPGA itself drives into the cable are 20 to 40 ns late. A driver too weak for a cable would look like this. We have not tested that.''',
 'MIXED': f'''**What it means.** Nothing yet. The pin was late in some rounds and not in others, so this run neither supports nor refutes the inference made after [the second USB run]({U2}).''',
 'INVALID': f'''**What it means.** Nothing. A capture is missing or a pin that should be healthy did not follow, so this run says nothing about the inference made after [the second USB run]({U2}).'''}[verdict]
rows = ''.join(f"| {p.replace('_', '-')} | {s} | {say(tot[p][1])} | {say(tot[p][0])} |\n" for p, s in (('J55_8', 'all ones, though zeros were written'), ('J87_4', 'as written'), ('J87_2', 'as written')))
open(EV + '/summary.md', 'w', encoding='utf-8').write(f'''# {NAME}

Why was one of the two USB pins late when a PC met the chip ([second USB run]({U2}))? The settings of that pin, D- (J55-6), lie in the part of our FPGA that is damaged and read back as all ones. J55-8 is another pin of the same board with the same damage, and it has nothing to do with USB. Here the submitted RTL (v4, `src/` `8c316b21`), as an FPGA emulation, drives J55-8 and two pins with good settings, one at a time, with the same program. The FPGA records the chip's output and the pin every 20 ns.

**Result: `PIN_LATE_JUDGE {verdict}`**, {'as' if verdict == 'LATE' else 'not as'} predicted (`LATE`).

| Pin | Its settings, read back | When it rises after the chip (one sample is 20 ns) | When it falls |
|---|---|---|---|
{rows}
Three rounds, {len(t)} captures, {day} {t[0]} to {t[-1]} (KST), run once. The registration and its OpenTimestamps proof were made at {stamp}: [`registration/PREREG_pin_late.md`](registration/PREREG_pin_late.md) (Korean).

{MEAN}

## How it was done

- The program ([`pin_edges.pe`](tools/pin_edges.pe)) drives one pin to 1 for 320 ns and to 0 for 280 ns, eight times, then to 1 and 0 for 80 ns each, sixteen times. One bit of full-speed USB lasts 83 ns. The first rise comes with the output enable and is not counted.
- The three pins have the same settings in the bit (LVCMOS33, `DRIVE 8`, `SLEW SLOW`, pull-up). The routes inside the FPGA take at most 11.81 ns (J55-8), 11.68 ns (J87-4) and 10.58 ns (J87-2) from the chip's register to the pin (`delay/delay.txt`), so a longer route cannot make a difference of one sample.
- Before the damage J55-8 was in time: in six captures of 2026-11-26 and 27, with earlier RTL, it followed the chip within the same sample in all 24 rises and all 23 falls, and so did J87-4 in 44 rises and 43 falls (`before_the_damage/`). The registration says five captures; the counts are the same, one folder holds two.
- In this pin layout the chip does not drive the two USB pins.

## What it does not show

- J55-8 and D- do not carry the same load: 220 ohms and two microcontroller pins here, 33 ohms and a USB cable there. The delays of the two pins need not be equal.
- Differences below 20 ns are not seen. A rise that comes one sample later is not a fault by itself: J87-4, whose settings are good, shows it here too, and both pins rose within the same sample in the older captures, made with other bits.
- Nothing about the chip itself: these are pins of our FPGA board.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its OpenTimestamps proof |
| `run/04_capture_data/` | the nine captures, 16,384 samples each |
| `run/judge.txt`, `rerun/judge.txt` | the verdict, and the same judge run again on this copy |
| `run/RESULT_lines.txt`, `run/03_logs/` | the runner's lines and what the board and the capture tool printed |
| `tools/` | the runner, the program, the judge (`--selftest`: 12 cases) and the script that built this folder |
| `sim/`, `delay/` | the program in simulation, the delays inside the FPGA |
| `before_the_damage/` | the six older captures and the script that counts J55-8 and J87-4 in them |
| `pc_edges/` | the edges of the PC in the second USB run, measured afterwards |
| `registration_check.txt` | every file of the registration against what ran ({ok} of {len(tab)} the same) |
| `redactions.tsv`, `original_files.sha256` | the board's address and home folder and the serial numbers of the cables were replaced; SHA-256 of every file before that |

Run the judge again: `python3 tools/pin_late.py run`. The bit is not copied (`bitstream.sha256`).
''')
fl = sorted(os.path.relpath(os.path.join(d, f), EV) for d, _, fs in os.walk(EV) for f in fs)
rec = {'run': NAME, 'claims': ['C7'], 'proves': {'LATE': 'A pin of the FPGA board whose drive and slew settings read back as ones (J55-8, not a USB pin) rises later after the chip than two pins with good settings, in three of three rounds. It supports the inference that the same damage makes the D- pin of the USB runs late; it does not prove it.',
       'NOT_LATE': 'A pin of the FPGA board whose drive and slew settings read back as ones (J55-8, not a USB pin, light load) is not later than a pin with good settings and a route of the same length, in three of three rounds. The inference that this damage makes the D- pin of the USB runs late is not supported, and not ruled out for the load of a USB cable.'}.get(verdict, 'Nothing: the run ended ' + verdict + '.'), 'date': day,
       'commit': {'id': '8c316b21', 'note': 'src/ tree of the submitted RTL; the bit is an FPGA emulation of it'}, 'artifact': {'kind': 'FPGA board run', 'bit': hashlib.md5(bit).hexdigest()},
       'result': {'summary': f'PIN_LATE_JUDGE {verdict}; ' + '; '.join(f"{p.replace('_', '-')} rises {say(tot[p][1])}, falls {say(tot[p][0])}" for p in ('J55_8', 'J87_4', 'J87_2')) + ' (one sample is 20 ns)'},
       'reproduce': 'tools/run_pin_late.sh with the registered files (registration/PREREG_pin_late.md section 8); python3 tools/pin_late.py run; python3 -I before_the_damage/old_captures.py', 'outside': [],
       'files': {f'{NAME}/{f}': sha(rd(f'{EV}/{f}')) for f in fl}}
os.makedirs(f'{repo}/evidence/receipts', exist_ok=True); open(f'{repo}/evidence/receipts/{NAME}.json', 'w', encoding='utf-8').write(json.dumps(rec, indent=1, ensure_ascii=False))
print('EVIDENCE_DONE', NAME, 'files', len(fl), 'redacted', len(red), 'verdict', verdict, 'registration', f'{ok}/{len(tab)}')
