# IO-Link 규격 V1.1.3 원문으로 쓴 독립 master 모델(wake-up, TYPE_0, checksum, tA, t2, COM2 UART)로 iolink.pe device 를 clock 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/iolink.pe. Run from a private run directory (docs/iolink.md),
COCOTB_TEST_MODULES=test_iolink; IOL_FW selects another firmware file (controls).

The master model is written from the IO-Link Interface and System Specification V1.1.3
(June 2019), not from the firmware:
- Table 9: COM2 38.4 kbit/s, T_BIT 26.04 us; figure 21: start bit 0, 8 data bits LSB
  first, even parity, stop bit 1 (on the logic side of the transceiver, idle high);
- 5.3.3.3 and table 10: the wake-up request is a pulse of T_WU 75 to 85 us; the device is
  ready to receive within T_REN 500 us; table 42: the master starts T_DMT (27 to 37
  T_BIT) after the wake-up; 7.3.2.2: the first message is a TYPE_0 read of MinCycleTime;
- A.1.2 to A.1.5: MC (bit 7 read, bits 6-5 channel, bits 4-0 address), CKT (bits 7-6
  M-sequence type, 5-0 checksum), CKS (bit 7 event, bit 6 PD status, 5-0 checksum);
  A.2.2: TYPE_0 read = MC, CKT / OD, CKS; write = MC, CKT, OD / CKS;
- A.1.6: seed 0x52, XOR of every octet with the checksum bits 0, compressed by (A.1);
- A.3: t1 (master gap) 0 to 1 T_BIT, t2 (device gap) 0 to 3 T_BIT, tA 1 to 10 T_BIT from
  the end of the master's stop bit to the device's start bit;
- B.1: direct parameter page 1 (0x02 MinCycleTime, 0x04 RevisionID 0x11, ...), B.2:
  MasterCommands 0x5A Fallback, 0x95 MasterIdent, 0x97 DeviceStartup, 0x99 DeviceOperate,
  0x9A DevicePreoperate; A.1.2: reads of other channels return 0.
Only the pins, the device states and the data memory addresses come from the firmware
header. Results are printed as 'IOL ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("IOL_FW", os.path.join(HERE, "..", "firmware", "iolink.pe"))
RXD, TXD, TXEN = 0, 1, 2
DST, MWU, MOK, MERR = 0, 1, 2, 3
PAGE = 0xA0
TBIT_PS = round(1e12 / 38400)  # 26,041,667 ps
TBIT_CLK = TBIT_PS / 20000
# Direct parameter page 1 of the test device (B.1)
PAGE1 = {0x02: 0x17, 0x03: 0x00, 0x04: 0x11, 0x05: 0x00, 0x06: 0x00, 0x07: 0x12, 0x08: 0x34,
         0x09: 0x00, 0x0A: 0x56, 0x0B: 0x78, 0x0C: 0x00, 0x0D: 0x00}


# ---------------------------------------------------------------- IO-Link model
def cks6(x):
    """A.1.6 equations (A.1): 8-bit XOR -> 6-bit checksum."""
    d = [(x >> i) & 1 for i in range(8)]
    out = [d[1] ^ d[0], d[3] ^ d[2], d[5] ^ d[4], d[7] ^ d[6],
           d[6] ^ d[4] ^ d[2] ^ d[0], d[7] ^ d[5] ^ d[3] ^ d[1]]
    return sum(v << i for i, v in enumerate(out))


def checksum(octets):
    """Seed 0x52 XOR every octet (the check octet with its checksum bits 0)."""
    x = 0x52
    for o in octets:
        x ^= o
    return cks6(x)


def master_msg(mc, od=None, mtype=0, bad_ck=False):
    ckt = mtype << 6
    octs = [mc, ckt] + ([] if od is None else [od])
    ck = checksum(octs) ^ (1 if bad_ck else 0)
    return [mc, ckt | ck] + ([] if od is None else [od])


def uart_bits(o, bad_parity=False):
    data = [(o >> i) & 1 for i in range(8)]
    par = (sum(data) % 2) ^ bad_parity  # even parity: total of data + parity even
    return [0] + data + [par, 1]


class Master:
    """IO-Link master port model on RXD; the device's answer is read from TXD edges."""

    def __init__(self, b, tbit_ps=TBIT_PS):
        self.b, self.t = b, tbit_ps
        b.drive(RXD, 1)
        self.tx = Edges(b, TXD)
        self.en = Edges(b, TXEN)

    async def wurq(self, us=80):
        self.b.drive(RXD, 0)
        await Timer(round(us * 1e6), unit="ps")
        self.b.drive(RXD, 1)

    async def send(self, octets, gap_bits=0.0, bad_parity_at=None):
        for k, o in enumerate(octets):
            for v in uart_bits(o, bad_parity_at == k):
                self.b.drive(RXD, v)
                await Timer(self.t, unit="ps")
            if gap_bits and k < len(octets) - 1:
                await Timer(round(gap_bits * self.t), unit="ps")
        return now_clk()  # end of the last stop bit

    async def transact(self, octets, n_reply, **kw):
        """Send a message, collect up to n_reply octets. Returns (octets, timing dict)."""
        e0 = len(self.tx.ev)
        end = await self.send(octets, **kw)
        await Timer(round((12 + 11 * n_reply + 3 * n_reply) * self.t), unit="ps")
        return decode_uart(self.tx.ev[e0:], self.tx.level_at(end)), end


def decode_uart(ev, idle_level):
    """UART frames from the recorded TXD edges: sample each bit at its middle from the
    start bit's falling edge (bit widths from the device's own T_BIT, checked apart)."""
    frames = []
    i = 0
    while i < len(ev):
        c, v = ev[i]
        if v != 0:
            i += 1
            continue
        start = c
        bits = []
        for k in range(11):
            t = start + (k + 0.5) * TBIT_CLK
            lv = 1
            for cc, vv in ev:
                if cc > t:
                    break
                lv = vv
            bits.append(lv)
        frames.append((start, bits))
        while i < len(ev) and ev[i][0] < start + 10.5 * TBIT_CLK:
            i += 1
    return frames


def frame_value(bits):
    assert bits[0] == 0 and bits[10] == 1, f"start/stop {bits}"
    data = bits[1:9]
    assert sum(data + [bits[9]]) % 2 == 0, f"parity {bits}"
    return sum(v << i for i, v in enumerate(data))


def fw_text():
    with open(FW, encoding="utf8") as f:
        return f.read()


async def start(dut, data_extra=None):
    b = Bench(dut)
    await b.start()
    m = Master(b)
    data = {DST: 0, MWU: 0, MOK: 0, MERR: 0}
    for a, v in PAGE1.items():
        data[PAGE + a] = v
    data.update(data_extra or {})
    nw, _ = await load(b, fw_text(), 1, data=data)
    await ClockCycles(dut.clk, 200)
    return b, m, len(nw)


class Checker:
    """Times every answer: tA (end of the master's stop bit to the start bit, 1 to 10
    T_BIT), t2 (0 to 3 T_BIT), every bit of the answer exactly 1302 clocks."""

    def __init__(self, m):
        self.m, self.ta, self.widths = m, [], set()

    async def read(self, mc, od=None, **kw):
        return await self.do(master_msg(mc, od, **{k: v for k, v in kw.items() if k in ("mtype", "bad_ck")}),
                             1 if od is None else 0, **{k: v for k, v in kw.items() if k not in ("mtype", "bad_ck")})

    async def do(self, octs, n_od, expect=True, **kw):
        e0 = len(self.m.tx.ev)
        frames, end = await self.m.transact(octs, n_od + 1, **kw)
        if not expect:
            assert frames == [], f"answered {frames} to {octs}"
            return None
        assert len(frames) == n_od + 1, f"{len(frames)} octets to {[hex(o) for o in octs]}"
        ta = (frames[0][0] - end) / TBIT_CLK
        assert 1.0 <= ta <= 10.0, f"tA {ta:.2f} T_BIT"
        self.ta.append(round(ta, 3))
        for a, bb in zip(frames, frames[1:]):
            t2 = (bb[0] - a[0]) / TBIT_CLK - 11
            assert -0.01 <= t2 <= 3.0, f"t2 {t2:.2f} T_BIT"
        ev = self.m.tx.ev[e0:]
        for (c0, v0), (c1, _) in zip(ev, ev[1:]):
            self.widths.add((c1 - c0) % 1302)
        vals = [frame_value(f[1]) for f in frames]
        cks = vals[-1]
        assert cks & 0xC0 == 0, f"CKS flags {cks:02x}"
        assert cks & 0x3F == checksum(vals[:-1] + [cks & 0xC0]), f"CKS {cks:02x} for {vals}"
        return vals[0] if n_od else cks


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_iolink_model(dut):
    """The model alone: read MinCycleTime is A2 00; a device answer OD 05 has CKS 2E; the
    compression keeps a one-bit change visible."""
    assert master_msg(0xA2) == [0xA2, 0x00]
    assert checksum([0x05, 0x00]) == 0x2E
    for x in range(256):
        for k in range(8):
            assert cks6(x) != cks6(x ^ (1 << k))
    assert uart_bits(0x01) == [0, 1, 0, 0, 0, 0, 0, 0, 0, 1, 1]
    dut._log.info("IOL model: A2 00, CKS 2E for OD 05, single-bit changes always change the checksum")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_iolink_startup(dut):
    """Wake-up, then the master's start-up as the specification orders it: MinCycleTime,
    the communication parameters 0x02-0x06, the identification 0x07-0x0D, MasterIdent,
    MasterCycleTime, DevicePreoperate, DeviceOperate; a read-only write, another channel;
    every answer timed to the clock."""
    b, m, nw = await start(dut)
    ck = Checker(m)
    await m.wurq(80)
    await Timer(round(30 * TBIT_PS), unit="ps")  # T_DMT
    assert (await mem(b, DST))[0] == 1
    assert await ck.read(0xA2) == PAGE1[0x02], "MinCycleTime"
    for a in range(0x02, 0x0E):
        assert await ck.read(0xA0 | a) == PAGE1[a], f"page address {a:#x}"
    await ck.read(0x20, 0x95)  # MasterIdent
    await ck.read(0x21, 0x32)  # MasterCycleTime
    assert await ck.read(0xA1) == 0x32
    await ck.read(0x20, 0x9A)
    assert (await mem(b, DST))[0] == 2, "PREOPERATE"
    await ck.read(0x24, 0x99)  # RevisionID is read only
    assert await ck.read(0xA4) == 0x11
    assert await ck.read(0xC2) == 0, "diagnosis channel reads 0"
    await ck.read(0x30, 0xAB)  # page 2
    assert await ck.read(0xB0) == 0xAB
    await ck.read(0x20, 0x99)
    assert (await mem(b, DST))[0] == 3, "OPERATE"
    c = await mem(b, MWU, 3)
    assert c == [1, 23, 0], f"counters {c}"
    assert ck.widths == {0}, f"answer edges off the 1302-clock grid: {ck.widths}"
    assert await late(b) == (0, 0)
    dut._log.info(f"IOL startup: 23 messages answered right, states 1 -> 2 -> 3; tA {sorted(set(ck.ta))} "
                  f"T_BIT; every answer edge on the 1302-clock bit grid; words {nw}")


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_iolink_errors(dut):
    """Wake-up pulses of 50 and 120 us ignored, 85 us taken (and 75 us after Fallback); no
    answer to a wrong checksum, a parity error, M-sequence TYPE_1, an octet 3 T_BIT late;
    master bit rate +-0.1 %; Fallback returns to SIO."""
    b, m, _ = await start(dut)
    ck = Checker(m)
    for us, want in ((50, 0), (120, 0), (85, 1)):
        await m.wurq(us)
        await Timer(100, unit="us")
        got = (await mem(b, MWU))[0]
        assert got == want, f"wake-up {us} us: MWU {got}, want {want}"
    dut._log.info("IOL errors: wake-up 50 and 120 us ignored, 85 us taken")
    await Timer(round(30 * TBIT_PS), unit="ps")
    await ck.read(0xA2)
    await ck.do(master_msg(0xA2, bad_ck=True), 1, expect=False)
    await ck.do(master_msg(0xA2), 1, expect=False, bad_parity_at=1)
    await ck.do(master_msg(0xA2, mtype=1), 1, expect=False)
    await ck.do(master_msg(0x21, 0x10), 0, expect=False, gap_bits=3)
    merr = (await mem(b, MERR))[0]
    assert merr >= 4, f"MERR {merr}"
    await Timer(round(20 * TBIT_PS), unit="ps")
    for ppm in (-1000, 1000):
        m.t = round(TBIT_PS * (1 + ppm / 1e6))
        assert await ck.read(0xA4) == 0x11, f"bit rate {ppm} ppm"
    m.t = TBIT_PS
    await ck.read(0x20, 0x5A)  # Fallback
    assert (await mem(b, DST))[0] == 0, "SIO after Fallback"
    await m.wurq(75)
    await Timer(round(30 * TBIT_PS), unit="ps")
    assert await ck.read(0xA2) == PAGE1[0x02]
    assert (await mem(b, MWU))[0] == 2
    assert await late(b) == (0, 0)
    dut._log.info(f"IOL errors: wrong checksum, parity, TYPE_1 and a 3 T_BIT gap not answered (MERR {merr}); "
                  f"+-0.1 % taken; Fallback to SIO and back; tA {sorted(set(ck.ta))} T_BIT")
