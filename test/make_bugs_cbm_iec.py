# cbm_iec.pe 의 한 곳을 바꾼 심은 버그 사본(cbm_iec_bug_*.pe)을 만드는 스크립트
# SPDX-License-Identifier: Apache-2.0
"""python3 make_bugs_cbm_iec.py <firmware folder>. The test named with each copy must fail with it:
CBM_IEC_FW=../firmware/<copy> make ... COCOTB_TEST_MODULES=<module> COCOTB_TESTCASE=<test>"""
import os
import sys

BUGS = {
    # name: (test that must fail, [(old, new)])
    "tv": ("test_cbm_iec.test_cbm_iec_talk", [("T_V, 204", "T_V, 156")]),             # TV 50 us
    "tye": ("test_cbm_iec.test_cbm_iec_listen_range", [("T_YE, 782", "T_YE, 594")]),  # TYE 190 us
    # the line DATA is not waited for before the count and the bits
    "rfd": ("test_cbm_iec.test_cbm_iec_listen_to_device", [("        jnc r_all\n", "")]),
    # the report, and the wait for the host with it, before data accepted
    "hold": ("test_cbm_iec.test_cbm_iec_listen_holdoff",
             [("        low DATA                ; data accepted\n",
               "        mov r0, r6\n        shr r0\n        jnc bug\n        ldi r3, 2\n        mov r1, r4\n        call flush\n"
               "        mov r4, r1\nbug:    low DATA\n"),
              ("        ldi r3, 2               ; report {r4, r2}\n", "")]),
    # a byte that ATN cut is forgotten
    "drop": ("test_cbm_iec_edge.test_cbm_iec_edge_talk_cut",
             [("        st r0, MINE\n        ldi r6, 2\n", "        st r0, MINE\n        st r0, HAVE\n        ldi r6, 2\n")]),
    # the first rise of CLK after ATN counts as ready to send at once
    "gap": ("test_cbm_iec_edge.test_cbm_iec_edge_talker_cut_by_atn", [("        jnz a_low\n", "")]),
}

if __name__ == "__main__":
    folder = sys.argv[1]
    with open(os.path.join(folder, "cbm_iec.pe"), encoding="utf8") as f:
        good = f.read()
    for name, (test, edits) in BUGS.items():
        text = good
        for old, new in edits:
            assert text.count(old) == 1, (name, old)
            text = text.replace(old, new)
        head = f"; 심은 버그 사본 '{name}': {test} 가 이 사본에서 실패해야 함 (make_bugs_cbm_iec.py)\n"
        with open(os.path.join(folder, f"cbm_iec_bug_{name}.pe"), "w", encoding="utf8") as f:
            f.write(head + text)
        print(name, test)
