# edge_log 기록에서 pad 규칙의 staged up(release -> push-pull high 를 out 먼저, oe 한 clock 뒤)을 찾고 선이 그 clock 동안 low 로 보였는지 세는 측정 도구
"""usage: staged_audit.py <edges.log> [--results results.xml]
A staged up of pin p is a logged clock k where the pad goes from (oe 0, out 0) to
(oe 0, out 1). Without the rule the chip would drive the line high at k. It is visible
when the bench holds the line low during that clock (ext_oe and not ext_out): the line
then rises one clock later than the firmware's instruction. The tool prints, per test and
pin, staged ups, visible ones, and how long the staged state lasted."""
import argparse, collections, os, sys
sys.path.insert(0, os.environ.get("EDGE_AUDIT_DIR", "."))
from edge_audit import parse, runs  # noqa: E402
import xml.etree.ElementTree as ET

ap = argparse.ArgumentParser()
ap.add_argument("log")
ap.add_argument("--results")
a = ap.parse_args()
# Tests by simulated time: test i covers [cum(i-1), cum(i)) ns; a logged clock k is at
# about 20 k ns (the bench clock runs from the start of every test that uses it).
wins = []
if a.results:
    cum = 0.0
    for tc in ET.parse(a.results).getroot().iter("testcase"):
        t = float(tc.get("sim_time_ns") or 0)
        if t > 0:
            wins.append((cum, cum + t, tc.get("name")))
        cum += t


def test_of(clock):
    ns = clock * 20
    for lo, hi, n in wins:
        if lo <= ns < hi:
            return n
    return "?"


tot = collections.Counter()
out = []
per = collections.defaultdict(lambda: [0, 0, collections.Counter(), [], 0, 0])
for run in runs(parse(a.log)):
    for i, r in enumerate(run):
        clock, rst_n, _, _, gpo, oe, o, eoe, eout = r
        if i == 0 or rst_n == 0:
            continue
        p_oe, p_o = run[i - 1][5], run[i - 1][6]
        for pin in range(8):
            m = 1 << pin
            if not (p_oe & m) and not (p_o & m) and not (oe & m) and (o & m):
                st = per[(test_of(clock), pin)]
                # how long the pad stays (0, 1): the rule's staged state lasts one clock
                # and ends with the enable; anything else (the USB line unit behind the
                # select, an output bit written while the pin is released) is not the rule
                n = None
                for r2 in run[i + 1:]:
                    if (r2[5] & m) or not (r2[6] & m):
                        n = r2[0] - clock if (r2[5] & m) and (r2[6] & m) else -(r2[0] - clock)
                        break
                st[2][n] += 1
                if n != 1:
                    continue
                st[0] += 1
                vis = bool(eoe & m) and not (eout & m)
                if vis:
                    st[1] += 1
                    if len(st[3]) < 3:
                        st[3].append(clock)
            # the two-bit edge (oe 0, out 1) -> (1, 0); its mixed state (1, 1) is a high
            # pulse when the line idles low (bench holding it low)
            if not (p_oe & m) and (p_o & m) and (oe & m) and not (o & m):
                st = per[(test_of(clock), pin)]
                st[4] += 1
                if (eoe & m) and not (eout & m):
                    st[5] += 1
for (name, pin), (n, v, dur, ex, tb, tbl) in per.items():
    out.append(f"{name} pin {pin}: staged {n} visible {v} durations {dict(dur)} twobit {tb} twobit_low {tbl}"
               + (f" first visible at clocks {ex}" if ex else ""))
    tot["staged"] += n
    tot["visible"] += v
    tot["twobit"] += tb
    tot["twobit_low"] += tbl
print("\n".join(out))
print(f"TOTAL staged {tot['staged']} visible {tot['visible']} twobit {tot['twobit']} twobit_low {tot['twobit_low']}")
