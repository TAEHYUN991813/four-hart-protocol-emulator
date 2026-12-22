# pe_pblock 단독으로 bi-phase space 선로의 flag 와 bit stuffing frame 을 emode 2 + NRZI RX 경로(destuff, start pattern)와 prescale 로 받는지 판정하는 시험
"""EDGE emode 2 with SMP rnrzi, destuffing and the start pattern, with the time prescale (4d+ 1a,
3) and rtail (2), on pe_pblock alone (tb_su.v, Makefile.su):

    make -f Makefile.su -B COCOTB_TEST_MODULES=test_su_edge_stuff

The line (the FM0 + HDLC framing of LocalTalk, 230.4 kbit/s): a transition at every bit start and
another in the middle of a 0; frames are two flags 0x7E, the bytes (LSB first) with a 0 stuffed
after five 1s, the FCS (CRC-16 X.25, low byte first), a closing flag, then 12 ones and a quiet
line. emode 2 takes the bit-start edges (k 2: a bit is 108.5 units; MIDMIN 0.75, MIDWIN 1.25,
ENDGAP 1.5 bits). The level after a bit-start edge repeats the one before exactly when the bit
before was a 0, so SMP nrzi gives the bits inverted, one bit late. Hunting on the levels: ECNT 6
ends the sync at the 0 that closes the first flag (six 1s are six level changes). The start
pattern (8 bits after NRZI: the inverted flag 0x81) takes the second flag. STUF rx, rule 2 (a 1
after five 0s) with n 5, removes the stuffed bits of the inverted stream. 8-bit words, LSB
first: the firmware inverts each byte and checks the CRC; the frame ends at the first byte
position where the CRC residue is right (the closing flag follows).

- test_su_edge_stuff: 20 bytes (with 0xFF, 0x7E, 0x7D, 0xF8) + FCS at rates 1.00, 0.99 and 1.01:
  the bytes and the FCS are received. Control in the same test: with SMP 0 they are not."""
import cocotb
from cocotb.triggers import Timer

from test_su import CTRL, LEN, PINS, RXD, SMP, STAT, STUF, Su, ctrl, stuf

LANE = 0
RATE = 230400
K = 2
PAYLOAD = bytes([0x01, 0x02, 0x81, 0xFF, 0x7E, 0x7D, 0xF8, 0x00, 0x55, 0xAA,
                 0x10, 0x20, 0x3F, 0xFC, 0x7F, 0xFE, 0x0F, 0xF0, 0x99, 0x66])


def crc16_x25(data):
    c = 0xFFFF
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ 0x8408 if c & 1 else c >> 1
    return c ^ 0xFFFF


def frame_bits(payload):
    fcs = crc16_x25(payload)
    body = [x >> i & 1 for x in payload + bytes([fcs & 0xFF, fcs >> 8]) for i in range(8)]
    stuffed, run = [], 0
    for b in body:
        stuffed.append(b)
        run = run + 1 if b else 0
        if run == 5:
            stuffed.append(0)
            run = 0
    flag = [0x7E >> i & 1 for i in range(8)]
    return [1] * 4 + flag + flag + stuffed + flag + [1] * 12


async def play(su, bits, bit_ps, level=0):
    """Bi-phase space: toggle at every bit start, and in the middle of a 0."""
    for b in bits:
        level ^= 1
        su.drive(LANE, level)
        if not b:
            await Timer(bit_ps // 2, "ps")
            level ^= 1
            su.drive(LANE, level)
            await Timer(bit_ps - bit_ps // 2, "ps")
        else:
            await Timer(bit_ps, "ps")
    return level


async def receive(su, smp, scale):
    bit_ps = round(1e12 / RATE * scale)
    units = 1e12 / RATE / 10000 / (1 << K)
    await su.clear()
    su.drive(LANE, 0)
    await su.w(LEN, 0x08)
    await su.w(26, 0x08 | K)                 # LMOD rtail, k
    await su.w(PINS, 0xC0 | LANE)
    await su.w(SMP, smp)
    await su.w(STUF, stuf(0, 1, 2, 5))       # rx destuffing: a 1 after five 0s
    await su.w(LEN, 0x88)                    # page 3: start pattern, the inverted flag
    await su.w(24, 0x81)
    await su.w(25, 0x80)
    await su.w(26, 0xFF)
    await su.w(27, 0x00)
    await su.w(LEN, 0x80)                    # page 1, 8-bit words
    await su.w(25, 6)                        # ECNT n 6
    await su.w(26, round(0.75 * units))
    await su.w(27, round(1.25 * units))
    await su.w(28, round(1.5 * units))
    await su.w(24, 0x80)                     # emode 2
    await su.w(LEN, 0x08)                    # page 2 (RXN, SNL, SNH), 8-bit words
    await su.w(CTRL, ctrl(lsb=1))
    out = []

    async def reader():
        while True:
            n = await su.r(29)
            if not n & 0x80:
                out.append((await su.r(30), await su.r(31) & 1, n >> 4 & 7))
    rt = cocotb.start_soon(reader())
    await play(su, frame_bits(PAYLOAD), bit_ps)
    await Timer(4 * bit_ps, "ps")
    rt.cancel()
    await su.wait_clocks(4)
    return out


def firmware(entries):
    """What the receive firmware does with the words: invert, take bytes until the CRC residue
    of the bytes so far is right (X.25: 0xF0B8 over the bytes and the FCS)."""
    data = bytes((~v) & 0xFF for v, tail, _ in entries if not tail)
    for n in range(3, len(data) + 1):
        c = 0xFFFF
        for b in data[:n]:
            c ^= b
            for _ in range(8):
                c = (c >> 1) ^ 0x8408 if c & 1 else c >> 1
        if c == 0xF0B8:
            return data[:n - 2]
    return None


@cocotb.test(timeout_time=600, timeout_unit="ms")
async def test_su_edge_stuff(dut):
    su = Su(dut)
    await su.start()
    for scale in (1.0, 0.99, 1.01):
        entries = await receive(su, 0x80, scale)
        got = firmware(entries)
        dut._log.info(f"EDGE STUFF {RATE} bit/s k {K} rate x{1 / scale:.2f}: {len(entries)} entries, "
                      f"payload {'ok' if got == PAYLOAD else got}, tail {[e for e in entries if e[1]]}")
        assert got == PAYLOAD, (scale, entries)
    entries = await receive(su, 0x00, 1.0)
    got = firmware(entries)
    dut._log.info(f"EDGE STUFF control SMP 0: {len(entries)} entries, payload {got}")
    assert got != PAYLOAD, "control: SMP 0 received the frame (the setting changes nothing)"
