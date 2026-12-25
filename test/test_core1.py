# 둘째 코어(hart 2, 3)의 host 명령, peer FIFO, 네 hart 의 wired AND 와 pad 규칙, 공유 레지스터의 코어 0 우선, 두 브리지 동시 동작을 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Core 1 of branch int5 (evidence/docs_record_20261211/int5.md, part A).

- test_core1_host_commands: PROG_W/PROG_R 0x14/0x15, START3 0x04, CTRL bits 3 and 4,
  STATUS2 0x05 (the STATUS layout with the hart fields of core 1, ID 0x51), DATA_W/DATA_R
  0x16/0x17 and FIFO_W/FIFO_R 0x22/0x23 reach core 1 only; core 0's memories and FIFOs
  keep their bytes.
- test_peer_fifo: core 0 sends bytes to core 1 with txp, core 1 adds one and sends them
  back with txp, core 0 hands them to the host; rxp.nb on an empty FIFO sets Z.
- test_four_harts_wired_and: each of the four harts drives one pin pattern; a pin is low
  when any hart drives it low, high when one drives it high and none low, released
  otherwise, and no pad changes its output and enable bits at one edge but from the staged
  state (the pad rule of docs/dual_role.md with four harts, random drives).
  It reads the harts' pad registers in the RTL hierarchy, so it is skipped at gate level
  (GATES=yes); the other four tests judge the pins and host replies only.
- test_shared_regs_core0_wins: harts 0 and 2 write gpo (and pelsel) in the same clock: the
  pins show core 0's value; one clock apart, the later write stays.
- test_two_uart_bridges: core 0 runs firmware/uart.pe on P0/P1 and core 1 the same file
  on P2/P3, each with its own host FIFO, at the same time; both directions of both bridges
  carry their bytes (sampled at the bit centres by the UART model of test.py).
"""
import os
import random

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge
from late_check import no_late_at_end

from test import Bench, assemble, uart_recv, uart_send, CLK_PS

GL = os.environ.get("GATES") == "yes"

PROG_W1, PROG_R1, DATA_W1, DATA_R1, FIFO_W1, FIFO_R1 = 0x14, 0x15, 0x16, 0x17, 0x22, 0x23
START3, STATUS2 = 0x04, 0x05


async def load1(b, words, start3=0):
    data = [PROG_W1, 0]
    for w in words:
        data += [w >> 8, w & 0xFF]
    await b.xfer(data)
    await b.xfer([START3] + ([start3 >> 8, start3 & 0xFF] if start3 > 255 else [start3]))


async def load0(b, words, start1=0):
    data = [0x10, 0]
    for w in words:
        data += [w >> 8, w & 0xFF]
    await b.xfer(data)
    await b.xfer([0x02] + ([start1 >> 8, start1 & 0xFF] if start1 > 255 else [start1]))


async def run(b, harts0=0, harts1=0):
    """Soft reset, then run bits: harts0 for core 0 (CTRL bits 0, 1), harts1 for core 1
    (CTRL bits 3, 4)."""
    await b.xfer([0x01, 4])
    await b.xfer([0x01, harts0 | (harts1 << 3)])


async def status(b, two=False):
    return (await b.xfer([STATUS2 if two else 0x03] + [0] * 8))[1:]


async def recv1(b, n):
    got = []
    for _ in range(400):
        c = (await status(b, True))[3] & 7
        if c:
            got += (await b.xfer([FIFO_R1] + [0] * c))[1:]
        if len(got) >= n:
            return got
        await ClockCycles(b.dut.clk, 50)
    raise AssertionError(f"core 1 sent {got}")


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_core1_host_commands(dut):
    b = Bench(dut)
    await b.start()
    await b.xfer([0x01, 0])
    w0, _ = assemble("ldi r0, 0x11\ntxb r0\nhalt\n")
    text1 = """
        rxb r0          ; from FIFO_W 0x22
        addi r0, 1
        txb r0          ; to FIFO_R 0x23
        ld r1, 0x05     ; DATA_W 0x16 wrote it
        txb r1
        ldi r2, 0x77
        st r2, 0x06     ; DATA_R 0x17 reads it
        halt
.org 700
hart3:  ldi r3, 0x33
        halt
"""
    w1, l1 = assemble(text1)
    await load0(b, w0)
    await load1(b, w1, start3=l1["hart3"])
    assert (await b.xfer([PROG_R1, 0] + [0] * 6))[2:] == [x for w in w1[:3] for x in (w >> 8, w & 0xFF)]
    await b.xfer([0x12, 0x05, 0xEE])          # core 0's data memory
    await b.xfer([DATA_W1, 0x05, 0x5C])        # core 1's
    await run(b, 0, 3)
    await b.xfer([FIFO_W1, 0x41])
    got = await recv1(b, 2)
    assert got == [0x42, 0x5C], got
    await ClockCycles(dut.clk, 40)
    st2 = await status(b, True)
    st0 = await status(b)
    pc2 = st2[1] | (st2[6] & 1) << 8 | (st2[6] >> 2 & 1) << 9
    pc3 = st2[2] | (st2[6] >> 1 & 1) << 8 | (st2[6] >> 3 & 1) << 9
    dut._log.info(f"STATUS2 {[hex(x) for x in st2]} STATUS {[hex(x) for x in st0]}")
    assert st2[0] >> 4 == 0b1111, "harts 2 and 3 halted and running"
    assert st0[0] >> 4 == 0b0000, "harts 0 and 1 stopped"
    assert pc2 == 7 and pc3 == 701 and st2[5] == 0x51 and st0[5] == 0x50, (pc2, pc3)
    assert (await b.xfer([DATA_R1, 0x05, 0, 0]))[2:] == [0x5C, 0x77]
    assert (await b.xfer([0x13, 0x05, 0, 0]))[2:] == [0xEE, 0x00], "core 0 kept its bytes"
    assert st0[3] & 0x77 == 0, "core 0's FIFOs untouched"


@cocotb.test(timeout_time=30, timeout_unit="ms")
@no_late_at_end
async def test_peer_fifo(dut):
    b = Bench(dut)
    await b.start()
    await b.xfer([0x01, 0])
    w0, _ = assemble("""
        rxp.nb r5       ; nothing yet: Z = 1
        jnz bad
        ldi r0, 10
        ldi r1, 5
loop:   txp r0
        addi r0, 10
        djnz r1, loop
        ldi r1, 5
back:   rxp r2
        txb r2
        djnz r1, back
        halt
bad:    ldi r2, 0xEE
        txb r2
        halt
""")
    w1, _ = assemble("""
        ldi r1, 5
loop:   rxp r0
        addi r0, 1
        txp r0
        djnz r1, loop
        halt
""")
    await load0(b, w0)
    await load1(b, w1)
    await run(b, 1, 1)
    got = await b.recv(5)
    assert got == [11, 21, 31, 41, 51], got


@cocotb.test(timeout_time=40, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_four_harts_wired_and(dut):
    """Random drive patterns on P0..P7 from four harts (wrp/woe), applied in lockstep;
    every clock the pads must be the wired AND of the four harts' registers or the staged
    state, and change one bit per edge but (released, 1) -> (driven, 0)."""
    b = Bench(dut)
    await b.start()
    await b.xfer([0x01, 0])
    rng = random.Random(4)
    pats = [[(rng.randrange(256), rng.randrange(256)) for _ in range(12)] for _ in range(4)]

    def prog(p, label=""):
        lines = [f"{label}:" if label else ""]
        for out, oe in p:
            lines += [f"ldi r0, {out}", f"ldi r1, {oe}", "wrp r0", "woe r1", "tset 7", "twait"]
        lines += ["ldi r1, 0", "woe r1", "halt"]
        return "\n".join(lines)

    w0, l0 = assemble(prog(pats[0]) + "\n.org 300\n" + prog(pats[1], "hart1"))
    w1, l1 = assemble(prog(pats[2]) + "\n.org 300\n" + prog(pats[3], "hart1"))
    await load0(b, w0, l0["hart1"])
    await load1(b, w1, l1["hart1"])
    u = dut.user_project
    regs = [(u.u_core.out0_q, u.u_core.oe0_q), (u.u_core.out1_q, u.u_core.oe1_q),
            (u.u_core1.out0_q, u.u_core1.oe0_q), (u.u_core1.out1_q, u.u_core1.oe1_q)]
    await run(b, 3, 3)
    prev = None
    checked = changes = 0
    for _ in range(12 * 7 * 2 * 2 + 40):
        await FallingEdge(dut.clk)
        out, oe = int(dut.uio_out.value), int(dut.uio_oe.value)
        hs = [(int(o.value), int(e.value)) for o, e in regs]
        low = high = woe = 0
        for o, e in hs:
            low |= e & ~o & 0xFF
            high |= e & o
            woe |= e
        wout = high & ~low & 0xFF
        stg = ~oe & out & 0xFF
        assert (oe & ~woe) == 0 and (oe & (out ^ wout)) == 0, (hex(out), hex(oe), hs)
        if prev is not None:
            pout, poe = prev
            pstg = ~poe & pout & 0xFF
            two = (oe ^ poe) & (out ^ pout) & ~(pstg & oe & ~out) & 0xFF
            assert two == 0, f"pads changed both bits: out {pout:#x}->{out:#x} oe {poe:#x}->{oe:#x}"
            changes += bin((oe ^ poe) | (out ^ pout)).count("1")
        prev = (out, oe)
        checked += 1
    dut._log.info(f"{checked} clocks checked, {changes} pad bit changes")
    assert changes > 40


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_shared_regs_core0_wins(dut):
    b = Bench(dut)
    await b.start()
    await b.xfer([0x01, 0])
    # Harts 0 and 2 run the same number of instructions: their gpo land on one edge.
    w0, _ = assemble("ldi r0, 0x15\ngpo r0\ntset 20\ntwait\nldi r0, 0x01\ngpo r0\nhalt\n")
    w1, _ = assemble("ldi r0, 0x2A\ngpo r0\ntset 21\ntwait\nldi r0, 0x3E\ngpo r0\nhalt\n")
    await load0(b, w0)
    await load1(b, w1)
    await run(b, 1, 1)
    await ClockCycles(dut.clk, 20)
    g = int(dut.uo_out.value) >> 2
    assert g == 0x15, f"same clock: core 0 wins, gpo {g:#x}"
    await ClockCycles(dut.clk, 120)
    g = int(dut.uo_out.value) >> 2
    assert g == 0x3E, f"core 1 writes one tick after core 0: its value stays, gpo {g:#x}"


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_two_uart_bridges(dut):
    """firmware/uart.pe on both cores at once: core 0 on P0 (TX) / P1 (RX), core 1 on
    P2 / P3, at 500 kbaud (50 ticks a bit); each host FIFO carries its own bytes."""
    b = Bench(dut)
    await b.start()
    await b.xfer([0x01, 0])
    with open(__import__("os").path.join(__import__("os").path.dirname(__file__), "..", "firmware", "uart.pe")) as f:
        text = f.read()
    w0, l0 = assemble(text)
    w1, l1 = assemble(text, {"TX": 2, "RX": 3})
    await load0(b, w0, l0["hart1"])
    await load1(b, w1, l1["hart1"])
    b.drive(1, 1)
    b.drive(3, 1)
    await run(b, 3, 3)
    bit_ps = 100 * CLK_PS
    msg0, msg1 = list(b"core0"), list(b"CORE1")
    got0, got1 = [], []

    t0 = cocotb.start_soon(_rx_bytes(b, 0, len(msg0), got0, bit_ps))
    t1 = cocotb.start_soon(_rx_bytes(b, 2, len(msg1), got1, bit_ps))
    await b.xfer([0x20] + msg0[:4])
    await b.xfer([FIFO_W1] + msg1[:4])
    await ClockCycles(dut.clk, 2000)
    await b.xfer([0x20] + msg0[4:])
    await b.xfer([FIFO_W1] + msg1[4:])
    s0 = cocotb.start_soon(_tx_bytes(b, 1, list(b"ab"), bit_ps))
    s1 = cocotb.start_soon(_tx_bytes(b, 3, list(b"XY"), bit_ps))
    await t0
    await t1
    await s0
    await s1
    assert got0 == msg0 and got1 == msg1, (got0, got1)
    back0 = await b.recv(2)
    back1 = await recv1(b, 2)
    assert back0 == list(b"ab") and back1 == list(b"XY"), (back0, back1)


async def _rx_bytes(b, pin, n, store, bit_ps):
    for _ in range(n):
        store.append(await uart_recv(b, pin, bit_ps))


async def _tx_bytes(b, pin, data, bit_ps):
    for c in data:
        await uart_send(b, pin, c, bit_ps)
