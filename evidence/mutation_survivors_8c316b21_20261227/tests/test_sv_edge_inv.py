# EDGE 의 inv 비트(보는 lane 을 뒤집어 읽음)를 켜고 뒤집힌 파형과 그대로인 파형을 받아, 읽은 바이트를 보낸 비트에서 계산한 값과 견주는 시험
# SPDX-License-Identifier: Apache-2.0
"""docs/pblock.md, page 1, EDGE: "inv (the watched lane is read inverted)"; for emode 3 the bit is the
lane's level "(inv applies)". With inv 1 a line that carries the inverted waveform must give the
bytes that were sent, and a line that carries the waveform itself their complement.

The bench drives P4 with frames that start at different phases of the clock (so the edges fall
before the rising and before the falling sample), first inverted (idle low), then not (idle
high). The firmware reads all words into data memory in one run.

- test_edge_inv_manchester: EDGE emode 2, a Manchester waveform with a half bit of 60 ns.
- test_edge_inv_nrz: EDGE emode 3, NRZ with 80 ns a bit.
- test_edge_inv_interval_sum: EDGE emode 1, the sum of eight edge intervals does not depend on inv.
Run: make COCOTB_TEST_MODULES=test_sv_edge_inv"""
import cocotb
from cocotb.triggers import ClockCycles, RisingEdge, Timer
from late_check import no_late_at_end

from test import Bench, CLK_PS
from test_su_chip import GL, mem, start_fw
from test_su_edge import (DATA, HALF_BIT_PS, INTERVALS, SYNC_BITS, cumulative, drive_edges,
                          manchester_edges, page1)

LANE = 4
PHASES = (0, 3, 9, 13, 18)
INV = 0x20
NRZ_DATA = [0x3C, 0xA5, 0x96, 0x69, 0x5A]       # runs of at most 4 bits (ENDGAP is 5 bits)
# data memory for ld/st: 0xA0 to 0xFF
READ = """
        ldi r4, 0xA0
        ldi r5, {n}
rd:     pbread r1, RXD
        st r1, [r4]
        addi r4, 1
        st r4, 0x00             ; how far it got: 0xA0 + the words read
        djnz r5, rd
        halt
"""


def nrz_edges(bits, bit_ps, idle=1):
    level, out = idle, []
    for k, v in enumerate(bits):
        if v != level:
            out.append(k * bit_ps)
            level = v
    return level, out


async def frames(dut, fw, edges, end_level, data, what):
    """Send the frame len(PHASES) times inverted, then as often not inverted; compare the words."""
    b = Bench(dut)
    await b.start()
    n = len(data)
    total = 2 * len(PHASES) * n
    b.drive(LANE, 0)
    await start_fw(b, fw + READ.format(n=total))
    await ClockCycles(dut.clk, 300)                     # settings written, unit on
    for invert in (1, 0):
        idle = 1 ^ invert
        b.drive(LANE, idle)
        await Timer(3, "us")
        for ph in PHASES:
            await RisingEdge(dut.clk)
            await Timer(ph * 1000 + 1, "ps")
            await drive_edges(b, LANE, idle, edges)
            await Timer(1500, "ns")                     # quiet: ENDGAP ends the frame
            if end_level ^ invert != idle:
                b.drive(LANE, idle)                     # back to the idle level, a lone edge
                await Timer(1500, "ns")
    n_read = max((await mem(b, 0x00, 1))[0] - 0xA0, 0)
    got = await mem(b, 0xA0, total)
    rows = [got[k:k + n] for k in range(0, len(got), n)]
    want = [data] * len(PHASES) + [[x ^ 0xFF for x in data]] * len(PHASES)
    bad = [(("inverted line", "line as it is")[k // len(PHASES)], PHASES[k % len(PHASES)], [hex(x) for x in g])
           for k, (g, w) in enumerate(zip(rows, want)) if g != w]
    dut._log.info(f"SV INV {what}: inv 1, {len(rows)} frames of {n} bytes sent, {n_read} bytes received "
                  f"(expected {total}), {len(bad)} frames wrong {bad[:3]}")
    assert n_read == total, f"{what} with inv 1: {n_read} bytes received of {total}"
    assert not bad, f"{what} with inv 1: (line, phase ns, bytes read) {bad[:3]}, sent {[hex(x) for x in data]}"


@cocotb.test(timeout_time=20, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_edge_inv_manchester(dut):
    bits = SYNC_BITS + [x >> i & 1 for x in DATA for i in range(8)]
    end, edges = manchester_edges(bits, HALF_BIT_PS)
    fw = page1(edge=0x80 | INV | 2, ecnt=12, midmin=9, midwin=15, endgap=24, rxp=LANE)
    await frames(dut, fw, edges, end, DATA, "Manchester")


@cocotb.test(timeout_time=20, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_edge_inv_nrz(dut):
    bits = [0, 1, 0, 1, 0, 1, 0, 0] + [x >> i & 1 for x in NRZ_DATA for i in range(8)]
    end, edges = nrz_edges(bits, 80_000)
    fw = ("        ldi r0, 8\n        pbwrite DIVI, r0            ; 8 half clocks a bit\n"
          + page1(edge=0xC0 | INV, ecnt=4, endgap=40, rxp=LANE))
    await frames(dut, fw, edges, end, NRZ_DATA, "NRZ")


@cocotb.test(timeout_time=20, timeout_unit="ms", skip=GL)
@no_late_at_end
async def test_edge_inv_interval_sum(dut):
    b = Bench(dut)
    await b.start()
    b.drive(LANE, 1)
    await start_fw(b, page1(edge=0x40 | INV, ecnt=len(INTERVALS), rxp=LANE) + READ.format(n=2))
    await ClockCycles(dut.clk, 300)
    await RisingEdge(dut.clk)
    await Timer(7001, "ps")
    await drive_edges(b, LANE, 1, [200_000] + cumulative(INTERVALS))
    await ClockCycles(dut.clk, 100)
    lo, hi = await mem(b, 0xA0, 2)
    got = (lo | hi << 8) * (CLK_PS // 2) // 1000
    dut._log.info(f"SV INV interval sum: inv 1, measured {got} ns, the bench's edges {sum(INTERVALS)} ns")
    assert got == sum(INTERVALS), got
