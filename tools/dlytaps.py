#!/usr/bin/env python3
# IHP 표준 셀 liberty 세 corner 에서 delay line 의 지연 셀과 multiplexer 지연을 읽어 tap 지연과 한 clock 의 tap 수를 내는 도구
"""Tap delay of the delay lines (src/pe_dly.v, docs/dly.md) from the standard cell liberty.

Usage: dlytaps.py <lib folder> [input slew ns] [load pF] [clock ns] [taps]

<lib folder> is libs.ref/sg13cmos5l_stdcell/lib of the IHP sg13cmos5l PDK. For each of the
three corners the script interpolates the delay tables of sg13cmos5l_dlygate4sd3_1 (two of
them are one tap), sg13cmos5l_mux2_1 and sg13cmos5l_mux4_1 at the given input slew (default
0.06 ns) and load (default 0.004 pF: one cell input and a short wire) and prints the delay
of one tap, the taps in one clock (default 20 ns) and the length of a line (default 46 taps).
No wire delay: the figures are what the liberty gives, not what a layout will have.
"""
import os
import re
import sys

CORNERS = (("fast", "sg13cmos5l_stdcell_fast_1p32V_m40C.lib"),
           ("typ", "sg13cmos5l_stdcell_typ_1p20V_25C.lib"),
           ("slow", "sg13cmos5l_stdcell_slow_1p08V_125C.lib"))
CELLS = ("dlygate4sd3_1", "mux2_1", "mux4_1")


def cell_block(text, name):
    i = text.find("cell (sg13cmos5l_%s)" % name)
    if i < 0:
        raise SystemExit("cell sg13cmos5l_%s not found" % name)
    j = text.find("\n  cell (", i + 10)
    return text[i:j if j > 0 else len(text)]


def interp(idx1, idx2, vals, x, y):
    def bracket(a, v):
        for k in range(len(a) - 1):
            if v <= a[k + 1]:
                return k
        return len(a) - 2
    i, j = bracket(idx1, x), bracket(idx2, y)
    tx = (x - idx1[i]) / (idx1[i + 1] - idx1[i])
    ty = (y - idx2[j]) / (idx2[j + 1] - idx2[j])
    return (vals[i][j] * (1 - tx) * (1 - ty) + vals[i][j + 1] * (1 - tx) * ty
            + vals[i + 1][j] * tx * (1 - ty) + vals[i + 1][j + 1] * tx * ty)


def delays(block, slew, load):
    """Delay of every cell_rise and cell_fall table of the cell (all its timing arcs)."""
    out = []
    for m in re.finditer(r"cell_(?:rise|fall)\s*\(\s*\w+\s*\)\s*\{(.*?)\}", block, re.S):
        body = m.group(1)
        i1 = [float(v) for v in re.search(r'index_1\s*\(\s*"([^"]*)"', body).group(1).split(",")]
        i2 = [float(v) for v in re.search(r'index_2\s*\(\s*"([^"]*)"', body).group(1).split(",")]
        rows = [[float(v) for v in r.split(",")]
                for r in re.findall(r'"([^"]*)"', re.search(r"values\s*\((.*?)\)\s*;", body, re.S).group(1))]
        out.append(interp(i1, i2, rows, slew, load))  # index_1 input slew, index_2 load
    return out


def main(argv):
    if len(argv) < 2:
        raise SystemExit(__doc__)
    slew = float(argv[2]) if len(argv) > 2 else 0.06
    load = float(argv[3]) if len(argv) > 3 else 0.004
    clock = float(argv[4]) if len(argv) > 4 else 20.0
    taps = int(argv[5]) if len(argv) > 5 else 46
    print("input slew %.3f ns, load %.4f pF, clock %.1f ns, %d taps per line" % (slew, load, clock, taps))
    for corner, name in CORNERS:
        text = open(os.path.join(argv[1], name)).read()
        d = {c: delays(cell_block(text, c), slew, load) for c in CELLS}
        cell = sum(d["dlygate4sd3_1"]) / len(d["dlygate4sd3_1"])
        print("%-4s dlygate4sd3_1 %.3f..%.3f ns (mean %.3f), tap %.3f ns, %.1f taps per clock, line %.1f ns; "
              "mux2_1 %.3f..%.3f ns, mux4_1 %.3f..%.3f ns"
              % (corner, min(d["dlygate4sd3_1"]), max(d["dlygate4sd3_1"]), cell, 2 * cell,
                 clock / (2 * cell), taps * 2 * cell, min(d["mux2_1"]), max(d["mux2_1"]),
                 min(d["mux4_1"]), max(d["mux4_1"])))


if __name__ == "__main__":
    main(sys.argv)
