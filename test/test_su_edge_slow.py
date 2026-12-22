# pe_pblock 단독으로 느린 bi-phase 선로(bit 마다 경계 전이, 1 이면 가운데 전이)를 EDGE prescale 과 emode 2 + NRZI RX 경로로 받는지 판정하는 시험
"""EDGE time prescale (LMOD k) with emode 2 and SMP rnrzi (4d+ 1a and 3) on pe_pblock alone (tb_su.v,
Makefile.su):

    make -f Makefile.su -B COCOTB_TEST_MODULES=test_su_edge_slow

The line: a bi-phase code with a transition at every bit start and a second one in the middle of
a 1 (the Harvard bi-phase of ARINC 717), 12-bit words, LSB first, a sync word 0x247. emode 2
takes the bit-start edges as its middle edges (the always-present edge; MIDMIN 0.75 bit, MIDWIN
1.25 bit, ENDGAP 1.5 bit, in units of 2^k half clocks), so the level after an edge repeats the one
before exactly when the bit before had a middle transition: rnrzi (no change = 1) gives the bits,
one bit late. The start pattern (12 bits after NRZI) finds the sync word, and 6-bit words
(rxlen 6, LSB first) give each 12-bit word as two words. The host reads the RX FIFO while it fills.

- test_su_edge_slow: 98304 bit/s (k 3, a bit 127.2 units) at rates 1.00, 0.99 and 1.01, and
  6144 bit/s (k 7, the same 127.2 units): the words after the sync equal the words sent.
  Control in the same test: with SMP 0 (the emode 2 word path before 4d+, no NRZI, no start
  pattern) the words differ, so the setting changes the behaviour."""
import cocotb
from cocotb.triggers import Timer

from test_su import CTRL, LEN, PINS, RXD, SMP, STAT, Su, ctrl

LANE = 0
SYNC_W = 0x247
LEAD = [0x5A5, 0x0F0]
DATA = [0x123, 0xABC, 0x3C6]
CLK_HC_NS = 10          # a half clock


def bits_of(words):
    return [w >> i & 1 for w in words for i in range(12)]


def rev12(v):
    return int(f"{v:012b}"[::-1], 2)


async def configure(su, k, smp, units, glitch=0, eg=1.5):
    midmin, midwin, endgap = round(0.75 * units), round(1.25 * units), round(eg * units)
    await su.clear()
    su.drive(LANE, 0)
    await su.w(LEN, 0x08)                    # page 2: LMOD k
    await su.w(26, k)
    await su.w(PINS, 0xC0 | LANE)            # lanes released (rel_idle), RX on P0
    await su.w(SMP, smp)
    spv = rev12(SYNC_W)                      # the first bit sent is the oldest (bit 11)
    await su.w(LEN, 0x88)                    # page 3: start pattern
    await su.w(24, spv & 0xFF)
    await su.w(25, 0x80 | spv >> 8)          # sp_on
    await su.w(26, 0xFF)
    await su.w(27, 0x0F)
    await su.w(LEN, 0xE0)                    # page 1, rxlen 6
    await su.w(25, 0)                        # ECNT n 0
    await su.w(26, midmin)
    await su.w(27, midwin)
    await su.w(28, endgap)
    await su.w(24, 0x80 | glitch)            # EDGE emode 2, glitch (units)
    await su.w(LEN, 0x68)                    # page 2 (SLNK at sel 27), rxlen 6
    await su.w(CTRL, ctrl(lsb=1))


async def play(su, bits, bit_ps, level=0, skip=None, pulse=None):
    """Bi-phase: toggle at every bit start, and in the middle of a 1. skip: the index of a bit
    whose start transition is left out (a code violation); pulse: (bit index, offset ps, width
    ps), a short pulse after that bit's start (a glitch)."""
    for i, b in enumerate(bits):
        if i != skip:
            level ^= 1
        su.drive(LANE, level)
        if pulse and pulse[0] == i:
            await Timer(pulse[1], "ps")
            su.drive(LANE, level ^ 1)
            await Timer(pulse[2], "ps")
            su.drive(LANE, level)
            await Timer(bit_ps // 2 - pulse[1] - pulse[2], "ps")
            if b:
                level ^= 1
                su.drive(LANE, level)
            await Timer(bit_ps - bit_ps // 2, "ps")
            continue
        if b:
            await Timer(bit_ps // 2, "ps")
            level ^= 1
            su.drive(LANE, level)
            await Timer(bit_ps - bit_ps // 2, "ps")
        else:
            await Timer(bit_ps, "ps")
    return level


async def receive(su, rate, k, smp, scale=1.0, glitch=0, skip=None, pulse=None, eg=1.5):
    bit_ps = round(1e12 / rate * scale)
    units = 1e12 / rate / (CLK_HC_NS * 1000) / (1 << k)
    await configure(su, k, smp, units, glitch, eg)
    words = []

    async def reader():
        while True:
            if not await su.r(STAT) & 0x04:
                words.append(await su.r(RXD))
    rt = cocotb.start_soon(reader())
    await play(su, bits_of(LEAD + [SYNC_W] + DATA) + [0, 1, 0], bit_ps, skip=skip, pulse=pulse)
    await Timer(3 * bit_ps, "ps")            # no edge: the frame ends
    rt.cancel()
    await su.wait_clocks(4)
    viol = await su.r(27) >> 7               # SLNK bit 7 cviol
    return words, units, viol


def expected():
    return [x for w in DATA for x in (w & 0x3F, w >> 6)]


@cocotb.test(timeout_time=600, timeout_unit="ms")
async def test_su_edge_slow(dut):
    su = Su(dut)
    await su.start()
    stream = bits_of(LEAD + [SYNC_W])
    hits = [i for i in range(len(stream) - 11) if stream[i:i + 12] == bits_of([SYNC_W])]
    assert hits == [24], f"the sync word also appears in the lead: {hits}"
    want = expected()
    for rate, k, scale in ((98304, 3, 1.0), (98304, 3, 0.99), (98304, 3, 1.01), (6144, 7, 1.0)):
        words, units, viol = await receive(su, rate, k, 0x80, scale, glitch=12)
        dut._log.info(f"EDGE SLOW {rate} bit/s k {k} rate x{1 / scale:.2f} ({units:.1f} units a bit): "
                      f"{[hex(w) for w in words]}")
        assert words[:len(want)] == want, (rate, k, scale, [hex(w) for w in words], [hex(w) for w in want])
        assert viol == 0, f"cviol set on a clean line ({rate}, x{1 / scale:.2f})"
    # control: SMP 0, the emode 2 word path (no NRZI, no start pattern): not the words sent
    words, _, _ = await receive(su, 98304, 3, 0x00)
    dut._log.info(f"EDGE SLOW control SMP 0: {[hex(w) for w in words]}")
    assert words[:len(want)] != want, "control: SMP 0 gave the same words (the setting changes nothing)"


@cocotb.test(timeout_time=600, timeout_unit="ms")
async def test_su_edge_viol(dut):
    """SLNK bit 7 (cviol, 4d+ 4) on the same line at 98304 bit/s, k 4 (63.6 units a bit), ENDGAP
    2.5 bits (so a gap of 1.5 bits is a late middle edge, not the quiet end), glitch 6 units: a missing
    bit-start transition in a data word (a late middle edge) and a short pulse after a
    bit start (a glitch edge; here 2 units, 2 units after the start) set it; a clean line does not (test_su_edge_slow); a write of 1
    clears it. The words before the missing transition are still right."""
    su = Su(dut)
    await su.start()
    unit_ps = 16 * CLK_HC_NS * 1000
    data0 = len(bits_of(LEAD + [SYNC_W]))
    words, _, viol = await receive(su, 98304, 4, 0x80, glitch=6, skip=data0 + 14, eg=2.5)
    dut._log.info(f"EDGE VIOL missing transition at data bit 14: cviol {viol}, words {[hex(w) for w in words]}")
    assert viol == 1, "a missing bit-start transition did not set cviol"
    assert words[:2] == expected()[:2], [hex(w) for w in words]
    await su.w(27, 0x80)                     # write 1: clear
    assert await su.r(27) >> 7 == 0, "a write of 1 did not clear cviol"
    words, _, viol = await receive(su, 98304, 4, 0x80, glitch=6, pulse=(data0 + 5, 2 * unit_ps, 2 * unit_ps), eg=2.5)
    dut._log.info(f"EDGE VIOL pulse in data bit 5: cviol {viol}, words {[hex(w) for w in words]}")
    assert viol == 1, "a glitch pulse in a data bit did not set cviol"
