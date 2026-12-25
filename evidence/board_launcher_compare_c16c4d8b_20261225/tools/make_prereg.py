# prereg_body.md 에 등록 시각, 시뮬레이션 예측(prediction.md), 파일의 sha256 표를 넣어 PREREG_launcher_compare.md 를 만드는 도구
# usage: make_prereg.py      (writes the file only when it carries no stamp yet)
import hashlib, os, subprocess, sys
H = os.path.dirname(os.path.abspath(__file__)); G = os.path.dirname(H); R = "<work>"
F = [(n, os.path.join(H, n)) for n in ("run_cmp.sh", "make_runner.py", "ka_loop.py", "ka_common.py", "judge_cmp.py", "make_prereg.py", "prereg_body.md", "prediction.md", "images_edge_auto2.json",
     "g474_ka/g474_ka.bin", "g474_ka/main_ka.c", "g474_ka/ka_core.h", "selftest/fake_host.py", "selftest/run_selftest.sh", "selftest/result_20261225.txt")]
N = os.path.join(G, "board_nolauncher_20261225")
F += [("../board_nolauncher_20261225/" + n, os.path.join(N, n)) for n in ("fw/spi_device_edge_auto2.pe", "fw/asm_edge_auto2.py", "fw/check_no_launcher.py", "sim/table_pred.py")]
F += [("pel_auto/images_pel_auto2.json", R + "/07_WT/v2_docs_wip_20261222/fpga/zcu104_demo/pel_auto/images_pel_auto2.json"),
      ("board_k3b_v4_20261224/k3b_board.py", G + "/board_k3b_v4_20261224/k3b_board.py"),
      ("zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit", R + "/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit")]
out = os.path.join(H, "PREREG_launcher_compare.md")
if os.path.exists(out + ".ots"): sys.exit("already stamped")
missing = [n for n, p in F if not os.path.exists(p)]
if missing: sys.exit("missing: " + ", ".join(missing))
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
date = subprocess.run(["date", "+%F %T"], capture_output=True, text=True).stdout.strip()
s = open(os.path.join(H, "prereg_body.md"), encoding="utf8").read()
for a, b in (("{{DATE}}", date), ("{{PREDICTION}}", open(os.path.join(H, "prediction.md"), encoding="utf8").read().strip()),
             ("{{FILES}}", "| 파일 | sha256 |\n|---|---|\n" + "\n".join("| `%s` | `%s` |" % (n, sha(p)) for n, p in F))):
    if s.count(a) != 1: sys.exit("placeholder " + a)
    s = s.replace(a, b)
open(out, "w", encoding="utf8").write(s)
print("wrote", out, len(F), "files", date)
