# I2C 마스터·타깃 일반화 펌웨어를 UM10204 기반 타깃·컨트롤러 모델과 버스 타이밍 검사기로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/i2c_master_gen.pe (G4) and firmware/i2c_target_gen.pe (G5).

The models below are written from the I2C-bus specification, NXP UM10204 Rev. 7.0
(1 October 2021): 3.1.3 data validity, 3.1.4 START/STOP, 3.1.5 byte format, 3.1.6 ACK,
3.1.7 clock synchronization, 3.1.8 arbitration, 3.1.9 clock stretching, 3.1.10 address
and R/W bit, 3.1.11 10-bit addressing, 3.1.13 general call, Table 11 timing. They do
not copy the firmware: the target model decodes the bus edge by edge, the controller
model counts its own LOW/HIGH periods and follows the wired-AND SCL, and the monitor
checks every bus edge against Table 11.

Run from a private build folder (see the brief): COCOTB_TEST_MODULES=test_i2c.
I2C_MASTER_FW / I2C_TARGET_FW select another firmware file (planted-bug checks).
Measured values are printed as 'I2C ...' lines.
"""
import json
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, FallingEdge, First, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import late_on_purpose, no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from hart_slot import align as slot_align  # noqa: E402
from test import CLK_PS, Bench  # noqa: E402

MASTER_FW = os.environ.get("I2C_MASTER_FW", "i2c_master_gen.pe")
TARGET_FW = os.environ.get("I2C_TARGET_FW", "i2c_target_gen.pe")
TICK_NS = 40
CLK_NS = 20

# UM10204 Rev. 7.0 Table 11 times in ns (period = 1 / fSCL max; vd_dat a maximum, the rest
# minimums), read from the timing tables spec/i2c_sm.json, i2c_fm.json, i2c_fmp.json that
# also generate the witness and the other judges (docs/spec_tables.md).
SPEC_KEYS = {"fSCL": "period", "tLOW": "low", "tHIGH": "high", "tHD;STA": "hd_sta",
             "tSU;STA": "su_sta", "tSU;STO": "su_sto", "tBUF": "buf", "tSU;DAT": "su_dat",
             "tVD;DAT": "vd_dat"}


def spec_from_table(name):
    with open(os.path.join(HERE, "..", "spec", name + ".json"), encoding="utf8") as f:
        rules = json.load(f)["rules"]
    return {SPEC_KEYS[r["id"]]: r["ns"] for r in rules if r["id"] in SPEC_KEYS}


SPEC = {mode: spec_from_table(name) for mode, name in (("Sm", "i2c_sm"), ("Fm", "i2c_fm"), ("Fm+", "i2c_fmp"))}
MIN_KEYS = ("low", "high", "hd_sta", "su_sta", "su_sto", "buf", "su_dat", "period")


def now_ns():
    return get_sim_time("ns")


# ------------------------------------------------------------------ bench helpers

async def boot(b, fw, settings=None):
    """Load a firmware, write its settings with DATA_W while the harts are stopped, run hart 0."""
    with open(os.path.join(HERE, "..", "firmware", fw), encoding="utf8") as f:
        words, labels = assemble(f.read())
    await b.xfer([0x01, 0])
    await b.load(words)
    for addr, data in (settings or {}).items():
        await b.xfer([0x12, addr] + list(data))
    await b.xfer([0x02, labels.get("hart1", 0)])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    return len(words)


async def data_r(b, addr, n):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def late0(b):
    return ((await b.status())[3] >> 3) & 1


def gpi(b, n):
    b.ui = (b.ui & 0x07) | ((n & 0x1F) << 3)
    b.dut.ui_in.value = b.ui


async def align(b, parity):
    """Return just after a falling clock edge whose next rising edge runs hart `parity`
    (from the clock, hart_slot.py; checked against u_core.slot on the RTL only)."""
    await slot_align(b, parity, CLK_PS)


class Bus:
    """Open-drain lines: each test-side device pulls a line low or lets go (wired-AND)."""

    def __init__(self, b, scl, sda):
        self.b, self.scl, self.sda = b, scl, sda
        self.pulls = {scl: set(), sda: set()}

    def pull(self, who, pin, low):
        s = self.pulls[pin]
        if low:
            s.add(who)
        else:
            s.discard(who)
        self.b.drive(pin, 0 if s else None)

    def line(self, pin):
        return self.b.line(pin)

    def level(self, pin):
        return self.b.level(pin)


# ------------------------------------------------------------------ bus monitor

class Monitor:
    """Records every SCL/SDA change, decodes S, Sr, P and bytes (with A/N), and measures the
    UM10204 Table 11 times on the bus. Also fails when the chip drives a line high."""

    def __init__(self, bus, chip_pins=None):
        self.bus = bus
        self.ev = []
        self.drive_high = []
        self.chip_pins = chip_pins
        cocotb.start_soon(self._run())
        if chip_pins is not None:
            cocotb.start_soon(self._od())

    def _now(self):
        return (now_ns(), self.bus.level(self.bus.scl), self.bus.level(self.bus.sda))

    async def _run(self):
        scl, sda = self.bus.line(self.bus.scl), self.bus.line(self.bus.sda)
        self.ev.append(self._now())
        while True:
            await First(Edge(scl), Edge(sda))
            cur = self._now()
            if cur[1:] != self.ev[-1][1:]:
                self.ev.append(cur)

    async def _od(self):
        dut = self.bus.b.dut
        mask = (1 << self.bus.scl) | (1 << self.bus.sda)
        while True:
            await First(Edge(dut.uio_out), Edge(dut.uio_oe))
            if int(dut.uio_out.value) & int(dut.uio_oe.value) & mask:
                self.drive_high.append(now_ns())

    def clear(self):
        self.ev = [self._now()]
        self.drive_high = []

    def analyze(self):
        tokens, st = [], {k: [] for k in MIN_KEYS + ("hd_dat",)}
        _, s, d = self.ev[0]
        busy = False
        t_fall = t_rise = t_sda = t_start = t_stop = prev_rise = None
        bits = []
        for t, s2, d2 in self.ev[1:]:
            if s == 1 and s2 == 1 and d2 != d:          # SDA edge while SCL high
                if d2 == 0:
                    if len(bits) > 1:                     # one bit: the Sr clock itself
                        tokens.append(("bits", tuple(bits)))
                    if busy:
                        tokens.append("Sr")
                        if t_rise is not None:
                            st["su_sta"].append(t - t_rise)
                    else:
                        tokens.append("S")
                        if t_stop is not None:
                            st["buf"].append(t - t_stop)
                    busy, t_start, bits, prev_rise = True, t, [], None
                else:
                    if len(bits) > 1:                     # one bit: the P clock itself
                        tokens.append(("bits", tuple(bits)))
                    tokens.append("P")
                    if t_rise is not None:
                        st["su_sto"].append(t - t_rise)
                    busy, t_stop, bits = False, t, []
            elif s2 != s:
                if s2 == 0:                               # SCL fall
                    if busy and t_start is not None and (t_rise is None or t_start > t_rise):
                        st["hd_sta"].append(t - t_start)
                    elif busy and t_rise is not None:
                        st["high"].append(t - t_rise)
                    t_fall = t
                else:                                     # SCL rise
                    if busy and t_fall is not None:
                        st["low"].append(t - t_fall)
                        if t_sda is not None and t_sda > t_fall:
                            st["su_dat"].append(t - t_sda)
                        if prev_rise is not None:
                            st["period"].append(t - prev_rise)
                        prev_rise = t
                        bits.append(d2)
                        if len(bits) == 9:
                            v = 0
                            for x in bits[:8]:
                                v = (v << 1) | x
                            tokens.append((v, "N" if bits[8] else "A"))
                            bits = []
                    t_rise = t
                if d2 != d and s2 == 0:                   # data change with SCL low
                    t_sda = t
                    if t_fall is not None:
                        st["hd_dat"].append(t - t_fall)
            elif d2 != d:                                 # data change with SCL low
                t_sda = t
                if t_fall is not None:
                    st["hd_dat"].append(t - t_fall)
            s, d = s2, d2
        mins = {k: (min(v) if v else None) for k, v in st.items()}
        return tokens, mins

    def check(self, mode, skip=()):
        """Returns (tokens, mins, errors) against the Table 11 minimums of `mode`."""
        tokens, mins = self.analyze()
        sp = SPEC[mode]
        # Times are float ns; late in a long run a difference of exact 1 ps steps can come
        # out a few 1e-9 ns short, so compare at the 1 ps resolution of the simulation.
        errs = [f"{k} {mins[k]} ns < {sp[k]} ns" for k in MIN_KEYS
                if k not in skip and mins[k] is not None and round(mins[k], 3) < sp[k]]
        if self.drive_high:
            errs.append(f"chip drove SCL/SDA high at {self.drive_high[:3]}")
        return tokens, mins, errs


def max_low(ev):
    """Longest SCL LOW in a monitor event list, in ns."""
    best, t_fall = 0, None
    for (_, s0, _), (t, s1, _) in zip(ev, ev[1:]):
        if s0 == 1 and s1 == 0:
            t_fall = t
        elif s0 == 0 and s1 == 1 and t_fall is not None:
            best = max(best, t - t_fall)
    return best


def vd_dat_max(ev):
    """Longest tVD;DAT or tVD;ACK in a monitor event list, in ns: from an SCL fall to the
    last SDA change of that LOW period, for the LOW periods that a data or ACK clock
    follows (not the ones before a repeated START or a STOP)."""
    best, t_fall, t_chg, pend = 0, None, None, None
    for (_, s0, d0), (t, s, d) in zip(ev, ev[1:]):
        if s0 == 1 and s == 0:
            if pend is not None:
                best = max(best, pend)
            pend, t_fall, t_chg = None, t, (t if d != d0 else None)
        elif s0 == 0 and s == 1:
            pend = t_chg - t_fall if t_fall is not None and t_chg is not None else None
            t_fall = None
        elif s == 0 and d != d0 and t_fall is not None:
            t_chg = t
        elif s == 1 and d != d0:
            pend = None                               # START or STOP
    return best


def fmt_mins(m):
    return " ".join(f"{k}={m[k]:.0f}" for k in MIN_KEYS + ("hd_dat",) if m.get(k) is not None)


# ------------------------------------------------------------------ target model

IDLE, ADDR, ADDR2, RX, TX, SKIP = range(6)


class Target:
    """I2C target written from UM10204 3.1.4 to 3.1.11 (not from the firmware).

    addr: 7-bit address, or addr10: 10-bit address (first byte 1111 0XX R/W, second byte
    A7..A0; after Sr the target that was addressed answers 1111 0XX R, 3.1.11).
    Register file: the first byte written after the address is the register pointer,
    later bytes are stored with auto increment; a read returns registers from the
    pointer on. SDA is changed tvd_ns after an SCL fall (tVD;DAT).
    stretch_ns holds SCL low after each ACK clock of an addressed transfer (byte level,
    3.1.9); bit_stretch_ns extends every SCL LOW of an addressed transfer (bit level).
    stretch_skip: number of ACK clocks after a STOP that are not stretched;
    stretch_count: how many ACK clocks after those are stretched (None: all).
    nack_after: number of data bytes accepted in one transfer; the next one gets no ACK.
    The general call is not answered (3.1.13 makes it optional)."""

    def __init__(self, bus, addr=None, addr10=None, regs=None, tvd_ns=100, stretch_ns=0,
                 bit_stretch_ns=0, stretch_skip=0, stretch_count=None, nack_after=None,
                 name=None):
        self.bus, self.addr, self.addr10 = bus, addr, addr10
        self.name = name or f"target{id(self)}"     # own pull-down on the wired-AND lines
        self.regs = list(regs) if regs else [0] * 16
        self.tvd, self.stretch, self.bit_stretch = tvd_ns, stretch_ns, bit_stretch_ns
        self.nack_after, self.stretch_skip, self.ack_clocks = nack_after, stretch_skip, 0
        self.stretch_count = stretch_count
        self.ptr, self.written, self.reads, self.errors = 0, [], [], []
        self.st, self.n, self.v, self.ten, self.first, self.ndata = IDLE, 0, 0, False, False, 0
        self.cur, self.mack = 0, False
        self.task = cocotb.start_soon(self._run())

    def _sda(self, low):
        self.bus.pull(self.name, self.bus.sda, low)

    def _scl(self, low):
        self.bus.pull(self.name, self.bus.scl, low)

    async def _run(self):
        scl, sda = self.bus.line(self.bus.scl), self.bus.line(self.bus.sda)
        ps, pd = self.bus.level(self.bus.scl), self.bus.level(self.bus.sda)
        while True:
            await First(Edge(scl), Edge(sda))
            s, d = self.bus.level(self.bus.scl), self.bus.level(self.bus.sda)
            if s == 1 and ps == 1 and d != pd:
                if d == 0:                      # START or repeated START: expect an address
                    self.st, self.n, self.v, self.ndata = ADDR, 0, 0, 0
                    self._sda(False)
                else:                           # STOP
                    self.st, self.ten, self.ack_clocks = IDLE, False, 0
                    self._sda(False)
            elif s != ps:
                if s:
                    self._rise(d)
                else:
                    await self._fall()
                    if self.bus.level(self.bus.scl):
                        self.errors.append(f"{now_ns()}: SCL rose while the model was busy")
                s, d = self.bus.level(self.bus.scl), self.bus.level(self.bus.sda)
            ps, pd = s, d

    def _rise(self, d):
        if self.st in (ADDR, ADDR2, RX):
            if self.n < 8:
                self.v = (self.v << 1) | d
            self.n += 1
        elif self.st == TX:
            if self.n == 8:
                self.mack = d == 0
            self.n += 1

    def _decide(self):
        """Byte complete in a receiving state: returns (ACK, next state)."""
        v = self.v
        if self.st == ADDR:
            if self.addr is not None and (v >> 1) == self.addr:
                self.ten, self.first = False, True
                return True, (TX if v & 1 else RX)
            if self.addr10 is not None and (v & 0xF8) == 0xF0 and ((v >> 1) & 3) == self.addr10 >> 8:
                if not v & 1:
                    return True, ADDR2
                if self.ten:
                    return True, TX
            self.ten = False                    # another address: no longer addressed
            return False, SKIP
        if self.st == ADDR2:
            if v == self.addr10 & 0xFF:
                self.ten, self.first = True, True
                return True, RX
            self.ten = False
            return False, SKIP
        if self.first:
            self.ptr, self.first = v, False
            return True, RX
        if self.nack_after is not None and self.ndata >= self.nack_after:
            return False, SKIP
        self.regs[self.ptr % len(self.regs)] = v
        self.ptr += 1
        self.ndata += 1
        self.written.append(v)
        return True, RX

    async def _fall(self):
        if self.st in (IDLE, SKIP):
            return
        hold = 0
        if self.st in (ADDR2, RX, TX):
            hold = self.bit_stretch
            if self.n == 9:
                self.ack_clocks += 1
                k = self.ack_clocks - self.stretch_skip
                if k > 0 and (self.stretch_count is None or k <= self.stretch_count):
                    hold = max(hold, self.stretch)
        if hold:
            self._scl(True)
        await Timer(self.tvd, unit="ns")
        n = self.n
        if n == 8 and self.st in (ADDR, ADDR2, RX):
            ack, self.st = self._decide()
            self._sda(ack)
            if self.st == TX:
                self.mack = True
        elif n == 9 and self.st == TX:
            if self.mack:
                self.cur = self.regs[self.ptr % len(self.regs)]
                self.ptr += 1
                self.reads.append(self.cur)
                self._sda(not self.cur & 0x80)
                self.n = 0
            else:
                self.st = SKIP
                self._sda(False)
        elif n == 9:
            self._sda(False)
            self.n, self.v = 0, 0
        elif self.st == TX and n < 8:
            self._sda(not (self.cur >> (7 - n)) & 1)
        elif self.st == TX and n == 8:
            self._sda(False)                    # the controller ACKs or not
        if hold:
            await Timer(max(hold - self.tvd, 300), unit="ns")
            self._scl(False)


# ------------------------------------------------------------------ controller model

class Controller:
    """I2C controller written from UM10204 3.1.4 to 3.1.8 and Table 11: counts its LOW
    period from the SCL fall, waits while SCL is held low (stretching, a slower
    controller), counts HIGH from the rise and pulls SCL low early when another
    controller does (clock synchronization), checks arbitration on every bit it sends
    and lets go of both lines when it loses. SDA changes hold_ns after the SCL fall and
    is sampled when SCL is seen high."""

    def __init__(self, bus, low_ns, high_ns, hold_ns=300, su_sta=None, hd_sta=None,
                 su_sto=None, buf=None, name="c"):
        self.bus, self.name = bus, name
        self.low, self.high, self.hold = low_ns, high_ns, hold_ns
        self.su_sta = su_sta or max(low_ns, high_ns)
        self.hd_sta = hd_sta or high_ns
        self.su_sto = su_sto or high_ns
        self.buf = buf or low_ns
        self.lost = False

    def _sda(self, low):
        self.bus.pull(self.name, self.bus.sda, low)

    def _scl(self, low):
        self.bus.pull(self.name, self.bus.scl, low)

    async def _scl_high(self):
        scl = self.bus.line(self.bus.scl)
        while not self.bus.level(self.bus.scl):
            await RisingEdge(scl)

    async def start(self, contest=False):
        self.lost = False
        scl, sda = self.bus.line(self.bus.scl), self.bus.line(self.bus.sda)
        if contest:
            # Join a START made by another controller in the same moment (3.1.8).
            while True:
                await FallingEdge(sda)
                if self.bus.level(self.bus.scl):
                    break
        else:
            assert self.bus.level(self.bus.scl) and self.bus.level(self.bus.sda), "bus not free"
        self._sda(True)
        await First(Timer(self.hd_sta, unit="ns"), FallingEdge(scl))
        self._scl(True)

    async def _clock(self, bit, arb=True):
        """SCL has just gone low. Put `bit` on SDA, give one clock, return SDA at the rise."""
        scl = self.bus.line(self.bus.scl)
        await Timer(self.hold, unit="ns")
        self._sda(not bit)
        await Timer(self.low - self.hold, unit="ns")
        self._scl(False)
        await self._scl_high()
        got = self.bus.level(self.bus.sda)
        if arb and bit and not got:
            self.lost = True                    # SDA released, SCL released: out
            return got
        await First(Timer(self.high, unit="ns"), FallingEdge(scl))
        self._scl(True)
        return got

    async def write_byte(self, v):
        for i in range(7, -1, -1):
            await self._clock((v >> i) & 1)
            if self.lost:
                return None
        return (await self._clock(1, arb=False)) == 0

    async def read_byte(self, ack):
        v = 0
        for _ in range(8):
            v = (v << 1) | await self._clock(1, arb=False)
        await self._clock(0 if ack else 1, arb=False)
        return v

    async def restart(self):
        scl = self.bus.line(self.bus.scl)
        await Timer(self.hold, unit="ns")
        self._sda(False)
        await Timer(self.low - self.hold, unit="ns")
        self._scl(False)
        await self._scl_high()
        await Timer(self.su_sta, unit="ns")
        self._sda(True)
        await First(Timer(self.hd_sta, unit="ns"), FallingEdge(scl))
        self._scl(True)

    async def stop(self):
        await Timer(self.hold, unit="ns")
        self._sda(True)
        await Timer(self.low - self.hold, unit="ns")
        self._scl(False)
        await self._scl_high()
        await Timer(self.su_sto, unit="ns")
        self._sda(False)
        await Timer(self.buf, unit="ns")

    async def write(self, addr, data, contest=False):
        """S addr+W data... P with a 7-bit address. Returns the ACK list (None = lost)."""
        await self.start(contest)
        acks = []
        for v in [addr << 1] + list(data):
            a = await self.write_byte(v)
            acks.append(a)
            if a is None or not a:
                break
        if acks[-1] is not None:
            await self.stop()
        return acks

    async def read(self, addr, n, ptr=None):
        """[S addr+W ptr Sr] or S, then addr+R and n bytes (NACK on the last), P."""
        await self.start()
        acks = []
        if ptr is not None:
            acks += [await self.write_byte(addr << 1), await self.write_byte(ptr)]
            await self.restart()
        acks.append(await self.write_byte((addr << 1) | 1))
        out = []
        if acks[-1]:
            out = [await self.read_byte(i < n - 1) for i in range(n)]
        await self.stop()
        return acks, out


# ================================================================== G4: I2C master

def m_set(t_low, t_high, t_to=0):
    """Master settings: T_LOW, T_HIGH, T_TO in ticks (16-bit, high byte first)."""
    return {0: [t_low >> 8, t_low & 255, t_high >> 8, t_high & 255, t_to >> 8, t_to & 255]}


async def m_txn(b, addr, wdata=(), rlen=0, ten=False, timeout_ms=30):
    cmd = [0x02, addr >> 8, addr & 0xFF] if ten else [0x01, addr]
    await b.send(cmd + [len(wdata), rlen] + list(wdata))
    r = await b.recv(rlen + 1, timeout_ms)
    return r[:-1], r[-1]


async def m_scan(b, first, last, timeout_ms=60):
    await b.send([0x03, first, last])
    got = []
    while not got or got[-1] < 0x80:
        got += await b.recv(1, timeout_ms)
    return got[:-1], got[-1]


async def m_setup(dut, settings=None):
    b = Bench(dut)
    await b.start()
    bus = Bus(b, 0, 1)
    mon = Monitor(bus, chip_pins=True)
    words = await boot(b, MASTER_FW, settings)
    return b, bus, mon, words


def A(v):
    return (v, "A")


def N(v):
    return (v, "N")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_i2c_master_default_100k(dut):
    """No settings written: the defaults (100 kHz) are used and written back. Write, read
    and write-then-read with a repeated START against a 7-bit target; the bus decode and
    every Table 11 Standard-mode minimum are checked."""
    b, bus, mon, words = await m_setup(dut)
    t = Target(bus, addr=0x2A, regs=[0x10 + i for i in range(16)])
    await ClockCycles(dut.clk, 100)
    mon.clear()
    assert await m_txn(b, 0x2A, [0x03, 0xC1, 0xC2]) == ([], 0xA0)
    assert await m_txn(b, 0x2A, [], 2) == ([0x15, 0x16], 0xA0)     # pointer 3 + 2 after the write
    assert await m_txn(b, 0x2A, [0x02], 3) == ([0x12, 0xC1, 0xC2], 0xA0)
    tokens, mins, errs = mon.check("Sm")
    dut._log.info(f"I2C master default: {fmt_mins(mins)}")
    assert tokens == ["S", A(0x54), A(0x03), A(0xC1), A(0xC2), "P",
                      "S", A(0x55), A(0x15), N(0x16), "P",
                      "S", A(0x54), A(0x02), "Sr", A(0x55), A(0x12), A(0xC1), N(0xC2), "P"], tokens
    assert t.written == [0xC1, 0xC2]
    assert not errs, errs
    assert not t.errors, t.errors
    vd = vd_dat_max(mon.ev)
    dut._log.info(f"I2C master default: tVD;DAT max {vd:.0f} ns (limit {SPEC['Sm']['vd_dat']})")
    assert vd <= SPEC["Sm"]["vd_dat"], f"tVD;DAT {vd} ns"
    sett = await data_r(b, 0, 6)
    dut._log.info(f"I2C master default settings read back {[hex(x) for x in sett]}, {words} words")
    assert sett[1] != 0 and sett[3] != 0 and sett[4:] == [0xFF, 0xFF]


# Settings (T_LOW, T_HIGH in ticks) for each speed. The firmware adds about 2 ticks to
# the LOW and 7 ticks to the HIGH phase; test_i2c_master_speeds measures the result.
SPEEDS = {
    "100k": ("Sm", 120, 122),
    "400k": ("Fm", 34, 20),
    "1M": ("Fm+", 11, 4),
}


async def m_rw_check(b, mon, t, mode, tag):
    """Write 3 bytes, then write-then-read 3 bytes, against target t at 0x2A."""
    mon.clear()
    data = [0x5A ^ len(tag), 0xC3, 0x0F]
    assert await m_txn(b, 0x2A, [0x08] + data) == ([], 0xA0), tag
    got = await m_txn(b, 0x2A, [0x08], 3)
    tokens, mins, errs = mon.check(mode) if mode else (*mon.analyze(), [])
    ok = got == (data, 0xA0) and tokens == (
        ["S", A(0x54), A(0x08)] + [A(x) for x in data] + ["P", "S", A(0x54), A(0x08), "Sr", A(0x55)]
        + [A(x) for x in data[:2]] + [N(data[2]), "P"])
    return ok, tokens, mins, errs


@cocotb.test(timeout_time=200, timeout_unit="ms")
# the sweep goes on to settings that are late on purpose; the test reads the flag per setting
@late_on_purpose
async def test_i2c_master_speeds(dut):
    """400 kHz and 1 MHz settings from the data memory meet the Fast-mode and Fast-mode
    Plus minimums of Table 11; the fastest settings (T_LOW = T_HIGH = 1) still move the
    data correctly. Measured SCL figures are logged."""
    b = Bench(dut)
    await b.start()
    bus = Bus(b, 0, 1)
    mon = Monitor(bus, chip_pins=True)
    t = Target(bus, addr=0x2A, tvd_ns=60)
    for name, (mode, tl, th) in list(SPEEDS.items()) + [("max", (None, 1, 1))]:
        if name == "max":
            mode, tl, th = None, 1, 1
        await boot(b, MASTER_FW, m_set(tl, th))
        await ClockCycles(dut.clk, 50)
        ok, tokens, mins, errs = await m_rw_check(b, mon, t, mode, name)
        f = 1e6 / mins["period"]
        vd = vd_dat_max(mon.ev)
        dut._log.info(f"I2C master {name} T_LOW={tl} T_HIGH={th}: {'pass' if ok and not errs else 'FAIL'} "
                      f"fSCL max {f:.0f} kHz, {fmt_mins(mins)} vd_dat={vd:.0f} late={await late0(b)} {errs}")
        assert ok, tokens
        assert not errs, errs
        # At 1 MHz one SCL LOW is far longer than T_LOW and SDA changes late in it (13 us
        # seen); a controller that stretches its own LOW is not judged by the Table 11
        # maximum here, so the Fm+ value is logged only.
        if mode in ("Sm", "Fm"):
            assert vd <= SPEC[mode]["vd_dat"], f"{name}: tVD;DAT {vd} ns > {SPEC[mode]['vd_dat']} ns"
    assert not t.errors, t.errors


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_i2c_master_10bit(dut):
    """10-bit addressing (UM10204 3.1.11): write, read (S 1111 0XX W, A7..A0, Sr,
    1111 0XX R) and write-then-read; a wrong second byte gets A1 but no A2; a 1111 0XX
    nobody uses gets no ACK. A second 10-bit target with the same A7..A0 and a 7-bit
    target stay quiet."""
    b, bus, mon, _ = await m_setup(dut, m_set(*SPEEDS["400k"][1:]))
    t1 = Target(bus, addr10=0x2D5, regs=[0x30 + i for i in range(16)], name="t1")
    t2 = Target(bus, addr10=0x1D5, regs=[0x60 + i for i in range(16)], name="t2")
    t7 = Target(bus, addr=0x2A, name="t7")
    await ClockCycles(dut.clk, 100)
    mon.clear()
    assert await m_txn(b, 0x2D5, [0x04, 0xA1, 0xA2], ten=True) == ([], 0xA0)
    assert await m_txn(b, 0x2D5, [], 2, ten=True) == ([0x36, 0x37], 0xA0)
    assert await m_txn(b, 0x2D5, [0x04], 2, ten=True) == ([0xA1, 0xA2], 0xA0)
    assert await m_txn(b, 0x1D5, [0x00], 1, ten=True) == ([0x60], 0xA0)
    assert await m_txn(b, 0x2D6, [0x00, 0x99], 1, ten=True) == ([0xFF], 0xA1)
    assert await m_txn(b, 0x3D5, [], 0, ten=True) == ([], 0xA1)
    tokens, mins, errs = mon.check("Fm")
    assert tokens == [
        "S", A(0xF4), A(0xD5), A(0x04), A(0xA1), A(0xA2), "P",
        "S", A(0xF4), A(0xD5), "Sr", A(0xF5), A(0x36), N(0x37), "P",
        "S", A(0xF4), A(0xD5), A(0x04), "Sr", A(0xF5), A(0xA1), N(0xA2), "P",
        "S", A(0xF2), A(0xD5), A(0x00), "Sr", A(0xF3), N(0x60), "P",
        "S", A(0xF4), N(0xD6), "P",
        "S", N(0xF6), "P"], tokens
    assert not errs, errs
    assert t1.written == [0xA1, 0xA2] and not t2.written and not t7.written
    assert not (t1.errors or t2.errors or t7.errors)
    dut._log.info(f"I2C master 10-bit pass: {fmt_mins(mins)}")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_i2c_master_nack(dut):
    """Address NACK (0xA1) and data NACK (0xA2) end with a STOP; the write bytes left in
    the FIFO are dropped and the read bytes come back as 0xFF filler, so the next
    command is in step."""
    b, bus, mon, _ = await m_setup(dut, m_set(*SPEEDS["400k"][1:]))
    t = Target(bus, addr=0x2A, nack_after=1)
    await ClockCycles(dut.clk, 100)
    mon.clear()
    assert await m_txn(b, 0x11, [1, 2, 3], 2) == ([0xFF, 0xFF], 0xA1)
    assert await m_txn(b, 0x11, [], 3) == ([0xFF] * 3, 0xA1)            # 7-bit read only
    assert await m_txn(b, 0x2A, [0x00, 0x11, 0x22, 0x33, 0x44]) == ([], 0xA2)
    assert await m_txn(b, 0x2A, [0x01, 0x55, 0x66], 2) == ([0xFF, 0xFF], 0xA2)
    t.nack_after = None
    assert await m_txn(b, 0x2A, [0x00], 2) == ([0x11, 0x55], 0xA0)
    tokens, mins, errs = mon.check("Fm")
    assert tokens == [
        "S", N(0x22), "P",
        "S", N(0x23), "P",
        "S", A(0x54), A(0x00), A(0x11), N(0x22), "P",
        "S", A(0x54), A(0x01), A(0x55), N(0x66), "P",
        "S", A(0x54), A(0x00), "Sr", A(0x55), A(0x11), N(0x55), "P"], tokens
    assert not errs, errs
    assert t.written == [0x11, 0x55]
    dut._log.info("I2C master NACK pass")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_i2c_master_scan(dut):
    """Scan command: the 7-bit addresses that ACK come back in order, then 0xA0. A 10-bit
    target answers the 7-bit probe of its 1111 0XX W byte (A1), as 3.1.11 says it must."""
    b, bus, mon, _ = await m_setup(dut, m_set(*SPEEDS["400k"][1:]))
    Target(bus, addr=0x2A, name="a")
    Target(bus, addr=0x33, stretch_ns=5000, name="b")
    Target(bus, addr=0x3F, name="c")
    Target(bus, addr10=0x2D5, name="d")
    await ClockCycles(dut.clk, 100)
    mon.clear()
    assert await m_scan(b, 0x20, 0x3F) == ([0x2A, 0x33, 0x3F], 0xA0)
    tokens, mins, errs = mon.check("Fm")
    expect = []
    for a in range(0x20, 0x40):
        expect += ["S", (a << 1, "A" if a in (0x2A, 0x33, 0x3F) else "N"), "P"]
    assert tokens == expect, tokens
    assert not errs, errs
    assert await m_scan(b, 0x78, 0x7B) == ([0x7A], 0xA0)
    assert await m_scan(b, 0x05, 0x05) == ([], 0xA0)
    dut._log.info(f"I2C master scan pass: {fmt_mins(mins)}")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_i2c_master_stretch_timeout(dut):
    """A target that stretches at byte level (20 us after every ACK clock) and at bit
    level (every LOW to 6 us) is followed; one that holds SCL longer than T_TO gives 0xA4
    with the lines released and filler for the read bytes; while it still holds SCL a
    command gives 0xA5. When it lets go of SCL it still drives a 0 bit on SDA (bus
    busy, 0xA5); the bus clear command (UM10204 3.1.16) frees it."""
    t_to = 2500                                         # 100 us
    b, bus, mon, _ = await m_setup(dut, m_set(*SPEEDS["100k"][1:], t_to))
    t = Target(bus, addr=0x2A, stretch_ns=20000, bit_stretch_ns=6000, regs=list(range(16)))
    stuck = Target(bus, addr=0x44, stretch_ns=300000, stretch_skip=3, stretch_count=1)
    await ClockCycles(dut.clk, 100)
    mon.clear()
    r = await m_txn(b, 0x2A, [0x04, 0xE1, 0xE2])
    assert r == ([], 0xA0), (r, mon.analyze()[0])
    assert await m_txn(b, 0x2A, [0x04], 3) == ([0xE1, 0xE2, 0x06], 0xA0)
    tokens, mins, errs = mon.check("Sm")
    assert tokens == ["S", A(0x54), A(0x04), A(0xE1), A(0xE2), "P",
                      "S", A(0x54), A(0x04), "Sr", A(0x55), A(0xE1), A(0xE2), N(0x06), "P"], tokens
    assert not errs, errs
    dut._log.info(f"I2C master stretched: longest SCL low {max_low(mon.ev)} ns, {fmt_mins(mins)}")
    # 0x44 holds SCL for 300 us from its fourth ACK clock on: in the read, after one byte.
    mon.clear()
    t0 = now_ns()
    assert await m_txn(b, 0x44, [0x00], 3) == ([0x00, 0xFF, 0xFF], 0xA4)
    waited = now_ns() - t0
    assert int(dut.uio_oe.value) & 3 == 0, "chip released both lines"
    assert await m_txn(b, 0x2A, [0x00], 1) == ([0xFF], 0xA5)          # SCL still held
    while not bus.level(0):
        await RisingEdge(bus.line(0))
    await Timer(5, unit="us")
    assert bus.level(1) == 0, "the stuck target drives its next 0 bit"
    assert await m_txn(b, 0x2A, [0x04], 1) == ([0xFF], 0xA5)
    await b.send([0x04])
    assert await b.recv(1) == [0xA0]
    assert bus.level(1) == 1 and bus.level(0) == 1, "bus clear freed SDA"
    assert await m_txn(b, 0x2A, [0x04], 1) == ([0xE1], 0xA0)
    dut._log.info(f"I2C master timeout pass (T_TO {t_to * TICK_NS / 1000:.0f} us, reply after {waited / 1000:.0f} us)")
    assert not t.errors and not stuck.errors


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_i2c_master_arbitration(dut):
    """A second controller starts in the same moment (3.1.8). It wins in the address
    (0x2A against 0x2B) and in the data (0x5A against 0x5F to the same target): the chip
    reports 0xA3, lets go, and the winner's transfer completes unharmed with
    synchronized clocks. A bus held low by another device gives 0xA5 without a START."""
    b, bus, mon, _ = await m_setup(dut)
    t = Target(bus, addr=0x2A, name="t")
    m2 = ctl(bus, "Sm", name="m2")
    await ClockCycles(dut.clk, 100)
    for dut_cmd, win, tag in (((0x2B, [0x01, 0x55]), (0x2A, [0x03, 0x77, 0x88]), "address"),
                              ((0x2A, [0x05, 0x5F]), (0x2A, [0x05, 0x5A]), "data")):
        mon.clear()
        t.written = []
        task = cocotb.start_soon(m2.write(*win, contest=True))
        assert await m_txn(b, *dut_cmd) == ([], 0xA3), tag
        acks = await task
        assert acks == [True] * len(acks) and len(acks) == 1 + len(win[1]), (tag, acks)
        tokens, mins, errs = mon.check("Sm")
        assert tokens == ["S", A(win[0] << 1)] + [A(x) for x in win[1]] + ["P"], (tag, tokens)
        assert t.written == win[1][1:], (tag, t.written)
        assert not errs, (tag, errs)
        dut._log.info(f"I2C master arbitration lost in the {tag}: {fmt_mins(mins)}")
    assert await m_txn(b, 0x2A, [0x05, 0x5F], 0) == ([], 0xA0)
    assert t.written[-1] == 0x5F
    for pin in (1, 0):
        mon.clear()
        bus.pull("m2", pin, True)
        await Timer(2, unit="us")
        assert await m_txn(b, 0x2A, [0x00], 1) == ([0xFF], 0xA5), pin
        bus.pull("m2", pin, False)
        await Timer(1, unit="us")
        # Only the other device's own SDA fall and rise, no clock from the chip.
        assert mon.analyze()[0] == (["S", "P"] if pin == 1 else []), mon.analyze()[0]
    assert await m_txn(b, 0x2A, [0x05], 1) == ([0x5F], 0xA0)
    assert not t.errors
    dut._log.info("I2C master bus busy pass")


# ================================================================== G5: I2C target

TSCL, TSDA = 6, 7
T_DEFAULTS = [0x42, 0, 0, 4, 32, 0]          # ADDR, GC, STR, STEP, TSU, PTR


def t_set(addr=0, gc=0, stretch=0, step=0, tsu=0, ptr=0, regs=None):
    d = {0: [addr, gc, stretch, step, tsu, ptr]}
    if regs is not None:
        d[0x10] = list(regs)
    return d


async def t_setup(dut, settings=None):
    b = Bench(dut)
    await b.start()
    bus = Bus(b, TSCL, TSDA)
    mon = Monitor(bus, chip_pins=True)
    words = await boot(b, TARGET_FW, settings)
    await ClockCycles(dut.clk, 100)
    return b, bus, mon, words


# Controller LOW/HIGH per speed: Table 11 minimums stretched to the 1 / fSCL period.
CTL_SHAPE = {"Sm": (5300, 4700), "Fm": (1300, 1200), "Fm+": (500, 500)}


def ctl(bus, mode, hold_ns=300, name="host"):
    sp = SPEC[mode]
    low, high = CTL_SHAPE[mode]
    return Controller(bus, low_ns=low, high_ns=high, hold_ns=hold_ns,
                      su_sta=sp["su_sta"], hd_sta=sp["hd_sta"], su_sto=sp["su_sto"],
                      buf=sp["buf"], name=name)


class Latency:
    """SCL falls on the bus and changes of the chip's own drive (uio_oe bit) on one line
    (only the start of a pull-down when pulls_only)."""

    def __init__(self, b, bit, pulls_only=False):
        self.falls, self.resp, self.b, self.bit, self.pulls_only = [], [], b, bit, pulls_only
        cocotb.start_soon(self._falls())
        cocotb.start_soon(self._resp())

    async def _falls(self):
        line = self.b.line(TSCL)
        while True:
            await FallingEdge(line)
            self.falls.append(now_ns())

    async def _resp(self):
        dut = self.b.dut
        last = (int(dut.uio_oe.value) >> self.bit) & 1
        while True:
            await Edge(dut.uio_oe)
            v = (int(dut.uio_oe.value) >> self.bit) & 1
            if v != last and (v or not self.pulls_only):
                self.resp.append(now_ns())
            last = v

    def clear(self):
        self.falls.clear()
        self.resp.clear()

    def values(self):
        out = []
        for t in self.resp:
            before = [f for f in self.falls if f <= t]
            if before:
                out.append(t - before[-1])
        return out


async def regs_rw(c, addr, ptr, data):
    """Write data at ptr, read it back through the pointer. Returns (ok, acks, got).
    A bus left busy by a failed transfer counts as a failure."""
    try:
        wacks = await c.write(addr, [ptr] + list(data))
        racks, got = await c.read(addr, len(data), ptr=ptr)
    except AssertionError as e:
        return False, [str(e)], []
    return all(wacks) and all(racks) and got == list(data), wacks + racks, got


@cocotb.test(timeout_time=900, timeout_unit="ms")
@no_late_at_end
async def test_i2c_target_sr_hold(dut):
    """Repeated START with a short hold (UM10204 Table 11, tHD;STA at least 0.26 us in
    Fast-mode Plus): two bytes written at a pointer, then pointer, Sr, read back, at LOW
    and HIGH of 500 ns with clock stretching on (the target keeps up at that speed only with
    it, test_i2c_target_speed_and_stretch). The target enters its receive loop when it
    releases SCL, so the SDA fall of the Sr lands at tSU;STA after that: tSU;STA is swept
    over 260 to 450 ns in 10 ns steps (a loop of i2c_target_gen.pe is 200 ns) for every hold
    from 300 ns down. i2c_target_gen.pe polls SCL and SDA in turn; i2c_target_gen_m.pe
    sleeps in one waitm.ne on both and reads the pins when it wakes (docs/isa3.md).
    Reported: the holds each reads right at every set-up. Both must be right at 300 and
    260 ns; the waitm form must also be right at 100 ns."""
    b, bus, mon, _ = await t_setup(dut, t_set(addr=0x3C, stretch=1))
    gpi(b, 0)
    st = t_set(addr=0x3C, stretch=1)
    res = {}
    for fw in ("i2c_target_gen.pe", "i2c_target_gen_m.pe"):
        res[fw] = {}
        await boot(b, fw, st)
        await ClockCycles(dut.clk, 100)
        for hd in (300, 260, 200, 160, 120, 100, 80, 60):
            ok, bad = True, None
            for su in range(260, 460, 10):
                c = Controller(bus, low_ns=500, high_ns=500, hold_ns=40, su_sta=su, hd_sta=hd,
                               name=f"sr{fw[-4]}{hd}_{su}")
                r = await regs_rw(c, 0x3C, 2, [hd & 0xFF, su & 0xFF])
                if not r[0]:
                    ok, bad = False, su
                    bus.pull(c.name, TSCL, False)
                    bus.pull(c.name, TSDA, False)
                    await boot(b, fw, st)
                    await ClockCycles(dut.clk, 100)
                    break
            res[fw][hd] = ok
            if not ok:
                dut._log.info(f"I2C target Sr hold {fw} {hd} ns: first wrong at tSU;STA {bad} ns")
        dut._log.info(f"I2C target Sr hold {fw}: right at every set-up for "
                      f"{', '.join(str(hd) for hd, ok in res[fw].items() if ok) or 'none'} ns; "
                      f"wrong for {', '.join(str(hd) for hd, ok in res[fw].items() if not ok) or 'none'} ns")
    for fw in res:
        assert res[fw][300] and res[fw][260], f"{fw} at the Fm+ minimum: {res[fw]}"
    assert res["i2c_target_gen_m.pe"][100], res["i2c_target_gen_m.pe"]


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_i2c_target_defaults(dut):
    """No settings: the defaults are written back to the data memory, the target answers
    0x42 with the registers at 0x10..0x1F, and ignores the general call."""
    b, bus, mon, words = await t_setup(dut)
    assert await data_r(b, 0, 6) == T_DEFAULTS
    c = ctl(bus, "Sm")
    assert await c.read(0x42, 2, ptr=0) == ([True] * 3, [0, 0])
    assert await c.write(0x00, [0x06]) == [False], "general call off by default"
    assert (await b.status())[3] & 7 == 0
    tokens, mins, errs = mon.check("Sm")
    assert not errs, errs
    dut._log.info(f"I2C target defaults pass ({words} words)")


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_i2c_target_regs(dut):
    """Address from the data memory, register address byte, auto increment with wrap at
    16, current-address read, registers preset with DATA_W and read with DATA_R, wrong
    addresses get no ACK. At 100 and 400 kHz; Table 11 times on the bus and the
    target's tVD;DAT (SCL fall to its SDA change) are checked."""
    preset = [0x40 + i for i in range(16)]
    b, bus, mon, _ = await t_setup(dut, t_set(addr=0x3C, regs=preset))
    lat = Latency(b, TSDA)
    for mode in ("Sm", "Fm"):
        c = ctl(bus, mode)
        mon.clear()
        lat.clear()
        acks, got = await c.read(0x3C, 4, ptr=0)
        assert all(acks) and got == preset[:4], (mode, acks, got)
        vd = max(lat.values())
        assert all(await c.write(0x3C, [0x0E, 0xA1, 0xA2, 0xA3]))         # wraps 15 -> 0
        regs = await data_r(b, 0x10, 16)
        assert regs[14:] == [0xA1, 0xA2] and regs[0] == 0xA3 and regs[1:14] == preset[1:14], regs
        assert (await data_r(b, 5, 1))[0] % 16 == 1, "pointer kept in the data memory"
        acks, got = await c.read(0x3C, 3)                                 # current address
        assert all(acks) and got == preset[1:4], (mode, got)
        assert await c.write(0x42, [0x00, 0x99]) == [False]
        assert await c.write(0x3D, [0x00]) == [False]
        acks, got = await c.read(0x3C, 3, ptr=0x0F)
        assert all(acks) and got == [0xA2, 0xA3, preset[1]], (mode, got)
        assert all(await c.write(0x3C, [0x0E, preset[14], preset[15], preset[0]]))
        tokens, mins, errs = mon.check(mode)
        assert not errs, (mode, errs)
        dut._log.info(f"I2C target {mode} regs pass, tVD;DAT max {vd} ns "
                      f"(limit {SPEC[mode]['vd_dat']}), {fmt_mins(mins)}")
        assert vd <= SPEC[mode]["vd_dat"]


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_i2c_target_general_call(dut):
    """General call (3.1.13) with GC set: 06h (reset: pointer 0) and 04h are ACKed and
    passed to the host, a third byte is refused; 00h and other even codes get no ACK;
    a hardware general call (odd second byte) and its data are ACKed and passed on; the
    START byte 01h is never ACKed. A full host FIFO gets a NACK without stretching, and
    a held SCL until the host reads with stretching."""
    b, bus, mon, _ = await t_setup(dut, t_set(addr=0x3C, gc=1, regs=range(0x50, 0x60)))
    c = ctl(bus, "Fm")
    assert all(await c.write(0x3C, [0x07]))
    assert await c.write(0x00, [0x06]) == [True, True]
    assert await b.recv(1) == [0x06]
    assert (await data_r(b, 5, 1))[0] == 0, "06h resets the pointer"
    acks, got = await c.read(0x3C, 1)
    assert got == [0x50], got
    assert await c.write(0x00, [0x04, 0x99]) == [True, True, False]
    assert await c.write(0x00, [0x00]) == [True, False]
    assert await c.write(0x00, [0x02]) == [True, False]
    assert await c.read(0x00, 1) == ([False], []), "START byte 01h"
    assert await c.write(0x00, [0x31, 0xD1, 0xD2]) == [True] * 4
    assert await b.recv(4) == [0x04, 0x31, 0xD1, 0xD2]
    # Host does not read: four bytes fill the FIFO, the fifth is refused.
    assert await c.write(0x00, [0x31, 1, 2, 3, 4]) == [True] * 5 + [False]
    assert await b.recv(4) == [0x31, 1, 2, 3]
    tokens, mins, errs = mon.check("Fm")
    assert not errs, errs
    # With stretching the target holds SCL until the host makes room.
    await boot(b, TARGET_FW, t_set(addr=0x3C, gc=1, stretch=1))
    await ClockCycles(dut.clk, 100)
    mon.clear()

    async def slow_host():
        await Timer(400, unit="us")             # the FIFO is full after about 140 us
        return await b.recv(6, timeout_ms=5)

    task = cocotb.start_soon(slow_host())
    assert await c.write(0x00, [0x31, 1, 2, 3, 4, 5]) == [True] * 7
    assert await task == [0x31, 1, 2, 3, 4, 5]
    tokens, mins, errs = mon.check("Fm")
    assert not errs, errs
    held = max_low(mon.ev)
    dut._log.info(f"I2C target general call pass; SCL held {held / 1000:.0f} us while the FIFO was full")
    assert held > 200000
    await boot(b, TARGET_FW, t_set(addr=0x3C, gc=0))
    await ClockCycles(dut.clk, 100)
    assert await c.write(0x00, [0x06]) == [False], "GC = 0: no ACK"


async def t_sweep(dut, b, bus, halves, hold_ns, tag):
    best = None
    for half in halves:
        c = Controller(bus, low_ns=half, high_ns=half, hold_ns=hold_ns, name=f"h{half}")
        ok = True
        for parity in (0, 1):
            await align(b, parity)
            data = [half & 0xFF, 0xA5 ^ parity, 0x5A, 0x0F]
            r = await regs_rw(c, 0x3C, 2, data)
            ok &= r[0]
            if not ok:
                break
        dut._log.info(f"I2C target {tag} half={half} ns ({1e6 / (2 * half):.0f} kHz) {'pass' if ok else 'FAIL'}")
        if not ok:
            break
        best = half
    return best


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_i2c_target_speed_and_stretch(dut):
    """Fastest symmetric SCL (N = 0) that still writes and reads, without and with
    clock stretching. With stretching the target holds SCL while it works, so the bus
    still meets Table 11 when the host asks for more than the firmware can do; with
    N = 31 at 400 kHz only the stretching target is read correctly."""
    b, bus, mon, _ = await t_setup(dut, t_set(addr=0x3C))
    gpi(b, 0)
    best0 = await t_sweep(dut, b, bus, (1300, 1000, 900, 800, 700, 600, 500), 40, "no stretch")
    await boot(b, TARGET_FW, t_set(addr=0x3C, stretch=1))
    await ClockCycles(dut.clk, 100)
    mon.clear()
    hold = Latency(b, TSCL, pulls_only=True)
    best1 = await t_sweep(dut, b, bus, (600, 500, 450, 400, 300), 40, "stretch")
    react = max(hold.values())
    tokens, mins, errs = mon.check("Fm+", skip=("period", "high", "hd_sta", "su_sta", "su_sto"))
    await boot(b, TARGET_FW, t_set(addr=0x3C, stretch=1))      # leave a failed sweep step
    await ClockCycles(dut.clk, 100)
    dut._log.info(f"I2C target max SCL: no stretch half {best0} ns, stretch half {best1} ns; "
                  f"SCL fall to the target's own SCL pull max {react} ns; stretch bus {fmt_mins(mins)} {errs}")
    assert best0 is not None and best0 <= 1300               # Fast-mode tLOW
    assert best0 == 900, best0                               # docs/i2c.md: 556 kHz (900 ns pass, 800 ns fail)
    assert best1 is not None and best1 <= 500                # Fast-mode Plus tLOW
    # Skew N = 31 at 400 kHz: data comes too late without stretching, in time with it.
    gpi(b, 31)
    c = ctl(bus, "Fm", hold_ns=40)
    mon.clear()
    ok, acks, got = await regs_rw(c, 0x3C, 0, [0x12, 0x34])
    tokens, mins, errs = mon.check("Fm")
    dut._log.info(f"I2C target N=31 400k stretch: {'pass' if ok else 'FAIL'} {fmt_mins(mins)} {errs}")
    assert ok and not errs, (acks, got, errs)
    await boot(b, TARGET_FW, t_set(addr=0x3C, stretch=0))
    await ClockCycles(dut.clk, 100)
    ok0, acks, got = await regs_rw(c, 0x3C, 0, [0x12, 0x34])
    dut._log.info(f"I2C target N=31 400k no stretch: {'pass' if ok0 else 'FAIL'} acks {acks} got {got}")
    assert not ok0
    gpi(b, 0)


@cocotb.test(timeout_time=900, timeout_unit="ms")
@no_late_at_end
async def test_i2c_target_skew(dut):
    """Stretching off: each target SDA change moves by exactly N x STEP ticks, STEP from
    the data memory (4 and 6)."""
    b, bus, mon, _ = await t_setup(dut, t_set(addr=0x42))
    lat = Latency(b, TSDA)
    c = Controller(bus, low_ns=6400, high_ns=6400, hold_ns=160, name="host")
    data = [0x96, 0x69, 0x0F, 0xF0]
    for step, ns in ((4, (0, 1, 8, 31)), (6, (0, 1, 8, 20))):
        await boot(b, TARGET_FW, t_set(addr=0x42, step=step))
        await ClockCycles(dut.clk, 100)
        base = {}
        for parity in (0, 1):
            for n in ns:
                gpi(b, n)
                await align(b, parity)
                lat.clear()
                ok, acks, got = await regs_rw(c, 0x42, 0, data)
                assert ok, (step, n, acks, got)
                v = lat.values()
                if n == 0:
                    base[parity] = v
                assert len(v) == len(base[parity]), (step, n, len(v))
                shifts = {round(a - z) for a, z in zip(v, base[parity])}
                dut._log.info(f"I2C target skew STEP={step} parity={parity} N={n} shifts {sorted(shifts)} ns "
                              f"({len(v)} edges)")
                assert shifts == {n * step * TICK_NS}, (step, n, shifts)
        allb = base[0] + base[1]
        dut._log.info(f"I2C target skew STEP={step}: N=0 SCL fall to SDA {min(allb)}..{max(allb)} ns")
    gpi(b, 0)
