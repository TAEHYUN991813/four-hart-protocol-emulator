# prereg_body.md 의 빈칸(시각, 한도, 자체 시험 결과, 파일의 sha256 표)을 채워 PREREG_known_answer.md 를 만드는 도구. 이미 도장이 있으면 거부함
import datetime, hashlib, os, sys
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
import ka_common as K
R = "<work>"
if os.path.exists(H + "/PREREG_known_answer.md.ots"): sys.exit("PREREG_known_answer.md is stamped")
F = [(H, f) for f in ("run_ka.sh", "ka_common.py", "ka_loop.py", "judge_ka.py", "g474_ka/main_ka.c", "g474_ka/ka_core.h", "g474_ka/startup.c", "g474_ka/g474.ld", "g474_ka/build.sh", "g474_ka/g474_ka.bin",
                      "g474_ka/test_core.c", "g474_ka/test_core.py", "gen_runner.py", "selftest/fake_g474.py", "selftest/run_selftest.sh", "sim/test_ka.py", "sim/run_ka_sim.sh", "sim/summary.py", "sim/out/summary_37.txt")]
F += [(R + "/07_WT/v4_pelper_20261222/fpga/zcu104_demo", "pel_auto/images_pel_auto2.json"), (R + "/GATE/v3v4_20261222", "board_k3b_v4_20261224/k3b_board.py"),
      (R + "/02_FPGA_BUILD", "zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit")]
s = open(H + "/prereg_body.md").read()
st = open(sys.argv[1]).read().splitlines(); assert sum(l.startswith("ok ") for l in st) == 12 and any(l.startswith("KA_SELFTEST PASS") for l in st), "self-test is not 12 of 12"
tab = "| 파일 | sha256 |\n|---|---|\n" + "\n".join("| `%s` | `%s` |" % (f, hashlib.sha256(open(os.path.join(d, f), "rb").read()).hexdigest()) for d, f in F)
for a, b in (("@@NOW@@", datetime.datetime.now().strftime("%F %T")), ("@@TOL@@", "%.1f" % K.TOL), ("@@TOLNS@@", "%d" % round(K.TOL * 20)), ("@@SELF@@", "숨긴 시험 6,000 번씩, 12/12 기대대로, `KA_SELFTEST PASS`"), ("@@FILES@@", tab)):
    assert a in s, a; s = s.replace(a, b)
assert "@@" not in s, s[s.index("@@"):][:60]
open(H + "/PREREG_known_answer.md", "w").write(s); print("written", len(s.splitlines()), "lines,", len(F), "files")
