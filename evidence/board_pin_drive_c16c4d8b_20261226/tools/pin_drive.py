#!/usr/bin/env python3
# G474 의 ADC 로 뜬 줄의 표본(lines_*.txt)을 주기에 접어 '1' 과 '0' 의 전압과 오름 곡선을 구하고 그래프로 그리는 스크립트
"""usage: python3 pin_drive.py <folder of the lines_*.txt> <output folder> [--png]
The chip turned three pins of the FPGA board at the same instant, every 100 us, 10 us, 1 us or 0.4 us. The microcontroller sampled one
line at a time, 1,024 samples 528 ns apart (its ADC holds the line for 180 ns, so faster changes look that wide). The first 512 samples
are in the files. Here they are put at their place in the period; the period is fitted within 150 ppm."""
import os, re, sys
src, out = sys.argv[1:3]
PIN = {0: "J87-2, with a 1.5 kOhm pull-up", 2: "J55-8, no pull-up", 3: "J87-4, no pull-up"}
HALF = {"lines_half2500": 100000.0, "lines_half250": 10000.0, "lines_half25": 1000.0, "lines_half10": 400.0}


def load(name, s):
    t = open(os.path.join(src, name + ".txt")).read()
    raw = "".join(b for a, b in sorted((int(a), b) for a, b in re.findall(r"N_RAW s%d (\d+) ([0-9A-F]+)" % s, t)))
    m = re.search(r"N_ADC s%d n=(\d+) cycles=(\d+)" % s, t)
    e = re.search(r"N_EDGES s%d ms=(\d+) rising=(\d+)" % s, t)
    v = [int(raw[i:i + 3], 16) * 3.3 / 4095 for i in range(0, len(raw) - 2, 3)]
    return v, int(m.group(2)) / int(m.group(1)) / 0.144, (int(e.group(1)), int(e.group(2))) if e else None


def fold(v, dt, half):
    """(time after the rise in ns, V), and the same after the fall."""
    best = None
    for ppm in range(-150, 151, 10):
        p = 2 * half * (1 + ppm * 1e-6)
        ph = sorted(((i * dt) % p, x) for i, x in enumerate(v))
        q = sum(abs(b[1] - a[1]) for a, b in zip(ph, ph[1:]))
        if best is None or q < best[0]:
            best = (q, p, ph)
    _, p, ph = best
    w = 0.12 * half                      # the rise: the place with the lowest voltages before it and the highest after it
    def step(t):
        a = [x for u, x in ph if 0 < (t - u) % p <= w]; b = [x for u, x in ph if 0 <= (u - t) % p <= w]
        return sum(b) / len(b) - sum(a) / len(a) if a and b else 0.0
    cand = [t for t, _ in ph]
    r = max(cand, key=step); f = min(cand, key=step)
    return sorted(((u - r + p / 2) % p - p / 2, x) for u, x in ph), sorted(((u - f + p / 2) % p - p / 2, x) for u, x in ph)


def at(c, t0, t1):
    w = [x for t, x in c if t0 <= t < t1]
    return "%.2f" % (sum(w) / len(w)) if w else "-"


lines = ["# volts at the microcontroller, mean of the samples in each span of time after the edge; made by pin_drive.py"]
curve = {}
for name in ("lines_half2500", "lines_half250", "lines_half25"):
    for s in (0, 2, 3):
        v, dt, e = load(name, s)
        rise, fall = fold(v, dt, HALF[name])
        curve[name, s] = rise
        half = HALF[name]
        spans = [(150, 300), (300, 600), (600, 1000)] + ([(2000, 4000), (6000, 9500)] if half > 5000 else []) + ([(50000, 95000)] if half > 50000 else [])
        lines.append("%s %-32s after the rise %s | after the fall %s | rising edges counted by the timer in 100 ms: %s" % (
            name, PIN[s], " ".join("%g-%g us: %s" % (a / 1e3, b / 1e3, at(rise, a, b)) for a, b in spans if b < half),
            at(fall, 300, 0.95 * half), "%d (sent %d)" % (e[1], round(1e8 / (2 * half))) if e else "not counted"))
for s in (2, 3):
    e = load("lines_half10", s)[2]
    lines.append("lines_half10   %-32s rising edges counted by the timer in 100 ms: %d (sent 125000)" % (PIN[s], e[1]))
open(os.path.join(out, "levels.txt"), "w").write("\n".join(lines) + "\n")
print("\n".join(lines))
if "--png" in sys.argv:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 13})
    fig, ax = plt.subplots(figsize=(8.0, 4.3), dpi=200)
    INK, GREY = "#1b1f24", "#57606a"
    ax.axhline(2.31, color=GREY, lw=1.2, ls=(0, (5, 4)))
    ax.text(9.35, 2.52, "from 2.31 V on, the microcontroller surely reads a 1", color=GREY, ha="right", va="bottom", fontsize=11.5)
    for s, c, mk, lab, xy in ((0, "#257de0", "o", "J87-2: a 1.5 kOhm resistor to 3.3 V helps", (1.0, 3.42)),
                              (2, "#f47230", "s", "J55-8: only the weak pull-up in the FPGA helps", (3.0, 1.52)),
                              (3, "#00b894", "^", "J87-4: the same kind of line, stays at 1.3 V", (3.0, 0.92))):
        pts = [(t / 1000, x) for t, x in curve["lines_half250", s] if -1000 <= t <= 9500]
        ax.plot([a for a, _ in pts], [b for _, b in pts], ls="none", marker=mk, ms=4.2, mfc=c, mec="white", mew=0.5)
        ax.text(xy[0], xy[1], lab, color=INK, fontsize=12.5, va="bottom")
        ax.plot([xy[0] - 0.22], [xy[1] + 0.12], marker=mk, ms=7, mfc=c, mec="white", mew=0.5, clip_on=False)
    ax.set_xlim(-1, 9.5); ax.set_ylim(0, 3.85); ax.set_yticks([0, 1, 2, 3]); ax.set_xticks([0, 2, 4, 6, 8])
    ax.set_xlabel("microseconds after the chip's output turned to 1", color=INK); ax.set_ylabel("volts at the microcontroller", color=INK)
    ax.grid(axis="y", color="#d8dee4", lw=0.8); ax.set_axisbelow(True)
    for k in ("top", "right"): ax.spines[k].set_visible(False)
    for k in ("left", "bottom"): ax.spines[k].set_color("#8c959f")
    ax.tick_params(colors=GREY)
    fig.tight_layout(); fig.savefig(os.path.join(out, "pin_drive.png"), facecolor="white"); print("PNG", os.path.join(out, "pin_drive.png"))
