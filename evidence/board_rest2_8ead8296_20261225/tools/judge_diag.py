#!/usr/bin/env python3
# 2 차 진단 단계 한 실행을 판정하는 도구: 공유 핀 네 행의 가린 판정과 그 대조군 둘, 1 차에서 어긋난 입력 대조군 셋의 두 번 재생 (sub2, 12-25)
"""usage: judge_diag.py <diag run dir> <board2 folder>
masked rows: judge_masked.py on the stored capture with the registered expectation and mask (must PASS), with <job>_negbit.json
  (one bit of a chip-only stretch moved 3 clocks, must FAIL) and with <job>.mask_oe2.json (uio_oe 2 clocks later, must FAIL).
input controls: the OWN_IN lines of <c>__in_a and <c>__in_b, each after a different row; printed as they are (no verdict).
Prints DIAG_MASKED_ROW lines, DIAG_INPUT lines and one DIAG_END line: MASKED PASS n of 4, controls failing as required m of 8."""
import os, re, subprocess, sys

D, B = sys.argv[1:3]
J = os.path.join(B, "tools", "judge_masked.py")
ok = ctl = 0
for j in ("093_rffe", "129_usb_dev", "131_usb_ls", "132_usb_ls_h"):
    t0f = os.path.join(D, "03_logs", j + ".t0.txt"); csv = os.path.join(D, "04_capture_data", j + ".csv")
    if not (os.path.exists(t0f) and os.path.exists(csv)):
        print("DIAG_MASKED_ROW %s MISSING capture or t0" % j); continue
    t0 = open(t0f).read().split()[1]
    def run(ej, mj, tag):
        o = subprocess.run([sys.executable, "-B", J, j, csv, ej, mj, "--t0-ts", t0, "--run", j + tag], capture_output=True, text=True).stdout
        return next((l for l in o.splitlines() if l.startswith("ALLPROTO")), "ALLPROTO %s NOJUDGE run=%s%s" % (j, j, tag))
    m = os.path.join(B, "masked", j + ".mask.json")
    main = run(os.path.join(B, "rexp", j + ".json"), m, "")
    nb = run(os.path.join(B, "masked", j + "_negbit.json"), m, "_negbit")
    no = run(os.path.join(B, "rexp", j + ".json"), os.path.join(B, "masked", j + ".mask_oe2.json"), "_oe2")
    p = "BOARD_MASKED_JUDGE:PASS" in main; f1 = "BOARD_MASKED_JUDGE:FAIL" in nb; f2 = "BOARD_MASKED_JUDGE:FAIL" in no
    ok += p; ctl += f1 + f2
    for l in (main, nb, no): print("DIAG_MASKED_ROW " + l)
for l in open(os.path.join(D, "RESULT_lines.txt")):
    if re.match(r"OWN_IN \S+__in_[ab] ", l): print("DIAG_INPUT " + l.strip())
print("DIAG_END MASKED PASS %d of 4, controls failing as required %d of 8" % (ok, ctl))
