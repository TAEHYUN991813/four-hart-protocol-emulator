#!/usr/bin/env python3
# 개발 측정(i2c_g474_pc.py dev)의 원자료에서 설정마다 훑기의 아래 끝과 칩이 잰 주기를 읽어 예측 상수 KP, KLO 를 셈하는 스크립트(등록 전, 판정 아님)
"""usage: python3 dev_constants_i2c_g474.py <raw file> [...]
For each setting: KP_i = mean period the chip measured - (SCL low + high) / 20 ns, KLO_i = lo of the host's sweep, KHI_i = hi of the host's sweep - SCL low / 20 ns
(where hi lies inside the sweep). Prints every setting, the means and the spread; the means (rounded to 0.01) are the constants to write into make_plan_i2c_g474.py."""
import re, statistics, sys
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))
import make_plan_i2c_g474 as mp
from judge_i2c_g474 import runs
T, SW, PER = {}, {}, {}                                     # by (file, setting)
for n, p in enumerate(sys.argv[1:], 1):
    for l in open(p):
        c = l.split()
        if not c or c[0] not in ("INIT", "SWEEP", "AUTO"): continue
        k = (n, int(c[1]))
        if c[0] == "INIT": m = re.search(r"timingr=0x([0-9A-Fa-f]{8})", l); T[k] = int(m.group(1), 16) if m else None
        elif c[0] == "SWEEP": SW[k] = runs(c[4], int(c[3]), int(c[2]))
        else: PER.setdefault(k, []).append(float(c[8]))
kp, klo, khi = [], [], []
for d in T:
    if T[d] is None or d not in SW or SW[d] is None or d not in PER: print("setting %s: incomplete" % (d,)); continue
    tp, tl, th, f = mp.nominal(T[d]); lo, hi = SW[d]; per = statistics.mean(PER[d])
    a, b, c = per - (tl + th) / 20e-9, lo, hi - tl / 20e-9 if hi < 126 else None; kp.append(a); klo.append(b); c is None or khi.append(c)
    print("setting %s 0x%08X %d Hz, low %.1f high %.1f clocks: sweep %d..%s, chip period %.3f (spread %.3f over %d), KP_i %.3f, KLO_i %d, KHI_i %s" % ("/".join(map(str, d)), T[d], f, tl / 20e-9, th / 20e-9, lo, hi if c is not None else "beyond", per, max(PER[d]) - min(PER[d]), len(PER[d]), a, b, "-" if c is None else "%.2f" % c))
if kp and khi:
    r = lambda v: (round(statistics.mean(v), 2), max(v) - min(v))
    print("DEV_CONSTANTS KP %.2f KLO %.2f KHI %.2f largest spread KP %.2f KLO %.2f KHI %.2f over %d settings, %d of them with the late end inside the sweep" % (r(kp)[0], r(klo)[0], r(khi)[0], r(kp)[1], r(klo)[1], r(khi)[1], len(kp), len(khi)))
