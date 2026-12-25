#!/usr/bin/env python3
# G5-a 보드 시험용 칩 이미지를 map1c(1 호기, 17af48b9, preset 5: 칩 P6 = J87-2 = S0 줄)에 맞춰 rxp 6 으로 어셈블해 images_g5a.json 으로 쓰는 스크립트(BOARD_STAGE_65fc1129 사본)
# usage: asm_g5a.py <17af48b9 worktree>
# Board (map1c): watched lane rxp = 6 (preset 5: chip P6 = J87-2 = S0 (pad 2), driven by
# the G474's PA7 soft UART / Manchester; J55-5 is dead on board 1).
#   sum8:     EDGE emode 1, ECNT scale 0 n 8: the sum of the 8 intervals after the first edge, in half
#             clocks (10 ns), two RX words low byte first -> 0xC0, 0xC1; then 0x70 = 1, halt.
#   classify: EDGE emode 2 glitch 2, ECNT n 12, MIDMIN 13, MIDWIN 21, ENDGAP 33 (half bit 83.3 ns =
#             8.33 half clocks, bit 16.67: 0.75, 1.25 and 2 bits), 5 bytes -> 0xC0..0xC4, 0x70 = 1, halt.
import json, os, sys
WT = sys.argv[1]
sys.path.insert(0, os.path.join(WT, "tools"))
from peasm import assemble  # noqa: E402


def page1(edge, ecnt=0, midmin=0, midwin=0, endgap=0, rxp=6, txp=4, rel_idle=0):
    # txp away from rxp: with PINS 0 the unit drives its idle level on lane 0 (txp 0) and the
    # watched lane sees no edge (prediction run 1, 11-25 night); P4 is a modelled pad on the board
    return f"""
        ldi r0, {rel_idle << 7 | txp << 4 | rxp}
        suw PINS, r0
        ldi r0, 0x80
        suw LEN, r0             ; page 1
        ldi r0, {ecnt}
        suw 25, r0
        ldi r0, {midmin}
        suw 26, r0
        ldi r0, {midwin}
        suw 27, r0
        ldi r0, {endgap}
        suw 28, r0
        ldi r0, {edge}
        suw 24, r0
        ldi r0, 0x84
        suw CTRL, r0            ; on, clocked, one lane
"""


def read_fw(words):
    return f"""
        ldi r4, 0xC0
        ldi r5, {words}
rd:     sur r1, RXD
        st r1, [r4]
        addi r4, 1
        djnz r5, rd
        ldi r0, 1
        st r0, 0x70
        halt
"""


# PINS 0x46: txp 4 (away from the watched lane); PINS 0xE6 (suffix _ri): txp = rxp = 6 with
# rel_idle (PINS bit 7: the data lanes released between frames), the half-duplex form on one pin
# (director and sub3, 11-25 night: the receive-only setting already in the RTL)
IMG = {"sum8": page1(edge=0x40, ecnt=8) + read_fw(2),
       "classify": page1(edge=0x80 | 2, ecnt=12, midmin=13, midwin=21, endgap=33) + read_fw(5),
       "sum8_ri": page1(edge=0x40, ecnt=8, txp=6, rel_idle=1) + read_fw(2),
       "classify_ri": page1(edge=0x80 | 2, ecnt=12, midmin=13, midwin=21, endgap=33, txp=6, rel_idle=1) + read_fw(5)}
out = {}
for k, src in IMG.items():
    w, lab = assemble(src)
    out[k] = {"words": w, "hart1": 0, "src": src}
    print(k, len(w), "words")
json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "images_g5a.json"), "w"), indent=1)
