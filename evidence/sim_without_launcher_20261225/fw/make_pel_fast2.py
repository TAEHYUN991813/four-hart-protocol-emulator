# 짧은 비트 시험의 발사기 쪽 펌웨어 spi_device_pel_fast2.pe 를 만드는 스크립트: 뼈대(명령 해석, 표의 정리)는 edge_main.txt 에서 잘라 쓰고, 읽기 고리만 발사기로 풀어 씀
# usage: make_pel_fast2.py <out.pe>
import sys
s = open(sys.argv[0].replace("make_pel_fast2.py", "edge_main.txt"), encoding="utf8").read()
cut = lambda a, b: s[s.index(a):s.index(b)]
EQU = cut(".equ SCK, 2", "        rel MISO")
CMP = cut("; Compare (sweep only)", "; The next read. First its offset")
FIND = cut("; After round 31", ".org 512")
OFFS = cut("pknow:  ld  r0, PHASE", "pzone:  ldi r4, 0")
HEAD = """; 예측 발사기로 응답을 놓되 짧은 비트용으로 고리를 풀어 쓴 SPI device 탐색 펌웨어 (하트 하나)
; The search of spi_device_pel_auto2.pe (same pins, commands, 48 rounds, offsets, result bytes). Bit 7 of a byte goes out by
; reaction to its fall, the others by the launcher, off clocks after their own fall:
;   off >= 4 (L1)  armed as soon as the launch before is out (plaunchr waits for it)
;   off <  4 (L3)  armed right after the fall before with off itself, as long as T + off >= 11
;   off < -3 (L2)  below that: armed one fall earlier with T + off, T rounded to whole clocks
"""
FRAME = """
        PELSEL
        rel MISO
        call clear
idle:   rel MISO
        waitp CS, 1
        call prep
        ldi r1, 0               ; r1 = full timer periods with CS high (to 3)
il:     tset 4095
        waitp.to CS, 0
        jnz fell
        cmpi r1, 3
        jz il
        addi r1, 1
        cmpi r1, 3
        jnz il
        call clear              ; a long pause: a new run
        call prep
        ldi r1, 3
        jmp il
fell:   low MISO
        ldi r1, 5
        waitp2 SCK, 1, CS, 1    ; command bit 7
        jc  idle
        shin r4, MOSI
        jz  wcmd
        waitp SCK, 0
        waitp2 SCK, 1, CS, 1    ; command bit 6
        jc  idle
rc:     waitp SCK, 0
        waitp2 SCK, 1, CS, 1    ; command bits 5 .. 1
        jc  idle
        djnz r1, rc             ; r1 = 0 at the end
        PAR
        waitp SCK, 0            ; fall 7: one more rise (command bit 0) before the first data bit
        jtab r7
TABLE
; Write. Sample MOSI after each SCK rise; the four data bytes go to r4..r7.
wcmd:   addi r1, 2
wc:     waitp SCK, 0
        waitp2 SCK, 1, CS, 1
        jc  idle
        djnz r1, wc
""" + "".join("""        ldi r1, 8
wb%d:    waitp SCK, 0
        waitp2 SCK, 1, CS, 1
        jc  idle
        shin r%d, MOSI
        djnz r1, wb%d
""" % (r, r, r) for r in (4, 5, 6, 7)) + CMP
I = lambda *a: "".join("        %s\n" % x for x in a)
arm = lambda n, k, r: I("shl r0", "jc  %sa%d" % (n, k), "plaunchr MISO, 0, %s" % r, "jmp %sn%d" % (n, k)) + "%sa%d:\n" % (n, k) + I("plaunchr MISO, 1, %s" % r) + "%sn%d:\n" % (n, k)
table = "        jmp L1e\n        jmp L2e\n        jmp L3e\n        jmp none\n"
PREP = """; The next read: r0 = first byte, r2 = address of the second, r5 = off, r6 = T + off (rounded), r7 = loop
prep:
""" + OFFS + """pzone:  pelper r6, int
        pelper r0, frac
        shl r0                  ; C = fraction of one half or more
        adc r6, r2
        mov r5, r2
        mov r2, r3
        mov r0, r5
        addi r0, 0x80
        cmpi r0, 125            ; C = 1 when off < -3
        jc  pl2
        ldi r7, 2
        cmpi r0, 132            ; C = 1 when off < 4
        jc  pz
        ldi r7, 0
        jmp pz
pl2:    ldi r7, 3
        mov r1, r6
        addi r1, 0x80
        cmpi r1, 135            ; C = 1 when T + off < 7: bit 6 would meet bit 7
        jc  pz
        ldi r7, 1
        cmpi r1, 139            ; C = 0 when T + off >= 11: armed after the fall before with off itself, without the rounding of T
        jc  pz
        ldi r7, 2
pz:     ldi r3, 0x40
        ld  r0, [r2]
        addi r2, 1
        ret
"""
body = "none:   waitp CS, 1             ; cannot be placed: MISO stays low, the round fails\nout:    jmp idle\n"
body += "\n; ---- L1: off >= 4\nL1:     waitp SCK, 0            ; fall 0: bit 7 by reaction\n" + I("shout r0, MISO") + "".join(arm("L1", k, "r5") for k in range(7))
body += I("waitp2 SCK, 1, CS, 1", "jc  out", "waitp SCK, 0", "ld  r0, [r2]", "addi r2, 1") + "L1e:    waitp2 SCK, 1, CS, 1\n" + I("jnc L1", "jmp idle")
body += "\n; ---- L2: off < -3 and T + off < 11: bit 6 is armed before fall 0\nL2:     waitp SCK, 0\n" + I("shout r0, MISO", "shl r0") + "".join(arm("L2", k, "r6") for k in range(6))
body += I("waitp2 SCK, 1, CS, 1", "jc  out", "waitp SCK, 0", "ld  r0, [r2]", "addi r2, 1", "par r0, r3", "waitp SCK, 1", "waitp SCK, 0") + "L2e:    jc  L2f\n"
body += I("plaunchr MISO, 0, r6", "waitp2 SCK, 1, CS, 1", "jnc L2", "jmp idle") + "L2f:    plaunchr MISO, 1, r6\n" + I("waitp2 SCK, 1, CS, 1", "jnc L2", "jmp idle")
body += "\n; ---- L3: off < 4 and T + off >= 11\nL3:     jnz L3a                 ; Z = 0: bit 6 is 1\n" + I("waitp SCK, 0", "shout r0, MISO", "plaunchr MISO, 0, r5", "jmp L3b") + "L3a:    waitp SCK, 0\n" + I("shout r0, MISO", "plaunchr MISO, 1, r5") + "L3b:    shl r0\n"
for k in range(6):
    body += I(*(["waitp2 SCK, 1, CS, 1", "jc  out"] if k == 0 else ["waitp SCK, 1"]), "shl r0", "jc  L3c%d" % k, "waitp SCK, 0", "plaunchr MISO, 0, r5", "jmp L3n%d" % k) + "L3c%d:\n" % k + I("waitp SCK, 0", "plaunchr MISO, 1, r5") + "L3n%d:\n" % k
body += I("waitp SCK, 1", "waitp SCK, 0", "ld  r0, [r2]", "addi r2, 1", "par r0, r3") + "L3e:    waitp2 SCK, 1, CS, 1\n" + I("jnc L3", "jmp idle")
out = HEAD + EQU + FRAME.replace("        PELSEL\n", "        pelsel SCK, 0\n").replace("        PAR\n", "        par r0, r3              ; C and Z: bit 6 of the first byte\n").replace("TABLE\n", table) + PREP + FIND + ".org 512\n" + body
open(sys.argv[1], "w", encoding="utf8").write(out)
