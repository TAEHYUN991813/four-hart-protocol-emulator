# 호스트가 재시작 없이 비트 길이를 바꾸는 시험: 돌리기 전의 맞는 답과 예측(expect), 실행(run), 판정표(table)
# usage: clock_change.py expect            the right answers and the predictions, made before the first run
#        clock_change.py run <out.txt> <name=path.pe:harts> [jit, 1]
#        clock_change.py table <file> [file ...]
import os, re, subprocess, sys, tempfile
sys.dont_write_bytecode = True
RHO = 50 / 144
A = [(t2, t2 / 2) for t2 in (48, 60, 64, 68, 72, 76, 78, 79, 81, 82, 84, 88, 92, 96, 100, 103)]      # from T 80, S 40, before round 8
B = [(t2, t2 / 2) for t2 in (60, 64, 68, 72, 76, 78, 82, 84, 86, 88)]                                 # from T 80, S 40, before round 32
D = (-32, -24, -20, -16, -12, -8, -6, -4, -2, 2, 4, 6, 8, 12, 16, 20, 24, 32)                         # from T 80 after round 47
S1 = (("middle", 40), ("late", 64), ("early", 24))
def cases():
    for t2, s2 in A: yield "A", 80, 40, t2, s2, 8, ""
    for t2, s2 in B: yield "B", 80, 40, t2, s2, 32, ""
    for n, s in S1:
        for d in D:
            if s + d / 2 < 80 + d - 2: yield "C", 80, s, 80 + d, s + d / 2, 48, n
def predict(p, t1, s1, t2, s2, n):
    """first read after the change, wrong or right, as expected before the runs: (launcher, program)"""
    s = RHO * (t2 - t1); half = RHO * t2 / 2 - 2; off = RHO * (s1 - t1 / 2)
    if p in "AB": return "right", "right"
    la = "wrong" if abs(s) < 8 and (4.1 if s < 0 else 4.3) * abs(s) > half else "right"
    if off >= 7: pr = "right"
    elif off >= -3: pr = "wrong" if 7 * abs(s) > half else "right"
    else: pr = "wrong" if s < off - 1 + 4 or abs(s) > half else "right"
    return la, pr
if sys.argv[1] == "expect":
    print("part  T1   S1   T2    S2    | right answer: lower end, upper end [clocks] | prediction: launcher, program")
    for p, t1, s1, t2, s2, at, n in cases():
        a, b = predict(p, t1, s1, t2, s2, n)
        print(f"{p} {n:6s} {t1:3d}  {s1:3d}  {t2:3d}  {s2:5.1f}  | {RHO * (s2 - t2):+7.2f} {RHO * s2:+7.2f} | {a:5s} {b:5s}" + ("" if p in "AB" else "   (first of 8 reads; the other seven right)"))
elif sys.argv[1] == "run":
    H = os.path.dirname(os.path.abspath(__file__)); out, fw = sys.argv[2:4]; jit = sys.argv[4] if len(sys.argv) > 4 else "1"
    sys.path.insert(0, os.environ.get("PEASM", "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/v4_demo_readme_director_20261225/tools"))
    from peasm import assemble
    n, spec = fw.split("=", 1); path, harts = spec.rsplit(":", 1)
    w, lab = assemble(open(path, encoding="utf8").read(), {"TOLD": 0}); hx = tempfile.mktemp(dir="/dev/shm"); open(hx, "w").write("\n".join("%04x" % x for x in w) + "\n")
    with open(out, "a") as f:
        for p, t1, s1, t2, s2, at, m in cases():
            q = subprocess.run([os.environ.get("NL_SIM", "/dev/shm/jane_fastbits/nl_sim2"), f"fw={hx}", f"harts={harts}", "told=0", f"sets={t1},{s1}", f"t2={t2}", f"s2={s2}", f"at={at}", f"use={8 if p == 'C' else 0}", f"jit={jit}"], capture_output=True, text=True)
            for l in q.stdout.splitlines(): f.write(f"{n} {p} {m or '-'} T1 {t1} S1 {s1} T2 {t2} S2 {s2:g} jit {jit} | {l}\n")
            f.flush()
    os.unlink(hx)
else:
    R = {}
    for fn in sys.argv[2:]:
        for l in open(fn):
            h, r = l.split(" | ", 1); a = h.split(); key = (a[1], a[2], int(a[4]), int(a[6]), int(a[8]), float(a[10])); d = R.setdefault(key, {}).setdefault(a[0], {}).setdefault(int(a[12]), {})
            if m := re.match(r"KA SIM T \S+ S \S+ lo (-?\d+) hi (-?\d+) off (-?\d+) .* n_diff (\d+)", r): d["lo"], d["hi"], d["off"], d["n"] = map(int, m.groups())
            if m := re.match(r"USE .* right (\d+) ([01]+)", r): d["use"] = m[2]
    names = []
    for v in R.values(): names += [n for n in v if n not in names]
    tot, big = {}, {}
    for (p, m, t1, s1, t2, s2), v in R.items():
        lo, hi = RHO * (s2 - t2), RHO * s2; txt = []
        for n in names:
            for j, d in sorted(v.get(n, {}).items()):
                if p in "AB":
                    ok = abs(d["lo"] - lo) <= 3 and abs(d["hi"] - hi) <= 3 and d["n"] == 0; txt.append(f"{n} {d['lo']:+d}/{d['hi']:+d} {'right' if ok else 'WRONG'}")
                else:
                    ok = d["use"] == "1" * 8; txt.append(f"{n} off {d['off']:+d} reads {d['use']}")
                a = tot.setdefault((p, m, n), [0] * 5); u = d.get("use", ""); a[0] += ok; a[1] += 1; a[2] += u.count("0"); a[3] += u[:1] == "0"; a[4] += u == "0" + "1" * 7
                if p == "C" and abs(RHO * (t2 - t1)) >= 8: b = big.setdefault(n, [0, 0]); b[0] += u[:1] == "0"; b[1] += 1
        print(f"{p} {m:6s} T {t1} -> {t2:3d} ticks ({RHO * (t2 - t1):+6.2f} clocks), S {s1} -> {s2:g}: ends {lo:+6.2f} {hi:+6.2f} | " + " | ".join(txt))
    for n in names:
        c = [a for (p, m, k), a in tot.items() if p == "C" and k == n]
        if c: tot["C", "all", n] = [sum(x[i] for x in c) for i in range(5)]
    for (p, m, n), a in tot.items(): print(f"SUM {p} {m:6s} {n:10s} right {a[0]} of {a[1]}" + (f", wrong reads {a[2]} of {8 * a[1]}, first read wrong in {a[3]}, only the first in {a[4]}" if p == "C" else ""))
    for n, b in big.items(): print(f"SUM C, changes of 8 clocks or more: {n} first read wrong in {b[0]} of {b[1]}")
