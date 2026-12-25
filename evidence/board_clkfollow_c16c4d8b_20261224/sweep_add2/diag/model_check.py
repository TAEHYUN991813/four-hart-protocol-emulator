# 추정기 모형(pe_pel.v 의 정수 산술 그대로)으로 앞 묶음의 추정값이 남는 양을 예측해 훑기의 모든 묶음과 견주는 도구
"""usage: model_check.py <vcp log>
For every MAIN burst: the estimate the chip should have read = the RTL's integer update run over 39 intervals of the
new period, starting from the estimate the previous burst left (kept over the pause, gain 1/16) when the first interval
is within -8..+7 clocks of it, else from a fresh start. Compared with the measured slope of the 32 rising answer edges."""
import sys, os, math, collections
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import cf_common as cc, judge_board_clkfollow as jb, judge_sweep as js
recs = cc.parse(open(sys.argv[1], errors="replace").read())
cal = jb.cal_step(recs, False, []); rho = sum(x[1] for x in cal) / len(cal)
_, lr, lf = jb.echo_step(recs, False, []); a_rf = math.ceil(abs((sum(lf)/len(lf) - sum(lr)/len(lr)) * rho) * 10) / 10 + 0.1


class Est:                                   # pe_pel.v lines 71-90 and the edge_hit block
    def __init__(s): s.per = None; s.age = 0; s.gap = False; s.kept = False
    def edge(s, iv):                          # iv: clocks since the last edge (tsl), 0x8000 = saturated
        if s.per is None: s.per = (iv & 0x7FFF) << 8; s.age = 0; return
        d = iv - (s.per >> 8)
        if -8 <= d <= 7:
            err = (d << 8) - (s.per & 255); r = err + 8
            s.per += (r >> 2) if s.age < 8 else (r >> 4); s.age = min(31, s.age + 1); s.gap = False
        elif d > 7 and not s.gap: s.gap = True
        else: s.per = (iv & 0x7FFF) << 8; s.age = 0; s.gap = d > 7   # RTL: gap_q <= per_v && !consistent && !d[15]
    ph = 0.5                                  # phase of the sampled edges against the clock
    def burst(s, P, n, read_at):              # n edges; the first follows a pause; returns the estimate after read_at edges
        s.edge(0x8000); got = None
        for k in range(1, n):
            age = s.age; s.edge(math.floor(k * P + s.ph) - math.floor((k - 1) * P + s.ph))
            if k == 1: s.kept = s.age > age or age == 31 == s.age   # the first interval of the new period was taken as an update of the old estimate
            if k == read_at - 1: got = s.per / 256
        return got


bins = collections.defaultdict(list); ratio = collections.defaultdict(list); est, last_img, n = None, None, 0; worst = []; expl = nexp = 0; prev = None
img = None
for r in recs:
    if r.phase != "MAIN": prev = None; est = None; continue
    if est is None or r.round != img: est = Est(); img = r.round; prev = None
    p = int(r.cmd[1:-1]); P = p * rho; warm = est.per / 256 if est.per else None
    import copy; alt = []                       # the phase of the reference is not known: all of 16 phases
    for k in range(16):
        e2 = copy.copy(est); e2.ph = (k + 0.5) / 16; alt.append((e2.burst(P, 65, 40) - P, e2.kept))
    pred = est.burst(P, 65, 40) - P
    st, inf = jb.frame(r, rho, a_rf, 2e-6)
    if st in ("unreadable", "wrong"): print("skip", p, st); prev = p; continue
    d = [x[1] for x in inf["rows"]][0::2]; b, _ = cc.lsq_slope([2 * k for k in range(32)], d); n += 1
    delta = warm - P if warm is not None else None
    close = any(k for _, k in alt)              # some phase takes the new period as an update of the old one
    pred = min((x for x, _ in alt), key=lambda x: abs(x - b))
    bins["close" if close else "far"].append((b, pred, p, prev, st)); w = inf["worst"]
    ratio["close" if close else "far"].append((abs(w[1]) / w[2], js.strict_over(inf, rho)[0], p))
    if st == "out":
        nexp += 1; ok = close and abs(b - pred) < 0.09; expl += ok
        print(f"OUT p {p} prev {prev} kept-new {delta if delta is None else round(delta, 2)} clocks: measured {b:+.4f}, model {pred:+.4f} clock per period {'explained' if ok else 'NOT EXPLAINED'}")
    prev = p
for k, v in bins.items():
    e = [abs(b - m) for b, m, *_ in v]; print(f"{k}: bursts {len(v)}, |measured - model| mean {sum(e)/len(e):.4f} max {max(e):.4f} clock per period; largest |model| {max(abs(m) for _, m, *_ in v):.4f}, largest |measured| {max(abs(b) for b, *_ in v):.4f}; out {sum(s == 'out' for *_, s in v)}")
for k, v in ratio.items(): a = max(v); b2 = max(v, key=lambda x: x[1]); print(f"{k}: largest |d|/bound registered {a[0]:.3f} (p {a[2]}), strict {b2[1]:.3f} (p {b2[2]})")
print(f"bursts {n}, outside the bound {nexp}, explained by the kept estimate {expl}")
