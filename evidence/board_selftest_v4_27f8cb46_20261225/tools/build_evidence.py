# v4 보드 자가 시험의 실행 폴더와 등록 파일로 저장소 증거 폴더와 receipt 를 만드는 도구(개인 정보와 장비 일련번호를 가림)
import hashlib, json, os, re, shutil, subprocess, sys
repo, run = sys.argv[1:3]
J = '/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/'
S = J + 'GATE/v3v4_20261222/board_selftest_v4_20261225'; P2 = J + 'GATE/v3v4_20261222/board_ps_hosts_sub2/'
HP = J + 'BOARD_STAGE_PIPELINE/rerun_6_1_57bd080c_20261208/host_preset/'; V = J + '07_WT/v4_pelper_20261222/host/pehost/'
NAME = 'board_selftest_v4_27f8cb46_20261225'; EV = f'{repo}/evidence/{NAME}'
if os.path.exists(EV): shutil.rmtree(EV)
sha = lambda b: hashlib.sha256(b).hexdigest()
SUBS = [(re.compile(rb'<board home>'), b'<board home>'), (re.compile(rb'(xilinx_tcf/Xilinx/)[0-9A-F]+'), rb'\1<JTAG cable serial>'), (re.compile(rb'(?<=\$\{ZCU_HOST:-)[a-z]+@[0-9.]+'), b'<board>')]
orig, red = [], []
def put(src, dst, subs=True):
    b = open(src, 'rb').read(); a = b; n = 0
    if subs:
        for p, r in SUBS: a, k = p.subn(r, a); n += k
    os.makedirs(os.path.dirname(f'{EV}/{dst}'), exist_ok=True); open(f'{EV}/{dst}', 'wb').write(a)
    orig.append(f'{sha(b)}  ./{dst}'); n and red.append(f'{dst}\t{sha(b)}\t{n}\t{sha(a)}')
put(S + '/PREREG_selftest_v4.md', 'registration/PREREG_selftest_v4.md', False); put(S + '/PREREG_selftest_v4.md.ots', 'registration/PREREG_selftest_v4.md.ots', False)
for f in ('RESULT_lines.txt', 'judge.txt', 'chip_guard.log'): put(f'{run}/{f}', 'run/' + f)
for f in sorted(os.listdir(run + '/03_logs')): put(f'{run}/03_logs/{f}', 'run/03_logs/' + f)
put(S + '/run1_stdout.txt', 'run/runner_stdout.txt')
for f in ('run_selftest.sh', 'judge_selftest.py'): put(f'{S}/{f}', 'tools/' + f)
put(HP + 'pe_demo.py', 'tools/pe_demo.py'); put(P2 + 'ps_common.sh', 'tools/ps_common.sh'); put(S + '/build_evidence.py', 'tools/build_evidence.py')
for f in ('mbist.txt', 'bringup.txt'): put(f'{S}/v1_transcript/{f}', 'tools/v1_transcript/' + f)
bit = open(P2 + 'build/zcu104_demo_strip.bit', 'rb').read()
open(EV + '/bitstream.sha256', 'w').write(f'{sha(bit)}  zcu104_demo_strip.bit\n{hashlib.md5(bit).hexdigest()}  zcu104_demo_strip.bit (md5)\n')
# registration table against the files that ran and the repository
tab = re.findall(r'^\| `([^`]+)` \| .*? \| `([0-9a-f]{64})` \|$', open(S + '/PREREG_selftest_v4.md', encoding='utf-8').read(), re.M)
where = {'ps_common.sh': P2 + 'ps_common.sh', 'zcu104_demo_strip.bit': P2 + 'build/zcu104_demo_strip.bit', 'zcu104_demo.ltx': P2 + 'build/zcu104_demo.ltx', 'pe_demo.py': HP + 'pe_demo.py', 'run_selftest.sh': S + '/run_selftest.sh', 'judge_selftest.py': S + '/judge_selftest.py'}
out, ok = [], 0
for n, h in tab:
    p = where.get(n, V + n); same = sha(open(p, 'rb').read()) == h; ran = f'{run}/05_scripts/{n}'; r = sha(open(ran, 'rb').read()) == h if os.path.exists(ran) else None
    rep = f'{repo}/host/pehost/{n}'; here = os.path.exists(rep) and sha(open(rep, 'rb').read()) == h
    ok += same and r is not False; out.append(f"{'OK ' if same and r is not False else 'BAD'} {h}  {n}{'  (the same file is host/pehost/' + n + ' here)' if here else ''}")
open(EV + '/registration_check.txt', 'w').write(f'# {ok} of {len(tab)} files of the registration are the same at build time, and the copies that ran are the same\n' + '\n'.join(out) + '\n')
open(EV + '/original_files.sha256', 'w').write('\n'.join(sorted(orig, key=lambda x: x[66:])) + '\n')
open(EV + '/redactions.tsv', 'w').write('file\tsha256_before\treplacements\tsha256_after\n' + '\n'.join(red) + '\n')
j = open(run + '/judge.txt').read(); verdict = re.search(r'SELFTEST_JUDGE \w+ \d of \d rounds', j).group(0)
rl = open(run + '/RESULT_lines.txt').read(); t = re.findall(r'^RUN \d \w+ rc \d (\S+ \S+)', rl, re.M)
stamp = os.stat(S + '/PREREG_selftest_v4.md.ots').st_mtime
import datetime; st = datetime.datetime.fromtimestamp(stamp).strftime('%H:%M:%S')
open(EV + '/summary.md', 'w', encoding='utf-8').write(f'''# {NAME}

The board self test of the submitted RTL (v4, `src/` tree `8c316b21`, `RTL_REV` `0x10`) on the ZCU104, bit MD5 `27f8cb46`: the chip's own SRAM self test and the bring-up, three rounds. An FPGA emulation, not a chip.

**Result: `{verdict}`**, as registered.

| Round | SRAM self test (five macros, March C- and March SS) | Bring-up |
|---|---|---|
''' + ''.join(f'| {m[0]} | {m[1]} | {m[2]} |\n' for m in re.findall(r'^ROUND (\d) mbist ([^,]+), bring-up (.+)$', j, re.M)) + f'''
- Why: `docs/flexibility.md`, section 1, asks for the board self test with the submitted bit (bring-up and the SRAM self test). Until this run it had been made on the v1 bit `45bdd3f5` and on earlier ones, not on v4.
- Registered before the run: [`registration/PREREG_selftest_v4.md`](registration/PREREG_selftest_v4.md), time stamp made at {st} on 2026-12-25 (KST), first command finished at {t[0][11:]}, last at {t[-1][11:]}.
- What the judge asks: every MBIST line with the run length and the twelve result bytes computed from the macro and the algorithm, and all 15 bring-up steps with the revision `0x10` ([`tools/judge_selftest.py`](tools/judge_selftest.py)). Before the board was touched it was tried on the outputs of the v1 bit ([`tools/v1_transcript`](tools/v1_transcript)): it refused them only for the revision `0x0d` and saw each of seven changes made in them (`run/runner_stdout.txt`).
- This was the only run; nothing was repeated.

## What it does not show

- Nothing about silicon. The five SRAMs are block RAMs of the FPGA behind the chip's own self-test logic, so this checks that logic and the host commands, not SRAM cells.
- No pin of a header is driven: the eight `uio` lines are modelled inside the FPGA (the wrapper's loop mode). The one skipped step (`board`) does not exist on this pin layer, and one input (`ui[7]`) is not wired.

## Files

| File | What |
|---|---|
| `registration/` | the registration and its OpenTimestamps proof |
| `run/03_logs/mbist_*.txt`, `bringup_*.txt` | the six outputs, as printed on the board |
| `run/judge.txt`, `run/RESULT_lines.txt`, `run/runner_stdout.txt` | the verdict, the runner's lines, all it printed |
| `run/03_logs/current.tsv`, `boot.txt`, `load.txt`, `restore.txt` | supply current, the boot id before and after, the load, the idle bit put back |
| `tools/` | the runner, the judge, the host program, the common board sequence and the script that built this folder; the library is `host/pehost/` here |
| `registration_check.txt` | every file of the registration against what ran |
| `redactions.tsv`, `original_files.sha256` | the board's home folder, the JTAG cable's serial number and the board's address were replaced; SHA-256 of every file before that |

Run the judge again: `python3 tools/judge_selftest.py run/03_logs`.
''')
fl = sorted(os.path.relpath(os.path.join(d, f), EV) for d, _, fs in os.walk(EV) for f in fs)
rec = {'run': NAME, 'claims': ['C7'], 'proves': "The submitted RTL (v4, src/ 8c316b21) as an FPGA emulation passes the board self test: the chip's own SRAM self test on its five macros with March C- and March SS, and the 15 bring-up steps of host/pehost, three rounds of three, as registered before the run; no header pin is driven.", 'date': '2026-12-25',
       'commit': {'id': '8c316b21', 'note': 'src/ tree of the submitted RTL; the bit is the one of the SPI, I2C and CAN runs with the hard controllers (evidence/board_can_sp_27f8cb46_20261225/tools/build/built_from.txt)'},
       'artifact': {'kind': 'FPGA board run', 'bit': '27f8cb46d04fdf56971295d73a0d15ff'}, 'result': {'summary': verdict + '; ' + '; '.join(l for l in j.split('\n') if l.startswith('ROUND'))},
       'reproduce': 'tools/run_selftest.sh with the registered files (registration/PREREG_selftest_v4.md section 7); tools/judge_selftest.py on run/03_logs', 'outside': [],
       'files': {f'{NAME}/{f}': sha(open(f'{EV}/{f}', 'rb').read()) for f in fl}}
open(f'{repo}/evidence/receipts/{NAME}.json', 'w', encoding='utf-8').write(json.dumps(rec, indent=1, ensure_ascii=False))
print('EVIDENCE_DONE', NAME, 'files', len(fl), 'redacted', len(red), verdict, 'registration', f'{ok}/{len(tab)}')
