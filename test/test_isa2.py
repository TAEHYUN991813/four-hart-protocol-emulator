# 확장 명령(adc sbc cpc rlc rrc par jtab tpre waitp2)을 파이썬 참조 계산과 핀 시각 측정으로 직접·경계값 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Instructions added in the free encodings (docs/architecture.md, Extended instructions):
ALU bit 4 (adc, sbc, cpc, rlc, rrc, par), branch condition 7 (jtab), system code 12
(tpre) and waitp bit 5 (waitp2, a wait on two pins). Expected values come from small Python models of the documented meaning, not
from the RTL; timing is measured on the pins in clocks.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge
from cocotb.utils import get_sim_time
from late_check import late_on_purpose, no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402

CLK_NS = 20
TICK = 2  # clocks per tick

# Flags after an operation, as one byte {0, 0, 0, 0, 0, 0, C, Z}: a subroutine that only
# branches and loads (neither changes a flag), then one or.
FLAGS = """
flags:  ldi r6, 0
        ldi r7, 0
        jnz fl1
        ldi r6, 1
fl1:    jnc fl2
        ldi r7, 2
fl2:    or r6, r7
        txb r6
        ret
"""


def parity(v):
    return bin(v).count("1") & 1


async def start(dut):
    b = Bench(dut)
    await b.start()
    return b


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_adc_sbc_cpc_16bit(dut):
    """16-bit add and subtract built from add+adc and sub+sbc, and a 16-bit compare from
    cmp+cpc, against Python for boundary pairs and random pairs. C after sbc/cpc is the
    borrow (C = 1 when the unsigned subtraction goes below 0), as for sub and cmp; Z is
    the high byte's. cpc writes nothing."""
    b = await start(dut)
    await b.run_program(text="""
loop:   rxb r0          ; a hi
        rxb r1          ; a lo
        rxb r2          ; b hi
        rxb r3          ; b lo
        mov r4, r1
        add r4, r3
        mov r5, r0
        adc r5, r2
        call flags
        txb r5
        txb r4
        mov r4, r1
        sub r4, r3
        mov r5, r0
        sbc r5, r2
        call flags
        txb r5
        txb r4
        cmp r1, r3
        cpc r0, r2
        call flags
        txb r0
        jmp loop
""" + FLAGS)
    pairs = [(0xFFFF, 0x0001), (0x00FF, 0x0001), (0x0000, 0x0001), (0x8000, 0x0001),
             (0x1234, 0x1234), (0x0000, 0x0000), (0xFFFF, 0xFFFF), (0x0100, 0x0001),
             (0x7FFF, 0x8000), (0x0001, 0xFFFF), (0x0100, 0x0100), (0x00FF, 0x0100)]
    rng = random.Random(11)
    pairs += [(rng.randrange(65536), rng.randrange(65536)) for _ in range(30)]
    for a, bb in pairs:
        await b.send([a >> 8, a & 0xFF, bb >> 8, bb & 0xFF])
        r = await b.recv(8)
        s = a + bb
        d = (a - bb) & 0xFFFF
        fs = ((s >> 16) << 1) | int(((s >> 8) & 0xFF) == 0)
        fd = (int(a < bb) << 1) | int((d >> 8) == 0)
        want = [fs, (s >> 8) & 0xFF, s & 0xFF, fd, d >> 8, d & 0xFF, fd, a >> 8]
        assert r == want, f"a={a:#06x} b={bb:#06x} got {r} want {want}"


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_adc_sbc_carry_in(dut):
    """The carry in is the C flag left by the instruction before, set and clear on purpose:
    adc adds it, sbc subtracts it, for 0x00, 0x7F, 0x80, 0xFF on both sides."""
    b = await start(dut)
    await b.run_program(text="""
loop:   rxb r0          ; carry in (0 or 1)
        rxb r1
        rxb r2
        mov r3, r1
        shr r0          ; C = carry in
        adc r3, r2
        call flags
        txb r3
        rxb r0
        mov r3, r1
        shr r0
        sbc r3, r2
        call flags
        txb r3
        jmp loop
""" + FLAGS)
    vals = (0x00, 0x01, 0x7F, 0x80, 0xFE, 0xFF)
    for cin in (0, 1):
        for x in vals:
            for y in vals:
                await b.send([cin, x, y, cin])
                r = await b.recv(4)
                s = x + y + cin
                d = x - y - cin
                want = [((s >> 8) << 1) | int((s & 0xFF) == 0), s & 0xFF,
                        (int(d < 0) << 1) | int((d & 0xFF) == 0), d & 0xFF]
                assert r == want, f"cin={cin} x={x:#04x} y={y:#04x} got {r} want {want}"


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_rlc_rrc(dut):
    """rlc/rrc rotate through C: one step for boundary values with C in 0 and 1, a 16-bit
    shift built from shl+rlc and shr+rrc, and nine steps give back the value and C for all
    256 values (checked by the firmware, mismatches counted)."""
    b = await start(dut)
    await b.run_program(text="""
loop:   rxb r0          ; carry in
        rxb r1
        mov r2, r1
        shr r0
        rlc r2
        call flags
        txb r2
        rxb r0
        mov r2, r1
        shr r0
        rrc r2
        call flags
        txb r2
        jmp loop
""" + FLAGS)
    vals = (0x00, 0x01, 0x40, 0x7F, 0x80, 0x81, 0xAA, 0x55, 0xFE, 0xFF)
    for cin in (0, 1):
        for v in vals:
            await b.send([cin, v, cin])
            r = await b.recv(4)
            rl = ((v << 1) | cin) & 0xFF
            rr = (cin << 7) | (v >> 1)
            want = [((v >> 7) << 1) | int(rl == 0), rl, ((v & 1) << 1) | int(rr == 0), rr]
            assert r == want, f"cin={cin} v={v:#04x} got {r} want {want}"
    # 16-bit shifts and the nine-step identity, all inside one program.
    await b.run_program(text="""
        ldi r0, 0x81    ; hi
        ldi r1, 0x42    ; lo
        shl r1
        rlc r0          ; {r0,r1} << 1 = 0x0284, C = 1
        call flags
        txb r0
        txb r1
        shr r0
        rrc r1          ; >> 1 = 0x0142, C = 0
        call flags
        txb r0
        txb r1
        ldi r0, 0       ; value
        ldi r5, 0       ; mismatches
nine:   mov r1, r0
        ldi r2, 1
        shr r2          ; C = 1
        ldi r3, 9
n_l:    rlc r1
        djnz r3, n_l
        jnc bad
        cmp r1, r0
        jz n_r
bad:    addi r5, 1
n_r:    mov r1, r0
        ldi r2, 0
        shr r2          ; C = 0
        ldi r3, 9
r_l:    rrc r1
        djnz r3, r_l
        jc bad2
        cmp r1, r0
        jz n_n
bad2:   addi r5, 1
n_n:    addi r0, 1
        jnz nine
        txb r5
        halt
""" + FLAGS)
    r = await b.recv(7, timeout_ms=60)
    assert r[:3] == [2, 0x02, 0x84], r
    assert r[3:6] == [0, 0x01, 0x42], r
    assert r[6] == 0, f"{r[6]} of 512 nine-step rotations did not come back"


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_parity_all_values(dut):
    """par rd sets C to the parity of rd (1 = odd number of ones) and Z when rd is 0, and
    writes nothing; par ra,rb does the same for ra AND rb. All 256 values, unmasked and
    with the LIN PID masks (P0 = ID0^ID1^ID2^ID4: 0x17, ID1^ID3^ID4^ID5: 0x3A)."""
    b = await start(dut)
    await b.run_program(text="""
        ldi r2, 0xFF
        call all
        ldi r2, 0x17
        call all2
        ldi r2, 0x3A
        call all2
        ldi r0, 0
        par r0          ; Z = 1, C = 0
        call flags
        ldi r0, 0x80
        par r0          ; Z = 0, C = 1
        call flags
        txb r0          ; unchanged
        halt
all:    ldi r0, 0       ; 256 values: parity bits, eight per byte, first value in bit 7
a_l:    par r0
        rlc r1
        mov r3, r0
        addi r3, 1
        ldi r4, 7
        and r3, r4      ; every eighth value
        jnz a_n
        txb r1
a_n:    addi r0, 1
        jnz a_l
        ret
all2:   ldi r0, 0
b_l:    par r0, r2
        rlc r1
        mov r3, r0
        addi r3, 1
        ldi r4, 7
        and r3, r4
        jnz b_n
        txb r1
b_n:    addi r0, 1
        jnz b_l
        ret
""" + FLAGS)
    r = await b.recv(32 * 3 + 3, timeout_ms=70)
    for k, mask in enumerate((0xFF, 0x17, 0x3A)):
        want = []
        for j in range(32):
            v = 0
            for i in range(8):
                v = (v << 1) | parity((8 * j + i) & mask)
            want.append(v)
        assert r[32 * k:32 * k + 32] == want, f"mask {mask:#04x}"
    assert r[96:] == [1, 2, 0x80], r[96:]


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_jtab(dut):
    """jtab rs jumps to the word after it plus rs: a table of jmp. Every entry of a nine-
    entry table that crosses word 255/256 (the add carries into PC bit 8). One tick: the
    timer counts 3 ticks from tgetl through jtab and the table jmp to the next tgetl."""
    b = await start(dut)
    text = "        jmp main\n" + "        nop\n" * 246 + """
main:   rxb r0
        jtab r0
        jmp e0
        jmp e1
        jmp e2
        jmp e3
        jmp e4
        jmp e5
        jmp e6
        jmp e7
        jmp e8
e0:     ldi r7, 0xE0
        jmp out
e1:     ldi r7, 0xE1
        jmp out
e2:     ldi r7, 0xE2
        jmp out
e3:     ldi r7, 0xE3
        jmp out
e4:     ldi r7, 0x44
        jmp out
e5:     ldi r7, 0x55
        jmp out
e6:     ldi r7, 0x66
        jmp out
e7:     ldi r7, 0x77
        jmp out
e8:     tset 1000
        ldi r1, 0
        tgetl r5
        jtab r1         ; r1 = 0: the next word
        jmp e8b
e8b:    tgetl r6
        sub r5, r6
        mov r7, r5
out:    txb r7
        jmp main
"""
    words, labels = assemble(text)
    first = labels["main"] + 2
    assert first <= 255 < first + 8, f"table words {first}..{first + 8} must cross 256"
    await b.run_program(text=text)
    for i, want in enumerate((0xE0, 0xE1, 0xE2, 0xE3, 0x44, 0x55, 0x66, 0x77)):
        await b.send([i])
        assert await b.recv(1) == [want], f"entry {i}"
    await b.send([8])
    assert await b.recv(1) == [3], "tgetl, jtab, jmp: 3 ticks"


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_jtab_wrap(dut):
    """jtab at word 508 with rs = 5: 508 + 1 + 5 = 514 wraps to word 2 (9-bit PC)."""
    b = await start(dut)
    text = "        ldi r2, 5\n        jmp top\n" + "        ldi r7, 0x5A\n        txb r7\n        halt\n"
    text += "        nop\n" * (508 - 5) + "top:    jtab r2\n"
    words, labels = assemble(text)
    assert labels["top"] == 508
    await b.run_program(text=text)
    assert await b.recv(1) == [0x5A]


class EdgeLog:
    """Clock count of every edge of a pin, recorded from creation on."""

    def __init__(self, line):
        self.t = []
        self.task = cocotb.start_soon(self._run(line))

    async def _run(self, line):
        while True:
            await Edge(line)
            self.t.append(round(get_sim_time("ns") / CLK_NS))

    async def wait(self, dut, n):
        while len(self.t) < n:
            await ClockCycles(dut.clk, 16)
        return self.t[:n]


def gaps(t):
    return [t[i + 1] - t[i] for i in range(len(t) - 1)]


def toggle_prog(n, p, pin=0):
    return f"""
        tpre {n}
        tset {p}
loop{pin}:  twait
        high {pin}
        twait
        low {pin}
        jmp loop{pin}
"""


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_tpre_periods(dut):
    """tpre n makes the timer unit 2^n ticks: a twait loop of period P toggles a pin every
    P x 2^n ticks exactly, for n = 0 to 7 (n = 7 with P = 1 is the 128-tick unit). The two
    harts have their own prescaler: hart 0 at n = 3 and hart 1 at n = 0 keep their
    periods while both run."""
    b = await start(dut)
    # Edges are recorded from the stop of the previous program on; the first two (the
    # soft reset releasing the pin, the program's first change) are not periods.
    for n, p in ((0, 5), (1, 5), (2, 3), (3, 7), (5, 2), (7, 1), (7, 3)):
        await b.xfer([0x01, 0])
        log = EdgeLog(b.line(0))
        await b.run_program(text=toggle_prog(n, p))
        d = set(gaps((await log.wait(dut, 8))[2:]))
        log.task.cancel()
        dut._log.info(f"ISA2 tpre {n} tset {p}: edges every {sorted(d)} clocks")
        assert d == {p * (1 << n) * TICK}, (n, p, d)
    await b.xfer([0x01, 0])
    log0, log1 = EdgeLog(b.line(0)), EdgeLog(b.line(1))
    await b.run_program(text=toggle_prog(3, 5, 0) + "hart1:" + toggle_prog(0, 7, 1), harts=3)
    assert set(gaps((await log0.wait(dut, 7))[2:])) == {5 * 8 * TICK}
    assert set(gaps((await log1.wait(dut, 7))[2:])) == {7 * TICK}
    status = await b.status()
    assert status[3] & 0x88 == 0, f"late flags {status[3]:#04x}"


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_tpre_first_period_and_timeout(dut):
    """tset restarts the prescaler, so the first twait ends P x 2^n ticks after tset, like
    every later one. waitp.to gives up at the same unit edge: its pulse is P x 2^n ticks
    plus the same fixed instruction count as at n = 0. tgetl reads the count in units."""
    b = await start(dut)
    widths = {}
    for n in (0, 4):
        b.drive(2, 0)
        log = EdgeLog(b.line(0))
        await b.run_program(text=f"""
        tpre {n}
        low 0
        nop
        high 0
        tset 9
        twait
        low 0           ; first period: tset to twait
        tset 6
        waitp.to 2, 1   ; P2 stays low: gives up at the end of the period
        high 0
        jnz bad
        tset 200
        nop
        nop
        nop
        tgetl r1
        txb r1
        halt
bad:    halt
""")
        t = await log.wait(dut, 4)
        log.task.cancel()
        widths[n] = (t[2] - t[1], t[3] - t[2])
        got = (await b.recv(1))[0]
        unit = 1 << n
        dut._log.info(f"ISA2 tpre {n}: first period {widths[n][0]} clocks, waitp.to {widths[n][1]} clocks, tgetl {got}")
        # tgetl four ticks after tset 200: the count drops one unit per 2^n ticks.
        assert got == 200 - (4 // unit if unit > 1 else 3), (n, got)
        b.drive(2, None)
    # first period: tset at tick 0, twait ends at 9 x 2^n, low one tick later; the high
    # came one tick before tset: 9 x 2^n + 2 ticks
    assert widths[0][0] == (9 + 2) * TICK and widths[4][0] == (9 * 16 + 2) * TICK, widths
    over0 = widths[0][1] - 6 * TICK
    assert widths[4][1] - 6 * 16 * TICK == over0, widths


@cocotb.test(timeout_time=80, timeout_unit="ms")
# the test is about the late flag being set
@late_on_purpose
async def test_tpre_late_flag(dut):
    """With n = 3 and P = 2 a loop of 16 ticks is on time and one of 17 ticks is late,
    the same rule as at n = 0 counted in units of 8 ticks; the late twait still ends on a
    unit edge."""
    b = await start(dut)
    body16 = "        nop\n" * 14
    await b.run_program(text=f"""
        tpre 3
        tset 2
loop:   twait
{body16}        jmp loop
hart1:  tpre 3
        tset 2
l1:     twait
{body16}        nop
        jmp l1
""", harts=3)
    await ClockCycles(dut.clk, 600)
    status = await b.status()
    assert status[3] & 0x88 == 0x80, f"late flags {status[3]:#04x}"


WAITP2_PROG = FLAGS + """
start:  rxb r0          ; 0 waitp2.to, 1 waitp2 with Z = 1 before, 2 waitp2.frz, 3 waitp
        low 0
        cmpi r0, 1
        jz  m1
        cmpi r0, 2
        jz  m2
        cmpi r0, 3
        jz  m3
        tset 200
        waitp2.to 2, 1, 3, 0    ; P2 high or P3 low; C = 1: P3
        high 0
        call flags
        jmp start
m1:     cmp r0, r0              ; Z = 1, C = 0
        waitp2 2, 1, 3, 0
        high 0
        call flags
        jmp start
m2:     tset 4000
        waitp2.frz 2, 1, 3, 0
        high 0
        call flags
        tgetl r1
        nop
        nop
        tgetl r2
        txb r1
        txb r2
        jmp start
m3:     waitp 2, 1
        high 0
        call flags
        jmp start
"""


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_waitp2(dut):
    """waitp2 pa,la,pb,lb ends when P2 (pa) is high or P3 (pb) is low. Flags byte {C, Z}:
    C = 1 when P3 is low as it ends (also with P2 high in the same tick), 0 when only P2
    matched or on a timeout; .to sets Z = 0 on a match and Z = 1 on a timeout (200 ticks
    after tset); without .to Z is kept. .frz stops the timer (two reads two ticks apart
    are equal). The wake-up delay from the pin change to the next instruction's pin edge
    is the same as for waitp on the same pin, for either pin and for 8 phases of the change
    against the hart's ticks."""
    b = await start(dut)
    await b.run_program(text="        jmp start\n" + WAITP2_PROG)
    log = EdgeLog(b.line(0))

    async def case(mode, change, delay, frz_reads=False):
        b.drive(2, 0)
        b.drive(3, 1)
        await ClockCycles(dut.clk, 8)
        n = len(log.t)
        await b.send([mode])
        while len(log.t) < n + 1:          # P0 low: the wait starts a few ticks later
            await ClockCycles(dut.clk, 1)
        await ClockCycles(dut.clk, delay)
        t0 = round(get_sim_time("ns") / CLK_NS)
        if "a" in change:
            b.drive(2, 1)
        if "b" in change:
            b.drive(3, 0)
        while len(log.t) < n + 2:
            await ClockCycles(dut.clk, 1)
        lat = log.t[n + 1] - t0
        got = await b.recv(3 if frz_reads else 1)   # recv takes what the FIFO holds
        f = got[0]
        return lat, f & 1, f >> 1 & 1, got[1:3]

    rows = {}
    for mode, change, want_z, want_c in ((0, "a", 0, 0), (0, "b", 0, 1), (0, "ab", 0, 1),
                                         (1, "a", 1, 0), (1, "b", 1, 1)):
        lats = []
        for d in range(40, 48):
            lat, z, c, _ = await case(mode, change, d)
            assert (z, c) == (want_z, want_c), (mode, change, d, z, c)
            lats.append(lat)
        rows[(mode, change)] = lats
    ref = []
    for d in range(40, 48):
        lat, _, _, _ = await case(3, "a", d)
        ref.append(lat)
    lat, z, c, _ = await case(0, "", 0)                  # nothing changes: timeout
    timeout = lat
    lat2, z2, c2, (r1, r2) = await case(2, "b", 44, frz_reads=True)
    dut._log.info(f"ISA2 waitp2 latency in clocks per phase {rows}, waitp {ref}; "
                  f"timeout after {timeout} clocks Z {z} C {c}; frz reads {r1} {r2} C {c2}")
    for k, lats in rows.items():
        assert lats == ref, (k, lats, ref)
    assert (z, c) == (1, 0) and 200 * TICK <= timeout <= 200 * TICK + 12 * TICK, (z, c, timeout)
    assert c2 == 1 and r1 == r2 and r1 > 0, (c2, r1, r2)


# ---------------------------------------------------------------- 1024-word program (int5 C)
SEGMENTS = """
        ldi r0, 1
        lcall fsub          ; segment 1, ret comes back with a 10-bit address
        txb r0              ; 2
        ldi r1, 2
        jmp fentry          ; assembled as ljmp: the other segment
back:   txb r1              ; 0x13
        ldi r2, 0x5A
        ldi r3, 0x80
        stx r2, 1:[r3]      ; shared SRAM byte 0x180
        ldi r2, 0xA5
        ldi r3, 0xFF
        stx r2, 3:[r3]      ; byte 0x3FF, the last one
        ldi r3, 0x80
        ldx r4, 1:[r3]
        txb r4              ; 0x5A
        ldi r3, 0xFF
        ldx r5, 3:[r3]
        txb r5              ; 0xA5
        ldi r2, 0x3C
        ldi r3, 0x05
        stx r2, 2:[r3]      ; byte 0x205 = frame buffer byte 5 = ld/st 0x25
        ld r6, 0x25
        txb r6              ; 0x3C
        ldi r6, 0x77
        st r6, 0x10         ; data memory byte 16 = shared SRAM byte 0x010
        ldi r3, 0x10
        ldx r7, 0:[r3]
        txb r7              ; 0x77
        ljmp wrapper
done:   halt
.org 512
fsub:   addi r0, 1
        ret
fentry: addi r1, 1          ; Z = 0
        jz back             ; not taken: the opposite branch over an ljmp
        ldi r4, 3
loop1:  djnz r4, loop1      ; djnz stays in segment 1
        addi r1, 0x10       ; only on the path through segment 1: r1 = 0x13
        ldi r5, 1
        jtab r5             ; word after jtab + 1, in segment 1
        jmp bad
        jmp back            ; assembled as ljmp
bad:    ldi r1, 0xEE
        jmp back
wrapper: ldi r0, 0x99
        ljmp last
.org 1023
last:   txb r0              ; 0x99, then the PC wraps to word 512 of segment 1
"""


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_segments_ljmp_ldx(dut):
    """Branch int5, 1024-word program: lcall/ret across the segments, jmp to the other
    segment (ljmp), a conditional branch there not taken (the opposite branch over an
    ljmp), djnz and jtab inside segment 1, ldx/stx at the first and last pages of the
    shared SRAM and their overlap with ld/st (data memory, frame buffer), and the PC
    wrapping from word 1023 to word 512 (it stays in its segment, as 511 to 0 before)."""
    b = await start(dut)
    words, labels = assemble(SEGMENTS)
    assert len(words) == 1024 and labels["fsub"] == 512 and labels["last"] == 1023
    await b.run_program(text=SEGMENTS, harts=1)
    # After word 1023 the PC wraps to word 512 (fsub), whose ret returns to word 2, the
    # return address of the first lcall: r0 = 0x99 + 1 is sent next, and the loop goes on.
    got = await b.recv(8)
    assert got == [2, 0x13, 0x5A, 0xA5, 0x3C, 0x77, 0x99, 0x9A], [hex(x) for x in got]


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_start1_and_status_bit9(dut):
    """START1 with two bytes takes bits 9:8 from the first (bit 8 alone before, so the old
    form means the same) and STATUS byte 6 shows bit 9 of both PCs (bits 3, 2)."""
    b = await start(dut)
    text = "        halt\n.org 600\nhart1:  ldi r0, 7\n        txb r0\n        halt\n"
    words, labels = assemble(text)
    assert labels["hart1"] == 600
    await b.run_program(text=text, harts=3)
    assert await b.recv(1) == [7]
    st = (await b.xfer([0x03] + [0] * 7))[1:]
    pc0 = st[1] | (st[6] & 1) << 8 | (st[6] >> 2 & 1) << 9
    pc1 = st[2] | (st[6] >> 1 & 1) << 8 | (st[6] >> 3 & 1) << 9
    assert pc0 == 0 and pc1 == 602, (pc0, pc1, [hex(x) for x in st])
