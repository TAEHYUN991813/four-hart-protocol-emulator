#!/usr/bin/env python3
# 저장소의 swd_target_gen.pe 와 jtag_tap.pe(핀 번호 둘만 맞바꾼 사본), 그리고 실수 하나씩을 심은 사본을 peasm.py 로 어셈블해 images_dap.json 을 만드는 스크립트
"""usage: python3 make_images.py <repository> [<folder of the results, default: the folder of this file>]

Writes images_dap.json: key swd = firmware/swd_target_gen.pe, unchanged; key jtag = firmware/jtag_tap.pe with TMS on P3 and TDO on P1
(jtag_tap_wires.pe: two .equ lines, nothing else, because the chip cannot drive P3 on this board); key swd_s2 = swd_target_gen.pe with
SWCLK on P2 instead of P0 (swd_target_gen_s2.pe: one .equ line; on this board ui[7] is the level of S0, and ui[7:3] is the response delay
of that program, so a clock on S0 always adds 16 steps of it); the other keys are the same two
programs with one planted mistake each (bug_*.pe). images_dap.txt lists the SHA-256 of every source, the changed lines and, for the
exchanged pins, the assembled words that differ from the original.

One image: {"words": [...], "ctrl": run bits, "data": {address: [bytes]}}: data are the settings that the documents ask for before the
start, DPIDR (docs/swd.md) or IDCODE (docs/jtag_tap.md)."""
import difflib
import hashlib
import json
import os
import re
import sys

SHA = {"swd_target_gen": "bd43790302daebb8cde18e2b8077cd2be2d0d93e3fdb6f9f0018c39c90e883d8",
       "jtag_tap": "1aca16b91fc18301facae16554ef2054fe8fd672f979fac78d95ecf8cab72a7a"}
DPIDR = 0x0BB11477                         # the value that docs/swd.md gives as an example for this model (Arm SW-DP, DPv1, MIN)
IDCODE = 0x4BA00477                        # one of the values of test_tap_reset_and_idcode
READ = """        ldi r4, 4
rb:     ld r3, [r6]
        crc.lsb r3, 8
        ldi r1, 8
        call tx
        ld r1, [r7]
        st r1, [r6]
        addi r6, 1
        addi r7, 1
        djnz r4, rb
"""
PARITY = """        crcgl r3
        ldi r1, 1
        call tx                 ; parity
"""
# key: (program, old text, new text, what the mistake is); for tap_id the program stays and one bit of the setting changes
BUGS = {
    "swd_ack": ("swd", "rok:    ldi r3, 1 ", "rok:    ldi r3, 3 ", "reads of DPIDR and CTRL/STAT are answered with the acknowledge 011, which does not exist"),
    "swd_par": ("swd", READ + "        crcgl r3\n", READ + "        ldi r3, 0\n", "the parity bit of read data is always 0"),
    "swd_late": ("swd", READ + PARITY, READ.replace("rb:", "        waitp CLK, 0\n        waitp CLK, 1\nrb:"), "read data come one SWCLK late (their parity bit falls away, so SWDIO is let go in time)"),
    "swd_lost": ("swd", "        addi r7, MEM\nwap1:", "        ldi r7, SINK\nwap1:", "writes to DRW are acknowledged but do not reach the memory"),
    "tap_id": ("jtag", "", "", "one wrong bit in the IDCODE (bit 12)"),
    "tap_ir": ("jtag", "one bit per cell (bit 0 of r0..r3)\n        ldi r1, 0\n", "one bit per cell (bit 0 of r0..r3)\n        ldi r1, 1\n", "Capture-IR loads 0011 instead of 0001"),
}

repo = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble  # noqa: E402


def read(name):
    with open(os.path.join(repo, "firmware", name + ".pe"), "rb") as f:
        raw = f.read()
    h = hashlib.sha256(raw).hexdigest()
    if SHA[name] and h != SHA[name]:
        sys.exit("%s.pe is not the file that this script knows (%s)" % (name, h))
    lines.append("source %-16s sha256 %s" % (name + ".pe", h))
    return raw.decode("utf8")


def once(text, old, new, what):
    if text.count(old) != 1:
        sys.exit("%s: the text is there %d times" % (what, text.count(old)))
    return text.replace(old, new)


def exchanged(text):
    text = once(text, "\n.equ TAP_TMS, 1\n", "\n.equ TAP_TMS, 3\n", "TMS")
    return once(text, "\n.equ TAP_TDO, 3\n", "\n.equ TAP_TDO, 1\n", "TDO")


def clock_on_s2(text):
    return once(text, "\n.equ CLK, 0\n", "\n.equ CLK, 2\n", "CLK")


def le(v):
    return [v >> 8 * k & 255 for k in range(4)]


def add(key, text, data, note):
    words = assemble(text, None)[0]
    images[key] = {"words": words, "ctrl": 1, "data": data}
    lines.append("image  %-16s %3d words sha256 %s  %s" % (key, len(words), hashlib.sha256(json.dumps(images[key], sort_keys=True).encode()).hexdigest()[:16], note))
    return words


def save(name, text):
    with open(os.path.join(out, name), "w") as f:
        f.write(text)


def diff(a, b):
    return [l for l in difflib.unified_diff(a.split("\n"), b.split("\n"), lineterm="", n=0) if l[:1] in "+-" and l[:3] not in ("+++", "---")]


def compare(new, old, old_text, new_text, words):
    was = assemble(old_text, None)[0]
    lines.extend(["  %s against %s, changed lines:" % (new, old)] + ["    " + l for l in diff(old_text, new_text)])
    changed = [(k, a, b) for k, (a, b) in enumerate(zip(was, words)) if a != b]
    lines.append("  words %d and %d, different %d: %s" % (len(was), len(words), len(changed), " ".join("%d:%04x>%04x" % c for c in changed)))


images, lines = {}, []
swd, tap = read("swd_target_gen"), read("jtag_tap")
wires = exchanged(tap)
save("jtag_tap_wires.pe", wires)
set_swd, set_jtag = {"12": le(DPIDR)}, {"16": le(IDCODE)}
add("swd", swd, set_swd, "the program of the repository, DPIDR 0x%08X" % DPIDR)
w = add("jtag", wires, set_jtag, "TMS and TDO exchanged, IDCODE 0x%08X" % IDCODE)
compare("jtag_tap_wires.pe", "jtag_tap.pe", tap, wires, w)
s2 = clock_on_s2(swd)
save("swd_target_gen_s2.pe", s2)
w = add("swd_s2", s2, set_swd, "SWCLK on P2, DPIDR 0x%08X" % DPIDR)
compare("swd_target_gen_s2.pe", "swd_target_gen.pe", swd, s2, w)
for key, (prog, old, new, what) in BUGS.items():
    base = {"swd": swd, "jtag": wires}[prog]
    text = once(base, old, new, key) if old else base
    if old:
        save("bug_%s.pe" % key, text)
    add(key, text, set_swd if prog == "swd" else set_jtag if old else {"16": le(IDCODE ^ 1 << 12)}, what)
    lines += ["    " + l for l in diff(base, text)]
save("images_dap.json", json.dumps(images) + "\n")
save("images_dap.txt", "\n".join(lines) + "\n")
print("IMAGES_DONE %d keys: %s" % (len(images), " ".join(images)))
