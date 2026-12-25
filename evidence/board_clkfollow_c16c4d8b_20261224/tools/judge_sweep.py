# clkfollow 전 주기 훑기(ADD2)의 판정기: 모든 정수 주기마다 읽힌 묶음이 등록한 한도와 엄격한 한도 안인지, k = 0 대조가 한도를 넘는지 센다
"""usage: judge_sweep.py <vcp log> [--periods <p> ...] | --selftest
The rule per burst is judge_board_clkfollow.frame() (registered, A_RF from the ECHO step) and the ADD1 strict
rule (each edge against the first edge of the same direction, no A_RF). RHO is the mean of all CAL sets.
Last line: CF_SWEEP AGREES | DIFFERS | TOO_FEW | NOT_JUDGED with the counts."""
import collections, math, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cf_common as cc
import judge_board_clkfollow as jb
import sweep_lists as sl

UNREAD_MAX = 0.01      # share of bursts the G474 side may lose


def strict_over(inf, rho):
    d, eps = [x[1] for x in inf["rows"]], inf["eps"]
    q = [(abs(d[j] - d[j % 2]) / ((j - j % 2) * eps + cc.JIT2 + cc.Q_TICK * rho), j, d[j] - d[j % 2]) for j in range(2, cc.NCAP)]
    return max(q)


def judge(recs, periods):
    out = []
    e_ok, lr, lf = jb.echo_step(recs, False, []); cal = jb.cal_step(recs, False, [])
    if not e_ok or len(cal) < 8:
        return [f"CF_SWEEP NOT_JUDGED echo {'PASS' if e_ok else 'FAIL'} cal sets {len(cal)}"], "NOT_JUDGED"
    rho = sum(x[1] for x in cal) / len(cal); spread = (max(x[1] for x in cal) - min(x[1] for x in cal)) / rho
    guard = max(spread, 2e-6); a_rf = math.ceil(abs((sum(lf) / len(lf) - sum(lr) / len(lr)) * rho) * 10) / 10 + 0.1
    out.append(f"RHO {rho:.9f} clocks per tick from {len(cal)} CAL sets, spread {spread * 1e6:.2f} ppm; A_RF {a_rf:.1f} clocks (registered rule, falling edges only)")
    good = collections.Counter(); n = bad = sbad = unread = whole = 0; edges = 0
    worst, sworst, ppm = (0.0,), (0.0,), []
    for r in recs:
        if r.phase != "MAIN" or not r.cmd.startswith("P"): continue
        n += 1; st, inf = jb.frame(r, rho, a_rf, guard); p = int(r.cmd[1:-1])
        if st == "unreadable": unread += 1; continue
        if st == "wrong":
            bad += 1; out.append(f"SWEEP_WRONG t {r.t:.3f} p {p}: {inf['why']}"); continue
        edges += cc.NCAP; whole += inf["int"]; s = strict_over(inf, rho); w = inf["worst"]
        worst = max(worst, (abs(w[1]) / w[2], p, w[0], w[1])); sworst = max(sworst, (s[0], p, s[1], s[2])); ppm.append(abs(inf["rows"][62][1]) / 62)
        if st == "out": bad += 1; out.append(f"SWEEP_OUT t {r.t:.3f} p {p}: {[(i, round(d, 2), round(b, 2)) for i, d, b in inf['outside'][:4]]}")
        elif s[0] > 1: sbad += 1; out.append(f"SWEEP_STRICT_OUT t {r.t:.3f} p {p}: edge {s[1]} {s[2]:+.2f} clocks, {s[0]:.3f} of the bound")
        else: good[p] += 1
    miss = [p for p in periods if not good[p]]
    cj = cx = cu = 0
    for r in recs:
        if r.phase != "CTL" or not r.cmd.startswith("P"): continue
        st, inf = jb.frame(r, rho, a_rf, guard); f = (int(r.cmd[1:-1]) * rho) % 1.0
        if st == "unreadable": cu += 1; continue
        if not cc.CTL_F_LO <= f <= cc.CTL_F_HI: continue
        cj += 1; hit = st == "out" and abs(inf["rows"][-1][1]) > inf["rows"][-1][2]; cx += hit
        if not hit: out.append(f"SWEEP_CTL_INSIDE t {r.t:.3f} p {r.cmd[1:-1]} f {f:.3f}")
    if ppm:
        out.append(f"SWEEP bursts {n}, edges judged {edges}, whole-number periods (wider EPS) {whole}; error of the mean period (rising edges 0 and 62): largest {max(ppm):.4f} clock, mean {sum(ppm) / len(ppm):.4f} clock")
        out.append(f"SWEEP worst |d|/bound: registered {worst[0]:.3f} (p {worst[1]}, tick {worst[2]}, {worst[3]:+.2f} clocks), strict {sworst[0]:.3f} (p {sworst[1]}, edge {sworst[2]}, {sworst[3]:+.2f} clocks)")
    if miss: out.append(f"SWEEP periods without a burst inside both bounds: {len(miss)}, first {miss[:10]}")
    v = "DIFFERS" if bad or sbad or cj != cx else "TOO_FEW" if miss or cj < 100 or unread > UNREAD_MAX * n else "AGREES"
    out.append(f"CF_SWEEP {v} periods {len(periods) - len(miss)} of {len(periods)}, bursts inside {sum(good.values())}, outside_or_wrong {bad}, strict_only_outside {sbad}, unreadable {unread}; ctl judged {cj} exceeded {cx} unreadable {cu}")
    return out, v


def model(periods, ctl, fault=None, rho=0.3472327):
    """a VCP log a correct chip and G474 would give (edges +-1 clock around k / 256, tick floor), with one fault"""
    rnd = random.Random(7); L = []; t = 1.0
    def head(ph, img, k): L.append(f"# {t:.3f} phase {ph} image {img} round {k}")
    def burst(p, k0, f=None):
        P = p * rho; k = math.floor(P) if k0 else P + rnd.uniform(-0.9, 0.9) / 16; T0 = 2 + 64 * p + (2 * P + 10 + 12.3) / rho; e = []
        for j in range(64):
            x = T0 + (j * k + rnd.uniform(-1, 1) - (3.6 if j % 2 else 0)) / rho
            if f == "rate": x += j * 0.12 / rho
            if f == "late" and j == 30: x += 7 / rho
            e.append(math.floor(x))
        if f == "lost": e.pop()
        L.append(f"# {t:.3f} send P{p};"); L.append(cc.fmt_run(p, p // 2, e, 0, upd=65 if f == "upd" else 66).rstrip("\n"))
    head("ECHO", "cf_echo", 1)
    for p in cc.ECHO_PERIODS:
        e = [2 + (j // 2) * p + (p // 2 if j % 2 else 0) + (25 if j % 2 else 35) for j in range(64)]
        L.append(f"# {t:.3f} send P{p};"); L.append(cc.fmt_run(p, p // 2, e, 66).rstrip("\n"))
    head("CAL", "cf_cal", 1)
    for k in range(8):
        L.append(f"# {t:.3f} send C"); L.append(cc.fmt_cal([math.floor(100 + j * 20000 / rho) for j in range(64)], 0).rstrip("\n"))
    head("MAIN", "cf_main", 1); mid = len(periods) // 2
    for i, p in enumerate(periods):
        if fault == "missing" and i == mid: continue
        burst(p, False, fault if i == mid else None)
    head("CTL", "cf_ctl", 1); hit = False
    for p in ctl:
        f = (p * rho) % 1; like = fault == "ctl" and not hit and 0.3 < f < 0.8; hit |= like; burst(p, not like)
    return "\n".join(L) + "\n"


def selftest():
    ps = sorted(random.Random(3).sample(sl.ALL, 1500)); ctl = sl.ctl_list()[:200]; res = []
    for f, want in ((None, "AGREES"), ("rate", "DIFFERS"), ("late", "DIFFERS"), ("lost", "DIFFERS"), ("missing", "TOO_FEW"), ("upd", "TOO_FEW"), ("ctl", "DIFFERS")):
        o, v = judge(cc.parse(model(ps, ctl, f)), ps); res.append(v == want); print(f"SWEEP_SELFTEST {f or 'clean'}: {v} (want {want})")
    a = sorted(p for b in range(1, sl.BLOCKS + 1) for p in sl.block(2, b)); res.append(a == sl.ALL); print(f"SWEEP_SELFTEST the blocks of a sweep hold every period once: {a == sl.ALL}")
    print("SWEEP_SELFTEST", "PASS" if all(res) else "FAIL", len(res), "cases"); return all(res)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "--selftest": sys.exit(0 if selftest() else 1)
    ps = [int(x) for x in a[a.index("--periods") + 1:]] if "--periods" in a else sl.ALL
    o, v = judge(cc.parse(open(a[0], errors="replace").read()), ps); print("\n".join(o)); sys.exit(0 if v == "AGREES" else 1)
