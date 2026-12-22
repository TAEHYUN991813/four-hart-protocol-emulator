# SDF 에 적힌 delay line 셀과 배선 지연으로 tap 별 경로 지연을 계산해 시험의 기대값과 corner 별 표를 만드는 도구
# SPDX-License-Identifier: Apache-2.0
"""Delays of the delay lines of src/pe_dly.v from an SDF converted by sdf_for_icarus.py
(instance names u_dly__g_pin_<p>___u_<out|oe|in>__..., u_dly__u_cal__...).

A line's signal enters at its input a, runs down the chain (two dlygate4sd3_1 per tap,
t[k] behind k taps), and the tap multiplexer (three levels of mux4_1) and the bypass
multiplexer (mux2_1, input A1) pick x[k] (x[0] = a, x[k] = t[k]). Line.path(k, edge) is the
time from a, at the fanout of the cell that drives it, to the output of the bypass
multiplexer through tap k: the IOPATH of every cell on the way (the unconditional entry from
the data input to X, rise or fall; the cells do not invert) plus every INTERCONNECT into
those cells. The difference path(k) - path(0) is what moves a pin edge when the tap goes from
0 to k, and is what test_dly measures at gate level.

Icarus Verilog takes an IOPATH value in the timescale of the cell model it annotates,
1ns/10ps: the value is rounded to 10 ps (the double value times 100, plus 0.5, rounded down).
The INTERCONNECT values come through to the picosecond. Line.path(k, edge, rounded=True)
adds the values so, which is what the simulation shows (test_dly's fast corner run: 8 of 9
compared edges to the picosecond, one 10 ps off); rounded=False adds the SDF values as they
are (the STA's).

Run as a script on one or more converted SDF files: per file, the tap delay (time from
t[k-1] to t[k], k = 2 to NT = 46) of the 13 chains, rise and fall, from the SDF values and as
the simulation rounds them, and path(NT) - path(0) of the 12 pin lines.
"""
import math
import re
import sys

NT = 46                                 # taps per line, src/pe_dly.v
_TRIPLE = r"\(([-\d.]+):([-\d.]+):([-\d.]+)\)"


def _ps(value, rounded):
    """ps of an SDF value in ns; rounded: to 10 ps as Icarus annotates a 1ns/10ps cell."""
    return int(math.floor(float(value) * 100 + 0.5)) * 10 if rounded else float(value) * 1000


class Sdf:
    """IOPATH (unconditional, data pin to X) and INTERCONNECT typical values of the u_dly cells."""

    def __init__(self, path):
        with open(path) as f:
            text = f.read()
        self.iopath = {}   # (instance, input pin) -> (rise, fall) strings in ns
        for m in re.finditer(r"\(INSTANCE (u_dly__\S+)\)\s*\(DELAY\s*\(ABSOLUTE\n(.*?)\n   \)", text, re.S):
            inst, body = m.groups()
            for p in re.finditer(r"^    \(IOPATH (A\d?) X " + _TRIPLE + " " + _TRIPLE + r"\)", body, re.M):
                self.iopath.setdefault((inst, p.group(1)), (p.group(3), p.group(6)))
        self.wire = {}     # "instance.pin" -> (rise, fall) strings in ns
        for m in re.finditer(r"\(INTERCONNECT \S+ (u_dly__\S+) " + _TRIPLE + " " + _TRIPLE + r"\)", text):
            self.wire[m.group(1)] = (m.group(3), m.group(6))
        assert self.iopath, f"no u_dly cell in {path}"

    def cell(self, inst, pin, edge, rounded):
        r, f = self.iopath[(inst, pin)]
        return _ps(r if edge == "r" else f, rounded)

    def into(self, inst_pin, edge, rounded):
        """An INTERCONNECT value: to the picosecond whether rounded or not (see above)."""
        r, f = self.wire.get(inst_pin, ("0", "0"))
        return _ps(r if edge == "r" else f, False)


class Line:
    """One chain with its multiplexers: pin 0 to 3 and kind out, oe or in; pin None is the
    calibration chain (no multiplexers)."""

    def __init__(self, sdf, pin, kind):
        self.s = sdf
        self.pre = "u_dly__u_cal__" if pin is None else f"u_dly__g_pin_{pin}___u_{kind}__"

    def _tap(self, j, c):
        g = "g_first" if j == 1 else "g_next"
        return f"{self.pre}u_chain__g_t_{j}___{g}__u_t__dlyc{c}" if "g_pin" in self.pre else \
            f"{self.pre}g_t_{j}___{g}__u_t__dlyc{c}"

    def taps(self, edge, rounded=True):
        """Arrival time of t[1] .. t[NT] after a (list index k - 1)."""
        t, out = 0, []
        for j in range(1, NT + 1):
            for c in (0, 1):
                inst = self._tap(j, c)
                t += self.s.into(inst + ".A", edge, rounded) + self.s.cell(inst, "A", edge, rounded)
            out.append(t)
        return out

    def path(self, k, edge, rounded=True):
        """From a to the bypass multiplexer's output through tap k (line on)."""
        s, pre = self.s, self.pre
        g1, i1 = divmod(k, 4)
        g2, i2 = divmod(g1, 4)
        m1, m2 = f"{pre}g_m1_{g1}___u_m__dlyx", f"{pre}g_m2_{g2}___u_m__dlyx"
        m3, byp = f"{pre}u_m3__dlyx", f"{pre}u_byp__dlyb"
        t = self.taps(edge, rounded)[k - 1] if k else 0
        t += s.into(f"{m1}.A{i1}", edge, rounded) + s.cell(m1, f"A{i1}", edge, rounded)
        t += s.into(f"{m2}.A{i2}", edge, rounded) + s.cell(m2, f"A{i2}", edge, rounded)
        t += s.into(f"{m3}.A{g2}", edge, rounded) + s.cell(m3, f"A{g2}", edge, rounded)
        t += s.into(f"{byp}.A1", edge, rounded) + s.cell(byp, "A1", edge, rounded)
        return t


def table(path):
    s = Sdf(path)
    print(f"== {path}")
    lines = [(f"P{p} {kind}", Line(s, p, kind)) for p in range(4) for kind in ("out", "oe", "in")]
    lines.append(("cal", Line(s, None, None)))
    for edge in ("r", "f"):
        for rounded in (False, True):
            steps = []
            for _, ln in lines:
                t = ln.taps(edge, rounded)
                steps += [b - a for a, b in zip(t, t[1:])]
            print(f"tap delay {edge} {'sim (10 ps cells)' if rounded else 'SDF'}: "
                  f"min {min(steps):.1f} mean {sum(steps) / len(steps):.1f} max {max(steps):.1f} ps "
                  f"({len(steps)} taps)")
    for name, ln in lines[:-1]:
        print(f"{name}: path({NT}) - path(0) rise {ln.path(NT, 'r', False) - ln.path(0, 'r', False):.0f} "
              f"(sim {ln.path(NT, 'r') - ln.path(0, 'r')}), fall "
              f"{ln.path(NT, 'f', False) - ln.path(0, 'f', False):.0f} (sim {ln.path(NT, 'f') - ln.path(0, 'f')}) ps")


if __name__ == "__main__":
    for f in sys.argv[1:]:
        table(f)
