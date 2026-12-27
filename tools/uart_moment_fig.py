#!/usr/bin/env python3
# UART 읽는 때 보드 시험의 zones.csv 에서, 한 비트 안 어디에서 수신기가 읽는지(STM32G474 와 설명서, FT4232H)를 그리는 도구
"""Draw docs/board/fig_uart_moment.png from the zones.csv of the UART board run.

    python3 tools/uart_moment_fig.py [evidence folder] [--out PNG]

One bit of the line, from its start (0) to its end (1). A bar is the zone that the chip found for one
setting: the pulse lengths at which the receiver read the bit sometimes as the one and sometimes as
the other value. Top: the STM32G474, with a box where its manual puts the read. Bottom: the FT4232H.

From zones.csv alone, for each receiver and setting:
    zone of bit j        from the first length with an answer "one more zero" to the last length with
                         an answer without it, half a step added on each side
    bit time T           the slope of the eight zone starts over j, in steps of 20 ns
    late edge            how much longer a low pulse is at the receiver than the chip sent it, from the judge's
                         two files: the timer of the STM32G474 measured it; for the FT4232H it is 0 ns
    place in the bit     (start of bit 0 + late edge) / T - 1, and the same for the end
The control rows (ctl_*) are left out. Needs matplotlib.
"""
import csv
import glob
import os
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = ROOT + "/docs/board/fig_uart_moment.png"
WHO = {"g474": "STM32G474", "conv": "FT4232H"}
BLUE, GRAY, BLACK = "#6c8ebf", "#666666", "#000000"


def fit(points):
    """Least squares line through (x, y): slope, intercept."""
    n = len(points)
    mx, my = sum(p[0] for p in points) / n, sum(p[1] for p in points) / n
    sxx = sum((p[0] - mx) ** 2 for p in points)
    k = sum((p[0] - mx) * (p[1] - my) for p in points) / sxx
    return k, my - k * mx


def zones(csv_path):
    """{receiver: [(setting, T, start of bit 0, end of bit 0)]} in steps, in the order of the file."""
    rows = {}
    with open(csv_path, newline="") as f:
        for r in csv.DictReader(f):
            if r["setting"].startswith("ctl_"):
                continue
            key = (r["receiver"], r["setting"])
            rows.setdefault(key, {}).setdefault(int(r["bit"]), []).append((int(r["pulse_steps"]), int(r["characters"]), int(r["with_one_more_zero"])))
    out = {}
    for (rec, setting), bits in rows.items():
        s, e = [], []
        for j, v in sorted(bits.items()):
            mixed_from = [L for L, n, m in v if m > 0]
            mixed_to = [L for L, n, m in v if m < n]
            if mixed_from and mixed_to:
                s.append((j, min(mixed_from) - 0.5))
                e.append((j, max(mixed_to) + 0.5))
        if len(s) < 3:
            continue
        T, a = fit(s)
        Te, b = fit(e)
        out.setdefault(rec, []).append((setting, (T + Te) / 2, a, b))
    return out


def late_edges(folder):
    """{receiver: how many steps of 20 ns a low pulse is longer at the receiver}, as the judge says."""
    g = re.search(r"a pulse is ([0-9.]+) steps", open(folder + "/g474/judge.txt").read())
    c = re.search(r"^ANSWER late edge: a low pulse is (-?\d+) \+- \d+ ns longer", open(folder + "/conv/judge.txt").read(), re.M)
    return {"g474": float(g.group(1)), "conv": int(c.group(1)) / 20.0}


def place(z, late):
    """[(setting, from, to)] as parts of a bit, for one receiver whose pulses are `late` steps longer."""
    return [(s, (a + late) / T - 1, (b + late) / T - 1) for s, T, a, b in z]


def label(rec, setting):
    parts = setting.split("_")
    baud = "{:,} baud".format(int(parts[0]))
    if rec == "conv":
        return baud
    looks = "8 looks" if "x8" in parts else "16 looks"
    return "%s, %s%s" % (baud, looks, ", one decides" if "one" in parts else "")


def draw(z, late, out):
    recs = [r for r in ("g474", "conv") if r in z]
    sizes = [len(z[r]) + (1.6 if r == "g474" else 1.0) for r in recs]
    fig, axes = plt.subplots(len(recs), 1, figsize=(9.6, 1.3 + 0.36 * sum(sizes)), dpi=100, sharex=True, gridspec_kw={"height_ratios": sizes})
    axes = [axes] if len(recs) == 1 else list(axes)
    for ax, rec in zip(axes, recs):
        rows = place(z[rec], late[rec])
        n = len(rows)
        for i, (s, lo, hi) in enumerate(rows):
            y = n - 1 - i
            if rec == "g474":
                w = 1 / 8.0 if "x8" in s.split("_") else 1 / 16.0
                ax.add_patch(plt.Rectangle((0.5, y - 0.36), w, 0.72, fill=False, edgecolor=BLACK, linewidth=1.4, linestyle="--"))
            ax.add_patch(plt.Rectangle((lo, y - 0.22), hi - lo, 0.44, facecolor=BLUE, edgecolor=BLUE))
        ax.set_yticks(range(n))
        ax.set_yticklabels([label(rec, s) for s, _, _ in reversed(rows)], fontsize=11)
        ax.set_ylim(-0.7, n - 0.3)
        ax.set_xlim(0, 1)
        ax.grid(axis="x", color="#dddddd")
        ax.set_axisbelow(True)
        if rec == "g474":
            ax.set_title("STM32G474, a check: bars = where the chip found the read,\ndashed boxes = where the manual puts it", fontsize=12, loc="left", fontweight="bold")
        else:
            ax.set_title("FT4232H converter: bars = where the chip found the read", fontsize=12, loc="left", fontweight="bold")
            ax.text(0.98, n / 2 - 0.5, "the data sheet\ndoes not say", ha="right", va="center", fontsize=15, style="italic", color=GRAY)
    axes[-1].set_xticks([0, 0.25, 0.5, 0.75, 1])
    axes[-1].set_xticklabels(["0\nstart of the bit", "1/4", "1/2", "3/4", "1\nend of the bit"], fontsize=11)
    fig.text(0.01, 0.005, "The chip is the submitted circuit in an FPGA. A bar: pulse lengths at which the receiver read this bit sometimes as 0, sometimes as 1.\n"
             "A low pulse is %.0f ns longer at the pin of the STM32G474, as its own timer measured. This is taken out." % (20 * late["g474"]), fontsize=9.5, color=GRAY)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    fig.savefig(out)
    return fig.get_size_inches() * fig.dpi


def main(argv):
    out = OUT
    if "--out" in argv:
        i = argv.index("--out")
        out = os.path.abspath(argv[i + 1])
        del argv[i:i + 2]
    found = argv[1:] or sorted(glob.glob(ROOT + "/evidence/board_uart_moment_8c316b21_*"))
    if len(found) != 1:
        sys.exit("one evidence folder, please: %s" % found)
    z = zones(os.path.join(found[0], "zones.csv"))
    late = late_edges(found[0])
    size = draw(z, late, out)
    for rec in z:
        rows = place(z[rec], late[rec])
        print("%s: late edge %.1f ns; %s" % (WHO[rec], 20 * late[rec], "; ".join("%s %.3f to %.3f" % (s, lo, hi) for s, lo, hi in rows)))
    print("UART_MOMENT_FIG %s %dx%d" % (os.path.relpath(out, ROOT) if out.startswith(ROOT) else out, size[0], size[1]))


if __name__ == "__main__":
    main(sys.argv)
