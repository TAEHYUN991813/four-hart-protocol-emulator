# clkfollow 보드 시험의 판정기: G474 VCP 원문만 처음부터 읽어 배선(메아리)·시계비(CAL)·본 측정(MAIN)·k = 0 대조(CTL)를 등록한 규칙으로 판정
"""usage:
  judge_board_clkfollow.py <vcp log> [<vcp log> ...]      board run (PREREG_board_clkfollow 4)
  judge_board_clkfollow.py --sim <vcp_sim.txt>            the same rules on the simulation's text: no count
                                                          minimums, CAL from fewer edges (the prediction)
  judge_board_clkfollow.py --selftest <vcp_sim.txt>       the faults of 4.7 must be caught
  judge_board_clkfollow.py --gate echo|cal <vcp log>      the runner's gates before the measurement (GATE ... PASS|FAIL)
Last line: CF_JUDGE AGREES | DIFFERS | TOO_FEW | NOT_JUDGED (echo or CAL failed: a wiring or set-up
problem, not a chip result), with the counts. The rules are in cf_common.py and PREREG 4; nothing is
fitted to the measured edges except RHO (CAL image) and A_RF (echo image), both from their own steps.
"""
import math
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cf_common as cc  # noqa: E402

ECHO_CHIP_LAT = 4.99   # chip-only echo latency in clocks, simulation TRUE ECHO lines (rise and fall means 4.97 to 5.00)


def echo_step(recs, sim, out):
    ok, lat_r, lat_f, n = True, [], [], 0
    for r in [x for x in recs if x.phase == "ECHO" and x.cmd.startswith("P")]:
        n += 1
        good, why = r.readable_g474()
        p, h = (r.run[0], r.run[1]) if r.run else (0, 0)
        if good and (len(r.caps) != cc.NCAP or r.run[7] != 2 * cc.REF_EDGES - cc.NCAP):
            good, why = False, f"{len(r.caps)} edges, X {r.run[7]} (want 64 and 66)"
        if good:
            lat = []
            for j, c in enumerate(r.caps):
                ref = 2 + (j // 2) * p + (h if j % 2 else 0)
                lat.append((c - ref) % cc.WRAP)
            if max(lat) > cc.ECHO_LAT_MAX:
                good, why = False, f"latency {min(lat)}..{max(lat)} ticks (want 0..{cc.ECHO_LAT_MAX})"
            lat_r += lat[0::2]
            lat_f += lat[1::2]
        out.append(f"ECHO p {p}: {'OK' if good else 'FAIL ' + why}")
        ok &= good
    if n < (1 if sim else len(cc.ECHO_PERIODS)):
        ok = False
        out.append(f"ECHO only {n} bursts")
    return ok, lat_r, lat_f


def cal_step(recs, sim, out):
    rhos = []
    for r in [x for x in recs if x.phase == "CAL" and x.cmd == "C"]:
        good, why = r.readable_g474()
        need = 3 if sim else cc.NCAP
        if good and len(r.caps) < need:
            good, why = False, f"{len(r.caps)} edges (want {need})"
        if good:
            e = cc.unwrap_free(r.caps)
            gaps = [b - a for a, b in zip(e, e[1:])]
            nom = cc.CAL_N / cc.RHO_NOM
            if min(gaps) < 0.98 * nom or max(gaps) > 1.02 * nom:
                good, why = False, f"gaps {min(gaps)}..{max(gaps)} ticks (want within 2 % of {nom:.0f})"
            else:
                s, a = cc.lsq_slope(list(range(len(e))), e)
                rho = cc.CAL_N / s
                res = max(abs(y - (a + s * k)) for k, y in enumerate(e)) * rho
                if res > 2.5:
                    good, why = False, f"residual {res:.2f} clocks (want 2.5 or less)"
                else:
                    rhos.append((r.t, rho, res))
        out.append(f"CAL {r.t:.3f}: " + (f"OK rho {rhos[-1][1]:.9f} clocks/tick, max residual {rhos[-1][2]:.2f} clocks"
                                         if good else "FAIL " + why))
    return rhos


def frame(r, rho, a_rf, guard_rel):
    """(status, info) of one MAIN or CTL burst. status: unreadable | wrong | ok (all edges in the bound) |
    out (some edge outside)."""
    good, why = r.readable_g474()
    if not good:
        return "unreadable", {"why": why}
    p = r.run[0]
    pc = p * rho
    if len(r.caps) != cc.NCAP or r.run[7] != 0:
        return "wrong", {"why": f"{len(r.caps)} edges captured, {r.run[7]} more (want 64 and 0)", "p": p, "pc": pc}
    t_last = 2 + (cc.REF_EDGES - 1) * p
    e = cc.unwrap_after(t_last, r.caps)
    guard = 0.005 + pc * guard_rel
    eps = cc.eps_of(pc, guard)
    rows = []
    for j, t in enumerate(e):
        i = j + cc.FIRST_TICK
        d = ((t - e[0]) - (i - cc.FIRST_TICK) * p) * rho
        rows.append((i, d, cc.bound(i, eps, rho, a_rf, j % 2 == 1)))
    lat = (e[0] - t_last) * rho - cc.FIRST_TICK * pc
    ppm = ((e[-1] - e[0]) / (cc.NCAP - 1) - p) / p * 1e6
    outside = [(i, d, b) for i, d, b in rows[1:] if abs(d) > b]
    worst = max(rows[1:], key=lambda x: abs(x[1]) / x[2])
    return ("out" if outside else "ok"), {"p": p, "pc": pc, "rows": rows, "lat": lat, "ppm": ppm, "outside": outside,
                                          "worst": worst, "eps": eps, "int": eps > cc.EPS_READ}


def judge(recs, sim=False):
    out = []
    ids = sorted({r.clk for r in recs if r.clk})
    out.append(f"G474 clock: {ids if ids else 'no CF ID line'}")
    e_ok, lat_r, lat_f = echo_step(recs, sim, out)
    rhos = cal_step(recs, sim, out)
    c_ok = len(rhos) >= (1 if sim else 2)
    rho = sum(x[1] for x in rhos) / len(rhos) if rhos else cc.RHO_NOM
    spread = (max(x[1] for x in rhos) - min(x[1] for x in rhos)) / rho if len(rhos) > 1 else 0.0
    if rhos and abs(rho / cc.RHO_NOM - 1) > 0.02:
        c_ok = False
        out.append(f"CAL rho {rho:.9f} is more than 2 % from {cc.RHO_NOM:.9f}")
    guard_rel = max(spread, 2e-6)
    a_rf, d_echo = 0.0, None
    if lat_r and lat_f:
        df = (sum(lat_f) / len(lat_f) - sum(lat_r) / len(lat_r)) * rho
        a_rf = math.ceil(abs(df) * 10) / 10 + 0.1
        d_echo = (sum(lat_r) + sum(lat_f)) / (len(lat_r) + len(lat_f)) * rho
        out.append(f"ECHO latency mean {d_echo:.3f} clocks (rise {sum(lat_r) / len(lat_r) * rho:.3f}, fall "
                   f"{sum(lat_f) / len(lat_f) * rho:.3f}); A_RF = {a_rf:.1f} clocks on falling edges")
        out.append(f"LAT expected (not judged): 10 + ({d_echo:.3f} - {ECHO_CHIP_LAT}) = {10 + d_echo - ECHO_CHIP_LAT:.3f} clocks, "
                   f"+-2 clocks of the chip and about 1 tick")
    out.append(f"RHO {rho:.9f} chip clocks per tick from {len(rhos)} CAL sets, spread {spread * 1e6:.2f} ppm "
               f"(nominal {cc.RHO_NOM:.9f}, {(rho / cc.RHO_NOM - 1) * 1e6:+.1f} ppm)")
    if not (e_ok and c_ok):
        out.append(f"CF_JUDGE NOT_JUDGED echo {'PASS' if e_ok else 'FAIL'} cal {'PASS' if c_ok else 'FAIL'}")
        return out, "NOT_JUDGED"
    # MAIN
    per = {}
    wrong = []
    for r in [x for x in recs if x.phase == "MAIN" and x.cmd.startswith("P")]:
        st, inf = frame(r, rho, a_rf, guard_rel)
        p = int(r.cmd[1:-1])
        per.setdefault(p, []).append((st, inf))
        if st in ("wrong", "out"):
            wrong.append((r.t, p, st, inf.get("why") or inf["outside"][:3]))
    out.append("MAIN  p_tick  P_clk      frac   int  ok/out/wrong/unread  worst |d|/bound (i, d, bound)   ppm mean (bound)   lat clk")
    n_ok = n_bad = n_unr = 0
    short = []
    for p in sorted(per):
        v = per[p]
        ok = [i for s, i in v if s == "ok"]
        bad = [i for s, i in v if s in ("out", "wrong")]
        unr = len([1 for s, _ in v if s == "unreadable"])
        n_ok += len(ok); n_bad += len(bad); n_unr += unr
        rd = [i for s, i in v if s in ("ok", "out")]
        if len(ok) + len(bad) < (1 if sim else 4):
            short.append(p)
        if rd:
            w = max(rd, key=lambda i: abs(i["worst"][1]) / i["worst"][2])["worst"]
            pc = rd[0]["pc"]
            ppm = sum(i["ppm"] for i in rd) / len(rd)
            pb = (rd[0]["eps"] + (cc.JIT2 + cc.Q_TICK * rho + a_rf) / (cc.NCAP - 1)) / pc * 1e6
            lat = sum(i["lat"] for i in rd) / len(rd)
            out.append(f"MAIN {p:7d} {pc:10.4f} {pc - math.floor(pc):6.3f}  {'yes' if rd[0]['int'] else 'no ':3s}  "
                       f"{len(ok):3d}/{len([1 for s, _ in v if s == 'out']):3d}/{len([1 for s, _ in v if s == 'wrong']):3d}/{unr:3d}"
                       f"           {abs(w[1]) / w[2]:.3f} ({w[0]}, {w[1]:+.3f}, {w[2]:.3f})     {ppm:+10.1f} ({pb:7.1f})   {lat:7.3f}")
        else:
            out.append(f"MAIN {p:7d}  no readable burst ({len(v)} sent)")
    if not sim:
        missing = [p for p in cc.PERIODS if p not in per]
        short += missing
    for t, p, st, why in wrong[:20]:
        out.append(f"MAIN_WRONG t {t:.3f} p {p} {st}: {why}")
    # CTL
    out.append("CTL   p_tick  P_clk      f      judged  i_sure  first outside  d_65 (bound)   result")
    cj = cx = 0
    ctl_bad = []
    for r in [x for x in recs if x.phase == "CTL" and x.cmd.startswith("P")]:
        st, inf = frame(r, rho, a_rf, guard_rel)
        p = int(r.cmd[1:-1])
        pc = p * rho
        f = pc - math.floor(pc)
        judged = cc.CTL_F_LO <= f <= cc.CTL_F_HI
        if st == "unreadable":
            out.append(f"CTL  {p:7d} {pc:10.4f} {f:6.3f}  unreadable ({inf['why']})")
            continue
        isure = cc.i_sure_ctl(f, rho, a_rf) if f > cc.EPS_READ else None
        if st == "wrong":
            res = "WRONG " + inf["why"]
            exceed = False
        else:
            rows = inf["rows"]
            first = next((i for i, d, b in rows[1:] if abs(d) > b), None)
            inside = [i for i, d, b in rows if isure and i >= isure and abs(d) <= b]
            exceed = bool(isure) and not inside and abs(rows[-1][1]) > rows[-1][2]
            res = ("EXCEEDS" if exceed else f"INSIDE at i {inside[:5]}") if judged else "not judged"
        if judged:
            cj += 1
            cx += exceed
            if not exceed:
                ctl_bad.append((p, res))
        d65 = f"{inf['rows'][-1][1]:+8.3f} ({inf['rows'][-1][2]:.3f})" if st != "wrong" else "-"
        fo = next((i for i, d, b in inf["rows"][1:] if abs(d) > b), None) if st != "wrong" else None
        out.append(f"CTL  {p:7d} {pc:10.4f} {f:6.3f}  {'yes' if judged else 'no ':3s}     {isure if isure else '-'!s:6s}  "
                   f"{fo if fo else '-'!s:13s}  {d65}   {res}")
    verdict = "AGREES"
    if n_bad or ctl_bad:
        verdict = "DIFFERS"
    elif short or (not sim and (cj < 8 or n_unr > 0.05 * (n_ok + n_bad + n_unr))):
        verdict = "TOO_FEW"
    out.append(f"CF_JUDGE {verdict} main ok {n_ok} outside_or_wrong {n_bad} unreadable {n_unr}; ctl judged {cj} exceeded {cx}"
               + (f"; periods short of 4 readable bursts: {short}" if short else ""))
    return out, verdict


def selftest(path):
    """4.7: the clean simulation text is AGREES; each fault below must change the verdict."""
    text = open(path).read()
    base = judge(cc.parse(text), sim=True)[1]
    lines = text.split("\n")
    res = [("clean", base, "AGREES")]

    def first_run(phase):
        ph = None
        for k, l in enumerate(lines):
            if l.startswith("# ") and " phase " in l:
                ph = l.split()[3]
            if ph == phase and l.startswith("CF T "):
                return k
        raise SystemExit(f"selftest: no {phase} burst")

    def with_t(k, f):
        ls = list(lines)
        v = [int(x, 16) for x in ls[k].split()[2:]]
        v = f(v)
        ls[k] = "CF T" + "".join(f" {x & 0xFFFF:04x}" for x in v)
        ls[k - 1] = ls[k - 1].replace(f" CAP {cc.NCAP} ", f" CAP {len(v)} ")
        return "\n".join(ls)

    km = first_run("MAIN")
    t1 = with_t(km, lambda v: v[:40] + [x + 20 for x in v[40:]])            # edges 40.. late by 20 ticks (6.9 clocks)
    res.append(("main edges 40..63 +20 ticks", judge(cc.parse(t1), True)[1], "DIFFERS"))
    t1b = with_t(km, lambda v: [x + round(j * 0.2 / cc.RHO_NOM) for j, x in enumerate(v)])   # 0.2 clock per period off
    res.append(("main rate 0.2 clock per period off", judge(cc.parse(t1b), True)[1], "DIFFERS"))
    t2 = with_t(km, lambda v: v[:30] + v[31:])                              # one edge missing
    res.append(("main one edge missing", judge(cc.parse(t2), True)[1], "DIFFERS"))
    ls = list(lines)
    ls[km - 1] = ls[km - 1].replace(" UPD 66 ", " UPD 65 ")                 # G474 side wrong -> unreadable, not DIFFERS
    v3 = judge(cc.parse("\n".join(ls)), True)
    res.append(("main burst unreadable (UPD 65)", "NOT_DIFFERS" if v3[1] != "DIFFERS" and "unreadable 1" in v3[0][-1] else v3[1],
                "NOT_DIFFERS"))
    # control: put the MAIN captures of the same period into the first judged CTL burst -> must be caught
    recs = cc.parse(text)
    mains = {int(r.cmd[1:-1]): r for r in recs if r.phase == "MAIN" and r.cmd.startswith("P")}
    kc = None
    ph = None
    for k, l in enumerate(lines):
        if l.startswith("# ") and " phase " in l:
            ph = l.split()[3]
        if ph == "CTL" and l.startswith("# ") and " send P" in l and int(l.split()[3][1:-1]) in mains:
            kc, pc = k, int(l.split()[3][1:-1])
            break
    if kc is not None:
        ls = list(lines)
        for k in range(kc + 1, kc + 4):
            if ls[k].startswith("CF T "):
                ls[k] = "CF T" + "".join(f" {x:04x}" for x in mains[pc].caps)
                break
        res.append((f"ctl p {pc} answered like main", judge(cc.parse("\n".join(ls)), True)[1], "DIFFERS"))
    kc2 = first_run("ECHO")
    t5 = with_t(kc2, lambda v: [x + 80 for x in v])                          # echo 80 ticks late: wiring fails
    res.append(("echo latency +80 ticks", judge(cc.parse(t5), True)[1], "NOT_JUDGED"))
    ok = all(got == want for _, got, want in res)
    for name, got, want in res:
        print(f"SELFTEST {name}: {got} (want {want}) {'ok' if got == want else 'MISSED'}")
    print(f"SELFTEST {'PASS' if ok else 'FAIL'} {len(res)} cases")
    return ok


def main():
    a = sys.argv[1:]
    if a and a[0] == "--selftest":
        sys.exit(0 if selftest(a[1]) else 1)
    if a and a[0] == "--gate":
        recs, out = cc.parse("".join(open(f, errors="replace").read() for f in a[2:])), []
        if a[1] == "echo":
            ok = echo_step(recs, False, out)[0]
        else:
            rhos = cal_step(recs, False, out)
            ok = len(rhos) >= 2 and all(abs(x[1] / cc.RHO_NOM - 1) <= 0.02 for x in rhos)
        print("\n".join(out))
        print(f"GATE {a[1]} {'PASS' if ok else 'FAIL'}")
        sys.exit(0 if ok else 1)
    sim = bool(a) and a[0] == "--sim"
    files = a[1:] if sim else a
    if not files:
        sys.exit(__doc__)
    text = "".join(open(f, errors="replace").read() for f in files)
    out, verdict = judge(cc.parse(text), sim)
    for l in text.split("\n"):
        if l.startswith("TRUE "):
            out.insert(-1, "SIM " + l)
    print("\n".join(out))
    sys.exit(0 if verdict in ("AGREES",) else 1)


if __name__ == "__main__":
    main()
