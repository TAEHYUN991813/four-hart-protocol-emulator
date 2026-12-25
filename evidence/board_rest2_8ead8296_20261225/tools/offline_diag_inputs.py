#!/usr/bin/env python3
# 2 차 진단 단계에서 실행기의 이름 검사 때문에 NOTRUN 으로 적힌 12 행을, 남은 캡처(stitch 된 csv)로 실행기와 같은 판정 도구를 써서 나중에 따로 읽는 도구 (sub2, 12-26)
"""usage: offline_diag_inputs.py <diag run dir> <board2 folder>
For every row of replay/rest2_diag_rows.tsv except the four masked rows: t0 from replay_ila.py t0 on the stored <job>.csv and the
row's board table (as the runner does), then own_replay_judge_d.py against the row's expectation; for the input controls the
first mismatch is compared with the registered prediction by tools/first_mismatch.py (CONTROL_OK within 4 clocks).
Prints one line per row: OFFLINE <job> <kind> t0 <hex> <judge line> [<control line>]."""
import os, re, subprocess, sys

D, B = sys.argv[1:3]
A = "<work>/GATE/allproto_board_20261216"
py = [sys.executable, "-B"]
for l in open(os.path.join(B, "replay/rest2_diag_rows.tsv")):
    if l.startswith("#") or l.startswith("job\t"): continue
    job, fw, kind, play, ref, pos = l.rstrip("\n").split("\t")
    if kind == "own" and not job.startswith("d"): continue          # the masked rows: judge_diag.py
    csv = os.path.join(D, "04_capture_data", job + ".csv"); tab = os.path.join(B, play[3:]); exp = os.path.join(B, ref[3:])
    if not os.path.exists(csv): print("OFFLINE %s %s NO_CAPTURE" % (job, kind)); continue
    t0l = subprocess.run(py + [A + "/replay/replay_ila.py", "t0", csv, tab], capture_output=True, text=True).stdout.strip().splitlines()
    t0 = t0l[-1].split()[1] if t0l else None
    if not t0: print("OFFLINE %s %s NO_T0" % (job, kind)); continue
    out = subprocess.run(py + [A + "/add14b/own_replay_judge_d.py", fw, csv, exp, "--t0-ts", t0, "--watch", "ffff", "--run", job, "--pre-start", "1"],
                         capture_output=True, text=True).stdout
    jt = os.path.join("/dev/shm", "offline_%s.judge.txt" % job); open(jt, "w").write(out)
    jl = next((x for x in out.splitlines() if x.startswith("ALLPROTO")), "no judge line")
    extra = ""
    if kind == "ownin":
        extra = subprocess.run(py + [os.path.join(B, "tools/first_mismatch.py"), jt, os.path.join(B, "rexp", job + ".predict")], capture_output=True, text=True).stdout.strip()
    print("OFFLINE %s %s t0 %s %s %s" % (job, kind, t0, re.sub(r" sigrok=.*?BOARD_REPLAY\)", "", jl), extra))
