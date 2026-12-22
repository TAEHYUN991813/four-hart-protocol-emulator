# SWD target / host 펌웨어를 ADIv5 사양서 기반의 독립 SWD 모델로 검증하고 최대 SWCLK을 재는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run: make -B COCOTB_TEST_MODULES=test_swd

The SWD models below are written from ARM IHI 0031G (ADIv5.0 to 5.2), not from the firmware:
  packet request / ACK / data phases and turnaround B4.1.1, B4.1.3, B4.2.1 to B4.2.5,
  bit order B4.1.5, even parity B4.1.6, target timing B4.3.1 (target samples and changes
  SWDIO on SWCLK rising edges), line reset B4.3.3, JTAG-to-SWD sequence 0xE79E B5.2.2,
  CTRL/STAT power bits B2.2.2, DPv1 register map B2.1.3.
Host timing (drive on the falling edge, sample at the end of the low phase) follows the
Arm DSTREAM probe description and CMSIS-DAP; it is not stated in IHI 0031G itself.
Results are printed as 'SWD ...' lines.
"""
import os
import re
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Edge, First, ReadOnly, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
from peasm import assemble  # noqa: E402

CLK_PS = 20000
SPI_HALF = 4
SWCLK, SWDIO = 0, 1
TARGET_FW = os.environ.get("SWD_TARGET_FW", os.path.join(HERE, "..", "firmware", "swd_target.pe"))
HOST_FW = os.environ.get("SWD_HOST_FW", os.path.join(HERE, "..", "firmware", "swd_host.pe"))

OK, WAIT, FAULT, NOACK = 0b001, 0b010, 0b100, 0b111  # B4.2, LSB first on the wire
DP_ABORT, DP_CTRLSTAT, DP_SELECT, DP_RDBUFF, DP_DPIDR = 0x0, 0x4, 0x8, 0xC, 0x0
CSYSPWRUPACK, CSYSPWRUPREQ, CDBGPWRUPACK, CDBGPWRUPREQ = 1 << 31, 1 << 30, 1 << 29, 1 << 28
TARGET_IDCODE = 0x1BA01477  # what swd_target.pe documents
JTAG_TO_SWD = 0xE79E  # B5.2.2, LSB first


def parity(v):
    return bin(v).count("1") & 1


def header(apndp, rnw, addr):
    """B4.2: Start, APnDP, RnW, A[2:3], Parity, Stop, Park."""
    a2, a3 = (addr >> 2) & 1, (addr >> 3) & 1
    return [1, apndp, rnw, a2, a3, parity(apndp << 3 | rnw << 2 | a2 << 1 | a3), 0, 1]


def lsb_bits(v, n):
    return [(v >> i) & 1 for i in range(n)]


def from_bits(bits):
    return sum(b << i for i, b in enumerate(bits))


# ---------------------------------------------------------------- bench
class Bench:
    def __init__(self, dut):
        self.dut = dut
        self.ui = 0b00000010
        self.oe = 0
        self.out = 0
        self.contention = []

    async def start(self):
        dut = self.dut
        cocotb.start_soon(Clock(dut.clk, CLK_PS, unit="ps").start())
        dut.ena.value = 1
        dut.ui_in.value = self.ui
        dut.ext_oe.value = 0
        dut.ext_out.value = 0
        dut.rst_n.value = 0
        await ClockCycles(dut.clk, 5)
        dut.rst_n.value = 1
        await ClockCycles(dut.clk, 5)
        cocotb.start_soon(self._watch())

    async def _watch(self):
        """Record any time both ends drive SWDIO (B4.1.3: turnaround prevents contention)."""
        dut = self.dut
        while True:
            await First(Edge(dut.uio_oe), Edge(dut.ext_oe))
            await ReadOnly()
            if (int(dut.uio_oe.value) >> SWDIO) & (int(dut.ext_oe.value) >> SWDIO) & 1:
                self.contention.append(get_sim_time("ns"))

    def gpi(self, n):
        self.ui = (self.ui & 0x07) | ((n & 0x1F) << 3)
        self.dut.ui_in.value = self.ui

    def drive(self, pin, level):
        mask = 1 << pin
        if level is None:
            self.oe &= ~mask
        else:
            self.oe |= mask
            self.out = (self.out & ~mask) | (mask if level else 0)
        self.dut.ext_oe.value = self.oe
        self.dut.ext_out.value = self.out

    def level(self, pin):
        return int(getattr(self.dut, f"p{pin}").value)

    async def _sck(self, level):
        self.ui = (self.ui & ~1) | level
        self.dut.ui_in.value = self.ui
        await ClockCycles(self.dut.clk, SPI_HALF)

    async def xfer(self, data):
        dut = self.dut
        self.ui &= ~2
        dut.ui_in.value = self.ui
        await ClockCycles(dut.clk, SPI_HALF)
        rx = []
        for byte in data:
            value = 0
            for bit in range(7, -1, -1):
                self.ui = (self.ui & ~4) | (4 if (byte >> bit) & 1 else 0)
                dut.ui_in.value = self.ui
                await ClockCycles(dut.clk, SPI_HALF)
                value = (value << 1) | (int(dut.uo_out.value) & 1)
                await self._sck(1)
                await self._sck(0)
            rx.append(value)
        self.ui |= 2
        dut.ui_in.value = self.ui
        await ClockCycles(dut.clk, SPI_HALF)
        return rx

    async def run_file(self, path):
        with open(path, encoding="utf8") as f:
            words, labels = assemble(f.read())
        await self.xfer([0x01, 0])
        await self.xfer([0x10, 0] + [x for w in words for x in (w >> 8, w & 0xFF)])
        await self.xfer([0x02, labels.get("hart1", 0)])
        await self.xfer([0x01, 4])
        await self.xfer([0x01, 1])
        return words

    async def recv(self, n, timeout_us=3000):
        got = []
        deadline = get_sim_time("us") + timeout_us
        while len(got) < n:
            assert get_sim_time("us") < deadline, f"timeout, got {[hex(x) for x in got]}"
            k = (await self.xfer([0x03, 0, 0, 0, 0]))[4] & 7
            if k:
                got += (await self.xfer([0x21] + [0] * k))[1:]
        return got


# ---------------------------------------------------------------- host model (drives the target)
class SwdHost:
    """SWD debugger on P0/P1. One cycle: SWCLK falls and SWDIO changes, half period,
    sample SWDIO, SWCLK rises (target samples / changes SWDIO), half period."""

    def __init__(self, b, freq_hz):
        self.b = b
        self.half_ps = round(1e12 / (2 * freq_hz))
        self.rises = []  # ps time of each SWCLK rise

    async def cycle(self, out):
        b = self.b
        b.drive(SWCLK, 0)
        b.drive(SWDIO, out)
        await Timer(self.half_ps, unit="ps")
        got = b.level(SWDIO)
        b.drive(SWCLK, 1)
        self.rises.append(get_sim_time("ps"))
        await Timer(self.half_ps, unit="ps")
        return got

    async def bits(self, bits):
        for v in bits:
            await self.cycle(v)

    async def line_reset(self, ones=56, idle=2):
        """B4.3.3: at least 50 cycles HIGH, then at least two idle cycles."""
        await self.bits([1] * ones + [0] * idle)

    async def jtag_to_swd(self):
        """B5.2.2: 50+ HIGH, 0xE79E LSB first, 50+ HIGH (line reset), idle."""
        await self.bits([1] * 56 + lsb_bits(JTAG_TO_SWD, 16))
        await self.line_reset()

    async def xact(self, apndp, rnw, addr, wdata=0, hdr=None, idle=2):
        """One operation. Returns (ack, rdata, rdata parity ok)."""
        await self.bits(hdr or header(apndp, rnw, addr))
        await self.cycle(None)  # Trn
        ack = from_bits([await self.cycle(None) for _ in range(3)])
        data, pok = None, None
        if ack == OK and rnw:
            bits = [await self.cycle(None) for _ in range(33)]
            data = from_bits(bits[:32])
            pok = bits[32] == parity(data)
            await self.cycle(None)  # Trn
        elif ack == OK:
            await self.cycle(None)  # Trn
            await self.bits(lsb_bits(wdata, 32) + [parity(wdata)])
        elif ack in (WAIT, FAULT):
            await self.cycle(None)  # Trn, no data phase (overrun detection off)
        else:
            await self.bits([None] * 34)  # back off a possible data phase (Table B4-6)
        await self.bits([0] * idle)
        return ack, data, pok

    async def read(self, apndp, addr):
        return await self.xact(apndp, 1, addr)

    async def write(self, apndp, addr, data):
        return (await self.xact(apndp, 0, addr, data))[0]


class DriveLog:
    """SWCLK rise -> target SWDIO drive change latency, in clocks."""

    def __init__(self, dut, host):
        self.dut, self.host, self.lat = dut, host, []
        cocotb.start_soon(self._run())

    async def _run(self):
        dut = self.dut
        last = None
        while True:
            await First(Edge(dut.uio_oe), Edge(dut.uio_out))
            await ReadOnly()
            oe = (int(dut.uio_oe.value) >> SWDIO) & 1
            v = (oe, (int(dut.uio_out.value) >> SWDIO) & 1 if oe else 0)
            if v != last and oe and self.host.rises:
                self.lat.append(round((get_sim_time("ps") - self.host.rises[-1]) / CLK_PS, 2))
            last = v


async def target_setup(dut):
    b = Bench(dut)
    await b.start()
    b.drive(SWCLK, 0)
    words = await b.run_file(TARGET_FW)
    dut._log.info(f"SWD target firmware {len(words)} words ({os.path.basename(TARGET_FW)})")
    await ClockCycles(dut.clk, 20)
    return b


async def session(h, log=None):
    """Connection and power-up as OpenOCD does it, plus FAULT checks. Returns error list."""
    err = []

    def check(what, got, want):
        if got != want:
            err.append(f"{what}: got {got} want {want}")

    await h.jtag_to_swd()
    ack, d, pok = await h.read(0, DP_DPIDR)
    check("DPIDR", (ack, hex(d or 0), pok), (OK, hex(TARGET_IDCODE), True))
    check("ABORT", await h.write(0, DP_ABORT, 0x1E), OK)
    check("SELECT", await h.write(0, DP_SELECT, 0), OK)
    ack, d, pok = await h.read(0, DP_CTRLSTAT)
    check("CTRL/STAT reset", (ack, d, pok), (OK, 0, True))
    for req in (CSYSPWRUPREQ | CDBGPWRUPREQ, CDBGPWRUPREQ, CSYSPWRUPREQ, 0):
        check("CTRL/STAT write", await h.write(0, DP_CTRLSTAT, req | 0x0F00_0F01), OK)
        ack, d, pok = await h.read(0, DP_CTRLSTAT)
        want = req | (CSYSPWRUPACK if req & CSYSPWRUPREQ else 0) | (CDBGPWRUPACK if req & CDBGPWRUPREQ else 0)
        check(f"CTRL/STAT after {req:#x}", (ack, hex(d or 0), pok), (OK, hex(want), True))
    ack, d, pok = await h.read(0, DP_RDBUFF)
    check("RDBUFF", (ack, d, pok), (OK, 0, True))
    check("AP read", (await h.read(1, 0xC))[0], FAULT)
    check("AP write", await h.write(1, 0x4, 0x12345678), FAULT)
    check("DP read 0x8", (await h.read(0, 0x8))[0], FAULT)
    check("DP write 0xC", await h.write(0, 0xC, 0), FAULT)
    ack, d, pok = await h.read(0, DP_DPIDR)
    check("DPIDR after FAULT", (ack, hex(d or 0), pok), (OK, hex(TARGET_IDCODE), True))
    return err


# ---------------------------------------------------------------- target tests
@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_swd_target_session(dut):
    """JTAG-to-SWD, DPIDR, OpenOCD-style power-up handshake, RDBUFF, FAULT on AP."""
    b = await target_setup(dut)
    h = SwdHost(b, 250e3)
    log = DriveLog(dut, h)
    err = await session(h)
    assert not err, err
    assert not b.contention, f"SWDIO contention at {b.contention[:5]} ns"
    dut._log.info(f"SWD target session PASS at 250 kHz, drive latency {min(log.lat)}..{max(log.lat)} clk "
                  f"after SWCLK rise ({len(log.lat)} edges)")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_swd_target_protocol_error(dut):
    """B4.2.5: bad parity / stop / park gets no reply; a valid header other than a DPIDR
    read in the protocol error state leads to lockout; a line reset recovers."""
    b = await target_setup(dut)
    h = SwdHost(b, 250e3)
    await h.jtag_to_swd()
    assert (await h.read(0, DP_DPIDR))[0] == OK
    good = header(0, 1, DP_DPIDR)
    for name, bad in (("parity", good[:5] + [1 - good[5]] + good[6:]),
                      ("stop", good[:6] + [1, 1]),
                      ("park", good[:7] + [0])):
        oe_before = len(b.contention)
        ack, _, _ = await h.xact(0, 1, 0, hdr=bad)
        assert ack == NOACK, f"bad {name}: ack {ack:03b}"
        ack, _, _ = await h.read(0, DP_CTRLSTAT)
        assert ack == NOACK, f"after bad {name}: CTRL/STAT read must get no reply, ack {ack:03b}"
        await h.line_reset()
        ack, d, pok = await h.read(0, DP_DPIDR)
        assert (ack, d, pok) == (OK, TARGET_IDCODE, True), f"recovery after bad {name}"
        assert len(b.contention) == oe_before
        dut._log.info(f"SWD bad {name}: no reply, lockout, line reset recovers")
    # A 50-cycle line reset that starts while the target waits for a header.
    assert (await h.write(0, DP_CTRLSTAT, CDBGPWRUPREQ)) == OK
    await h.line_reset(ones=50, idle=2)
    ack, d, pok = await h.read(0, DP_CTRLSTAT)
    assert (ack, d) == (OK, CDBGPWRUPREQ | CDBGPWRUPACK), "line reset must not clear CTRL/STAT"
    assert not b.contention
    dut._log.info("SWD protocol error / lockout / 50-cycle line reset PASS")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_swd_target_skew(dut):
    """Every target drive edge moves by N ticks (2N clocks)."""
    b = await target_setup(dut)
    h = SwdHost(b, 250e3)
    log = DriveLog(dut, h)
    await h.jtag_to_swd()
    base = None
    for n in (0, 1, 5, 17, 31):
        b.gpi(n)
        await h.bits([0] * 2)
        log.lat.clear()
        ack, d, pok = await h.read(0, DP_DPIDR)
        assert (ack, d, pok) == (OK, TARGET_IDCODE, True), f"N={n}: {ack} {d}"
        lat = list(log.lat)
        if base is None:
            base = lat
        shifts = sorted({round(x - y, 2) for x, y in zip(lat, base)})
        dut._log.info(f"SWD skew N={n}: drive latency {min(lat)}..{max(lat)} clk, shift {shifts}")
        # The hart polls SWCLK once per tick, so a single edge can also move by +-1 tick.
        assert len(lat) == len(base)
        assert abs(sum(lat) / len(lat) - sum(base) / len(base) - 2 * n) < 1.0, f"N={n}"
    b.gpi(0)


@cocotb.test(timeout_time=2000, timeout_unit="ms")
@no_late_at_end
async def test_swd_target_max_swclk(dut):
    """Highest SWCLK for which the full session passes at four clock phases (N = 0)."""
    b = await target_setup(dut)
    b.gpi(0)
    best = None
    for khz in (500, 750, 900, 925, 950, 1000, 1050, 1100, 1150, 1200, 1300, 1400, 1600, 1800, 2000):
        ok = True
        for k in range(4):
            await Timer(7300 * k + 1, unit="ps")
            h = SwdHost(b, khz * 1e3)
            err = await session(h)
            if err or b.contention:
                ok = False
                dut._log.info(f"SWD {khz} kHz phase {k}: {err[:2]} contention {len(b.contention)}")
                break
        dut._log.info(f"SWD target SWCLK {khz} kHz {'pass' if ok else 'FAIL'}")
        if not ok:
            break
        best = khz
    dut._log.info(f"SWD target max SWCLK {best} kHz (N = 0)")
    assert best is not None and best >= 500


# ---------------------------------------------------------------- target model (answers the host fw)
MODEL_IDCODE = 0x0BB11477  # odd parity, different from the target firmware's value


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_swd_host(dut):
    b = Bench(dut)
    await b.start()
    seen, events = [], []

    clk = []  # every SWCLK edge, in clocks

    async def rise():
        await RisingEdge(dut.p0)
        seen.append(b.level(SWDIO))

    async def swclk():
        while True:
            await Edge(dut.p0)
            clk.append(round(get_sim_time("ps") / CLK_PS))

    async def target():
        """SW-DP model: sample on rising edges, drive changes on rising edges (B4.3.1)."""
        while True:
            await rise()
            s = "".join(map(str, seen))
            if s.endswith("10100101") and re.search(r"1{50,}0{2,}10100101$", s):
                break
        await rise()  # R9: Trn, then ACK[0]
        events.append("hdr")
        out = [1, 0, 0] + lsb_bits(MODEL_IDCODE, 32) + [parity(MODEL_IDCODE)]
        for i, v in enumerate(out):
            if i:
                await rise()
            b.drive(SWDIO, v)
        await rise()  # R45: release
        b.drive(SWDIO, None)
        events.append("done")
        while True:
            await rise()

    cocotb.start_soon(target())
    cocotb.start_soon(swclk())
    words = await b.run_file(HOST_FW)
    dut._log.info(f"SWD host firmware {len(words)} words ({os.path.basename(HOST_FW)})")
    got = await b.recv(5)
    await ClockCycles(dut.clk, 200)
    s = "".join(map(str, seen))
    e79e = "".join(map(str, lsb_bits(JTAG_TO_SWD, 16)))
    m = re.search(r"1{50,}" + e79e + r"(1{50,})(0{2,})10100101", s)
    assert m, f"no line reset / JTAG-to-SWD / line reset / idle / DPIDR header: {s}"
    assert events == ["hdr", "done"], events
    tail = s[m.end():]
    # R9 Trn, R10-R12 ACK, R13-R44 data, R45 parity, R46 Trn, then the host drives idle (0).
    assert tail[38:40] == "00", f"after data phase: {tail}"
    value = sum(v << (8 * i) for i, v in enumerate(got[:4]))
    ack, par = got[4] & 7, (got[4] >> 3) & 1
    dut._log.info(f"SWD host read DPIDR {value:#010x} ACK {ack:03b} parity {par}; "
                  f"reset {len(m.group(1))} ones, idle {len(m.group(2))}")
    assert value == MODEL_IDCODE and ack == OK and par == parity(MODEL_IDCODE)
    assert not b.contention, f"SWDIO contention at {b.contention[:5]} ns"
    # Bit width to the clock: the session runs without a stall, so every SWCLK phase from
    # the first edge to the last is HALF ticks, also where reads and writes meet.
    with open(HOST_FW, encoding="utf8") as f:
        half = int(re.search(r"^\.equ\s+HALF,\s*(\d+)", f.read(), re.M).group(1))
    phases = sorted({t2 - t1 for t1, t2 in zip(clk, clk[1:])})
    dut._log.info(f"SWD host SWCLK: {len(clk)} edges, phases {phases} clocks")
    assert phases == [2 * half], f"SWCLK phases {phases} clocks, want {2 * half}"
