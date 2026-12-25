#!/usr/bin/env python3
# 세 곳(이 PC, linux-mini, window-mini)에서 가져온 파이프라인 기록으로 펌웨어마다 시험·길이·재생 행·창·판정 예행을 모은 (a) 표를 만드는 도구 (sub2, 12-25)
"""usage: make_table.py <board_rest folder>  -> table_a.tsv, table_a.md, and the list of ready rows (ready_rows.txt)"""
import csv, os, re, sys

B = sys.argv[1]
SRC = [B, B + "/fetch/lm", B + "/fetch/wm"]
jobs = list(csv.DictReader(open(B + "/jobs.tsv"), delimiter="\t"))


def find(j):
    best = None
    for s in SRC:
        p = "%s/log/%s.pipe.txt" % (s, j)
        if os.path.exists(p):
            t = open(p, errors="replace").read()
            if "PIPE_DONE" in t:
                return s, t
            best = best or (s, t)
    return best or (None, "")


def sim(j):
    for s in SRC:
        p = "%s/sim/%s/done" % (s, j)
        if os.path.exists(p):
            d = open(p).read()
            if "PASS=1 FAIL=0" in d:
                return d.strip()
            last = d.strip()
    return locals().get("last", "")


NOTE = {"021_edge_learn": "cannot replay: inputs off the clock grid (offgrid rows in the table), the replay differs from the simulation",
        "130_usb_fs_pb": "cannot replay: inputs off the clock grid (offgrid rows in the table), the replay differs from the simulation",
        "new_usb_fs_pb_reenum": "cannot replay: inputs off the clock grid (offgrid rows in the table), the replay differs from the simulation",
        "017_dly_train": "cannot replay: uses the delay lines; under -DSYNTHESIS (wire taps, as the bit) the test fails",
        "086_psi5": "replaced by 086_psi5_sync: the RTL replay differs in the second start of the chip within this test (not examined)"}
rows, ready = [], []
for r in jobs:
    j = r["job"]
    if r["status"] != "RUN":
        rows.append([j, r["firmware"], "-", "-", "-", "-", "-", r["status"]]); continue
    s, t = find(j); sd = sim(j)
    g = lambda pat: (re.search(pat, t, re.M) or [None, ""])[1] if t else ""
    end = g(r"^OWN_REPLAY_EXPECT \S+ period \S+ steps \d+ end_clk (\d+)")
    nrow = g(r"^PLAY %s rows=(\d+)" % re.escape(j))
    win = g(r"^PLAYT %s depth \d+ windows (\d+)" % re.escape(j))
    rep = g(r"^REPLAY %s (SAME|DIFF)" % re.escape(j))
    own = g(r"BOARD_OWN_JUDGE:(\w+) run=%s own" % re.escape(j))
    neg = g(r"BOARD_OWN_JUDGE:(\w+) run=%s_neg" % re.escape(j))
    inn = g(r"BOARD_OWN_JUDGE:(\w+) run=%s__in" % re.escape(j))
    pred = g(r"^PREDICT %s__in first mismatch \[(\d+)" % re.escape(j))
    tr = g(r"^NEG_INPUT \S+ .*\(try (\d)\)") or ("0" if "NEG_INPUT" in t else "")
    if not sd or "PASS=1 FAIL=0" not in sd:
        why = "simulation did not pass: " + (sd[:60] if sd else "not run")
    elif "PIPE_DONE" not in t:
        why = "pipeline not finished" + (" (" + (re.findall(r"^(?:Traceback|\w*Error|NEG_STOP|STOP).*$", t, re.M) or ["running"])[-1][:70] + ")" if t else "")
    elif rep == "SAME" and own == "PASS" and neg == "FAIL" and inn == "FAIL" and pred:
        tb = "%s/boardtab/%s.tsv" % (s, j)
        n_tab = sum(1 for _ in open(tb)) if os.path.exists(tb) else 0
        if n_tab > 262144: why = "table longer than the player (262,144 rows): %d rows; needs a shorter test or two parts" % n_tab
        else: why = "READY"; ready.append(j)
    else:
        why = "check: replay %s own %s neg %s input %s" % (rep, own, neg, inn)
    why = NOTE.get(j, why) if not why.startswith("READY") else why
    rows.append([j, r["firmware"], r["test"], end, nrow, win, "%s/%s/%s/%s" % (own, neg, inn, pred) + (" try%s" % tr if tr not in ("", "0") else ""), why])
with open(B + "/table_a.tsv", "w") as f:
    f.write("job\tfirmware\ttest\tclocks\treplay_rows\twindows\tmock own/neg/input/first_mismatch\tstatus\n")
    for x in rows: f.write("\t".join(map(str, x)) + "\n")
open(B + "/ready_rows.txt", "w").write("".join(x + "\n" for x in ready))
n = {}
for x in rows: k = x[-1].split(":")[0].split(" (")[0]; n[k] = n.get(k, 0) + 1
print("TABLE", len(rows), "rows;", ", ".join("%s %d" % kv for kv in sorted(n.items(), key=lambda kv: -kv[1])))
