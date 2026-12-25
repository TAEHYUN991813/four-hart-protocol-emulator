#!/usr/bin/env python3
# preset 6 SWD ILA 캡처(pad_in[4]=SWCLK S3, pad_in[2]=SWDIO S0, pad_oe[2]=칩 SWDIO 구동)에서 F446 이 SWDIO 를 바꾼 시점을 SWCLK 상승과 대조해, 상승 없이 바뀐 곳(F446 이 여분의 edge 를 본 흔적)과 SWCLK 짧은 펄스를 찾는 도구
"""usage: python3 swd_ila_edges.py <csv> [<csv> ...]
Per capture: SWCLK period histogram (samples of 20 ns), SWCLK pulses shorter than 5 samples (a glitch the
FPGA side of R27 still shows), and every SWDIO change while the chip does not drive it (pad_oe[2] 0) with
its delay from the last SWCLK rise. A change more than MAXD samples after the last rise, or a second change
in the same SWCLK cycle, is listed as UNEXPLAINED when the line goes to 0 (a late rise to 1 is the
pull-up after a release) (the target moved without a host rising edge at the FPGA).
Then the bits the host read (level one sample before each rise while released) decoded as ACK + data."""
import sys
from collections import Counter
sys.path.insert(0, "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/MORNING_RETEST_20261126")
from ila_csv import load, column  # noqa: E402
MAXD = 5
for path in sys.argv[1:]:
    h, rows = load(path)
    ci, co = column(h, "pad_in", 8), column(h, "pad_oe", 8)
    pin = [int(r[ci], 16) for r in rows]; oe = [int(r[co], 16) for r in rows]
    clk = [(x >> 4) & 1 for x in pin]; io = [(x >> 2) & 1 for x in pin]; drv = [(x >> 2) & 1 for x in oe]; cdrv = [(x >> 4) & 1 for x in oe]
    rises = [i for i in range(1, len(clk)) if clk[i] and not clk[i - 1]]
    falls = [i for i in range(1, len(clk)) if not clk[i] and clk[i - 1]]
    print("==", path)
    print("samples %d, SWCLK driven %d of them, rises %d" % (len(clk), sum(cdrv), len(rises)))
    print("rise-to-rise", Counter(rises[k + 1] - rises[k] for k in range(len(rises) - 1)).most_common(6))
    short = []
    for f in falls:
        r = next((x for x in rises if x > f), None)
        if r is not None and r - f < 5:
            short.append(("low", f, r - f))
    for r in rises:
        f = next((x for x in falls if x > r), None)
        if f is not None and f - r < 5:
            short.append(("high", r, f - r))
    print("short SWCLK pulses (<5 samples):", short[:20], "total", len(short))
    unexpl, slow, delays, last_cycle = [], [], Counter(), None
    for i in range(1, len(io)):
        if io[i] != io[i - 1] and not drv[i] and not drv[i - 1]:
            r = max((x for x in rises if x <= i), default=None)
            if r is None:
                continue
            d = i - r
            delays[d] += 1
            if (d > MAXD and io[i] == 0) or (last_cycle == r and io[i] == 0):
                unexpl.append((i, d, io[i]))
            elif d > MAXD:
                slow.append((i, d))
            last_cycle = r
    print("target SWDIO change delay after the SWCLK rise (samples):", sorted(delays.items()))
    print("late rises to 1 (release, then the pull-up; expected after parity):", slow[:10], "total", len(slow))
    print("UNEXPLAINED target changes (sample, delay, new level):", unexpl[:20], "total", len(unexpl))
    hst = "".join(str(io[r - 1]) if drv[r - 1] else "." for r in rises)
    print("all rises (host-driven bit, '.' = released):", hst[:400])
    mm = [i for i in range(len(io)) if drv[i] and io[i] != ((int(rows[i][column(h, "uio_out", 8)], 16) >> 1) & 1)]
    print("samples where the host drives SWDIO but the pin differs (someone else drives):", len(mm), mm[:10])
    rel = [r for r in rises if not drv[r - 1]]
    bits = "".join(str(io[r - 1]) for r in rel)
    print("released-phase bits at the rises (host view):", bits[:120])
