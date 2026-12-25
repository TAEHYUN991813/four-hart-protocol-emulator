# 빠르기 비교용: 발사기 없는 펌웨어와 같은 뼈대(명령 byte, 쓰기, 탐색)에 발사기 송신 고리 둘만 얹은 펌웨어를 만드는 스크립트
# usage: make_pel_opt.py <out.pe>
import re, sys
s = open(sys.argv[0].replace("make_pel_opt.py", "edge_main.txt"), encoding="utf8").read()
cut = lambda a, b: s[s.index(a):s.index(b)]
s = s.replace(cut("; 예측 발사기를", ".equ SCK, 2"), """; 예측 발사기를 쓰되 뼈대는 spi_device_edge_auto2.pe 와 같은, 빠르기 비교용 SPI device 탐색 펌웨어
; One hart. The frame (command byte, writes, search) is that of spi_device_edge_auto2.pe; only the bytes of
; a read are sent by the launcher (pelsel, plaunchr), with the same care for the instruction count.
; Data memory: as there; T is not used.
""")
s = s.replace(".equ TOLD, 1                    ; 1: the host writes T before the run; 0: the chip measures it\n", ".equ TOLD, 1\n.equ OFFLATE, 127               ; the loop plt is used from this offset on (127: never)\n")
s = s.replace("        rel MISO\n        call clear\nidle:", "        pelsel SCK, 0\n        rel MISO\n        call clear\nidle:")
s = s.replace(cut("        jmp pae\n", "\n; Write. Sample"), "        jmp pel\n        jmp plt\n")
s = s.replace(cut("prep:   ld  r0, TOK", "pknow:"), "prep:\n")
s = s.replace(cut("pzone:  ldi r4, 0", "\n; After round 31"), """pzone:  mov r5, r2              ; r5 = off
        mov r2, r3
        ldi r7, 0
        mov r0, r5              ; r7 = 1 when off is 9 or more: SCK is high again when the launch is out
        addi r0, 0x80
        cmpi r0, OFFLATE + 128
        jc  pzx
        ldi r7, 1
pzx:    ret
""")
s = s.replace(cut("none:   waitp CS, 1", "; ---- T over the 32 data bits"), "\n")
s = s[:s.index("; ---- T over the 32 data bits")] + """; ---- arm right after the fall before the bit, then wait for the rise
pel:    ldi r1, 6
        par r0, r3              ; C = bit 6 (r3 = 0x40)
        jc  pel5
        waitp SCK, 0            ; fall 8j: bit 7 by reaction, then the arm of bit 6
        shout r0, MISO
        plaunchr MISO, 0, r5
        jmp pel6
pel5:   waitp SCK, 0
        shout r0, MISO
        plaunchr MISO, 1, r5
pel6:   shl r0
pel1:   waitp2 SCK, 1, CS, 1
        jc  outx
        shl r0                  ; C = the next bit
        jc  pel3
        waitp SCK, 0            ; falls 8j+1 .. 8j+6
        plaunchr MISO, 0, r5
        djnz r1, pel1
        jmp pel4
pel3:   waitp SCK, 0
        plaunchr MISO, 1, r5
        djnz r1, pel1
pel4:   waitp2 SCK, 1, CS, 1
        jc  outx
        waitp SCK, 0            ; fall 8j+7: nothing to arm
        ld  r0, [r2]
        addi r2, 1
        waitp2 SCK, 1, CS, 1
        jc  outx
        jmp pel

; ---- late launches: plaunchr itself waits until the launch before it is out, SCK is high by then
plt:    waitp SCK, 0            ; fall 8j
        shout r0, MISO
        ldi r1, 6
        shl r0                  ; C = bit 6
        jc  plt5
        plaunchr MISO, 0, r5
        jmp plt6
plt5:   plaunchr MISO, 1, r5
plt6:   waitp2 SCK, 1, CS, 1
        jc  outx
plt1:   waitp SCK, 0            ; falls 8j+1 .. 8j+6
        shl r0
        jc  plt3
        djnz r1, plt2
        plaunchr MISO, 0, r5
        jmp plt4
plt2:   plaunchr MISO, 0, r5
        jmp plt1
plt3:   djnz r1, plt7
        plaunchr MISO, 1, r5
        jmp plt4
plt7:   plaunchr MISO, 1, r5
        jmp plt1
plt4:   waitp SCK, 0            ; fall 8j+7: the launch of bit 0 is still to come
        ld  r0, [r2]
        addi r2, 1
        waitp2 SCK, 1, CS, 1
        jc  outx
        jmp plt
"""
open(sys.argv[1], "w", encoding="utf8").write(s)
