# clkfollow 보드 시험의 덧붙임 검사(ADD1 4 절): 상승 edge 는 첫 상승 edge 와, 하강 edge 는 첫 하강 edge 와만 비교해 배선의 상승/하강 지연 차이를 없애고 A_RF 여유 없이 판정
"""usage: judge_add1_strict.py [--sim] <vcp log> | --selftest <vcp_sim.txt>
Every edge is compared with the first edge of the same direction, so a constant rise/fall difference of
the wires cancels and no allowance A_RF is needed: |(e_j - e_s) - (i_j - i_s) p| rho <= (i_j - i_s) eps + 2 + 1 tick,
s = 0 for rising (even j) and 1 for falling (odd j) edges. RHO from the CAL image as in the main judge.
Last line: CF_STRICT PASS | FAIL | NOT_JUDGED with the counts."""
import math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cf_common as cc
import judge_board_clkfollow as jb


def strict(recs, sim=False):
    out, rhos = [], jb.cal_step(recs, sim, [])
    if len(rhos) < (1 if sim else 2):
        return ["CF_STRICT NOT_JUDGED no CAL"], "NOT_JUDGED"
    rho = sum(x[1] for x in rhos) / len(rhos)
    spread = (max(x[1] for x in rhos) - min(x[1] for x in rhos)) / rho if len(rhos) > 1 else 0.0
    ok = bad = cj = cx = 0
    worst = (0.0,)
    for r in [x for x in recs if x.phase in ("MAIN", "CTL") and x.cmd.startswith("P")]:
        st, inf = jb.frame(r, rho, 0.0, max(spread, 2e-6))
        if st == "unreadable":
            continue
        if st == "wrong":
            bad += r.phase == "MAIN"
            continue
        d, eps, f = [x[1] for x in inf["rows"]], inf["eps"], inf["pc"] - math.floor(inf["pc"])
        q = [(j, d[j] - d[j % 2], (j - j % 2) * eps + cc.JIT2 + cc.Q_TICK * rho) for j in range(2, cc.NCAP)]
        over = [x for x in q if abs(x[1]) > x[2]]
        if r.phase == "MAIN":
            ok += not over; bad += bool(over)
            w = max(q, key=lambda x: abs(x[1]) / x[2])
            worst = max(worst, (abs(w[1]) / w[2], inf["p"], w[0], w[1], w[2]))
            if over:
                out.append(f"STRICT_OUT t {r.t:.3f} p {inf['p']}: {[(j, round(a, 2), round(b, 2)) for j, a, b in over[:4]]}")
        elif cc.CTL_F_LO <= f <= cc.CTL_F_HI:
            cj += 1; cx += abs(q[-1][1]) > q[-1][2] and abs(q[-2][1]) > q[-2][2]
    v = "PASS" if ok and not bad and cj == cx and cj else "FAIL"
    if len(worst) > 1:
        out.append(f"STRICT worst |d|/bound {worst[0]:.3f} at p {worst[1]}, edge {worst[2]}: {worst[3]:+.3f} of {worst[4]:.3f} clocks")
    out.append(f"CF_STRICT {v} main ok {ok} outside_or_wrong {bad}; ctl judged {cj} exceeded {cx} (last rising and last falling edge)")
    return out, v


def selftest(path):
    text = open(path).read(); lines = text.split("\n"); ph, k0 = None, None
    for k, l in enumerate(lines):
        if l.startswith("# ") and " phase " in l: ph = l.split()[3]
        if ph == "MAIN" and l.startswith("CF T ") and k0 is None: k0 = k
    def mod(f):
        ls = list(lines); v = [int(x, 16) for x in ls[k0].split()[2:]]
        ls[k0] = "CF T" + "".join(f" {f(j, x) & 0xFFFF:04x}" for j, x in enumerate(v)); return "\n".join(ls)
    late = round(3.5 / cc.RHO_NOM)
    cases = [("clean", text, "PASS"), ("all falling edges 3.5 clocks early (a wire)", mod(lambda j, x: x - late * (j % 2)), "PASS"),
             ("falling edges 41.. 3.5 clocks more late", mod(lambda j, x: x + late * (j % 2 and j > 40) * 2), "FAIL"),
             ("rate 0.2 clock per period off", mod(lambda j, x: x + round(j * 0.2 / cc.RHO_NOM)), "FAIL")]
    res = [(n, strict(cc.parse(t), True)[1], w) for n, t, w in cases]
    for n, g, w in res: print(f"STRICT_SELFTEST {n}: {g} (want {w})")
    good = all(g == w for _, g, w in res); print("STRICT_SELFTEST", "PASS" if good else "FAIL"); return good


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "--selftest": sys.exit(0 if selftest(a[1]) else 1)
    sim = a[0] == "--sim"; o, v = strict(cc.parse("\n".join(open(p).read() for p in a[sim:])), sim); print("\n".join(o)); sys.exit(0 if v == "PASS" else 1)
