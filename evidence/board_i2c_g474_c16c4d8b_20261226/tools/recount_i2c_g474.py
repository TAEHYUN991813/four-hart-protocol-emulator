#!/usr/bin/env python3
# G474 I2C 창 시험의 원자료를 판정기와 코드를 나누지 않고 다시 세는 스크립트: 훑기의 두 끝, 칩의 답, 전송 수, 대조군
"""Counts the external I2C run again from the raw lines of the host. Shares no code with the judge.
usage: recount_i2c_g474.py <folder with run.txt, c1.txt, c2.txt and plan_i2c_g474.tsv, or their parent> [--json <file>] [--tsv <file>]
One clock is 20 ns. "Offset" is the time from the predicted fall of SCL to the change of SDA, in clocks."""
import collections, glob, json, os, statistics, sys
a = sys.argv[1:]; d = a[0]
def find(n):
    f = [p for p in glob.glob(d + "/**/" + n, recursive=True)]; assert f, "no " + n; return sorted(f, key=len)[0]
def lines(n): return [l.split() for l in open(find(n), encoding="utf8", errors="replace") if l.strip()]
plan = {}
for l in open(find("plan_i2c_g474.tsv"), encoding="utf8"):
    if l[0] != "#" and l.strip(): c = l.rstrip("\n").split("\t"); plan[int(c[1])] = dict(timingr=c[2], hz=int(c[3]), per=float(c[4]), lo=float(c[5]), hi=float(c[6]))
run, bad = collections.OrderedDict(), 0
for c in lines("run.txt"):
    if c[0] == "BAD": bad += 1
    if c[0] not in ("INIT", "AUTO", "SWEEP", "COUNT"): continue
    s = run.setdefault(int(c[1]), dict(auto=[], sweep=[], n=0, nak=0))
    if c[0] == "AUTO": s["auto"].append(dict(host=int(c[3], 16), chip=int(c[4], 16), lo=int(c[5]), hi=int(c[6]), mid=int(c[7]), per=float(c[8]), same=c[9] == "1", ident=c[10] == "1"))
    if c[0] == "SWEEP": s["sweep"].append((int(c[2]), int(c[3]), c[4]))
    if c[0] == "COUNT": s["n"] += int(c[3]); s["nak"] += int(c[6])
def window(full, first, digits):       # every stretch of offsets with all reads right, as (first, last)
    out, on = [], None
    for i, ch in enumerate(digits + "0"):
        if int(ch) == full and on is None: on = i
        if int(ch) != full and on is not None: out.append((first + on, first + i - 1)); on = None
    return out
wide = widest = 0; rows, other, lone, dlo, dhi, far_ok, far_n, differ, twice, ident, perr, plo, phi = [], 0, [], collections.Counter(), collections.Counter(), 0, 0, 0, 0, 0, [], [], []
for i, s in run.items():
    w = window(*s["sweep"][0]) if len(s["sweep"]) == 1 else []
    if not w: rows.append((i, None)); continue
    lo, hi = max(w, key=lambda x: x[1] - x[0]); other += len(w) - 1; p = plan[i]; lone += [(i, x[0], x[1]) for x in w if x != (lo, hi)]; plo.append(lo - p["lo"]); reach = hi < 125
    if p["hi"] < 126: phi.append(hi - p["hi"])
    for x in s["auto"]:
        dlo[x["lo"] - lo] += 1
        if reach: dhi[x["hi"] - hi] += 1
        else: far_n += 1; far_ok += x["hi"] >= 125
        y = max(abs(x["lo"] - lo), abs(x["hi"] - hi) if reach else 0); wide += y > 1; widest = max(widest, y)
        differ += x["host"] != x["chip"]; twice += not x["same"]; ident += not x["ident"]
    m = statistics.mean(x["per"] for x in s["auto"]); perr.append(m - p["per"]); t = int(p["timingr"], 16); tp = ((t >> 28) + 1) / 144e6
    rows.append((i, p["timingr"], p["hz"], 50e6 / m, m, ((t >> 8 & 255) + 1) * tp * 1e9, ((t & 255) + 1) * tp * 1e9, lo, hi if reach else None, len(s["auto"]), min(x["lo"] for x in s["auto"]), max(x["lo"] for x in s["auto"])))
ok = [r for r in rows if r[1]]; khz = [r[3] / 1e3 for r in ok]; tot = sum(dlo.values())
c1 = [c for c in lines("c1.txt") if c[0] == "AUTO"]; c2 = [c for c in lines("c2.txt") if c[0] == "AUTO"]; first = ok[0]
before = [-20 * r[7] for r in ok]; high = [r[5] for r in ok]; late = [20 * r[8] - r[6] for r in ok if r[8] is not None]     # ns before the predicted fall; SCL high as set; the late end minus SCL low as set
F = dict(settings=len(ok), planned=len(plan), khz_lo=min(khz), khz_hi=max(khz), searches=tot, per_setting=sorted(set(r[9] for r in ok)), dlo=dict(sorted(dlo.items())), dhi=dict(sorted(dhi.items())),
         reach=sum(r[8] is not None for r in ok), reach_khz=[min([r[3] / 1e3 for r in ok if r[8] is not None], default=0), max([r[3] / 1e3 for r in ok if r[8] is not None], default=0)], far_ok=far_ok, far_n=far_n, other=other, lone=lone, plo=[min(plo), max(plo)], phi=[min(phi, default=0), max(phi, default=0)],
         wide=wide, widest=widest, differ=differ, twice=twice, ident=ident, perr=[min(perr), max(perr)], transfers=sum(s["n"] for s in run.values()), nak=sum(s["nak"] for s in run.values()), bad=bad, before=[min(before), max(before)], high=[min(high), max(high)], late=[min(late, default=0), max(late, default=0)],
         c1=len(c1), c1_hi=dict(collections.Counter(int(c[6]) for c in c1)), c1_lo=dict(collections.Counter(int(c[5]) - first[7] for c in c1)), c2=len(c2), c2_all=sum(int(c[4], 16) == (1 << 48) - 1 for c in c2), spread=max(r[11] - r[10] for r in ok))
print(f"settings {F['settings']} of {F['planned']} planned, SCL measured by the chip {F['khz_lo']:.1f} to {F['khz_hi']:.1f} kHz; searches of the chip {tot} ({F['per_setting']} a setting)")
print(f"host's sweep: 255 offsets a setting; early end, sweep minus prediction {F['plo'][0]:+.2f} to {F['plo'][1]:+.2f} clocks; late end, where the prediction is inside the sweep, {F['phi'][0]:+.2f} to {F['phi'][1]:+.2f}")
print(f"early end, chip minus sweep, clocks: {F['dlo']}; answers at one setting spread over {F['spread']} at most")
print(f"late end inside the reach at {F['reach']} settings ({F['reach_khz'][0]:.1f} to {F['reach_khz'][1]:.1f} kHz), chip minus sweep: {F['dhi']}; outside it at the others, and the chip says so in {far_ok} of {far_n}")
print(f"the early end lies {F['before'][0]:.0f} to {F['before'][1]:.0f} ns before the fall of SCL, with the high time of SCL set to {F['high'][0]:.0f} to {F['high'][1]:.0f} ns; the late end minus the low time that is set: {F['late'][0]:+.0f} to {F['late'][1]:+.0f} ns")
print(f"offsets outside the window at which all four reads were right as well: {len(lone)}" + (" (setting, first, last: " + "; ".join("%d, %d, %d" % x for x in lone) + ")" if lone else ""))
print(f"chip's bitmap and the host's record differ in {differ} searches; result read twice different in {twice}, ID bytes wrong in {ident}; period measured by the chip against the prediction {F['perr'][0]:+.3f} to {F['perr'][1]:+.3f} clocks")
print(f"transfers {F['transfers']}, not acknowledged {F['nak']}; BAD lines {bad}")
print(f"control 1 (the host spoils some answers): {F['c1']} searches, upper end {F['c1_hi']}, lower end minus the sweep's {F['c1_lo']}; control 2 (launcher unused): {F['c2']} searches, all 48 rounds right in {F['c2_all']}")
# The last line uses the registered rule. The first version, written before the run, asked for 1 clock in every search.
one = widest <= 2 and wide * 100 <= tot
print(f"searches with an end more than 1 clock from the host's sweep: {wide} of {tot}, largest difference {widest} (the registered rule: at most 2, and more than 1 in at most 1 of 100)")
print("RECOUNT", "OK" if one and not (differ or twice or ident or bad or F["nak"]) and far_ok == far_n and F["settings"] == F["planned"] and set(F["c1_hi"]) == {-4} and F["c2_all"] == F["c2"] > 0 else "DIFFERS: read the lines above")
if "--json" in a: json.dump(F, open(a[a.index("--json") + 1], "w"), indent=1)
if "--tsv" in a: open(a[a.index("--tsv") + 1], "w").write("id\ttimingr\tscl_est_Hz\tscl_measured_Hz\tperiod_clocks\tscl_high_set_ns\tscl_low_set_ns\tsweep_lo\tsweep_hi\tsearches\tchip_lo_min\tchip_lo_max\n" + "".join("\t".join("out" if v is None else f"{v:.3f}" if isinstance(v, float) else str(v) for v in r) + "\n" for r in ok))
