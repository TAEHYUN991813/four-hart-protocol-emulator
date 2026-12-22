# Intel 처리기 데이터시트 PECI 장, Microchip·Maxim PECI 타이밍 표, Intel 특허, Linux peci 로 쓴 독립 originator·client 모델로 peci.pe 의 bit 폭, negotiation, client 가 내는 FCS, AW FCS, Abort FCS, 명령을 clock 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/peci.pe. Run from a private run directory (docs/peci.md),
COCOTB_TEST_MODULES=test_peci; PECI_FW selects another firmware file (controls).

The PECI specification itself is not public. The models are written from:
- Intel Xeon E5-1600/2600/4600 Datasheet Vol 1 (326508-002, May 2012) 2.5: the bus idles
  near 0 V and every bit begins with a driven rising edge; 2 kbit/s to 2 Mbit/s; two FCS
  bytes are returned by the client, the first covers address, WL, RL and the write
  bytes, the second the read data; Ping is WL 0 RL 0 and with no client the host reads
  all zeros (2.5.3.1); GetDIB F7h (1, 8); GetTemp 01h (1, 2), 2's complement 1/64 degree,
  LSB first; RdPkgConfig A1h (5, 5) and WrPkgConfig A5h (10, 1, AW FCS); completion code
  40h pass, 90h invalid; Figures 2-4 and 2-9 give Ping(30h) FCS E1h, GetTemp FCS EFh and
  the read data 80 FD with Read FCS 4Bh;
- Microchip DS00002372A Table 3-1 and Maxim MAX6618 timing: tBIT 0.495 to 500 us, high
  time of a 1 0.6 to 0.8 tBIT, of a 0 0.2 to 0.4 tBIT, relative to the negotiated tBIT;
  MAX6618: the client asserts the line high for a 1 within 0.2 tBIT; the message stop is
  two bit times without a rising edge; at least 2 tBIT low before a message;
- US 8,165,160 B2 (Intel): two address timing negotiation bits, the address, one
  message timing bit, WL, RL, write data; Write FCS and Read FCS driven by the client;
  the AW FCS is the FCS of the bytes before it with its most significant bit inverted;
  worked example 20 04 00 10 E2 39: FCS D0h, AW FCS 50h, Write FCS 89h;
- Andigilog aSC7531 (SST, the same wire layer): the negotiation bits are 0s; CRC-8
  x^8 + x^2 + x + 1 from 0; the Abort FCS is the one's complement of the right FCS;
- Linux drivers/peci (request.c, internal.h): command codes and lengths, address range
  30h..37h, AW FCS = CRC-8 ^ 80h.
Not found in public text and chosen here: the value of the message timing bit (0, like the
negotiation bits) and the bit order inside a byte (MSB first). Only pins, host bytes and
data memory addresses come from the firmware header. Results are printed as 'PECI ...'.
"""
import os
import sys

import cocotb
from cocotb.triggers import Edge, Event, First, ReadOnly, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("PECI_FW", os.path.join(HERE, "..", "firmware", "peci.pe"))
PO, PC = 0, 1
O_Q, O_WFCS, O_RFCS, C_ADDR, C_TEMP, C_DIB, C_MSG, C_ABT, C_PKW = 0, 1, 2, 3, 4, 6, 0x0E, 0x0F, 0x1F
PKG = 0xC0
DIB = [0x04, 0x34, 0, 0, 0, 0, 0, 0]
PAD = 1         # clocks the pad rule delays a push-pull high from release (docs/dual_role.md)


def text():
    with open(FW, encoding="utf8") as f:
        return f.read()


# ---------------------------------------------------------------- PECI model
def crc8(data, c=0):
    for byte in data:
        c ^= byte
        for _ in range(8):
            c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


def aw_fcs(addr, wl, rl, wbytes):
    """US 8,165,160 / Linux: CRC-8 of address, WL, RL and the write bytes before it, MSB
    inverted."""
    return crc8([addr, wl, rl] + list(wbytes)) ^ 0x80


def bits_of(v):
    return [(v >> (7 - i)) & 1 for i in range(8)]


def value_of(bits):
    v = 0
    for x in bits:
        v = (v << 1) | x
    return v


def client_answer(msg, addr, temp, pkg, dib):
    """The client's side of a message: (Write FCS, read bytes) or None when the message
    is not for it. msg = (address, WL, RL, write bytes)."""
    a, wl, rl, w = msg
    if a != addr:
        return None
    fcs = crc8([a, wl, rl] + list(w))
    ok, rd = False, []
    if wl == 0 and rl == 0:
        ok = True
    elif w and w[0] == 0xF7 and wl == 1 and rl == 8:
        ok, rd = True, list(dib)
    elif w and w[0] == 0x01 and wl == 1 and rl == 2:
        ok, rd = True, [temp & 0xFF, temp >> 8]
    elif w and w[0] == 0xA1 and wl == 5 and rl == 5:
        i = w[2]
        ok, rd = True, ([0x40] + pkg[i] if i < 4 else [0x90, 0, 0, 0, 0])
    elif w and w[0] == 0xA5 and wl == 10 and rl == 1 and w[9] == aw_fcs(a, wl, rl, w[:9]):
        i = w[2]
        ok, rd = True, ([0x40] if i < 4 else [0x90])
        if i < 4:
            pkg[i] = list(w[5:9])
    if not ok:
        return fcs ^ 0xFF, None           # Abort FCS
    return fcs, rd


class Wire:
    """The PECI wire: low through a pull-down; the chip pins PO and PC and the model each
    drive it high or let it go (wired-OR). Records the wire level and every chip drive
    change in clocks; a chip pin driving low is an error."""

    def __init__(self, b):
        self.b, self.dut, self.model = b, b.dut, 0
        self.ev, self.chip, self.errors = [], {PO: [], PC: []}, []
        self.level, self.cd = 0, {PO: 0, PC: 0}
        self.evt = Event()
        self._update()
        cocotb.start_soon(self._run())

    def _update(self):
        oe, out = int(self.dut.uio_oe.value), int(self.dut.uio_out.value)
        t = now_clk()
        hi = self.model
        for p in (PO, PC):
            d = (oe >> p) & 1
            if d and not (out >> p) & 1:
                self.errors.append(f"pin {p} driven low at {t}")
            v = d and (out >> p) & 1
            if v != self.cd[p]:
                self.cd[p] = v
                self.chip[p].append((t, v))
            hi |= v
        for p in (PO, PC):
            self.b.drive(p, 1 if hi else 0)
        if hi != self.level:
            self.level = hi
            self.ev.append((t, hi))
            self.evt.set()
            self.evt = Event()

    async def _run(self):
        while True:
            await First(Edge(self.dut.uio_oe), Edge(self.dut.uio_out))
            await ReadOnly()                # both registers settled (they change together)
            await Timer(1, unit="ps")
            self._update()

    def set(self, v):
        self.model = v
        self._update()

    async def rise(self):
        """The next 0 to 1 change of the wire (as settled: a pin's release goes through a
        zero-time glitch in the bench, which the wire level does not show)."""
        while self.level:
            await self.evt.wait()
        while not self.level:
            await self.evt.wait()


def pulses(ev):
    """(start, end) of every high stretch in a list of (clock, level)."""
    out, st = [], None
    for c, v in ev:
        if v and st is None:
            st = c
        elif not v and st is not None:
            out.append((st, c))
            st = None
    return out


class ModelOriginator:
    """Originator on the wire: tBIT in ps; high time of a 0 and a 1 as fractions."""

    def __init__(self, wire, tbit_ps=8_000_000, h0=0.25, h1=0.75):
        self.w, self.t, self.h0, self.h1 = wire, tbit_ps, h0, h1
        self.client_bits = []           # (rise clock, wire high clocks, value read)
        self.prev = tbit_ps

    async def out(self, v):
        hi = round(self.t * (self.h1 if v else self.h0))
        self.w.set(1)
        await Timer(hi, unit="ps")
        self.w.set(0)
        await Timer(self.t - hi, unit="ps")

    async def inp(self):
        q = round(self.t * self.h0)
        t0 = now_clk()
        self.w.set(1)
        await Timer(q, unit="ps")
        self.w.set(0)
        await Timer(self.t // 2 - q, unit="ps")
        v = self.w.level
        await Timer(self.t - self.t // 2, unit="ps")
        self.client_bits.append((t0, v))
        return v

    async def byte_out(self, v):
        for x in bits_of(v):
            await self.out(x)

    async def byte_in(self):
        return value_of([await self.inp() for _ in range(8)])

    async def message(self, addr, wl, rl, w):
        """Returns (Write FCS, read bytes, Read FCS)."""
        await Timer(3 * max(self.t, self.prev), unit="ps")   # over 2 tBIT, also the last one
        self.prev = self.t
        await self.out(0)
        await self.out(0)                           # timing negotiation
        await self.byte_out(addr)
        await self.out(0)                           # message timing
        await self.byte_out(wl)
        await self.byte_out(rl)
        for x in w:
            await self.byte_out(x)
        wf = await self.byte_in()
        rd, rf = [], None
        if rl and wf == crc8([addr, wl, rl] + list(w)):
            rd = [await self.byte_in() for _ in range(rl)]
            rf = await self.byte_in()
        return wf, rd, rf


class ModelClient:
    """Client on the wire (address `addr`): measures tBIT from the negotiation bits, reads
    bits at half of it, answers per client_answer, driving a 1 from 2 % to 70 % of tBIT.
    Also times every originator pulse."""

    def __init__(self, wire, addr, temp=0xFD80, bad_rfcs=False):
        self.w, self.addr, self.temp = wire, addr, temp
        self.pkg = [[0x11, 0x22, 0x33, 0x44], [1, 2, 3, 4], [0, 0, 0, 0], [0xFF] * 4]
        self.bad = bad_rfcs
        self.log, self.errors = [], []
        cocotb.start_soon(self._run())

    async def _rise(self):
        await self.w.rise()

    async def _bit(self, tbit_ps):
        await self._rise()
        t0 = get_sim_time("ps")
        await Timer(tbit_ps // 2, unit="ps")
        return self.w.level, t0

    async def _byte(self, tbit_ps):
        return value_of([(await self._bit(tbit_ps))[0] for _ in range(8)])

    async def _drive(self, v, tbit_ps):
        for x in bits_of(v):
            await self._rise()
            if x:
                await Timer(tbit_ps // 50, unit="ps")
                self.w.set(1)
                await Timer(tbit_ps * 70 // 100 - tbit_ps // 50, unit="ps")
                self.w.set(0)
            else:
                await Timer(tbit_ps // 2, unit="ps")

    async def _stop(self, tb):
        """Wait for the end of a message: the wire low for 2 tBIT without a rising edge."""
        while True:
            r = await First(self.w.evt.wait(), Timer(2 * tb, unit="ps"))
            if isinstance(r, Timer) and not self.w.level:
                return

    async def _run(self):
        tb = 20_000_000
        while True:
            await self._stop(tb)
            await self._rise()
            t1 = get_sim_time("ps")
            await self._rise()
            tb = get_sim_time("ps") - t1
            a = await self._byte(tb)
            await self._bit(tb)                     # message timing bit
            wl = await self._byte(tb)
            rl = await self._byte(tb)
            w = [await self._byte(tb) for _ in range(wl)]
            msg = (a, wl, rl, w)
            ans = client_answer(msg, self.addr, self.temp, self.pkg, DIB)
            self.log.append((msg, ans, tb))
            if ans is None:
                continue
            fcs, rd = ans
            await self._drive(fcs, tb)
            if rd:
                for x in rd:
                    await self._drive(x, tb)
                await self._drive(crc8(rd) ^ (0x01 if self.bad else 0), tb)


def check_chip_pulses(chip_ev, quarter_clk):
    """Every high pulse the chip drives is 0.2 to 0.4 or 0.6 to 0.8 tBIT (Microchip Table
    3-1), and in fact one or three quarters less one clock exactly: the firmware raises and
    lowers the pin on the quarter grid, and the pad rule (docs/dual_role.md, Pad timing)
    enables a push-pull high from release one clock after the instruction, which this
    idle-low wire shows. The rise to rise time is not changed (bit_periods)."""
    w = {e - s for s, e in pulses(chip_ev)}
    tb = 4 * quarter_clk
    for x in w:
        assert 0.2 <= x / tb <= 0.4 or 0.6 <= x / tb <= 0.8, f"chip pulse {x} clocks = {x / tb:.3f} tBIT"
    assert w <= {quarter_clk - PAD, 3 * quarter_clk - PAD}, f"chip pulses {sorted(w)} clocks"
    return sorted(w)


def bit_periods(chip_ev):
    """Rise to rise of the chip's pulses inside messages (shorter than 3 tBIT)."""
    p = pulses(chip_ev)
    return sorted({b[0] - a[0] for a, b in zip(p, p[1:])})


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_peci_model(dut):
    """The model alone against the published vectors."""
    assert crc8([0x30, 0x00, 0x00]) == 0xE1                         # E5 Figure 2-4
    assert crc8([0x30, 0x01, 0x02, 0x01]) == 0xEF                   # E5 Figure 2-9
    assert crc8([0x80, 0xFD]) == 0x4B
    assert crc8([0x20, 0x04, 0x00, 0x10, 0xE2, 0x39]) == 0xD0       # US 8,165,160
    assert aw_fcs(0x20, 0x04, 0x00, [0x10, 0xE2, 0x39]) == 0x50
    assert crc8([0x20, 0x04, 0x00, 0x10, 0xE2, 0x39, 0x50]) == 0x89
    w = [0xA5, 0x00, 0x02, 0x00, 0x00, 1, 2, 3, 4]
    w.append(aw_fcs(0x30, 10, 1, w))
    pkg = [[0] * 4 for _ in range(4)]
    assert client_answer((0x30, 10, 1, w), 0x30, 0, pkg, DIB)[1] == [0x40] and pkg[2] == [1, 2, 3, 4]
    dut._log.info("PECI model: Ping E1h, GetTemp EFh / 4Bh (E5 Fig 2-4, 2-9), AW example D0h/50h/89h "
                  "(US 8,165,160) reproduced")


async def start_client(dut, tbit_ps=8_000_000, h0=0.25, h1=0.75):
    b = Bench(dut)
    await b.start()
    wire = Wire(b)
    org = ModelOriginator(wire, tbit_ps, h0, h1)
    data = {C_ADDR: 0x30, C_TEMP: 0x80, C_TEMP + 1: 0xFD, C_MSG: 0, C_ABT: 0, C_PKW: 0}
    data.update({C_DIB + i: v for i, v in enumerate(DIB)})
    pk = [[0x11, 0x22, 0x33, 0x44], [1, 2, 3, 4], [0, 0, 0, 0], [0xFF] * 4]
    for i in range(4):
        for j in range(4):
            data[PKG + 5 * i + 1 + j] = pk[i][j]
    words, _ = await load(b, text(), 2, data=data)
    await Timer(1200, unit="us")                    # the client's first 1 ms of quiet
    return b, wire, org, pk, words


def check_client_bits(wire, tbit_clk, since=0):
    """Client 1s: wire high 0.6 to 0.8 tBIT; the chip's drive starts within 0.2 tBIT of
    the rising edge. Returns (high fractions, start delays in clocks)."""
    fr, st = set(), set()
    wp = pulses([e for e in wire.ev if e[0] >= since])
    for s, e in pulses([x for x in wire.chip[PC] if x[0] >= since]):
        rise = max(a for a, _ in wp if a <= s)
        end = next(b for a, b in wp if a == rise)
        f = (end - rise) / tbit_clk
        assert 0.6 <= f <= 0.8, f"client 1 high {end - rise} clocks = {f:.3f} tBIT"
        assert s - rise <= 0.2 * tbit_clk, f"client drive {s - rise} clocks after the edge"
        fr.add(round(f, 3))
        st.add(s - rise)
    return sorted(fr), sorted(st)


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_peci_client(dut):
    """Hart 1 alone (address 30h), model originator at tBIT 8 us: Ping, GetTemp (E5 Figure
    2-9 values), GetDIB, RdPkgConfig, WrPkgConfig with the right AW FCS and its read back,
    a wrong AW FCS, an unknown command, a bad RL, a message for 31h, a temperature set by
    host bytes; the client's 1s timed against the limits."""
    b, wire, org, pk, words = await start_client(dut)
    h = Host(b)
    tb = 400
    res = []
    wf, rd, rf = await org.message(0x30, 0, 0, [])
    assert (wf, rd) == (0xE1, []), (hex(wf), rd)
    res.append("Ping E1")
    wf, rd, rf = await org.message(0x30, 1, 2, [0x01])
    assert (wf, rd, rf) == (0xEF, [0x80, 0xFD], 0x4B), (hex(wf), rd, rf)
    res.append("GetTemp EF 80 FD 4B")
    wf, rd, rf = await org.message(0x30, 1, 8, [0xF7])
    assert rd == DIB and rf == crc8(DIB)
    wf, rd, rf = await org.message(0x30, 5, 5, [0xA1, 0x02, 0x01, 0x00, 0x00])
    assert rd == [0x40, 1, 2, 3, 4] and rf == crc8(rd), rd
    w = [0xA5, 0x02, 0x02, 0x00, 0x00, 0xDE, 0xAD, 0xBE, 0xEF]
    w.append(aw_fcs(0x30, 10, 1, w))
    wf, rd, rf = await org.message(0x30, 10, 1, w)
    assert wf == crc8([0x30, 10, 1] + w) and rd == [0x40], (hex(wf), rd)
    wf, rd, rf = await org.message(0x30, 5, 5, [0xA1, 0x02, 0x02, 0x00, 0x00])
    assert rd == [0x40, 0xDE, 0xAD, 0xBE, 0xEF], rd
    res.append("WrPkgConfig then RdPkgConfig DEADBEEF")
    w2 = list(w[:9]) + [w[9] ^ 0x01]
    wf, rd, rf = await org.message(0x30, 10, 1, w2)
    assert wf == crc8([0x30, 10, 1] + w2) ^ 0xFF and rd == [], hex(wf)
    wf, rd, rf = await org.message(0x30, 1, 1, [0x77])
    assert wf == crc8([0x30, 1, 1, 0x77]) ^ 0xFF
    wf, rd, rf = await org.message(0x30, 1, 3, [0x01])
    assert wf == crc8([0x30, 1, 3, 0x01]) ^ 0xFF
    res.append("3 Abort FCS (AW FCS, command, RL)")
    wf, rd, rf = await org.message(0x31, 1, 2, [0x01])
    assert wf == 0, hex(wf)
    res.append("31h: all 0")
    h.out += [0x40, 0xF6]
    await h.wait_sent(200)
    await Timer(200, unit="us")
    wf, rd, rf = await org.message(0x30, 1, 2, [0x01])
    assert rd == [0x40, 0xF6], rd
    msg, abt, pkw = (await h.mem(C_MSG))[0], (await h.mem(C_ABT))[0], (await h.mem(C_PKW))[0]
    await h.stop()
    assert (msg, abt, pkw) == (7, 3, 1), (msg, abt, pkw)
    fr, st = check_client_bits(wire, tb)
    assert not wire.errors, wire.errors
    dut._log.info(f"PECI client tBIT 8 us: {'; '.join(res)}; host temperature F640h read back; counters "
                  f"(answered, aborted, writes) {(msg, abt, pkw)}; client 1s high {fr} tBIT, drive "
                  f"{st} clocks after the edge (limit {0.2 * tb:.0f}); words {len(words)}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_peci_client_rates(dut):
    """Hart 1 alone: GetTemp at tBIT 4 us and 20 us, at 8 us with the originator's high
    times at the limits (0 at 0.2 and 0.4, 1 at 0.6 and 0.8); then 3 us and 2 us to find
    where the client stops keeping up (reported, not required)."""
    b, wire, org, pk, _ = await start_client(dut)
    out = []
    for t, h0, h1 in ((4_000_000, 0.25, 0.75), (20_000_000, 0.25, 0.75), (8_000_000, 0.2, 0.6),
                      (8_000_000, 0.4, 0.8), (3_000_000, 0.25, 0.75), (2_000_000, 0.25, 0.75)):
        org.t, org.h0, org.h1 = t, h0, h1
        since = now_clk()
        wf, rd, rf = await org.message(0x30, 1, 2, [0x01])
        ok = (wf, rd, rf) == (0xEF, [0x80, 0xFD], 0x4B)
        fr, st = check_client_bits(wire, t // 20_000, since) if ok else ([], [])
        out.append((t / 1e6, h0, h1, ok, fr))
    assert all(o[3] for o in out[:4]), out
    dut._log.info(f"PECI client rates (tBIT us, h0, h1, right, client 1 high in tBIT): {out}")


async def start_originator(dut, q=0, addr=0x30, bad=False):
    b = Bench(dut)
    await b.start()
    wire = Wire(b)
    cl = ModelClient(wire, addr, bad_rfcs=bad)
    words, _ = await load(b, text(), 1, data={O_Q: q})
    return b, wire, cl, words


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_peci_originator(dut):
    """Hart 0 alone at its default tBIT (8 us), model client at 30h: Ping, GetTemp, GetDIB,
    RdPkgConfig, WrPkgConfig with the AW FCS added by the chip and read back, Ping to 31h
    (no client), an unknown command (Abort FCS); every chip pulse 1/4 or 3/4 tBIT less the
    one clock of the pad rule, exactly; the bit period exactly 4 quarters."""
    b, wire, cl, words = await start_originator(dut)
    h = Host(b)
    h.out += [0x30, 0, 0]
    h.out += [0x30, 1, 2, 0x01]
    h.out += [0x30, 1, 8, 0xF7]
    h.out += [0x30, 5, 5, 0xA1, 0x02, 0x01, 0x00, 0x00]
    h.out += [0x30, 0x80 | 10, 1, 0xA5, 0x02, 0x03, 0x00, 0x00, 0xCA, 0xFE, 0xF0, 0x0D]
    h.out += [0x30, 5, 5, 0xA1, 0x02, 0x03, 0x00, 0x00]
    h.out += [0x31, 0, 0]
    h.out += [0x30, 1, 2, 0x55]
    n = 1 + 3 + 9 + 6 + 2 + 6 + 1 + 3
    await h.wait_got(n, 30000)
    g = h.got
    want = [0, 0, 0x80, 0xFD, 0] + DIB + [0, 0x40, 1, 2, 3, 4, 0, 0x40, 0, 0x40, 0xCA, 0xFE, 0xF0, 0x0D,
                                          1, 2, 0, 0]
    assert g == want, f"answers {g}; model log {[(m[0][:3], m[1], m[2]) for m in cl.log]}"
    wfcs = (await h.mem(O_WFCS))[0]
    await h.stop()
    assert [m[1] is not None for m in cl.log] == [True] * 6 + [False, True]
    assert cl.log[4][0][3][9] == aw_fcs(0x30, 10, 1, cl.log[4][0][3][:9])
    q = check_chip_pulses(wire.chip[PO], 100)
    per = bit_periods(wire.chip[PO])
    assert per[0] == 400, per
    assert not wire.errors, wire.errors
    assert await late(b) == (0, 0)
    dut._log.info(f"PECI originator tBIT 8 us: answers {g}; the model saw the AW FCS right; chip pulses "
                  f"{q} clocks (tBIT 400), bit period {per[0]}; last Write FCS {wfcs:02x}; words {len(words)}")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_peci_originator_rfcs(dut):
    """Hart 0 alone at its shortest quarter bit, 24 ticks (tBIT 3.84 us, 260 kbit/s): a
    WrPkgConfig (the AW FCS path is the longest between two bits) and a GetTemp from a
    model client whose Read FCS is wrong: status 4 with the data; late flag 0."""
    b, wire, cl, _ = await start_originator(dut, q=24, bad=True)
    h = Host(b)
    h.out += [0x30, 0x80 | 10, 1, 0xA5, 0x02, 0x01, 0x00, 0x00, 9, 8, 7, 6]
    h.out += [0x30, 1, 2, 0x01]
    await h.wait_got(5, 5000)
    await h.stop()
    assert h.got == [4, 0x40, 4, 0x80, 0xFD], h.got
    assert cl.pkg[1] == [9, 8, 7, 6]
    check_chip_pulses(wire.chip[PO], 48)
    assert await late(b) == (0, 0)
    dut._log.info(f"PECI originator tBIT 3.84 us: WrPkgConfig taken, wrong Read FCS reported as status 4 "
                  f"{h.got}, late flag 0")


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_peci_loopback(dut):
    """Both harts on one wire (PO and PC tied by the bench): Ping, GetTemp, GetDIB,
    WrPkgConfig with AW FCS, RdPkgConfig of it, an unknown command."""
    b = Bench(dut)
    await b.start()
    wire = Wire(b)
    data = {O_Q: 0, C_ADDR: 0x30, C_TEMP: 0x40, C_TEMP + 1: 0xF5, C_MSG: 0, C_ABT: 0, C_PKW: 0}
    data.update({C_DIB + i: v for i, v in enumerate(DIB)})
    words, _ = await load(b, text(), 3, data=data)
    h = Host(b)
    await Timer(1200, unit="us")
    h.out += [0x30, 0, 0, 0x30, 1, 2, 0x01, 0x30, 1, 8, 0xF7]
    h.out += [0x30, 0x80 | 10, 1, 0xA5, 0x02, 0x00, 0x00, 0x00, 0x78, 0x56, 0x34, 0x12]
    h.out += [0x30, 5, 5, 0xA1, 0x02, 0x00, 0x00, 0x00, 0x30, 1, 1, 0x99]
    await h.wait_got(1 + 3 + 9 + 2 + 6 + 2, 30000)
    g = h.got
    await h.stop()
    assert g == [0, 0, 0x40, 0xF5, 0] + DIB + [0, 0x40, 0, 0x40, 0x78, 0x56, 0x34, 0x12, 2, 0], g
    assert (await mem(b, C_MSG))[0] == 5 and (await mem(b, C_ABT))[0] == 1
    assert not wire.errors, wire.errors
    assert await late(b) == (0, 0)
    dut._log.info(f"PECI loopback tBIT 8 us: {g}; words {len(words)}")
