# bring-up spi 검사(step_spi)와 같은 순서를 N 회 반복하고 실패 회차마다 capture 원자료를 덤프하는 보드 판별기
"""Run on the ZCU104 (PYNQ, Python 3.6) as root, next to pe_demo.py and a copy of host/pehost.

    sudo python3 spi_repeat.py N LOG [--wait CLOCKS] [--boot every|once] [--cap default|deep|trig]
    e.g. sudo python3 spi_repeat.py 20000 spi_repeat.log

Each round does what host/pehost/bringup.py step_spi does, in the same order: boot the
image spi_loop (--boot every, the default, as in each bring-up of soak_demo.py; --boot once
boots it in round 1 only), loop back A5 3C 81, arm the capture on SCK and CS, send one byte
96, read the reply, wait CLOCKS (default 200, as step_spi), stop the capture, read STATUS
and min(cap_count, 32) entries, then the late flags. The pins are set as pe_demo.py bringup
sets them (loop mode on). The judgement is step_spi's.

--cap chooses the capture (the two candidate fixes of step_spi, 2026-11-23 run: with the
default 32 entries a late data byte from the host fills the memory with fillers before the
CS rise): default, as step_spi; deep, the 512-entry memory (read min(cap_count, 512)),
judgement unchanged; trig, 32 entries from a trigger on the SCK rising edge, so the entries
start at the first SCK rise (CS low in it) and no host time lies inside the record; the CS
edge list then starts at clock 0 with the first rise, so the order check takes CS fall <=
first rise. A dump longer than 64 entries folds runs of equal fillers into one line.

For round 1 and for every failing round the log gets the reply, cap_state and cap_count
after the stop, the STATUS bytes, every raw entry (pins, dt) with its clock, the SCK and CS
edges and the late flags, so a failing round can be set beside a passing one. Classes of a
failure (several can apply): loop3 (the three-byte loop back), reply, cs_no_rise_full
(no CS rise, cap_count 32 or more: the capture memory was full), cs_no_rise_short (no CS
rise with fewer than 32 entries: the capture stopped before it or it came late),
cs_no_fall, cs_other, sck_count, sck_period, order (an SCK rise outside CS low), late,
timeout, error. The last line is `SPI_REPEAT PASS|FAIL: N rounds, F fail` with the count of
each class. Exit 0 only when no round failed.
"""
import argparse
import datetime
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

DATA3 = [0xA5, 0x3C, 0x81]
BYTE = 0x96


def classify(got, entries, cap_count, late, sck, cs, sck_clocks, pin_edges, size=32, trig=False):
    """Classes of step_spi's judgement that fail (empty: the round passes)."""
    cs_e = pin_edges(entries, cs, 1)
    rises = [t for t, lv in pin_edges(entries, sck, 0) if lv]
    gaps = [b - a for a, b in zip(rises, rises[1:])]
    lv = [x for _, x in cs_e]
    out = []
    if got != [BYTE]:
        out.append("reply")
    if lv != [0, 1]:
        if lv == [0]:
            out.append("cs_no_rise_full" if cap_count >= size else "cs_no_rise_short")
        elif not lv or lv[0] != 0:
            out.append("cs_no_fall")
        else:
            out.append("cs_other")
    if len(rises) != 8:
        out.append("sck_count")
    if any(g != sck_clocks for g in gaps):
        out.append("sck_period")
    if lv == [0, 1] and rises:
        first = cs_e[0][0] <= rises[0] if trig else cs_e[0][0] < rises[0]
        if not (first and rises[-1] < cs_e[1][0]):
            out.append("order")
    if late != (0, 0):
        out.append("late")
    return out, cs_e, rises, gaps


def dump(w, rnd, what, got, st, entries, cs_e, rises, gaps, late, entry_times):
    w("round %d %s: reply %s, cap_state %d, cap_count %d, late %s" % (
        rnd, what, " ".join("%02x" % b for b in got), st.cap_state, st.cap_count, late))
    w("  STATUS %s" % " ".join("%02x" % b for b in st.raw))
    rows = list(enumerate(zip(entry_times(entries), entries)))
    i = 0
    while i < len(rows):
        k, ((t, pins), (p, dt)) = rows[i]
        j = i
        if len(rows) > 64 and dt == 255:
            while j + 1 < len(rows) and rows[j + 1][1][1] == (p, 255):
                j += 1
        if j > i + 1:
            w("  entries %d..%d clock %d..%d pins %02x dt 255 (%d fillers)" % (
                k, rows[j][0], t, rows[j][1][0][0], p, j - i + 1))
        else:
            for m in range(i, j + 1):
                k2, ((t2, _), (p2, dt2)) = rows[m]
                w("  entry %2d clock %5d pins %02x dt %3d" % (k2, t2, p2, dt2))
        i = j + 1
    w("  CS edges %s" % (cs_e,))
    w("  SCK rises %s periods %s" % (rises, gaps))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("n", type=int)
    ap.add_argument("log")
    ap.add_argument("--wait", type=int, default=200, help="clocks between the reply and cap_stop")
    ap.add_argument("--boot", choices=("every", "once"), default="every")
    ap.add_argument("--cap", choices=("default", "deep", "trig"), default="default")
    a = ap.parse_args()

    import pe_demo
    from pehost.bringup import Bringup, Fail
    from pehost.chip import HostTimeout, entry_times, pin_edges

    chip = pe_demo.open_chip()
    chip.p.route_can(False)
    chip.p.usb_detach(False)
    chip.p.io.wr(pe_demo.R_PADS, 0)
    chip.p.loop(True)
    b = Bringup(chip)
    counts, fails, img = {}, 0, None
    with open(a.log, "a") as log:
        def w(s):
            log.write(s + "\n")
            log.flush()
            print(s, flush=True)
        w("start %s UTC (board clock), %d rounds, wait %d clocks, boot %s, cap %s" % (
            datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), a.n, a.wait, a.boot, a.cap))
        t0 = time.time()
        try:
            for rnd in range(1, a.n + 1):
                cls = []
                try:
                    if img is None or a.boot == "every":
                        img = b._boot("spi_loop")
                    c = chip
                    c.fifo_write([len(DATA3)] + DATA3)
                    got3 = c.fifo_read(len(DATA3))
                    if got3 != DATA3:
                        cls.append("loop3")
                        w("round %d loop3: sent %s, received %s" % (
                            rnd, " ".join("%02x" % x for x in DATA3), " ".join("%02x" % x for x in got3)))
                    sck, cs = img["sck"], img["cs"]
                    mask = (1 << sck) | (1 << cs)
                    if a.cap == "trig":
                        c.cap_cfg(mask, 0, False, trigger=(0, 0, 0x08 | sck))  # SCK rising
                    else:
                        c.cap_cfg(mask, 0, a.cap == "deep")
                    c.cap_arm()
                    c.fifo_write([1, BYTE])
                    got = c.fifo_read(1)
                    c.p.wait(a.wait)
                    c.cap_stop()
                    st = c.status()
                    size = 512 if a.cap == "deep" else 32
                    n = min(st.cap_count, size)
                    entries = c.cap_read_deep(n) if a.cap == "deep" else c.cap_read(n)
                    late = c.late()
                    more, cs_e, rises, gaps = classify(got, entries, st.cap_count, late, sck, cs,
                                                       img["sck_clocks"], pin_edges, size,
                                                       a.cap == "trig")
                    cls += more
                    if cls or rnd == 1:
                        dump(w, rnd, "FAIL " + "+".join(cls) if cls else "reference (pass)",
                             got, st, entries, cs_e, rises, gaps, late, entry_times)
                except HostTimeout as e:
                    cls.append("timeout")
                    w("round %d timeout: %s" % (rnd, e))
                except Fail as e:
                    cls.append("error")
                    w("round %d boot: %s" % (rnd, e.message))
                    img = None
                except Exception as e:  # noqa: BLE001  keep counting: one bad round must not end the run
                    cls.append("error")
                    w("round %d %s: %s" % (rnd, type(e).__name__, e))
                    img = None
                if cls:
                    fails += 1
                    for k in cls:
                        counts[k] = counts.get(k, 0) + 1
                if rnd % 1000 == 0:
                    w("summary %d rounds, %d fail, %.0f s" % (rnd, fails, time.time() - t0))
        finally:
            b._idle()
            chip.p.loop(False)
            chip.p.io.wr(pe_demo.R_PADS, 0)
        w("SPI_REPEAT %s: %d rounds, %d fail%s, %.0f s, end %s UTC" % (
            "PASS" if fails == 0 else "FAIL", rnd, fails,
            "".join(", %s %d" % kv for kv in sorted(counts.items())), time.time() - t0,
            datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")))
    sys.exit(0 if fails == 0 else 1)


if __name__ == "__main__":
    main()
