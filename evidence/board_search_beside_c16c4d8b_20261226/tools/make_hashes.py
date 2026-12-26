# PREREG_search_beside_board.md 9 절의 sha256 표(이 폴더의 새 파일과 봉인 시험에서 그대로 쓰는 파일)를 다시 적는 도구
# usage: python3 make_hashes.py   (rewrites the table between the '## 9.' heading and the end of the file)
import hashlib
import os

HERE = os.path.dirname(os.path.abspath(__file__))
R = "<work>"
KA = R + "/GATE/v3v4_20261222/board_known_answer_20261225"
MINE = ["run_beside.sh", "beside_board.py", "beside_seq.py", "images_beside.json", "make_images.py",
        "judge_search_beside.py", "count2_beside.py", "prediction_beside_board.json", "prediction_summary.txt",
        "sim/test_beside_board.py", "sim/summarize.py", "sim/compare_gaps.py", "desk/pe_demo.py", "desk/run_desk.sh"]
SEALED = [(KA + "/ka_common.py", "ka_common.py (sealed)"), (KA + "/ka_loop.py", "ka_loop.py (sealed)"),
          (KA + "/judge_ka.py", "judge_ka.py (sealed)"), (KA + "/g474_ka/main_ka.c", "g474_ka/main_ka.c (sealed)"),
          (KA + "/g474_ka/ka_core.h", "g474_ka/ka_core.h (sealed)"), (KA + "/g474_ka/g474_ka.bin", "g474_ka/g474_ka.bin (sealed)"),
          (R + "/07_WT/v2_docs_wip_20261222/fpga/zcu104_demo/pel_auto/images_pel_auto2.json", "pel_auto/images_pel_auto2.json (sealed)"),
          (R + "/02_FPGA_BUILD/zcu104_demo_v4k3b_8c316b21_y03/zcu104_demo_e3_strip.bit", "zcu104_demo_e3_strip.bit (c16c4d8b)")]


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


rows = ["| 파일 | sha256 |", "|---|---|"]
rows += ["| `%s` | `%s` |" % (f, sha(os.path.join(HERE, f))) for f in MINE]
rows += ["| `%s` | `%s` |" % (n, sha(p)) for p, n in SEALED]
doc = os.path.join(HERE, "PREREG_search_beside_board.md")
t = open(doc, encoding="utf8").read()
head = t.split("\n## 9.")[0]
nine = "\n## 9. 파일\n\n도장은 이 문서에 찍고, 아래 파일은 sha256 으로 고정합니다. `run_beside.sh` 가 시작할 때마다 대조합니다(봉인 시험의 파일은 봉인 문서의 sha256 그대로).\n\n"
open(doc, "w", encoding="utf8").write(head + nine + "\n".join(rows) + "\n")
print("\n".join(rows))
