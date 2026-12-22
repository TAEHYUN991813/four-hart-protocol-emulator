# 칩에 넣은 SRAM 자가 시험(MBIST)을 host SPI 명령 0x48, 0x49 로 매크로 다섯 개에 실행하고 결과 byte, 거부 조건, 기능 포트 복귀, 결함 검출을 확인하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""MBIST in the chip (src/pe_mbist.v in src/project.v, docs/mbist.md).

Host commands: 0x48 MBIST (one byte cfg = {0 x3, alg, allbg, macro[2:0]}, then the result
bytes) and 0x49 MBIST_R (result bytes 0 to 11, auto increment). Macro numbers: 0 core 0
program (u_prog, 1024 words), 1 core 0 shared SRAM (u_shm, 512), 2 capture SRAM (u_capmem,
512), 3 core 1 program (u_prog1, 1024), 4 core 1 shared SRAM (u_shm1, 512).

- test_all_macros_pass: March C- and March SS with five backgrounds on every macro, the
  result bytes and the clock count of each run, on the pins only.
- test_refused_while_a_hart_runs: with any one run bit set MBIST does not start.
- test_run_blocks_start_and_writes: while a test runs CTRL keeps the run bits 0, PROG_W and
  DATA_W are dropped (wdrop) and a second MBIST is ignored.
- test_soft_reset_during_run: a soft reset neither stops a run nor clears its result; the
  chip reset does.
- test_firmware_after_mbist: after a run on every macro the firmware of test.py runs again
  on both cores, with ld/st, the host data commands and a capture.
- test_datasheet_rule_at_the_macros (RTL only): the datasheet rule around A_BIST_EN at the
  pins of the five macros, with the functional side busy where the chip allows it.
- test_fault_is_found (RTL only): a stuck cell in the macro model is reported with its
  address and bit.
"""
import os

import cocotb
from cocotb.triggers import ClockCycles, RisingEdge, Timer
from late_check import no_late_at_end

from test import Bench, assemble

GL = os.environ.get("GATES") == "yes"

MBIST, MBIST_R = 0x48, 0x49
WORDS = [1024, 512, 512, 1024, 512]
OPS = {0: 10, 1: 22}           # operations per word: March C-, March SS
NAMES = ["core 0 program", "core 0 shared", "capture", "core 1 program", "core 1 shared"]
# The macro instances below tb.user_project, in macro number order (RTL only).
PATHS = ["u_prog.u_sram", "u_shm.u_sram.u_sram", "u_capmem.u_sram", "u_prog1.u_sram", "u_shm1.u_sram.u_sram"]
SPIN = "loop: jmp loop\n"
FILL = 140                     # clocks of the shared SRAM zero fill after reset, with margin


def cfg(mac, alg=0, allbg=False):
    return (alg << 4) | (int(allbg) << 3) | mac


def decode(b):
    return {
        "busy": b[0] >> 7, "done": (b[0] >> 6) & 1, "fail": (b[0] >> 5) & 1,
        "alg": (b[0] >> 4) & 1, "allbg": (b[0] >> 3) & 1, "mac": b[0] & 7,
        "count": (b[1] << 8) | b[2], "el": b[3] >> 5, "op": (b[3] >> 2) & 7,
        "addr": ((b[3] & 3) << 8) | b[4], "syn": (b[5] << 8) | b[6], "bg": b[7] >> 5,
        "bit": b[7] & 15, "cycles": ((b[8] & 3) << 16) | (b[9] << 8) | b[10], "id": b[11],
    }


async def result(b, n=12):
    return (await b.xfer([MBIST_R] + [0] * n))[1:]


async def wait_done(b, clocks):
    """Poll MBIST_R until the run has ended; clocks is the length of the run."""
    for _ in range(clocks // 1500 + 20):
        r = await result(b)
        if not r[0] & 0x80:
            return r
    raise AssertionError(f"MBIST still busy: {r}")


async def mbist(b, mac, alg=0, allbg=False):
    """Start a run and return its result bytes; the start must be taken."""
    c = cfg(mac, alg, allbg)
    rx = await b.xfer([MBIST, c, 0])
    assert rx[2] == 0x80 | c, f"MBIST {c:#04x} not started: first result byte {rx[2]:#04x}"
    return await wait_done(b, OPS[alg] * WORDS[mac] * (5 if allbg else 1))


def expect_pass(r, mac, alg, allbg):
    bg = 5 if allbg else 1
    want = [0x40 | cfg(mac, alg, allbg), 0, 0, 0, 0, 0, 0, 0]
    assert r[:8] == want, f"macro {mac} ({NAMES[mac]}) alg {alg}: {decode(r)}"
    d = decode(r)
    assert d["cycles"] == 4 + OPS[alg] * WORDS[mac] * bg, f"macro {mac} alg {alg}: {d['cycles']} clocks"
    assert d["id"] == 0x4D


async def contents(b, mac):
    """Two words of a macro as the host reads them through the functional port: the
    program words 0 and 1, bytes 0xA0 to 0xA3 of the data memory, or entries 0 and 511 of
    the capture SRAM (the deep read of CAP_R)."""
    if mac in (0, 3):
        return (await b.xfer([0x11 if mac == 0 else 0x15, 0] + [0] * 4))[2:]
    if mac in (1, 4):
        return (await b.xfer([0x13 if mac == 1 else 0x17, 0xA0] + [0] * 4))[2:]
    return (await b.xfer([0x32, 0x80, 0, 0, 0]))[3:] + (await b.xfer([0x32, 0x81, 0xFF, 0, 0]))[3:]


async def flag_wdrop(b):
    return ((await b.xfer([0x03] + [0] * 7))[7] >> 4) & 1


async def status0(b, cmd=0x03):
    return (await b.xfer([cmd, 0]))[1]


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_all_macros_pass(dut):
    """Every macro, both algorithms, five backgrounds: pass, no failing read, the clock
    count of the formula, and the macro then holds the last background (0x00FF) in the
    words the host reads through the functional port, so the run did write that macro;
    bytes 12 to 15 are 0 and the index wraps to byte 0."""
    b = Bench(dut)
    await b.start()
    r = await result(b, 17)
    assert r[:12] == [0] * 11 + [0x4D] and r[12:16] == [0] * 4 and r[16] == r[0], f"after reset: {r}"
    await ClockCycles(dut.clk, FILL)
    # Known words first, so that a run that never reaches its macro is seen in the contents.
    await b.xfer([0x10, 0, 0x12, 0x34, 0x56, 0x78])
    await b.xfer([0x14, 0, 0x9A, 0xBC, 0xDE, 0xF0])
    await b.xfer([0x12, 0xA0, 0x11, 0x22, 0x33, 0x44])
    await b.xfer([0x16, 0xA0, 0x55, 0x66, 0x77, 0x88])
    assert await contents(b, 0) == [0x12, 0x34, 0x56, 0x78] and await contents(b, 3) == [0x9A, 0xBC, 0xDE, 0xF0]
    assert await contents(b, 1) == [0x11, 0x22, 0x33, 0x44] and await contents(b, 4) == [0x55, 0x66, 0x77, 0x88]
    total = 0
    for mac in range(5):
        for alg in (0, 1):
            r = await mbist(b, mac, alg, True)
            expect_pass(r, mac, alg, True)
            total += decode(r)["cycles"]
            assert await contents(b, mac) == [0x00, 0xFF, 0x00, 0xFF], f"macro {mac} after the run: {await contents(b, mac)}"
            dut._log.info(f"MBIST macro {mac} ({NAMES[mac]}) alg {alg} 5 bg: pass, {decode(r)['cycles']} clocks")
    r = await result(b, 29)
    assert r[12:16] == [0] * 4 and r[16:28] == r[:12] and r[28:] == [0], f"index wrap: {r}"
    dut._log.info(f"MBIST all macros, both algorithms, 5 backgrounds: {total} clocks")
    assert total == 4 * 10 + (10 + 22) * 5 * sum(WORDS)


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_refused_while_a_hart_runs(dut):
    """With any one run bit of CTRL set the MBIST command starts nothing: not busy, not
    done, the program keeps running and its memory keeps its words. With the run bits
    cleared the same command starts."""
    b = Bench(dut)
    await b.start()
    await ClockCycles(dut.clk, FILL)
    words, _ = assemble(SPIN)
    await b.xfer([0x10, 0] + [x for w in words for x in (w >> 8, w & 0xFF)])
    await b.xfer([0x14, 0] + [x for w in words for x in (w >> 8, w & 0xFF)])
    for bit in (0x01, 0x02, 0x08, 0x10):
        await b.xfer([0x01, 4])
        await b.xfer([0x01, bit])
        await ClockCycles(dut.clk, 20)
        for mac in range(5):
            rx = await b.xfer([MBIST, cfg(mac), 0])
            assert rx[2] == 0x00, f"run bit {bit:#04x}: MBIST of macro {mac} answered {rx[2]:#04x}"
        r = await result(b)
        assert r == [0] * 11 + [0x4D], f"run bit {bit:#04x}: {r}"
        st = await status0(b, 0x03 if bit < 8 else 0x05)
        want = {0x01: 0x10, 0x02: 0x20, 0x08: 0x10, 0x10: 0x20}[bit]
        assert st & 0x30 == want, f"run bit {bit:#04x}: STATUS flags {st:#04x}"
        await b.xfer([0x01, 0])
        assert (await b.xfer([0x11, 0, 0, 0]))[2:] == [words[0] >> 8, words[0] & 0xFF], "core 0 program changed"
        assert (await b.xfer([0x15, 0, 0, 0]))[2:] == [words[0] >> 8, words[0] & 0xFF], "core 1 program changed"
    r = await mbist(b, 0)
    expect_pass(r, 0, 0, False)
    # The run destroyed the program: March C- with the solid background leaves zeros.
    assert (await b.xfer([0x11, 0, 0, 0, 0, 0]))[2:] == [0, 0, 0, 0]
    assert (await b.xfer([0x15, 0, 0, 0]))[2:] == [words[0] >> 8, words[0] & 0xFF], "MBIST of macro 0 changed core 1"


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_run_blocks_start_and_writes(dut):
    """While a test runs: CTRL with run bits leaves them 0, PROG_W and DATA_W of either
    core are dropped and set wdrop, a second MBIST command is ignored. After the run the
    same commands work."""
    b = Bench(dut)
    await b.start()
    await ClockCycles(dut.clk, FILL)
    await b.xfer([0x14, 0, 0x12, 0x34])
    await b.xfer([0x12, 0xA0, 0x5A])
    assert await flag_wdrop(b) == 0
    c = cfg(0, 1, True)                           # 112,644 clocks: room for the commands below
    rx = await b.xfer([MBIST, c, 0])
    assert rx[2] == 0x80 | c
    await b.xfer([0x01, 0x1B])                    # all four run bits
    assert await status0(b) & 0x30 == 0 and await status0(b, 0x05) & 0x30 == 0, "a hart started during MBIST"
    assert await flag_wdrop(b) == 0
    await b.xfer([0x14, 0, 0xDE, 0xAD])           # core 1 program: not the macro under test
    assert await flag_wdrop(b) == 1, "PROG_W during MBIST: no wdrop"
    await b.xfer([0x01, 4])
    assert await flag_wdrop(b) == 0
    await b.xfer([0x12, 0xA0, 0x77])
    assert await flag_wdrop(b) == 1, "DATA_W during MBIST: no wdrop"
    rx = await b.xfer([MBIST, cfg(2), 0])         # ignored: the first run goes on
    assert rx[2] == 0x80 | c, f"second MBIST during a run: {rx[2]:#04x}"
    r = await result(b)
    assert r[0] == 0x80 | c, f"still the first run: {r}"
    r = await wait_done(b, 22 * 1024 * 5)
    expect_pass(r, 0, 1, True)
    assert (await b.xfer([0x15, 0, 0, 0]))[2:] == [0x12, 0x34], "the dropped PROG_W changed core 1"
    assert (await b.xfer([0x13, 0xA0, 0]))[2:] == [0x5A], "the dropped DATA_W changed the data memory"
    await b.xfer([0x01, 4])
    await b.xfer([0x14, 0, 0xDE, 0xAD])
    await b.xfer([0x12, 0xA0, 0x77])
    assert await flag_wdrop(b) == 0
    assert (await b.xfer([0x15, 0, 0, 0]))[2:] == [0xDE, 0xAD]
    assert (await b.xfer([0x13, 0xA0, 0]))[2:] == [0x77]
    await b.run_program(text=SPIN)
    assert await status0(b) & 0x30 == 0x10, "CTRL after the run"
    await b.xfer([0x01, 0])


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_soft_reset_during_run(dut):
    """A soft reset (CTRL bit 2) while a test runs does not stop it or change its length,
    and the result stays readable after more soft resets; the chip reset clears it."""
    b = Bench(dut)
    await b.start()
    await ClockCycles(dut.clk, FILL)
    for mac in (1, 0, 2):
        c = cfg(mac, 1, True)
        rx = await b.xfer([MBIST, c, 0])
        assert rx[2] == 0x80 | c
        for _ in range(3):
            await b.xfer([0x01, 4])
            assert (await result(b))[0] == 0x80 | c, f"macro {mac}: the soft reset stopped the run"
            await ClockCycles(dut.clk, 700)
        r = await wait_done(b, 22 * WORDS[mac] * 5)
        expect_pass(r, mac, 1, True)
        await b.xfer([0x01, 4])
        assert await result(b) == r, "the soft reset changed the result bytes"
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)
    assert await result(b) == [0] * 11 + [0x4D], "result after the chip reset"


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_firmware_after_mbist(dut):
    """After a run on every macro the functional ports work as before: the ALU and ld/st
    programs of test.py on core 0, a program on core 1 with its data memory, the host data
    commands, and a capture read back from the capture SRAM. The host read-ahead word of
    the shared SRAM, read before the test, is not returned after it."""
    b = Bench(dut)
    await b.start()
    await ClockCycles(dut.clk, FILL)
    # A word of each shared SRAM the host has read ahead (DATA_R of 0xA0 reads 0xA2 ahead).
    for w, r in ((0x12, 0x13), (0x16, 0x17)):
        await b.xfer([w, 0xA0, 0x11, 0x22, 0x55, 0x66])
        assert (await b.xfer([r, 0xA0, 0, 0]))[2:] == [0x11, 0x22]
    for mac in range(5):
        expect_pass(await mbist(b, mac, 1, False), mac, 1, False)
        expect_pass(await mbist(b, mac, 0, False), mac, 0, False)
    # The solid background leaves zeros in the tested macro.
    for r in (0x13, 0x17):
        assert (await b.xfer([r, 0xA2, 0, 0]))[2:] == [0, 0], "shared SRAM word read ahead before MBIST came back"
        assert (await b.xfer([r, 0xA0, 0, 0]))[2:] == [0, 0]
    assert (await b.xfer([0x11, 0] + [0] * 4))[2:] == [0] * 4
    assert (await b.xfer([0x15, 0] + [0] * 4))[2:] == [0] * 4

    await b.run_program(text="""
        ldi r0, 200
        addi r0, 100        ; 44 with carry
        jnc bad
        txb r0
        ldi r1, 0x0F
        ldi r2, 0xF3
        and r2, r1          ; 03
        txb r2
        shl r2              ; 06
        xor r2, r1          ; 09
        txb r2
        ldi r3, 5
        ldi r4, 0
loop:   addi r4, 3
        djnz r3, loop       ; 15
        txb r4
        call sub1
        txb r5
        halt
sub1:   ldi r5, 0x77
        ret
bad:    ldi r0, 0xEE
        txb r0
        halt
    """)
    assert await b.recv(5) == [44, 3, 9, 15, 0x77]
    await b.run_program(text="""
        .equ BUF, 4
        ldi r0, 0x11
        st r0, BUF
        ldi r1, 5
        ldi r0, 0x22
        st r0, [r1]
        ld r2, BUF
        txb r2
        ld r3, 5
        txb r3
        ld r4, 0x40         ; frame buffer area, zero after the solid background
        txb r4
        halt
""")
    assert await b.recv(3) == [0x11, 0x22, 0x00]
    assert (await b.xfer([0x13, 4, 0, 0]))[2:] == [0x11, 0x22]
    await b.xfer([0x01, 0])

    # Core 1: program, FIFOs, data memory.
    w1, _ = assemble("""
        rxb r0
        addi r0, 1
        txb r0
        ld r1, 0x05
        txb r1
        ldi r2, 0x77
        st r2, 0x06
        halt
""")
    await b.xfer([0x14, 0] + [x for w in w1 for x in (w >> 8, w & 0xFF)])
    await b.xfer([0x04, 0])
    await b.xfer([0x16, 0x05, 0x5C])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 0x08])
    await b.xfer([0x22, 0x41])
    got = []
    for _ in range(200):
        n = (await b.xfer([0x05, 0, 0, 0, 0]))[4] & 7
        if n:
            got += (await b.xfer([0x23] + [0] * n))[1:]
        if len(got) >= 2:
            break
        await ClockCycles(dut.clk, 50)
    assert got == [0x42, 0x5C], got
    await ClockCycles(dut.clk, 60)
    assert (await b.xfer([0x17, 0x05, 0, 0]))[2:] == [0x5C, 0x77]
    await b.xfer([0x01, 0])

    # Capture: the entries are written to and read from the capture SRAM.
    await b.xfer([0x30, 0x03, 2])
    await b.xfer([0x31])
    b.drive(0, 0)
    await ClockCycles(dut.clk, 80)
    b.drive(1, 0)
    await ClockCycles(dut.clk, 40)
    b.drive(0, 1)
    await ClockCycles(dut.clk, 10)
    assert (await b.status())[4] == 3
    rx = (await b.xfer([0x32, 0] + [0] * 6))[2:]
    assert [rx[0] & 3, rx[2] & 3, rx[4] & 3] == [0b10, 0b00, 0b01] and rx[3] == 20 and rx[5] == 10, rx
    await b.xfer([0x33])
    b.drive(0, None)
    b.drive(1, None)


def macro(dut, mac):
    h = dut.user_project
    for name in PATHS[mac].split("."):
        h = getattr(h, name)
    return h


def bit(sig):
    v = sig.value
    return int(v) if v.is_resolvable else 0


async def rule_monitor(dut, st):
    """At every rising clock edge, what the five macros see at that edge. Datasheet: one
    cycle before and after A_BIST_EN changes there is no operation on either port."""
    ms = [macro(dut, k) for k in range(5)]
    shm = {1: dut.user_project.u_shm, 4: dut.user_project.u_shm1}
    en_p = [0] * 5
    op_p = [0] * 5
    while True:
        await RisingEdge(dut.clk)
        ens = 0
        for k, m in enumerate(ms):
            en = bit(m.A_BIST_EN)
            men = bit(m.A_MEN)
            bmen = bit(m.A_BIST_MEN)
            op = men or (en and bmen)
            if en != en_p[k]:
                st["changes"][k] += 1
                if op or op_p[k]:
                    st["rule"] += 1
            if en and men:
                st["rule"] += 1                    # the functional port is not held during the test
            if k in shm and bit(shm[k].s_men) and bit(shm[k].bist_hold):
                st["held"][k] += 1                 # a functional request met the hold
            ens += en
            st["en"][k] += en
            en_p[k], op_p[k] = en, op
        if ens > 1:
            st["rule"] += 1


@cocotb.test(skip=GL, timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_datasheet_rule_at_the_macros(dut):
    """No macro has A_BIST_EN before the first MBIST command. In a run only the selected
    macro gets A_BIST_EN, for the clocks of the run, and no operation reaches a macro in
    the clock before or after A_BIST_EN changes. The program and capture macros read in
    every clock otherwise; for the shared SRAMs a host DATA_R is held open over the end of
    the run, so the read-ahead asks for the macro in every held clock."""
    b = Bench(dut)
    await b.start()
    st = {"rule": 0, "changes": [0] * 5, "en": [0] * 5, "held": [0] * 5}
    cocotb.start_soon(rule_monitor(dut, st))
    await ClockCycles(dut.clk, FILL)
    await b.xfer([0x10, 0, 0x12, 0x34])
    await b.xfer([0x13, 0xA0, 0, 0])
    # One DATA_R of core 1 as well. The bytes a held DATA_R shifts out during a run are the
    # macro's A_DOUT, the last word it read (not checked here); a behavioural macro that was
    # never read gives X there, and run alone, before any other test read u_shm1, this test
    # stopped on that X in Bench.xfer at macro 4.
    await b.xfer([0x17, 0xA0, 0, 0])
    await b.xfer([0x30, 0x03, 2])
    assert st["en"] == [0] * 5 and st["changes"] == [0] * 5, f"A_BIST_EN before MBIST: {st}"
    assert int(dut.user_project.mb_hold.value) == 0
    for mac in range(5):
        c = cfg(mac)
        rx = await b.xfer([MBIST, c, 0])
        assert rx[2] == 0x80 | c
        if mac in (1, 4):
            # DATA_R of the tested shared SRAM, open until after the run.
            cmd = 0x13 if mac == 1 else 0x17
            await b.xfer([cmd, 0xA0] + [0] * 48)
            assert st["held"][mac] > 100, f"macro {mac}: no functional request during the hold: {st}"
        expect_pass(await wait_done(b, 10 * WORDS[mac]), mac, 0, False)
        want_en = [0] * 5
        want_en[mac] = 10 * WORDS[mac] + 2        # enter, the operations, leave
        assert st["en"] == want_en, f"macro {mac}: A_BIST_EN clocks {st['en']}"
        assert st["changes"][mac] == 2, st
        st["en"] = [0] * 5
        st["changes"] = [0] * 5
    assert st["rule"] == 0, f"{st['rule']} violations of the A_BIST_EN rule: {st}"
    dut._log.info(f"datasheet rule: 0 violations, held functional requests {st['held']}")


async def stuck_at_0(dut, mac, word, b_):
    """Cell (word, bit) of a macro's behavioural model cannot hold 1: cleared after every
    clock edge, before the next one reads it."""
    cell = macro(dut, mac).i_SRAM_1P_behavioral_bm_bist.memory[word]
    while True:
        await RisingEdge(dut.clk)
        await Timer(2, unit="ns")
        v = cell.value
        if v.is_resolvable and (int(v) >> b_) & 1:
            cell.value = int(v) & ~(1 << b_)


@cocotb.test(skip=GL, timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_fault_is_found(dut):
    """A cell stuck at 0 in each macro in turn: the run of that macro fails with the
    cell's address and bit (March C-: element 2, the first read of 1; two failing reads),
    the other macros pass, and with the fault removed the macro passes again."""
    b = Bench(dut)
    await b.start()
    await ClockCycles(dut.clk, FILL)
    for mac, word, b_ in ((0, 1023, 15), (1, 300, 5), (2, 0, 0), (3, 900, 8), (4, 511, 12)):
        task = cocotb.start_soon(stuck_at_0(dut, mac, word, b_))
        r = await mbist(b, mac)
        d = decode(r)
        dut._log.info(f"stuck-at-0 macro {mac} word {word} bit {b_}: {d}")
        assert d["fail"] == 1 and d["done"] == 1 and d["mac"] == mac, d
        assert (d["count"], d["el"], d["op"], d["addr"], d["syn"], d["bg"], d["bit"]) == \
            (2, 2, 0, word, 1 << b_, 0, b_), d
        assert d["cycles"] == 4 + 10 * WORDS[mac]
        other = (mac + 1) % 5
        expect_pass(await mbist(b, other), other, 0, False)
        task.cancel()
        expect_pass(await mbist(b, mac), mac, 0, False)
