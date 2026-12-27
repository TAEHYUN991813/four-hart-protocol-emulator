#!/usr/bin/env python3
# 재생표를 보드 모형 벤치(tb_replay_board.v)에 넣어 얻은 칩 출력으로 보드 ILA 창 CSV 를 흉내 내는 예행 도구
"""usage: mock_capture.py <play.json (shifted)> <plan.json> <tree> <workdir> <out prefix>
Same columns, storage rule (any change of ui_in / uo_out / uio_in / uio_oe, or ila_ts bit 12 rising), trigger samples and
window depth as the board run; the runner's own stitch, t0 and judge steps then read these files."""
import bisect, csv, hashlib, json, os, subprocess, sys
pj, plan, tree, work, pre = sys.argv[1:6]
HERE = os.path.dirname(os.path.abspath(__file__))
P, L = json.load(open(pj)), json.load(open(plan))
tag = hashlib.sha256((tree + open(HERE + "/tb_replay_board.v").read()).encode()).hexdigest()[:12]
vvp = os.path.join(work, "replay_%s.vvp" % tag)
assert os.path.exists(vvp), "run replay_check_board_t.py first (it compiles " + vvp + ")"
tab = []
for r in P["table"]:                       # one row per clock, the last one wins (play2board.py)
    t = int(r[0] // 1)
    if tab and tab[-1][0] == t:
        tab.pop()
    tab.append((t, r[1], r[2], r[3]))
hx, log = os.path.join(work, P["job"] + ".mock.hex"), os.path.join(work, P["job"] + ".mock.txt")
open(hx, "w").write("".join("%08x%02x%02x%02x\n" % r for r in tab))
end = int(L["end_clk"]) + 2000
subprocess.run(["vvp", "-n", vvp, "+table=" + hx, "+rows=%d" % len(tab), "+end=%d" % end, "+out=" + log], check=True, stdout=subprocess.DEVNULL)
nx = 0                                     # output states with an x or z (read as 0 here)
ev = {}                                    # t_now -> chip outputs (uo, uio, oe) at the end of that clock
for l in open(log):
    a = l.split()
    nx += any(c in x for x in a[1:4] for c in "xz")
    ev[int(float(a[0]) // 20) + 4] = tuple(int(x.replace("x", "0").replace("z", "0"), 2) for x in a[1:4])
os.remove(log)
rows = {t + 1: r for t, *r in tab}
last_t = tab[-1][0] + 1
BASE = int(os.environ.get("MOCK_BASE", "1C0000A0"), 16)                          # ila_ts at t_now = 0
smp, ui, dv, en, uo, uio, oe, prev, fight = [], 0x82, 0, 0, 0, 0, 0, None, 0
hbs = {t for t in range(-30000, end + 4) if (BASE + t) & 0x1FFF == 0x1000}
for t in sorted(set(rows) | set(ev) | hbs | {-20000, 0}):
    if t == 0:
        ui = 0
    if t in rows:
        ui, dv, en = rows[t]
    if t in ev:
        uo, uio, oe = ev[t]
    bus = (uio | ~oe) & (dv | ~en) & 255
    s = (ui, uo, oe, bus)
    fight += bool(oe & en & (uio ^ dv))    # chip and player drive one pin to different levels (the bench gives the chip, the board an AND)
    if s != prev or t in hbs:
        smp.append((t, s, int(s != prev)))
    prev = s
ts = [x[0] for x in smp]
H = ["Sample in Buffer", "Sample in Window", "TRIGGER", "pad_in[7:0]", "ui_in_w[7:0]", "uo_out[7:0]", "uio_oe[7:0]", "uio_in[7:0]", "ila_ts[31:0]", "chg", "play_t[25:2]"]
n = []
for w in L["windows"]:
    b = 0 if w["i"] == 0 else w["B_board"]
    k = bisect.bisect_right(ts, b) - 1
    part = list(smp)
    if ts[k] != b:                         # the trigger sample is stored even without a change
        part.insert(k + 1, (b, smp[k][1], 0)); k += 1
    part = part[max(0, k - L["pos"]):k + L["depth"] - L["pos"]]
    n.append(len(part))
    with open("%s_w%d.csv" % (pre, w["i"]), "w", newline="") as f:
        g = csv.writer(f); g.writerow(H); g.writerow(["Radix - UNSIGNED", "UNSIGNED", "UNSIGNED"] + ["HEX"] * 8)
        for i, (t, s, c) in enumerate(part):
            g.writerow([i, i, int(t == b), "00", "%02x" % s[0], "%02x" % s[1], "%02x" % s[2], "%02x" % s[3], "%08x" % ((BASE + t) & 0xFFFFFFFF), c,
                        "%06x" % (max(0, min(t, last_t)) >> 2)])
print("MOCK_CAPTURE %s windows %d samples %s x_states %d drive_conflicts %d" % (P["job"], len(n), n, nx, fight))
