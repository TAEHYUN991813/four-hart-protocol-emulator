# 훑기에서 한도를 벗어난 묶음의 edge 어긋남을 펼쳐 보고, 기울기(주기 오차)와 튐(한 edge 만의 어긋남)을 가르는 조회 도구
import sys, os, math, statistics as st
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import cf_common as cc, judge_board_clkfollow as jb
recs = cc.parse(open(sys.argv[1], errors="replace").read())
cal = jb.cal_step(recs, False, []); rho = sum(x[1] for x in cal) / len(cal)
_, lr, lf = jb.echo_step(recs, False, []); a_rf = math.ceil(abs((sum(lf)/len(lf) - sum(lr)/len(lr)) * rho) * 10) / 10 + 0.1
allm = [r for r in recs if r.phase == "MAIN" and r.cmd.startswith("P")]
bad = []
for n, r in enumerate(allm):
    s, inf = jb.frame(r, rho, a_rf, 2e-6)
    if s in ("out", "wrong"): bad.append((n, r, s, inf))
print(f"bursts {len(allm)} bad {len(bad)} rho {rho:.9f} a_rf {a_rf}")
for n, r, s, inf in bad:
    p = int(r.cmd[1:-1])
    if s == "wrong": print(f"#{n} p {p} WRONG {inf['why']} run {r.run}"); continue
    d = [x[1] for x in inf["rows"]]; up = d[0::2]; dn = d[1::2]
    xs = [2 * k for k in range(32)]; b, a = cc.lsq_slope(xs, up); res = [y - (a + b * x) for x, y in zip(xs, up)]
    prev = allm[n - 1].cmd if n else "-"
    print(f"#{n} p {p} P {inf['pc']:.4f} (prev {prev}) lat {inf['lat']:.2f} slope {b:+.4f} clk/period = {b*256:+.1f}/256, k256 {inf['pc']*256:.2f}, residual max {max(map(abs, res)):.2f} run {r.run}")
    print("   rising d:", " ".join(f"{y:+.1f}" for y in up[::3]))
