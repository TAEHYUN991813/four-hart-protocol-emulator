# r7_full ADD1: 끊긴 여덟 run 의 첫 로그가 "PC 의 Linux 가 꺼져서 끊긴 것" 의 조건을 모두 지키는지 보는 검사: check_cutoff.py <회귀 폴더>
import re, sys, hashlib
R = sys.argv[1]; A = R + '/add1_cutoff'; bad = 0
remote = {l.split()[0]: l.split() for l in open(A + '/remote_first_logs.txt')}
down = re.search(r'^Dec 25 (\d\d:\d\d:\d\d\.\d+) \S+ systemd-logind\[\d+\]: System is powering down', open(A + '/wsl_journal.txt').read(), re.M).group(1)
sec = lambda t: sum(float(x) * k for x, k in zip(t.split(':'), (3600, 60, 1)))
exp = {}
for l in open(R + '/expected_tests_r5.tsv'):
    c = l.rstrip('\n').split('\t'); exp.setdefault(c[0], []).append(c)
print(f'the Linux instance began to power down at {down}')
for n, w in remote.items():
    raw = open(f'{A}/first_attempts/{n}.log', 'rb').read(); s = raw.decode('utf8', 'replace'); why = []
    if hashlib.md5(raw).hexdigest() != w[w.index('md5') + 1]: why.append('the copy differs from the file on the PC')
    last = sec(w[w.index('log_written') + 2]) - sec(down)
    if not 0 <= last <= 5: why.append(f'last written {last:.2f} s after the power down')
    if w[w.index('xml') + 1] != 'none' or w[w.index('done') + 1] != 'none': why.append('it left a result file or an end marker')
    if not re.search(r'make: \*\*\* \[[^\n]*: sim\] Terminated\s*$', s): why.append('the last line is not make: Terminated')
    f = re.findall(r'^\s*([0-9.]+)ns WARNING +cocotb\.regression +(\S+) failed *$', s, re.M); p = re.findall(r'^\s*([0-9.]+)ns INFO +cocotb\.regression +(\S+) passed *$', s, re.M)
    if len({t for t, _ in f}) != 1: why.append('the failed lines are not all at one simulated time')
    if any(float(t) > float(f[0][0]) for t, _ in p): why.append('a test passed after them')
    rows = re.findall(r'\*\* (\S+) +(PASS|FAIL|SKIP) +([0-9.]+) +([0-9.]+) +\S+ +\*\*', s); run = [r for r in rows if r[1] == 'FAIL' and float(r[2]) > 0]; never = [r for r in rows if r[1] == 'FAIL' and float(r[2]) == 0]
    if len(run) > 1: why.append(f'{len(run)} tests were running at the end')
    if len(run) + len(never) != len(f): why.append('the table and the failed lines differ')
    if re.search(r'AssertionError(?! messages)|Traceback|SimTimeoutError|^\s*[0-9.]+ns +(ERROR|CRITICAL)', s, re.M): why.append('an error of its own')
    bad += bool(why)
    print(f"{'CUT_OFF' if not why else 'NOT_SHOWN'} {n}: passed before {len(p)}, running {[r[0].split('.')[-1] for r in run]}, not started {len(never)}, last line of the log {last:.2f} s after the power down began {'; '.join(why)}")
print(f"CHECK_CUTOFF {'PASS' if not bad and len(remote) == 8 else 'FAIL'}: {len(remote) - bad} of {len(remote)} runs were cut off by the power down and by nothing else")
