#!/usr/bin/env python3
# G474 I2C2 호스트의 TIMINGR 설정을 칩 펌웨어 sha256 을 씨로 뽑고, 설정마다 SCL 주기와 창의 두 끝을 칩의 클록(20 ns)으로 예측해 plan.tsv 로 적는 스크립트
"""usage: make_plan_i2c_g474.py <chip firmware .pe> [settings]   (default 72) > plan_i2c_g474.tsv
       make_plan_i2c_g474.py --dev                               the development settings, without a prediction
TIMINGR (RM0440 39.4.10, 39.9.5): PRESC 31:28, SCLDEL 23:20, SDADEL 19:16, SCLH 15:8, SCLL 7:0; kernel PCLK1 = 144 MHz, tPRESC = (PRESC+1)/144 MHz.
Draw: PRESC 1..7; SCL high (SCLH+1)·tPRESC 0.6..2.2 us; SCL low (SCLL+1)·tPRESC 1.3..2.4 us in every second setting (then the late end lies inside the
sweep, which stops at 126 clocks) and 2.4..7 us in the others; period 2.5..9.2 us as set; SCLDEL = ceil(300 ns / tPRESC) - 1, SDADEL = ceil(60 ns / tPRESC)
(data set-up and hold when the G474 writes).
Prediction in chip clocks (20 ns):
  period = (SCLL + SCLH + 2)·tPRESC / 20 ns + KP      (KP: the time the G474 needs to see its own SCL edges, the same for every setting)
  lo     = KLO                                        (this host takes no change of SDA while SCL is high: the early end stays at the fall of SCL, whatever SCL high is)
  hi     = (SCLL + 1)·tPRESC / 20 ns + KHI            (the change has to be there when SCL rises again)
KP, KLO and KHI come from the two development measurements (DEV1, DEV; before the registration); until they are set this script refuses.
The first form of the prediction, lo one SCL high before the fall as with the controller of the Zynq, was wrong for this host: DEV1 showed it."""
import hashlib, math, random, sys
KER = 144e6
KP, KLO, KHI = 15.97, -13.25, 0.36            # from the two development measurements, i2c_g474_dev_c16c4d8b_20261226_0258 and i2c_g474_dev_c16c4d8b_20261226_0307
DEV1 = ["0x10F54072", "0x30A3356B", "0x50722F77", "0x70520D74"]   # first development measurement (PRESC 1, 3, 5, 7; low/high 1.6/0.9, 3.0/1.5, 5.0/2.0, 6.5/0.8 us), left out of the plan
DEV = ["0x10F55564", "0x20E32555", "0x30A3154E", "0x40823924", "0x5072252F", "0x60622C20", "0x70521128", "0x10F52AAC"]   # second one (low/high 1.4/1.2, 1.8/0.8, 2.2/0.6, 1.3/2.0, 2.0/1.6, 1.6/2.2, 2.3/1.0, 2.4/0.6 us), left out of the plan
def fields(t):
    t = int(t, 16) if isinstance(t, str) else t
    return t >> 28, (t >> 20) & 15, (t >> 16) & 15, (t >> 8) & 255, t & 255
def timingr(p, scll, sclh):
    tp = (p + 1) / KER; scldel = max(0, math.ceil(300e-9 / tp) - 1); sdadel = math.ceil(60e-9 / tp)
    return (p << 28) | (min(scldel, 15) << 20) | (min(sdadel, 15) << 16) | (sclh << 8) | scll
def nominal(t):
    """(tPRESC s, SCL low s, SCL high s, scl_est Hz as the G474 program prints it)."""
    p, _, _, h, l = fields(t); tp = (p + 1) / KER
    return tp, (l + 1) * tp, (h + 1) * tp, int(KER // ((p + 1) * (l + h + 2)))
def predict(t, kp=None, klo=None, khi=None):
    kp = KP if kp is None else kp; klo = KLO if klo is None else klo; khi = KHI if khi is None else khi
    tp, tl, th, _ = nominal(t)
    return (tl + th) / 20e-9 + kp, klo, tl / 20e-9 + khi
def draw(seed, n):
    rnd = random.Random(seed); out, seen = [], set(int(x, 16) for x in DEV1 + DEV)
    while len(out) < n:
        p = rnd.randint(1, 7); tp = (p + 1) / KER; a, b = (1.3e-6, 2.4e-6) if len(out) % 2 == 0 else (2.4e-6, 7e-6)      # SCL low: the late end inside the sweep, or beyond it
        l0, l1 = math.ceil(a / tp) - 1, min(255, int(b / tp) - 1); h0, h1 = math.ceil(0.6e-6 / tp) - 1, min(255, int(2.2e-6 / tp) - 1)
        if l0 > l1: continue
        l, h = rnd.randint(l0, l1), rnd.randint(h0, h1)
        if not 2.5e-6 <= (l + h + 2) * tp <= 9.2e-6: continue
        t = timingr(p, l, h)
        if t not in seen: seen.add(t); out.append(t)
    return out
if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["--dev"]:
        for t in DEV: tp, tl, th, f = nominal(t); print("%s\tlow %.3f us\thigh %.3f us\tscl_est %d Hz" % (t, tl * 1e6, th * 1e6, f))
        sys.exit(0)
    if None in (KP, KLO, KHI): sys.exit("KP, KLO and KHI are not set: run the development measurements first")
    src = open(a[0], "rb").read(); n = int(a[1]) if len(a) > 1 else 72; seed = hashlib.sha256(src).hexdigest()
    print("#order\tid\ttimingr\tscl_est_Hz\tperiod_clk\tlo_predicted\thi_predicted (above 126: outside the sweep)   seed sha256 %s, KP %.2f, KLO %.2f, KHI %.2f" % (seed[:16], KP, KLO, KHI))
    for i, t in enumerate(draw(seed, n)):
        per, lo, hi = predict(t); print("%d\t%d\t0x%08X\t%d\t%.2f\t%.2f\t%.2f" % (i, 100 + i, t, nominal(t)[3], per, lo, hi))
