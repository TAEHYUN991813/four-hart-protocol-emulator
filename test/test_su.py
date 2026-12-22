# shift 장치(pe_pblock)를 단독 wrapper 에서 규격으로 쓴 독립 모델(SPI, QSPI, WS2812B, CAN, USB, device SPI)과 clock 단위 측정으로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Shift unit (src/pe_pblock.v, docs/pblock.md) on its own, through test/tb_su.v.

Run from a private folder (see docs/pblock.md, Tests):
    make -f Makefile.su -B [COCOTB_TEST_FILTER=<test>] [SU_SRC=<folder with pe_pblock.v>]

The test plays the owner hart: one register access per tick (two clocks), a blocked
access is repeated in the next tick, exactly like pbwrite/pbread would. Every pin is recorded
once per clock (the value after each rising edge), so widths and phases are counted in
clocks. The models on the other side are written from the protocol definitions, not from
the RTL:
- SPI (Motorola SPI Block Guide, modes 0 to 3): CPOL is the idle level of SCK; CPHA 0
  samples on the leading edge and changes data on the trailing edge (first bit valid
  before the first edge), CPHA 1 changes on the leading edge and samples on the trailing.
- Quad SPI flash (Winbond W25Q datasheet, 6Bh Fast Read Quad Output, 32h Quad Page
  Program): instruction and 24-bit address on IO0, MSB first, 8 dummy clocks, then IO3..IO0
  carry bits 7..4 then 3..0 of each byte, output after the falling edge.
- WS2812B-V5 (Worldsemi): T0H 220-380 ns, T1H 580-1000 ns, T0L and T1L 580-1000 ns.
- CAN (ISO 11898-1, 10.5): after five equal bits the transmitter inserts the complement,
  which counts in the next run; a receiver removes it, six equal bits are a stuff error.
- USB 2.0 (7.1.8, 7.1.9): NRZI, a 0 is a transition; after six 1s a 0 is inserted before
  NRZI, and the receiver removes it.
Measured values are printed as 'SU ...' lines.
"""
import os
import random
import re

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import Edge, First, ReadOnly, RisingEdge, Timer
from cocotb.utils import get_sim_time

CLK_NS = 20

# Register map (docs/pblock.md)
CTRL, PINS, PIN2, CLKC, DIVI, DIVK, DIVM, DIVH = range(8)
W00, W01, W10, W11, LVL, LEN, STUF, SMP = range(8, 16)
TXD, TXO, RXW, RXD, STAT, FLAG, SYNC, CMD = range(16, 24)
# Size of the adopted variant (docs/pblock.md, Area and timing): two entries per FIFO, sample
# delays SMP 0 to 3.
DEPTH = 2             # TX FIFO entries
SMP_MAX = 3
# RX FIFO entries: `define PE_SU_RXD of src/pe_pblock.v, the one place the depth is set (B6; two before)
RX_DEPTH = int(re.search(r"`define PE_SU_RXD (\d+)", open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "pe_pblock.v"), encoding="utf8").read()).group(1))
# Every test ends within 2.1 ms of simulated time; a weakened RTL that makes a test wait
# forever (a control) fails at this limit instead.
TIMEOUT_MS = 20
M_CLK, M_TBL, M_EXT = 0, 1, 2
L1, L2, L4 = 0, 1, 2
C0, C1, CT, CK = 0, 1, 2, 3  # table level codes: low, high, toggle, keep


def ctrl(en=1, mode=M_CLK, lanes=L1, lsb=0, od=0, frame=0):
    return (en << 7) | (mode << 5) | (lanes << 3) | (lsb << 2) | (od << 1) | frame


def clkc(cpol=0, cpha=0, early=0, didle=1, rb=0, rbstop=0):
    return (cpol << 7) | (cpha << 6) | (early << 5) | (didle << 4) | (rb << 3) | (rbstop << 2)


def pin2(ckp=0, ckoe=1, selp=0, sel_en=0):
    return (sel_en << 7) | (selp << 4) | (ckoe << 3) | ckp


def pins(txp, rxp):
    return (txp << 4) | rxp


def lens(wlen=8, rxlen=8):
    return ((rxlen & 7) << 4) | (wlen & 7)


def stuf(tx=0, rx=0, rule=0, n=0):
    return (tx << 7) | (rx << 6) | (rule << 4) | n


class Su:
    def __init__(self, dut):
        self.dut = dut
        self.oe = 0
        self.out = 0
        self.trace = []  # (clock index, bus, pin_oe, pin_out), one per rising edge
        self.recording = False
        self.pad_errors = []   # pad rule: (clock, pin, before, after)
        self.pad_moves = {"one": 0, "two": 0, "staged_up": 0, "staged_down": 0}

    async def start(self):
        d = self.dut
        cocotb.start_soon(Clock(d.clk, CLK_NS, unit="ns").start())
        d.rst_n.value = 0
        d.clear.value = 0
        d.wr.value = 0
        d.rd.value = 0
        d.sel.value = 0
        d.wdata.value = 0
        d.ext_oe.value = 0
        d.ext_out.value = 0
        for _ in range(4):
            await RisingEdge(d.clk)
        d.rst_n.value = 1
        cocotb.start_soon(self._sample())
        for _ in range(2):
            await RisingEdge(d.clk)

    @staticmethod
    def clock_now():
        return round(get_sim_time("ns") / CLK_NS)

    async def _sample(self):
        d = self.dut
        prev = None
        while True:
            await RisingEdge(d.clk)
            await ReadOnly()
            oe, out = int(d.pin_oe.value), int(d.pin_out.value)
            if prev is not None:
                self._pad_check(prev, (oe, out))
            prev = (oe, out)
            if self.recording:
                self.trace.append((self.clock_now(), int(d.bus.value), oe, out))

    def _pad_check(self, a, b):
        """docs/dual_role.md, Pad timing: per pin (enable, output) never changes both bits at
        one edge, except (0, 1) -> (1, 0)."""
        for p in range(8):
            x = (bit_of(a[0], p), bit_of(a[1], p))
            y = (bit_of(b[0], p), bit_of(b[1], p))
            if x == y:
                continue
            if x[0] != y[0] and x[1] != y[1]:
                if (x, y) == ((0, 1), (1, 0)):
                    self.pad_moves["two"] += 1
                else:
                    self.pad_errors.append((self.clock_now(), p, x, y))
            else:
                self.pad_moves["one"] += 1
                if (x, y) == ((0, 0), (0, 1)):
                    self.pad_moves["staged_up"] += 1
                if (x, y) == ((1, 1), (0, 1)):
                    self.pad_moves["staged_down"] += 1

    def pad_ok(self):
        if self.pad_errors:
            self.dut._log.error(f"SU pad rule broken: {self.pad_errors[:5]}")
        return not self.pad_errors

    def record(self, on=True):
        if on:
            self.trace = []
        self.recording = on

    def drive(self, pin, level):
        """Drive a line from the bench side. None releases it."""
        m = 1 << pin
        if level is None:
            self.oe &= ~m
        else:
            self.oe |= m
            self.out = (self.out & ~m) | (m if level else 0)
        self.dut.ext_oe.value = self.oe
        self.dut.ext_out.value = self.out

    def line(self, pin):
        return getattr(self.dut, f"p{pin}")

    async def tick(self):
        """Wait for the start of the next hart slot (even clock)."""
        await RisingEdge(self.dut.clk)
        if self.clock_now() % 2:
            await RisingEdge(self.dut.clk)

    async def access(self, write, reg, data=0, nb=False):
        """One pbwrite/pbread of the owner hart: repeated in the next tick while it stalls.
        Returns the read value (or 0 for a write); None for a refused .nb access."""
        d = self.dut
        await self.tick()
        while True:
            d.wr.value = 1 if write else 0
            d.rd.value = 0 if write else 1
            d.sel.value = reg
            d.wdata.value = data & 0xFF
            await ReadOnly()
            st = int(d.stall.value)
            rv = int(d.rdata.value)
            await RisingEdge(d.clk)
            d.wr.value = 0
            d.rd.value = 0
            if not st:
                return rv
            if nb:
                return None
            await RisingEdge(d.clk)

    async def w(self, reg, data, nb=False):
        return await self.access(True, reg, data, nb)

    async def r(self, reg, nb=False):
        return await self.access(False, reg, 0, nb)

    async def cfg(self, regs):
        for reg, val in regs:
            await self.w(reg, val)

    async def clear(self):
        d = self.dut
        await RisingEdge(d.clk)
        d.clear.value = 1
        await RisingEdge(d.clk)
        d.clear.value = 0

    async def idle(self):
        """Clocks until SYNC no longer stalls (TX empty, engine idle, RX drained)."""
        await self.r(SYNC)

    async def wait_clocks(self, n):
        for _ in range(n):
            await RisingEdge(self.dut.clk)


def bits_msb(byte, n=8):
    return [(byte >> (n - 1 - i)) & 1 for i in range(n)]


def bits_to_bytes_msb(bits):
    out = []
    for i in range(0, len(bits) - len(bits) % 8, 8):
        v = 0
        for b in bits[i:i + 8]:
            v = (v << 1) | b
        out.append(v)
    return out


def bit_of(word, pin):
    return (word >> pin) & 1


def runs(trace, pin):
    """(level, clocks) of each constant stretch of pin in the per-clock trace."""
    out = []
    for _, bus, _, _ in trace:
        v = bit_of(bus, pin)
        if out and out[-1][0] == v:
            out[-1][1] += 1
        else:
            out.append([v, 1])
    return out


# ------------------------------------------------------------------ SPI master, modes 0..3
class SpiSlave:
    """SPI slave from the mode definitions: watches SCK, samples MOSI on the sample edge,
    drives MISO tv_ns after the launch edge (and the first bit at once for CPHA 0)."""

    def __init__(self, su, mode, sck, mosi, miso, data, tv_ns=4):
        self.su, self.sck, self.mosi, self.miso = su, sck, mosi, miso
        self.cpol, self.cpha = mode >> 1, mode & 1
        self.out = [b for x in data for b in bits_msb(x)]
        self.got = []
        self.tv = tv_ns
        self.task = None

    async def _put(self, idx):
        await Timer(self.tv, unit="ns")
        self.su.drive(self.miso, self.out[idx] if idx < len(self.out) else 1)

    async def _run(self):
        idx = 0
        if self.cpha == 0:
            self.su.drive(self.miso, self.out[0])
            idx = 1
        line = self.su.line(self.sck)
        while True:
            await Edge(line)
            lvl = int(line.value)
            leading = lvl != self.cpol
            if leading == (self.cpha == 0):
                self.got.append(int(self.su.line(self.mosi).value))
            else:
                cocotb.start_soon(self._put(idx))
                idx += 1

    def start(self):
        self.task = cocotb.start_soon(self._run())

    def stop(self):
        self.task.cancel()
        self.su.drive(self.miso, None)


def check_spi_trace(trace, sck, mosi, cpol, cpha, half_lens):
    """SCK idles at CPOL, every half period is in half_lens, MOSI changes only where a
    bit starts: at the trailing edges (CPHA 0) or with the leading edges (CPHA 1)."""
    errs = []
    lv = [bit_of(b, sck) for _, b, _, _ in trace]
    md = [bit_of(b, mosi) for _, b, _, _ in trace]
    if lv[0] != cpol or lv[-1] != cpol:
        errs.append(f"SCK idle {lv[0]}/{lv[-1]} != CPOL {cpol}")
    edges = [i for i in range(1, len(lv)) if lv[i] != lv[i - 1]]
    for a, b in zip(edges, edges[1:]):
        if b - a not in half_lens and lv[a] != cpol:   # a high (active) half period
            errs.append(f"active half period {b - a} clocks at {a}")
            break
    eset = set(edges)
    for i in range(1, len(md)):
        if md[i] == md[i - 1]:
            continue
        if i in eset:
            leading = lv[i] != cpol
            if leading != (cpha == 1):   # launch edge: trailing for CPHA 0, leading for CPHA 1
                errs.append(f"MOSI changed with a {'leading' if leading else 'trailing'} edge at {i}")
                break
        elif lv[i] != cpol:
            errs.append(f"MOSI changed in the middle of an active half period at {i}")
            break
    return errs, len(edges)


async def spi_xfer(su, mode, divi, k, m, smp, data_out, data_in, tv_ns=4, nb_push=False):
    """Mode `mode` master: SCK P2, MOSI P0, MISO P1, CS (driven by the bench as the hart
    would with low/high) P3. Returns (mosi bytes at the slave, miso bytes from RXD, trace)."""
    SCK, MOSI, MISO, CS = 2, 0, 1, 3
    cpol, cpha = mode >> 1, mode & 1
    await su.clear()
    await su.cfg([(PINS, pins(MOSI, MISO)), (PIN2, pin2(ckp=SCK)), (CLKC, clkc(cpol, cpha, didle=1)),
                  (DIVI, divi), (DIVK, k & 0xFF), (DIVM, m & 0xFF), (DIVH, ((m >> 8) << 4) | (k >> 8)),
                  (LEN, lens(8, 8)), (SMP, smp), (CTRL, ctrl())])
    await su.wait_clocks(4)
    slave = SpiSlave(su, mode, SCK, MOSI, MISO, data_in, tv_ns)
    su.drive(CS, 0)
    slave.start()
    su.record(True)
    got = []
    pending = 0
    for x in data_out:
        await su.w(TXD, x)
        pending += 1
        if pending > 2:          # firmware loop: push one, pop one, two bytes in flight
            got.append(await su.r(RXD))
            pending -= 1
    while pending:
        got.append(await su.r(RXD))
        pending -= 1
    await su.idle()
    await su.wait_clocks(3)
    su.record(False)
    slave.stop()
    su.drive(CS, None)
    flags = await su.r(FLAG)
    if flags:
        su.dut._log.error(f"SU SPI flags {flags:#04x} after the transfer")
        got = []
    return bits_to_bytes_msb(slave.got), got, su.trace


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_spi_modes(dut):
    """Modes 0-3 at SCK clk/2, clk/4, clk/6, clk/10 and a fractional clk/4.67: MOSI bytes at
    the slave and MISO bytes in RXD, SCK idle level, half periods, the edge MOSI moves on,
    and the window of sample delays (SMP) that reads MISO right."""
    su = Su(dut)
    await su.start()
    rnd = random.Random(1)
    errors = 0
    for divi, k, m in ((1, 0, 0), (2, 0, 0), (3, 0, 0), (5, 0, 0), (2, 1, 3)):
        halves = {divi, divi + 1} if k else {divi}
        for mode in range(4):
            ok_smp = []
            for smp in range(SMP_MAX + 1):
                out = [rnd.randrange(256) for _ in range(6)]
                inn = [rnd.randrange(256) for _ in range(6)]
                mosi, miso, trace = await spi_xfer(su, mode, divi, k, m, smp, out, inn)
                errs, nedges = check_spi_trace(trace, 2, 0, mode >> 1, mode & 1, halves)
                if mosi != out or errs or nedges != 16 * len(out):
                    errors += 1
                    dut._log.error(f"SU SPI mode {mode} DIVI {divi}+{k}/{m} smp {smp}: MOSI {mosi} "
                                   f"!= {out} or {errs} edges {nedges}")
                if miso == inn:
                    ok_smp.append(smp)
            dut._log.info(f"SU SPI mode {mode} DIVI {divi}+{k}/{m}: MOSI ok, SCK half {sorted(halves)} clocks, "
                          f"MISO right for SMP {ok_smp}")
            if not ok_smp:
                errors += 1
                dut._log.error(f"SU SPI mode {mode} DIVI {divi}: no sample delay reads MISO")
    assert errors == 0
    assert su.pad_ok()


# ------------------------------------------------------------------ Quad SPI flash, master
class QspiFlash:
    """W25Q in mode 0: instruction and address on IO0 (sampled on rising edges, MSB first);
    6Bh: 8 dummy clocks, then IO3..IO0 = bits 7..4, 3..0 of each byte, driven tv_ns after
    each falling edge from the falling edge of the last dummy clock; 32h: data on IO3..IO0
    sampled on rising edges. The IO lines are released outside the output phase."""

    def __init__(self, su, sck, cs, io, mem, tv_ns=6):
        self.su, self.sck, self.cs, self.io, self.mem, self.tv = su, sck, cs, io, mem, tv_ns
        self.log = []
        self.task = cocotb.start_soon(self._run())

    def _release(self):
        for p in self.io:
            self.su.drive(p, None)

    async def _edge(self):
        sck, cs = self.su.line(self.sck), self.su.line(self.cs)
        if int(cs.value) == 1:
            raise EOFError
        await First(Edge(sck), Edge(cs))
        if int(cs.value) == 1:
            raise EOFError
        return int(sck.value)

    async def _rise(self):
        while await self._edge() != 1:
            pass

    async def _fall(self):
        while await self._edge() != 0:
            pass

    async def _in1(self, n):
        v = 0
        for _ in range(n):
            await self._rise()
            v = (v << 1) | int(self.su.line(self.io[0]).value)
        return v

    async def _nib_out(self, nib):
        await Timer(self.tv, unit="ns")
        for j, p in enumerate(self.io):
            self.su.drive(p, (nib >> j) & 1)

    async def _run(self):
        cs = self.su.line(self.cs)
        while True:
            if int(cs.value) == 1:
                await Edge(cs)
                continue
            try:
                cmd = await self._in1(8)
                addr = await self._in1(24)
                self.log.append((cmd, addr))
                if cmd == 0x6B:
                    for _ in range(8):
                        await self._rise()
                    a = addr
                    while True:
                        for nib in (self.mem[a % len(self.mem)] >> 4, self.mem[a % len(self.mem)] & 15):
                            await self._fall()
                            cocotb.start_soon(self._nib_out(nib))
                        a += 1
                elif cmd == 0x32:
                    a = addr
                    while True:
                        v = 0
                        for _ in range(2):
                            await self._rise()
                            nib = sum(int(self.su.line(p).value) << j for j, p in enumerate(self.io))
                            v = (v << 4) | nib
                        self.mem[a % len(self.mem)] = v
                        a += 1
                else:
                    while True:
                        await self._edge()
            except EOFError:
                self._release()


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_qspi_flash(dut):
    """Quad SPI master against a W25Q model at SCK 12.5 MHz: 32h page program then 6Bh read
    back. Instruction and address go out on one lane (TXO), the 6Bh dummy as a TXO byte, the
    data as four-lane TXO (write) or RXW (read) entries after a CTRL lane change, with no wait
    between them. The read loop pops one byte every four ticks (pbread, st, addi, djnz), the
    write loop pushes one every four ticks (ld, addi, pbwrite, djnz)."""
    su = Su(dut)
    await su.start()
    IO, SCK, CS = [0, 1, 2, 3], 4, 5
    mem = bytearray(256)
    flash = QspiFlash(su, SCK, CS, IO, mem)
    rnd = random.Random(7)
    data = [rnd.randrange(256) for _ in range(32)]
    base = 0x40
    await su.cfg([(PINS, pins(0, 0)), (PIN2, pin2(ckp=SCK)), (CLKC, clkc(0, 0, didle=1)), (DIVI, 2),
                  (LEN, lens(8, 8)), (SMP, 1), (CTRL, ctrl(lanes=L1))])
    su.drive(CS, 0)
    su.record(True)
    for b in (0x32, 0, 0, base):
        await su.w(TXO, b)
    await su.w(CTRL, ctrl(lanes=L4))
    for b in data:
        await su.w(TXO, b)
        await su.wait_clocks(6)              # ld, addi, djnz: three more ticks
    await su.idle()
    su.record(False)
    wtrace = su.trace
    su.drive(CS, None)
    await su.wait_clocks(4)
    wr_ok = bytes(mem[base:base + len(data)]) == bytes(data)
    # read back
    await su.w(CTRL, ctrl(lanes=L1))
    su.drive(CS, 0)
    su.record(True)
    for b in (0x6B, 0, 0, base, 0xFF):
        await su.w(TXO, b)
    await su.w(CTRL, ctrl(lanes=L4))
    await su.w(RXW, len(data) - 1)
    got = []
    for _ in data:
        got.append(await su.r(RXD))
        await su.wait_clocks(6)              # st, addi, djnz
    await su.idle()
    su.record(False)
    su.drive(CS, None)
    flags = await su.r(FLAG)
    flash.task.cancel()
    # SCK periods during the data phase of the read
    lv = [bit_of(b, SCK) for _, b, _, _ in su.trace]
    rises = [i for i in range(1, len(lv)) if lv[i] and not lv[i - 1]]
    per = sorted({b - a for a, b in zip(rises, rises[1:])})
    wl = [bit_of(b, SCK) for _, b, _, _ in wtrace]
    wrises = [i for i in range(1, len(wl)) if wl[i] and not wl[i - 1]]
    wper = sorted({b - a for a, b in zip(wrises, wrises[1:])})
    dut._log.info(f"SU QSPI 32h write {len(data)} B {'ok' if wr_ok else 'WRONG'}, SCK periods {wper} clocks; "
                  f"6Bh read {'ok' if got == data else 'WRONG'}, SCK periods {per} clocks, "
                  f"{len(rises)} clocks for {len(data)} B, flags {flags:#04x}, flash saw {flash.log}")
    assert wr_ok and got == data and flags == 0
    assert per == [4] and wper == [4]
    assert su.pad_ok()


# ------------------------------------------------------------------ lanes, bit order, lengths
def expect_groups(entries, lsbf):
    """The lane values of each clock, from the definition in docs/pblock.md: MSB first sends
    bits n-1 down to 0, lane L-1 the higher bit of a group; LSB first sends bit 0 up, lane j
    = bit j of the group."""
    out = []
    for lanes, n, v in entries:
        L = (1, 2, 4)[lanes]
        for g in range((n + L - 1) // L):
            grp = 0
            for j in range(L):
                bit = g * L + j if lsbf else n - 1 - g * L - (L - 1 - j)
                grp |= ((v >> bit) & 1 if 0 <= bit < n else 0) << j
            out.append((L, grp))
    return out


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_lanes_order_lengths(dut):
    """Entries of random lane count (1, 2, 4), length (1 to 8) and value, MSB and LSB first,
    decoded at each SCK rising edge from the pins and compared with the definition; the RX
    side reads the same lanes back (one entry kind per run) and must return the words."""
    su = Su(dut)
    await su.start()
    SCK = 4
    rnd = random.Random(3)
    errors = 0
    for lsbf in (0, 1):
        entries = []
        for _ in range(40):
            lanes = rnd.randrange(3)
            L = (1, 2, 4)[lanes]
            n = rnd.choice([x for x in range(1, 9) if x % L == 0])
            entries.append((lanes, n, rnd.randrange(1 << n)))
        await su.clear()
        await su.cfg([(PINS, pins(0, 0)), (PIN2, pin2(ckp=SCK)), (CLKC, clkc(didle=0)), (DIVI, 2),
                      (SMP, 1), (CTRL, ctrl(lsb=lsbf))])
        su.record(True)
        cur = (None, None)
        for lanes, n, v in entries:
            if cur != (lanes, n):
                await su.w(CTRL, ctrl(lanes=lanes, lsb=lsbf))
                await su.w(LEN, lens(n, 8))
                cur = (lanes, n)
            await su.w(TXO, v)
        await su.idle()
        su.record(False)
        tr = su.trace
        got = []
        for i in range(1, len(tr)):
            if bit_of(tr[i][1], SCK) and not bit_of(tr[i - 1][1], SCK):
                oe = tr[i][2]
                L = 4 if oe & 8 else 2 if oe & 2 else 1
                got.append((L, tr[i][1] & ((1 << L) - 1)))
        exp = expect_groups(entries, lsbf)
        if got != exp:
            errors += 1
            bad = next(i for i, (a, b) in enumerate(zip(got, exp)) if a != b) if len(got) == len(exp) else -1
            dut._log.error(f"SU lanes lsb={lsbf}: {len(got)} groups vs {len(exp)}, first difference {bad}")
        dut._log.info(f"SU lanes lsb={lsbf}: {len(entries)} entries, {len(exp)} clocks of 1/2/4 lanes "
                      f"{'match' if got == exp else 'DIFFER'}")
        # read back: one lane count and length per run
        for lanes, n in ((L1, 8), (L2, 8), (L4, 8), (L1, 5), (L2, 6), (L1, 1)):
            words = [rnd.randrange(1 << n) for _ in range(6)]
            await su.w(CTRL, ctrl(lanes=lanes, lsb=lsbf))
            await su.w(LEN, lens(n, n))
            rx = []
            for i, x in enumerate(words):
                await su.w(TXD, x)
                if i >= 2:
                    rx.append(await su.r(RXD))
            while len(rx) < len(words):
                rx.append(await su.r(RXD))
            if rx != words:
                errors += 1
                dut._log.error(f"SU read-back lanes {lanes} n {n} lsb {lsbf}: {rx} != {words}")
        dut._log.info(f"SU read-back lsb={lsbf}: 1/2/4 lanes x 8 bits, 1 lane x 5 and x 1, 2 lanes x 6 checked")
    assert errors == 0
    assert su.pad_ok()


# ------------------------------------------------------------------ fractional divider
async def phases(su, divi, k, m, nphase, sck=0):
    """Run the clocked mode on SCK for nphase half periods; return the half period lengths
    in clocks (the first and the last are dropped: they touch the idle level)."""
    await su.clear()
    await su.cfg([(PINS, pins(1, 1)), (PIN2, pin2(ckp=sck)), (CLKC, clkc()), (DIVI, divi & 0xFF),
                  (DIVK, k & 0xFF), (DIVM, m & 0xFF), (DIVH, ((m >> 8) << 4) | (k >> 8)), (CTRL, ctrl())])
    await su.wait_clocks(4)        # the clock pin leaves its released level first
    su.record(True)
    nbytes = (nphase // 2 + 7) // 8 + 1
    for _ in range(nbytes):
        await su.w(TXO, 0x55)
    await su.idle()
    su.record(False)
    r = runs(su.trace, sck)
    return [c for _, c in r[1:-1]]


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_fraction(dut):
    """Unit = N + k/M clocks: every half period is N or N+1, and the lengths follow the
    definition exactly (unit u+1 is one clock longer when floor(u k / M) steps), so any M
    consecutive units take M N + k clocks. Cases: 2+1/3, 1+1/2, 5+7/9, I2S 48 kHz BCLK
    (8+53/384) and 44.1 kHz BCLK (8+1513/1764), E1 2.048 Mbit/s (24+53/128 per bit as
    12+53/256 per half). Every window of 2, 3, 5 units has floor(w k / M) or one more
    carries."""
    su = Su(dut)
    await su.start()
    errors = 0
    for divi, k, m, name in ((2, 1, 3, ""), (1, 1, 2, ""), (5, 7, 9, ""), (8, 53, 384, "I2S 48 kHz x64"),
                             (8, 1513, 1764, "I2S 44.1 kHz x64"), (12, 53, 256, "E1 2.048 Mbit/s")):
        nph = max(2 * m + 4, 40)
        got = await phases(su, divi, k, m, nph)
        # unit u lasts N + floor(u k / M) - floor((u - 1) k / M); got[0] is unit 2 (unit 1
        # starts from the idle level and was dropped)
        exp = [divi + (((u * k) // m) - (((u - 1) * k) // m)) for u in range(2, len(got) + 2)]
        ok = got == exp[:len(got)]
        lens_ = sorted(set(got))
        window = sum(got[:m]) if len(got) >= m else None
        # every window of w units has floor(w k / M) or that plus one carries
        for w in (2, 3, 5):
            for a in range(len(got) - w):
                c = sum(got[a:a + w]) - w * divi
                if c not in ((w * k) // m, -(-(w * k) // m)):
                    ok = False
        f = 50e6 / (2 * (divi + k / m))
        dut._log.info(f"SU fraction {divi}+{k}/{m} {name}: half periods {lens_} clocks, {len(got)} checked "
                      f"{'= definition' if ok else 'DIFFER'}, {m} units = {window} clocks "
                      f"(M N + k = {m * divi + k}), clock {f / 1e6:.6f} MHz")
        if not ok or window != m * divi + k:
            errors += 1
    assert errors == 0
    assert su.pad_ok()


# ------------------------------------------------------------------ waveform table
T0H, T1H, TL = (220, 380), (580, 1000), (580, 1000)


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_ws2812(dut):
    """Table mode at one clock per unit: 0 = 15 high + 45 low, 1 = 35 high + 30 low clocks.
    The decoder classifies each pulse with the WS2812B-V5 windows (ns) and checks the
    widths in clocks; three LEDs (72 bits, G R B, high bit first), no gap between bytes."""
    su = Su(dut)
    await su.start()
    DIN = 0
    await su.cfg([(PINS, pins(DIN, DIN)), (CLKC, clkc(didle=0)), (DIVI, 1), (W00, 15), (W01, 45),
                  (W10, 35), (W11, 30), (LVL, (C0 << 6) | (C1 << 4) | (C0 << 2) | C1), (LEN, lens(8, 8)),
                  (CTRL, ctrl(mode=M_TBL, frame=1))])
    await su.wait_clocks(4)
    rnd = random.Random(5)
    grb = [rnd.randrange(256) for _ in range(9)]
    su.record(True)
    for x in grb:
        await su.w(TXO, x)
    await su.w(CTRL, ctrl(mode=M_TBL, frame=0))    # the last byte is in: the end is not an underrun
    await su.idle()
    await su.wait_clocks(20)
    su.record(False)
    r = runs(su.trace, DIN)
    pulses = []
    for (lv, n), nxt in zip(r, r[1:] + [[0, 10 ** 6]]):
        if lv == 1:
            pulses.append((n, nxt[1]))
    bits, errs = [], []
    for i, (h, low) in enumerate(pulses):
        hn, ln = h * CLK_NS, low * CLK_NS
        b = 0 if T0H[0] <= hn <= T0H[1] else 1 if T1H[0] <= hn <= T1H[1] else None
        if b is None or (i < len(pulses) - 1 and not TL[0] <= ln <= TL[1]):
            errs.append((i, hn, ln))
        if (h, low) != ((15, 45), (35, 30))[b or 0] and i < len(pulses) - 1:
            errs.append(("width", i, h, low))
        bits.append(b)
    exp = [b for x in grb for b in bits_msb(x)]
    flags = await su.r(FLAG)
    dut._log.info(f"SU WS2812 {len(bits)} bits {'= sent' if bits == exp else 'DIFFER'}, widths in clocks "
                  f"{sorted(set(pulses[:-1]))}, last high {pulses[-1][0]} then reset low, errors {errs[:3]}, "
                  f"flags {flags:#04x}")
    assert bits == exp and not errs and flags == 0
    assert su.pad_ok()


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_dshot600(dut):
    """DShot600 frames (bit 1.667 us, 1 = 1.25 us high, 0 = 0.625 us high) from a table with
    a fractional unit of 10 + 5/12 clocks (eight units a bit): 0 = 3 + 5, 1 = 6 + 2 units.
    The decoder rebuilds the 16-bit frame (11-bit value, telemetry bit, 4-bit XOR CRC) from
    the high widths and checks the average bit length."""
    su = Su(dut)
    await su.start()
    OUT = 2
    await su.cfg([(PINS, pins(OUT, OUT)), (CLKC, clkc(didle=0)), (DIVI, 10), (DIVK, 5), (DIVM, 12),
                  (W00, 3), (W01, 5), (W10, 6), (W11, 2), (LVL, (C0 << 6) | (C1 << 4) | (C0 << 2) | C1),
                  (LEN, lens(8, 8)), (CTRL, ctrl(mode=M_TBL))])
    await su.wait_clocks(4)
    errors = 0
    for value, telem in ((1046, 0), (48, 1), (2047, 0)):
        v = (value << 1) | telem
        crc = (v ^ (v >> 4) ^ (v >> 8)) & 15
        frame = (v << 4) | crc
        su.record(True)
        await su.w(TXO, frame >> 8)
        await su.w(TXO, frame & 0xFF)
        await su.idle()
        await su.wait_clocks(10)
        su.record(False)
        r = runs(su.trace, OUT)
        highs = [n for lv, n in r if lv == 1]
        starts = []
        t = 0
        for lv, n in r:
            if lv == 1:
                starts.append(t)
            t += n
        bits = [1 if h * CLK_NS > 937 else 0 for h in highs]
        got = 0
        for b in bits:
            got = (got << 1) | b
        dv, dc = got >> 4, got & 15
        crc_ok = ((dv ^ (dv >> 4) ^ (dv >> 8)) & 15) == dc
        bitlen = (starts[-1] - starts[0]) / (len(starts) - 1) * CLK_NS
        dut._log.info(f"SU DShot600 value {value} telem {telem}: decoded {dv >> 1} {dv & 1} crc "
                      f"{'ok' if crc_ok else 'BAD'}, high widths {sorted(set(highs))} clocks, "
                      f"mean bit {bitlen:.1f} ns (1666.7)")
        if got != frame or not crc_ok or abs(bitlen - 1666.7) > 2 or not set(highs) <= {31, 32, 62, 63}:
            errors += 1
    assert errors == 0
    assert su.pad_ok()


# ------------------------------------------------------------------ bit stuffing: CAN
def can_crc15(bits):
    crc = 0
    for b in bits:
        nxt = b ^ ((crc >> 14) & 1)
        crc = (crc << 1) & 0x7FFF
        if nxt:
            crc ^= 0x4599
    return crc


def can_frame(ident, data):
    """Base frame bits from SOF to the end of the CRC (the stuffed part), ISO 11898-1."""
    bits = [0] + bits_msb(ident, 11) + [0, 0, 0] + bits_msb(len(data), 4)
    for x in data:
        bits += bits_msb(x)
    return bits + bits_msb(can_crc15(bits), 15)


def can_stuff(bits):
    out, run, last = [], 0, None
    for b in bits:
        out.append(b)
        run = run + 1 if b == last else 1
        last = b
        if run == 5:
            out.append(1 - b)
            last, run = 1 - b, 1
    return out


def can_destuff(bits, nbits):
    """Receiver: after five equal bits the next one is a stuff bit and is removed; a sixth
    equal bit is a stuff error. Returns (data bits, errors, stream bits used)."""
    out, run, last, errs, i = [], 0, None, 0, 0
    while len(out) < nbits and i < len(bits):
        b = bits[i]
        i += 1
        if run == 5:
            if b == last:
                errs += 1
            run, last = 1, b
            continue
        out.append(b)
        run = run + 1 if b == last else 1
        last = b
    return out, errs, i


def chunks(bits):
    """Firmware view: the frame as entries of up to 8 bits, MSB first."""
    out = []
    for i in range(0, len(bits), 8):
        part = bits[i:i + 8]
        v = 0
        for b in part:
            v = (v << 1) | b
        out.append((len(part), v))
    return out


def rx_bits(words, total):
    """RX words of 8 bits (the last one partial, right aligned) back to a bit list."""
    out = []
    for i, w in enumerate(words):
        n = min(8, total - 8 * i)
        out += bits_msb(w, n)
    return out


CAN_BIT = 25


async def can_setup(su, line):
    await su.clear()
    await su.cfg([(PINS, pins(line, line)), (CLKC, clkc(didle=1, rb=1, rbstop=1)), (DIVI, 1),
                  (W00, 19), (W01, 6), (W10, 19), (W11, 6), (LVL, (CK << 6) | (C1 << 4) | (CK << 2) | C0),
                  (STUF, stuf(1, 1, 0, 5)), (SMP, 0), (LEN, lens(8, 8)), (CTRL, ctrl(mode=M_TBL, od=1))])
    await su.wait_clocks(4)


async def can_send(su, frame_bits):
    """Firmware loop: push a chunk, pop whenever more than 16 sent bits are not back yet, so
    the four-byte RX FIFO never fills while a push waits."""
    rx = []
    sent = 0
    for n, v in chunks(frame_bits):
        if n != 8:
            await su.w(LEN, lens(n, 8))
        await su.w(TXD, v)
        sent += n
        while sent - 8 * len(rx) > 16:
            rx.append(await su.r(RXD))
    await su.idle()
    while True:
        x = await su.r(RXD, nb=True)
        if x is None:
            break
        rx.append(x)
    return rx


def line_bits(trace, pin, nbits, bit=CAN_BIT, start=None):
    lv = [bit_of(b, pin) for _, b, _, _ in trace]
    t0 = start if start is not None else next(i for i in range(1, len(lv)) if lv[i - 1] and not lv[i])
    out = [lv[t0 + bit * i + bit // 2] for i in range(nbits) if t0 + bit * i + bit // 2 < len(lv)]
    edges = [i for i in range(t0, len(lv)) if lv[i] != lv[i - 1]]
    off_grid = [e for e in edges if (e - t0) % bit]
    return out, off_grid, t0


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_can_stuffing(dut):
    """CAN frames at 2 Mbit/s (25 clocks a bit, table NRZ, open drain, sample point 76 %)
    with the CAN stuffing rule in the SU: the bench decodes the line with the ISO 11898-1
    receiver rule (no stuff error, the frame bits and CRC-15 back), every edge sits on the
    25-clock grid, and the SU's own read-back RX returns the destuffed frame."""
    su = Su(dut)
    await su.start()
    LINE = 0
    errors = 0
    rnd = random.Random(11)
    frames = [(0x000, [0x00, 0x00]), (0x7FF, [0xFF] * 3), (0x123, [rnd.randrange(256) for _ in range(8)]),
              (0x555, [0x0F, 0xF0, 0x00]), (0x0F0, [])]
    for ident, data in frames:
        await can_setup(su, LINE)
        bits = can_frame(ident, data)
        stuffed = can_stuff(bits)
        su.record(True)
        rx = await can_send(su, bits)
        await su.wait_clocks(40)
        su.record(False)
        seen, off_grid, _ = line_bits(su.trace, LINE, len(stuffed) + 10)
        dec, serrs, used = can_destuff(seen, len(bits))
        run6 = any(all(x == seen[i] for x in seen[i:i + 6]) for i in range(used - 5))
        tail = seen[used:used + 10]
        rxb = rx_bits(rx, len(bits))
        flags = await su.r(FLAG)
        ok = dec == bits and not serrs and not run6 and not off_grid and rxb == bits and flags == 0
        ok = ok and used == len(stuffed) and all(tail)
        dut._log.info(f"SU CAN id {ident:#05x} dlc {len(data)}: {len(bits)} bits + {len(stuffed) - len(bits)} "
                      f"stuff on the line, decoder {'ok' if dec == bits else 'WRONG'} (stuff errors {serrs}, "
                      f"six equal {run6}), edges off the 25-clock grid {len(off_grid)}, read-back RX "
                      f"{'ok' if rxb == bits else 'WRONG'}, flags {flags:#04x}")
        if not ok:
            errors += 1
    assert errors == 0
    assert su.pad_ok()


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_can_arbitration(dut):
    """Two nodes on one open-drain line from the same SOF: the bench node sends a lower
    identifier (with its own stuffing) and must win. The SU must flag 'lost' at the first
    bit it sends recessive and reads dominant, stop pulling the line after it (rbstop), and
    its RX must carry the winner's destuffed bits. Then a dominant forced onto a stuff bit
    makes six equal bits on the line: 'serr'."""
    su = Su(dut)
    await su.start()
    LINE = 0
    await can_setup(su, LINE)
    mine = can_frame(0x123, [0xAA, 0x55])
    theirs = can_frame(0x120, [0x01, 0x02])
    tstuffed = can_stuff(theirs)

    async def other(stream, at=None):
        line = su.line(LINE)
        while int(line.value) == 1:
            await Edge(line)
        for i, b in enumerate(stream):
            if at is None or i == at:
                su.drive(LINE, 0 if b == 0 else None)
            await Timer(CAN_BIT * CLK_NS, unit="ns")
            if at is not None and i == at:
                su.drive(LINE, None)
        su.drive(LINE, None)

    su.record(True)
    task = cocotb.start_soon(other(tstuffed))
    rx = await can_send(su, mine)
    await su.wait_clocks(40)
    su.record(False)
    task.cancel()
    su.drive(LINE, None)
    flags = await su.r(FLAG)
    # first bit (unstuffed index) where mine is 1 and theirs 0
    lose = next(i for i, (a, b) in enumerate(zip(mine, theirs)) if a != b)
    lose_clock = None
    lv = [bit_of(b, LINE) for _, b, _, _ in su.trace]
    t0 = next(i for i in range(1, len(lv)) if lv[i - 1] and not lv[i])
    stream_idx = len(can_stuff(mine[:lose + 1])) - 1
    lose_clock = t0 + CAN_BIT * stream_idx
    oe_after = [bit_of(oe, LINE) for c, _, oe, _ in su.trace][lose_clock + CAN_BIT:]
    rxb = rx_bits(rx[:-1], 8 * (len(rx) - 1))       # whole bytes (the last one is partial)
    win_prefix = theirs[:len(rxb)]
    ok = (flags & 2) and not any(oe_after) and rxb == win_prefix
    dut._log.info(f"SU CAN arbitration: mine 0x123 vs bench 0x120, differ at frame bit {lose} (line bit "
                  f"{stream_idx}); flags {flags:#04x} (lost {bool(flags & 2)}), SU drives after the loss: "
                  f"{any(oe_after)}, RX {len(rxb)} bits = winner's {'yes' if rxb == win_prefix else 'NO'}")
    assert ok
    # stuff error: force dominant on the first recessive stuff bit of a frame with five 0s
    await can_setup(su, LINE)
    f2 = can_frame(0x000, [0x00])
    s2 = can_stuff(f2)
    at = next(i for i in range(5, len(s2)) if s2[i] == 1 and s2[i - 5:i] == [0] * 5)
    su.record(True)
    task = cocotb.start_soon(other([0] * len(s2), at))
    await can_send(su, f2)
    await su.wait_clocks(40)
    su.record(False)
    task.cancel()
    su.drive(LINE, None)
    flags = await su.r(FLAG)
    dut._log.info(f"SU CAN stuff error: dominant forced on line bit {at}; flags {flags:#04x} "
                  f"(serr {bool(flags & 1)}, lost {bool(flags & 2)})")
    assert flags & 1 and flags & 2
    assert su.pad_ok()


# ------------------------------------------------------------------ USB NRZI and stuffing
@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_usb_nrzi_stuffing(dut):
    """USB low-speed bit stream (1.5 Mbit/s = 33.33 clocks, unit 16 + 2/3 = half a bit):
    table codes 0 = toggle + keep, 1 = keep + keep (NRZI), stuffing 'a 0 after six 1s',
    LSB first. The bench decodes with USB 2.0 7.1.8/7.1.9 (NRZI from J, remove the 0 after
    six 1s) at each bit center; the SU's RX reads its own line with NRZI decoding and
    destuffing and must return the bytes."""
    su = Su(dut)
    await su.start()
    LINE = 1
    data = [0x80, 0xC3, 0xFF, 0xFF, 0x7E, 0x3F, 0x00, 0xFF, 0x01, 0xFC]
    await su.cfg([(PINS, pins(LINE, LINE)), (CLKC, clkc(didle=1)), (DIVI, 16), (DIVK, 2), (DIVM, 3),
                  (W00, 1), (W01, 1), (W10, 1), (W11, 1), (LVL, (CK << 6) | (CK << 4) | (CK << 2) | CT),
                  (STUF, stuf(1, 1, 1, 6)), (SMP, 0x80), (LEN, lens(8, 8)), (CTRL, ctrl(mode=M_TBL, lsb=1))])
    await su.wait_clocks(4)
    su.record(True)
    rx = []
    for i, x in enumerate(data):
        await su.w(TXD, x)
        if i >= 2:
            rx.append(await su.r(RXD))
    while len(rx) < len(data):
        rx.append(await su.r(RXD))
    await su.idle()
    await su.wait_clocks(80)
    su.record(False)
    lv = [bit_of(b, LINE) for _, b, _, _ in su.trace]
    t0 = next(i for i in range(1, len(lv)) if lv[i] != lv[i - 1])
    nb = int((len(lv) - t0) / (100 / 3)) - 1
    levels = [lv[t0 + int((i + 0.5) * 100 / 3)] for i in range(nb)]
    prev, raw = 1, []
    for x in levels:
        raw.append(1 if x == prev else 0)
        prev = x
    out, ones, errs, stuffs = [], 0, 0, 0
    for b in raw:
        if ones == 6:
            stuffs += 1
            if b != 0:
                errs += 1
            ones = 0
            continue
        out.append(b)
        ones = ones + 1 if b else 0
    exp = [(x >> i) & 1 for x in data for i in range(8)]
    dec_ok = out[:len(exp)] == exp
    edges = [i for i in range(t0 + 1, len(lv)) if lv[i] != lv[i - 1]]
    flags = await su.r(FLAG)
    dut._log.info(f"SU USB NRZI: {len(exp)} bits, {stuffs} stuff bits, decoder {'ok' if dec_ok else 'WRONG'} "
                  f"(stuff errors {errs}), edge spacings {sorted({b - a for a, b in zip(edges, edges[1:])})[:4]} "
                  f"clocks, RX {'ok' if rx == data else 'WRONG'} {[hex(x) for x in rx]}, flags {flags:#04x}")
    assert dec_ok and errs == 0 and stuffs >= 4 and rx == data and flags == 0
    assert su.pad_ok()


# ------------------------------------------------------------------ external clock (device)
SETUP_NS = 2   # bench masters read MISO / IO this long before their sampling edge


class SpiMaster:
    """Bench SPI master with any half period in ns (not tied to the chip clock)."""

    def __init__(self, su, mode, sck, mosi, miso, cs, half_ns):
        self.su, self.sck, self.mosi, self.miso, self.cs = su, sck, mosi, miso, cs
        self.cpol, self.cpha = mode >> 1, mode & 1
        self.h = half_ns
        self.launch_t = []   # the bench's launch edges (trailing for CPHA 0, leading for CPHA 1)
        self.sample_t = []   # the bench's sample edges

    async def xfer(self, data):
        su, h = self.su, self.h
        su.drive(self.sck, self.cpol)
        su.drive(self.cs, 0)
        await Timer(2 * h, unit="ns")
        bits = [b for x in data for b in bits_msb(x)]
        got = []
        if self.cpha == 0:
            su.drive(self.mosi, bits[0])
        for i, b in enumerate(bits):
            # leading edge (MISO sampled with a 2 ns setup time)
            if self.cpha == 0:
                got.append(int(su.line(self.miso).value))
            await Timer(SETUP_NS, unit="ns")
            if self.cpha == 0:
                self.sample_t.append(get_sim_time("ns"))
            su.drive(self.sck, 1 - self.cpol)
            if self.cpha == 1:
                su.drive(self.mosi, b)
                self.launch_t.append(get_sim_time("ns"))
            await Timer(h - SETUP_NS, unit="ns")
            # trailing edge
            if self.cpha == 1:
                got.append(int(su.line(self.miso).value))
            await Timer(SETUP_NS, unit="ns")
            if self.cpha == 1:
                self.sample_t.append(get_sim_time("ns"))
            su.drive(self.sck, self.cpol)
            if self.cpha == 0:
                self.launch_t.append(get_sim_time("ns"))
                if i + 1 < len(bits):
                    su.drive(self.mosi, bits[i + 1])
            await Timer(h - SETUP_NS, unit="ns")
        await Timer(h, unit="ns")
        su.drive(self.cs, 1)
        await Timer(2 * h, unit="ns")
        return bits_to_bytes_msb(got)


async def edge_times(su, pin, store):
    line = su.line(pin)
    while True:
        await Edge(line)
        store.append(get_sim_time("ns"))


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_device_spi(dut):
    """External clock mode as an SPI device (MOSI P0, MISO P1, SCK P2, CS P3 active low),
    modes 0 to 3 against a bench master whose SCK is not locked to the chip clock. For each
    mode, standard launch and EARLY launch: the fastest SCK at which four MISO bytes and four
    MOSI bytes (RXD) are right, and the delay from the bench's launch edge to the MISO change.
    DEPTH MISO bytes are pushed before CS; a hart loop pushes the others while the transfer
    runs (blocking pbwrite) and pops each MOSI byte (blocking pbread)."""
    su = Su(dut)
    await su.start()
    MOSI, MISO, SCK, CS = 0, 1, 2, 3
    rnd = random.Random(13)
    results = {}
    for mode in range(4):
        for early in (0, 1):
            best = None
            lat = []
            for half in (250, 150, 100, 80, 70, 60, 50, 45, 40, 35, 30, 25):
                await su.clear()
                su.drive(CS, 1)
                su.drive(SCK, mode >> 1)
                await su.cfg([(PINS, pins(MISO, MOSI)), (PIN2, pin2(ckp=SCK, ckoe=0, selp=CS, sel_en=1)),
                              (CLKC, clkc(mode >> 1, mode & 1, early=early, didle=1)), (LEN, lens(8, 8)),
                              (CTRL, ctrl(mode=M_EXT))])
                out = [rnd.randrange(256) for _ in range(4)]
                inn = [rnd.randrange(256) for _ in range(4)]
                for x in out[:DEPTH]:
                    await su.w(TXD, x)

                async def hart_loop():
                    got_rx = []
                    for i in range(4):
                        if DEPTH + i < len(out):
                            await su.w(TXD, out[DEPTH + i])
                        got_rx.append(await su.r(RXD))
                    return got_rx

                hl = cocotb.start_soon(hart_loop())
                miso_t = []
                mon = cocotb.start_soon(edge_times(su, MISO, miso_t))
                m = SpiMaster(su, mode, SCK, MOSI, MISO, CS, half)
                got = await m.xfer(inn)
                mon.cancel()
                await su.wait_clocks(20)
                rx = await hl if hl.done() else None
                if not hl.done():
                    hl.cancel()
                    dut.wr.value = 0
                    dut.rd.value = 0
                flags = await su.r(FLAG)
                ok = got == out and rx == inn and flags == 0
                if ok:
                    best = half
                    d = []
                    for t in (m.sample_t if early else m.launch_t):   # the edge the SU launches on
                        nxt = [x - t for x in miso_t if x > t]
                        if nxt and nxt[0] < 2 * half:
                            d.append(nxt[0])
                    lat = d or lat
                else:
                    break
            results[(mode, early)] = best
            mhz = f"{1000 / (2 * best):.2f} MHz" if best else "none"
            span = f"{min(lat):.0f}..{max(lat):.0f} ns" if lat else "-"
            dut._log.info(f"SU device SPI mode {mode} {'early' if early else 'std  '}: fastest SCK half period "
                          f"{best} ns ({mhz}), SCK {'sample' if early else 'launch'} edge -> MISO {span}")
    su.drive(CS, None)
    su.drive(SCK, None)
    su.drive(MOSI, None)
    assert all(v is not None and v <= 100 for v in results.values())
    assert su.pad_ok()


class QspiHost:
    """Bench Quad SPI host, mode 0: 6Bh, 24-bit address on IO0, 8 dummy clocks with IO
    released, then reads nibbles IO3..IO0 at each rising edge."""

    def __init__(self, su, sck, cs, io, half_ns):
        self.su, self.sck, self.cs, self.io, self.h = su, sck, cs, io, half_ns

    async def read(self, addr, n):
        su, h = self.su, self.h
        su.drive(self.sck, 0)
        su.drive(self.cs, 0)
        await Timer(2 * h, unit="ns")
        bits = bits_msb(0x6B) + [(addr >> (23 - i)) & 1 for i in range(24)]
        for b in bits:
            su.drive(self.io[0], b)
            await Timer(h, unit="ns")
            su.drive(self.sck, 1)
            await Timer(h, unit="ns")
            su.drive(self.sck, 0)
        su.drive(self.io[0], None)
        for _ in range(8):
            await Timer(h, unit="ns")
            su.drive(self.sck, 1)
            await Timer(h, unit="ns")
            su.drive(self.sck, 0)
        out = []
        for _ in range(n):
            v = 0
            for _ in range(2):
                await Timer(h - SETUP_NS, unit="ns")
                nib = sum(int(su.line(p).value) << j for j, p in enumerate(self.io))
                await Timer(SETUP_NS, unit="ns")
                su.drive(self.sck, 1)
                v = (v << 4) | nib
                await Timer(h, unit="ns")
                su.drive(self.sck, 0)
            out.append(v)
        await Timer(h, unit="ns")
        su.drive(self.cs, 1)
        await Timer(2 * h, unit="ns")
        return out


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_device_qspi(dut):
    """External clock mode as a quad SPI flash answering 6Bh: before CS the hart pushes one
    receive-only entry for instruction, address and dummy (five one-lane words); when the
    third address byte arrives it switches CTRL to four lanes and pushes the data as
    transmit-only entries, which the SU puts out from the falling edge of the last dummy
    clock (the entry's own lane count). The hart's reaction is modelled as four ticks after
    the pop. Fastest SCK where eight bytes read back right, standard and EARLY launch."""
    su = Su(dut)
    await su.start()
    IO, SCK, CS = [0, 1, 2, 3], 4, 5
    mem = [(i * 37 + 11) & 0xFF for i in range(256)]
    res = {}
    for early in (0, 1):
        best = None
        for half in (150, 100, 80, 60, 50, 45, 40, 35, 30, 25):
            await su.clear()
            su.drive(CS, 1)
            su.drive(SCK, 0)
            await su.cfg([(PINS, pins(0, 0)), (PIN2, pin2(ckp=SCK, ckoe=0, selp=CS, sel_en=1)),
                          (CLKC, clkc(early=early, didle=1)), (LEN, lens(8, 8)),
                          (CTRL, ctrl(mode=M_EXT, lanes=L1))])
            await su.w(RXW, 4)
            addr = 0x30 + half % 64

            async def firmware():
                hdr = [await su.r(RXD) for _ in range(4)]
                a = (hdr[1] << 16) | (hdr[2] << 8) | hdr[3]
                await su.wait_clocks(8)                       # address arithmetic, table load
                await su.w(CTRL, ctrl(mode=M_EXT, lanes=L4))
                for i in range(8):
                    await su.w(TXO, mem[(a + i) & 0xFF])
                await su.r(RXD)                               # the dummy byte
                return hdr

            fw = cocotb.start_soon(firmware())
            host = QspiHost(su, SCK, CS, IO, half)
            got = await host.read(addr, 8)
            await su.wait_clocks(20)
            hdr = await fw if fw.done() else None
            if not fw.done():
                fw.cancel()
            exp = [mem[(addr + i) & 0xFF] for i in range(8)]
            ok = got == exp and hdr == [0x6B, 0, 0, addr]
            if not ok:
                break
            best = half
        res[early] = best
        dut._log.info(f"SU device QSPI 6Bh {'early' if early else 'std  '}: fastest SCK half period {best} ns "
                      f"({1000 / (2 * best):.2f} MHz, {1000 / (2 * best) * 0.5:.2f} MB/s)")
    for p in IO + [SCK, CS]:
        su.drive(p, None)
    assert res[0] is not None and res[1] is not None
    assert su.pad_ok()


# ------------------------------------------------------------------ 1-Wire slots
class OneWireSlave:
    """DS18B20 slot timing: a slot starts with the master's falling edge; in a write slot the
    slave samples 30 us later; in a read slot it answers 0 by holding the line low for 30 us."""

    def __init__(self, su, pin, answer):
        self.su, self.pin = su, pin
        self.got = []
        self.answer = [(x >> i) & 1 for x in answer for i in range(8)]
        self.read_mode = False
        self.task = cocotb.start_soon(self._run())

    async def _run(self):
        line = self.su.line(self.pin)
        while True:
            await Edge(line)
            if int(line.value) != 0:
                continue
            if self.read_mode and self.answer:
                b = self.answer.pop(0)
                if b == 0:
                    self.su.drive(self.pin, 0)
                    await Timer(30, unit="us")
                    self.su.drive(self.pin, None)
                else:
                    await Timer(30, unit="us")
            else:
                await Timer(30, unit="us")
                self.got.append(int(line.value))
                if len(self.got) == 16:
                    self.read_mode = True


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_onewire(dut):
    """1-Wire slots from the table at a 1 us unit (DIVI 50), open drain, LSB first: write 0 =
    60 us low + 5 us released, write 1 = 6 + 59, a read slot is a write 1 sampled 3 units
    after the release (9 us after the fall, the sample point E of Maxim AN126 at standard
    speed). The master writes CCh, BEh (TXO) and reads two
    bytes (TXD of FFh); a DS18B20-timed slave model receives the commands and answers
    50h 05h."""
    su = Su(dut)
    await su.start()
    DQ = 4
    slave = OneWireSlave(su, DQ, [0x50, 0x05])
    await su.cfg([(PINS, pins(DQ, DQ)), (CLKC, clkc(didle=1)), (DIVI, 50), (W00, 60), (W01, 5), (W10, 6),
                  (W11, 59), (LVL, (C1 << 6) | (C0 << 4) | (C1 << 2) | C0), (SMP, 3), (LEN, lens(8, 8)),
                  (CTRL, ctrl(mode=M_TBL, od=1, lsb=1))])
    await su.wait_clocks(4)
    su.record(True)
    await su.w(TXO, 0xCC)
    await su.w(TXO, 0xBE)
    await su.w(TXD, 0xFF)
    await su.w(TXD, 0xFF)
    rx = [await su.r(RXD), await su.r(RXD)]
    await su.idle()
    su.record(False)
    slave.task.cancel()
    cmd = [sum(b << i for i, b in enumerate(slave.got[k:k + 8])) for k in (0, 8)]
    r = runs(su.trace, DQ)
    lows = sorted({n for lv, n in r if lv == 0})
    flags = await su.r(FLAG)
    dut._log.info(f"SU 1-Wire: slave got {[hex(x) for x in cmd]}, master read {[hex(x) for x in rx]}, low "
                  f"widths {lows} clocks, flags {flags:#04x}")
    assert cmd == [0xCC, 0xBE] and rx == [0x50, 0x05] and flags == 0
    assert 3000 in lows and 300 in lows
    assert su.pad_ok()


# ------------------------------------------------------------------ FIFOs, flags, SYNC
@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_fifo_flags(dut):
    """Hart-side contract: a push into a full TX FIFO stalls (the .nb form is refused and
    changes nothing), an RX word that finds the FIFO full is dropped and sets 'over' (the
    DEPTH kept are the first DEPTH, in order), running empty with CTRL.frame sets 'under'
    (and not without it), SYNC returns only after the last bit is in the RX FIFO, one RXW
    push clocks 20 words, CMD flushes, FLAG clears only the bits written. Post-hoc stimulus
    change (2026-11-30, B6b, so that it overflows sixteen entries): the SPI answers are taken
    & 0xFF; the judgement is unchanged."""
    su = Su(dut)
    await su.start()
    SCK, MOSI, MISO, CS = 2, 0, 1, 3
    await su.cfg([(PINS, pins(MOSI, MISO)), (PIN2, pin2(ckp=SCK)), (CLKC, clkc()), (DIVI, 2),
                  (SMP, 1), (CTRL, ctrl(en=0))])
    for x in range(1, DEPTH + 1):
        await su.w(TXD, x)
    st = await su.r(STAT)
    refused = await su.w(TXD, DEPTH + 1, nb=True)
    cnt = await su.r(CMD)
    tx_full_ok = (st & 0x20) and refused is None and cnt == DEPTH << 4
    dut._log.info(f"SU FIFO: {DEPTH} pushes with en=0 -> STAT {st:#04x}, .nb push refused {refused is None}, "
                  f"counts {cnt:#04x}")
    # enable with a loop-back slave; the next pushes block until a word leaves, and nobody
    # pops the RX_DEPTH + 2 RX words
    # SCK has a pull-down on the bench while the SU does not drive it (CPOL 0), so the
    # enable makes no edge the slave could take for a clock
    su.drive(SCK, 0)
    await su.wait_clocks(2)
    # distinct bytes for up to 33 words (0x11 steps wrap past 0xFF)
    answers = [(0x11 * (i + 1)) & 0xFF for i in range(RX_DEPTH + 2)]
    slave = SpiSlave(su, 0, SCK, MOSI, MISO, answers)
    su.drive(CS, 0)
    slave.start()
    await su.w(CTRL, ctrl())
    await su.wait_clocks(2)
    su.drive(SCK, None)
    t0 = su.clock_now()
    await su.w(TXD, DEPTH + 1)
    t1 = su.clock_now()
    await su.w(TXD, DEPTH + 2)
    t2 = su.clock_now()
    for x in range(DEPTH + 3, RX_DEPTH + 3):
        await su.w(TXD, x)
    await su.idle()
    flags = await su.r(FLAG)
    kept = [await su.r(RXD) for _ in range(RX_DEPTH)]
    empty = await su.r(RXD, nb=True)
    tx_full_ok = tx_full_ok and t2 - t1 >= 30
    dut._log.info(f"SU FIFO: blocking pushes into a full FIFO waited {t1 - t0} (first word loads) and "
                  f"{t2 - t1} clocks (a byte = 32 clocks)")
    over_ok = flags == 0x04 and kept == answers[:RX_DEPTH] and empty is None
    dut._log.info(f"SU FIFO: {RX_DEPTH + 2} words into a {RX_DEPTH}-word RX FIFO: flags {flags:#04x}, "
                  f"kept {[hex(x) for x in kept]}")
    slave.stop()
    # FLAG write 1 to clear: only bit 2
    await su.w(FLAG, 0x01)
    f1 = await su.r(FLAG)
    await su.w(FLAG, 0x04)
    f2 = await su.r(FLAG)
    # underrun only with frame
    await su.w(CTRL, ctrl(frame=1))
    await su.w(TXO, 0xA5)
    await su.wait_clocks(80)
    await su.w(TXO, 0x5A)
    await su.idle()
    fu = await su.r(FLAG)
    await su.w(FLAG, 0x0F)
    await su.w(CTRL, ctrl(frame=0))
    await su.w(TXO, 0xA5)
    await su.wait_clocks(80)
    await su.w(TXO, 0x5A)
    await su.idle()
    fn = await su.r(FLAG)
    flag_ok = f1 == 0x04 and f2 == 0 and fu == 0x08 and fn == 0
    dut._log.info(f"SU FLAG: w1c bit0 -> {f1:#04x}, bit2 -> {f2:#04x}; gap with frame -> {fu:#04x}, without -> {fn:#04x}")
    # SYNC returns after the last word is in the RX FIFO
    slave = SpiSlave(su, 0, SCK, MOSI, MISO, [0xC0, 0xDE])
    slave.start()
    await su.w(TXD, 0x01)
    await su.w(TXD, 0x02)
    t0 = su.clock_now()
    st = await su.r(SYNC)
    t1 = su.clock_now()
    cnt = await su.r(CMD)
    rx = [await su.r(RXD), await su.r(RXD)]
    sync_ok = (st & 0x40) and cnt == 0x02 and rx == [0xC0, 0xDE] and t1 - t0 >= 2 * 8 * 4 - 8
    dut._log.info(f"SU SYNC: returned after {t1 - t0} clocks (two bytes = {2 * 8 * 4} clocks), RX count "
                  f"{cnt & 7}, words {[hex(x) for x in rx]}")
    slave.stop()
    # one RXW push = 20 words from the slave, MOSI released (the slave sees FFh)
    data = list(range(0x30, 0x44))
    slave = SpiSlave(su, 0, SCK, MOSI, MISO, data)
    slave.start()
    await su.w(RXW, 19)
    rx = [await su.r(RXD) for _ in range(20)]
    await su.idle()
    slave.stop()
    mosi = bits_to_bytes_msb(slave.got)
    rxw_ok = rx == data and mosi == [0xFF] * 20
    dut._log.info(f"SU RXW: one push, {len(rx)} words {'= slave data' if rx == data else 'WRONG'}, MOSI released "
                  f"(slave saw {set(mosi)})")
    # CMD flush: TX mid-transfer stops the engine, RX flush empties
    for x in (1, 2, 3, 4):
        await su.w(TXD, x)
    await su.wait_clocks(12)
    await su.w(CMD, 0x01)
    await su.wait_clocks(2)
    st1 = await su.r(STAT)
    await su.w(CMD, 0x02)
    st2 = await su.r(STAT)
    flush_ok = (st1 & 0x90) == 0x10 and (st2 & 0x04)
    dut._log.info(f"SU CMD: after TX flush STAT {st1:#04x} (not busy, tx empty), after RX flush {st2:#04x}")
    su.drive(CS, None)
    assert tx_full_ok and over_ok and flag_ok and sync_ok and rxw_ok and flush_ok
    assert su.pad_ok()


# ------------------------------------------------------------------ pad rule and reset
@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_half_clock_off_in_frame(dut):
    """Half-clock units turned off by a CLKC write inside a frame, at every clock of 40, also
    while a falling-edge flip is pending (xpend): the pad rule holds on every rising edge
    (enable, pin_out ^ pin_x). Two-edge counterpart of run_formal_su_pins.sh P8; the one-clock
    formal model gave a false counterexample here (plan 22.1, 2026-11-25). Table mode, lane 2,
    hm DIVI 5 (2.5 clocks), one-segment bits, so every other boundary is on a falling edge."""
    su = Su(dut)
    await su.start()
    pending = []
    for d in range(40):
        su.pad_errors = []
        await su.cfg([(CTRL, 0), (PINS, pins(2, 0)), (CLKC, clkc(didle=1) | 0x02), (DIVI, 5),
                      (W00, 1), (W01, 0), (W10, 1), (W11, 0),
                      (LVL, (CK << 6) | (CT << 4) | (CK << 2) | CT), (LEN, lens(8, 8)),
                      (CTRL, ctrl(mode=M_TBL))])
        await su.w(TXD, 0x5A)
        await su.w(TXD, 0xC3)
        await su.wait_clocks(d)
        await su.w(CLKC, clkc(didle=1))
        if int(dut.dut.xpend.value):     # coverage only: a falling-edge flip was pending
            pending.append(d)
        await su.idle()
        await su.wait_clocks(10)
        assert su.pad_ok(), f"pad rule broken with the CLKC write {d} clocks into the frame"
        await su.w(CTRL, 0)
        await su.wait_clocks(5)
    dut._log.info(f"SU half clock off in a frame: 40 write times, a falling-edge flip pending at {pending}")
    assert pending, "no write landed with a falling-edge flip pending"


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_half_clock_toggle_in_frame(dut):
    """Defect 5 (plan 22.1, 2026-11-25): CLKC bit 1 turned on and off inside a frame, at 16
    write times. CLKC bit 1 applies from the next frame (hm_f), so the frame keeps whole-clock
    units: every stuff bit is there (rule 0, n 2: no run of 3 equal bits, 24 bits for 0x00
    0xFF) and no bit is shorter than its unit. Before the fix, the write at delay 0 gave a run
    of 9 and 21 bits. The bits are read where they are shown (t_bit, nb_cur[0])."""
    su = Su(dut)
    await su.start()
    bits, run = [], [True]

    async def mon():
        while run[0]:
            await RisingEdge(dut.clk)
            await ReadOnly()
            if int(dut.dut.t_bit.value):
                bits.append(int(dut.dut.nb_cur.value) & 1)
    cocotb.start_soon(mon())
    worst = []
    for d in range(16):
        await su.cfg([(CTRL, 0), (PINS, 0), (CLKC, clkc(didle=1)), (DIVI, 2), (W00, 1), (W01, 0),
                      (W10, 1), (W11, 0), (LVL, (C1 << 4) | C0), (LEN, lens(8, 8)),
                      (STUF, stuf(1, 0, 0, 2)), (CTRL, ctrl(mode=M_TBL))])
        bits.clear()
        await su.w(TXD, 0x00)
        await su.w(TXD, 0xFF)
        await su.wait_clocks(d)
        await su.w(CLKC, clkc(didle=1) | 0x02)
        await su.w(CLKC, clkc(didle=1))
        await su.idle()
        r = m = 0
        last = None
        for b in bits:
            r = r + 1 if b == last else 1
            last = b
            m = max(m, r)
        worst.append((d, m, len(bits)))
        await su.w(CTRL, 0)
        await su.wait_clocks(5)
    run[0] = False
    dut._log.info(f"SU half clock toggled in a frame (delay, longest run, bits): {worst}")
    assert all(m <= 2 and n == 24 for _, m, n in worst), worst


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_w0_long_watch(dut):
    """Positive control of the PE_SU_W0_LONG watch of tb_su.v (Hermes G4 review): a frame that
    enters 'long unit with W[b][1] = 0' only after its start must be counted. Case 1: W01 1
    at the start, 0 written in the frame. Case 2: W01 = W11 = 0 with DIVI 1 (short unit, 0 is
    256 units) at the start, DIVI 2 written in the frame. In both the count is 0 up to the
    write and above 0 after it. A bench monitor control: a W write inside a frame is outside
    the specification (docs/pblock.md, Settings during a frame)."""
    su = Su(dut)
    await su.start()
    seen = []
    for name, first, later in (("W01 1 -> 0", [(DIVI, 2), (W01, 1), (W11, 1)], (W01, 0)),
                               ("DIVI 1 -> 2", [(DIVI, 1), (W01, 0), (W11, 0)], (DIVI, 2))):
        await su.cfg([(CTRL, 0), (PINS, 0), (CLKC, clkc(didle=1)), (W00, 1), (W10, 1)] + first +
                     [(LVL, (C1 << 4) | C0), (LEN, lens(8, 8)), (CTRL, ctrl(mode=M_TBL))])
        n0 = int(dut.w0_long_n.value)
        for b in (0x00, 0x00, 0x00):
            await su.w(TXD, b)
        await su.wait_clocks(20)
        n1 = int(dut.w0_long_n.value)
        await su.w(*later)
        await su.idle()
        n2 = int(dut.w0_long_n.value)
        seen.append((name, n1 - n0, n2 - n1))
        await su.w(CTRL, 0)
        await su.wait_clocks(5)
    dut._log.info(f"SU W0_LONG watch (case, bits counted before the write, after): {seen}")
    assert all(a == 0 and b > 0 for _, a, b in seen), seen


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_device_to_master_in_word(dut):
    """Confirmation test for t_ini (G4 follow-up, plan 22.1; sub2 review of ba4a7119): a word
    loaded in device mode (external clock), then CTRL switched to a clocked master mode while
    the word is loaded, after a master frame that leaves the unit timer in some state; whole-
    clock units (DIVI 3) and half-clock units (CLKC bit 1, DIVI 5), previous frames of 1, 2, 3
    and 5 bits. At the pins the switch ends the loaded word (the device select drops, d_off):
    the clock pin is enabled at its idle level one clock later and does not change again.
    1374127b (no t_ini) gives the same pins, so this test does not tell the two apart: t_ini
    matters in the one clock where a device bit loads as the mode changes, which property 4h
    of run_formal_su_hm.sh covers (planted bug "t_ini dropped")."""
    su = Su(dut)
    await su.start()
    res = []
    for hm, divi in ((0, 3), (1, 5)):
        for pre_bits in (1, 2, 3, 5):
            await su.cfg([(CTRL, 0), (PINS, pins(0, 1)), (PIN2, pin2(ckp=2, ckoe=1)),
                          (CLKC, clkc(didle=1) | (hm << 1)), (DIVI, divi), (LEN, lens(pre_bits, 8)),
                          (CTRL, ctrl(mode=M_CLK))])
            await su.w(TXO, 0x5A)
            await su.idle()
            # device mode: the word is pushed first, then the mode is set, so the select
            # (always on without a select pin) loads it at once; the other side gives no edge
            su.drive(2, 0)
            await su.cfg([(CTRL, 0), (LEN, lens(8, 8))])
            await su.w(TXO, 0xA5)
            await su.w(CTRL, ctrl(mode=M_EXT))
            await su.wait_clocks(6)
            loaded = int(dut.dut.act.value)
            edges, run = [], [True]

            async def watch():
                last = None
                while run[0]:
                    await Edge(dut.clk)
                    await ReadOnly()
                    v = ((int(dut.pin_out.value) >> 2) & 1, (int(dut.pin_oe.value) >> 2) & 1)
                    if last is not None and v != last:
                        edges.append((round(get_sim_time("ns") / (CLK_NS / 2)), v))
                    last = v
            t = cocotb.start_soon(watch())
            su.drive(2, None)
            await su.w(CTRL, ctrl(mode=M_CLK))
            h0 = round(get_sim_time("ns") / (CLK_NS / 2))
            await su.wait_clocks(4 * divi + 8)
            run[0] = False
            await su.wait_clocks(1)
            t.kill()
            res.append((hm, divi, pre_bits, loaded, [(h - h0, v) for h, v in edges][:4]))
            await su.w(CTRL, 0)
            await su.wait_clocks(5)
    dut._log.info(f"SU device to master in a word (hm, DIVI, previous frame bits, word loaded, "
                  f"clock-pin (out, oe) changes after the switch in half clocks): {res}")
    assert all(r[3] == 1 and r[4] == [(2, (0, 1))] for r in res), res


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_pad_rule(dut):
    """Every move the SU can make on a pin, recorded clock by clock: push-pull enables to
    high (CPOL 1 clock, idle-high data), open drain, a receive-only word after a driven 1
    (high -> released), device select on and off with MISO driven high, enable off and
    clear in the middle of a transfer, a mode change. No pin may change its enable and
    output bits at one edge except (0, 1) -> (1, 0); the staged moves must have occurred."""
    su = Su(dut)
    await su.start()
    for cpol in (0, 1):
        await su.clear()
        await su.cfg([(PINS, pins(0, 0)), (PIN2, pin2(ckp=4)), (CLKC, clkc(cpol, 0, didle=1)), (DIVI, 1),
                      (CTRL, ctrl(lanes=L4))])
        for x in (0xFF, 0x0F, 0xF0):
            await su.w(TXO, x)
        await su.w(RXW, 1)
        await su.w(TXO, 0xFF)
        await su.idle()
        await su.w(CTRL, ctrl(lanes=L4, od=1))
        await su.w(TXO, 0x5A)
        await su.wait_clocks(6)
        await su.w(CTRL, ctrl(en=0, lanes=L4))        # off in the middle of a word
        await su.wait_clocks(6)
        await su.w(CTRL, ctrl(lanes=L2))
        await su.w(TXO, 0xFF)
        await su.wait_clocks(5)
        await su.clear()                               # clear in the middle of a word
        await su.wait_clocks(4)
    # device: MISO high, select toggling
    await su.cfg([(PINS, pins(1, 0)), (PIN2, pin2(ckp=2, ckoe=0, selp=3, sel_en=1)), (CLKC, clkc(didle=1)),
                  (CTRL, ctrl(mode=M_EXT))])
    su.drive(2, 0)
    for _ in range(3):
        su.drive(3, 0)
        await su.wait_clocks(6)
        su.drive(3, 1)
        await su.wait_clocks(6)
    await su.w(TXD, 0x00)
    su.drive(3, 0)
    await su.wait_clocks(6)
    await su.w(CTRL, ctrl(mode=M_CLK))                 # mode change while selected
    await su.wait_clocks(6)
    await su.clear()
    await su.wait_clocks(4)
    for p in (2, 3):
        su.drive(p, None)
    m = su.pad_moves
    dut._log.info(f"SU pad rule: one-bit moves {m['one']} (staged up {m['staged_up']}, staged down "
                  f"{m['staged_down']}), (0,1)->(1,0) {m['two']}, violations {len(su.pad_errors)}")
    assert su.pad_ok() and m["staged_up"] > 0 and m["staged_down"] > 0


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_pins_lead_release_od(dut):
    """G4 follow-up 3 (5) (PE_SU_ABSORB_PLAN 22): PINS bit 3 (lead1) alone, and bit 7 (rel_idle)
    with open drain. One clocked-mode word (lane 0 only, DIVI 2, 0xA5 then 0x3C) with idle
    level 0 and 1, push-pull and open drain, recorded clock by clock on lane 0:
    - lead1 without rel_idle changes nothing: the trace equals the one with PINS bits 3 and 7
      off (docs: lead1 acts with rel_idle).
    - rel_idle with open drain: the lane is never driven high, it is released between the
      words, and the pad rule holds; with push-pull and idle 1 the lane is driven low and
      high and released between the words (the rel_first step on the way down to release)."""
    su = Su(dut)
    await su.start()

    async def run(pv, didle, od):
        await su.clear()
        await su.cfg([(PINS, pv), (PIN2, pin2(ckp=4)), (CLKC, clkc(didle=didle)), (DIVI, 2),
                      (CTRL, ctrl(od=od))])
        await su.wait_clocks(4)
        su.record()
        await su.w(TXO, 0xA5)
        await su.idle()
        await su.wait_clocks(6)
        await su.w(TXO, 0x3C)
        await su.idle()
        await su.wait_clocks(6)
        su.record(False)
        return [(oe & 1, out & 1) for _, _, oe, out in su.trace]

    bad = []
    for didle in (0, 1):
        for od in (0, 1):
            base = await run(pins(0, 1), didle, od)
            lead = await run(pins(0, 1) | 0x08, didle, od)
            rel = await run(pins(0, 1) | 0x80, didle, od)
            hi = sum(1 for x in rel if x == (1, 1))
            low = sum(1 for x in rel if x == (1, 0))
            free = sum(1 for x in rel if x[0] == 0)
            dut._log.info(f"SU PINS idle {didle} od {od}: lead1 alone same as off {lead == base}; "
                          f"rel_idle clocks driven high {hi}, low {low}, released {free}")
            if lead != base:
                bad.append(("lead1 alone", didle, od))
            if od and hi:
                bad.append(("od drives high", didle, od))
            if not free or not low:
                bad.append(("rel_idle", didle, od, hi, low, free))
            if rel[0][0] or rel[-1][0]:
                bad.append(("not released between words", didle, od, rel[0], rel[-1]))
    assert su.pad_ok() and not bad, bad


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_reset_and_clear(dut):
    """After reset no pin is driven; random values in every register with en = 0 (or mode 3)
    drive nothing; reads return what was written; a clear in the middle of a transfer
    releases every pin within two clocks and zeroes the registers."""
    su = Su(dut)
    await su.start()
    d = su.dut
    driven = 0
    for _ in range(20):
        await RisingEdge(d.clk)
        await ReadOnly()
        driven |= int(d.pin_oe.value) | int(d.pin_out.value)
    rnd = random.Random(17)
    back_ok = True
    for _ in range(60):
        reg = rnd.randrange(16)
        val = rnd.randrange(256)
        if reg == CTRL:
            val = val & 0x7F if rnd.randrange(2) else val | 0xE0       # en = 0, or mode 3 (off)
        await su.w(reg, val)
        # ADV = 0 (the second Protocol Block, Makefile.su SU_ADV0=1) has no page bits in LEN and
        # no fine bit (CLKC bit 0)
        adv0 = os.environ.get("SU_ADV0")
        want = val & 0x77 if reg == LEN and adv0 else val & 0xFE if reg == CLKC and adv0 else val
        back_ok &= (await su.r(reg)) == want
        await RisingEdge(d.clk)
        await ReadOnly()
        driven |= int(d.pin_oe.value) | int(d.pin_out.value)
    await su.clear()
    await su.cfg([(PINS, pins(0, 0)), (PIN2, pin2(ckp=4)), (CLKC, clkc(1, 0, didle=1)), (DIVI, 3),
                  (CTRL, ctrl(lanes=L4))])
    for x in (0xFF, 0xFF, 0x0F):
        await su.w(TXO, x)
    await su.wait_clocks(10)
    await RisingEdge(d.clk)
    on_before = int(d.pin_oe.value)
    d.clear.value = 1
    await RisingEdge(d.clk)
    d.clear.value = 0
    await RisingEdge(d.clk)
    await ReadOnly()
    oe1 = int(d.pin_oe.value)
    await RisingEdge(d.clk)
    await ReadOnly()
    oe2, out2 = int(d.pin_oe.value), int(d.pin_out.value)
    regs = [await su.r(r) for r in range(16)]
    dut._log.info(f"SU reset: pins driven after reset and 60 writes with en=0/mode 3: {driven:#04x}; read-back "
                  f"{'ok' if back_ok else 'WRONG'}; clear: oe {on_before:#04x} -> {oe1:#04x} -> {oe2:#04x} "
                  f"(out {out2:#04x}), registers after clear {set(regs)}")
    assert driven == 0 and back_ok and on_before and oe2 == 0 and out2 == 0 and set(regs) == {0}
    assert su.pad_ok()


async def rx_run(dut, answers, smp):
    """SPI loop-back: one TX push per answer, nobody reads RXD until the end; returns
    (FLAG, the words read until the FIFO is empty)."""
    su = Su(dut)
    await su.start()
    SCK, MOSI, MISO, CS = 2, 0, 1, 3
    await su.cfg([(PINS, pins(MOSI, MISO)), (PIN2, pin2(ckp=SCK)), (CLKC, clkc()), (DIVI, 2),
                  (SMP, smp), (CTRL, ctrl(en=0))])
    su.drive(SCK, 0)
    await su.wait_clocks(2)
    slave = SpiSlave(su, 0, SCK, MOSI, MISO, answers)
    su.drive(CS, 0)
    slave.start()
    await su.w(CTRL, ctrl())
    await su.wait_clocks(2)
    su.drive(SCK, None)
    for x in range(len(answers)):
        await su.w(TXD, x)
    await su.idle()
    flags = await su.r(FLAG)
    got = []
    while True:
        v = await su.r(RXD, nb=True)
        if v is None:
            break
        got.append(v)
    slave.stop()
    return flags, got


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_rx_repeat_compression(dut):
    """SMP bit 5 (rpt, 31.6): equal RX words in a row share one entry of the RX_DEPTH-entry RX FIFO
    with a repeat count (up to 15 more), so a slow reader keeps them all, in order; with rpt off
    the same words overflow the FIFO (the first RX_DEPTH kept, 'over'). After 15 repeats the next equal word takes
    a new entry (16 + 2 words of one value, none lost); a different word into a full FIFO is
    still dropped with 'over'. Post-hoc stimulus change (2026-11-30, B6b, so that it
    overflows sixteen entries): the second run of 'two runs' is RX_DEPTH + 2 words (4 before);
    the judgement is unchanged."""
    # longer than the FIFO, so with rpt off it overflows at any depth (4 words of 0x22 at depth 2)
    runs = [0x11] * 5 + [0x22] * (RX_DEPTH + 2)
    sat = [0x33] * 18
    # RX_DEPTH runs fill the FIFO with repeats, one more different word overflows it
    many = [v for i in range(RX_DEPTH) for v in [0x11 + 0x11 * (i % 2)] * 3] + [0x55]
    res = {}
    res["two runs, rpt off"] = await rx_run(dut, runs, 1)
    res["two runs, rpt on"] = await rx_run(dut, runs, 1 | 0x20)
    res["one value x18, rpt on"] = await rx_run(dut, sat, 1 | 0x20)
    res["RX_DEPTH + 1 runs, rpt on"] = await rx_run(dut, many, 1 | 0x20)
    dut._log.info("SU RX repeat: " + "; ".join(f"{k}: FLAG {f:#04x}, {len(g)} words {[hex(x) for x in g[:6]]}"
                                                for k, (f, g) in res.items()))
    f, g = res["two runs, rpt off"]
    assert g == runs[:RX_DEPTH] and f & 0x04, res["two runs, rpt off"]
    f, g = res["two runs, rpt on"]
    assert g == runs and f & 0x04 == 0, res["two runs, rpt on"]
    f, g = res["one value x18, rpt on"]
    assert g == sat and f & 0x04 == 0, (f, len(g))
    f, g = res["RX_DEPTH + 1 runs, rpt on"]
    assert g == many[:-1] and f & 0x04, res["RX_DEPTH + 1 runs, rpt on"]


class RxShadow:
    """A shadow of the RX FIFO from the RTL's own events (B6): every clock, the push (rpush_ok),
    merge, repeat pop (rpop without rpop_e) and entry pop (rpop_e) of the clock before move a
    list of [word, repeats]; its length, head and head repeats must equal rqc, rhead and rr_h.
    It counts the clocks in which a push and a pop meet at a full FIFO and the wraps of the
    write pointer."""

    def __init__(self, dut):
        self.u = dut.dut
        self.q = None
        self.bad = []
        self.full_pp = 0
        self.wraps = 0
        self.lastw = 0
        self.pushes, self.pops = [], []      # clocks of the pushes and of the entry pops
        self.accepted = []                   # the words taken into the FIFO, in order
        self.task = cocotb.start_soon(self._run())

    async def _run(self):
        u = self.u
        while True:
            await RisingEdge(u.clk)
            await ReadOnly()
            q = int(u.rqc.value)
            if self.q is None:
                if q == 0:
                    self.q = []
                continue
            Q = self.q
            if len(Q) != q:
                self.bad.append(("count", get_sim_time("ns"), len(Q), q))
            elif q and ((Q[0][0] & 0xFF) != int(u.rhead.value) or Q[0][1] != int(u.rr_h.value)):
                self.bad.append(("head", get_sim_time("ns"), Q[0], int(u.rhead.value), int(u.rr_h.value)))
            w = int(u.rwp.value)
            if w < self.lastw:
                self.wraps += 1
            self.lastw = w
            if int(u.clear.value) or int(u.rflush.value):
                Q.clear()
                continue
            push, merge = int(u.rpush_ok.value), int(u.rmerge.value)
            pop, pope = int(u.rpop.value), int(u.rpop_e.value)
            if push and pope and int(u.rfull.value):
                self.full_pp += 1
            one = len(Q) == 1
            if merge and not (pop and not pope and one):
                Q[-1][1] += 1
            if pop and not pope and not (merge and one):
                Q[0][1] -= 1
            if pope:
                Q.pop(0)
                self.pops.append(round(get_sim_time("ns") / CLK_NS))
            if push:
                Q.append([(int(u.rp_h.value) << 8) | int(u.rp_d.value), 0])
                self.pushes.append(round(get_sim_time("ns") / CLK_NS))
                self.accepted.append(int(u.rp_d.value))

    def stop(self):
        self.task.cancel()


@cocotb.test(timeout_time=TIMEOUT_MS * 4, timeout_unit="ms")
async def test_rx_depth_boundaries(dut):
    """The boundaries of the RX FIFO depth (B6, RX_DEPTH entries; two before), each with the
    RTL's own FIFO events checked clock by clock against RxShadow:
    1. a full FIFO with a push and a pop in the same clock, forced: one RXW push receives 200
       words (one every 21 clocks), the reader reads every 22 clocks once the FIFO is full, so
       its pops drift against the pushes and some land in the clock of a push into the full
       FIFO (at least one required); the words read are exactly the words the FIFO took, in order, and both
       pointers wrap;
    2. overflow and recovery: RX_DEPTH + 1 different words with no read keep the first
       RX_DEPTH and set over; after FLAG is cleared the FIFO takes words again;
    3. flush and clear with words left: CMD bit 1 and the soft reset empty it, RXD then
       reads nothing and the next words come out alone."""
    su = Su(dut)
    await su.start()
    u = dut.dut
    SCK, MOSI, MISO, CS = 2, 0, 1, 3
    n = 200                              # enough words for the read phase to drift
    answers = [(0x13 * (i + 1)) & 0xFF for i in range(n)]
    sh = RxShadow(dut)
    # half-clock units (CLKC hm), DIVI 3 and 7-bit words: a bit is 3 clocks, a word 21, an odd
    # number, so pushes fall on both clock phases and a hart read (always on one phase here)
    # can meet one
    await su.cfg([(PINS, pins(MOSI, MISO)), (PIN2, pin2(ckp=SCK)), (CLKC, clkc() | 0x02), (DIVI, 3),
                  (LEN, lens(7, 7)), (SMP, 1), (CTRL, ctrl(en=0))])
    su.drive(SCK, 0)
    await su.wait_clocks(2)
    slave = SpiSlave(su, 0, SCK, MOSI, MISO, answers)
    su.drive(CS, 0)
    slave.start()
    await su.w(CTRL, ctrl())
    await su.wait_clocks(2)
    su.drive(SCK, None)

    # one RXW push receives all n words (MOSI released); the reader: once the FIFO is full,
    # read in the clock the next word's push is pending (pe_pblock rp_v)
    # Words come every 21 clocks; once the FIFO is full the reader reads every 22 clocks (hart
    # reads are on even clocks), so the FIFO stays full and the pops drift by one clock a word
    # against the pushes: some land in the clock of a push into the full FIFO (RxShadow.full_pp),
    # the other pushes into the full FIFO are dropped (over). Checked: the words read are
    # exactly the words the FIFO took, in order.
    got = []
    await su.w(RXW, n - 1)
    while int(u.rqc.value) != RX_DEPTH:
        await RisingEdge(u.clk)
    target = su.clock_now()
    while not int(u.idle.value) or int(u.rqc.value):
        target += 22
        while su.clock_now() < target:
            await RisingEdge(u.clk)
        v = await su.r(RXD, nb=True)
        if v is not None:
            got.append(v)
    await su.idle()
    flags = await su.r(FLAG)
    slave.stop()
    res1 = (got == sh.accepted[:len(got)] and len(got) == len(sh.accepted), flags & 0x04, sh.full_pp, sh.wraps)
    # 2. overflow and recovery
    words2 = [0xA0 + i for i in range(RX_DEPTH + 1)]
    f2, g2 = await rx_run(dut, words2, 1)
    su2 = Su(dut)
    await su2.start()
    await su2.w(FLAG, 0x04)
    f2b = await su2.r(FLAG)
    # 3. flush and clear with words left
    sh.stop()
    sh2 = RxShadow(dut)
    su3 = Su(dut)
    await su3.start()
    await su3.cfg([(PINS, pins(MOSI, MISO)), (PIN2, pin2(ckp=SCK)), (CLKC, clkc()), (DIVI, 2),
                   (SMP, 1), (CTRL, ctrl(en=0))])
    su3.drive(SCK, 0)
    await su3.wait_clocks(2)
    w3 = [0x5A, 0x5B, 0x5C, 0x6A, 0x6B]
    slave3 = SpiSlave(su3, 0, SCK, MOSI, MISO, w3)
    su3.drive(CS, 0)
    slave3.start()
    await su3.w(CTRL, ctrl())
    await su3.wait_clocks(2)
    su3.drive(SCK, None)
    for x in range(3):
        await su3.w(TXD, x)
    await su3.idle()
    left = int(u.rqc.value)
    await su3.w(CMD, 0x02)
    after_flush = await su3.r(RXD, nb=True)
    for x in range(2):
        await su3.w(TXD, x)
    await su3.idle()
    g3 = [await su3.r(RXD) for _ in range(2)]
    e3 = await su3.r(RXD, nb=True)
    await su3.w(TXD, 7)
    await su3.idle()
    left_c = int(u.rqc.value)
    await su3.clear()
    await RisingEdge(u.clk)
    after_clear = int(u.rqc.value)
    slave3.stop()
    sh2.stop()
    dut._log.info(f"SU RX depth {RX_DEPTH} boundaries: 1. {n} words sent, {len(got)} read = the words the FIFO took {res1[0]}, over {bool(res1[1])}, "
                  f"push and pop at a full FIFO in {res1[2]} clocks, write pointer wraps {res1[3]}; "
                  f"2. {len(words2)} words kept {[hex(x) for x in g2]}, FLAG {f2:#04x}, after clear {f2b:#04x}; "
                  f"3. {left} left, after flush RXD {after_flush}, next {[hex(x) for x in g3]}, then {e3}, "
                  f"{left_c} left before clear, {after_clear} after; shadow mismatches {sh.bad[:2] + sh2.bad[:2]}")
    assert not sh.bad and not sh2.bad, (sh.bad[:3], sh2.bad[:3])
    assert res1[0], (got[:10], sh.accepted[:10], flags)
    assert res1[2] >= 1, "no push and pop at a full FIFO in the same clock"
    assert res1[3] >= 2, res1[3]
    assert g2 == words2[:RX_DEPTH] and f2 & 0x04 and not f2b & 0x04, (g2, f2, f2b)
    assert left == 3 and after_flush is None and g3 == w3[3:5] and e3 is None, (left, after_flush, g3, e3)
    assert left_c == 1 and after_clear == 0, (left_c, after_clear)

@cocotb.test(timeout_time=TIMEOUT_MS * 2, timeout_unit="ms")
async def test_rx_depth_compare(dut):
    """Two builds that differ only in the RX FIFO depth give the same words for an input that
    never holds more than two entries, and differ only by the capacity for one that does
    (B6; run it on the default build and with COMPILE_ARGS=-DPE_SU_RXD=2, the depth before):
    1. twenty words, each read before the next is received (a TXD push, then RXD): all twenty
       in order, FLAG 0, on any depth;
    2. twenty words in one RXW push, read only at the end: the first min(20, depth) kept, in
       order, FLAG over set exactly when 20 > depth. The depth is the compiled one (the width
       of pe_pblock rqv), so the same test checks both builds."""
    d = len(dut.dut.rqv) // 8
    SCK, MOSI, MISO, CS = 2, 0, 1, 3
    res = {}
    for name, n, burst in (("each read at once", 20, False), ("20 in a burst", 20, True)):
        su = Su(dut)
        await su.start()
        await su.cfg([(PINS, pins(MOSI, MISO)), (PIN2, pin2(ckp=SCK)), (CLKC, clkc()), (DIVI, 2),
                      (SMP, 1), (CTRL, ctrl(en=0))])
        su.drive(SCK, 0)
        await su.wait_clocks(2)
        words = [(0x27 * (i + 3)) & 0xFF for i in range(n)]
        slave = SpiSlave(su, 0, SCK, MOSI, MISO, words)
        su.drive(CS, 0)
        slave.start()
        await su.w(CTRL, ctrl())
        await su.wait_clocks(2)
        su.drive(SCK, None)
        got = []
        if burst:
            await su.w(RXW, n - 1)
            await su.idle()
            while True:
                v = await su.r(RXD, nb=True)
                if v is None:
                    break
                got.append(v)
        else:
            for x in range(n):
                await su.w(TXD, x)
                got.append(await su.r(RXD))
            await su.idle()
        flags = await su.r(FLAG)
        slave.stop()
        res[name] = (words, got, flags)
    dut._log.info(f"SU RX depth compare (compiled depth {d}): " + "; ".join(
        f"{k}: {len(g)} words {[hex(x) for x in g]}, FLAG {f:#04x}" for k, (w, g, f) in res.items()))
    w, g, f = res["each read at once"]
    assert g == w and not f & 0x04, (g, f)
    w, g, f = res["20 in a burst"]
    assert g == w[:min(20, d)] and bool(f & 0x04) == (20 > d), (d, g, f)

def counts(v):
    """The count read of sel 16 to 18 and 23 (B6b): (rx count, tx count); rx bit 4 is read bit 6."""
    return (v & 15) | ((v >> 6) & 1) << 4, (v >> 4) & 3


@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms")
async def test_rx_count_read(dut):
    """The count read (CMD, sel 23; the same at 16 to 18) with the RX FIFO at RX_DEPTH - 1, full
    and RX_DEPTH - 1 again, each with the TX FIFO holding 0, 1 or 2 entries: the RX count (bits
    3..0 and bit 6, B6b) and the TX count (bits 5..4, where they were) read back exactly, so a
    count of 16 is neither cut to 0 nor read into the TX field. The RXN repeats field is the
    head's repeats, not the occupancy (checked: 0 here, words all different)."""
    su = Su(dut)
    await su.start()
    SCK, MOSI, MISO, CS = 2, 0, 1, 3
    await su.cfg([(PINS, pins(MOSI, MISO)), (PIN2, pin2(ckp=SCK)), (CLKC, clkc()), (DIVI, 2),
                  (SMP, 1), (CTRL, ctrl(en=0))])
    su.drive(SCK, 0)
    await su.wait_clocks(2)
    words = [(0x31 * (i + 1)) & 0xFF for i in range(RX_DEPTH + 4)]
    slave = SpiSlave(su, 0, SCK, MOSI, MISO, words)
    su.drive(CS, 0)
    slave.start()
    await su.w(CTRL, ctrl())
    await su.wait_clocks(2)
    su.drive(SCK, None)
    seen = []
    await su.w(RXW, RX_DEPTH - 2)                       # RX_DEPTH - 1 words
    await su.idle()
    seen.append(("rx full - 1, tx 0", counts(await su.r(CMD)), (RX_DEPTH - 1, 0)))
    await su.w(CTRL, ctrl(en=0))
    await su.w(TXD, 0x5A)
    seen.append(("rx full - 1, tx 1", counts(await su.r(CMD)), (RX_DEPTH - 1, 1)))
    await su.w(CTRL, ctrl())                            # the TXD word goes out and one comes in
    await su.idle()
    seen.append(("rx full, tx 0", counts(await su.r(CMD)), (RX_DEPTH, 0)))
    await su.w(CTRL, ctrl(en=0))
    await su.w(TXD, 0x5B)
    seen.append(("rx full, tx 1", counts(await su.r(CMD)), (RX_DEPTH, 1)))
    await su.w(TXD, 0x5C)
    seen.append(("rx full, tx 2", counts(await su.r(CMD)), (RX_DEPTH, 2)))
    for sel in (TXD, TXO, RXW):
        seen.append((f"rx full, tx 2, sel {sel}", counts(await su.r(sel)), (RX_DEPTH, 2)))
    first = await su.r(RXD)
    seen.append(("rx full - 1 after a read, tx 2", counts(await su.r(CMD)), (RX_DEPTH - 1, 2)))
    st = await su.r(STAT)
    slave.stop()
    dut._log.info(f"SU RX count read (depth {RX_DEPTH}): " + "; ".join(f"{n}: (rx, tx) {g}" for n, g, w in seen)
                  + f"; first word {first:#04x}, STAT {st:#04x}")
    bad = [(n, g, w) for n, g, w in seen if g != w]
    assert not bad, bad
    assert first == words[0], first

# ------------------------------------------------------------------ RXN (page 2 sel 29, 4a)
RXN, SNL, SNH = 29, 30, 31
LEN_PG2 = 0x08        # LEN bit 3: page 2 (8-bit words)


async def rxn_take(su):
    """One RXN read: (word, copies) taken in one transaction, or None when the FIFO is empty."""
    v = await su.r(RXN)
    if v & 0x80:
        assert (await su.r(SNH)) & 0x80 == 0, "snap_v 0 after an empty RXN"
        return None
    lo, hi = await su.r(SNL), await su.r(SNH)
    assert hi & 0x80, "snap_v after an RXN that took an entry"
    return ((hi & 3) << 8 | lo), 1 + (v & 15)


async def spi_rx_setup(dut, answers, smp=1 | 0x20):
    su = Su(dut)
    await su.start()
    SCK, MOSI, MISO, CS = 2, 0, 1, 3
    await su.cfg([(PINS, pins(MOSI, MISO)), (PIN2, pin2(ckp=SCK)), (CLKC, clkc()), (DIVI, 2),
                  (SMP, smp), (LEN, LEN_PG2), (CTRL, ctrl(en=0))])
    su.drive(SCK, 0)
    await su.wait_clocks(2)
    slave = SpiSlave(su, 0, SCK, MOSI, MISO, answers)
    su.drive(CS, 0)
    slave.start()
    await su.w(CTRL, ctrl())
    await su.wait_clocks(2)
    su.drive(SCK, None)
    return su, slave


# RXN is on page 2, which ADV = 0 (Makefile.su SU_ADV0=1) does not have: skipped there
@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms", skip=bool(os.environ.get("SU_ADV0")))
async def test_rxn_batch_pop(dut):
    """RXN against a reference queue (the words sent): repeats 0, 1, 15 and 16 + spill read back
    by RXN alone; an RXD read and RXN mixed on one entry; an RXN of an empty FIFO answers
    empty and clears snap_v; an RX flush and a soft reset clear SNAP. Every case: the words
    unfolded from the reads equal the words sent, in order, FLAG over 0."""
    cases = {"r0": [0x41], "r1": [0x42] * 2, "r15": [0x43] * 16, "r16+spill": [0x44] * 18,
             "two runs": [0x45] * 5 + [0x46] * 4}
    out = {}
    for name, words in cases.items():
        su, slave = await spi_rx_setup(dut, words)
        for x in range(len(words)):
            await su.w(TXD, x)
        await su.idle()
        got = []
        if name == "two runs":                  # one RXD read inside the first entry, then RXN
            got.append(await su.r(RXD))
        while True:
            t = await rxn_take(su)
            if t is None:
                break
            got += [t[0]] * t[1]
        flags = await su.r(FLAG)
        slave.stop()
        out[name] = (got, flags)
        assert got == words and not flags & 0x04, (name, got, hex(flags))
    # flush and soft reset clear SNAP and empty the FIFO
    su, slave = await spi_rx_setup(dut, [0x47] * 3)
    for x in range(3):
        await su.w(TXD, x)
    await su.idle()
    await su.r(RXN)
    assert (await su.r(SNH)) & 0x80 and await su.r(SNL) == 0x47
    await su.w(CMD, 2)                         # RX flush
    assert (await su.r(SNH)) == 0 and await su.r(SNL) == 0 and (await su.r(RXN)) & 0x80
    for x in range(2):
        await su.w(TXD, x)
    await su.idle()
    await su.r(RXN)
    await su.clear()
    await su.w(LEN, LEN_PG2)
    assert (await su.r(SNH)) == 0 and (await su.r(RXN)) & 0x80
    slave.stop()
    dut._log.info("SU RXN: " + "; ".join(f"{k}: {len(g)} words FLAG {f:#04x}" for k, (g, f) in out.items())
                  + "; flush and clear empty SNAP PASS")


# RXN is on page 2, which ADV = 0 (Makefile.su SU_ADV0=1) does not have: skipped there
@cocotb.test(timeout_time=TIMEOUT_MS, timeout_unit="ms", skip=bool(os.environ.get("SU_ADV0")))
async def test_rxn_while_receiving(dut):
    """RXN while words keep arriving (merges into the entry an RXN may be taking, a full FIFO,
    equal and different values next to each other), mixed with RXD reads: the unfolded reads
    equal the reference queue of the words sent (no copy lost or doubled), FLAG over 0."""
    rnd = random.Random(2911)
    words = []
    while len(words) < 120:
        words += [rnd.choice((0x10, 0x20, 0x30))] * rnd.choice((1, 1, 2, 3, 5, 9))
    su, slave = await spi_rx_setup(dut, words)
    got, mode = [], 0
    for x in range(len(words)):
        await su.w(TXD, x)
        mode = (mode + 1) % 3
        if mode == 0:
            v = await su.r(RXD, nb=True)
            if v is not None:
                got.append(v)
        else:
            t = await rxn_take(su)
            if t is not None:
                got += [t[0]] * t[1]
    await su.idle()
    while True:
        t = await rxn_take(su)
        if t is None:
            break
        got += [t[0]] * t[1]
    flags = await su.r(FLAG)
    slave.stop()
    dut._log.info(f"SU RXN while receiving: sent {len(words)}, unfolded {len(got)}, FLAG {flags:#04x}")
    assert not flags & 0x04, f"over: the reader fell behind ({flags:#04x})"
    assert got == words, next(i for i in range(min(len(got), len(words))) if got[i] != words[i]) if got[:len(words)] != words[:len(got)] else (len(got), len(words))


@cocotb.test(timeout_time=TIMEOUT_MS * 2, timeout_unit="ms")
async def test_rx_count_full_pushpop(dut):
    """The count read (sel 23, B6b) around a push into the full RX FIFO in the clock of a pop,
    with the TX FIFO holding 2, 1 and 0 entries: with the FIFO full, per TX count one RXW
    entry receives 8 words (half-clock units, DIVI 3, 7-bit words: 21 clocks a word; the TXD
    words pushed behind it wait, so the TX count stays); per word a count read in the slot
    before, the RXD pop in the clock the word goes in when the hart slot falls on it (the words
    come on both clock phases; otherwise no pop, the word is dropped and the FIFO stays full)
    and a count read in the slot after.
    Every count read must equal the layout of docs/pblock.md for the RTL's rqc and tcnt of that
    clock, a full push and pop must be seen with each TX count, and the reads around them give
    RX 16 (not 0, not in the TX field). Then, with rpt, the RXN repeats field and the count
    differ: six equal words and two others are three entries, RXN gives repeats 5 (page 2),
    the count 3 before and 2 after it. Controls: the old 4-bit count read and an RXN that
    returns the occupancy both fail. Post-hoc harness fixes (2026-11-30, made while looking
    at the results): tcnt is sampled after the clock's update (it was read before, so the push
    loop never ended); the TX count is held by TXD words behind an RXW entry (with one TXD
    word per RX word the next TX entry leaves before the push, so 2 was impossible); a word
    whose clock misses the hart slot is not popped (the pop took the FIFO to 15, so the next
    push was not into a full FIFO). The judgement is unchanged."""
    su = Su(dut)
    await su.start()
    u = dut.dut
    SCK, MOSI, MISO, CS = 2, 0, 1, 3
    n = 200
    answers = [(0x29 * (i + 1)) & 0x7F for i in range(n)]
    await su.cfg([(PINS, pins(MOSI, MISO)), (PIN2, pin2(ckp=SCK)), (CLKC, clkc() | 0x02), (DIVI, 3),
                  (LEN, lens(7, 7)), (SMP, 1), (CTRL, ctrl(en=0))])
    su.drive(SCK, 0)
    await su.wait_clocks(2)
    slave = SpiSlave(su, 0, SCK, MOSI, MISO, answers)
    su.drive(CS, 0)
    slave.start()
    await su.w(CTRL, ctrl())
    await su.wait_clocks(2)
    su.drive(SCK, None)
    for x in range(RX_DEPTH):
        await su.w(TXD, x)
    await su.idle()

    def layout(q, t):
        return (q >> 4) << 6 | t << 4 | (q & 15)

    reads, hits = [], {0: 0, 1: 0, 2: 0}

    async def count_read(tag):
        await su.tick()
        d = su.dut
        d.rd.value, d.sel.value = 1, CMD
        await ReadOnly()
        v, q, t = int(d.rdata.value), int(u.rqc.value), int(u.tcnt.value)
        await RisingEdge(d.clk)
        d.rd.value = 0
        reads.append((tag, v, q, t))

    k = 0
    for target in (2, 1, 0):
        # one RXW entry clocks 8 words without taking a TX entry, so the TXD words pushed
        # behind it hold the TX count at target through all 8 RX pushes
        await su.w(RXW, 7)
        for x in range(target):
            await su.w(TXD, 0x40 + x)
        for w in range(8):
            await count_read(("before", k))
            # the word's stage 2 (rpush), then the clock of rp_v: pop in it when that clock
            # starts on the hart's (even) slot
            while True:
                await RisingEdge(u.clk)
                await ReadOnly()
                if int(u.rpush.value):
                    break
            await RisingEdge(u.clk)
            if su.clock_now() % 2 == 0:
                dut.rd.value, dut.sel.value = 1, RXD
                await ReadOnly()
                full_pp = int(u.rfull.value) and int(u.rpush_ok.value) and int(u.rpop_e.value)
                t_now = int(u.tcnt.value)
                await RisingEdge(u.clk)
                dut.rd.value = 0
                if full_pp:
                    hits[t_now] += 1
                    reads.append((("pushpop", k), None, RX_DEPTH, t_now))
            # otherwise no pop: the word is dropped (over) and the FIFO stays full
            await count_read(("after", k))
            k += 1
        await su.idle()                    # the TXD words go out, their RX words are dropped
    await su.idle()
    slave.stop()
    while await su.r(RXD, nb=True) is not None:
        pass
    await su.w(FLAG, 0x0F)
    bad = [r for r in reads if r[1] is not None and r[1] != layout(r[2], r[3])]
    around = [r for i, r in enumerate(reads) if r[1] is None
              for s in (reads[i - 1], reads[i + 1]) if s[1] is not None and counts(s[1]) != (RX_DEPTH, s[3])]
    dut._log.info(f"SU count at full push+pop (depth {RX_DEPTH}): full push+pop by TX count {hits}, "
                  f"{sum(r[1] is not None for r in reads)} count reads, around them "
                  + ", ".join(f"{hex(s[1])}" for i, r in enumerate(reads) if r[1] is None
                              for s in (reads[i - 1], reads[i + 1]))[:400])
    assert not bad, bad[:4]
    assert all(hits[t] for t in (0, 1, 2)), hits
    assert not around, around[:4]
    if os.environ.get("SU_ADV0"):
        return                                     # RXN is on page 2, not in ADV = 0
    words = [0x77] * 6 + [0x12, 0x34]
    su, slave = await spi_rx_setup(dut, words)
    for x in range(len(words)):
        await su.w(TXD, x)
    await su.idle()
    c0 = counts(await su.r(CMD))
    v = await su.r(RXN)
    c1 = counts(await su.r(CMD))
    slave.stop()
    dut._log.info(f"SU RXN repeats vs count: count {c0}, RXN {v:#04x} (repeats {v & 15}), count after {c1}")
    assert c0 == (3, 0) and v == 5 and c1 == (2, 0), (c0, hex(v), c1)
