#!/usr/bin/env python3
# ILA CSV(50 MHz 표본, preset 1: pad 5 = D+, pad 6 = D-)에서 칩이 D- 를 1 로 구동한 동안 그 핀의 입력이 1 로 읽히는지, D+ 가 계속 1 인지 재는 판정기
"""usage: dm_ila.py <csv> | --selftest
Judged: before the drive D- reads 0 in at least 95 % of the samples; while the chip drives D- to 1, D- reads 1 from the
fourth sample to the last; from 6 samples after the drive to 1 ends, D- reads 0 again in at least 95 % of the samples;
D+ reads 1 in every sample from 1 us before the drive to 2 us after it (no SE0, so the host sees no disconnect).
Times are in samples of 20 ns. exit 0 = OK"""
import csv, sys


def judge(pin, poe, uo):
    dp, dm = [v >> 5 & 1 for v in pin], [v >> 6 & 1 for v in pin]
    hi = [(o >> 6 & 1) and (u >> 1 & 1) for o, u in zip(poe, uo)]
    n = len(pin); a = next((i for i in range(1, n) if hi[i] and not hi[i - 1]), None)
    if a is None:
        return False, "DM_LOOP NO_EVENT in %d samples" % n
    b = next((i for i in range(a, n) if not hi[i]), n)
    ones = sum(dm[a + 3:b]); before = dm[:a].count(0) / max(a, 1); after = dm[b + 6:].count(0) / max(n - b - 6, 1)
    dplow = dp[max(0, a - 50):b + 100].count(0)
    ok = a >= 30 and b - a >= 6 and ones == b - a - 3 and before >= 0.95 and after >= 0.95 and dplow == 0 and n - b > 200
    return ok, ("DM_LOOP sample %d of %d: driven to 1 for %d samples, D- read 1 in %d of the last %d of them; D- 0 in %.1f %% before and %.1f %% after; "
                "D+ low in %d samples around it -> %s" % (a, n, b - a, ones, b - a - 3, 100 * before, 100 * after, dplow, "OK" if ok else "NOT_OK"))


def selftest():
    def wave(dead_in=False, dead_out=False, se0=False, slow=0, stuck1=False):
        pin, poe, uo = [], [], []
        for i in range(2048):
            d1, d0 = 64 <= i < 81, 81 <= i < 87
            v = 1 if (d1 and i >= 65 + slow and not dead_out) or stuck1 else 0
            pin.append((0 if se0 and d1 else 0x20) | (0 if dead_in else v << 6)); poe.append(0x40 if d1 or d0 else 0); uo.append(2 if d1 else 0)
        return pin, poe, uo
    cases = [("good", {}, True), ("input dead", {"dead_in": True}, False), ("output dead", {"dead_out": True}, False), ("D+ falls", {"se0": True}, False),
             ("rises after 200 ns", {"slow": 10}, False), ("input stuck at 1", {"stuck1": True}, False)]
    bad = 0
    for name, kw, want in cases:
        ok, line = judge(*wave(**kw)); bad += ok != want
        print("%-5s %-20s %s" % ("ok" if ok == want else "WRONG", name, line))
    ok, line = judge([0x20] * 500, [0] * 500, [0] * 500); bad += ok
    print("%-5s %-20s %s" % ("WRONG" if ok else "ok", "no event", line))
    print("DM_ILA_SELFTEST %s (%d cases)" % ("PASS" if not bad else "FAIL", len(cases) + 1)); return bad


if sys.argv[1] == "--selftest":
    sys.exit(1 if selftest() else 0)
r = list(csv.reader(open(sys.argv[1]))); h, rows = r[0], [x for x in r[2:] if len(x) == len(r[0])]
col = {k: next(i for i, n in enumerate(h) if n.startswith(k + "[")) for k in ("pad_in", "pad_oe", "uio_out")}
ok, line = judge(*([int(x[col[k]], 16) for x in rows] for k in ("pad_in", "pad_oe", "uio_out")))
print(line); sys.exit(0 if ok else 1)
