#!/usr/bin/env python3
# OpenOCD 의 접속이 되는지 안 되는지만 보고 TDO 를 바꾸는 때를 스스로 찾는 JTAG 대상 프로그램(jtag_tap_find.pe)과 대조군을 만드는 스크립트
"""usage: python3 -B make_jfind.py <repository> [<folder of the results, default: the folder of this file>]
Writes jtag_tap_find.pe, the controls bug_*.pe and images_jfind.json. The plain program is chip/images_dap.json, key jtag: firmware/jtag_tap.pe
with the pins of TMS and TDO exchanged, unchanged since the main test."""
import json
import os
import sys

repo = sys.argv[1]
here = os.path.dirname(os.path.abspath(__file__))
out = sys.argv[2] if len(sys.argv) > 2 else here
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble  # noqa: E402

TR, TD, TI = [1, 1, 3, 3, 1, 1], [0, 2, 2, 2, 5, 5], [0, 0, 0, 4, 5, 5]     # next value of J_ST after a reset, a data scan, an instruction scan

HEAD = """; OpenOCD 의 접속이 되는지 안 되는지만 보고, 호스트가 TDO 를 읽는 때를 찾아 TDO 를 바꾸는 때를 스스로 정하는 JTAG TAP 대상
; Made by jtag_search/make_jfind.py after firmware/jtag_tap.pe: the same TAP (16 states, 4-bit IR, IDCODE, BYPASS, 8-bit USER register,
; Exit1/Pause/Exit2 entered with call). Pins: P0=TCK, P1=TDO, P2=TDI, P3=TMS. Run with one hart.
; What is new: when TDO changes. IEEE 1149.1 lets TDO change after the falling edge of TCK. A host cannot see when TDO changes, as
; long as each bit is there when it reads it. In every shift loop here the next bit goes out at the falling edge or when the
; timer ends, whichever comes first. The timer starts with the falling edge before, so J_K sets the place: 255 has the timing of the
; ordinary TAP, a small J_K puts the next bit out right behind the rising edge, four ticks (160 ns) after TDI and TMS have been seen.
; With any J_K the pin is driven again right behind the rising edge when a scan goes on after Pause; the ordinary TAP waits for the fall.
; The search. OpenOCD begins each start with a reset, a data scan, a reset and an instruction scan, the check scan. The check scan
; must come back as 1,0,0,0 and then what the host sent. If it does, OpenOCD goes on with an ordinary scan; if not, it sends one more
; reset. So each start is one answer. The chip moves the bits of the check scan: J_P is the number of ticks (40 ns) from the falling
; edge in front of the host's reading of one bit to the change to the next bit. The first J_P is 160 ns before the rising edge at
; which the next bit is due, and it gets one tick smaller after each answer. The first place that the host takes is the late end of
; the window, the last one before a refusal is the early end. Then J_K is set to the middle of the two, for all scans. All
; instruction bits are known three clock cycles ahead, so the check scan can also be too early.
.equ TCK, 0
.equ TDO, 1
.equ TDI, 2
.equ TMS, 3
.equ IDC, 0x10            ; IDCODE, 4 bytes LSB first, written by the host before the run
.equ IRV_CAP, 0x10        ; Capture-IR value 0001 in bits 7..4
.equ IRV_IDCODE, 0x10
.equ IRV_USER, 0x20
; Frame buffer: the host may write and read these while the program runs
.equ J_FIND, 0x40         ; 1: search; 0: off or done
.equ J_K, 0x41            ; all scans: the next bit goes out J_K + 2 ticks after the falling edge
.equ J_P, 0x42            ; the place that the check scan tries (0: not started)
.equ J_SEL, 0x43          ; check scan: 0 like all scans, 1 right behind the falling edge, 2 counted from it, 3 by the timer
.equ J_M, 0x44            ; the count for it: J_P - J_SEL + 1
.equ J_ST, 0x45           ; what the host did: 1 reset, 2 data scan, 3 reset, 4 check scan, 5 one more scan (accepted)
.equ J_LATE, 0x46         ; the two ends of the window
.equ J_EARLY, 0x47
.equ J_RL, 0x48           ; timer at the end of a low phase of TCK, and of a whole period
.equ J_RT, 0x49
.equ TR, 0x50             ; tables: the next J_ST after a reset, a data scan, an instruction scan
.equ TD, 0x56
.equ TI, 0x5C
.equ CL, 7                ; low phase + 5 = CL - J_RL
.equ CP, 255              ; first place = period + low phase - 4 = CP - (J_RL + J_RT)

        rel TDO
        ld r0, IDC
        ldi r1, 1
        or r0, r1
        st r0, IDC              ; IDCODE bit 0 is 1

; Test-Logic-Reset, left with IDCODE selected. The timer measures TCK. No edge for 255 ticks (10 us): the host pauses, and the
; chip looks at what the host did with its last answer.
tlr:    tset 255
tl1:    waitp.to TCK, 0
        jz pause
        tgetl r2
tl2:    tset 255
        waitp TCK, 1
        tgetl r1
        shin.lsb r4, TMS
        jz rti_id
        st r1, J_RL
        st r2, J_RT
        jmp tl1

pause:  ld r3, J_ST
        mov r1, r3
        addi r1, TR
        ld r1, [r1]
        st r1, J_ST
        ld r0, J_FIND
        cmpi r0, 1
        jnz pw
        ld r0, J_P
        cmpi r0, 0
        jz begin
        cmpi r3, 4
        jc pw                   ; no check scan since the last reset but one
        ld r5, J_LATE
        jz refd                 ; 4: a reset directly after the check scan
        cmpi r5, 0              ; 5: accepted
        jnz go
        st r0, J_LATE           ; the first accepted place
go:     addi r0, 255            ; one tick earlier
        cmpi r0, 1
        jc fin                  ; the program cannot be earlier than 1
put:    st r0, J_P
        ld r1, J_RL
        ldi r2, CL
        sub r2, r1              ; low phase + 5
        ldi r1, 2
        cmp r0, r2
        jc p1
        ldi r1, 3
p1:     cmpi r0, 1
        jnz p2
        ldi r1, 1
p2:     st r1, J_SEL
        sub r0, r1
        addi r0, 1
        st r0, J_M
        jmp pw
begin:  ld r1, J_RL
        cmpi r1, 0
        jz pw                   ; TCK has not run yet
        ld r2, J_RT
        add r2, r1
        ldi r0, CP
        sub r0, r2
        jmp put
refd:   cmpi r5, 0
        jz go                   ; refused in front of the late end
fin:    addi r0, 1              ; the last accepted place
        st r0, J_EARLY
        ldi r1, 255             ; nothing accepted: the ordinary TAP
        cmpi r5, 0
        jz f1
        mov r1, r0
        add r1, r5
        shr r1
        addi r1, 254            ; middle - 2
f1:     st r1, J_K
        ldi r1, 0
        st r1, J_SEL
        st r1, J_FIND
pw:     waitp TCK, 0
        jmp tl2

evd:    ld r1, J_ST             ; a data scan has ended
        addi r1, TD
        ld r1, [r1]
        st r1, J_ST
        ret
"""


def state(name, stay, leave):
    return "%s: waitp TCK, 0\n        waitp TCK, 1\n        shin.lsb r4, TMS\n        %s\n" % (name, "jz " + name if stay else "jnz " + leave)


def exit1(s, zero, extra=""):
    """Exit1, Pause and Exit2 of one register. TDO is switched off, but its level stays in the output register for the way back"""
    return """ex1_%s: waitp TCK, 0            ; Exit1
        woe %s
%s        waitp TCK, 1
        shin.lsb r4, TMS
        jnz udr_%s
%s        waitp TCK, 0            ; Exit2
        waitp TCK, 1
        shin.lsb r4, TMS
        jnz udr_%s
        ldi r4, 2
        woe r4
        ret                     ; back in the shift state
""" % (s, zero, extra, s, state("pau_" + s, True, ""), s)


def tail(label, reg, ex, zero, after, undo=True, last="        waitp TCK, 0\n        tsetr %s, r7\n"):
    """the second half of a bit: the next bit goes out, then the way to Exit1 if TMS was 1"""
    return "        waitp.to TCK, 0\n        shout.lsb %s, TDO\n%s        shr r4\n        jnc %s\n        call %s\n%s:%s" % (
        reg, "        shl %s\n" % reg if undo else "", label, ex, label, (last % zero)[7:]) + after


def take(label, reg, form="shin.lsb"):
    return "%s waitp TCK, 1\n        %s %s, TDI\n        shin r4, TMS\n" % ((label + ":").ljust(7) if label else "       ", form, reg)


def idcode():
    t = "\n; ================= IDCODE selected\n" + state("rti_id", True, "") + state("sdr_id", False, "sir")
    t += "".join("        ld r%d, IDC+%d\n" % (k, k) for k in range(4)) + "        ldi r6, 0\n        ld r7, J_K\n"
    t += "        waitp TCK, 0            ; Capture-DR\n        tsetr r6, r7\n        waitp TCK, 1\n        shin r4, TMS\n        jmp id_in\n"
    for k in range(4):
        n = (k + 1) % 4
        t += "; byte %d: seven bits follow from r%d, the last one from r%d\n" % (k, k, n)
        t += take("id%d" % k, "r%d" % k) + tail("id%da" % k, "r%d" % k, "ex1_id", "r6", "        djnz r5, id%d\n" % k)
        t += take("", "r%d" % k) + ("id_in:\n" if k == 3 else "") + tail("id%db" % k, "r%d" % n, "ex1_id", "r6", "        ldi r5, 7\n" + ("        jmp id0\n" if k == 3 else ""))
    return t + exit1("id", "r6") + "udr_id: call evd                ; Update-DR\n        waitp TCK, 0\n        waitp TCK, 1\n        shin.lsb r4, TMS\n        jz rti_id\n        jmp sdr_id\n"


def user():
    t = "\n; ================= USER selected\n" + state("rti_us", True, "") + state("sdr_us", False, "sir") + "        ldi r6, 0\n        ld r7, J_K\n"
    t += "        waitp TCK, 0            ; Capture-DR: {000, gpi}\n        tsetr r6, r7\n        waitp TCK, 1\n        shin r4, TMS\n        gpi r0\n        jmp us_in\n"
    t += take("us", "r0") + "us_in:\n" + tail("us_a", "r0", "ex1_us", "r6", "        jmp us\n", False, "        shl r0\n        waitp TCK, 0\n        tsetr %s, r7\n")
    return t + exit1("us", "r6") + """udr_us: call evd
        mov r1, r0              ; undo the rotation by the last shout.lsb
        shl r1
        rlc r0
        waitp TCK, 0            ; Update-DR: USER bits 5..0 to gpo
        gpo r0
        waitp TCK, 1
        shin.lsb r4, TMS
        jz rti_us
        jmp sdr_us
"""


def bypass():
    t = "\n; ================= BYPASS selected\n" + state("rti_bp", True, "") + state("sdr_bp", False, "sir") + "        ldi r6, 0\n        ld r7, J_K\n"
    t += "        waitp TCK, 0            ; Capture-DR: the bypass bit is 0\n        tsetr r6, r7\n        waitp TCK, 1\n        shin r4, TMS\n        ldi r0, 0\n        jmp bp_in\n"
    t += take("bp", "r0", "shin") + "bp_in:\n" + tail("bp_a", "r0", "ex1_bp", "r6", "        jmp bp\n", False)
    return t + exit1("bp", "r6") + "udr_bp: call evd\n        waitp TCK, 0\n        waitp TCK, 1\n        shin.lsb r4, TMS\n        jz rti_bp\n        jmp sdr_bp\n"


def ir():
    t = "\n; ================= instruction register: four one-bit cells r0 to r3 used in turn, and r6\n" + state("sir", False, "tlr")
    t += """        ldi r0, 1               ; Capture-IR value 0001
        ldi r1, 0
        ldi r2, 0
        ldi r3, 0
        ldi r6, IRV_CAP
        ldi r5, 0
        ld r7, J_ST
        cmpi r7, 3
        jz chk
gen:    ld r7, J_K
        waitp TCK, 0            ; Capture-IR
        tsetr r5, r7
        waitp TCK, 1
        shin r4, TMS
        jmp ir_in
"""
    for k in range(4):
        n = (k + 1) % 4
        t += take("ir%d" % k, "r%d" % k, "shin").replace("        shin r4", "        shin.lsb r6, TDI\n        shin r4") + ("ir_in:\n" if k == 3 else "")
        t += tail("ir%da" % k, "r%d" % n, "ex1_ir", "r5", "        jmp ir0\n" if k == 3 else "", False)
    t += exit1("ir", "r5", "        ldi r4, 0xF0\n        and r6, r4\n") + """udr_ir: ld r1, J_ST             ; an instruction scan has ended
        addi r1, TI
        ld r1, [r1]
        st r1, J_ST
        waitp TCK, 0            ; Update-IR: the new instruction takes effect here
        cmpi r6, IRV_IDCODE
        jz uir_id
        cmpi r6, IRV_USER
        jz uir_us
        waitp TCK, 1            ; BYPASS: 1111 and every unused code
        shin.lsb r4, TMS
        jz rti_bp
        jmp sdr_bp
uir_id: waitp TCK, 1
        shin.lsb r4, TMS
        jz rti_id
        jmp sdr_id
uir_us: waitp TCK, 1
        shin.lsb r4, TMS
        jz rti_us
        jmp sdr_us
"""
    return t


def bit(label, change, cell, back):
    """one clock cycle of the check scan: change = code that puts the next bit out, before or after the samples"""
    before, after = change
    return "%s waitp TCK, 0\n%s        waitp TCK, 1\n        shin r%d, TDI\n        shin.lsb r6, TDI\n        shin.lsb r4, TMS\n        jz %s\n        call ex1_ir\n%s" % (
        (label + ":").ljust(7), before, cell, back, after)


def check():
    out = lambda n: "        shout.lsb r%d, TDO\n" % n
    early = lambda w, n: ("%s djnz r7, %s\n" % ((w + ":").ljust(7), w) + out(n) + w[:3] + "x:\n", "")
    first = lambda k, n: "kc%d:    waitp TCK, 0\n" % k + out(n) + "        jmp ka%dx\n" % k
    late = lambda n, go: ("        tsetr r5, r7\n", "%s twait\n" % (go[0] + ":").ljust(7) + out(n) + "        jmp %s\n" % go[1])
    choose = "        ld r4, J_SEL\n        cmpi r4, 2\n        jnz %s\n"
    t = """
; ================= the check scan of a search: the change behind bit 0 (1 to 0) and the one behind bit 3 (0 to what TDI brought with
; bit 0) come J_P ticks after the falling edge at which the host reads bit 0 or bit 3. Bits 1 to 3 are 0, so nothing moves between.
chk:    ld r7, J_SEL
        cmpi r7, 0
        jz gen
        waitp TCK, 0            ; Capture-IR
        ld r7, J_M
        waitp TCK, 1
        shin.lsb r4, TMS
        jz ck0
        call ex1_ir
ck0:    shout.lsb r0, TDO       ; bit 0
"""
    t += choose % "kb0" + bit("ka0", early("ka0w", 1), 0, "k1")
    t += bit("k1", (out(2), ""), 1, "k2") + bit("k2", (out(3) + "        ld r7, J_M\n", ""), 2, "k3") + (choose % "kb3").replace("        ld r4", "k3:     ld r4", 1)
    t += bit("ka3", early("ka3w", 0), 3, "k4") + "k4:     ld r7, J_K\n        jmp ir3a\n"
    t += bit("kb0", late(1, ("kb0t", "k1")), 0, "kb0t").replace("kb0:    waitp", "kb0:    jc kc0\n        waitp") + bit("kb3", late(0, ("kb3t", "k4")), 3, "kb3t").replace("kb3:    waitp", "kb3:    jc kc3\n        waitp")
    t += first(0, 1) + first(3, 0)
    return t


text = HEAD + idcode() + user() + bypass() + ir() + check()
images = {}
IDCODE = json.load(open(os.path.join(here, "../chip/images_dap.json")))["jtag"]


def frame(find, k, p=0, sel=0, m=0):
    return {"16": [find, k, p, sel, m, 0, 0, 0, 0, 0], "24": TR + TD + TI}


def add(key, name, t, **f):
    with open(os.path.join(out, name), "w", encoding="utf8") as g:
        g.write(t)
    images[key] = {"words": assemble(t, None)[0], "ctrl": 1, "data": IDCODE["data"], "frame": frame(**f)}


if __name__ == "__main__":
    images["plain"] = dict(IDCODE, frame={"16": [0] * 10})
    add("find", "jtag_tap_find.pe", text, find=1, k=1)
    images["fixed"] = dict(images["find"], frame=frame(0, 1))
    line = "        jz refd                 ; 4: a reset directly after the check scan\n"
    assert text.count(line) == 1
    add("ignore", "bug_ignore.pe", text.replace(line, "        jmp refd                ; ERROR ON PURPOSE: every answer counts as a refusal\n"), find=1, k=1)
    add("swap", "bug_swap.pe", text.replace(line, "        jnz refd                ; ERROR ON PURPOSE: the two answers are exchanged\n"), find=1, k=1)
    json.dump(images, open(os.path.join(out, "images_jfind.json"), "w"))
    print("JFIND_IMAGES", {k: len(v["words"]) for k, v in images.items()})
