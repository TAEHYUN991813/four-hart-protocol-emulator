# clkfollow 재시험(ADD3)의 판정기: 고친 펌웨어의 전 주기 훑기(ADD2 의 규칙 그대로)와 가까운 주기 짝, 처음 펌웨어를 대조로 쓴 같은 짝을 함께 판정
"""usage: judge_add3.py <vcp log> [--periods <p> ...] | --selftest
Three parts, one conclusion:
  SWEEP  judge_sweep.judge() unchanged (phases MAIN and CTL): both bounds for every burst, every period, k = 0 control.
  NEAR   the corrected firmware on near_lists.near(): every readable burst inside the registered and the strict bound.
  OLD    the first firmware on the same list (phase NEAROLD): every burst after a step of 9, 13 or 17 ticks (either
         sign) must leave the registered bound; the other steps are reported only.
Last line: CF_ADD3 AGREES | DIFFERS | TOO_FEW | NOT_JUDGED."""
import math, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cf_common as cc
import judge_board_clkfollow as jb
import judge_sweep as js
import near_lists as nl
import sweep_lists as sl


def numbers(recs):                       # the same RHO, guard and A_RF as judge_sweep.judge
    _, lr, lf = jb.echo_step(recs, False, []); cal = jb.cal_step(recs, False, [])
    rho = sum(x[1] for x in cal) / len(cal); spread = (max(x[1] for x in cal) - min(x[1] for x in cal)) / rho
    return rho, max(spread, 2e-6), math.ceil(abs((sum(lf) / len(lf) - sum(lr) / len(lr)) * rho) * 10) / 10 + 0.1


def near_rows(recs, phase, rho, guard, a_rf):
    """(t, p, step against the burst before, status, strict ratio, registered ratio, period error in clocks)"""
    out, prev = [], None
    for r in recs:
        if r.phase != phase or not r.cmd.startswith("P"): continue
        p = int(r.cmd[1:-1]); st, inf = jb.frame(r, rho, a_rf, guard); s = 0 if prev is None else p - prev; prev = p
        if st in ("unreadable", "wrong"): out.append((r.t, p, s, st, 0.0, 0.0, 0.0)); continue
        w = inf["worst"]; out.append((r.t, p, s, st, js.strict_over(inf, rho)[0], abs(w[1]) / w[2], inf["rows"][62][1] / 62))
    return out


def judge(recs, periods, planned):
    out, v1 = js.judge(recs, periods)
    if v1 == "NOT_JUDGED": return out + ["CF_ADD3 NOT_JUDGED"], v1
    rho, guard, a_rf = numbers(recs)
    new = near_rows(recs, "NEAR", rho, guard, a_rf); old = near_rows(recs, "NEAROLD", rho, guard, a_rf)
    rd = [x for x in new if x[3] != "unreadable"]; bad = [x for x in rd if x[3] != "ok" or x[4] > 1]
    for x in bad[:20]: out.append(f"NEAR_OUT t {x[0]:.3f} p {x[1]} step {x[2]:+d}: {x[3]}, registered {x[5]:.3f}, strict {x[4]:.3f}, period error {x[6]:+.3f} clock")
    if rd: out.append(f"NEAR bursts {len(new)} of {planned}, inside both bounds {len(rd) - len(bad)}, outside_or_wrong {len(bad)}, unreadable {len(new) - len(rd)}; worst registered {max(x[5] for x in rd):.3f}, strict {max(x[4] for x in rd):.3f}, largest period error {max(abs(x[6]) for x in rd):.4f} clock")
    few_n = len(new) < planned or len(new) - len(rd) > js.UNREAD_MAX * len(new)
    oj = [x for x in old if abs(x[2]) in nl.JUDGED_OLD and x[3] != "unreadable"]; miss = [x for x in oj if x[3] != "out"]
    for x in miss[:20]: out.append(f"OLD_INSIDE t {x[0]:.3f} p {x[1]} step {x[2]:+d}: {x[3]}, registered {x[5]:.3f}, period error {x[6]:+.3f} clock")
    for s in nl.STEPS:
        g = [x for x in old if abs(x[2]) == s and x[3] in ("ok", "out")]; h = [x for x in new if abs(x[2]) == s and x[3] in ("ok", "out")]
        if g and h: out.append(f"STEP {s:2d} ticks ({s * rho:4.1f} clocks): first firmware outside {sum(x[3] == 'out' for x in g)} of {len(g)}, mean |period error| {sum(abs(x[6]) for x in g) / len(g):.3f} clock; corrected outside {sum(x[3] == 'out' for x in h)} of {len(h)}, {sum(abs(x[6]) for x in h) / len(h):.3f} clock")
    few_o = len(oj) < 300 * planned // nl_n()
    v = "DIFFERS" if v1 == "DIFFERS" or bad or miss else "TOO_FEW" if v1 == "TOO_FEW" or few_n or few_o else "AGREES"
    out.append(f"CF_ADD3 {v} sweep {v1}; near bursts inside {len(rd) - len(bad)} of {len(new)}; first firmware outside after a step of {nl.JUDGED_OLD} ticks {len(oj) - len(miss)} of {len(oj)}")
    return out, v


def nl_n(): return len(nl.near())


def fake(periods, ctl, near, fault=None, rho=0.3472327):
    """judge_sweep.model() plus the two near phases: the corrected firmware reads P +- 1/16 of its jitter, the first one keeps 8 % of the step"""
    rnd = random.Random(11); L = [js.model(periods, ctl)]; t = 5000.0
    def burst(p, err, f=None):
        P = p * rho; k = P + rnd.uniform(-0.7, 0.7) / 16 + err; T0 = 2 + 64 * p + (2 * P + 22.3) / rho
        e = [math.floor(T0 + (j * k + rnd.uniform(-1, 1) - (3.6 if j % 2 else 0)) / rho) for j in range(64)]
        if f == "lost": e.pop()
        L.append(f"# {t:.3f} send P{p};"); L.append(cc.fmt_run(p, p // 2, e, 0, upd=65 if f == "upd" else 66).rstrip("\n"))
    hit = False
    for ph, img in (("NEAR", "cf_main"), ("NEAROLD", "cf_old")):
        L.append(f"# {t:.3f} phase {ph} image {img} round 1"); prev = None
        for i, p in enumerate(near):
            s = 0 if prev is None else p - prev; prev = p; keep = -0.0807 * s * rho if abs(s) <= 22 else 0.0; mid = i == len(near) // 2
            if ph == "NEAR":
                if fault == "short" and i > len(near) // 2: break
                burst(p, 0.12 if fault == "rate" and mid else 0.0, fault if mid else None)
            else:
                like = fault == "old" and not hit and abs(s) in nl.JUDGED_OLD; hit |= like; burst(p, 0.0 if like else keep)
    return "\n".join(L) + "\n"


def selftest():
    ps = sorted(random.Random(3).sample(sl.ALL, 300)); ctl = sl.ctl_list()[:200]; near = nl.near(); res = []
    for f, want in ((None, "AGREES"), ("rate", "DIFFERS"), ("lost", "DIFFERS"), ("upd", "AGREES"), ("short", "TOO_FEW"), ("old", "DIFFERS")):
        o, v = judge(cc.parse(fake(ps, ctl, near, f)), ps, len(near)); res.append(v == want); print(f"ADD3_SELFTEST {f or 'clean'}: {v} (want {want})")
    o, v = judge(cc.parse(js.model(ps, ctl, "rate") + fake(ps, ctl, near).split("round 1\n", 1)[0]), ps, len(near)); res.append(v == "DIFFERS"); print(f"ADD3_SELFTEST sweep burst with a rate error: {v} (want DIFFERS)")
    print("ADD3_SELFTEST", "PASS" if all(res) else "FAIL", len(res), "cases"); return all(res)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[0] == "--selftest": sys.exit(0 if selftest() else 1)
    ps = [int(x) for x in a[a.index("--periods") + 1:]] if "--periods" in a else sl.ALL
    o, v = judge(cc.parse(open(a[0], errors="replace").read()), ps, nl_n()); print("\n".join(o)); sys.exit(0 if v == "AGREES" else 1)
