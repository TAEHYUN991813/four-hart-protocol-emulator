# 예측 발사기 SPI device 펌웨어(spi_device_pel_g474.pe)의 MISO 발사 오프셋을 바꿔 가며 G474 SPI1 master 꼴 bench 가 읽은 값으로 수신 창 양 끝을 찾는 cocotb 예측 시험
"""Prediction of the board sweep: the chip's launcher against SPI1 of an STM32G474 as master.

Bench: the chip bench of test/ (test/tb.v, test.Bench). Pins as the ZCU104 demo wrapper
gives them with PADS bit 18: P0 MOSI in, P1 MISO out, P2 SCK in, P3 CS in. Firmware:
spi_device_pel_g474.pe of this folder, its launch offset `off` (signed clocks) written to
data memory 0x00 before each start.

Master model (G474 SPI1, RM0440): mode 0 (CPOL 0, CPHA 0, as the firmware needs: it
waits for SCK levels and takes SCK low as idle), MSB first, SCK 144 MHz / 2^(BR+1)
not locked to the chip clock; MOSI changes at the SCK fall, MISO is read SETUP_NS before
the SCK rise; CS (a GPIO) falls CS_LEAD_NS before the first edge; the bytes of a transfer
follow back to back. Per offset, as the board does it: load (the launcher starts
unlocked), one 5-byte read to lock it, a pause, then the judged 5-byte read
(0x80 and four dummy bytes: the chip answers 00, then reg0..reg3 = A5 5A C3 3C).

Each offset is classed pass (A5 5A C3 3C), early or late (bits 6..0 of each byte one place
early or late), or mixed (at a window edge); see classify(). Results are printed as
'PEL G474 ...' lines; the window is the run of passing offsets.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer

HERE = os.path.dirname(os.path.abspath(__file__))
TEST = os.path.join(HERE, "..", "..", "..", "test")
sys.path.insert(0, os.path.join(TEST, "..", "tools"))
sys.path.insert(0, TEST)
from test import Bench  # noqa: E402

DATA_W = 0x12
MOSI, MISO, SCK, CS = 0, 1, 2, 3
SETUP_NS = 5
CS_LEAD_NS = 1000
PAUSE_US = 200
REGS = [0xA5, 0x5A, 0xC3, 0x3C]
CMD = [0x80, 0, 0, 0, 0]


def half_ps(br):
    return round(1e12 / (144e6 / 2 ** (br + 1)) / 2)


async def xfer(b, data, hp):
    su = SETUP_NS * 1000
    b.drive(CS, 0)
    await Timer(CS_LEAD_NS, unit="ns")
    got = []
    for byte in data:
        v = 0
        for k in range(7, -1, -1):
            b.drive(MOSI, (byte >> k) & 1)      # at the SCK fall (or at CS for the first bit)
            await Timer(hp - su, unit="ps")
            v = (v << 1) | b.level(MISO)
            await Timer(su, unit="ps")
            b.drive(SCK, 1)
            await Timer(hp, unit="ps")
            b.drive(SCK, 0)
        got.append(v)
    await Timer(hp, unit="ps")
    b.drive(CS, 1)
    return got


def classify(got):
    """pass; early: bits 6..0 of each byte one place early (the byte rotated left: bit 7 is
    placed by shout at the real SCK fall, so the host reads it again last); late: bits 6..0
    one place late (bit 7 kept); mixed: some bits early or late (an offset at a window edge)."""
    if got[1:] == REGS:
        return "pass"
    if got[1:] == [((w << 1) | (w >> 7)) & 0xFF for w in REGS]:
        return "early"
    if got[1:] == [(w >> 1) | (w & 0x80) for w in REGS]:
        return "late"
    return "mixed"


async def one(dut, b, text, off, hp):
    await b.xfer([0x01, 0])
    await b.xfer([DATA_W, 0x00, off & 0xFF])
    await b.run_program(text=text)
    await ClockCycles(dut.clk, 100)
    await xfer(b, CMD, hp)                  # lock
    await Timer(PAUSE_US, unit="us")
    got = await xfer(b, CMD, hp)
    return got


async def sweep(dut, br, offs):
    b = Bench(dut)
    await b.start()
    b.drive(CS, 1)
    b.drive(SCK, 0)
    b.drive(MOSI, 0)
    with open(os.path.join(HERE, "spi_device_pel_g474.pe"), encoding="utf8") as f:
        text = f.read()
    hp = half_ps(br)
    res = {}
    for off in offs:
        got = await one(dut, b, text, off, hp)
        res[off] = classify(got)
        dut._log.info(f"PEL G474 BR {br} ({1e6 / (2 * hp):.4f} MHz, half period {hp / 20000:.2f} clocks) "
                      f"off {off:+d}: {res[off]} {' '.join('%02x' % x for x in got)}")
    ok = [o for o in offs if res[o] == "pass"]
    dut._log.info(f"PEL G474 BR {br}: pass from off {min(ok):+d} to {max(ok):+d} clocks; "
                  f"early below, late above: {sorted(set(res[o] for o in offs if o < min(ok)))} / "
                  f"{sorted(set(res[o] for o in offs if o > max(ok)))}")
    return res, ok


@cocotb.test(timeout_time=2000, timeout_unit="ms")
async def test_pel_g474_br6_fine(dut):
    """SCK 1.125 MHz (BR 6, half period 22.22 clocks), every offset from -30 to +30 clocks."""
    res, ok = await sweep(dut, 6, list(range(-30, 31)))
    assert ok == list(range(ok[0], ok[-1] + 1)) and 0 in ok
    assert all(res[o] == "early" for o in range(-30, ok[0])), res
    assert all(res[o] in ("late", "mixed") for o in range(ok[-1] + 1, 31)) and res[30] == "late", res


@cocotb.test(timeout_time=2000, timeout_unit="ms")
async def test_pel_g474_br7_grid4(dut):
    """SCK 562.5 kHz (BR 7, half period 44.44 clocks), offsets on the 4-clock grid of the
    2026-11-05 run, -52 to +52."""
    res, ok = await sweep(dut, 7, list(range(-52, 53, 4)))
    assert ok == list(range(ok[0], ok[-1] + 1, 4)) and 0 in ok
    assert res[-52] == "early" and res[52] == "late", res
