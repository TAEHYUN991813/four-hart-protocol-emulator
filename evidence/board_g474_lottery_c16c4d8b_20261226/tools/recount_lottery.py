#!/usr/bin/env python3
# 추첨 프로토콜·PS/2 G474 시험의 둘째 세기: 줄마다 count2_<이름>.py 를 돌려 자료만으로 PASS/FAIL 을 다시 정하고 JSON 으로 적는 스크립트(판정기와 코드를 나누지 않음)
"""usage: python3 -I -B recount_lottery.py <plan.tsv> <run folder> [--json <out.json>]
The count2_*.py scripts beside this file count the data of each row a second time; they share no code with the judge. Here
their last line (COUNT2_AGREE or COUNT2_ALL yes|no) becomes a verdict on the data only:
  a measured row         PASS if the data are all right, FAIL if not
  a control row          PASS if the planted error shows in the data (not all right), FAIL if the data are all right
  ctl_ps2_par            not ruled: the planted error is in the parity bit, which the second count does not see
  ctl_ps2_noack          not ruled: the planted error is the missing acknowledge, which the second count does not see
  ps2_inh_*              not ruled: there is no second count for an inhibited frame
MISSING if the records are not there. Prints RECOUNT <row> PASS|FAIL|MISSING|NOT_RULED <count2 lines>, and
RECOUNT_DONE rows= pass= fail= missing= not_ruled=."""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
NOT_RULED = {"ctl_ps2_par": "the planted error is in the parity bit, which the second count does not see",
             "ctl_ps2_noack": "the planted error is the missing acknowledge, which the second count does not see"}


def args(name, ba, pa, pc, bd):
    b = dict(x.split("=", 1) for x in ba.split() if "=" in x); p = pa.split()
    if name.startswith(("mbus_", "ctl_mbus")):
        return "count2_mbus.py", [pc, b["seed"], b["addr"], b["nrec"]]
    if name.startswith(("stk_", "ctl_stk")):
        return "count2_stk.py", [pc, bd, b["seed"], b["n"]]
    if name.startswith(("ps2_", "ctl_ps2")):
        return "count2_ps2.py", [pc, bd, b["mode"], b["seed"], b["n"]] + ([b["badpar"]] if "badpar" in b else [])
    if name.startswith(("ds1302_", "ctl_ds1302")):
        return "count2_ds1302.py", [pc, bd, p[0], p[1]]
    if name.startswith(("hdq_", "ctl_hdq")):
        return "count2_hdq.py", [pc, b["seed"], p[1]]
    if name.startswith(("psx_", "ctl_psx")):
        return "count2_psx.py", [pc, p[0], p[1], p[2], p[3]]
    return None, None


def main():
    plan, ev = sys.argv[1], sys.argv[2]
    out = sys.argv[sys.argv.index("--json") + 1] if "--json" in sys.argv else None
    rows = [l.rstrip("\n").split("\t") for l in open(plan, encoding="utf8") if l.strip() and not l.startswith("#")]
    res = []
    for c in rows:
        name, ba, pa = c[0], "" if c[6] == "-" else c[6], "" if c[8] == "-" else c[8]
        pc, bd = "%s/run_main/%s.txt" % (ev, name), "%s/03_logs/board_%s.txt" % (ev, name)
        if name.startswith("ps2_inh"):
            res.append({"row": name, "verdict": "NOT_RULED", "note": "there is no second count for an inhibited frame"}); continue
        if not (os.path.exists(pc) and os.path.exists(bd)):
            res.append({"row": name, "verdict": "MISSING", "note": "no PC or board record"}); continue
        script, a = args(name, ba, pa, pc, bd)
        if not script:
            res.append({"row": name, "verdict": "MISSING", "note": "no second count for this name"}); continue
        t = subprocess.run([sys.executable, "-I", "-B", os.path.join(HERE, script)] + a, capture_output=True, text=True)
        lines = [l for l in t.stdout.splitlines() if l.startswith("COUNT2")]
        last = re.search(r"^COUNT2_(?:AGREE|ALL) (yes|no)$", lines[-1]) if lines else None
        note = " | ".join(lines)[:600] or (t.stderr.strip().splitlines() or ["no output"])[-1][:300]
        if not last:
            v = "MISSING"
        elif name in NOT_RULED:
            v, note = "NOT_RULED", NOT_RULED[name] + " | " + note
        else:
            right = last.group(1) == "yes"
            v = "PASS" if right != name.startswith("ctl_") else "FAIL"
        res.append({"row": name, "verdict": v, "script": script, "note": note})
    for r in res:
        print("RECOUNT %s %s %s" % (r["row"], r["verdict"], r["note"]))
    n = {k: sum(r["verdict"] == k for r in res) for k in ("PASS", "FAIL", "MISSING", "NOT_RULED")}
    print("RECOUNT_DONE rows=%d pass=%d fail=%d missing=%d not_ruled=%d" % (len(res), n["PASS"], n["FAIL"], n["MISSING"], n["NOT_RULED"]))
    if out:
        json.dump({"rows": res}, open(out, "w"), indent=1)


if __name__ == "__main__":
    main()
