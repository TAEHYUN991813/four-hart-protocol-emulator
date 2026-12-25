# 발사기 없이 비트마다 clock 단위로 세어 놓는, 짧은 비트용으로 끝까지 풀어 쓴 펌웨어(두 하트가 같은 프로그램을 돌림)를 만드는 스크립트
# usage: make_edge_fast6.py <out.pe>
import os, re, sys
s = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "edge_main.txt"), encoding="utf8").read()
cut = lambda a, b: s[s.index(a):s.index(b)]
I = lambda *a: "".join("        %s\n" % x for x in a)
SE, SU = 9, 23                       # nops of the sleds: loop E for bits below 24 clocks, loop U for offsets of up to 54
XW = 129                             # loop E watches the last fall for x < XW - 128
EQU = cut(".equ SCK, 2", "        rel MISO")
CMP = cut("; Compare (sweep only)", "; The next read. First its offset")
FIND = cut("; After round 31", ".org 512")
OFFS = cut("pknow:  ld  r0, PHASE", "pzone:  ldi r4, 0")
FIND = FIND.replace("        ldi r0, TOLD\n        st r0, TOK\n", "        ldi r0, 0\n        st r0, TF\n        st r0, TI\n")
assert "st r0, TI" in FIND
CMP = CMP.replace("jnz idle", "jnz tupd").replace("jmp idle", "jmp tupd")
assert CMP.count("tupd") == 4
HEAD = """; 예측 발사기 없이, 두 하트가 하강 edge 에서 clock 을 세어 응답을 놓는 SPI device 탐색 펌웨어(비트 길이 14 ~ 80 clock, 호스트가 클록을 바꾸면 따라감)
; The search of spi_device_pel_auto2.pe (same pins, commands, 48 rounds, offsets, result bytes) without any
; instruction of the predictive launcher, for bit lengths of 14 to 80 clocks. Both harts run this program;
; one of them sees an SCK edge one clock after the other, so the pair resolves one clock (it also runs on one hart).
; Bit 7 of a byte goes out by reaction to its fall. Bits 6..0 change at off clocks after their own fall. T = one bit, x = off - 1:
;   x >= 6              (U) counted from the fall of the bit itself: a sled of nops, then a write (even) or a .h write (odd)
;   x <= -5             counted from the fall of the bit before, T + x rounded to the nearest clock. (P) when T + x is 6 to 11; (X) for x = -8 .. -5
;                       and bits of 24 clocks and more; (Q) otherwise. Q makes sure that SCK is high before it waits for the next fall, X does
;                       not (its counted time ends after the rise), so in X that fall may come early, as it does with an uneven clock.
;   x = -4 .. 5         too close to the fall that starts the bit. Bits of 24 clocks and more: (R) from the rise of the bit before, T / 2 + x,
;                       which takes the high time of the clock for half a bit. Shorter bits: (E) all from the fall of bit 7 by the
;                       fractional tick generator, N + k / 256 = T: bit 6 after a sled of nops, the other six on ticks, all at
;                       j T + x rounded to the nearest clock. The first period has to carry the fraction of two bit lengths and one
;                       half: the accumulator starts at 2k + 128 (tfk before tfn), and when 2 T rounded is N + 1 more than T rounded,
;                       everything after bit 6 goes one clock later (T1, T3). The mask r3 says whether a tick falls into the hart's
;                       own slot: a write or a .h write.
; T is measured in every write of the host, over 32 bits (tupd), and checked in every read, over 6 bits (idle), so it follows a
; host that changes its clock. With CS high every wait for SCK ends at once: the loops run out by themselves and leave at their end.
"""
FRAME = """
        rel MISO
        lcall clear
        jmp idle2
; After a read: the timer holds n ticks from fall 1 to fall 7, 3 T. When that is 2 or more away from 3 T, T = n / 3.
idle:   rel MISO
        ldi r3, 0
        tgetl r1
        sub r3, r1              ; n (T below 85 clocks)
        ld  r0, TF
        ld  r2, TI
        mov r1, r0
        mov r4, r2
        shl r0
        rlc r2
        add r0, r1
        adc r2, r4
        addi r0, 0x80
        jnc ia
        addi r2, 1              ; 3 T, rounded
ia:     mov r0, r3
        sub r0, r2
        addi r0, 1
        cmpi r0, 3
        jc  idle2
        ldi r2, 0xFF
id:     addi r2, 1
        addi r3, 0xFD
        jc  id
        addi r3, 3              ; the rest, 0 to 2, times 0x55 is the fraction
        ldi r0, 4
ie:     shl r1
        shl r1
        or  r1, r3
        djnz r0, ie
        st  r1, TF
        st  r2, TI
idle2:  rel MISO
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
        lcall clear             ; a long pause: a new run
        call prep
        ldi r1, 3
        jmp il
fell:   low MISO
        waitp2 SCK, 1, CS, 1    ; command bit 7
        jc  idle2
        shin r1, MOSI
        jz  wcmd
        ldi r1, 5
        waitp SCK, 0            ; fall 1
        tset 4095
        waitp2 SCK, 1, CS, 1    ; command bit 6
        jc  idle2
rc:     waitp SCK, 0
        waitp2 SCK, 1, CS, 1    ; command bits 5 .. 1
        jc  idle2
        djnz r1, rc             ; r1 = 0 at the end
        waitp.frz SCK, 0        ; fall 7: one more rise (command bit 0) before the first data bit
        jtab r7
        jmp Fe
        jmp none
        jmp Pe
        jmp Ue
        jmp Qe0
        jmp Qe1
        jmp Re0
        jmp Re1
        jmp Xe0
        jmp Xe1
; Write. Sample MOSI after each SCK rise; the four data bytes go to r4..r7. The timer runs from fall 7 to fall 39.
wcmd:   ldi r1, 6
wc:     waitp SCK, 0
        waitp2 SCK, 1, CS, 1
        jc  idle2
        djnz r1, wc
        waitp SCK, 0
        tset 4095
        waitp2 SCK, 1, CS, 1
        jc  idle2
""" + "".join("""        ldi r1, %d
wb%d:    waitp SCK, 0
        waitp2 SCK, 1, CS, 1
        jc  idle2
        shin r%d, MOSI
        djnz r1, wb%d
""" % (6 if r == 7 else 8, r, r, r) for r in (4, 5, 6, 7)) + """        waitp SCK, 0
        waitp2 SCK, 1, CS, 1
        jc  idle2
        shin r7, MOSI
        waitp.frz SCK, 0
        waitp2 SCK, 1, CS, 1
        jc  idle2
        shin r7, MOSI
""" + CMP + """
; T from this write: n ticks of two clocks over 32 bits, so 16 n is T in 1/256 clock, right to +-16. A value 1/7 clock or more away from the
; average replaces it, any other moves it by 1/8 of the difference. The paths differ in length: the harts meet again at the twait.
tupd:   tgetl r1
        tgeth r2
        tset 60
        ldi r3, 0               ; n = 4096 - count
        ldi r0, 0x10
        sub r3, r1
        sbc r0, r2
        ldi r1, 4
tsh:    shl r3
        rlc r0
        djnz r1, tsh
        mov r4, r3
        mov r5, r0
        ld  r1, TF
        ld  r2, TI
        sub r3, r1
        sbc r0, r2
        addi r3, 36             ; difference + 32, + 4 for the rounding
        jnc ta
        addi r0, 1
ta:     test r0, r0
        jnz tnew
        cmpi r3, 72
        jnc tnew
        shr r3
        shr r3
        shr r3
        add r1, r3
        jnc tb
        addi r2, 1
tb:     addi r1, 0xFC
        jc  tst
        addi r2, 0xFF
        jmp tst
tnew:   mov r1, r4
        mov r2, r5
tst:    st  r1, TF
        st  r2, TI
        twait
        jmp idle2
"""
PREP = """
; The next read: r7 = 0 (loop E), 1 (nothing can be placed), 2 (P), 3 (U), 4 or 5 (Q, even or odd), 6 or 7 (R), 8 or 9 (X); r0 = value of the first
; byte, r2 = address of the second (E: of the first). E: r6 = entry into the sleds, r3 = mask, r4 = start value of the accumulator, r5 = N;
; U and P: r6 = entry of a bit, r3 = entry of the last bit (U) or of bits 7 and 6 (P); Q, X: counts, r3 of bit 6 and r6 of the others;
; R: r6 = count.
; T = 0 (not measured yet): only loop U.
prep:
""" + OFFS + """pzone:  st  r3, PTR
        addi r2, 0xFF           ; x = off - 1: a pin changes 0 to 2 clocks after the counted clock, so this puts the middle at off
        ld  r4, TF
        ld  r5, TI
        mov r0, r2
        addi r0, 0x80           ; x + 128
        cmpi r0, 134            ; C = 1: x < 6
        jc  pE
        cmpi r0, @LMAX@         ; past the sled
        jnc pnone
        addi r0, 0x7A           ; x - 6
        ldi r6, @U0@
        ldi r3, @V0@
        shr r0                  ; m; C = odd
        jnc pU0
        ldi r6, @U1@
pU0:    sub r6, r0              ; entry: m nops
        sub r3, r0
        ldi r7, 3
pld:    ld  r2, PTR
        ld  r0, [r2]
        addi r2, 1
        ret
pnone:  ldi r7, 1
        ret
pP:     addi r1, 6              ; T rounded + x - 6, 0 .. 5
        mov r3, r1
        shl r3
        mov r0, r3
        shl r0
        add r3, r0              ; entry of bits 7 and 6: six words each
        ldi r6, 2
        shr r1                  ; m; C = odd
        jnc pP0
        ldi r6, 6
pP0:    sub r6, r1              ; entry of the other bits: m nops
        ldi r7, 2
        jmp pld
pQ:     addi r1, 2              ; T rounded + x - 10
        ldi r7, 2
        shr r1                  ; C = odd
        rlc r7                  ; 4 or 5
        mov r3, r1
        mov r6, r1
        addi r6, 2              ; two instructions less than before bit 6
        cmpi r0, 120            ; C = 1: x < -8
        jc  pld
        cmpi r5, 24
        jc  pld
        addi r7, 4              ; loop X: the next fall may come early
        jmp pld
pE:     mov r6, r4
        shl r6                  ; C = 1: a fraction of one half or more
        mov r1, r2
        adc r1, r5
        addi r1, 0xF4           ; q = T rounded + x - 12
        mov r7, r1
        addi r7, 0x80
        cmpi r7, 122            ; q < -6: bit 6 would meet bit 7
        jc  pnone
        cmpi r7, 128            ; q < 0
        jc  pP
        cmpi r0, 124            ; x < -4 (r0 is still x + 128)
        jc  pQ
        cmpi r5, 24             ; C = 1: T below 24 clocks
        jc  pS
        mov r6, r5              ; loop R: T / 2 + x - 6
        shr r6
        add r6, r2
        addi r6, 0xFA
        ldi r7, 3
        shr r6                  ; C = odd
        rlc r7                  ; 6 or 7
        jmp pld
pS:     ldi r7, @E0@
        shr r1                  ; m; C = odd
        jnc pE0
        ldi r7, @E2@
pE0:    addi r6, 0x80           ; r6 = start of the accumulator, C = 1: one clock more from bit 6 to bit 5
        jnc pE1
        addi r7, @EG@
pE1:    sub r7, r1
        st  r7, ENT
        mov r0, r6
        mov r1, r5
        ldi r7, 0
        tfk r7, r6
        ldi r6, 6
        call2 pmask
        mov r0, r2
        addi r0, 0x80
        cmpi r0, @XW@            ; C = 1: SCK is watched for the last fall. Needed for x < -2, and up to x = 0 when T is too small
        rlc r3                  ; because the host has changed its clock; for larger x SCK may be high again by then
        shl r3
        ld  r4, TF
        shl r4
        addi r4, 0x80
        ldi r0, 0               ; r7 is still 1
        tfm r7, r0              ; M = 256
        ld  r5, TI
        ld  r6, ENT
        ld  r2, PTR
        ld  r0, [r2]
        ldi r7, 0
        ret
"""
# only one level of call: the mask loop is written out at both places
PM = """        ldi r3, 0
        ldi r7, 1
pm%d:    par r1, r7              ; lowest whole bit of a tick
        rlc r3
        add r0, r4
        adc r1, r5
        djnz r6, pm%d
"""
PREP = PREP.replace("        tfk r0, r0\n", "")
i = 0
while "        call2 pmask\n" in PREP: PREP = PREP.replace("        call2 pmask\n", PM % (i, i), 1); i += 1
MEAS = """
mout:   jmp idle
none:   waitp CS, 1             ; cannot be placed: MISO stays low, the round fails
        jmp idle
"""
S0, S1 = "shout r0, MISO", "shout.h r0, MISO"
heads = "".join(I("waitp SCK, 0", S0, *["nop"] * (i // 2), (S0, S1)[i % 2], *(["jmp Pb"] + ["nop"] * (2 - i // 2) if i < 5 else [])) for i in range(6))
PLOOP = """
; ---- loop P: every bit after the fall of the bit before it. Bits 7 and 6 both go out after the fall of bit 7, nothing after the fall of bit 0.
; With CS high every wait ends at once, so the loop runs out by itself (at most 2.5 us) and leaves at its end
Pe:     waitp2 SCK, 1, CS, 1
        jc  idle
PB:     jtab r3
""" + heads + "Pb:\n" + "".join(I("waitp2 SCK, 1, CS, 1", "waitp SCK, 0", "jtab r6", "nop", "nop", S0, "jmp Pq%d" % k, "nop", "nop", S1) + "Pq%d:\n" % k for k in range(6)) + \
    I("waitp2 SCK, 1, CS, 1", "waitp SCK, 0", "ld  r0, [r2]", "addi r2, 1", "waitp2 SCK, 1, CS, 1", "jnc PB", "jmp idle")
n = [0]
def tick(h, reg="r0", pre=(), mid=(), post=None):
    """one bit: C of the shifted mask chooses the slot; h = 1: everything one clock later"""
    n[0] += 1; k = n[0]
    ev = I(*mid, "twait.f", ("shout.h " if h else "shout ") + reg + ", MISO")
    od = I(*mid, "twait.f", *(["nop", "shout " + reg + ", MISO"] if h else ["shout.h " + reg + ", MISO"]))
    if post is None: return I("shl r1", *pre, "jc  h%d" % k) + ev + I("jmp n%d" % k) + "h%d:\n" % k + od + "n%d:\n" % k
    return I("shl r1", *pre, "jc  h%d" % k) + ev + post(k, 0) + "h%d:\n" % k + od + post(k, 1)
def etail(k, o):
    return I("jc  e%d%d" % (k, o), "ld  r0, [r2]", "waitp2 SCK, 1, CS, 1", "jnc F", "jmp idle") + "e%d%d:\n" % (k, o) + \
        I("ld  r0, [r2]", "waitp SCK, 0", "waitp2 SCK, 1, CS, 1", "jnc F", "jmp idle")
def chain(name, h): return "%s:\n" % name + I("mov r1, r3") + tick(h) + I("addi r2, 1") + "".join(tick(h) for _ in range(4)) + I("tfk r1, r4") + tick(h, "r0", (), ("shl r1",), etail)
def sled(name, nops, *rest): return "%s:\n" % name + I(*["nop"] * nops, *rest)
fronts = [sled("T0", SE, "tfn r1, r5", "tfk r1, r7", "shout r0, MISO", "jmp EP"),
          sled("T1", SE, "tfn r1, r5", "tfk r1, r7", "shout r0, MISO", "jmp EH"),
          sled("T2", SE, "tfn r1, r5", "tfk r1, r7", "shout.h r0, MISO", "jmp EH"),
          sled("T3", SE + 1, "tfn r1, r5", "shout.h r0, MISO", "tfk r1, r7", "jmp EP")]
size = [sum(1 for l in f.splitlines() if l.startswith("        ")) for f in fronts]
base = [sum(size[:k]) for k in range(4)]
WR = ("shout r0, MISO", "shout.h r0, MISO")
us = [sled("U%d" % h, SU, WR[h], "djnz r1, ul", "waitp2 SCK, 1, CS, 1", "waitp SCK, 0", "jtab r3") +      # bits 6..1
      sled("V%d" % h, SU, WR[h], "mov r0, r7", "waitp2 SCK, 1, CS, 1", "jnc U", "jmp idle") for h in (0, 1)]      # bit 0, then the next byte
assert base[1] == size[0] and base[3] - base[2] == base[1]
for a, b in (("@LMAX@", 134 + 2 * (SU + 1)), ("@U0@", SU), ("@U1@", 3 * SU + 10), ("@V0@", SU), ("@XW@", XW), ("@E0@", base[0] + SE), ("@E2@", base[2] + SE), ("@EG@", base[1])):
    PREP = PREP.replace(a, str(b))
assert "@" not in PREP
LOOP = """
; ---- loop E: fall of bit 7, bit 7 by reaction, then into one of the four sleds
Fe:     ld  r7, TF              ; k
        waitp2 SCK, 1, CS, 1
        jnc F
        jmp idle
F:      waitp SCK, 0
        shout r0, MISO
        jtab r6
; T0, T1: bit 6 on an even clock, T1: one clock more from bit 6 to bit 5; T2, T3 the same on an odd clock
""" + "".join(fronts) + "\n; ---- bits 5..0 on six ticks; P: tick and wanted clock are equal, H: one clock later\n" + chain("EP", 0) + chain("EH", 1) + """
; ---- loop U: every bit from its own fall. The next byte is loaded in the first half of bit 7
Ue:     waitp2 SCK, 1, CS, 1
        jnc U
        jmp idle
U:      waitp SCK, 0
        shout r0, MISO
        ldi r1, 6
        ld  r7, [r2]
        addi r2, 1
ul:     waitp2 SCK, 1, CS, 1    ; with CS high every wait ends at once: the loop runs out by itself
        waitp SCK, 0
        jtab r6
""" + "".join(us)
def qloop(h):
    return "Qe%d:    waitp2 SCK, 1, CS, 1\n        jc  mout\n" % h + "Q%d:     waitp SCK, 0\n" % h + I("shout r0, MISO", "ldi r1, 6", "mov r4, r3") + "Qa%d:    djnz r4, Qa%d\n" % (h, h) + I(WR[h]) + \
        "Qb%d:    waitp2 SCK, 1, CS, 1\n" % h + I("waitp SCK, 0", "mov r4, r6") + "Qc%d:    djnz r4, Qc%d\n" % (h, h) + I(WR[h], "djnz r1, Qb%d" % h) + \
        I("waitp2 SCK, 1, CS, 1", "waitp SCK, 0", "ld  r0, [r2]", "addi r2, 1", "waitp2 SCK, 1, CS, 1", "jnc Q%d" % h, "jmp idle")
def rloop(h):
    return "Re%d:    waitp2 SCK, 1, CS, 1\n        jc  mout\n" % h + "R%d:     waitp SCK, 0\n" % h + I("shout r0, MISO", "ldi r1, 7") + "Ra%d:    waitp2 SCK, 1, CS, 1\n" % h + I("mov r4, r6") + "Rb%d:    djnz r4, Rb%d\n" % (h, h) + \
        I(WR[h], "waitp SCK, 0", "djnz r1, Ra%d" % h, "ld  r0, [r2]", "addi r2, 1", "waitp2 SCK, 1, CS, 1", "jnc R%d" % h, "jmp idle")
RLOOP = "\n; ---- loop R: bit 7 by reaction, then every bit after the rise of the bit before it\n" + rloop(0) + rloop(1)
QLOOP = "\n; ---- loop Q: bit 7 by reaction, then every bit after the fall of the bit before it; nothing after the fall of bit 0\n" + qloop(0) + qloop(1)
def xloop(h):                       # loop Q without the look for a high SCK: the counted time ends after the rise anyway
    t = re.sub(r"\bQ([eabc]?%d)\b" % h, r"X\1", qloop(h)); w = "        waitp2 SCK, 1, CS, 1\n        waitp SCK, 0\n"
    a = "Xb%d:    waitp2 SCK, 1, CS, 1\n        waitp SCK, 0\n" % h; assert t.count(a) == 1
    t = t.replace(a, "Xb%d:    waitp SCK, 0\n" % h); assert t.count(w) == 1
    return t.replace(w, "        waitp SCK, 0\n")
XLOOP = "\n; ---- loop X: as Q for x = -8 .. -5 and bits of 24 clocks and more, but the next fall may come early\n" + xloop(0) + xloop(1)
k = FIND.index("; Everything to 0 but T"); CLEAR, FIND = FIND[k:].replace("; Everything to 0 but T, then the pattern; T stays valid only when the host tells it.", "; Everything to 0, then the pattern"), FIND[:k]
out = HEAD + EQU.replace(".equ TOLD, 1                    ; 1: the host writes T before the run; 0: the chip measures it\n", "") + ".equ PTR, 0x18\n.equ ENT, 0x19\n" + FRAME + PREP + FIND + PLOOP + ".org 512\n" + LOOP + QLOOP + XLOOP + RLOOP + MEAS + CLEAR
open(sys.argv[1], "w", encoding="utf8").write(out)
