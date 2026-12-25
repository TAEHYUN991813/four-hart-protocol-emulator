# 4클록 격자로 창을 찾은 뒤 양 끝을 1클록 단계로 다시 보는 펌웨어(spi_device_pel_auto2.pe)를 G474 master 꼴 bench 로 보는 cocotb 예측 시험(K3b)
"""Prediction of the K3b board run: the chip finds the host's window to one clock itself.

Bench and master model as test_pel_auto.py (G474 SPI1 in mode 0, MISO read SETUP_NS before
the SCK rise, SCK not locked to the chip clock), driven as ../g474_spi_master/main_autooff2.c
drives it on '6' or '7': a lock read, PAUSE_US, then 48 rounds of a 5-byte read and a 5-byte
write of the four bytes read, GAP_US of CS high after each transfer, then a 10-byte result
read (00, bitmap bytes 0 to 5, lo, hi, offset).

Rounds 0 to 31 are the 4-clock grid of K3; rounds 32 to 39 and 40 to 47 cross the lower and
the upper end of the coarse run in steps of one clock (spi_device_pel_auto2.pe). Lines
'PEL AUTO2 ...' print each round's offset and read, the bitmap and lo, hi and the offset;
'PEL AUTO2 VCP ...' lines are the same run as the G474 prints it, for judge_auto2.py.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "pel_sweep"))
TEST = os.path.join(HERE, "..", "..", "..", "test")
sys.path.insert(0, os.path.join(TEST, "..", "tools"))
sys.path.insert(0, TEST)
from test import Bench  # noqa: E402
from test_pel_sweep_g474 import CS, MOSI, SCK, half_ps, xfer  # noqa: E402

PAUSE_US = 2000
GAP_US = 100
COARSE, ROUNDS = 32, 48
REPEAT = 20                  # result reads repeated after the choice (the board: 1000)
READ = [0x80, 0, 0, 0, 0]
RES = [0x80] + [0] * 9
REGS = [0xA5, 0x5A, 0xC3, 0x3C]


def s8(v):
    return v - 256 if v > 127 else v


def offsets(bm):
    """Offset of each round as the firmware computes it from the coarse bitmap."""
    best, cur, bs, cs = 0, 0, 0, 0
    for k in range(COARSE):
        if bm >> k & 1:
            if cur == 0:
                cs = k
            cur += 1
            if cur > best:
                best, bs = cur, cs
        else:
            cur = 0
    lo_k, hi_k = (bs, bs + best - 1) if best else (16, 16)
    loff, hoff = (lo_k - 16) * 4 - 4, (hi_k - 16) * 4 - 3
    return [(k - 16) * 4 for k in range(COARSE)] + [loff + i for i in range(8)] + [hoff + i for i in range(8)]


def fine_ends(bm, offs):
    """lo, hi and the chosen offset as the firmware computes them."""
    c = 0
    for k in range(39, 31, -1):
        if not bm >> k & 1:
            break
        c += 1
    d = 0
    for k in range(40, 48):
        if not bm >> k & 1:
            break
        d += 1
    lo, hi = offs[32] + 8 - c, offs[40] - 1 + d
    return lo, hi, (lo + hi) // 2


async def run(b, hp, flip_round=None):
    await xfer(b, READ, hp)                      # lock
    await Timer(PAUSE_US, unit="us")
    reads, writes = [], []
    for k in range(ROUNDS):
        got = await xfer(b, READ, hp)
        reads.append(got)
        await Timer(GAP_US, unit="us")
        wr = [0x00] + got[1:5]
        if k == flip_round:
            wr[1] ^= 1
        writes.append(wr)
        await xfer(b, wr, hp)
        await Timer(GAP_US, unit="us")
    res = await xfer(b, RES, hp)
    bm = sum(res[1 + i] << (8 * i) for i in range(6))
    return reads, writes, bm, res


def report(dut, tag, br, hp, reads, writes, bm, res):
    offs = offsets(bm)
    hx = lambda v: " ".join("%02x" % x for x in v)  # noqa: E731
    for k in range(ROUNDS):
        dut._log.info(f"PEL AUTO2 {tag} BR {br} k {k:2d} off {offs[k]:+3d}: read {hx(reads[k])}"
                      f"{' right' if reads[k][1:] == REGS else ''}")
    for k in range(ROUNDS):
        dut._log.info(f"PEL AUTO2 VCP {tag} AUTO2 BR{br} k={k:02d} R: {hx(reads[k])} W: {hx(writes[k])}")
    dut._log.info(f"PEL AUTO2 VCP {tag} AUTO2 BR{br} RESULT: {hx(res)}")
    bits = "".join("1" if bm >> k & 1 else "0" for k in range(ROUNDS))
    dut._log.info(f"PEL AUTO2 {tag} BR {br} ({1e6 / (2 * hp):.4f} MHz): bitmap {bits[:32]} {bits[32:40]} {bits[40:]}; "
                  f"lo {s8(res[7]):+d}, hi {s8(res[8]):+d}, offset {s8(res[9]):+d} clocks; result {hx(res)}")
    return offs


async def setup(dut):
    b = Bench(dut)
    await b.start()
    b.drive(CS, 1)
    b.drive(SCK, 0)
    b.drive(MOSI, 0)
    with open(os.path.join(HERE, "spi_device_pel_auto2.pe"), encoding="utf8") as f:
        text = f.read()
    await b.xfer([0x01, 0])
    await b.run_program(text=text)
    await ClockCycles(dut.clk, 100)
    return b


def checks(reads, bm, res, offs, flip=None):
    right = [k for k in range(ROUNDS) if reads[k][1:] == REGS and k != flip]
    assert [k for k in range(ROUNDS) if bm >> k & 1] == right, (bm, right)
    lo, hi, off = fine_ends(bm, offs)
    assert (s8(res[7]), s8(res[8]), s8(res[9])) == (lo, hi, off), (res, lo, hi, off)
    assert res[0] == 0
    return lo, hi, off


async def check_rate(dut, br):
    b = await setup(dut)
    hp = half_ps(br)
    reads, writes, bm, res = await run(b, hp)
    offs = report(dut, "run1", br, hp, reads, writes, bm, res)
    lo, hi, off = checks(reads, bm, res, offs)
    # the fine rounds pass exactly on lo..hi among their offsets
    for k in range(COARSE, ROUNDS):
        assert bool(bm >> k & 1) == (lo <= offs[k] <= hi), (k, offs[k], lo, hi)
    for i in range(REPEAT):
        await Timer(GAP_US, unit="us")
        again = await xfer(b, RES, hp)
        assert again == res, (i, again, res)
    dut._log.info(f"PEL AUTO2 VCP run1 AUTO2 BR{br} REPEAT n={REPEAT} diff=0 first: "
                  f"{' '.join('%02x' % x for x in res)}")
    reads2, writes2, bm2, res2 = await run(b, hp)
    report(dut, "run2", br, hp, reads2, writes2, bm2, res2)
    assert res2 == res, (res2, res)
    return lo, hi, off


@cocotb.test(timeout_time=6000, timeout_unit="ms")
async def test_pel_auto2_br6(dut):
    """SCK 1.125 MHz (BR 6): window to one clock, against G6's -22 to +20."""
    lo, hi, off = await check_rate(dut, 6)
    assert lo < 0 < hi


@cocotb.test(timeout_time=6000, timeout_unit="ms")
async def test_pel_auto2_br7(dut):
    """SCK 562.5 kHz (BR 7): window to one clock, against G6's -44 to +40 (G6 stepped 4)."""
    lo, hi, off = await check_rate(dut, 7)
    assert lo < 0 < hi


@cocotb.test(timeout_time=6000, timeout_unit="ms")
async def test_pel_auto2_br6_flip(dut):
    """Control: one bit changed in the write-back of fine round 37 (inside the lower end);
    the chip marks it failed, so lo moves up past it."""
    b = await setup(dut)
    hp = half_ps(6)
    dut._log.info("PEL AUTO2 VCP flip37 FLIP round 37 armed")
    reads, writes, bm, res = await run(b, hp, flip_round=37)
    offs = report(dut, "flip37", 6, hp, reads, writes, bm, res)
    assert reads[37][1:] == REGS, reads[37]
    assert not bm >> 37 & 1
    lo, hi, off = checks(reads, bm, res, offs, flip=37)
    assert lo == offs[38], (lo, offs[38])
