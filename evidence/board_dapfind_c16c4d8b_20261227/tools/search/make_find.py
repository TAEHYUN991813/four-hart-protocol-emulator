#!/usr/bin/env python3
# swd_target_gen.pe 에서, 손대지 않은 호스트가 응답을 읽는 때를 스스로 찾는 SWD 대상 프로그램(swd_target_find.pe)을 만드는 스크립트
"""usage: python3 -B make_find.py <repository> [<folder of the results, default: the folder of this file>]
Writes swd_target_find.pe, bug_no_search.pe and bug_polarity.pe (the controls), silent.pe and images_find.json."""
import json
import os
import sys

repo = sys.argv[1]
out = sys.argv[2] if len(sys.argv) > 2 else os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble  # noqa: E402

text = open(os.path.join(repo, "firmware/swd_target_gen.pe"), encoding="utf8").read()


def once(old, new):
    global text
    assert text.count(old) == 1, (old[:60], text.count(old))
    text = text.replace(old, new)


head = text.index("; The target samples SWDIO")               # the first lines say what this file is
text = """; swd_target_gen.pe 에 찾기를 더한 SWD 대상: 손대지 않은 디버거가 접속하는 것만 보고, 그 디버거가 응답을 읽는 때를 찾아 응답 시각을 스스로 정함
; Made by search/make_find.py from firmware/swd_target_gen.pe. Pins: P2=SWCLK (input), P1=SWDIO (bidirectional, pull-up). Run with one hart.
""" + text[head:]
once("; The target samples SWDIO and changes it only after SWCLK rising edges (IHI 0031G B4.3.1).\n", """; The target samples SWDIO and changes it only after SWCLK rising edges (IHI 0031G B4.3.1), except for
; the one fall that the search moves.
""")
once("""; Drive timing is the one of swd_target.pe: N = GPI (ui_in[7:3]) is read at every start bit
; and each ACK / RDATA bit goes out N ticks later than with N = 0.
""", """; Each ACK / RDATA bit goes out S_N ticks after the program has seen the rising edge; the search below
; sets S_N, and ui_in is not used.
""")
once("\n.equ CLK, 0\n", "\n.equ CLK, 2\n")
once(".equ T_STG, 0x50 ", """; The search. The acknowledge OK of a DPIDR read is 1, 0, 0: SWDIO changes once, and the host reads it
; right only if this fall lies between its reading of ACK[0] and its reading of ACK[1]. S_EDGE = 1 puts
; the fall into the clock cycle before ACK[0] is read, S_EDGE = 2 into the next one, S_POS half ticks
; (20 ns) after the falling edge of SWCLK. After a refused DPIDR a host starts again with a line reset;
; after a right one it goes on with a write to ABORT. Each refusal moves the fall by one half tick
; towards the right side, so the first right answer marks the end of the window: S_EARLY, then S_LATE.
.equ S_POS, 0x40                ; frame buffer: the host may write and read these while the program runs
.equ S_EDGE, 0x41               ; 0: ordinary replies
.equ S_FIND, 0x42               ; 1: search (S_POS 0 = not started); 0: the host moves the fall
.equ S_PEND, 0x43               ; 1: a DPIDR was answered, no verdict yet
.equ S_EARLY, 0x44
.equ S_LATE, 0x45
.equ S_N, 0x46                  ; all other replies: ticks after the rising edge of SWCLK
.equ S_TRY, 0x47                ; refused answers
.equ T_STG, 0x50 """)
once("        gpi r5                  ; r5 = N + 1\n        addi r5, 1\n", "        ld r5, S_N\n")
once("""lk:     waitp CLK, 0
        waitp CLK, 1
        shin r2, IO
        jz lk0
        djnz r4, lk
""", """lk:     waitp CLK, 0
        tset 255                ; measures the low phase of SWCLK
        waitp CLK, 1
        tgetl r0
        shin r2, IO
        jz lk0
        djnz r4, lk
        ld r1, S_FIND
        cmpi r1, 1
        jnz lr
        ld r1, S_POS
        cmpi r1, 0
        jnz lr
        ldi r1, 255             ; the search starts 20 half ticks before the end of the low phase
        sub r1, r0
        shl r1
        addi r1, 236
        st r1, S_POS
""")
once("""        ldi r1, 3
        call tx                 ; ACK
""", """        cmpi r6, T_IDR
        jnz ack
        ld r4, S_EDGE
        cmpi r4, 0
        jz ack
        ld r1, S_POS
        addi r1, 2
        shr r1                  ; whole ticks; C = 1: half a tick more
ak1:    waitp CLK, 0
        waitp CLK, 1
        high IO                 ; ACK[0], from the turnaround's rising edge on
        djnz r4, ak1
        waitp CLK, 0
ak2:    djnz r1, ak2
        jc ak5
        low IO                  ; ACK[1] and ACK[2]
ak3:    waitp CLK, 1            ; true at once if this edge came just before the change
        ld r4, S_EDGE
        cmpi r4, 1
        jnz ak4
        waitp CLK, 0
        waitp CLK, 1
ak4:    ld r1, S_FIND
        st r1, S_PEND
        jmp rd
ak5:    low.h IO                ; the same, 20 ns later
        jmp ak3
ack:    ldi r1, 3
        call tx                 ; ACK
""")
once("        ldi r4, 4\nrb: ", "rd:     ldi r4, 4\nrb: ")
# the verdicts
once("""        jz idle
        st r1, T_CS             ; WDATAERR = 0 (the only flag in CTRL/STAT[7:0])
        jmp idle
""", """        jz took
        st r1, T_CS             ; WDATAERR = 0 (the only flag in CTRL/STAT[7:0])
took:   ld r1, S_PEND           ; a write to ABORT after a DPIDR: the host took the answer
        cmpi r1, 0
        jz idle
        call taken
        jmp idle
""")
once("""        st r1, T_PERR
        jmp lk0
""", """        st r1, T_PERR
        ld r1, S_PEND           ; a line reset after a DPIDR: the host refused the answer
        cmpi r1, 0
        jz lk0
        call refused
        jmp lk0
""")
once("""; r1 header bits into r0""", """; The host took the answer: this place is the end of the window.
taken:  ldi r1, 0
        st r1, S_PEND
        ld r1, S_POS
        ld r2, S_EDGE
        cmpi r2, 1
        jnz tk2
        st r1, S_EARLY          ; the early end; the late end is searched from 8 half ticks behind it
        addi r1, 8
        st r1, S_POS
        ldi r1, 2
        st r1, S_EDGE
        ret
tk2:    st r1, S_LATE
        ld r2, S_EARLY          ; from now on every bit changes half a period away from the host's
        add r1, r2              ; readings: (early + late) / 2 half ticks after the rising edge, and
        shr r1                  ; the two loops differ by one tick
        shr r1
        addi r1, 1
        st r1, S_N
        ldi r2, 0
        st r2, S_EDGE           ; done
        ret

; The host refused the answer: one half tick later for the early end, one earlier for the late end.
refused:
        ldi r1, 0
        st r1, S_PEND
        ld r1, S_TRY
        addi r1, 1
        st r1, S_TRY
        ld r1, S_POS
        ld r2, S_EDGE
        cmpi r2, 1
        jnz rf2
        addi r1, 2
rf2:    addi r1, 255
        st r1, S_POS
        ret

; r1 header bits into r0""")
le = lambda v: [v >> 8 * k & 255 for k in range(4)]
images = {}


def add(key, name, t):
    open(os.path.join(out, name), "w", encoding="utf8").write(t)
    images[key] = {"words": assemble(t, None)[0], "ctrl": 1, "data": {"12": le(0x0BB11477)}, "frame": {"16": [0, 0, 0, 0, 0, 0, 1, 0]}}


add("find", "swd_target_find.pe", text)
# the controls. One does not look at what the host does with its answer, the other takes it the wrong way round
right = text
once("        call refused\n", "        call taken              ; MISTAKE: every answer counts as taken\n")
add("no_search", "bug_no_search.pe", text)
once("        call taken\n", "        call refused            ; MISTAKE: and a taken answer counts as refused\n")
add("polarity", "bug_polarity.pe", text)
add("silent", "silent.pe", """; 아무 핀도 몰지 않고 바로 멈추는 프로그램: 마이크로컨트롤러가 혼자 재는 동안 칩은 선에 손대지 않음
; The chip takes no part: no pin is driven.
        halt
""")
json.dump(images, open(os.path.join(out, "images_find.json"), "w"))
print("FIND_IMAGES", {k: len(v["words"]) for k, v in images.items()})
