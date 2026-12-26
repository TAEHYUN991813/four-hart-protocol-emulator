# 본 실험 스크립트: 일곱 클럭의 표, 배선별 최고 클럭, 대조를 st_sim 으로 돌려 줄마다 기록 (linux-mini 코어 12, 13 또는 이 PC 코어 8, nice 19)
"""usage: python3 -B limits.py <table|limits|scan|controls|margin> <out file> [<program>:<wiring>:<first clock>,...]      (the list: only these, "limits")
environment, for a run on another PC: ST_CORES (default 12,13), ST_WORKERS (default 2)
table     the four programs at the seven clocks, 2,000 pairs each, wiring "board" (fall 32 ns, rise 103 ns, host reads 24 ns early)
limits    per program and wiring: up from a low clock in steps of 0.05 MHz with 300 pairs until the first clock with an error, then in steps of
          0.01 MHz with 2,000 pairs from 0.05 below it (the last clock without an error) up to the first error (lower if there is an error at the
          lowest one). The tuning program does these 2,000 pairs in five parts, each after a reset and a new search. Limit: every clock up to it
          is without an error. "fall" and "tuned" with the wiring "board" were done before this was shortened: from 0.10 below to 0.05 above.
          A first version went on until three clocks in a row had an error; for the tuning program that would have passed over single clocks
          at which the search fails (6.00 MHz), so the rule was made stricter.
          "fitted" (rise 95 ns) is the wiring that agrees with all three board results, see model_wires.sh.
scan      the tuning program from 0.525 to 5.825 MHz in steps of 0.05 MHz with 200 pairs, to see that there is no hole (between the clocks of "limits")
controls  offset forced 12 clocks away; one wrong bit sent back in one round of the search; a pause of 100 ms
margin    the board rows with the delays changed by a few ns, for the ranges of the registration"""
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

CLOCKS = [0.5625, 1.125, 2.25, 3.0, 3.125, 3.5, 4.5]
PROG = {"tuned": ("tune", "spi_device_selftune"), "fall": ("plain", "spi_device_plain"), "rise": ("plain", "spi_device_plain_rise"),
        "shifter": ("plain", "spi_device_plain_shifter"), "forced12": ("tune", "spi_device_selftune_ctl12")}
WIRES = {"board": (32, 103), "fitted": (32, 95), "fast": (32, 50), "slow": (32, 160), "equal": (103, 103)}
START = {"tuned": 4.0, "fall": 1.2, "rise": 2.6, "shifter": 2.6}
CORES, WORKERS = os.environ.get("ST_CORES", "12,13"), int(os.environ.get("ST_WORKERS", "2"))
out = open(sys.argv[2], "a", buffering=1)


def sim(prog, mhz, wire="board", pairs=2000, seed=1, **kw):
    mode, fw = PROG[prog]
    mf, mr = WIRES[wire] if isinstance(wire, str) else wire
    tag = f"{prog}:{wire}" if isinstance(wire, str) else f"{prog}:mf{mf}mr{mr}"
    a = ["taskset", "-c", CORES, "nice", "-n", "19", "./st_sim", f"mode={mode}", f"fw=hex/{fw}.hex", f"mhz={mhz}",
         f"mf={mf}", f"mr={mr}", f"pairs={pairs}", f"seed={seed}", "gap=5"]
    a += [f"{k}={v}" for k, v in kw.items()] + ["tag=" + tag + "".join(f":{k}{v}" for k, v in kw.items())]
    line = subprocess.run(a, capture_output=True, text=True).stdout.strip()
    out.write(line + "\n")
    m = re.search(r"wrong_reads (\d+) wrong_bits (\d+)", line)
    return int(m[1]), int(m[2])


def par(jobs):
    with ThreadPoolExecutor(WORKERS) as ex:
        return list(ex.map(lambda j: sim(*j[0], **j[1]), jobs))


def rng(a, b, s):
    return [round(a + s * i, 4) for i in range(int(round((b - a) / s)) + 1)]


def limit(prog, wire, first):
    first, w = float(first), 0                             # coarse
    while not w:
        w = sim(prog, first, wire, 300)[0]
        first = first if w else round(first + 0.05, 4)
    parts = [(400, s) for s in range(2, 7)] if prog == "tuned" else [(2000, 2)]
    fine = lambda x: (x, sum(sim(prog, x, wire, n, seed=s)[0] for n, s in parts))
    res = []
    for x in rng(round(first - 0.05, 4), first, 0.01):
        res.append(fine(x))
        if res[-1][1]:
            break
    else:
        res[-1] = (first, w)                               # the error of the coarse run counts
    while res[0][1]:
        res = [fine(x) for x in rng(round(res[0][0] - 0.05, 4), round(res[0][0] - 0.01, 4), 0.01)] + res
    ok = [x for i, (x, w) in enumerate(res) if all(v == 0 for _, v in res[:i + 1])]
    out.write(f"LIMIT {prog} {wire} fall {WIRES[wire][0]} ns rise {WIRES[wire][1]} ns: highest clock without an error {ok[-1]:.2f} MHz; wrong reads of 2000: "
              + " ".join(f"{x:.2f}:{w}" for x, w in res) + "\n")


what = sys.argv[1]
out.write(f"# {what} start {time.strftime('%F %T')}\n")
if what == "table":
    par([((p, c), {}) for p in ("tuned", "fall", "rise", "shifter") for c in CLOCKS])
if what == "limits":
    jobs = [tuple(x.split(":")) for x in sys.argv[3].split(",")] if len(sys.argv) > 3 else [(p, w, START[p]) for w in WIRES for p in START]
    with ThreadPoolExecutor(WORKERS) as ex:
        list(ex.map(lambda j: limit(*j), jobs))
if what == "scan":
    par([(("tuned", c), dict(pairs=200, seed=3)) for c in rng(0.525, 5.825, 0.05)])
if what == "controls":
    par([(("forced12", c), {}) for c in CLOCKS]
        + [(("tuned", c), dict(pairs=200, flip=k)) for c, k in ((1.125, 14), (1.125, 37), (2.25, 13), (2.25, 41), (3.0, 13), (3.0, 37), (4.5, 13), (4.5, 41))]
        + [(("tuned", c), dict(pairs=200, pause=100)) for c in (1.125, 4.5)])
if what == "margin":
    par([((p, c, (mf, mr)), dict(pairs=300, early=e)) for p in ("tuned", "fall", "rise") for c in (1.125, 2.25, 3.0, 4.5)
         for mf, mr, e in ((24, 95, 24), (40, 111, 24), (32, 103, 18), (32, 103, 30), (26, 111, 27), (38, 95, 21))])
out.write(f"# {what} end {time.strftime('%F %T')}\n")
