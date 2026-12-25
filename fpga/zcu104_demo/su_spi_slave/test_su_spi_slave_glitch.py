# 보드의 SPI device 오류 꼴을 sim 에서 찾는 시험: MISO 가 바뀔 때 SCK 를 잠깐 내리는 크로스토크 모형과, 전송 도중 CS 를 잠깐 올리는 모형
"""Two models of a disturbed line, on the bench and firmware of test_su_spi_slave.py.

1. Crosstalk from MISO onto SCK: whenever the chip's MISO changes while SCK is high, the
   bench pulls SCK low for GLITCH ps. With `early` at 9 MHz the next bit comes 62 to 80 ns
   after the rising edge, after the falling edge at 55.6 ns, so SCK is low then and almost
   no glitch happens; without `early`, and with `early` at 18 MHz, MISO changes 6 to 24 ns
   after a rising edge, while SCK is high.
2. A short high pulse on CS at the falling edge of SCK in byte 13, as the ILA saw once on the
   board (one sample, 20 ns).

Results are printed as 'GLITCH ...' lines; the asserts hold what was measured on 2026-11-22.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, Timer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_su_spi_slave as t  # noqa: E402


async def sck_dips(b, g_ps, count):
    while True:
        await Edge(b.line(t.MISO))
        if b.out >> t.SCK & 1 and b.oe >> t.SCK & 1:
            b.drive(t.SCK, 0)
            await Timer(g_ps, unit="ps")
            b.drive(t.SCK, 1)
            count[0] += 1


async def cs_pulse(b, at_fall, w_ps):
    n = 0
    while True:
        await Edge(b.line(t.SCK))
        if b.level(t.SCK) == 0:
            n += 1
            if n == at_fall:
                b.drive(t.CS, 1)
                await Timer(w_ps, unit="ps")
                b.drive(t.CS, 0)
                return


async def frame(dut, clkc, half_ps, dip_ps=0, cs_at=0, cs_ps=0):
    b = t.Bench(dut)
    await b.start()
    b.drive(t.CS, 1)
    b.drive(t.SCK, 1)
    b.drive(t.MOSI, 1)
    with open(os.path.join(HERE, "su_spi_slave.pe"), encoding="utf8") as f:
        text = f.read()
    await b.xfer([0x01, 0])
    await b.xfer([t.DATA_W, 0x00, clkc, 0, 0, 32])
    await b.xfer([t.DATA_W, 0xA0] + t.FROM_CHIP)
    await b.xfer([t.SU_OWN, 0])
    await b.run_program(text=text)
    await ClockCycles(dut.clk, 200)
    count = [0]
    tasks = []
    if dip_ps:
        tasks.append(cocotb.start_soon(sck_dips(b, dip_ps, count)))
    if cs_ps:
        tasks.append(cocotb.start_soon(cs_pulse(b, cs_at, cs_ps)))
    m = t.G474Master(b, half_ps)
    got = await m.xfer(t.FROM_G474)
    for x in tasks:
        x.cancel()
    await ClockCycles(dut.clk, 200)
    st = await b.status()
    rx = (await b.xfer([t.DATA_R, 0xC0] + [0] * 32))[2:]
    mosi_ok, miso_ok = rx == t.FROM_G474, got == t.FROM_CHIP
    dut._log.info(f"GLITCH CLKC {clkc:02x} SCK {1e6 / (2 * half_ps):.0f} MHz, SCK dip {dip_ps / 1000:.0f} ns "
                  f"({count[0]} dips), CS pulse {cs_ps / 1000:.0f} ns at fall {cs_at}: halted {bool(st[0] & 0x40)}, "
                  f"MOSI {'right' if mosi_ok else 'WRONG ' + ' '.join('%02x' % v for v in rx)}, "
                  f"MISO {'right' if miso_ok else 'WRONG'}")
    return mosi_ok, miso_ok, count[0]


@cocotb.test(timeout_time=300, timeout_unit="ms")
async def test_sck_dips_on_miso_edges(dut):
    """SCK pulled low for 4 to 25 ns at each MISO change while SCK is high."""
    res = {}
    for clkc, half, name in ((0xF0, 55556, "9e"), (0xD0, 55556, "9s"), (0xF0, 27778, "18e")):
        for g in (0, 4000, 8000, 12000, 16000, 25000):
            res[(name, g)] = await frame(dut, clkc, half, dip_ps=g)
    # 9 MHz early: MISO changes while SCK is low, so (almost) no dip: both directions right up to 16 ns
    assert all(res[("9e", g)][:2] == (True, True) for g in (0, 4000, 8000, 12000, 16000))
    assert all(res[("9e", g)][2] <= 5 for g in (4000, 8000, 12000, 16000))
    # without early and at 18 MHz a dip follows nearly every MISO change; one longer than a
    # chip clock (25 ns) always breaks MOSI, at 18 MHz from 8 ns on
    assert all(res[(n, g)][2] > 50 for n in ("9s", "18e") for g in (4000, 8000))
    assert not res[("9s", 25000)][0] and not res[("18e", 25000)][0]
    assert all(not res[("18e", g)][0] for g in (8000, 12000, 16000))
    # and with no dip MOSI is right in every setting (MISO only at 9 MHz early)
    assert all(res[(n, 0)][0] for n in ("9e", "9s", "18e"))


@cocotb.test(timeout_time=300, timeout_unit="ms")
async def test_cs_pulse_in_a_transfer(dut):
    """CS high for 8, 20 or 30 ns at the falling SCK edge 100, 101, 103 or 104 (byte 13)."""
    res = {}
    for fall in (100, 101, 103, 104):
        for w in (8000, 20000, 30000):
            res[(fall, w)] = await frame(dut, 0xF0, 55556, cs_at=fall, cs_ps=w)
    # a pulse the synchronizer takes restarts the bit counters: both directions wrong from there
    assert all(res[(f, w)][:2] == (False, False) for f in (100, 101, 103, 104) for w in (20000, 30000))
    assert any(res[(f, 8000)][:2] == (True, True) for f in (100, 101, 103, 104))
    # no case gives the board's other failure (MOSI right, one MISO byte left out)
    assert not any(r[0] and not r[1] for r in res.values())
