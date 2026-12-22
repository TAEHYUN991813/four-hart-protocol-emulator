# edge_log.v 기록에서 칩이 낸 핀 edge 를 clock 단위로 뽑아 시험별, 핀별 간격 분포를 보여 주는 측정 도구
"""Bit-timing audit of the firmware outputs (docs/verification.md).

Run a test module with the edge log, then read the log:

    make COCOTB_TEST_MODULES=test_uart EDGE_LOG=$PWD/edges.log FST=-none
    python3 edge_audit.py edges.log --results results.xml [--pins 0,1] [--top 12]

The log (edge_log.v) has one line per falling clock edge at which a watched value
changed. For every protocol pin the chip's own level is taken: 0 while it drives the pin
low, 1 while it drives it high or releases it (the bus pull-up), whatever the test drives.
An edge is a change of that level, so the times are exactly the clocks at which the
firmware's `low`, `high`, `rel`, `shout`, `wrp` or `woe` took effect. The general outputs
uo[2] to uo[7] are pins 10 to 15.

The log is cut into runs at each reset (rst_n low) and soft reset; with --results the
runs are named after the cocotb tests in order (each test starts with a reset). For each
run and pin the tool prints the number of edges and the distribution of the intervals
between neighbouring edges, in clocks. A bit time of B ticks shows as intervals of
k * 2B clocks; any other value is a place where an edge is not where a fixed bit grid
would put it.
"""
import argparse
import collections
import xml.etree.ElementTree as ET


def parse(path):
    """Records (clock, rst_n, run, soft_rst, gpo, oe, out, ext_oe, ext_out)."""
    recs = []
    with open(path) as f:
        for line in f:
            p = line.split()
            if len(p) != 9:
                continue
            clock = int(p[0])
            try:
                vals = [int(x, 16) for x in p[1:]]
            except ValueError:  # x or z before the reset
                continue
            recs.append((clock, *vals))
    return recs


def chip_level(oe, out, pin):
    """The level the chip alone gives the pin: 0 only while it drives it low."""
    return 0 if (oe >> pin) & 1 and not (out >> pin) & 1 else 1


def runs(recs):
    """Cut at every reset and soft reset: lists of records, each starting with the cut."""
    out, cur = [], []
    prev_rst, prev_soft = 1, 0
    for r in recs:
        rst_n, soft = r[1], r[3]
        if (rst_n == 0 and prev_rst == 1) or (soft == 1 and prev_soft == 0):
            if cur:
                out.append(cur)
            cur = []
        cur.append(r)
        prev_rst, prev_soft = rst_n, soft
    if cur:
        out.append(cur)
    return out


def edges(run, pins=range(8)):
    """{pin: [(clock, level)]} for the chip's own level of each pin, gpo as pins 10+."""
    res = {}
    for pin in list(pins) + [10 + i for i in range(6)]:
        lst, last = [], None
        for r in run:
            clock, rst_n, _, _, gpo, oe, out = r[:7]
            if rst_n == 0:
                last = None
                continue
            lv = (gpo >> (pin - 10)) & 1 if pin >= 10 else chip_level(oe, out, pin)
            if last is not None and lv != last:
                lst.append((clock, lv))
            last = lv
        if lst:
            res[pin] = lst
    return res


def intervals(lst):
    return [b[0] - a[0] for a, b in zip(lst, lst[1:])]


def test_names(results):
    if not results:
        return []
    return [tc.get("name") for tc in ET.parse(results).getroot().iter("testcase")
            if tc.find("skipped") is None]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("log")
    ap.add_argument("--results", help="cocotb results.xml, to name the runs")
    ap.add_argument("--pins", help="comma list, default all")
    ap.add_argument("--top", type=int, default=12, help="interval values shown per pin")
    ap.add_argument("--edges", action="store_true", help="also print every edge")
    a = ap.parse_args()
    pins = [int(x) for x in a.pins.split(",")] if a.pins else None
    names = test_names(a.results)
    test_i = -1
    for k, run in enumerate(runs(parse(a.log))):
        if run[0][1] == 0:  # a hard reset starts the next test
            test_i += 1
        name = names[test_i] if 0 <= test_i < len(names) else f"test {test_i}"
        e = edges(run)
        if pins is not None:
            e = {p: v for p, v in e.items() if p in pins}
        if not e:
            continue
        print(f"== run {k} ({name}) clocks {run[0][0]} to {run[-1][0]}")
        for pin, lst in sorted(e.items()):
            hist = collections.Counter(intervals(lst))
            top = ", ".join(f"{v}x{n}" for v, n in sorted(hist.items(), key=lambda t: (-t[1], t[0]))[: a.top])
            more = "" if len(hist) <= a.top else f" (+{len(hist) - a.top} more values)"
            print(f"  pin {pin}: {len(lst)} edges; intervals {top}{more}")
            if a.edges:
                print("    " + " ".join(f"{c}:{lv}" for c, lv in lst))


if __name__ == "__main__":
    main()
