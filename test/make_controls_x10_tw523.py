# x10_tw523.pe 의 한 곳만 바꾼 심은 버그 사본(firmware/x10_tw523_bug_*.pe)을 만드는 스크립트
# SPDX-License-Identifier: Apache-2.0
"""Run in the working folder: python3 -I extra/make_controls_x10_tw523.py. Each control replaces one
place of the firmware; the name of the test that has to fail stands next to it."""
CONTROLS = {
    # copy: (old, new, test that has to fail)
    "gap": (".equ SILENT, 7 ", ".equ SILENT, 6 ", "test_x10_tw523 test_x10_tx_pair_dim"),
    "sample": (".equ U_SAMPLE, 55 ", ".equ U_SAMPLE, 95 ", "test_x10_tw523 test_x10_rx_latest"),
    "early": (".equ U_SAMPLE, 55 ", ".equ U_SAMPLE, 15 ", "test_x10_tw523 test_x10_rx_earliest"),
    "echo": ("        ldi r0, 0x0F\n", "        cmpi r1, 0\n        jnz rxend\n        ldi r0, 0x0F\n",
             "test_x10_tw523 test_x10_echo_differs"),
    "block": ("        txb.nb r2\n        jz wait\n", "        txb r2\n",
              "test_x10_tw523_edge test_x10_edge_silent_host"),
}
if __name__ == "__main__":
    with open("firmware/x10_tw523.pe", encoding="utf8") as f:
        good = f.read()
    for name, (old, new, test) in CONTROLS.items():
        assert good.count(old) == 1, (name, good.count(old))
        with open(f"firmware/x10_tw523_bug_{name}.pe", "w", encoding="utf8") as f:
            f.write(good.replace(old, new))
        print(f"X10_FW=../firmware/x10_tw523_bug_{name}.pe ./run sim {test}")
