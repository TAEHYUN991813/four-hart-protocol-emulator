# 비트 길이 바꾸기 시험에서 돌리기 전 예측과 결과를 펌웨어마다 견주어 예측대로인 수와 어긋난 줄을 내는 도구
# usage: clock_change_check.py <clock_change_expected.txt> <name in the results>=<launcher, program, second or third> <file> [file ...]
#        launcher, program: the two columns of clock_change_expected.txt, with its addition of 07:27:09; second, third: clock_change_expected_2.txt, _3.txt
import re, sys
name, col = sys.argv[2].split("=")
E, G = {}, {}
for l in open(sys.argv[1]):
    if m := re.match(r"([ABC])( \w+| ) +(\d+) +(\d+) +(\d+) +(\S+) +\| .* \| (right|wrong) (right|wrong)", l):
        k = m[1], m[2].strip() or "-", int(m[5]); first = m[7] if col == "launcher" else m[8]
        if col == "second": first = "wrong" if k == ("C", "early", 68) else "right"
        if col == "third": first = "right"
        E[k] = {"right": "11111111", "wrong": "01111111"}[first]
        if k[1] == "early" and k[2] in (48, 56, 60, 64): E[k] = "00000000"
for f in sys.argv[3:]:
    for l in open(f):
        h, r = l.split(" | ", 1); a = h.split()
        if a[0] != name: continue
        t2, s2 = int(a[8]), float(a[10]); k = (a[1], a[2], t2)
        if a[1] in "AB" and (m := re.match(r"KA SIM T \S+ S \S+ lo (-?\d+) hi (-?\d+) .* n_diff (\d+)", r)):
            G[k] = "11111111" if abs(int(m[1]) - 50 / 144 * (s2 - t2)) <= 3 and abs(int(m[2]) - 50 / 144 * s2) <= 3 and m[3] == "0" else "WRONG"
        if m := re.match(r"USE .* right \d+ ([01]+)", r): G[k] = m[1]
tot = {}
for k, want in E.items():
    t = tot.setdefault(k[:2], [0, 0, []]); t[1] += 1; t[0] += G[k] == want
    if G[k] != want: t[2].append(f"{k[2]}: {want} -> {G[k]}")
print(f"{name}: as expected in {sum(t[0] for t in tot.values())} of {sum(t[1] for t in tot.values())} changes")
for (p, m), t in tot.items():
    print(f"  {p} {m:6s} {t[0]:2d} of {t[1]:2d}" + ("; not at T2 (expected -> seen) " + ", ".join(t[2]) if t[2] else ""))
