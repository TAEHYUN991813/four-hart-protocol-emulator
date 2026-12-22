# pe_pblock 단독으로 bit 앞 3/16 펄스(RZ) UART 선로를 emode 3 의 1/4 bit 표본, prescale, 꼬리 word 로 받고 펌웨어 몫(펄스 간격 -> bit)을 맞대는 시험
"""EDGE emode 3 with the time prescale (4d+ 1a) and rtail (2) on a return-to-zero line, on pe_pblock
alone (tb_su.v, Makefile.su):

    make -f Makefile.su -B COCOTB_TEST_MODULES=test_su_edge_rz

The line (IrDA SIR at 115.2 kbit/s): UART frames (start 0, 8 data bits LSB first, stop 1); a 0 is
a high pulse of 3/16 bit at the start of the bit, a 1 is no pulse; low between pulses.
emode 3 with a unit of 1/4 bit (k 6: DIVI 3 + 25/64 units of 64 half clocks = 217 half clocks):
every edge restarts the timer and the sample is 1 unit (32 clocks) after it, inside the pulse,
so a 0 bit gives the samples 1 0 0 0 0 (the falling edge restarts the unit too) and a 1 bit
0 0 0 0; ENDGAP 255 units
(163.2 us, 18.8 bits) covers the longest pulse-free run inside a burst (0xFF: 9.8 bits).
Hunting: ECNT 2 ends the sync at the third sample of the first start bit (1, 0, 0). The firmware
(Python here) puts back those three samples, turns the sample counts between pulses into bits
and reads the UART frames. rtail gives the samples after the last
full word at the end of the burst.

- test_su_edge_rz: eight bytes (0x00, 0xFF, 0x55, 0xA5, 0x0F, 0xF0, 0x7E, 0x81) with 0, 1 and 3
  idle bits between some of them, at rates 1.00, 0.97 and 1.03: the bytes are received."""
import cocotb
from cocotb.triggers import Timer

from test_su import CTRL, DIVI, DIVK, DIVM, LEN, PINS, Su, ctrl

LANE = 0
RATE = 115200
DATA = [0x00, 0xFF, 0x55, 0xA5, 0x0F, 0xF0, 0x7E, 0x81]
GAPS = [0, 0, 1, 0, 3, 0, 1, 0]      # idle bits after each byte


def line_bits():
    bits = []
    for b, g in zip(DATA, GAPS):
        bits += [0] + [b >> i & 1 for i in range(8)] + [1] + [1] * g
    return bits


async def play(su, bits, bit_ps):
    pulse = bit_ps * 3 // 16
    for b in bits:
        if b == 0:
            su.drive(LANE, 1)
            await Timer(pulse, "ps")
            su.drive(LANE, 0)
            await Timer(bit_ps - pulse, "ps")
        else:
            await Timer(bit_ps, "ps")


def firmware(samples):
    """Samples (after the sync) to bytes: put back the three sync samples; a 0 bit has five
    samples (the rising edge, then the falling edge 3/16 bit later restart the unit, so 3.25
    units after the fall give four more samples) and a 1 bit four, so c samples from a pulse
    to the next one are one 0 and round((c - 5) / 4) ones; bits after the last pulse are 1."""
    s = [1, 0, 0] + samples
    pulses = [i for i, v in enumerate(s) if v]
    bits = []
    for a, b in zip(pulses, pulses[1:] + [len(s)]):
        bits += [0] + [1] * max(0, round((b - a - 5) / 4))
    out, i = [], 0
    while i + 10 <= len(bits):
        if bits[i] != 0:
            i += 1
            continue
        out.append(sum(bits[i + 1 + j] << j for j in range(8)))
        i += 10
    return out


async def receive(su, scale):
    bit_ps = round(1e12 / RATE * scale)
    await su.clear()
    su.drive(LANE, 0)
    await su.w(LEN, 0x08)
    await su.w(26, 0x08 | 6)                 # LMOD rtail, k 6
    await su.w(PINS, 0xC0 | LANE)
    await su.w(DIVI, 3)                      # a sample unit: 3 + 25/64 units of 64 half clocks
    await su.w(DIVK, 25)
    await su.w(DIVM, 64)
    await su.w(LEN, 0x80)                    # page 1, 8-bit words
    await su.w(25, 2)                        # ECNT n 2
    await su.w(28, 255)                      # ENDGAP
    await su.w(24, 0xC0)                     # emode 3
    await su.w(LEN, 0x08)                    # page 2 (RXN, SNL, SNH)
    await su.w(CTRL, ctrl(lsb=1))
    out = []

    async def reader():
        while True:
            n = await su.r(29)
            if not n & 0x80:
                out.append((await su.r(30), await su.r(31) & 1, n >> 4 & 7))
    rt = cocotb.start_soon(reader())
    await Timer(2 * bit_ps, "ps")
    await play(su, line_bits(), bit_ps)
    await Timer(24 * bit_ps, "ps")           # quiet: the burst ends (ENDGAP)
    rt.cancel()
    await su.wait_clocks(4)
    samples = []
    for v, tail, n in out:
        samples += [v >> i & 1 for i in range(n if tail else 8)]
    return out, samples


@cocotb.test(timeout_time=600, timeout_unit="ms")
async def test_su_edge_rz(dut):
    su = Su(dut)
    await su.start()
    for scale in (1.0, 1 / 0.97, 1 / 1.03):
        out, samples = await receive(su, scale)
        got = firmware(samples)
        dut._log.info(f"EDGE RZ {RATE} bit/s rate x{1 / scale:.2f}: {len(out)} entries "
                      f"(tail {[o for o in out if o[1]]}), {len(samples)} samples, bytes {[hex(x) for x in got]}")
        assert got == DATA, (scale, [hex(x) for x in got])
