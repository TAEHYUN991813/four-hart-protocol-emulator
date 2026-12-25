# prereg_body.md 의 빈칸(시각, 열린 설정 목록과 그 sha256, test_core·자체 시험 결과, bin sha256, 파일의 sha256 표)을 채워 PREREG_known_answer_zone_DRAFT.md 를 만드는 도구. 이미 도장이 있으면 거부함
# 사용: python3 -B make_prereg.py
import datetime, hashlib, importlib.util, os, sys
H = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, H)
import ka_common as K
R = "<work>"
FIRST = R + "/GATE/v3v4_20261222/board_known_answer_20261225"
for n in ("PREREG_known_answer_zone.md.ots", "PREREG_known_answer_zone_DRAFT.md.ots"):
    if os.path.exists(os.path.join(H, n)): sys.exit(n + " exists: the registration is stamped")
# 문서에 적은 한도와 도구의 한도가 같아야 함
assert K.TOL == 2.5 and K.HI_TOL == (-2.5, 4.5) and K.SLOPE_TOL == 0.01 and K.SCK_SPEED == 3, "prereg_body.md 의 숫자와 ka_common 의 한도가 다름"
# 열린 설정 64 개는 첫 시험의 목록 그대로
sp = importlib.util.spec_from_file_location("first_common", FIRST + "/ka_common.py"); first = importlib.util.module_from_spec(sp); sp.loader.exec_module(first)
assert K.open_settings() == first.open_settings() and len(K.open_settings()) == 64, "열린 설정이 첫 시험과 다름"
assert sum(K.allowed(t, s) for t in range(K.T_MIN, K.T_MAX + 1) for s in range(0, 300)) == 1871
opentxt = " ".join("%d,%d" % x for x in K.open_settings())
F = [(H, f) for f in ("run_ka.sh", "ka_common.py", "ka_loop.py", "judge_ka.py", "recount.py", "make_prereg.py", "prereg_body.md",
                      "g474_ka/main_ka.c", "g474_ka/ka_core.h", "g474_ka/startup.c", "g474_ka/g474.ld", "g474_ka/build.sh", "g474_ka/g474_ka.bin",
                      "g474_ka/test_core.c", "g474_ka/test_core.py", "g474_ka/test_core_result_20261225.txt", "g474_ka/fw_diff.py", "g474_ka/fw_diff_20261225.txt",
                      "selftest/fake_g474.py", "selftest/run_selftest.sh", "selftest/result_20261225.txt",
                      "devcheck/dev_zone_check.py", "devcheck/dev_zone_bins.py", "devcheck/out_dev_zone_check.txt", "devcheck/out_dev_zone_bins.txt", "devcheck/out_dev_zone_slope.txt", "RESULT_SENTENCES_zone.md")]
F += [(R + "/07_WT/v4_pelper_20261222/fpga/zcu104_demo", "pel_auto/images_pel_auto2.json"), (R + "/GATE/v3v4_20261222", "board_k3b_v4_20261224/k3b_board.py"),
      (R + "/02_FPGA_BUILD", "zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit")]
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
st = open(H + "/selftest/result_20261225.txt").read().splitlines()
assert sum(l.startswith("ok ") for l in st) == 18 and any(l.startswith("KA_SELFTEST PASS") for l in st), "self-test is not 18 of 18"
tc = open(H + "/g474_ka/test_core_result_20261225.txt").read().splitlines()
assert tc.count("TEST_CORE PASS") == 1 and tc.count("TEST_CORE FAIL") == 1, "test_core result is not PASS with a FAIL control"
s = open(H + "/prereg_body.md").read()
tab = "| 파일 | sha256 |\n|---|---|\n" + "\n".join("| `%s` | `%s` |" % (f, sha(os.path.join(d, f))) for d, f in F)
for a, b in (("@@NOW@@", datetime.datetime.now().strftime("%F %T")), ("@@OPEN@@", opentxt), ("@@OPENSHA@@", hashlib.sha256(opentxt.encode()).hexdigest()),
             ("@@TESTCORE@@", "200,000 줄 모두 같았고(다른 줄 0), 해시·범위 위반 0, 자리의 1,871 가지가 모두 나왔으며, 가짜 봉투 비율은 0.0624 였습니다(`TEST_CORE PASS`)."),
             ("@@SELF@@", "18 / 18 기대대로, `KA_SELFTEST PASS`."), ("@@BINSHA@@", sha(H + "/g474_ka/g474_ka.bin")), ("@@FILES@@", tab)):
    assert a in s, a; s = s.replace(a, b)
assert "@@" not in s, s[s.index("@@"):][:60]
open(H + "/PREREG_known_answer_zone_DRAFT.md", "w").write(s); print("written", len(s.splitlines()), "lines,", len(F), "files")
