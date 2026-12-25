# 빠르기 비교(다)용 펌웨어 두 개를 같은 빠른 뼈대에서 만드는 스크립트: edge = 발사기 없이 한 하트가 셈, pel = 발사기로 놓음. 둘 다 송신 고리를 풀어 씀
# usage: make_fast_fw.py <edge|pel> <out.pe>
import sys
KIND = sys.argv[1]
s = open(sys.argv[0].replace("make_fast_fw.py", "edge_main.txt"), encoding="utf8").read()
cut = lambda a, b: s[s.index(a):s.index(b)]
EQU = cut(".equ SCK, 2", "        rel MISO")
CMP = cut("; Compare (sweep only)", "; The next read. First its offset")
FIND = cut("; After round 31", ".org 512")
OFFS = cut("pknow:  ld  r0, PHASE", "pzone:  ldi r4, 0")
MEAS = cut("; ---- T over the 32 data bits", "; ---- off from -2 to 9")
SL = 16                              # words of the delay sled: first placed bit up to 2 * SL + 13 clocks after the fall
HEAD = {"edge": """; 예측 발사기 없이 한 하트가 byte 마다 하강 edge 하나에서 일곱 비트를 clock 단위로 세어 놓는, 짧은 비트용으로 풀어 쓴 SPI device 탐색 펌웨어
; Bits 6..0 of a byte are counted from the fall of its bit 7: a sled of nops to bit 6, then the tick generator
; (N = floor(T), k / 256 its fraction). Bit j of the parity mask r3 says whether the tick is odd: .h then.
; Only for bit lengths up to about 32 clocks (the length of the sled).
""", "pel": """; 예측 발사기로 응답을 놓되 짧은 비트용으로 풀어 쓴 SPI device 탐색 펌웨어 (spi_device_edge_fast.pe 와 같은 뼈대)
; off <= -4: each launch is armed one fall earlier with T + off (T from pelper); -3 .. 3: armed right after the
; fall before; off >= 4: armed as soon as the launch before is out (plaunchr waits for it).
"""}[KIND]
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
if KIND == "edge":
    names = [z + v for z in ("m", "z", "s", "l") for v in "PH"]     # first bit at slot 3, slot 4, after the sled (off < 4, off >= 4); even or odd
    table = "".join("        jmp %se\n" % n for n in names) + "        jmp none\n        jmp emeas\n"
    PREP = """; The next read: r2 = address of the second byte, r0 = first byte, r5 = N, r6 = entry of the sled, r3 = parity
; mask of ticks 1 .. 6 (from bit 7 down), r7 = loop: q = floor(T) + off - 10 clocks tells the first placed bit.
prep:   ld  r0, TOK
        test r0, r0
        jnz pknow
        ldi r7, 9
        ret
""" + OFFS + """pzone:  ld  r6, TI
        add r6, r2
        addi r6, 0xF6           ; q
        mov r1, r2
        addi r1, 0x80
        cmpi r1, 132            ; C = 1 when off < 4: the last bit goes out before or near its fall
        ldi r1, 0
        jc  pearly
        ldi r1, 2
pearly: st  r1, LATE
        mov r2, r3
        mov r0, r6
        addi r0, 0x80
        ldi r7, 8
        cmpi r0, 126            ; C = 1 when q < -2: too early
        jc  pdone
        cmpi r0, %d             ; C = 0: past the end of the sled
        jnc pdone
        ldi r1, 1
        mov r7, r6
        and r7, r1
        cmpi r0, 128
        jc  pmask
        addi r7, 2
        cmpi r0, 130
        jc  pmask
        addi r7, 2
        ld  r1, LATE
        add r7, r1
        addi r6, 0xFE
        shr r6
        ldi r1, SLED
        sub r1, r6
        mov r6, r1
pmask:  st  r7, SAVE
        ldi r7, 1
        ld  r5, TI
        ld  r4, TF
        ldi r0, 0
        ldi r1, 0
        ldi r3, 0
PSTEPS        shl r3
        shl r3
        ldi r0, 0
        tfm r7, r0              ; M = 256
        tfk r0, r4              ; k = fraction
        ld  r7, SAVE
        ld  r0, [r2]
        addi r2, 1
pdone:  ret
""" % (130 + 2 * SL + 2)
    PREP = PREP.replace("PSTEPS", I("add r0, r4              ; j * T: its lowest whole bit goes into the mask", "adc r1, r5", "par r1, r7", "rlc r3") * 6)
    body = low = ""
    for n in names:
        h = n[1] == "H"
        ev = I("twait.f", "shout.h r0, MISO") if h else I("twait.f", "shout r0, MISO")
        od = I("twait.f", "nop", "shout r0, MISO") if h else I("twait.f", "shout.h r0, MISO")
        b6 = "shout.h r0, MISO" if h else "shout r0, MISO"
        first = {"m": ["tfn r1, r5", "shout r0, MISO"], "z": ["shout r0, MISO", "tfn r1, r5", "nop"],
                 "sl": ["shout r0, MISO", "jtab r6"] + ["nop"] * SL + ["tfn r1, r5", "nop"]}["sl" if n[0] in "sl" else n[0]]
        t = "\n; ---- %s: first placed bit %s, %s\n%s:     waitp SCK, 0\n" % (n, {"m": "three slots after the fall", "z": "four slots after the fall", "s": "after the sled, off < 4", "l": "after the sled, off >= 4"}[n[0]], "odd" if h else "even", n)
        t += I(*first, b6, "ld  r7, [r2]", "addi r2, 1", "mov r1, r3")
        for j in range(1, 6):
            t += I("shl r1", "jc  %sh%d" % (n, j)) + ev + I("jmp %sn%d" % (n, j)) + "%sh%d:\n" % (n, j) + od + "%sn%d:\n" % (n, j)
        tail = I("jnc %s" % n, "jmp idle")
        fall = "" if n[0] == "l" else I("waitp SCK, 0")   # off < 4: the fall of the last bit is still to come, or SCK is low
        t += I("shl r1", "mov r4, r0", "mov r0, r7", "jc  %sh6" % n) + ev.replace("r0", "r4") + fall + "%se:    waitp2 SCK, 1, CS, 1\n" % n + tail
        t += "%sh6:\n" % n + od.replace("r0", "r4") + fall + I("waitp2 SCK, 1, CS, 1") + tail
        if n[0] == "l": low += t
        else: body += t
    extra = "none:   waitp CS, 1             ; cannot be placed: MISO stays low, the round fails\n        jmp idle\nemeas:  waitp2 SCK, 1, CS, 1\n        jnc meas\n        jmp idle\n" + MEAS.replace("jc  outx", "jc  mout") + "mout:   jmp idle\n"
    out = HEAD + EQU + ".equ SAVE, 0x18\n.equ LATE, 0x19\n.equ SLED, %d\n" % SL + FRAME.replace("        PELSEL\n", "").replace("        PAR\n", "").replace("TABLE\n", table) + PREP + FIND + low + ".org 512\n" + extra + body
else:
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
pz:     ldi r3, 0x40
        ld  r0, [r2]
        addi r2, 1
        ret
"""
    body = "none:   waitp CS, 1             ; cannot be placed: MISO stays low, the round fails\nout:    jmp idle\n"
    body += "\n; ---- L1: off >= 4\nL1:     waitp SCK, 0            ; fall 0: bit 7 by reaction\n" + I("shout r0, MISO") + "".join(arm("L1", k, "r5") for k in range(7))
    body += I("waitp2 SCK, 1, CS, 1", "jc  out", "waitp SCK, 0", "ld  r0, [r2]", "addi r2, 1") + "L1e:    waitp2 SCK, 1, CS, 1\n" + I("jnc L1", "jmp idle")
    body += "\n; ---- L2: off <= -4, bit 6 is armed before fall 0\nL2:     waitp SCK, 0\n" + I("shout r0, MISO", "shl r0") + "".join(arm("L2", k, "r6") for k in range(6))
    body += I("waitp2 SCK, 1, CS, 1", "jc  out", "waitp SCK, 0", "ld  r0, [r2]", "addi r2, 1", "par r0, r3", "waitp SCK, 1", "waitp SCK, 0") + "L2e:    jc  L2f\n"
    body += I("plaunchr MISO, 0, r6", "waitp2 SCK, 1, CS, 1", "jnc L2", "jmp idle") + "L2f:    plaunchr MISO, 1, r6\n" + I("waitp2 SCK, 1, CS, 1", "jnc L2", "jmp idle")
    body += "\n; ---- L3: off from -3 to 3\nL3:     jnz L3a                 ; Z = 0: bit 6 is 1\n" + I("waitp SCK, 0", "shout r0, MISO", "plaunchr MISO, 0, r5", "jmp L3b") + "L3a:    waitp SCK, 0\n" + I("shout r0, MISO", "plaunchr MISO, 1, r5") + "L3b:    shl r0\n"
    for k in range(6):
        body += I(*(["waitp2 SCK, 1, CS, 1", "jc  out"] if k == 0 else ["waitp SCK, 1"]), "shl r0", "jc  L3c%d" % k, "waitp SCK, 0", "plaunchr MISO, 0, r5", "jmp L3n%d" % k) + "L3c%d:\n" % k + I("waitp SCK, 0", "plaunchr MISO, 1, r5") + "L3n%d:\n" % k
    body += I("waitp SCK, 1", "waitp SCK, 0", "ld  r0, [r2]", "addi r2, 1", "par r0, r3") + "L3e:    waitp2 SCK, 1, CS, 1\n" + I("jnc L3", "jmp idle")
    out = HEAD + EQU + FRAME.replace("        PELSEL\n", "        pelsel SCK, 0\n").replace("        PAR\n", "        par r0, r3              ; C and Z: bit 6 of the first byte\n").replace("TABLE\n", table) + PREP + FIND + ".org 512\n" + body
open(sys.argv[2], "w", encoding="utf8").write(out)
