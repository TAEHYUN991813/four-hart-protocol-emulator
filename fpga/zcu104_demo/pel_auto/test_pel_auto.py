# 칩이 read 마다 발사 오프셋을 바꾸고 write-back 으로 통과 창을 스스로 고르는 펌웨어(spi_device_pel_auto.pe)를 G474 master 꼴 bench 로 보는 cocotb 예측 시험(K3)
"""Prediction of the K3 board run: the chip finds the host's sampling window itself.

Bench and master model as ../pel_sweep/test_pel_sweep_g474.py (the chip bench of test/,
P0 MOSI, P1 MISO, P2 SCK, P3 CS; G474 SPI1 in mode 0, MISO read SETUP_NS before the SCK
rise, SCK not locked to the chip clock). The host does what
../g474_spi_master/main_autooff.c does on '6' or '7': one 5-byte lock read, a pause of
PAUSE_US, then 32 rounds of a 5-byte read (0x80 and four dummy bytes) and a 5-byte write
(0x00 and the four bytes just read, unchanged), GAP_US of CS high after each transfer, and
last a 6-byte result read. The host judges nothing; it only writes back what it read.

The result read gives the chip's bitmap (bit k = 1: round k, launch offset (k - 16) * 4
clocks, came back right) and the N it chose (the middle of the longest passing run).
Lines 'PEL AUTO ...' print, per run, the bitmap as 32 characters (k = 0 first, '1' pass),
the passing offsets and the chosen N with its offset.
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
from test_pel_sweep_g474 import CS, MISO, MOSI, SCK, half_ps, xfer  # noqa: E402,F401

PAUSE_US = 2000          # main_autooff.c: about 2 ms after the lock read
GAP_US = 100             # main_autooff.c GAP_CYCLES 3000 at 144 MHz / 5 per loop: about 100 us
ROUNDS = 32
REPEAT = 20           # result reads repeated after the choice (the board: 1000)
READ = [0x80, 0, 0, 0, 0]
REGS = [0xA5, 0x5A, 0xC3, 0x3C]


def off_of(k):
    return (k - 16) * 4


async def run(b, hp, flip_round=None):
    """One '6' or '7' command of main_autooff.c; returns (reads, bitmap, n, raw result)."""
    await xfer(b, READ, hp)                      # lock
    await Timer(PAUSE_US, unit="us")
    reads, writes = [], []
    for k in range(ROUNDS):
        got = await xfer(b, READ, hp)
        reads.append(got)
        await Timer(GAP_US, unit="us")
        wr = [0x00] + got[1:5]
        if k == flip_round:
            wr[1] ^= 1                           # the control: one bit changed
        writes.append(wr)
        await xfer(b, wr, hp)
        await Timer(GAP_US, unit="us")
    res = await xfer(b, [0x80, 0, 0, 0, 0, 0], hp)
    bm = res[1] | res[2] << 8 | res[3] << 16 | res[4] << 24
    run.writes = writes
    return reads, bm, res[5], res


def report(dut, tag, br, hp, reads, bm, n, res):
    bits = "".join("1" if bm >> k & 1 else "0" for k in range(ROUNDS))
    ok = [off_of(k) for k in range(ROUNDS) if bm >> k & 1]
    right = [k for k in range(ROUNDS) if reads[k][1:] == REGS]
    dut._log.info(f"PEL AUTO {tag} BR {br} ({1e6 / (2 * hp):.4f} MHz): bitmap {bits}")
    for k in range(ROUNDS):
        dut._log.info(f"PEL AUTO {tag} BR {br} k {k:2d} off {off_of(k):+3d}: read "
                      f"{' '.join('%02x' % x for x in reads[k])}{' right' if reads[k][1:] == REGS else ''}")
    # the same run as the G474 prints it (main_autooff.c), for judge_auto.py
    hx = lambda v: " ".join("%02x" % x for x in v)  # noqa: E731
    for k in range(ROUNDS):
        dut._log.info(f"PEL AUTO VCP {tag} AUTO BR{br} k={k:02d} R: {hx(reads[k])} W: {hx(run.writes[k])}")
    dut._log.info(f"PEL AUTO VCP {tag} AUTO BR{br} RESULT: {hx(res)}")
    span = f"{ok[0]:+d} to {ok[-1]:+d}" if ok else "nowhere"
    dut._log.info(f"PEL AUTO {tag} BR {br}: pass at off {span} clocks ({len(ok)} of {ROUNDS}); chosen N {n} "
                  f"(off {off_of(n):+d}); result {' '.join('%02x' % x for x in res)}")
    return ok, right


async def setup(dut):
    b = Bench(dut)
    await b.start()
    b.drive(CS, 1)
    b.drive(SCK, 0)
    b.drive(MOSI, 0)
    with open(os.path.join(HERE, "spi_device_pel_auto.pe"), encoding="utf8") as f:
        text = f.read()
    await b.xfer([0x01, 0])
    await b.run_program(text=text)
    await ClockCycles(dut.clk, 100)
    return b


def longest_mid(bm):
    best, cur, bs, cs = 0, 0, 0, 0
    for k in range(ROUNDS):
        if bm >> k & 1:
            if cur == 0:
                cs = k
            cur += 1
            if cur > best:
                best, bs = cur, cs
        else:
            cur = 0
    return bs + (best - 1) // 2 if best else 16


async def check_rate(dut, br):
    b = await setup(dut)
    hp = half_ps(br)
    reads, bm, n, res = await run(b, hp)
    ok, right = report(dut, "run1", br, hp, reads, bm, n, res)
    # the chip's bitmap is what the host read: bit k set exactly when read k came back right
    assert [k for k in range(ROUNDS) if bm >> k & 1] == right, (bm, right)
    assert ok == list(range(ok[0], ok[-1] + 1, 4)), ok          # one run of passing offsets
    assert n == longest_mid(bm), (n, bm)
    assert res[1:5] == [bm & 255, bm >> 8 & 255, bm >> 16 & 255, bm >> 24], res
    # more result reads at the chosen offset, GAP_US apart (the board run repeats it 1000 times)
    for i in range(REPEAT):
        await Timer(GAP_US, unit="us")
        again = await xfer(b, [0x80, 0, 0, 0, 0, 0], hp)
        assert again == res, (i, again, res)
    dut._log.info(f"PEL AUTO run1 BR {br}: {REPEAT} more result reads equal the first")
    dut._log.info(f"PEL AUTO VCP run1 AUTO BR{br} REPEAT n={REPEAT} diff=0 first: "
                  f"{' '.join('%02x' % x for x in res)}")
    # a second command: the long pause restarts the search and gives the same result
    reads2, bm2, n2, res2 = await run(b, hp)
    report(dut, "run2", br, hp, reads2, bm2, n2, res2)
    assert (bm2, n2) == (bm, n), (bm2, n2, bm, n)
    return ok, n, bm


@cocotb.test(timeout_time=4000, timeout_unit="ms")
async def test_pel_auto_br6(dut):
    """SCK 1.125 MHz (BR 6, half period 22.22 clocks)."""
    ok, n, bm = await check_rate(dut, 6)
    assert 0 in ok


@cocotb.test(timeout_time=4000, timeout_unit="ms")
async def test_pel_auto_br7(dut):
    """SCK 562.5 kHz (BR 7, half period 44.44 clocks): the window about twice as wide."""
    ok, n, bm = await check_rate(dut, 7)
    assert 0 in ok


@cocotb.test(timeout_time=4000, timeout_unit="ms")
async def test_pel_auto_br6_flip(dut):
    """Control: the host changes one bit of the write-back of round 16 (off 0, inside the
    window); the chip marks that round failed and the run splits."""
    b = await setup(dut)
    hp = half_ps(6)
    dut._log.info("PEL AUTO VCP flip16 FLIP round 16 armed")
    reads, bm, n, res = await run(b, hp, flip_round=16)
    report(dut, "flip16", 6, hp, reads, bm, n, res)
    assert reads[16][1:] == REGS                 # the read itself was right
    assert not bm >> 16 & 1, bm                  # but the chip judged the write-back
    assert bm >> 15 & 1 and bm >> 17 & 1, bm
    assert n == longest_mid(bm) and n != 16, n
