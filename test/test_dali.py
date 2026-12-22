# DALI control gear 펌웨어(dali_gear.pe)를 IEC 62386-101/102 설명 자료로 쓴 master 와 gear 모델, 반 bit 폭 경계, settling time, 한 칩 루프백(pegen 송신)으로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/dali_gear.pe. Run from a private run directory (docs/dali.md),
COCOTB_TEST_MODULES=test_dali; DALI_FW selects another firmware file (controls).

IEC 62386 was not read. The models are written from:
- TI SLAA422A: forward frame = start bit, address byte, data byte, two stop bits;
  backward frame = start bit, one byte, two stop bits; Manchester; a backward frame
  starts 7 to 22 Te after the forward frame (edition 1).
- Microchip PIC UART DALI mode: 5.5 to 10.5 ms from forward to backward frame
  (IEC 62386-101 edition 2), 1200 bit/s.
- US 8,680,969 quoting IEC 62386: a receiver takes half bits of 334 to 500 us (and,
  by the same tolerance, 667 to 1000 us for two half bits; assumed).
- python-dali (sde1000), written from IEC 62386-102: address byte layouts (short
  0AAAAAAS, group 100GGGGS, broadcast 1111111S, unaddressed 1111110S), DTR0 = 0xA3,
  command numbers, the send-twice commands, the QUERY STATUS bits (0 gear failure,
  1 lamp failure, 2 lamp on, 3 limit error, 4 fade running, 5 reset state, 6 missing
  short address, 7 power failure), yes = 0xFF and no = no answer.
- Manchester polarity 1 = low then high (firmware/gen/dali_tx.json, test_pegen.py).
GearModel follows these; where they are silent it takes the assumptions listed in
docs/dali.md (no fading, physical minimum 1, reset state from the levels and groups).

Time scales: the firmware's own constants (Te 416.68 us) in test_dali_realtime, and the
same firmware with every time constant divided by SCALE (20) elsewhere; the models use
the same scale. Results are printed as 'DALI ...' lines.
"""
import math
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, FallingEdge, First, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from pegen import generate  # noqa: E402
from test import CLK_PS, Bench  # noqa: E402
from test_pegen import spec as pegen_spec  # noqa: E402

FW = os.environ.get("DALI_FW", os.path.join(HERE, "..", "firmware", "dali_gear.pe"))
DP = 0
TE_TICKS = 10417             # firmware half bit
TICK_PS = 40_000
SCALE = 20
MEM = dict(MAGIC=0, SA=1, G0=2, G1=3, ACT=4, MAXL=5, MINL=6, PONL=7, DTR0=8, STAT=9,
           PEND=10, ELAP=13, NFRM=14, NERR=15, NOTH=16)
K_MEAS = 7                   # dali_gear.pe restarts the run timer 7 ticks after an edge


def defines(scale):
    """Firmware time constants divided by `scale` (None for 1). The frozen-timer limits
    are RUN + K_MEAS - e for the half-bit windows e of 8333..12500 and 16667..25000
    ticks (dali_gear.pe header)."""
    if scale == 1:
        return None
    te = round(TE_TICKS / scale)
    run = 3 * te
    per = round(25000 / scale)
    hmin, hmax = round(8333 / scale), round(12500 / scale)
    dmin, dmax = round(16667 / scale), round(25000 / scale)
    d = {}
    for name, v in (("TE", te), ("RUN", run), ("PER", per), ("PM", per - 4), ("E1", run + K_MEAS - hmin + 1),
                    ("S1", run + K_MEAS - hmax), ("E2", run + K_MEAS - dmin + 1),
                    ("L1", run + K_MEAS - dmax)):
        d[name + "H"], d[name + "L"] = v >> 8, v & 0xFF
    return d


def te_ps(scale):
    return round(TE_TICKS / scale) * TICK_PS


def now():
    return get_sim_time("ps")


# ---------------------------------------------------------------- gear reference model

class GearModel:
    """IEC 62386-102 subset as described by python-dali (see the module docstring)."""

    def __init__(self, sa=0xFF):
        self.sa, self.g, self.max, self.min, self.pon, self.dtr0 = sa, 0, 254, 1, 254, 0
        self.le, self.pf = False, True
        self.act = 0
        self.arc(self.pon)
        self.pf = True
        self.pend = None

    def arc(self, lv):
        self.pf, self.le = False, False
        if lv == 0:
            self.act = 0
        elif lv < self.min:
            self.act, self.le = self.min, True
        elif lv > self.max:
            self.act, self.le = self.max, True
        else:
            self.act = lv

    def reset_state(self):
        return self.max == 254 and self.min == 1 and self.pon == 254 and self.g == 0

    def status(self):
        return ((4 if self.act else 0) | (8 if self.le else 0) | (0x20 if self.reset_state() else 0)
                | (0x40 if self.sa == 0xFF else 0) | (0x80 if self.pf else 0))

    def addressed(self, a):
        if a < 0x80:
            return (a >> 1) == self.sa
        if a & 0xE0 == 0x80:
            return bool(self.g >> ((a >> 1) & 15) & 1)
        if a & 0xFE == 0xFE:
            return True
        if a & 0xFE == 0xFC:
            return self.sa == 0xFF
        return False

    TWICE = {0x20, 0x2A, 0x2B, 0x2D, 0x80} | set(range(0x60, 0x80))

    def frame(self, a, o, gap_ms):
        """One forward frame; gap_ms = time from the end of the previous frame to the
        start of this one. Returns the backward frame byte or None."""
        pend, self.pend = self.pend, None
        if pend == (a, o) and gap_ms <= 82:
            self.config(o)
            return None
        if a & 0xE0 in (0xA0, 0xC0):
            if a == 0xA3:
                self.dtr0 = o
            return None
        if not self.addressed(a):
            return None
        if not a & 1:
            if o != 0xFF:
                self.arc(o)
            return None
        if o in (0, 5, 6):
            self.arc({0: 0, 5: self.max, 6: self.min}[o])
            return None
        if o in self.TWICE:
            self.pend = (a, o)
            return None
        yes = 0xFF
        return {0x90: self.status(), 0x91: yes, 0x93: yes if self.act else None,
                0x94: yes if self.le else None, 0x95: yes if self.reset_state() else None,
                0x96: yes if self.sa == 0xFF else None, 0x98: self.dtr0, 0xA0: self.act,
                0xA1: self.max, 0xA2: self.min, 0xA3: self.pon, 0xC0: self.g & 0xFF,
                0xC1: self.g >> 8}.get(o)

    def config(self, o):
        v = self.dtr0
        if o == 0x20:
            self.max, self.min, self.pon, self.g, self.act = 254, 1, 254, 0, 254
            self.le = self.pf = False
        elif o == 0x2A:
            self.max = max(254 if v == 255 else v, self.min)
            self.act = min(self.act, self.max)
        elif o == 0x2B:
            self.min = min(max(v, 1), self.max)
            if self.act and self.act < self.min:
                self.act = self.min
        elif o == 0x2D:
            self.pon = v
        elif o == 0x80:
            if v == 0xFF:
                self.sa = 0xFF
            elif v & 0x81 == 1:
                self.sa = v >> 1
        else:
            bit = 1 << (o & 15)
            self.g = (self.g | bit) if o < 0x70 else (self.g & ~bit)

    def mem(self):
        return dict(SA=self.sa, G0=self.g & 0xFF, G1=self.g >> 8, ACT=self.act, MAXL=self.max,
                    MINL=self.min, PONL=self.pon, DTR0=self.dtr0,
                    STAT=(8 if self.le else 0) | (0x80 if self.pf else 0))


# ---------------------------------------------------------------- bus master model

class Master:
    """DALI master on P0 (open drain from the test side), and a recorder of every edge
    for decoding the gear's backward frames."""

    def __init__(self, b, scale, pin=DP):
        self.b, self.pin, self.te = b, pin, te_ps(scale)
        self.scale = scale
        self.line = b.line(pin)
        self.ev = []
        self.end = None                     # end of the last forward frame (ps)
        cocotb.start_soon(self._rec())

    async def _rec(self):
        while True:
            await Edge(self.line)
            self.ev.append((now(), int(self.line.value)))

    async def forward(self, bits, nbits=16, half=1.0, halves=None):
        """Start bit, nbits MSB first, each half bit half x Te (halves: per half-bit list)."""
        seq = [0, 1]
        for i in range(nbits - 1, -1, -1):
            seq += [0, 1] if (bits >> i) & 1 else [1, 0]
        t0 = now()
        for k, lv in enumerate(seq):
            self.b.drive(self.pin, 0 if lv == 0 else None)
            f = halves[k] if halves else half
            await Timer(round(self.te * f), unit="ps")
        self.b.drive(self.pin, None)
        self.end = now()
        return t0

    async def backward(self, max_te=22 + 22):
        """Decode a backward frame starting after the last forward frame: (value, start
        offset in ps from the forward frame end, half-bit widths in clocks), or None."""
        t_end = self.end
        await Timer(max(1, round(t_end + self.te * max_te - now())), unit="ps")
        ev = [(t, lv) for t, lv in self.ev if t > t_end]
        if not ev:
            return None
        t0 = ev[0][0]
        assert ev[0][1] == 0
        times = [t for t, _ in ev]
        # half-bit levels sampled in the middle of each half bit after the first fall
        levels = []
        for k in range(18):
            tm = t0 + (k + 0.5) * self.te
            lv = 1
            for t, l2 in ev:
                if t <= tm:
                    lv = l2
            levels.append(lv)
        bits = []
        for k in range(0, 18, 2):
            pair = (levels[k], levels[k + 1])
            assert pair in ((0, 1), (1, 0)), f"no mid-bit edge in backward bit {k // 2}: {levels}"
            bits.append(1 if pair == (0, 1) else 0)
        assert bits[0] == 1, "start bit"
        widths = [round((b - a) / CLK_PS) for a, b in zip(times, times[1:])]
        value = sum(bit << (7 - i) for i, bit in enumerate(bits[1:]))
        return value, t0 - t_end, widths


async def mem(b, name, n=1):
    r = (await b.xfer([0x13, MEM[name]] + [0] * n))[2:]
    return r[0] if n == 1 else r


async def load(b, scale, text=None, harts=1, presets=None):
    if text is None:
        with open(FW, encoding="utf8") as f:
            text = f.read()
    words, labels = assemble(text, defines(scale))
    await b.xfer([0x01, 0])
    await b.load(words)
    for addr, data in (presets or {}).items():
        await b.xfer([0x12, addr] + list(data))
    h1 = labels.get("hart1", 0)
    await b.xfer([0x02, h1])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, harts])
    return len(words)


class Session:
    """Runs frames on the chip and on the model and compares answers, timing and memory."""

    def __init__(self, dut, b, m, model, scale):
        self.dut, self.b, self.m, self.model, self.scale = dut, b, m, model, scale
        self.n = 0
        self.settle = []

    async def frame(self, a, o, half=1.0, gap_te=22, halves=None, expect_ok=True):
        te = self.m.te
        prev_end = self.m.end
        if prev_end is not None:
            await Timer(max(1, round(prev_end + gap_te * te - now())), unit="ps")
        start = await self.m.forward((a << 8) | o, half=half, halves=halves)
        gap_ms = (start - prev_end) / 1e9 * self.scale if prev_end is not None else 1e9
        want = self.model.frame(a, o, gap_ms) if expect_ok else None
        got = await self.m.backward()
        self.n += 1
        tag = f"frame {self.n} {a:02x} {o:02x}"
        if want is None:
            assert got is None, f"{tag}: gear answered {got}, model expects no answer"
        else:
            assert got is not None, f"{tag}: no answer, model expects {want:02x}"
            value, off, widths = got
            assert value == want, f"{tag}: answer {value:02x}, model {want:02x}"
            two = 2 * round(TE_TICKS / self.scale)
            assert all(w in (two, 2 * two) for w in widths), f"{tag}: backward widths {widths}"
            ms = off / 1e9 * self.scale
            self.settle.append(ms)
            assert 5.5 <= ms <= 22 * 416.67e-3, f"{tag}: settling {ms:.3f} ms"
        for k, v in self.model.mem().items():
            chip = await mem(self.b, k)
            assert chip == v, f"{tag}: {k} chip {chip:02x}, model {v:02x}"
        return got


# ---------------------------------------------------------------- tests

@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_dali_gear_scaled(dut):
    """Times / 20. A new gear (no short address): power-up state, QUERY STATUS by
    broadcast and unaddressed broadcast, DTR0 + SET SHORT ADDRESS twice, short-address
    DAPC with limits, SET MAX/MIN LEVEL twice, groups added and removed (twice), a repeat
    too late and a repeat with another frame between (both not executed), queries of every
    supported kind, RESET, and half bits at 340, 490, 690 us x2 windows (accepted) and
    320, 515 us (rejected), a 24-bit and an 8-bit frame (ignored)."""
    b = Bench(dut)
    await b.start()
    words = await load(b, SCALE)
    m = Master(b, SCALE)
    gm = GearModel()
    s = Session(dut, b, m, gm, SCALE)
    await Timer(te_ps(SCALE) * 30, unit="ps")
    BC, UN = 0xFF, 0xFD
    await s.frame(BC, 0x90)                    # status of a fresh gear
    await s.frame(UN, 0x91)                    # present, unaddressed
    await s.frame(0xA3, (5 << 1) | 1)          # DTR0 = short address 5
    await s.frame(UN, 0x80)
    await s.frame(UN, 0x80)                    # executed: short address 5
    await s.frame(UN, 0x91)                    # no longer unaddressed: no answer
    SA = (5 << 1)
    await s.frame(SA | 1, 0x96)                # missing short address: no
    await s.frame(SA, 100)                     # DAPC 100
    await s.frame(SA | 1, 0xA0)
    await s.frame(0xA3, 200)
    await s.frame(SA | 1, 0x2A)
    await s.frame(SA | 1, 0x2A)                # MAX 200
    await s.frame(0xA3, 50)
    await s.frame(SA | 1, 0x2B)
    await s.frame(SA | 1, 0x2B)                # MIN 50
    await s.frame(SA, 250)                     # clamped to 200, limit error
    await s.frame(SA | 1, 0x94)
    await s.frame(SA, 20)                      # clamped to 50
    await s.frame(SA | 1, 0x90)
    await s.frame(SA | 1, 0x05)                # RECALL MAX
    await s.frame(SA | 1, 0xA1)
    await s.frame(SA | 1, 0xA2)
    await s.frame(SA | 1, 0x63)
    await s.frame(SA | 1, 0x63)                # group 3
    await s.frame(SA | 1, 0x6A)
    await s.frame(SA | 1, 0x6A)                # group 10
    await s.frame(SA | 1, 0xC0)
    await s.frame(SA | 1, 0xC1)
    await s.frame(0x80 | (3 << 1), 0)          # group 3 DAPC 0: off
    await s.frame(0x80 | (10 << 1) | 1, 0x93)  # lamp on? no
    await s.frame(0x80 | (10 << 1) | 1, 0x06)  # RECALL MIN by group 10
    await s.frame(0x80 | (4 << 1) | 1, 0xA0)   # group 4: not a member
    await s.frame(SA | 1, 0x73)
    await s.frame(SA | 1, 0x73, gap_te=22 * 13)  # repeat after 120 ms: not executed, a new first
    await s.frame(SA | 1, 0x98)                # another frame between
    await s.frame(SA | 1, 0x73)                # not executed, a new first
    await s.frame(SA | 1, 0xC0)                # still in group 3
    await s.frame(0xA3, 77)
    await s.frame(SA | 1, 0x98, half=340 / 416.67)
    await s.frame(SA | 1, 0x98, half=490 / 416.67)
    await s.frame(SA | 1, 0x2D)
    await s.frame(SA | 1, 0x2D)                # POWER ON LEVEL 77
    await s.frame(SA | 1, 0xA3)
    nerr = await mem(b, "NERR")
    await s.frame(SA | 1, 0xA0, half=320 / 416.67, expect_ok=False)
    await s.frame(SA | 1, 0xA0, half=515 / 416.67, expect_ok=False)
    assert await mem(b, "NERR") == nerr + 2
    noth = await mem(b, "NOTH")
    await m.forward(0xFFFF91, nbits=24)        # IEC 62386-103 frame: ignored
    await Timer(te_ps(SCALE) * 44, unit="ps")
    await m.forward(0xFF, nbits=8)             # a backward frame of another gear
    await Timer(te_ps(SCALE) * 44, unit="ps")
    assert await mem(b, "NOTH") == noth + 2
    gm.pend = None
    await s.frame(SA | 1, 0x20)
    await s.frame(SA | 1, 0x20)                # RESET
    await s.frame(SA | 1, 0x90)
    await s.frame(SA | 1, 0x95)
    dut._log.info(f"DALI scaled: {s.n} frames like the model, {words} words, settling "
                  f"{min(s.settle):.4f} to {max(s.settle):.4f} ms (times x {SCALE}), "
                  f"NFRM {await mem(b, 'NFRM')} NERR {await mem(b, 'NERR')} NOTH {await mem(b, 'NOTH')}")
    assert ((await b.status())[3] >> 3) & 1 == 0, "late flag"


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_dali_realtime(dut):
    """Real time (Te 416.68 us): a gear preset with short address 9 (MAGIC and settings
    written with DATA_W), DAPC 128 sent with every half bit at a random 345 to 485 us,
    QUERY ACTUAL LEVEL and QUERY STATUS: answers, half bits of 20834 clocks, settling
    time 18 Te = 7.50 ms after the forward frame."""
    b = Bench(dut)
    await b.start()
    import random
    rng = random.Random(62386)
    await load(b, 1, presets={0: [0xDA, 9, 0, 0, 0, 254, 1, 254]})
    m = Master(b, 1)
    gm = GearModel(sa=9)
    s = Session(dut, b, m, gm, 1)
    await Timer(5, unit="ms")
    await s.frame(9 << 1, 128, halves=[rng.uniform(345, 485) / 416.67 for _ in range(34)])
    await s.frame((9 << 1) | 1, 0xA0)
    await s.frame((9 << 1) | 1, 0x90)
    dut._log.info(f"DALI realtime: settling {[round(x, 4) for x in s.settle]} ms")
    assert all(abs(x - 7.5) < 0.01 for x in s.settle), s.settle


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_dali_loopback_pegen(dut):
    """One chip: hart 0 runs the forward frame transmitter generated by tools/pegen.py
    from firmware/gen/dali_tx.json (pin P1, times / 20), hart 1 runs the gear on P0. The
    test joins P1 to P0 like a bus (P0 is low while P1 is low or the gear pulls it). The
    host sends DTR0, SET SHORT ADDRESS twice, DAPC and two queries through the
    transmitter; the backward frames on P0 must match the gear model."""
    b = Bench(dut)
    await b.start()
    sp = pegen_spec("dali_tx", pin=1, slot_ticks=round(TE_TICKS / SCALE),
                    gap_ticks=round(229174 / SCALE))
    with open(FW, encoding="utf8") as f:
        gear = f.read()
    text = generate(sp) + "\nhart1:\n" + gear
    words = await load(b, SCALE, text=text, harts=3)

    async def join():
        while True:
            b.drive(DP, 0 if b.level(1) == 0 else None)
            await Edge(b.line(1))
    cocotb.start_soon(join())
    m = Master(b, SCALE)
    gm = GearModel()
    te = te_ps(SCALE)
    await Timer(te * 30, unit="ps")
    answers = []
    for a, o in [(0xA3, (17 << 1) | 1), (0xFF, 0x80), (0xFF, 0x80), (17 << 1, 140),
                 ((17 << 1) | 1, 0xA0), ((17 << 1) | 1, 0x90)]:
        await b.send([2, a, o])
        await FallingEdge(b.line(1))
        start = now()
        await b.recv(1, timeout_ms=10)         # the transmitter answers after its gap
        m.end = start + 34 * te
        want = gm.frame(a, o, 20.0)
        got = await m.backward()
        answers.append(got and got[0])
        assert (got and got[0]) == want, (hex(a), hex(o), got, want)
        if got:
            assert 5.5 <= got[1] / 1e9 * SCALE <= 9.17
    assert await mem(b, "SA") == 17
    dut._log.info(f"DALI loopback: {words} words (pegen transmitter + gear), answers "
                  f"{[None if x is None else hex(x) for x in answers]}")
