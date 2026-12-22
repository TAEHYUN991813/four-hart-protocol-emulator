# Microchip 93LC46B 데이터시트(DS20001749K)로 쓴 독립 EEPROM 모델과 Microwire host 로 eeprom93.pe 의 명령, 연속 읽기, busy/ready, TPD·TCZ·TSV 를 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/eeprom93.md), COCOTB_TEST_MODULES=test_eeprom93;
MW_FW selects another firmware file (controls).

The model and the host are written from Microchip DS20001749K, "93AA46A/B/C, 93LC46A/B/C,
93C46A/B/C 1K Microwire Compatible Serial EEPROM" (2002-2013), for the 93LC46B (x16):
- Table 1-3: instructions for x16, start bit 1, opcode 2 bits, address A5..A0, data
  D15..D0; READ 10, WRITE 01, ERASE 11, EWEN 00 11xxxx, EWDS 00 00xxxx, ERAL 00 10xxxx,
  WRAL 00 01xxxx + data.
- 2.0 / 2.1: data in on the CLK rise; the start bit is the first rise with CS and DI
  high; an instruction runs only when all its bits came in; DO high-Z except when
  reading or showing the status; DO high-Z at the CS fall.
- 2.4 to 2.9: on 93AA/93LC the self-timed cycle starts at the CS fall after the last bit;
  CS high (after at least 250 ns low) shows DO low while busy, high when ready; a start
  bit after the cycle clears the status. 2.6: EWDS at power up; WRITE, ERASE, ERAL, WRAL
  need EWEN. 2.7: READ gives a dummy 0, then the words while CS stays high, DO changing
  on the CLK rise.
- Table 1-2 (2.5 V <= VCC < 4.5 V column): FCLK 2 MHz, TCKH 250 ns, TCKL 200 ns, TCSS
  100 ns, TCSL 250 ns, TDIS and TDIH 100 ns; TPD 250 ns, TCZ 200 ns, TSV 300 ns; TWC
  6 ms, TEC 6 ms and TWL 15 ms (the last two given at 4.5 V and up).
Only the host interface (pins, the array in the frame buffer, the programming time
setting, the counters) is taken from docs/eeprom93.md. Results are printed as 'MW ...'
lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, First, ReadOnly, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("MW_FW", os.path.join(HERE, "..", "firmware", "eeprom93.pe"))
CS, CLK, DI, DO = 0, 1, 2, 3
S_TWH, C_PRG, C_REF = 0x02, 0x08, 0x09
TPD, TCZ, TSV = 200 * 0 + 250, 200, 300            # ns
TWC_MAX = 6.0                                        # ms


def now():
    return get_sim_time("ps")


class Model:
    """93LC46B seen from the bus (sections 2.1 to 2.9)."""

    def __init__(self, words):
        self.mem = list(words)
        self.ewen = False

    def run(self, bits, cs_fall=True):
        """bits after the start bit; returns the words a READ gives (or None)."""
        if len(bits) < 8:
            return None
        op, addr = bits[0] << 1 | bits[1], int("".join(map(str, bits[2:8])), 2)
        data = int("".join(map(str, bits[8:24])), 2) if len(bits) >= 24 else None
        if op == 2:
            return addr
        if op == 0:
            sub = addr >> 4
            if sub == 3:
                self.ewen = True
            elif sub == 0:
                self.ewen = False
            elif sub == 2 and self.ewen:
                self.mem = [0xFFFF] * 64
                return "cycle"
            elif sub == 1 and data is not None and self.ewen:
                self.mem = [data] * 64
                return "cycle"
            return None
        if not self.ewen:
            return None
        if op == 1 and data is not None:
            self.mem[addr] = data
            return "cycle"
        if op == 3:
            self.mem[addr] = 0xFFFF
            return "cycle"
        return None


class Host:
    """Microwire host: DI changed in the middle of CLK low, DO read just before the next
    rise. Records every DO change and the chip's DO enable with times."""

    def __init__(self, b, khz=1000):
        self.b, self.dut = b, b.dut
        self.half = round(1e9 / khz / 2)
        for p, v in ((CS, 0), (CLK, 0), (DI, 0)):
            b.drive(p, v)
        self.ev = []                # (time, DO level, DO driven)
        self.rises = []             # CLK rise times
        self.cs = []                # (time, level)
        self.worst = []             # timing values over their limits: (name, us, ns)
        self.status_rises = []      # CS rises of status checks (TSV)
        cocotb.start_soon(self._watch())

    async def _watch(self):
        d = self.dut
        while True:
            await First(Edge(d.p3), Edge(d.uio_oe))
            await ReadOnly()
            self.ev.append((now(), int(d.p3.value), int(d.uio_oe.value) >> DO & 1))

    async def cs_set(self, v, gap_ns=300):
        await Timer(gap_ns, unit="ns")
        self.b.drive(CS, v)
        self.cs.append((now(), v))
        await Timer(gap_ns, unit="ns")

    async def clock(self, di):
        """One CLK period: DI set, rise, return DO as seen just before the next rise."""
        self.b.drive(DI, di)
        await Timer(self.half, unit="ps")
        self.b.drive(CLK, 1)
        self.rises.append(now())
        await Timer(self.half, unit="ps")
        self.b.drive(CLK, 0)
        await Timer(self.half // 2, unit="ps")
        v = self.b.level(DO)
        await Timer(self.half - self.half // 2, unit="ps")
        return v

    async def instr(self, bits, read_words=0, lead=0, end=True):
        """CS high, `lead` leading 0s, start bit, the bits; then read_words x 16 bits.
        Returns (dummy bit, words)."""
        await self.cs_set(1)
        self.b.drive(CLK, 0)
        for _ in range(lead):
            await self.clock(0)
        await self.clock(1)
        outs = []
        for bit in bits:
            outs.append(await self.clock(bit))
        words = []
        for _ in range(read_words):
            w = 0
            for _ in range(16):
                w = w << 1 | await self.clock(0)
            words.append(w)
        if end:
            await self.cs_set(0)
        return (outs[-1] if outs else None), words

    async def status(self, timeout_ms=10):
        """CS high: DO low while busy; returns the time (ms) until it reads high."""
        await self.cs_set(1)
        self.status_rises.append(self.cs[-1][0])
        t0 = now()
        while self.b.level(DO) == 0:
            assert now() - t0 < timeout_ms * 1e9, "busy too long"
            await Timer(1, unit="us")
        return (now() - t0) / 1e9


def bits_of(v, n):
    return [v >> (n - 1 - i) & 1 for i in range(n)]


def ins(op, addr=0, data=None):
    b = bits_of(op, 2) + bits_of(addr, 6)
    return b + (bits_of(data, 16) if data is not None else [])


EWEN, EWDS, ERAL, WRAL = ins(0, 0x30), ins(0, 0x00), ins(0, 0x20), lambda d: ins(0, 0x10, d)


async def boot(dut, words, settings=None):
    b = Bench(dut)
    await b.start()
    with open(FW, encoding="utf8") as f:
        prog, labels = assemble(f.read())
    await b.xfer([0x01, 0])
    await b.load(prog)
    h1 = labels.get("hart1", 0)
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await b.xfer([0x12, 0x00] + [0] * 16)
    for addr, data in (settings or {}).items():
        await b.xfer([0x12, addr] + list(data))
    await b.xfer([0x40, 0] + [x for w in words for x in (w >> 8, w & 0xFF)])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 3])
    await ClockCycles(dut.clk, 100)
    return b, len(prog)


async def array(b):
    raw = (await b.xfer([0x32, 0] + [0] * 128))[2:]
    return [raw[2 * i] << 8 | raw[2 * i + 1] for i in range(64)]


async def mem(b, addr, n=1):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


def timing(h):
    """TPD after every CLK rise that changed DO, TCZ after every CS fall, TSV after every
    CS rise of a status check (2.4 to 2.9)."""
    tpd, tcz, tsv = [], [], []
    for t, lv, oe in h.ev:
        if not oe:
            continue
        prev = [r for r in h.rises if r <= t]
        # every DO change of the whole CLK period after a rise counts (up to the next
        # rise), unless CS changed in between (status and high-Z: TSV and TCZ below)
        if prev and t - prev[-1] < 2 * h.half and not any(prev[-1] < tc <= t for tc, _ in h.cs):
            tpd.append((t - prev[-1]) / 1000)
            if tpd[-1] > TPD:
                h.worst.append(("TPD", t / 1e6, tpd[-1]))
    for tc, v in h.cs:
        if v == 1 and tc not in h.status_rises:
            continue
        if v == 0:
            off = [t for t, lv, oe in h.ev if t >= tc and not oe]
            on_before = [oe for t, lv, oe in h.ev if t < tc]
            if on_before and on_before[-1]:
                tcz.append((off[0] - tc) / 1000)
        else:
            on = [t for t, lv, oe in h.ev if t >= tc and oe]
            if on and on[0] - tc < 1e6:
                nxt = [t for t, _ in h.cs if t > tc]
                if not nxt or on[0] < nxt[0]:
                    tsv.append((on[0] - tc) / 1000)
                    if tsv[-1] > TSV:
                        h.worst.append(("TSV", tc / 1e6, tsv[-1]))
    return tpd, tcz, tsv


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_mw_ops(dut):
    """Every instruction at 1 MHz against the model: READ with its dummy 0 and a
    sequential read across the wrap, WRITE/ERASE refused under EWDS, EWEN, WRITE with
    busy/ready, a start bit after ready (status cleared), ERASE, WRAL, ERAL, EWDS, an
    instruction cut short, leading 0s; the array compared at the end."""
    rnd = random.Random(7)
    init = [rnd.randrange(0x10000) for _ in range(64)]
    b, words = await boot(dut, init, {S_TWH: [0x30, 0xD4]})        # 12500 ticks, 0.5 ms
    h = Host(b)
    m = Model(init)
    log = []
    dummy, got = await h.instr(ins(2, 5), read_words=1)
    if not (dummy == 0 and got == [m.mem[5]]):
        st = await b.status()
        assert False, f"first READ {dummy} {got}; status {st}; mem {await mem(b, 0, 8)}"
    dummy, got = await h.instr(ins(2, 62), read_words=4, lead=3)
    assert got == [m.mem[62], m.mem[63], m.mem[0], m.mem[1]], f"sequential read {got}"
    for x in (ins(1, 7, 0x1234), ins(3, 8)):
        await h.instr(x)
        assert m.run(x) is None
        await h.cs_set(1)
        assert int(dut.uio_oe.value) >> DO & 1 == 0, "status shown after a refused instruction"
        await h.cs_set(0)
    await h.instr(EWEN)
    m.run(EWEN)
    cyc = []
    x = ins(1, 7, 0x1234)
    await h.instr(x)
    m.run(x)
    cyc.append(("WRITE", await h.status()))
    # a start bit while CS is still high after ready: the READ is decoded
    await h.clock(1)
    out = []
    for bit in ins(2, 7):
        out.append(await h.clock(bit))
    w = 0
    for _ in range(16):
        w = w << 1 | await h.clock(0)
    await h.cs_set(0)
    assert out[-1] == 0 and w == 0x1234, f"read after the status {w:#06x}"
    x = ins(3, 9)
    await h.instr(x)
    m.run(x)
    cyc.append(("ERASE", await h.status()))
    await h.cs_set(0)
    _, got = await h.instr(ins(2, 9), read_words=1)
    assert got == [0xFFFF]
    x = WRAL(0xA55A)
    await h.instr(x)
    m.run(x)
    cyc.append(("WRAL", await h.status()))
    await h.cs_set(0)
    _, got = await h.instr(ins(2, 0), read_words=64)
    assert got == m.mem, "WRAL"
    x = ERAL
    await h.instr(x)
    m.run(x)
    cyc.append(("ERAL", await h.status()))
    await h.cs_set(0)
    x = ins(1, 3, 0x0F0F)
    await h.instr(x)
    m.run(x)
    cyc.append(("WRITE 3", await h.status()))
    await h.cs_set(0)
    await h.instr(EWDS)
    m.run(EWDS)
    x = ins(1, 4, 0x4444)
    await h.instr(x)
    assert m.run(x) is None
    # cut short: CS falls after 12 of the 16 data bits (EWEN again first)
    await h.instr(EWEN)
    m.run(EWEN)
    await h.instr(ins(1, 5, 0x5555)[:20])
    await h.cs_set(1)
    assert int(dut.uio_oe.value) >> DO & 1 == 0, "a cut WRITE started a cycle"
    await h.cs_set(0)
    assert await array(b) == m.mem, "array differs from the model"
    for name, ms in cyc:
        assert 0.45 <= ms <= TWC_MAX, f"{name} busy {ms:.3f} ms"
    cnt = await mem(b, C_PRG, 2)
    assert cnt == [5, 3], f"counters {cnt}"
    tpd, tcz, tsv = timing(h)
    if h.worst:
        t0 = h.worst[0][1] * 1e6
        dut._log.info(f"events near {h.worst[0]}: {[(round((t - t0) / 1000), lv, oe) for t, lv, oe in h.ev if t0 - 3e6 < t < t0 + 3e6]}"
                      f" cs {[(round((t - t0) / 1000), v) for t, v in h.cs if t0 - 3e6 < t < t0 + 3e6]}")
    assert max(tpd) <= TPD and max(tcz) <= TCZ and max(tsv) <= TSV, (max(tpd), max(tcz), max(tsv), h.worst)
    dut._log.info(f"MW ops at 1 MHz: READ, sequential READ across 63 -> 0, refused WRITE/ERASE under EWDS, "
                  f"{', '.join(f'{n} busy {t:.3f} ms' for n, t in cyc)}, READ after a start bit in the status, "
                  f"cut WRITE ignored, array equals the model; TPD {min(tpd):.0f}..{max(tpd):.0f} ns "
                  f"({len(tpd)} edges), TCZ {min(tcz):.0f}..{max(tcz):.0f} ns, TSV {min(tsv):.0f}..{max(tsv):.0f} ns; "
                  f"counters {cnt}; words {words}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_mw_2mhz(dut):
    """FCLK 2 MHz (TCKH = TCKL = 250 ns): EWEN, WRITE, status, READ of 8 words."""
    init = list(range(0x100, 0x140))
    b, _ = await boot(dut, init)
    h = Host(b, khz=2000)
    m = Model(init)
    await h.instr(EWEN)
    m.run(EWEN)
    x = ins(1, 2, 0xBEEF)
    await h.instr(x)
    m.run(x)
    t = await h.status()
    await h.cs_set(0)
    _, got = await h.instr(ins(2, 0), read_words=8)
    assert got == m.mem[:8], [hex(g) for g in got]
    tpd, tcz, tsv = timing(h)
    assert max(tpd) <= TPD and max(tcz) <= TCZ and max(tsv) <= TSV, (max(tpd), max(tcz), max(tsv))
    dut._log.info(f"MW 2 MHz: write and 8-word read right, busy {t:.3f} ms (default 1 ms); TPD <= {max(tpd):.0f} ns, "
                  f"TCZ <= {max(tcz):.0f} ns, TSV <= {max(tsv):.0f} ns")
