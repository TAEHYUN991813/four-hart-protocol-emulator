#!/usr/bin/env python3
# ILA CSV(50 MHz 표본, preset 1: pad 5 = D+, pad 6 = D-)에서 칩이 시작할 때 두 선을 내리는 순간과 놓는 순간의 실제 선 레벨을 재는 판정기
"""usage: se0_ila.py start|end <csv>
start  the chip starts to drive D+ low (pad_oe bit 5 rises with uio_out bits 1:0 = 00). Before it the line is J (D+ 1 by the
       fixed pull-up, D- 0). Judged: D+ 1 in at least 80 % of the samples before (a host packet may be on the line), and from
       5 us after the start to the end of the window both lines read 0 in every sample.
end    the chip lets D+ go (pad_oe bit 5 falls with uio_out bits 1:0 = 00). Judged: both lines 0 in every sample before it,
       D+ reads 1 within 1 us, and from then to the end of the window D+ 1 and D- 0 in every sample.
Times are in samples of 20 ns. exit 0 = OK"""
import csv, sys
mode, f = sys.argv[1], sys.argv[2]
r = list(csv.reader(open(f)))
h, rows = r[0], [x for x in r[2:] if len(x) == len(r[0])]
col = {k: next(i for i, n in enumerate(h) if n.startswith(k + "[")) for k in ("pad_in", "pad_oe", "uio_out")}
pin, poe, uo = ([int(x[col[k]], 16) for x in rows] for k in ("pad_in", "pad_oe", "uio_out"))
dp, dm, oe = [v >> 5 & 1 for v in pin], [v >> 6 & 1 for v in pin], [v >> 5 & 1 for v in poe]
want = (0, 1) if mode == "start" else (1, 0)
t = next((i for i in range(1, len(rows)) if (oe[i - 1], oe[i]) == want and uo[i] & 3 == 0), None)
if t is None:
    print("SE0_%s NO_EVENT in %d samples" % (mode.upper(), len(rows))); sys.exit(1)
n = len(rows)
if mode == "start":
    before = sum(dp[:t]) / t
    lo = next((i for i in range(t, n) if dp[i] == 0), None)
    late = [i for i in range(t + 250, n) if dp[i] or dm[i]]
    both = next((i for i in range(t, n) if poe[i] >> 6 & 1), None)
    ok = t >= 250 and before >= 0.8 and lo is not None and n - t > 5000 and not late
    print("SE0_START sample %d of %d: D+ 1 in %.1f %% of the samples before; D+ reads 0 after %s samples; D- driven after %s samples; "
          "from 5 us on %d samples with a line at 1 in %.1f us -> %s" % (
              t, n, 100 * before, "no" if lo is None else lo - t, "no" if both is None else both - t, len(late), (n - t - 250) * 0.02, "OK" if ok else "NOT_OK"))
else:
    held = [i for i in range(t) if dp[i] or dm[i]]
    up = next((i for i in range(t, n) if dp[i]), None)
    after = [i for i in range(up, n) if not dp[i] or dm[i]] if up is not None else []
    ok = t >= 250 and not held and up is not None and up - t <= 50 and n - t > 5000 and not after
    print("SE0_END sample %d of %d: %d samples with a line at 1 before; D+ reads 1 after %s samples; then %d samples not J in %.1f us -> %s" % (
        t, n, len(held), "no" if up is None else up - t, len(after), 0 if up is None else (n - up) * 0.02, "OK" if ok else "NOT_OK"))
sys.exit(0 if ok else 1)
