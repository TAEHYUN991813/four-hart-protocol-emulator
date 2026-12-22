# pe_pblock 단독으로 느린 고정 속도 bi-phase 선로(768/1536/3072 bit/s)를 table mode RXW 의 N+k/M 단위 timer 표본(재동기 없음)으로 받고 펌웨어 몫(반 bit 쌍 -> bit, sync 탐색)을 맞대는 시험
"""A fixed-rate receive below the EDGE range, on pe_pblock alone (tb_su.v, Makefile.su):

    make -f Makefile.su -B COCOTB_TEST_MODULES=test_su_tbl_slow

The line: the Harvard bi-phase of test_su_edge_slow (a transition at every bit start, a second
one in the middle of a 1; 12-bit words LSB first, sync word 0x247) at 768, 1536 and 3072 bit/s,
below the EDGE emode 2 range (3.83 kbit/s at k 7, docs/pblock.md "EDGE time prescale").
The path: table mode with receive-only words (RXW), the unit timer N + k/M (DIVI, DIVK, DIVM,
DIVH), no resynchronization. The unit is 127 + 481/3072 clocks (exactly 50 MHz / 393216). A
table bit is one half bit of the line: W10 = W11 = 128, 64 and 32 units at 768, 1536 and 3072
bit/s, so one sample in the middle of each half bit (the start of segment 1); with the fix of
4d+ every RXW bit has these W1x segments.
The firmware part (Python here, as a hart would do it with waitp and pbwrite RXW): wait for an edge
of the line, push RXW entries of 256 words of 8 half bits (two ahead), read the RX FIFO, then
pair the half bits (the pairing whose pair boundaries always change is the right one), a bit is
1 when its two halves differ, find the sync word and read the words after it.

- test_su_tbl_slow: at 768, 1536 and 3072 bit/s the words after the sync equal the words sent.
- test_su_tbl_slow_384: 384 bit/s (unit 254 + 962/3072 clocks, W 128), the sync word and one
  word (a shorter line: about 5 minutes of simulation), the point nearest to the lowest rate.
- Lowest rate of this path (calculated): a table bit is at most W0 + W1 = 255 + 255 units of at
  most 256 + a fraction clocks: 510 x 256 clocks = 2.61 ms, so with two samples a bit 191 bit/s
  (one sample a bit: 383 bit/s).
- No resynchronization: from the edge the firmware started on, the sample of bit N is off by
  N x e bits for a rate error e; it must stay within a quarter bit (the middle of a half bit),
  so N e < 1/4: 20833 ppm for one 12-bit word, 5208 ppm for the 48 bits here."""
import cocotb
from cocotb.triggers import Edge, Timer

from test_su import (CTRL, DIVH, DIVI, DIVK, DIVM, LEN, LVL, PINS, RXD, RXW, STAT, W00, W01, W10,
                     W11, M_TBL, Su, ctrl, lens)
from test_su_edge_slow import LANE, SYNC_W, bits_of, play

LEAD = [0x5A5]
DATA = [0x123, 0xABC]
SEG = {768: 128, 1536: 64, 3072: 32}      # W10 = W11 units: two segments = one half bit


def firmware(half):
    """Half-bit samples to the words after the sync word."""
    best = None
    for par in (0, 1):
        h = half[par:]
        n = len(h) // 2
        miss = sum(h[2 * i + 1] == h[2 * i + 2] for i in range(n - 1))
        if best is None or miss < best[0]:
            best = (miss, [int(h[2 * i] != h[2 * i + 1]) for i in range(n)])
    bits = best[1]
    sync = bits_of([SYNC_W])
    for i in range(len(bits) - 11):
        if bits[i:i + 12] == sync:
            rest = bits[i + 12:]
            return [sum(rest[12 * w + j] << j for j in range(12)) for w in range(len(rest) // 12)]
    return []


async def receive(su, rate, words=None):
    # 384 bit/s: twice the unit (254 + 962/3072 clocks), the same 128-unit segments
    n, k, m, w = (254, 962, 3072, 128) if rate == 384 else (127, 481, 3072, SEG[rate])
    words = LEAD + [SYNC_W] + DATA if words is None else words
    bit_ps = round(1e12 / rate)
    await su.clear()
    su.drive(LANE, 0)
    for reg, val in ((PINS, 0xC0 | LANE), (DIVI, n), (DIVK, k & 0xFF), (DIVM, m & 0xFF),
                     (DIVH, (m >> 8) << 4 | (k >> 8)), (W00, w), (W01, w), (W10, w),
                     (W11, w), (LVL, 0x10), (LEN, lens(8, 8)), (CTRL, ctrl(mode=M_TBL, lsb=1))):
        await su.w(reg, val)
    half = []
    done = [False]

    async def fw():
        await Edge(su.line(LANE))            # the hart's waitp on the line
        await su.w(RXW, 255)
        await su.w(RXW, 255)
        while not done[0]:
            if not await su.r(STAT) & 0x04:
                v = await su.r(RXD)
                half.extend(v >> i & 1 for i in range(8))
            await su.wait_clocks(200)
    t = cocotb.start_soon(fw())
    await Timer(bit_ps // 3, "ps")
    await play(su, bits_of(words) + [0, 1, 0], bit_ps)
    done[0] = True
    await su.wait_clocks(400)
    t.cancel()
    return half


@cocotb.test(timeout_time=900, timeout_unit="sec")
async def test_su_tbl_slow(dut):
    su = Su(dut)
    await su.start()
    for rate in (3072, 1536, 768):
        half = await receive(su, rate)
        got = firmware(half)
        dut._log.info(f"TBL SLOW {rate} bit/s: {len(half)} half-bit samples, words after the sync "
                      f"{[hex(w) for w in got]}")
        assert got[:len(DATA)] == DATA, (rate, [hex(w) for w in got])


@cocotb.test(timeout_time=1800, timeout_unit="sec")
async def test_su_tbl_slow_384(dut):
    su = Su(dut)
    await su.start()
    half = await receive(su, 384, words=[SYNC_W, DATA[0]])
    got = firmware(half)
    dut._log.info(f"TBL SLOW 384 bit/s: {len(half)} half-bit samples, words after the sync {[hex(w) for w in got]}")
    assert got[:1] == DATA[:1], [hex(w) for w in got]
