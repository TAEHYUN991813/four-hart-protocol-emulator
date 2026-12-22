#!/usr/bin/env python3
# v2 하드닝 run 을 수용 규칙(rc1 DRT 반복 12 안 위반 0, hard_gate, 이용률 v1+0.005 이하)으로 판정하고 u_dly 셀이 v1 자리에서 얼마나 움직였는지 재는 검사기
"""usage: p0_accept.py RUN --v1-run V1RUN [--tree DIR] [--max-iter 12] [--util-margin 0.005] [--no-gate]

RUN and V1RUN are LibreLane run folders (runs/wokwi). Checks, each printed on one line:
  drt   every detailed routing in RUN (each "Start 0th optimization iteration" in the logs of the
        *-openroad-detailedrouting steps begins one) reaches "Number of violations = 0" at an
        iteration index of at most --max-iter (v1 rc1: 9, then 7 after the antenna repair), and
        the last count of the last routing is 0
  gate  tools/hard_gate.py check RUN --tree DIR exits 0 (its failing items are listed)
  util  design__instance__utilization of RUN/final/metrics.json is at most that of V1RUN plus
        --util-margin
  udly  (report, not a verdict) the u_dly instances of RUN/final/def against V1RUN/final/def:
        how many moved and the largest move in microns
Last line: P0_ACCEPT PASS, or P0_ACCEPT FAIL <checks>; a check without its input is NOTRUN and
the verdict is FAIL (a missing check is never a pass)."""
import glob
import json
import math
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ITER = re.compile(r"Start (\d+)(?:st|nd|rd|th) (?:optimization|guides tiles|stubborn tiles) iteration")
VIOL = re.compile(r"Number of violations = (\d+)")
COMP = re.compile(r"^\s*-\s+(\S+)\s+\S+\s+\+\s+(?:PLACED|FIXED)\s+\(\s*(-?\d+)\s+(-?\d+)\s*\)")


def drt_runs(run):
    """[(first index with 0 violations or None, last count)] per routing, in step order."""
    logs = sorted(glob.glob(os.path.join(run, "*-openroad-detailedrouting", "*.log")),
                  key=lambda p: int(os.path.basename(os.path.dirname(p)).split("-")[0]))
    out = []
    for p in logs:
        it = None
        for line in open(p, errors="replace"):
            m = ITER.search(line)
            if m:
                it = int(m.group(1))
                if it == 0:
                    out.append([None, None])
                continue
            m = VIOL.search(line)
            if m and it is not None and out:
                n = int(m.group(1))
                out[-1][1] = n
                if n == 0 and out[-1][0] is None:
                    out[-1][0] = it
    return out


def util(run):
    p = os.path.join(run, "final", "metrics.json")
    if not os.path.exists(p):
        return None
    return json.load(open(p)).get("design__instance__utilization")


def udly(run, prefix="u_dly."):
    defs = glob.glob(os.path.join(run, "final", "def", "*.def"))
    if not defs:
        return None
    units, out, inside = 1000, {}, False
    for line in open(defs[0]):
        if line.startswith("UNITS DISTANCE MICRONS"):
            units = int(line.split()[3])
        elif line.startswith("COMPONENTS"):
            inside = True
        elif line.startswith("END COMPONENTS"):
            break
        elif inside:
            m = COMP.match(line)
            if m and m.group(1).replace("\\", "").startswith(prefix):
                out[m.group(1).replace("\\", "")] = (int(m.group(2)) / units, int(m.group(3)) / units)
    return out


def main():
    a = sys.argv[1:]

    def opt(name, default):
        if name in a:
            v = a[a.index(name) + 1]
            del a[a.index(name):a.index(name) + 2]
            return v
        return default
    v1 = opt("--v1-run", None)
    tree = opt("--tree", os.path.join(HERE, ".."))
    max_iter = int(opt("--max-iter", "12"))
    margin = float(opt("--util-margin", "0.005"))
    no_gate = "--no-gate" in a
    a = [x for x in a if x != "--no-gate"]
    if len(a) != 1 or v1 is None:
        sys.exit(__doc__)
    run = a[0]
    bad = []

    r = drt_runs(run)
    if not r:
        print("drt   NOTRUN no detailed routing log")
        bad.append("drt")
    else:
        ok = all(z is not None and z <= max_iter for z, _ in r) and r[-1][1] == 0
        print(f"drt   {'PASS' if ok else 'FAIL'} {len(r)} routing(s), first zero at iteration "
              f"{', '.join('none' if z is None else str(z) for z, _ in r)} (limit {max_iter}), last count {r[-1][1]}")
        if not ok:
            bad.append("drt")

    if no_gate:
        print("gate  NOTRUN --no-gate")
        bad.append("gate")
    else:
        g = subprocess.run([sys.executable, os.path.join(HERE, "hard_gate.py"), "check", run, "--tree", tree],
                           capture_output=True, text=True)
        items = [l.strip() for l in g.stdout.splitlines() if re.match(r"^\[\d+\]\s+\S+\s+FAIL", l)]
        last = (g.stdout.strip().splitlines() or ["(no output)"])[-1]
        print(f"gate  {'PASS' if g.returncode == 0 else 'FAIL'} rc {g.returncode}: {last}" + "".join(f"\n      {i}" for i in items))
        if g.returncode != 0:
            bad.append("gate")

    u2, u1 = util(run), util(v1)
    if u2 is None or u1 is None:
        print(f"util  NOTRUN metrics missing (run {u2}, v1 {u1})")
        bad.append("util")
    else:
        ok = u2 <= u1 + margin
        print(f"util  {'PASS' if ok else 'FAIL'} {u2:.6f} vs v1 {u1:.6f} (+{u2 - u1:.6f}, limit +{margin})")
        if not ok:
            bad.append("util")

    d2, d1 = udly(run), udly(v1)
    if not d2 or not d1:
        print("udly  INFO no final DEF to compare")
    else:
        common = sorted(set(d1) & set(d2))
        mv = [math.dist(d1[k], d2[k]) for k in common]
        moved = sum(1 for x in mv if x > 0)
        print(f"udly  INFO {len(common)} of {len(d1)} v1 instances found, {moved} moved, largest move "
              f"{max(mv) if mv else 0:.2f} um, mean {sum(mv) / len(mv) if mv else 0:.3f} um (report, not a verdict)")

    print("P0_ACCEPT PASS" if not bad else "P0_ACCEPT FAIL " + " ".join(bad))
    sys.exit(0 if not bad else 1)


if __name__ == "__main__":
    main()
