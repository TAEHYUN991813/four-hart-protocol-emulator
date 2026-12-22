# 조건 분기와 jmp/call 의 같은 segment 인코딩(조건 필드, 9 비트 target)을 두 segment 모두에서 확인하는 검사
"""Usage: python3 test/check_peasm_branch.py
A near branch (target in the segment of the branch, SEG = 512 words) is 0x5000 | cond << 9 |
target mod 512. Before the fix, a near branch at word 512 and up put bit 9 of the target into
the condition field (jnc became call, jnz became jc). Every BR mnemonic is assembled at a
word below 512 and at one above, to a target in its own segment, and the condition field and
the 9-bit target are read back. Prints PEASM_BRANCH PASS or FAIL; exit status 1 on FAIL."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
from peasm import BR, SEG, assemble  # noqa: E402

bad = 0
for base in (8, SEG + 8):
    names = list(BR)
    src = "        halt\n" + f".org {base}\n" + "".join(f"        {m} t\n" for m in names)
    src += f".org {base + 40}\nt:      halt\n"
    words = assemble(src)[0]
    for i, m in enumerate(names):
        w = words[base + i]
        cond, tgt = (w >> 9) & 7, w & 0x1FF
        ok = (w >> 12) == 5 and cond == BR[m] and tgt == (base + 40) % SEG
        if not ok:
            bad += 1
            print(f"FAIL {m} at word {base + i}: {w:#06x}, condition {cond} (want {BR[m]}), "
                  f"target {tgt} (want {(base + 40) % SEG})")
print("PEASM_BRANCH PASS" if bad == 0 else f"PEASM_BRANCH FAIL ({bad})")
sys.exit(1 if bad else 0)
