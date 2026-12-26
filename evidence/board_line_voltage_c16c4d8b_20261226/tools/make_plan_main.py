#!/usr/bin/env python3
# 등록 실행의 시험 목록(plan_main.tsv)을 만드는 도구: 개발 목록의 모든 줄을 그대로 두고, 개발 실행에서 한 단위도 틀리지 않은 칩 프로그램의 줄만 합격 줄로 올리고, 시드는 해시로 새로 정함
"""usage: make_plan_main.py "<seed text>" <development plan.tsv> [<plan.tsv> ...] <development run> [<run> ...]  > plan_main.tsv
A run is an evidence folder (its record is judged again with the judge beside this tool) or a file with the lines of the judge.
The rule was written before any development number was known:

1. Every row of the development plans stays, in the same order and with the same settings. Rows that went badly stay too: they are
   measured again and their numbers are published.
2. All rows that run the same program of the chip belong together. If in all development runs not one unit of them was wrong, they get
   the role 'pass'. One wrong unit, also one that a later try repaired, and all of them stay 'count': a row without an error beside rows
   with errors would only be picked by luck. In the registered run a 'pass' row passes only if again not one unit is wrong.
   One exception: a row of 100 units or more in which not a single unit was right in any development run does not work at all (a
   register that the F446 does not offer while it is held in reset, or a clock that the wires do not carry). It stays 'count' and
   does not speak against the other rows of its program.
3. A row that may repeat a unit (tries above 1) stays 'count', with one exception: if no program of its protocol (SWD, JTAG) qualifies
   by rule 2, this row gets 'pass' if every unit was right at its last try. Every try is published.
4. The kinds jraw and cnod only write down what is found: never 'pass'. The rows 'alive' and 'control' keep their role; every control
   must show its planted error.
5. The seed of a row is the first four bytes of SHA-256("<seed text> <row id>"), so nobody picks it."""
import collections, hashlib, os, re, subprocess, sys

text, args = sys.argv[1], sys.argv[2:]
plans = [a for a in args if a.endswith(".tsv")]
runs = [a.rstrip("/") for a in args if not a.endswith(".tsv")]


def judged(run):
    if not os.path.isdir(run):
        return open(run).read()
    plan, = [f for f in os.listdir(run + "/05_scripts") if f.endswith(".tsv") and f != "plan_park.tsv"]
    judge = os.path.join(os.path.dirname(os.path.abspath(__file__)), "judge_f446dbg.py")
    return subprocess.run([sys.executable, "-B", judge, run + "/05_scripts/" + plan, run + "/run_main"], stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout


assert plans and runs, __doc__
dev = collections.defaultdict(list)                       # row id: (units, right, tries) of each run
for f in runs:
    for m in re.finditer(r"^TALLY (\S+) units=(\d+) right=(\d+) wrong=\d+ tries=(\d+)(?: against=\d+)?$", judged(f), re.M):
        dev[m.group(1)].append(tuple(map(int, m.groups()[1:])))
rows = collections.OrderedDict()
for p in plans:
    for l in open(p, encoding="utf8"):
        if l.strip() and not l.startswith("#"):
            rows.setdefault(l.split("\t")[0], l.rstrip("\n").split("\t"))
counts = lambda r: r[1] not in ("jraw", "cnod") and r[8] == "1" and r[9] != "control"      # its units say something about its program
dead = {i for i, r in rows.items() if int(r[5]) >= 100 and dev[i] and not any(right for _, right, _ in dev[i])}                # does not work at all
dirty = {r[2] for i, r in rows.items() if counts(r) and i not in dead and any(not units == right == tries for units, right, tries in dev[i])}
full = {i for i, r in rows.items() if any(units == int(r[5]) for units, _, _ in dev[i])}   # measured completely at least once
clean = {(r[1][0] == "j", r[2]) for i, r in rows.items() if counts(r) and r[9] != "alive" and i in full and i not in dead and r[2] not in dirty}      # (JTAG?, program)
out = []
for rid, r in rows.items():
    if r[9] in ("count", "pass"):
        jtag = r[1][0] == "j"
        if r[7] == "1":
            good = counts(r) and rid in full and rid not in dead and (jtag, r[2]) in clean
        else:
            good = counts(r) and rid in full and not any(p == jtag for p, _ in clean) and all(units == right for units, right, _ in dev[rid])
        r[9] = "pass" if good else "count"
    r[6] = "%08x" % (int.from_bytes(hashlib.sha256(("%s %s" % (text, rid)).encode()).digest()[:4], "big") or 1)
    out.append(r)
roles = collections.Counter(r[-1] for r in out)
print("# 등록 실행의 시험 목록: make_plan_main.py 가 개발 실행 %d 개의 수로 만듦" % len(runs))
print('# seeds: first four bytes of SHA-256("%s <row id>"); roles: %s' % (text, ", ".join("%d %s" % (roles[k], k) for k in ("alive", "pass", "count", "control"))))
print("# id	kind	prog	half	idle	n	seed	tries	ntrst	role      (half: TCK/SWCLK half period in ticks of 40 ns; seed: hexadecimal; tries: 1 = never repeated)")
for r in out:
    print("\t".join(r))
sys.stderr.write("PLAN_MAIN %d rows: %s; programs without a wrong unit: %s; with: %s; rows without one right unit: %s; rows never measured completely: %s\n" % (
    len(out), dict(roles), sorted(p for _, p in clean) or "none", sorted(dirty) or "none", sorted(dead) or "none", [i for i in rows if i not in full] or "none"))
