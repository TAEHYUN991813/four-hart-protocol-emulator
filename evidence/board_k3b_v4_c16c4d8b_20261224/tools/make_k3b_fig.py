# K3b 의 호스트 훑기(1 단계)와 칩의 탐색(2 단계) 원자료에서 offset 별 통과 그림을 그리는 스크립트
# usage: make_k3b_fig.py --sweep <sweep judge.txt> --main <main judge.txt> --title "<title>" --out <png> [--pred <prediction json>]
import argparse, json, re
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

ap = argparse.ArgumentParser()
ap.add_argument("--sweep", required=True); ap.add_argument("--main", required=True)
ap.add_argument("--title", required=True); ap.add_argument("--out", required=True)
ap.add_argument("--pred")
a = ap.parse_args()

# host sweep: "OFF BR6 -24 48/48"
sweep = {}
for l in open(a.sweep, errors="replace"):
    m = re.search(r"(?:^OFF |^\d\d:\d\d:\d\d )BR(\d+) (?:off )?([-+]?\d+) (\d+)/(\d+)", l.strip())
    if m:
        br, off, k, n = map(int, m.groups())
        sweep.setdefault(br, {})[off] = (k, n)

# chip search: the first "BR 6: bitmap ... lo -24, hi +15, offset -5" line of each rate, flips excluded
chip = {}
rep = {}
for l in open(a.main, errors="replace"):
    if "FLIP" in l:
        continue
    m = re.search(r"BR (\d+)(?: repeat)?: bitmap .*?lo (-?\+?\d+), hi (-?\+?\d+), offset (-?\+?\d+)", l)
    if m:
        v = tuple(int(x) for x in m.groups()[1:])
        if int(m.group(1)) not in chip:
            chip[int(m.group(1))] = v
        else:
            rep.setdefault(int(m.group(1)), []).append(v)

pred = {}
if a.pred:
    j = json.load(open(a.pred))
    for k, v in (j.get("rates") or j).items():
        if isinstance(v, dict) and "lo" in v and "hi" in v:
            pred[int(re.sub(r"\D", "", str(k)) or 0)] = (v["lo"], v["hi"])

PERIOD = {6: 50e6 / 1.125e6, 7: 50e6 / 562.5e3}   # SCK period in 50 MHz clocks (BR 6 = 1.125 MHz, BR 7 = 562.5 kHz)
rates = sorted(set(sweep) | set(chip))
fig, axes = plt.subplots(len(rates), 1, figsize=(11, 2.3 * len(rates)), squeeze=False)
for ax, br in zip(axes[:, 0], rates):
    offs = sweep.get(br, {})
    for off, (k, n) in offs.items():
        ax.add_patch(Rectangle((off - 0.5, 1.1), 1, 0.8, color="#d5e8d4" if k == n else "#f8cecc", ec="black", lw=0.4))
    lo_h = min((o for o, (k, n) in offs.items() if k == n), default=None)
    hi_h = max((o for o, (k, n) in offs.items() if k == n), default=None)
    # where the host reads: between the late end and the early end one SCK period later
    ref = (lo_h, hi_h) if lo_h is not None else ((chip[br][0], chip[br][1]) if br in chip else None)
    if ref and br in PERIOD:
        a0, a1 = ref[1] + 0.5, ref[0] + PERIOD[br] - 0.5
        ax.add_patch(Rectangle((a0, 0.05), max(a1 - a0, 0.3), 2.0, fill=False, hatch="////", ec="#b85450", lw=1.0))
        ax.annotate(f"the host reads the bit in here\n(between {ref[1]:+d} and {ref[0]:+d} + {PERIOD[br]:.1f} = {ref[0] + PERIOD[br]:+.1f})",
                    xy=((a0 + a1) / 2, 2.05), xytext=(a1, 2.35), ha="right", fontsize=7, color="#b85450",
                    arrowprops=dict(arrowstyle="->", color="#b85450", lw=0.8))
    if br in chip:
        lo, hi, centre = chip[br]
        ax.add_patch(Rectangle((lo - 0.5, 0.1), hi - lo + 1, 0.8, color="#dae8fc", ec="black", lw=0.6))
        ax.text((lo + hi) / 2, 0.58, f"chip found {lo:+d} to {hi:+d} ({hi - lo + 1} offsets), centre {centre:+d}", ha="center", va="center", fontsize=8)
        diff = [r for r in rep.get(br, []) if r[:2] != (lo, hi)]
        if diff:
            ax.text((lo + hi) / 2, 0.22, "repeat: " + "; ".join(f"{r[0]:+d} to {r[1]:+d}" for r in diff), ha="center", va="center", fontsize=7, style="italic")
    if br in pred:
        ax.plot([pred[br][0], pred[br][1]], [2.15, 2.15], color="black", lw=1.2)
        ax.text(pred[br][0], 2.2, f"prediction from the host sweep, stamped: {pred[br][0]:+d} to {pred[br][1]:+d}", ha="left", va="bottom", fontsize=7)
    xs = list(offs) + ([chip[br][0], chip[br][1]] if br in chip else []) + ([ref[0] + PERIOD[br]] if ref and br in PERIOD else [])
    if xs:
        ax.set_xlim(min(xs) - 4, max(xs) + 4)
    ax.set_ylim(0, 2.9)
    ax.set_yticks([0.5, 1.5]); ax.set_yticklabels(["chip's own search", "host sweep (48 reads each)"], fontsize=8)
    host = f"host passes {lo_h:+d} to {hi_h:+d}" if lo_h is not None else "no host sweep"
    ax.set_title(f"BR {br}: SCK period {PERIOD.get(br, 0):.1f} clocks; {host}", fontsize=9, loc="left")
    ax.set_xlabel("offset of the chip's MISO edge from the predicted SCK edge (clocks of 20 ns)", fontsize=8)
    ax.tick_params(labelsize=7)
from matplotlib.patches import Patch
fig.legend(handles=[Patch(fc="#d5e8d4", ec="black", lw=0.4, label="host read right 48 of 48"),
                    Patch(fc="#f8cecc", ec="black", lw=0.4, label="host read wrong at least once"),
                    Patch(fc="#dae8fc", ec="black", lw=0.6, label="offsets the chip found itself"),
                    Patch(fill=False, hatch="////", ec="#b85450", label="where the host reads")],
           loc="lower center", fontsize=7, ncol=4, frameon=False)
fig.suptitle(a.title, fontsize=10, x=0.01, ha="left")
fig.tight_layout(rect=(0, 0.05, 1, 0.96))
fig.savefig(a.out, dpi=150)
print("wrote", a.out, {br: (min(sweep.get(br, {}) or [0]), max(sweep.get(br, {}) or [0])) for br in rates}, chip)
