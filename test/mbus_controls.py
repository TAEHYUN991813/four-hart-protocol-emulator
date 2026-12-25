# mbus.pe 에 버그를 하나씩 심은 사본을 만드는 스크립트: 사본마다 실패해야 하는 시험 이름을 함께 적음
"""python3 extra/mbus_controls.py <folder> writes one copy of firmware/mbus.pe per planted bug into
the folder (absolute path) and prints "<module> <test> MBUS_FW=<copy>" for each: the test that was
expected to fail with the copy. The first seven are those of notes/prereg_r4_mbus.md."""
import os
import sys

FW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "firmware", "mbus.pe")
BUGS = {
    # name: (old text, new text, test that must fail)
    "parity": ("        jz char2\n        jnc sync\n        jmp char3\nchar2:  jc sync\n", "", "test_mbus_faults"),
    "stopbit": ("        jz sync                 ; no stop bit\n", "", "test_mbus_faults"),
    "early": ("mine:   ldi r7, 12", "mine:   ldi r7, 9", "test_mbus_snd_nke"),
    "addr255": ("cmpi r6, 0xFE ", "cmpi r6, 0xFF ", "test_mbus_addresses"),
    "nofollow": ("        cmpi r0, 0x68\n        jz long\n        jmp sync ", "        jmp idle ",
                 "test_mbus_foreign_telegram"),
    "nopause": ("        djnz r7, next1\n        jmp idle\n", "        jmp next1\n",
                "test_mbus_repeat_after_time_limit"),
    "lfield": ("        addi r0, 3\n", "        addi r0, 2\n", "test_mbus_rsp_fixed"),
    # with the boundary tests; nofollow2 and stopbit2 are the same bugs as nofollow and stopbit,
    # which the frozen tests above do not catch (notes/failures_r4_mbus.md)
    "stopbit2": ("        jz sync                 ; no stop bit\n", "", "test_mbus_edge_every_fault"),
    "nofollow2": ("        cmpi r0, 0x68\n        jz long\n        jmp sync ", "        jmp idle ",
                  "test_mbus_edge_long_faults"),
    "resync": ("        ldi r7, 10\n", "        ldi r7, 1\n", "test_mbus_edge_long_faults"),
}

if __name__ == "__main__":
    with open(FW, encoding="utf8") as f:
        text = f.read()
    for name, (old, new, test) in BUGS.items():
        assert text.count(old) == 1, name
        path = os.path.join(sys.argv[1], f"mbus_bug_{name}.pe")
        with open(path, "w", encoding="utf8") as f:
            f.write(text.replace(old, new))
        print("test_mbus_edge" if "_edge_" in test else "test_mbus", test, f"MBUS_FW={path}")
