# run_cmp.py 의 빠르기 스캔(S = T/2)에서 펌웨어마다 양 끝을 제대로 찾는 가장 짧은 비트 길이와 처음 실패하는 자리를 찾는 도구
# usage: table_speed.py <file> [file ...]    a setting is right when both ends are within LIM clocks of the truth and the maps are equal
import re, sys
R, LIM = 50 / 144, float(__import__("os").environ.get("LIM", "3"))
P = re.compile(r"^(\S+) KA SIM T (\S+) S (\S+) lo (-?\d+) hi (-?\d+) off -?\d+ chip ([0-9a-f]{12}) host ([0-9a-f]{12}) n_diff (\d+)")
D = {}
for f in sys.argv[1:]:
    for l in open(f):
        if m := P.match(l):
            t, s = float(m[2]), float(m[3]); e = (int(m[4]) - R * (s - t), int(m[5]) - R * s)
            D.setdefault(m[1], {}).setdefault(t, []).append((max(map(abs, e)) <= LIM and m[8] == "0", *e, int(m[8])))
for n, d in D.items():
    ts = sorted(d, reverse=True); good = None
    for t in ts:
        if not all(x[0] for x in d[t]): break
        good = t
    bad = t if not all(x[0] for x in d[t]) else None
    later = [t for t in ts if bad and t < bad and all(x[0] for x in d[t])]
    print(f"{n:13s} runs {len(next(iter(d.values())))}  right down to T {good} ticks = {good * R if good else 0:.2f} clocks ({good / 144 * 1000 if good else 0:.0f} ns, {144 / good if good else 0:.2f} MHz)"
          + (f"; first wrong at {bad} = {bad * R:.2f}: " + ", ".join(f"{x[1]:+.1f}/{x[2]:+.1f}" + ("" if x[3] == 0 else f" maps differ {x[3]}") for x in d[bad]) + f"; right again at {[int(x) for x in later]}" if bad else "; never wrong"))
