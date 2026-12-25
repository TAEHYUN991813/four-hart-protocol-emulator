# 펌웨어의 한 곳을 바꾼 사본(심은 버그)을 만들어, 이름을 적어 둔 시험이 실패하는지 확인하는 대조 실행기
# SPDX-License-Identifier: Apache-2.0
"""Usage, in the session folder: python3 extra/amiga_kbd_controls.py [name ...]
One control at a time: a copy of the firmware file with one place changed goes to out/ctl/, the
named test runs on it (AMIGA_KBD_KEYBOARD_FW or AMIGA_KBD_COMPUTER_FW), and must fail with an
AssertionError that contains the given text. FROZEN controls were named in the preregistration;
EDGE controls came with the boundary tests."""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
K, C = "keyboard", "computer"
F, E = "test_amiga_kbd", "test_amiga_kbd_edge"
# name, file, text to replace (found once), new text, test module, test, text of the failure
FROZEN = [
    ("ctl_k_order", K, "pack:   shl r0  ", "pack:   nop     ", F, "keyboard_codes", ""),
    ("ctl_k_nof9", K, "        addi r7, 1 ", "        addi r7, 0 ", F, "keyboard_resync", ""),
    ("ctl_k_early", K, "        djnz r1, rise\n        jmp shake", "        jmp rise", F, "keyboard_handshake", ""),
    ("ctl_k_f9pwr", K, "        ldi r7, 0               ; no $F9", "        ldi r7, 1               ; no $F9", F,
     "keyboard_power_up", ""),
    ("ctl_c_short", C, ".equ T_HS, 2250", ".equ T_HS, 2100", F, "computer_codes", "under 85 us"),
    ("ctl_c_seven", C, "char:   ldi r0, 8", "char:   ldi r0, 7", F, "computer_codes", ""),
    ("ctl_c_level", C, "        xor r1, r3", "        nop", F, "computer_codes", "the host got"),
]
EDGE = [
    ("ctl_e_hold", K, "        jc wait ", "        nop     ", E, "edge_short_pulses", ""),
    ("ctl_e_rise", K, "        ldi r1, 8               ; still low", "        ldi r1, 12              ; still low", E,
     "edge_short_pulses", ""),
    ("ctl_e_tout", K, ".equ MS_L, 0xA4", ".equ MS_L, 0x68", E, "edge_last_moment", ""),
    ("ctl_e_f9", K, "        addi r7, 1 ", "        ldi r7, 1  ", E, "edge_lost_f9", ""),
    ("ctl_e_start", C, ".equ T_WAIT, 625", ".equ T_WAIT, 500", E, "edge_bit_cells", "after the keyboard's release"),
    ("ctl_e_nohold", C, "        txb r1 ", "        txb.nb r1 ", E, "edge_slow_host", ""),
]


def run(name, role, old, new, module, test, text):
    with open(f"{ROOT}/firmware/amiga_kbd_{role}.pe", encoding="utf8") as f:
        src = f.read()
    assert src.count(old) == 1, f"{name}: {old!r} found {src.count(old)} times"
    os.makedirs(f"{ROOT}/out/ctl", exist_ok=True)
    path = f"{ROOT}/out/ctl/{name}.pe"
    with open(path, "w", encoding="utf8") as f:
        f.write(src.replace(old, new))
    env = {**os.environ, f"AMIGA_KBD_{role.upper()}_FW": path}
    test = f"test_amiga_kbd_{test}"
    out = subprocess.run([f"{ROOT}/run", "sim", module, test], env=env, cwd=ROOT, capture_output=True, text=True).stdout
    log = re.search(r"^log (\S+)", out, re.M).group(1)
    with open(f"{ROOT}/{log}", encoding="utf8", errors="replace") as f:
        said = f.read()
    err = re.findall(r"AssertionError: (.*)", said)
    ok = "TESTS=1 PASS=0 FAIL=1" in said and bool(err) and text in err[0]
    print(f"{'CAUGHT' if ok else 'NOT CAUGHT'} {name} by {test} ({log}): {err[0][:170] if err else 'no assertion'}", flush=True)
    return ok


if __name__ == "__main__":
    todo = [c for c in FROZEN + EDGE if len(sys.argv) < 2 or c[0] in sys.argv[1:]]
    bad = [c[0] for c in todo if not run(*c)]
    print(f"CONTROLS {len(todo)} run, {len(todo) - len(bad)} caught", bad or "")
    sys.exit(bool(bad))
