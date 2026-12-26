#!/usr/bin/env python3
# SWO·I2S 시험의 둘째 세기: 줄마다 count2_swo.py·count2_i2s.py 를 돌려 칩이 받은 자료만으로 규칙의 자료 부분을 다시 판정하고 JSON 으로 적는 스크립트(판정기와 코드를 나누지 않음)
"""usage: python3 -I -B recount_swo_i2s.py <plan.tsv> <run folder> [--json <out.json>]
For each row it runs the second count beside it (count2_swo.py on 03_logs/board_<row>.txt with the row's seed and sizes, and
count2_i2s.py on the whole folder), and rules on the chip's data only:
  swo_*          the window is whole: an end marker, every packet equal to the seed's at its index, as many as the G474
                 wrote and the end marker's k the same, stimulus counted = written + 1, no header, framing or extension
                 count, at least 2 synchronization, 1 overflow and 1 hardware packet, timestamps only with ts on
  ctl_swo_*      the window is not whole
  i2s_f*         at least 50 frames kept (count2 sees every tenth snapshot, so a tenth of the judge's 500), none wrong, no step
                 in the left words, the newest left word moved by 0.98 to 1 times the frames the G474 sent
  ctl_i2s_bug_*, ctl_i2s_fspol_*   at least 50 frames kept and at least 0.9 of them wrong
  ctl_i2s_speed_*                  not right by the i2s_f rule
The side of the G474 (underruns, clock flags, the late flag, the rate) is read by the judge only. Prints one line a row:
RECOUNT <row> PASS|FAIL|MISSING <count2 line>, and RECOUNT_DONE rows= pass= fail= missing=."""
import json, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
plan, ev = sys.argv[1], sys.argv[2]
out = sys.argv[sys.argv.index("--json") + 1] if "--json" in sys.argv else None
rows = [l.rstrip("\n").split("\t") for l in open(plan, encoding="utf8") if l.strip() and not l.startswith("#")]
i2s = {}
if any("i2s" in r[0] for r in rows):
    # count2_i2s.py reads every row of the plan it is given as an I2S row: it gets the I2S rows only
    with tempfile.NamedTemporaryFile("w", suffix=".tsv", delete=False) as f:
        f.write("".join("\t".join(r) + "\n" for r in rows if "i2s" in r[0]))
    p = subprocess.run([sys.executable, "-I", "-B", HERE + "/count2_i2s.py", f.name, ev], capture_output=True, text=True).stdout
    os.unlink(f.name)
    for l in p.splitlines():
        if l.startswith("COUNT2 "):
            i2s[l.split()[1]] = l
res = []
for c in rows:
    name, pa = c[0], c[8].split()
    if "swo_" in name:
        board, pc = "%s/03_logs/board_%s.txt" % (ev, name), "%s/run_main/%s.txt" % (ev, name)
        if not (os.path.exists(board) and os.path.exists(pc)):
            res.append({"row": name, "verdict": "MISSING", "note": "no board or PC record"})
            continue
        t = subprocess.run([sys.executable, "-I", "-B", HERE + "/count2_swo.py", board, pa[3], pa[7], pc], capture_output=True, text=True).stdout
        g = re.search(r"packets in the window (\d+), equal at their index (\d+), different (\d+), ended (\d+), end k (-?\d+), cut (\d+)", t)
        d = dict((k, int(v)) for k, v in re.findall(r"(\w+)=(\d+)", (re.search(r"counters from the markers (.*)", t) or re.search("()", "")).group(1)))
        w = re.search(r"G474 wrote (\d+)", t)
        sent = int(w.group(1)) if w else -1
        whole = bool(g and d) and g.group(4) == "1" and g.group(3) == "0" and int(g.group(2)) == sent and int(g.group(5)) == sent & 0xFFFF
        whole = whole and d.get("stim") == sent + 1 and d.get("herr") == d.get("ferr") == d.get("ext") == 0
        whole = whole and d.get("sync", 0) >= 2 and d.get("ovf", 0) >= 1 and d.get("hw", 0) >= 1 and (d.get("ts", 0) >= 1 if pa[2] == "1" else d.get("ts") == 0)
        ok = whole if name.startswith("swo_") else not whole
        agree = "COUNT2_AGREE yes" in t
        note = " | ".join(l[7:] for l in t.splitlines() if l.startswith("COUNT2 ")) + " | equal to the board's own lines: " + ("yes" if agree else "no")
        res.append({"row": name, "verdict": "PASS" if ok else "FAIL", "all": sent, "right": int(g.group(2)) if g else 0, "whole": whole, "count2_agree": agree, "note": note})
    else:
        l = i2s.get(name)
        if not l:
            res.append({"row": name, "verdict": "MISSING", "note": "no COUNT2 line"})
            continue
        k = dict(x.split("=", 1) for x in l.split()[2:])
        fr, wr, st, sr = int(k["frames"]), int(k["wrong"]), int(k["steps"]), float(k["span_ratio"])
        right = fr >= 50 and wr == 0 and st == 0 and 0.98 <= sr <= 1.0
        if name.startswith("i2s_f"):
            ok = right
        elif name.startswith(("ctl_i2s_bug", "ctl_i2s_fspol")):
            ok = fr >= 50 and wr >= 0.9 * fr
        else:
            ok = not right
        res.append({"row": name, "verdict": "PASS" if ok else "FAIL", "all": fr, "right": fr - wr, "count2_agree": k["agree"] == "yes", "note": l[7:]})
for r in res:
    print("RECOUNT %s %s %s" % (r["row"], r["verdict"], r["note"][:600]))
n = {v: sum(r["verdict"] == v for r in res) for v in ("PASS", "FAIL", "MISSING")}
print("RECOUNT_DONE rows=%d pass=%d fail=%d missing=%d" % (len(res), n["PASS"], n["FAIL"], n["MISSING"]))
if out:
    json.dump({"rows": res}, open(out, "w"), indent=1)
