#!/usr/bin/env python3
# 입력 음성 행의 판정 첫 불일치가 ila_ts bit 12 주기 표본의 위상(8192 가지)마다 어디에 오는지 mock_capture.py 와 같은 규칙으로 계산하는 도구
"""usage: phase_scan.py <job e.g. nf_mb_slave256__in> <vvp> <out.json>   (run in b_nf/)
Same simulation, storage rule and judge as mock_capture.py + own_replay_judge_d.py --watch ffff --pre-start 1,
except that the heartbeat (ila_ts bit 12 rising, every 8192 clocks) phase is scanned. Phase = board clock c (= t_now - 4)
of a heartbeat sample, mod 8192. Windowing of the capture is not modelled (one window covers the row; see notes)."""
import bisect, json, os, subprocess, sys
sys.path.insert(0, "<work home>/jane_sim/runs/board_1223/allproto/add14b") if os.path.isdir("<work home>/jane_sim/runs/board_1223/allproto/add14b") else None
job, vvp, out = sys.argv[1:4]
R = job[:-4] if job.endswith("__in") else job
P, L, E = json.load(open("play/%s.json" % job)), json.load(open("plan/%s.json" % job)), json.load(open("rexp/%s.json" % R))
tab = []
for r in P["table"]:
    t = int(r[0] // 1)
    if tab and tab[-1][0] == t:
        tab.pop()
    tab.append((t, r[1], r[2], r[3]))
hx, log = "r2scan/%s.hex" % job, "r2scan/%s.txt" % job
open(hx, "w").write("".join("%08x%02x%02x%02x\n" % r for r in tab))
end = int(L["end_clk"]) + 2000
subprocess.run(["vvp", "-n", vvp, "+table=" + hx, "+rows=%d" % len(tab), "+end=%d" % end, "+out=" + log], check=True, stdout=subprocess.DEVNULL)
ev = {}
for l in open(log):
    a = l.split()
    ev[int(float(a[0]) // 20) + 4] = tuple(int(x.replace("x", "0").replace("z", "0"), 2) for x in a[1:4])
os.remove(log); os.remove(hx)
rows = {t + 1: r for t, *r in tab}
ui, dv, en, uo, uio, oe, prev = 0x82, 0, 0, 0, 0, 0, None
chg = []                                   # (t_now, judge value) of every stored change sample (no heartbeats)
for t in sorted(set(rows) | set(ev) | {-20000, 0}):
    if t == 0:
        ui = 0
    if t in rows:
        ui, dv, en = rows[t]
    if t in ev:
        uo, uio, oe = ev[t]
    bus = (uio & oe) | (dv & en & ~oe & 255) | (~oe & ~en & 255)
    s = (ui, uo, oe, bus)
    if s != prev:
        chg.append((t, "%02x%02x" % (uo, bus)))
    prev = s
st = E["steps"]; ck = [x[0] for x in st]; endc = E["end_clk"]
def at(c):
    i = bisect.bisect_right(ck, c) - 1
    return st[i][1] if i >= 0 else None
# phase-independent part: the judge on the change samples alone (a heartbeat repeats the value before it, so it adds no late check)
first_chg = None; pv = None
for t, s in chg:
    c = t - 4
    if pv is not None and 0 <= c <= endc and int(pv, 16) != int(s, 16):
        if int(pv, 16) not in {int(x, 16) for x in (at(c - 2), at(c - 1), at(c)) if x is not None}:
            first_chg = c; break
    pv = s
    if 0 <= c <= endc and s not in [x for x in (at(c - 1), at(c), at(c + 1)) if x is not None]:
        first_chg = c; break
ct = [t for t, _ in chg]
firsthb = {}
for c in range(0, endc + 1):               # a heartbeat at clock c stores the value of the last change sample at or before t_now c+4
    if len(firsthb) == 8192 or (first_chg is not None and c >= first_chg):
        break
    r = c % 8192
    if r in firsthb:
        continue
    i = bisect.bisect_right(ct, c + 4) - 1
    s = chg[i][1]
    if s not in [x for x in (at(c - 1), at(c), at(c + 1)) if x is not None]:
        firsthb[r] = c
table = [min(x for x in (first_chg, firsthb.get(r)) if x is not None) if (first_chg is not None or r in firsthb) else None for r in range(8192)]
vals = sorted(set(x for x in table if x is not None))
json.dump({"job": job, "first_change_mismatch": first_chg, "first_mismatch_by_phase": table}, open(out, "w"))
print("SCAN %s change-only first mismatch %s; by phase: %d distinct values, min %s max %s, phases set by a heartbeat %d of 8192, no mismatch %d"
      % (job, first_chg, len(vals), vals[0] if vals else None, vals[-1] if vals else None,
         sum(1 for r in range(8192) if r in firsthb and (first_chg is None or firsthb[r] < first_chg)), table.count(None)))
