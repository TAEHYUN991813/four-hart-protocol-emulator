# CAN 결함 주입 보드 실행의 칩 기록과 KD240 can0 통계(기준값 대비 차이)를 PREREG 기대값과 대조하는 판정기
# usage: python3 judge_can_inject.py <plan_can_inject.json> <run dir>   (run dir: 03_logs/<step>.chip, kd240_<k>.txt)
import json, os, re, sys

plan = json.load(open(sys.argv[1]))
run = sys.argv[2]
L = os.path.join(run, "03_logs")


def kd(path):
    t = open(path).read()
    m = re.search(r"can state (\S+) \(berr-counter tx (\d+) rx (\d+)\)", t)
    b = re.search(r"bitrate (\d+) sample-point ([0-9.]+)", t)
    e = re.search(r"re-started bus-errors arbit-lost error-warn error-pass bus-off\s+(-?\d+)\s+(-?\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)", t)
    if not (m and b and e):
        return None
    return {"state": m.group(1), "tec": int(m.group(2)), "rec": int(m.group(3)), "bitrate": int(b.group(1)),
            "sp": b.group(2), "restarts": int(e.group(1)), "bus_errors": int(e.group(2)), "bus_off": int(e.group(6))}


out, bad = [], 0
base = kd(os.path.join(L, "kd240_base.txt"))
if base is None:
    print("CANINJ NOT_JUDGED kd240_base.txt unreadable"); sys.exit(2)
out.append("base %s" % json.dumps(base))
if base["rec"] != 0 or base["tec"] != 0 or base["state"] != "ERROR-ACTIVE":
    out.append("base not 0/0 ERROR-ACTIVE: the table is counted from REC 0 (PREREG); not judged")
    print("\n".join(out)); print("CANINJ NOT_JUDGED base"); sys.exit(2)
prev = base
group = []
for s in plan["steps"]:
    n = s["name"]
    cf, kf = os.path.join(L, n + ".chip"), os.path.join(L, "kd240_" + n + ".txt")
    if not (os.path.exists(cf) and os.path.exists(kf)):
        out.append("%-12s MISSING" % n); bad += 1; break
    m = re.search(r"answer 0x([0-9a-f]+) try (\d+) log (\[.*?\]) cnt (\[.*?\])", open(cf).read())
    k = kd(kf)
    if not m or k is None:
        out.append("%-12s UNREADABLE" % n); bad += 1; break
    chip = {"answer": int(m.group(1), 16), "log": json.loads(m.group(3)), "cnt": json.loads(m.group(4))}
    want = s["chip"]
    ok_chip = chip["answer"] == want["answer"] and chip["log"] == [list(x) for x in want["log"]] and chip["cnt"] == want["cnt"]
    r = s["rec"]
    # revision 4: the state is judged from the counters of the same read (Bosch 2.0 rules 9 and 11:
    # passive at 128 or more, active at 127 or less), not from the Linux string. xilinx_can.c
    # (5.15.125, 988-1010) updates priv->can.state only in an error interrupt (and after a good
    # RX/TX, 946-967), while REC is read from ECR at each read (1466-1490): after a +8 that takes
    # REC over 127 without a new interrupt the string still says ERROR-WARNING (run_093904 a13).
    # The Linux string stays an information column.
    st = "ERROR-PASSIVE" if max(k["rec"], k["tec"]) >= 128 else "ERROR-ACTIVE"
    fixed = k["tec"] == base["tec"] and k["bus_off"] == base["bus_off"]

    def meets(r, state):
        return ((r[0] <= k["rec"] <= r[1]) if isinstance(r, list) else k["rec"] == r) and st == state
    if isinstance(r, dict):
        # a step of a hypothesis group (PREREG revision 3): REC and state per hypothesis; the
        # group agrees only if one hypothesis meets every step of it (checked after the loop)
        hyp = {h for h in r if meets(r[h], s["state"][h])}
        group.append((len(out), hyp))
        ok = ok_chip and fixed and bool(hyp)
        tag = ", H " + ",".join(sorted(hyp)) if hyp else ", no H"
    else:
        ok = ok_chip and fixed and meets(r, s["state"])
        tag = ""
    bad += not ok
    out.append("%-12s %s chip %s (want %s) REC %d (want %s%s, step %+d) %s TEC %d bus-off %+d | info Linux %s bus-errors %+d restarts %+d" % (
        n, "agree" if ok else "DIFFERS", json.dumps(chip), json.dumps(want), k["rec"], json.dumps(r), tag, k["rec"] - prev["rec"],
        st, k["tec"], k["bus_off"] - base["bus_off"], k["state"], k["bus_errors"] - prev["bus_errors"], k["restarts"] - prev["restarts"]))
    prev = k
if group:
    common = set.intersection(*[h for _, h in group])
    # step lines stay per step; a group that no single hypothesis meets counts as one more difference
    bad += not common
    out.append("group of %d steps %s: hypothesis %s" % (len(group), "agree" if common else "DIFFERS",
                                                       ",".join(sorted(common)) if common else "none meets every step"))
out.append("CANINJ %s (%d of %d steps%s differ)" % ("AGREES" if bad == 0 else "DIFFERS", bad, len(plan["steps"]),
                                                  " and the group" if group else ""))
print("\n".join(out))
open(os.path.join(L, "judge.txt"), "w").write("\n".join(out) + "\n")
sys.exit(0 if bad == 0 else 1)
