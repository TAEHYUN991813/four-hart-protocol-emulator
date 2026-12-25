# 발사기 없는 탐색 펌웨어(.pe)를 한 틀에서 만드는 스크립트: 두 하트 판과 한 하트 판, 짝수와 홀수 지연의 송신 고리를 같은 글에서 뽑음
# usage: make_edge_fw.py <2|1 harts> <out.pe>
import sys
HARTS = int(sys.argv[1])
# The launch of one bit, written at the slot the tick generator gives. D = clocks from the first clock that
# shows the reference fall to the pad change. Two harts: the pad is the AND of both, so a fall of MISO comes
# from the hart that saw the edge first (clock v) and a rise from the one that saw it one clock later.
if HARTS == 2:
    EVEN = (["low.h MISO"], ["high MISO"])
    ODD = (["nop", "low MISO"], ["high.h MISO"])
else:
    EVEN = (["low MISO"], ["high MISO"])
    ODD = (["low.h MISO"], ["high.h MISO"])

def sub(txt, z, lv):
    out = []
    for l in txt.strip("\n").split("\n"):
        l = l.replace("@", z)
        if "LOW0" in l or "HIGH1" in l:
            out += ["        " + s for s in (lv[0] if "LOW0" in l else lv[1])]
        else:
            out.append(l)
    return "\n".join(out) + "\n"

PA = """
; ---- @: reference = the fall one period before, launch before about 3/4 of the period
@:      ldi r1, 6
        par r0, r3              ; C = bit 6 (r3 = 0x40)
        jc  @5
        waitp SCK, 0            ; fall 8j: bit 7 by reaction, and the reference of bit 6
        shout r0, MISO
        tfn r4, r6
        twait.f
        LOW0
        jmp @6
@5:     waitp SCK, 0
        shout r0, MISO
        tfn r4, r6
        twait.f
        HIGH1
@6:     shl r0
@1:     waitp2 SCK, 1, CS, 1
        jc  outx
        shl r0                  ; C = the next bit
        jc  @3
        waitp SCK, 0            ; falls 8j+1 .. 8j+6: references of bits 5 .. 0
        tfn r4, r5
        twait.f
        LOW0
        djnz r1, @1
        jmp @4
@3:     waitp SCK, 0
        tfn r4, r5
        twait.f
        HIGH1
        djnz r1, @1
@4:     waitp2 SCK, 1, CS, 1
        jc  outx
        waitp SCK, 0            ; fall 8j+7: nothing to launch from it
        ld  r0, [r2]
        addi r2, 1
        waitp2 SCK, 1, CS, 1
        jc  outx
        jmp @
"""
PB = """
; ---- @: reference = the fall one period before, launch late in the period (SCK is high again)
@:      waitp SCK, 0            ; fall 8j
        shout r0, MISO
        tfn r4, r6
        ldi r1, 6
        shl r0                  ; C = bit 6
        jc  @5
        twait.f
        LOW0
        jmp @1
@5:     twait.f
        HIGH1
@1:     waitp SCK, 0            ; falls 8j+1 .. 8j+6
        tfn r4, r5
        shl r0
        jc  @3
        djnz r1, @2
        twait.f
        LOW0
        jmp @4
@2:     twait.f
        LOW0
        jmp @1
@3:     djnz r1, @7
        twait.f
        HIGH1
        jmp @4
@7:     twait.f
        HIGH1
        jmp @1
@4:     waitp SCK, 0            ; fall 8j+7
        ld  r0, [r2]
        addi r2, 1
        waitp2 SCK, 1, CS, 1
        jc  outx
        jmp @
"""
OA = """
; ---- @: reference = the fall of the bit itself, launch before about 3/4 of the period
@:      waitp SCK, 0            ; fall 8j: bit 7 by reaction
        shout r0, MISO
        ldi r1, 7
        ld  r7, [r2]
        addi r2, 1
@1:     waitp2 SCK, 1, CS, 1
        jc  outx
        shl r0
        jc  @3
        waitp SCK, 0            ; falls 8j+1 .. 8j+7
        tfn r4, r5
        twait.f
        LOW0
        djnz r1, @1
        jmp @4
@3:     waitp SCK, 0
        tfn r4, r5
        twait.f
        HIGH1
        djnz r1, @1
@4:     waitp2 SCK, 1, CS, 1
        jc  outx
        mov r0, r7
        jmp @
"""
OB = """
; ---- @: reference = the fall of the bit itself, launch late in the period
@:      waitp SCK, 0            ; fall 8j
        shout r0, MISO
        ldi r1, 7
        ld  r7, [r2]
        addi r2, 1
        waitp2 SCK, 1, CS, 1
        jc  outx
@1:     waitp SCK, 0            ; falls 8j+1 .. 8j+7
        tfn r4, r5
        shl r0
        jc  @3
        djnz r1, @2
        mov r0, r7
        twait.f
        LOW0
        jmp @
@2:     twait.f
        LOW0
        jmp @1
@3:     djnz r1, @4
        mov r0, r7
        twait.f
        HIGH1
        jmp @
@4:     twait.f
        HIGH1
        jmp @1
"""
HEAD = open(sys.argv[0].replace("make_edge_fw.py", "edge_main.txt"), encoding="utf8").read()
HEAD = HEAD.replace("@HARTS@", "두 하트에서 같은 프로그램을 돌려" if HARTS == 2 else "한 하트만으로")
z = "".join(sub(t, n + s, lv) for n, t in (("pa", PA), ("pb", PB), ("oa", OA), ("ob", OB)) for s, lv in (("e", EVEN), ("o", ODD)))
# D = 6 .. 9: the same loop with one or two instructions in the place of the tick generator
for d in range(6, 10):
    m, nop = (d - 4) // 2, "        nop\n"
    t = PA.replace("        tfn r4, r6\n        twait.f\n", nop * (m - 1)).replace("        tfn r4, r5\n        twait.f\n", nop * m)
    t = t.replace("launch before about 3/4 of the period", "D = %d counted in instructions" % d)
    z += sub(t, "pd%d" % d, ODD if d % 2 else EVEN)
open(sys.argv[2], "w", encoding="utf8").write(HEAD + z)
