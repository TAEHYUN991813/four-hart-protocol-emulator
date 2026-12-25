# MDIO(Clause 22) 관리 프레임 규칙으로 쓴 PHY 모델, STA 모델, 버스 판독기로 mdio.pe 의 STA, PHY, 한 칩 루프백을 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/mdio.md), COCOTB_TEST_MODULES=test_mdio.

The original IEEE 802.3 Clause 22 text was not available. The models are written from
the Clause 22 management interface as the TI DP83848C datasheet (SNLS266E, March 2015)
describes it, not from the firmware:
- 6.4.3.2, Table 6-4: frame <idle><01><op><AAAAA><RRRRR><turnaround><16 data><idle>,
  read op 10 with turnaround <Z0>, write op 01 with turnaround <10>, MSB first.
- 6.4.3.2: 32 contiguous ones on MDIO with 32 MDC cycles before any transaction (driven
  by the STA or the pull-up while MDC runs); a PHY waits for them before it responds,
  and an invalid start, opcode or turnaround needs them again. The PHY model here has no
  preamble suppression (6.4.3.3 is optional), so every frame needs 32 ones.
- 6.4.3.2: no device drives MDIO during the first turnaround bit of a read; the PHY
  drives 0 in the second and then the data. MDIO needs a pull-up (idle and turnaround
  read 1), so an STA sees a missing PHY as 1 in the second turnaround bit.
- Figures 6-2, 6-3 and the MII serial management timing table: MDIO is sampled on the
  rising edge of MDC; input setup 10 ns and hold 10 ns (T2.3.2, T2.3.3); the PHY output
  follows the rising edge (T2.3.1, 0 to 30 ns for the DP83848C); MDC 2.5 MHz typical.
Only the host interface of the firmware (FIFO bytes, data memory addresses of the
settings and the register file) is taken from its document. Lines start with 'MDIO'.
"""
import bisect
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import late_on_purpose, no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("MDIO_FW", os.path.join(HERE, "..", "firmware", "mdio.pe"))
MDC, MDIO = 2, 3
TICK_PS = 40000
PHYAD_ADDR, HALF_ADDR, REGH, REGL = 0x00, 0x01, 0xA0, 0xC0

# Controls: each one is a text change of the firmware, picked with MDIO_MUTANT=name.
MUTANTS = {
    "m1_phy_any_address": ("        cmp r2, r5\n        jnz other\n", "        cmp r2, r5\n"),
    "m2_phy_preamble_31": ("hunt:   ldi r1, 32", "hunt:   ldi r1, 31"),
    "m3_phy_drives_ta1": ("        waitp MDC, 0            ; read: the first turnaround bit, MDIO left alone\n"
                          "        waitp MDC, 1\n        low MDIO",
                          "        low MDIO\n        waitp MDC, 0\n        waitp MDC, 1"),
    "m4_sta_no_answer_check": ("        shin r0, MDIO           ; r0 = 1: no PHY answered\n",
                               "        nop\n"),
    "m5_sta_preamble_31": ("        ldi r0, 0xFF\n        ldi r1, 32\n", "        ldi r0, 0xFF\n        ldi r1, 31\n"),
}


def fw_text():
    with open(FW, encoding="utf8") as f:
        text = f.read()
    m = os.environ.get("MDIO_MUTANT")
    if m:
        old, new = MUTANTS[m]
        assert text.count(old) == 1, m
        text = text.replace(old, new)
    return text


def now():
    return get_sim_time("ps")


async def wait_until(t):
    dt = round(t - now())
    if dt > 0:
        await Timer(dt, unit="ps")


class Hist:
    """Edge history of one level, with the level just before a time."""

    def __init__(self, v):
        self.t, self.v = [now()], [v]

    def add(self, v):
        if v != self.v[-1]:
            self.t.append(now())
            self.v.append(v)

    def before(self, t):
        i = bisect.bisect_left(self.t, t) - 1
        return self.v[max(i, 0)]

    def at(self, t):
        i = bisect.bisect_right(self.t, t) - 1
        return self.v[max(i, 0)]

    def edges(self, t0, t1):
        i, j = bisect.bisect_left(self.t, t0), bisect.bisect_left(self.t, t1)
        return list(zip(self.t[i:j], self.v[i:j]))


# ---------------------------------------------------------------- bus record
class Bus:
    """MDC and MDIO as the pins show them, with who drives MDIO: the chip (uio_oe) or a
    model (ext_oe). Both at once is a conflict."""

    def __init__(self, b):
        self.b = b
        dut = b.dut
        self.mdc = Hist(b.level(MDC))
        self.dio = Hist(b.level(MDIO))
        self.chip = Hist((int(dut.uio_oe.value) >> MDIO) & 1)
        self.ext = Hist(0)
        self.conflicts = []
        self.tasks = [cocotb.start_soon(self._line(MDC, self.mdc)), cocotb.start_soon(self._line(MDIO, self.dio)),
                      cocotb.start_soon(self._oe())]

    async def _line(self, pin, h):
        line = self.b.line(pin)
        while True:
            await Edge(line)
            h.add(int(line.value))

    async def _oe(self):
        oe = self.b.dut.uio_oe
        while True:
            await Edge(oe)
            self.chip.add((int(oe.value) >> MDIO) & 1)
            self._check()

    def _check(self):
        if self.chip.v[-1] and self.ext.v[-1]:
            self.conflicts.append(now())

    def drive_mdio(self, v):
        self.b.drive(MDIO, v)
        self.ext.add(0 if v is None else 1)
        self._check()

    def stop(self):
        for t in self.tasks:
            t.cancel()

    def rises(self, t0, t1):
        return [t for t, v in self.mdc.edges(t0, t1) if v == 1]

    def frames(self, t0, t1=None):
        """Frames between t0 and t1 as a PHY without preamble suppression reads them:
        32 or more ones, then 01, op, PHYAD, REGAD, turnaround, data. For each bit: the
        level before the rising edge, and whether the chip or a model drove MDIO then."""
        t1 = now() if t1 is None else t1
        bits = [(t, self.dio.before(t), self.chip.before(t), self.ext.before(t)) for t in self.rises(t0, t1)]
        out, ones, i = [], 0, 0
        while i < len(bits):
            if bits[i][1] == 1:
                ones += 1
                i += 1
                continue
            if ones >= 32 and i + 32 <= len(bits) and bits[i + 1][1] == 1:
                f = bits[i + 2: i + 32]
                val = lambda a, n: sum(f[a + k][1] << (n - 1 - k) for k in range(n))  # noqa: E731
                out.append({"t": bits[i][0], "pre": ones, "op": val(0, 2), "phy": val(2, 5), "reg": val(7, 5),
                            "ta": (f[12][1], f[13][1]), "ta_drv": ((f[12][2], f[12][3]), (f[13][2], f[13][3])),
                            "data": val(14, 16), "rise": [x[0] for x in bits[i:i + 32]],
                            "data_drv": [(x[2], x[3]) for x in f[14:30]]})
                i += 32
            else:
                i += 1
            ones = 0
        return out

    def mdc_times(self, t0, t1):
        """Shortest MDC high and low phase and period between t0 and t1, in ns."""
        e = self.mdc.edges(t0, t1)
        hi = [(e[k + 1][0] - e[k][0]) / 1000 for k in range(len(e) - 1) if e[k][1] == 1]
        lo = [(e[k + 1][0] - e[k][0]) / 1000 for k in range(len(e) - 1) if e[k][1] == 0]
        r = [t for t, v in e if v == 1]
        per = [(r[k + 1] - r[k]) / 1000 for k in range(len(r) - 1)]
        return (min(hi) if hi else None, min(lo) if lo else None, min(per) if per else None)

    def setup_hold(self, rises):
        """Smallest MDIO setup before and hold after the given MDC rises, in ns."""
        su, ho = None, None
        for r in rises:
            i = bisect.bisect_left(self.dio.t, r)
            before = (r - self.dio.t[i - 1]) / 1000 if i > 0 else None
            after = (self.dio.t[i] - r) / 1000 if i < len(self.dio.t) else None
            if before is not None:
                su = before if su is None else min(su, before)
            if after is not None:
                ho = after if ho is None else min(ho, after)
        return su, ho


# ---------------------------------------------------------------- PHY model
class PhyModel:
    """A PHY without preamble suppression (DP83848C 6.4.3.2): 32 or more ones, start 01,
    op 10 or 01, its address, a register; on a read it leaves MDIO alone for the first
    turnaround bit and drives 0 in the second, then the 16 data bits, each `delay` ps
    after a rising edge of MDC, and releases MDIO after the last one. A write needs the
    turnaround 10. An invalid start, op or turnaround, or another address, ends the frame;
    the PHY then counts ones again from zero. With drive=False it only predicts: `log`
    gets ('read'|'write', reg, value) for every frame it would take."""

    def __init__(self, bus, addr, regs=None, delay=10_000, drive=True):
        self.bus, self.addr, self.delay, self.drive = bus, addr, delay, drive
        self.regs = list(regs) if regs else [0] * 32
        self.log = []
        self.task = cocotb.start_soon(self._run())

    def stop(self):
        self.task.cancel()

    async def _out(self, v):
        if self.delay:
            await Timer(self.delay, unit="ps")
        if self.drive:
            self.bus.drive_mdio(v)

    async def _bit(self, line):
        await RisingEdge(line)
        return self.bus.dio.before(now())

    async def _run(self):
        line = self.bus.b.line(MDC)
        while True:
            ones = 0
            while True:  # preamble
                v = await self._bit(line)
                if v:
                    ones += 1
                elif ones >= 32:
                    break
                else:
                    ones = 0
            if not await self._bit(line):
                continue  # <00>: not a start
            op = (await self._bit(line)) << 1 | await self._bit(line)
            if op not in (1, 2):
                continue
            phy = 0
            for _ in range(5):
                phy = phy << 1 | await self._bit(line)
            reg = 0
            for _ in range(5):
                reg = reg << 1 | await self._bit(line)
            if phy != self.addr:
                for _ in range(18):
                    await RisingEdge(line)
                continue
            if op == 2:
                await RisingEdge(line)  # first turnaround bit: high impedance
                cocotb.start_soon(self._out(0))
                v = self.regs[reg]
                for k in range(15, -1, -1):
                    await RisingEdge(line)
                    cocotb.start_soon(self._out((v >> k) & 1))
                await RisingEdge(line)
                cocotb.start_soon(self._out(None))
                self.log.append(("read", reg, v))
            else:
                ta = (await self._bit(line)) << 1 | await self._bit(line)
                v = 0
                for _ in range(16):
                    v = v << 1 | await self._bit(line)
                if ta == 2:
                    self.regs[reg] = v
                    self.log.append(("write", reg, v))


# ---------------------------------------------------------------- STA model
class StaModel:
    """An STA: MDC low `lo` ps and high `hi` ps; MDIO changes at the falling edge, or
    `hold` ps after the rising edge when given; reads PHY data at the rising edge."""

    def __init__(self, bus, hi=200_000, lo=200_000, hold=None):
        self.bus, self.hi, self.lo, self.hold = bus, hi, lo, hold
        bus.b.drive(MDC, 0)
        bus.drive_mdio(None)

    async def _bits(self, seq):
        """seq: (v, sample) per MDC period, v = 0 or 1 to drive, None to release, 'keep'
        to leave MDIO alone; sample = read MDIO just before the rising edge. Without
        `hold` MDIO changes at the falling edge that starts the bit; with it, `hold` ps
        after the rising edge of the bit before."""
        b = self.bus.b
        out = []
        if self.hold is not None and seq[0][0] != "keep":
            self.bus.drive_mdio(seq[0][0])
        for k, (v, sample) in enumerate(seq):
            b.drive(MDC, 0)
            t = now()
            if self.hold is None and v != "keep":
                self.bus.drive_mdio(v)
            await wait_until(t + self.lo)
            if sample:
                out.append(self.bus.dio.before(now()))
            b.drive(MDC, 1)
            t = now()
            if self.hold is not None and k + 1 < len(seq) and seq[k + 1][0] != "keep":
                await wait_until(t + self.hold)
                self.bus.drive_mdio(seq[k + 1][0])
            await wait_until(t + self.hi)
        return out

    async def frame(self, op, phy, reg, data=0, pre=32, ta=None, idle=1):
        """Send one frame. op 2 read, 1 write (other values are sent as given, as a
        write). Returns (second turnaround bit, data) for a read. idle = MDC periods with
        MDIO released after the frame."""
        bits = [1] * pre + [0, 1, op >> 1 & 1, op & 1]
        bits += [phy >> (4 - k) & 1 for k in range(5)] + [reg >> (4 - k) & 1 for k in range(5)]
        seq = [(v, False) for v in bits]
        if op == 2:
            seq += [(None, False)] + [("keep", True)] * 17
        else:
            seq += [(v, False) for v in (ta or (1, 0))] + [(data >> k & 1, False) for k in range(15, -1, -1)]
        seq += [(None, False)] * idle
        got = await self._bits(seq)
        self.bus.b.drive(MDC, 0)
        await Timer(1, unit="us")
        self.bus.drive_mdio(None)
        await Timer(1, unit="us")
        if op == 2:
            return got[0], sum(v << (15 - k) for k, v in enumerate(got[1:]))
        return None


# ---------------------------------------------------------------- chip side
async def boot(b, phyad=0, half=5, regs=None, harts=3):
    words, labels = assemble(fw_text())
    await b.xfer([0x01, 0])
    await b.load(words)
    h1 = labels["hart1"]
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await b.xfer([0x12, PHYAD_ADDR, phyad, half])
    if regs is not None:
        await b.xfer([0x12, REGH] + [r >> 8 for r in regs] + [r & 0xFF for r in regs])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, harts])
    await ClockCycles(b.dut.clk, 40)
    return len(words), h1


async def chip_regs(b):
    rx = (await b.xfer([0x13, REGH] + [0] * 64))[2:]
    return [rx[k] << 8 | rx[32 + k] for k in range(32)]


async def sta_read(b, phy, reg):
    await b.send([1, phy, reg])
    st, hi, lo = await b.recv(3)
    return st, hi << 8 | lo


async def sta_write(b, phy, reg, v):
    await b.send([2, phy, reg, v >> 8, v & 0xFF])
    return (await b.recv(1))[0]


async def new_bench(dut):
    b = Bench(dut)
    await b.start()
    b.drive(MDC, None)
    return b, Bus(b)


def late_flags(st):
    return st[3] >> 3 & 1, st[3] >> 7 & 1


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_mdio_sta(dut):
    """The chip STA (hart 0 alone, HALF 5 = 2.5 MHz) against two PHY models (addresses 5
    and 17, output 10 ns after the rising edge): reads and writes of several registers of
    each, a read of an address with no PHY (status 1, FFFFh), the frames on the bus
    (preamble, start, op, addresses, turnaround, data), MDC times, MDIO setup and hold."""
    b, bus = await new_bench(dut)
    rng = random.Random(2522)
    regs5 = [rng.randrange(65536) for _ in range(32)]
    regs17 = [rng.randrange(65536) for _ in range(32)]
    n, h1 = await boot(b, half=5, harts=1)
    dut._log.info(f"MDIO firmware {n} words, hart 1 at {h1}")
    p5 = PhyModel(bus, 5, regs5)
    p17 = PhyModel(bus, 17, regs17)
    t0 = now()
    errs, want = [], []
    for phy, model in ((5, p5), (17, p17)):
        for reg in (0, 1, 2, 3, 0x10, 0x1F):
            st, v = await sta_read(b, phy, reg)
            want.append((phy, 2, reg, model.regs[reg]))
            if (st, v) != (0, model.regs[reg]):
                errs.append(f"read {phy}.{reg}: status {st} value {v:#06x}, want 0 {model.regs[reg]:#06x}")
    for phy, model in ((5, p5), (17, p17)):
        for reg, v in ((0, 0x8000), (4, 0x01E1), (0x11, 0xA55A), (0x1F, 0x0001)):
            st = await sta_write(b, phy, reg, v)
            want.append((phy, 1, reg, v))
            if st != 0 or model.regs[reg] != v:
                errs.append(f"write {phy}.{reg}: status {st}, model holds {model.regs[reg]:#06x}")
            st, got = await sta_read(b, phy, reg)
            want.append((phy, 2, reg, v))
            if (st, got) != (0, v):
                errs.append(f"read back {phy}.{reg}: {st} {got:#06x}")
    other = [m.regs[:] for m in (p5, p17)]
    for phy in (6, 0, 31):
        st, v = await sta_read(b, phy, 1)
        want.append((phy, 2, 1, 0xFFFF))
        if (st, v) != (1, 0xFFFF):
            errs.append(f"read of absent PHY {phy}: status {st} value {v:#06x}, want 1 0xffff")
        st = await sta_write(b, phy, 2, 0x1234)
        want.append((phy, 1, 2, 0x1234))
    t1 = now()
    if [m.regs for m in (p5, p17)] != other:
        errs.append("a write to an absent address changed a model")
    frs = bus.frames(t0, t1)
    got = [(f["phy"], f["op"], f["reg"], f["data"]) for f in frs]
    if got != want:
        errs.append(f"frames on the bus differ: {len(frs)} read, first difference "
                    f"{next(((g, w) for g, w in zip(got, want) if g != w), None)}")
    sta_rises = []
    for f in frs:
        if f["pre"] < 32:
            errs.append(f"preamble {f['pre']}")
        if f["op"] == 1:
            if f["ta"] != (1, 0) or f["ta_drv"] != ((1, 0), (1, 0)):
                errs.append(f"write turnaround {f['ta']} drivers {f['ta_drv']}")
            sta_rises += f["rise"]
        else:
            if f["ta_drv"][0] != (0, 0):
                errs.append(f"read turnaround bit 1 driven {f['ta_drv'][0]}")
            sta_rises += f["rise"][:14]
    hi, lo, per = bus.mdc_times(t0, t1)
    su, ho = bus.setup_hold(sta_rises)
    late = late_flags(await b.status())
    dut._log.info(f"MDIO STA: {len(frs)} frames, MDC high >= {hi:.0f} ns, low >= {lo:.0f} ns, period >= "
                  f"{per:.0f} ns; MDIO from the STA: setup >= {su:.0f} ns, hold >= {ho:.0f} ns; conflicts "
                  f"{len(bus.conflicts)}; late {late}; errors {errs[:4]}")
    assert not errs and not bus.conflicts
    assert su >= 10 and ho >= 10 and late[0] == 0


async def sta_speed_case(dut, b, bus, half, delay):
    rng = random.Random(half * 7 + delay)
    await boot(b, half=half, harts=1)
    p = PhyModel(bus, 9, [rng.randrange(65536) for _ in range(32)], delay=delay)
    t0 = now()
    ok = True
    for reg in (0, 7, 0x1A):
        st, v = await sta_read(b, 9, reg)
        ok &= (st, v) == (0, p.regs[reg])
        v = rng.randrange(65536)
        ok &= await sta_write(b, 9, reg, v) == 0 and p.regs[reg] == v
    st, v = await sta_read(b, 10, 0)
    ok &= (st, v) == (1, 0xFFFF)
    hi, lo, per = bus.mdc_times(t0, now())
    late = late_flags(await b.status())[0]
    p.stop()
    return ok, hi, lo, per, late


@cocotb.test(timeout_time=60, timeout_unit="ms")
# the sweep goes on to settings that are late on purpose; the test reads the flag per setting
@late_on_purpose
async def test_mdio_sta_speed(dut):
    """STA with HALF 3 to 8 against a PHY model whose output follows the rising edge by
    10, 30 (DP83848C T2.3.1 maximum), 150 and 250 ns: which settings read and write."""
    b, bus = await new_bench(dut)
    res = {}
    for half in (8, 6, 5, 4, 3):
        for delay_ns in (10, 30, 150, 250):
            ok, hi, lo, per, late = await sta_speed_case(dut, b, bus, half, delay_ns * 1000)
            res[(half, delay_ns)] = ok
            dut._log.info(f"MDIO STA speed: HALF {half} ({1e3 / (2 * half * 40):.2f} MHz), PHY delay {delay_ns} ns: "
                          f"{'pass' if ok else 'FAIL'}; MDC high >= {hi:.0f} low >= {lo:.0f} period >= {per:.0f} ns, "
                          f"late {late}")
    assert res[(5, 30)] and res[(5, 10)]
    assert not bus.conflicts


async def phy_session(dut, phyad, regs, sta_kw=None, harts=2):
    b, bus = await new_bench(dut)
    n, h1 = await boot(b, phyad=phyad, regs=regs, harts=harts)
    sta = StaModel(bus, **(sta_kw or {}))
    ref = PhyModel(bus, phyad, regs, drive=False)
    return b, bus, sta, ref


def phy_frame_check(bus, t0, t1, ref_frames):
    """Turnaround and output timing of the chip PHY in the frames between t0 and t1."""
    errs, delays = [], []
    for f in bus.frames(t0, t1):
        if f["op"] != 2:
            continue
        r = f["rise"]
        took = any(d[0] for d in f["data_drv"]) or f["ta_drv"][1][0]
        if not took:
            continue
        # first turnaround bit (from the rise of REGAD 0 to the rise after it): not driven
        for t, v in bus.chip.edges(r[13], r[14]):
            if v:
                errs.append(f"chip drove MDIO in the first turnaround bit at {t}")
        if f["ta"][1] != 0 or f["ta_drv"][1] != (1, 0):
            errs.append(f"second turnaround bit {f['ta'][1]} drivers {f['ta_drv'][1]}")
        # each driven bit changes after the rise before its sampling rise
        for k in range(14, 31):
            for t, v in bus.dio.edges(r[k], r[k + 1]):
                delays.append((t - r[k]) / 1000)
        off = [t for t, v in bus.chip.edges(r[31], t1) if v == 0]
        if not off:
            errs.append("chip did not release MDIO after the frame")
        else:
            delays.append((off[0] - r[31]) / 1000)
    return errs, delays


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_mdio_phy(dut):
    """The chip PHY (hart 1 alone, address 0x0B from the data memory) against the STA
    model at 2.5 MHz (MDIO changed at the falling edge): reads and writes of several
    registers, frames for other addresses (no drive, no change), a preamble of 31 ones
    (ignored), 31 ones plus one idle MDC cycle (32 ones on the line: taken), invalid
    start and ops, a write with turnaround 11 (ignored), the turnaround of every read,
    and the output delay after the rising edge."""
    rng = random.Random(2523)
    regs = [rng.randrange(65536) for _ in range(32)]
    regs[0x1F] = 0xFFFE  # data bit 0 = 0, for the 31-ones cases below
    b, bus, sta, ref = await phy_session(dut, 0x0B, regs)
    t0 = now()
    errs = []

    async def read(name, reg, phy=0x0B, **kw):
        n = len(ref.log)
        ta2, v = await sta.frame(2, phy, reg, **kw)
        took = len(ref.log) > n
        want = (0, ref.regs[reg]) if took else (1, 0xFFFF)
        if (ta2, v) != want:
            errs.append(f"{name}: turnaround {ta2} data {v:#06x}, want {want}")
        dut._log.info(f"MDIO PHY {name}: turnaround 2 = {ta2}, data {v:#06x} ({'taken' if took else 'ignored'})")

    async def write(name, reg, v, phy=0x0B, **kw):
        n = len(ref.log)
        await sta.frame(1, phy, reg, v, **kw)
        took = len(ref.log) > n
        got = (await chip_regs(b))[reg]
        if got != ref.regs[reg]:
            errs.append(f"{name}: chip register {reg} = {got:#06x}, want {ref.regs[reg]:#06x}")
        dut._log.info(f"MDIO PHY {name}: register {reg} = {got:#06x} ({'taken' if took else 'ignored'})")

    # first frame after the start: exactly 31 ones, nothing before them
    await read("read with a 31-one preamble first", 2, pre=31, idle=0)
    await read("read reg 2", 2)
    for reg in (0, 1, 3, 0x0F, 0x10, 0x1F):
        await read(f"read reg {reg}", reg)
    for reg, v in ((0, 0x3100), (4, 0x05E1), (0x12, 0x0000), (0x1E, 0xFFFF), (0x1F, 0xFFFE)):
        await write(f"write reg {reg}", reg, v)
        await read(f"read back reg {reg}", reg)
    for phy in (0x0A, 0x1B, 0x00, 0x0F):
        await read(f"read for address {phy}", 3, phy=phy)
        await write(f"write for address {phy}", 3, 0x1357, phy=phy)
    # the frame before ends with data bit 0 = 0 (register 1Fh), no idle cycle: 31 ones
    await read("read reg 1Fh (data ends in 0)", 0x1F, idle=0)
    await read("read with 31 ones after it", 5, pre=31, idle=0)
    await read("read reg 1Fh", 0x1F, idle=0)
    await write("write with 31 ones", 5, 0x0BAD, pre=31, idle=0)
    await read("read reg 1Fh", 0x1F, idle=1)
    await read("read with 31 ones after one idle cycle (32 on the line)", 6, pre=31)
    await write("write with turnaround 11", 7, 0x0BAD, ta=(1, 1))
    await read("read after it", 7)
    n = len(ref.log)
    await sta.frame(0, 0x0B, 8, 0x1111)  # op 00: not a frame
    await sta.frame(3, 0x0B, 8, 0x2222)  # op 11: not a frame
    if len(ref.log) != n or (await chip_regs(b))[8] != regs[8]:
        errs.append("op 00 or 11 was taken")
    await read("read after the invalid ops", 8)
    t1 = now()
    e2, delays = phy_frame_check(bus, t0, t1, ref.log)
    errs += e2
    late = late_flags(await b.status())
    dut._log.info(f"MDIO PHY: {len(ref.log)} frames taken by the reference model, chip MDIO changes "
                  f"{min(delays):.0f} to {max(delays):.0f} ns after the rising edge, conflicts {len(bus.conflicts)}, "
                  f"late {late}, errors {errs[:4]}")
    assert not errs and not bus.conflicts


async def phy_speed_case(dut, b, bus, hi, lo, hold):
    rng = random.Random(hi + lo + (hold or 0))
    regs = [rng.randrange(65536) for _ in range(32)]
    await boot(b, phyad=0x15, regs=regs, harts=2)
    sta = StaModel(bus, hi=hi, lo=lo, hold=hold)
    ref = PhyModel(bus, 0x15, regs, drive=False)
    ok = True
    for reg in (0, 9, 0x1D):
        ta2, v = await sta.frame(2, 0x15, reg)
        ok &= (ta2, v) == (0, ref.regs[reg])
        w = rng.randrange(65536)
        await sta.frame(1, 0x15, reg, w)
        ok &= (await chip_regs(b))[reg] == w
    ta2, v = await sta.frame(2, 0x14, 0)
    ok &= (ta2, v) == (1, 0xFFFF)
    ref.stop()
    return ok


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_mdio_phy_speed(dut):
    """The chip PHY against the STA model: MDC 2.5 MHz with high/low 200/200, 160/240 and
    240/160 ns, then symmetric up to 5 MHz (MDIO changed at the falling edge); and at
    2.5 MHz with MDIO changed 120 to 40 ns after the rising edge instead (the hold time
    the PHY needs)."""
    b, bus = await new_bench(dut)
    res = {}
    for hi_ns, lo_ns in ((200, 200), (160, 240), (240, 160), (180, 180), (160, 160), (140, 140), (120, 120),
                         (100, 100)):
        ok = await phy_speed_case(dut, b, bus, hi_ns * 1000, lo_ns * 1000, None)
        res[(hi_ns, lo_ns)] = ok
        dut._log.info(f"MDIO PHY speed: MDC {1e3 / (hi_ns + lo_ns):.2f} MHz (high {hi_ns} ns, low {lo_ns} ns): "
                      f"{'pass' if ok else 'FAIL'}")
    hold = {}
    for hold_ns in (120, 100, 80, 70, 60, 50, 40):
        ok = await phy_speed_case(dut, b, bus, 200_000, 200_000, hold_ns * 1000)
        hold[hold_ns] = ok
        dut._log.info(f"MDIO PHY hold: MDIO changed {hold_ns} ns after the rising edge: {'pass' if ok else 'FAIL'}")
    assert res[(200, 200)] and res[(160, 240)] and res[(240, 160)]
    # the bounds docs/mdio.md states: fastest MDC 3.57 MHz (140/140 ns), 4.17 MHz fails; hold 80 ns needed, 70 ns fails
    assert res[(140, 140)] and not res[(120, 120)], res
    assert hold[80] and not hold[70], hold
    assert not bus.conflicts


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_mdio_loopback(dut):
    """Both harts on the same two pins: the chip STA (HALF 5) reads and writes the chip
    PHY (address 3) and a PHY model (address 28) on the same bus, and an address with no
    PHY. Every frame is read back from the bus and checked."""
    rng = random.Random(2524)
    regs = [rng.randrange(65536) for _ in range(32)]
    b, bus = await new_bench(dut)
    await boot(b, phyad=3, half=5, regs=regs, harts=3)
    model = PhyModel(bus, 28, [rng.randrange(65536) for _ in range(32)], delay=20_000)
    ref = PhyModel(bus, 3, regs, drive=False)
    t0 = now()
    errs = []
    for reg in (0, 1, 2, 0x13, 0x1F):
        st, v = await sta_read(b, 3, reg)
        if (st, v) != (0, regs[reg]):
            errs.append(f"chip PHY read {reg}: {st} {v:#06x}")
        st, v = await sta_read(b, 28, reg)
        if (st, v) != (0, model.regs[reg]):
            errs.append(f"model PHY read {reg}: {st} {v:#06x}")
    for reg, v in ((0, 0x1200), (0x10, 0xBEEF), (0x1F, 0x0001)):
        await sta_write(b, 3, reg, v)
        regs[reg] = v
        st, got = await sta_read(b, 3, reg)
        if (st, got) != (0, v):
            errs.append(f"chip PHY write/read {reg}: {st} {got:#06x}")
        await sta_write(b, 28, reg, v ^ 0xFFFF)
        if model.regs[reg] != v ^ 0xFFFF:
            errs.append(f"model PHY write {reg}")
    st, v = await sta_read(b, 4, 0)
    if (st, v) != (1, 0xFFFF):
        errs.append(f"absent PHY: {st} {v:#06x}")
    t1 = now()
    if await chip_regs(b) != regs:
        errs.append("chip PHY registers differ")
    e2, delays = phy_frame_check(bus, t0, t1, ref.log)
    errs += e2
    frs = bus.frames(t0, t1)
    for f in frs:
        if f["pre"] < 32:
            errs.append(f"preamble {f['pre']}")
        if f["op"] == 2 and f["phy"] != 3 and any(d[0] for d in f["data_drv"]):
            errs.append(f"chip PHY drove MDIO in a frame for {f['phy']}")
    late = late_flags(await b.status())
    dut._log.info(f"MDIO loopback: {len(frs)} frames, chip PHY output {min(delays):.0f} to {max(delays):.0f} ns "
                  f"after the rising edge, late {late}, conflicts {len(bus.conflicts)}, errors {errs[:4]}")
    assert not errs and not bus.conflicts
