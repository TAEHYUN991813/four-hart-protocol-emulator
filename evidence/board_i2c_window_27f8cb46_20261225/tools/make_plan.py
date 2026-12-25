#!/usr/bin/env python3
# I2C 창 시험의 계획: 업체 드라이버가 고를 수 있는 분주값마다 요청 주파수와 예측한 두 끝을 plan.tsv 로 적는 스크립트. usage: python3 make_plan.py <i2c0_ref Hz> > plan.tsv
"""The controller makes one SCL period of 22 phases of D reference clocks (D = the product of its two dividers); SCL is low
for 12 phases and high for 10. Development measurement at D = 35, 45, 68 (before D = 136 was measured): the controller reads
SDA 4 phases before SCL falls and 1.5 clocks more. In clocks of the chip (50 MHz, 20 ns): one phase = D / 6."""
import random, sys
DEV = (35, 45, 68, 136)                 # measured before the registration
def driver(ref, f):
    """The divider that XIicPs_SetSClk (iicps_v3_17) chooses for a requested rate, ported line by line."""
    t = ref // (22 * f)
    if f > 384600: f = 384600
    if 90000 < f <= 100000: f = 90000
    lim = t + 1 if ref % (22 * f) else t; best, a_, b_ = f, 0, 0
    while t <= lim:
        last, ca, cb = f, 0, 0
        for b in range(64):
            a = t // (b + 1)
            if a: a -= 1
            if a > 3: continue
            e = abs(ref // (22 * (a + 1) * (b + 1)) - f)
            if last > e: ca, cb, last = a, b, e
        if last < best: best, a_, b_ = last, ca, cb
        t += 1
    return (a_ + 1) * (b_ + 1)
def predict(d):
    per = 22 * d / 6; lo = -(4 * d / 6) - 1.5; return per, lo, lo + per - 1
if __name__ == "__main__":
    ref = int(sys.argv[1]); L = [d for d in range(36, 137) if driver(ref, round(ref / (22 * d))) == d and d not in DEV]
    random.Random(20261225).shuffle(L); print("#order\tD\trequest_Hz\tdriver_Hz\tperiod_clk\tlo_predicted\thi_predicted (a number above 126: the end lies outside the sweep)")
    for i, d in enumerate(L):
        p, lo, hi = predict(d); f = round(ref / (22 * d)); print("%d\t%d\t%d\t%d\t%.2f\t%.2f\t%.2f" % (i, d, f, ref // (22 * d), p, lo, hi))
