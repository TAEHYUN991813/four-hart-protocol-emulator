#!/usr/bin/env python3
# Vivado ILA 가 남긴 csv 에서 네 줄의 핀 녹화를 뽑아, 이름을 붙인 VCD 파일로 쓰는 도구
# SPDX-License-Identifier: Apache-2.0
"""Turn a recording of Vivado's logic analyzer (csv) into a VCD file that other programs read.

ila_to_vcd.py <recording.csv> <out.vcd> <item>
item: uart, i2c, can, spi, sd or launcher (which line is which, see LINES)

The analyzer takes one sample per clock of the chip (20 ns). The column pad_in holds the levels at the
eight pads of the FPGA. The line S1 passes one flip-flop more than the others, so it is one sample late;
this tool moves it back. In the recording `launcher` the host is the SPI controller beside the FPGA, and
its four lines are in the column ila_oe_or_ps. Nothing else is changed: no filter, no other time scale.
"""
import csv
import sys

# the four wires between the boards, and the four lines of the controller beside the FPGA: column, bit, samples late
WIRES = {"S0": ("pad_in", 2, 0), "S1": ("pad_in", 3, 1), "S2": ("pad_in", 7, 0), "S3": ("pad_in", 4, 0),
         "P0": ("ila_oe_or_ps", 0, 0), "P1": ("ila_oe_or_ps", 1, 0), "P2": ("ila_oe_or_ps", 2, 0), "P3": ("ila_oe_or_ps", 3, 0)}
LINES = {
    "uart": [("TO_CHIP", "S1"), ("FROM_CHIP", "S0")],
    "i2c": [("SCL", "S0"), ("SDA", "S1")],
    "can": [("CAN", "S1"), ("CHIP_TX", "S0")],
    "spi": [("CS", "S3"), ("SCK", "S2"), ("MOSI", "S0"), ("MISO", "S1")],
    "sd": [("CS", "S3"), ("SCK", "S2"), ("MOSI", "S0"), ("MISO", "S1")],
    "launcher": [("CS", "P3"), ("SCK", "P2"), ("MOSI", "P0"), ("MISO", "P1")],
}


def samples(path, column):
    """one column of the recording, one integer per sample"""
    with open(path, newline="") as fh:
        rows = csv.reader(fh)
        col = [k for k, n in enumerate(next(rows)) if n.startswith(column)][0]
        next(rows)  # the radix of each column
        return [int(r[col], 16) for r in rows if len(r) > col]


def main():
    src, out, item = sys.argv[1:4]
    names = LINES[item]
    v = samples(src, WIRES[names[0][1]][0])
    ids = "!\"#$"
    level = {}
    for name, wire in names:
        _, bit, late = WIRES[wire]
        x = [s >> bit & 1 for s in v]
        level[name] = x[late:] + x[-1:] * late
    with open(out, "w") as fh:
        fh.write("$comment %s: %d samples, one per 20 ns, from %s $end\n" % (item, len(v), src.rsplit("/", 1)[-1]))
        fh.write("$timescale 10 ns $end\n$scope module board $end\n")
        for (name, _), i in zip(names, ids):
            fh.write("$var wire 1 %s %s $end\n" % (i, name))
        fh.write("$upscope $end\n$enddefinitions $end\n")
        last = {}
        for t in range(len(v)):
            ch = [(i, level[n][t]) for (n, _), i in zip(names, ids) if last.get(n) != level[n][t]]
            if ch:
                fh.write("#%d\n" % (2 * t) + "".join("%d%s\n" % (b, i) for i, b in ch))
                last = {n: level[n][t] for n, _ in names}
        fh.write("#%d\n" % (2 * len(v)))
    print("%s: %d samples, %.1f us, lines %s" % (out.rsplit("/", 1)[-1], len(v), len(v) * 0.02, " ".join(n for n, _ in names)))


if __name__ == "__main__":
    main()
