# SWD 일반화 펌웨어(swd_host_gen, swd_target_gen)를 ADIv5 사양 기반 독립 SWD 모델로 검증하고 최대 SWCLK을 재는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run (from a private run directory, see test/README.md):
  make -B -f <test>/Makefile PWD=<test> SIM_BUILD=<dir>/build COCOTB_TEST_MODULES=test_swd_gen

Models, written from ARM IHI 0031G (ADIv5.0 to 5.2), not from the firmware:
  SwdHost (imported from test_swd) and Host here: the debugger side of B4.1 / B4.2
  (packet request with parity, turnaround, ACK, data with parity, back-off of Table B4-6).
  TargetModel: an SW-DP on the wire. Samples and drives SWDIO on SWCLK rising edges
  (B4.3.1), line reset 50 HIGH + idle (B4.3.3), protocol errors (B4.2.5), ACK OK, WAIT,
  FAULT and no reply on demand, RDATA parity (optionally wrong), WDATA parity check.
  DapModel: the register behaviour expected from a DPv1 SW-DP with a MEM-AP: FAULT while a
  sticky flag is set except DPIDR / CTRL/STAT reads and ABORT writes (B4.2.4), WDATA parity
  error discards the write and sets WDATAERR (B4.1.6), ABORT.WDERRCLR (B2.2.1), CTRL/STAT
  power-up ACK bits (B2.2.2), posted AP reads and RDBUFF (Table B4-4, B2.2.7), RESEND
  (B2.2.8), MEM-AP CSW / TAR / DRW with TAR auto-increment (C2.2.2, C2.6), Size fixed to
  word for an APB2/3 MEM-AP (E1), IDR (C1.3.2). Where the spec leaves a choice open, the
  model takes the one docs/swd.md lists for swd_target_gen.pe (flag `gen`).
Results are printed as 'SWDG ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, First, ReadOnly, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import late_on_purpose, no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402
from test_swd import (CLK_PS, FAULT, JTAG_TO_SWD, NOACK, OK, SWCLK, SWDIO, WAIT,  # noqa: E402
                      DriveLog, SwdHost, from_bits, header, lsb_bits, parity)

FW = os.path.join(HERE, "..", "firmware")
TARGET_FW = os.environ.get("SWDG_TARGET_FW", os.path.join(FW, "swd_target_gen.pe"))
HOST_FW = os.environ.get("SWDG_HOST_FW", os.path.join(FW, "swd_host_gen.pe"))

# DP / MEM-AP register addresses (B2.1.3, C2.5)
DP_ABORT = DP_DPIDR = 0x0
DP_CTRLSTAT, DP_SELECT, DP_RESEND, DP_RDBUFF = 0x4, 0x8, 0x8, 0xC
CSW, TAR, TAR_HI, DRW = 0x00, 0x04, 0x08, 0x0C
CFG, BASE, IDR = 0xF4, 0xF8, 0xFC
CSYSPWRUPREQ, CDBGPWRUPREQ = 1 << 30, 1 << 28
WDATAERR = 1 << 7
WDERRCLR = 1 << 3
MEM_BYTES = 64
DATA_W, DATA_R, FRAME_W, CAP_R = 0x12, 0x13, 0x40, 0x32
T_IDR, T_PERR = 0x0C, 0x19  # target setting, protocol error count
H_HALF, H_RETRY, H_IDLE = 0x00, 0x02, 0x03  # host settings


def le32(v):
    return [(v >> (8 * i)) & 0xFF for i in range(4)]


# ---------------------------------------------------------------- register model
class DapModel:
    """Expected DP + MEM-AP behaviour. gen=True: the choices of swd_target_gen.pe
    (RESEND is a protocol error, SELECT.APSEL and DPBANKSEL not decoded, APBANKSEL[0]
    picks bank 0 or 0xF, TAR increments in bits 7:0, 64-byte memory at TAR[5:2])."""

    def __init__(self, dpidr, mem, gen=True):
        self.gen = gen
        self.dpidr = dpidr
        self.mem = list(mem)
        self.wdataerr = False
        self.pwr = 0
        self.bank = 0
        self.rdbuff = 0
        self.resend = 0
        self.locked = False
        self.csw = 0x42  # Size = word, DeviceEn
        self.tar = 0
        self.tar_hi = 0
        self.cfg, self.base, self.idr = 2, 2, 0x04770002

    def ctrlstat(self):
        req = self.pwr & (CSYSPWRUPREQ | CDBGPWRUPREQ)
        return req | (req << 1) | (WDATAERR if self.wdataerr else 0)

    def ack(self, apndp, rnw, a):
        if apndp == 0 and ((rnw and a in (DP_DPIDR, DP_CTRLSTAT)) or (not rnw and a == DP_ABORT)):
            return OK  # B4.2.4
        return FAULT if self.wdataerr else OK

    def _word(self):
        i = self.tar & 0x3C
        return i, sum(self.mem[i + k] << (8 * k) for k in range(4))

    def _inc(self):
        if (self.csw >> 4) & 3 == 1:  # AddrInc = increment single (C2.2.2)
            self.tar = (self.tar & ~0xFF) | ((self.tar + 4) & 0xFF) if self.gen else self.tar + 4

    def ap_read(self, a):
        reg = (self.bank << 4) | a
        if reg == CSW:
            return self.csw
        if reg == TAR:
            return self.tar
        if reg == TAR_HI:
            return self.tar_hi
        if reg == DRW:
            v = self._word()[1]
            self._inc()
            return v
        return {CFG: self.cfg, BASE: self.base, IDR: self.idr}.get(reg, 0)

    def ap_write(self, a, d):
        reg = (self.bank << 4) | a
        if reg == CSW:  # Size and DeviceEn read-only, AddrInc 00 or 01
            self.csw = (d & 0xFFFFFF00) | 0x42 | (d & 0x10)
        elif reg == TAR:
            self.tar = d
        elif reg == TAR_HI:
            self.tar_hi = d
        elif reg == DRW:
            i = self._word()[0]
            self.mem[i:i + 4] = le32(d)
            self._inc()

    def read(self, apndp, a):
        """(ACK, data) of a read request. NOACK: protocol error, lockout follows."""
        if self.locked:
            return NOACK, None
        if self.gen and apndp == 0 and a == DP_RESEND:
            self.locked = True
            return NOACK, None
        ack = self.ack(apndp, 1, a)
        if ack != OK:
            return ack, None
        if apndp:
            prev, self.rdbuff = self.rdbuff, self.ap_read(a)
            self.resend = prev
            return OK, prev
        if a == DP_DPIDR:
            return OK, self.dpidr
        if a == DP_CTRLSTAT:
            return OK, self.ctrlstat()
        if a == DP_RESEND:
            return OK, self.resend
        self.resend = self.rdbuff
        return OK, self.rdbuff

    def write(self, apndp, a, d, par_ok=True):
        if self.locked:
            return NOACK
        ack = self.ack(apndp, 0, a)
        if ack != OK:
            return ack
        if not par_ok:  # B4.1.6: discarded, WDATAERR
            self.wdataerr = True
            return OK
        if apndp:
            self.ap_write(a, d)
        elif a == DP_ABORT:
            if d & WDERRCLR:
                self.wdataerr = False
        elif a == DP_CTRLSTAT:
            self.pwr = d
        elif a == DP_SELECT:
            self.bank = (d >> 4) & (1 if self.gen else 0xF)
            if not self.gen and self.bank not in (0, 0xF):
                self.bank = 0x10  # nothing implemented there
            if self.bank == 1:
                self.bank = 0xF
        return OK

    def line_reset(self):
        self.locked = False


# ---------------------------------------------------------------- host model (drives the target)
class Host(SwdHost):
    """SwdHost from test_swd with a WDATA parity flip for the WDATAERR tests."""

    async def xact(self, apndp, rnw, addr, wdata=0, hdr=None, idle=2, wpar_flip=0):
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
            await self.bits(lsb_bits(wdata, 32) + [parity(wdata) ^ wpar_flip])
        elif ack in (WAIT, FAULT):
            await self.cycle(None)  # Trn, no data phase
        else:
            await self.bits([None] * 34)  # back off a possible data phase (Table B4-6)
        await self.bits([0] * idle)
        return ack, data, pok


def watch_contention(b):
    """Record any time the chip and the test drive SWDIO together."""
    b.contention = []

    async def run():
        dut = b.dut
        while True:
            await First(Edge(dut.uio_oe), Edge(dut.ext_oe))
            await ReadOnly()
            if (int(dut.uio_oe.value) >> SWDIO) & (int(dut.ext_oe.value) >> SWDIO) & 1:
                b.contention.append(get_sim_time("ns"))

    cocotb.start_soon(run())


def set_gpi(b, n):
    b.ui = (b.ui & 0x07) | ((n & 0x1F) << 3)
    b.dut.ui_in.value = b.ui


class Checker:
    """Runs one request on the wire and on the model, records mismatches."""

    def __init__(self, h, m):
        self.h, self.m, self.err, self.n = h, m, [], 0

    async def rd(self, apndp, a, idle=2, what=""):
        want = self.m.read(apndp, a)
        ack, d, pok = await self.h.xact(apndp, 1, a, idle=idle)
        got = (ack, d if ack == OK else None)
        if got != want or (ack == OK and not pok):
            self.err.append(f"{what or 'read'} {'AP' if apndp else 'DP'} {a:#04x}: got {ack} "
                            f"{d if d is None else hex(d)} parity ok {pok}, want {want[0]} "
                            f"{want[1] if want[1] is None else hex(want[1])}")
        self.n += 1
        return d

    async def wr(self, apndp, a, d, idle=2, bad=0, what=""):
        want = self.m.write(apndp, a, d, not bad)
        ack = (await self.h.xact(apndp, 0, a, d, idle=idle, wpar_flip=bad))[0]
        if ack != want:
            self.err.append(f"{what or 'write'} {'AP' if apndp else 'DP'} {a:#04x}={d:#x}: "
                            f"got {ack} want {want}")
        self.n += 1

    async def line_reset(self):
        await self.h.line_reset()
        self.m.line_reset()


# ---------------------------------------------------------------- target firmware tests
async def bench(dut):
    b = Bench(dut)
    await b.start()
    watch_contention(b)
    return b


async def target_setup(b, dpidr=0x0BB11477, mem=None, n=0, path=TARGET_FW):
    """Load the target firmware with its settings and memory, start it. Returns the model."""
    dut = b.dut
    set_gpi(b, n)
    b.drive(SWCLK, 0)
    b.drive(SWDIO, None)
    with open(path, encoding="utf8") as f:
        words, _ = assemble(f.read())
    mem = list(mem if mem is not None else random.Random(7).randbytes(MEM_BYTES))
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([DATA_W, T_IDR] + le32(dpidr))
    pairs = []
    for k in range(0, MEM_BYTES, 2):
        pairs += [mem[k], mem[k + 1]]
    await b.xfer([FRAME_W, 0x20] + pairs)  # frame buffer bytes 0x40.. = ld/st 0x60..
    await b.xfer([0x02, 0])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    await ClockCycles(dut.clk, 200)
    dut._log.info(f"SWDG target firmware {len(words)} words ({os.path.basename(path)})")
    return DapModel(dpidr, mem)


async def target_mem(b):
    r = await b.xfer([CAP_R, 0x20] + [0] * MEM_BYTES)
    return r[2:2 + MEM_BYTES]


async def session(h, m, idle=2):
    """Connection, power-up, AP identification and memory access as a debugger does it,
    plus the WDATAERR path. Every request is checked against the model."""
    c = Checker(h, m)
    await h.jtag_to_swd()
    m.line_reset()
    await c.rd(0, DP_DPIDR, idle)
    await c.wr(0, DP_ABORT, 0x1E, idle)
    await c.wr(0, DP_SELECT, 0, idle)
    await c.rd(0, DP_CTRLSTAT, idle)
    await c.wr(0, DP_CTRLSTAT, CSYSPWRUPREQ | CDBGPWRUPREQ, idle)
    await c.rd(0, DP_CTRLSTAT, idle)
    await c.wr(0, DP_SELECT, 0xF0, idle)  # bank 0xF
    for a in (IDR & 0xC, CFG & 0xC, BASE & 0xC, 0x0):
        await c.rd(1, a, idle, "AP bank F")
    await c.rd(0, DP_RDBUFF, idle)
    await c.wr(1, IDR & 0xC, 0x12345678, idle, what="read-only IDR")
    await c.wr(0, DP_SELECT, 0, idle)
    await c.wr(1, CSW, 0xA2000012, idle)  # AddrInc single
    await c.rd(1, CSW, idle)
    await c.wr(1, TAR, 0x20000010, idle)
    for k in range(3):
        await c.wr(1, DRW, 0x11223344 * (k + 1) & 0xFFFFFFFF, idle)
    await c.wr(1, TAR, 0x20000008, idle)
    for _ in range(5):
        await c.rd(1, DRW, idle)  # posted: each reply is the previous read
    await c.rd(0, DP_RDBUFF, idle)
    await c.rd(1, TAR, idle)
    await c.rd(0, DP_RDBUFF, idle)
    await c.wr(1, CSW, 0x23000002, idle)  # AddrInc off
    await c.wr(1, DRW, 0xCAFEF00D, idle)
    await c.rd(1, DRW, idle)
    await c.rd(1, TAR_HI, idle)
    await c.wr(0, 0xC, 0xFFFFFFFF, idle)  # reserved: ignored
    await c.wr(1, DRW, 0x0BADF00D, idle, bad=1)  # parity error: discarded, WDATAERR
    await c.rd(0, DP_CTRLSTAT, idle)
    await c.rd(1, DRW, idle)  # FAULT
    await c.wr(0, DP_SELECT, 0xF0, idle)  # FAULT
    await c.rd(0, DP_DPIDR, idle)  # never FAULT
    await c.wr(0, DP_ABORT, WDERRCLR, idle)
    await c.rd(0, DP_CTRLSTAT, idle)
    await c.rd(1, DRW, idle)
    await c.rd(0, DP_RDBUFF, idle)
    await c.wr(0, DP_ABORT, 0x1E, idle, bad=1)  # a bad ABORT write sets WDATAERR too
    await c.rd(0, DP_CTRLSTAT, idle)
    await c.wr(0, DP_ABORT, WDERRCLR, idle)
    await c.rd(0, DP_CTRLSTAT, idle)
    return c


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_swdg_target_session(dut):
    """Debugger session against the target firmware at 500 kHz, idle 2 and 0, two DPIDR
    values (even and odd parity); memory checked at the end."""
    b = await bench(dut)
    for dpidr, khz, idle in ((0x0BB11477, 500, 2), (0x2BA01477, 800, 0)):
        m = await target_setup(b, dpidr)
        h = Host(b, khz * 1e3)
        c = await session(h, m, idle)
        mem = await target_mem(b)
        assert not c.err, c.err[:6]
        assert mem == m.mem, f"memory {mem} want {m.mem}"
        assert not b.contention, f"SWDIO contention at {b.contention[:5]} ns"
        dut._log.info(f"SWDG target session PASS DPIDR {dpidr:#010x} {khz} kHz idle {idle}: "
                      f"{c.n} requests, memory matches")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_swdg_target_random(dut):
    """Random DP / AP requests (some with a bad WDATA parity) against the model, with
    random idle counts, at two speeds and two response delays N."""
    b = await bench(dut)
    for seed, khz, n in ((1, 700, 0), (2, 400, 9)):
        rng = random.Random(seed)
        m = await target_setup(b, rng.getrandbits(32) | 1, n=n)
        h = Host(b, khz * 1e3)
        c = Checker(h, m)
        await h.jtag_to_swd()
        m.line_reset()
        await c.rd(0, DP_DPIDR)
        ops = 0
        while ops < 160:
            idle = rng.choice((0, 0, 1, 2, 5))
            r = rng.random()
            if r < 0.30:
                await c.rd(1, rng.choice((CSW, TAR, TAR_HI, DRW, DRW, DRW)), idle)
            elif r < 0.55:
                a = rng.choice((CSW, TAR, TAR_HI, DRW, DRW))
                d = rng.getrandbits(32)
                if a == TAR:
                    d &= 0xFFFFFF7C if rng.random() < 0.8 else 0xFFFFFFFF
                await c.wr(1, a, d, idle, bad=int(rng.random() < 0.06))
            elif r < 0.62:
                await c.wr(0, DP_SELECT, rng.choice((0, 0xF0, 0x10, 0x01000000)), idle)
            elif r < 0.70:
                await c.rd(0, DP_RDBUFF, idle)
            elif r < 0.78:
                await c.rd(0, DP_CTRLSTAT, idle)
            elif r < 0.84:
                await c.wr(0, DP_ABORT, rng.choice((WDERRCLR, 0x1E, 0, 1)), idle,
                           bad=int(rng.random() < 0.1))
            elif r < 0.90:
                await c.wr(0, DP_CTRLSTAT, rng.getrandbits(32), idle)
            elif r < 0.94:
                await c.rd(0, DP_DPIDR, idle)
            else:
                await c.wr(0, 0xC, rng.getrandbits(32), idle)
            ops += 1
        mem = await target_mem(b)
        assert not c.err, c.err[:6]
        assert mem == m.mem, "memory differs from the model"
        assert not b.contention, f"SWDIO contention at {b.contention[:5]} ns"
        dut._log.info(f"SWDG target random seed {seed} {khz} kHz N={n}: {c.n} requests PASS")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_swdg_target_protocol_error(dut):
    """B4.2.5: bad parity, stop or park and a RESEND read get no reply, then lockout; a
    line reset recovers and keeps CTRL/STAT; a line reset that starts while the target
    waits for a header also works. The protocol error count at 0x19 counts each one (the
    0xE79E bits of JTAG-to-SWD and the start of a reset while idle are protocol errors)."""
    b = await bench(dut)
    m = await target_setup(b)
    h = Host(b, 500e3)
    c = Checker(h, m)
    await h.jtag_to_swd()
    await c.rd(0, DP_DPIDR)
    await c.wr(0, DP_CTRLSTAT, CDBGPWRUPREQ)
    good = header(0, 1, DP_DPIDR)
    for name, bad in (("parity", good[:5] + [1 - good[5]] + good[6:]),
                      ("stop", good[:6] + [1, 1]), ("park", good[:7] + [0]),
                      ("RESEND", header(0, 1, DP_RESEND))):
        ack = (await h.xact(0, 1, 0, hdr=bad))[0]
        assert ack == NOACK, f"{name}: ack {ack:03b}"
        ack = (await h.xact(0, 1, DP_CTRLSTAT))[0]
        assert ack == NOACK, f"after {name}: lockout expected, ack {ack:03b}"
        await c.line_reset()
        await c.rd(0, DP_CTRLSTAT, what=f"after {name}")
        dut._log.info(f"SWDG target bad {name}: no reply, lockout, line reset recovers")
    await h.line_reset(ones=50, idle=2)
    await c.rd(0, DP_CTRLSTAT, what="after a 50-cycle reset")
    perr = (await b.xfer([DATA_R, T_PERR, 0]))[2]
    dut._log.info(f"SWDG target protocol error count {perr} (want 6)")
    assert perr == 6, perr
    assert not c.err, c.err
    assert not b.contention


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_swdg_target_skew(dut):
    """Drive timing kept from swd_target.pe: the same harness measures SWCLK rise to SWDIO
    change for every edge of a DPIDR read (same DPIDR value) with swd_target.pe and with
    swd_target_gen.pe; the lists must be equal for N = 0, 1, 5, 17, 31, and N must move
    every edge of an AP read by 2N clocks."""
    b = await bench(dut)
    lat = {}
    for fw in (os.path.join(FW, "swd_target.pe"), TARGET_FW):
        await target_setup(b, 0x1BA01477, path=fw)
        h = Host(b, 250e3)
        log = DriveLog(dut, h)
        await h.jtag_to_swd()
        gen = fw == TARGET_FW
        if gen:
            await h.read(1, DRW)  # posted: later AP reads return the same word
        for n in (0, 1, 5, 17, 31):
            set_gpi(b, n)
            await h.bits([0] * 2)
            log.lat.clear()
            ack, d, pok = await h.read(0, DP_DPIDR)
            assert (ack, d, pok) == (OK, 0x1BA01477, True), (n, ack, d)
            lat[fw, n] = list(log.lat)
            if gen:
                log.lat.clear()
                ack, d, pok = await h.read(1, DRW)
                assert ack == OK and pok
                lat["ap", n] = list(log.lat)
        set_gpi(b, 0)
        log.lat.clear()
    old = os.path.join(FW, "swd_target.pe")
    for n in (0, 1, 5, 17, 31):
        a, g = lat[old, n], lat[TARGET_FW, n]
        assert a == g, f"N={n}: swd_target.pe {a} gen {g}"
        ap = lat["ap", n]
        shift = sum(ap) / len(ap) - sum(lat["ap", 0]) / len(lat["ap", 0])
        dut._log.info(f"SWDG skew N={n}: DPIDR read drive latency {min(g)}..{max(g)} clk on "
                      f"{len(g)} edges, equal to swd_target.pe; AP read mean shift {shift:.2f} clk")
        assert abs(shift - 2 * n) < 1.0, f"N={n}"
    assert not b.contention


async def target_sweep(b, idle, steps):
    """The target and the model keep their state from one session to the next."""
    dut = b.dut
    m = await target_setup(b)
    best = None
    for khz in steps:
        ok = True
        for k in range(4):
            await Timer(7300 * k + 1, unit="ps")
            h = Host(b, khz * 1e3)
            c = await session(h, m, idle)
            if c.err or b.contention:
                ok = False
                dut._log.info(f"SWDG {khz} kHz idle {idle} phase {k}: {c.err[:2]} "
                              f"contention {len(b.contention)}")
                break
        dut._log.info(f"SWDG target SWCLK {khz} kHz idle {idle} {'pass' if ok else 'FAIL'}")
        if not ok:
            break
        best = khz
    return best


@cocotb.test(timeout_time=3000, timeout_unit="ms")
@no_late_at_end
async def test_swdg_target_max_swclk(dut):
    """Highest SWCLK for which the whole session passes at four clock phases (N = 0),
    with two idle cycles and with none (back-to-back requests)."""
    steps = (900, 1000, 1050, 1100, 1150, 1200, 1250, 1300, 1350, 1400, 1500)
    b = await bench(dut)
    res = {idle: await target_sweep(b, idle, steps) for idle in (2, 0)}
    dut._log.info(f"SWDG target max SWCLK: idle 2 -> {res[2]} kHz, idle 0 -> {res[0]} kHz (N = 0)")
    assert res[0] and res[2] and min(res.values()) >= 900


# ---------------------------------------------------------------- target model (answers the host fw)
class TargetModel:
    """SW-DP on the wire for the host firmware: samples and drives SWDIO on SWCLK rising
    edges (B4.3.1). script: ACKs forced for the next requests (WAIT, FAULT, NOACK);
    bad_rpar: number of OK reads to send with a wrong RDATA parity."""

    def __init__(self, b):
        self.b = b
        self.reset_state(None)
        cocotb.start_soon(self.run())

    def reset_state(self, dap, delay_ns=0):
        self.dap, self.delay_ns = dap, delay_ns
        self.script, self.bad_rpar = [], 0
        self.reqs, self.events, self.wpar_err = [], [], 0
        self.rises = []
        self.bits = []

    async def rise(self):
        await RisingEdge(self.b.dut.p0)
        self.rises.append(get_sim_time("ps"))
        v = self.b.level(SWDIO)
        self.bits.append(v)
        return v

    async def drive(self, v):
        if self.delay_ns:
            await Timer(self.delay_ns, unit="ns")
        self.b.drive(SWDIO, v)

    async def run(self):
        ones = 0
        while True:
            # Reset state: 50 or more HIGH, then a LOW (B4.3.3).
            while True:
                v = await self.rise()
                if v:
                    ones += 1
                elif ones >= 50:
                    break
                else:
                    ones = 0
            self.events.append(("reset", len(self.bits)))
            ones = await self.session()

    async def session(self):
        """Returns the number of trailing ones when a protocol error ends the session."""
        while True:
            v = await self.rise()
            if not v:
                continue
            hdr = [1] + [await self.rise() for _ in range(7)]
            apndp, rnw, a2, a3, par, stop, park = hdr[1:]
            a = a2 << 2 | a3 << 3
            if par != parity(apndp << 3 | rnw << 2 | a2 << 1 | a3) or stop or not park:
                self.events.append(("protocol error", len(self.bits), hdr))
                return sum(1 for _ in range(8) if all(hdr))  # an 8-one header counts toward a reset
            if self.script:
                ack = self.script.pop(0)
            elif rnw:
                ack = self.dap.ack(apndp, 1, a)
            else:
                ack = self.dap.ack(apndp, 0, a)
            self.reqs.append((apndp, rnw, a, ack, len(self.bits)))
            if ack == NOACK:
                self.events.append(("no reply", len(self.bits)))
                return 0
            v = await self.rise()  # R9: the turnaround ends, ACK[0]
            for i, bit in enumerate(lsb_bits(ack, 3)):
                if i:
                    await self.rise()
                await self.drive(bit)
            await self.rise()  # R12
            if ack == OK and rnw:
                d = self.dap.read(apndp, a)[1]
                out = lsb_bits(d, 32) + [parity(d) ^ (1 if self.bad_rpar else 0)]
                self.bad_rpar = max(0, self.bad_rpar - 1)
                for i, bit in enumerate(out):
                    if i:
                        await self.rise()
                    await self.drive(bit)
                await self.rise()  # R45: release
                self.b.drive(SWDIO, None)
                await self.rise()  # R46: turnaround, not sampled
            elif ack == OK:
                self.b.drive(SWDIO, None)
                await self.rise()  # R13: turnaround
                bits = [await self.rise() for _ in range(33)]
                d = from_bits(bits[:32])
                pok = bits[32] == parity(d)
                self.wpar_err += not pok
                self.dap.write(apndp, a, d, pok)
                self.reqs[-1] += (d,)
            else:
                self.b.drive(SWDIO, None)
                await self.rise()  # R13: turnaround


async def host_bench(dut):
    b = await bench(dut)
    return b, TargetModel(b)


async def host_setup(b, t, half=0, retry=0, idle=0, dpidr=0x6BA02477, delay_ns=0, mem=None):
    """Load the host firmware with its settings; fresh target model state."""
    dut = b.dut
    await b.xfer([0x01, 0])
    b.drive(SWDIO, None)
    t.reset_state(DapModel(dpidr, mem or random.Random(3).randbytes(MEM_BYTES), gen=False), delay_ns)
    with open(HOST_FW, encoding="utf8") as f:
        words, _ = assemble(f.read())
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([DATA_W, H_HALF, half & 0xFF, half >> 8, retry, idle])
    await b.xfer([0x02, 0])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    dut._log.info(f"SWDG host firmware {len(words)} words ({os.path.basename(HOST_FW)})")


def cmd(apndp, rnw, a):
    return apndp | rnw << 1 | ((a >> 2) & 1) << 2 | ((a >> 3) & 1) << 3


async def host_read(b, apndp, a):
    await b.send([cmd(apndp, 1, a)])
    r = await b.recv(5, timeout_ms=60)
    return sum(v << (8 * i) for i, v in enumerate(r[:4])), r[4]


async def host_write(b, apndp, a, d):
    await b.send([cmd(apndp, 0, a)] + le32(d))
    return (await b.recv(1, timeout_ms=60))[0]


def st(ack, perr=0, waits=0):
    return ack | perr << 3 | min(waits, 15) << 4


async def host_connect(b, t):
    await b.send([0x11])  # JTAG-to-SWD and line reset
    assert (await b.recv(1, timeout_ms=60)) == [0]
    v, s = await host_read(b, 0, DP_DPIDR)
    assert (v, s) == (t.dap.dpidr, st(OK)), (hex(v), hex(s))


@cocotb.test(timeout_time=200, timeout_unit="ms")
# swd_host_gen.pe works between the bits, so its late flag is always set and says nothing (docs/swd.md)
@late_on_purpose
async def test_swdg_host_transfers(dut):
    """DP and AP reads and writes ordered through the FIFO, checked against the target
    model: values, ACK status, wire-level header / parity / turnaround (the model rejects
    any error), idle cycles from the settings, JTAG-to-SWD sequence on the wire."""
    b, t = await host_bench(dut)
    for half, idle, delay in ((0, 0, 0), (7, 3, 20)):
        await host_setup(b, t, half=half, idle=idle, delay_ns=delay)
        await host_connect(b, t)
        ev0 = len(t.events)  # the 0xE79E bits after the first line reset are a bad header
        s = "".join(map(str, t.bits))
        e79e = "".join(map(str, lsb_bits(JTAG_TO_SWD, 16)))
        assert "1" * 50 + e79e + "1" * 50 in s, "JTAG-to-SWD sequence"
        m = DapModel(t.dap.dpidr, t.dap.mem, gen=False)  # what the debugger expects
        for apndp, a, d in ((0, DP_ABORT, 0x1E), (0, DP_SELECT, 0), (0, DP_CTRLSTAT, CDBGPWRUPREQ),
                            (1, CSW, 0x23000012), (1, TAR, 0x10), (1, DRW, 0xDEADBEEF),
                            (1, DRW, 0x00000001), (1, DRW, 0x80000000), (0, DP_SELECT, 0xF0)):
            want = m.write(apndp, a, d)
            got = await host_write(b, apndp, a, d)
            assert got == st(want), f"write {apndp} {a:#x}: status {got:#x}"
        for apndp, a in ((0, DP_CTRLSTAT), (1, IDR & 0xC), (1, CFG & 0xC), (0, DP_RDBUFF),
                         (0, DP_RESEND)):
            want = m.read(apndp, a)
            got = await host_read(b, apndp, a)
            assert got == (want[1], st(OK)), f"read {apndp} {a:#x}: {got} want {want}"
        await host_write(b, 0, DP_SELECT, 0)
        m.write(0, DP_SELECT, 0)
        await host_write(b, 1, TAR, 0x10)
        m.write(1, TAR, 0x10)
        for _ in range(4):
            want = m.read(1, DRW)
            got = await host_read(b, 1, DRW)
            assert got == (want[1], st(OK)), f"DRW {got} want {want}"
        assert t.wpar_err == 0 and not t.script
        assert not t.events[ev0:], t.events
        # Idle cycles: request header end + 38 cycles (Trn, ACK, data, parity, Trn), then
        # LOW cycles up to the next header.
        gaps = {r2[4] - 8 - (r1[4] + 38) for r1, r2 in zip(t.reqs, t.reqs[1:])}
        assert gaps == {idle}, f"idle cycles {gaps} want {idle}"
        assert all(not any(t.bits[r1[4] + 38:r2[4] - 8]) for r1, r2 in zip(t.reqs, t.reqs[1:]))
        assert not b.contention, f"SWDIO contention at {b.contention[:5]} ns"
        dut._log.info(f"SWDG host transfers PASS half {half or 10} idle {idle} delay {delay} ns: "
                      f"{len(t.reqs)} requests")


@cocotb.test(timeout_time=300, timeout_unit="ms")
# swd_host_gen.pe works between the bits, so its late flag is always set and says nothing (docs/swd.md)
@late_on_purpose
async def test_swdg_host_wait_fault(dut):
    """WAIT is retried as often as the setting allows (the same request each time),
    the status counts the WAITs; FAULT is reported with no data phase; no reply is
    reported (ACK 7) after a back-off of 34 cycles, then a line reset command recovers."""
    b, t = await host_bench(dut)
    for retry in (0, 3):
        await host_setup(b, t, retry=retry, idle=2)
        await host_connect(b, t)
        tries = retry or 100
        for k in (1, 3, tries, tries + 1, 20):  # default: 100 retries (docs/swd.md), used up at 101 WAITs
            t.script = [WAIT] * k
            n0 = len(t.reqs)
            v, s = await host_read(b, 1, IDR & 0xC)  # bank 0: CSW
            reqs = t.reqs[n0:]
            if k <= tries:
                assert s == st(OK, waits=k) and len(reqs) == k + 1, (k, hex(s), len(reqs))
            else:
                assert s == st(WAIT, waits=tries + 1) and len(reqs) == tries + 1, (k, hex(s), len(reqs))
                t.script = []
            assert all(r[:3] == reqs[0][:3] for r in reqs), "a retry must repeat the request"
            dut._log.info(f"SWDG host retry {retry or 'default'}: {k} WAIT -> status {s:#04x}, "
                          f"{len(reqs)} requests")
        t.script = [WAIT, WAIT]
        s = await host_write(b, 1, TAR, 0x24)
        assert s == st(OK, waits=2) and t.reqs[-1][5] == 0x24 and t.dap.tar == 0x24, (hex(s), t.reqs[-1])
        t.script = [FAULT]
        v, s = await host_read(b, 0, DP_RDBUFF)
        assert (v, s) == (0, st(FAULT)), (v, hex(s))
        t.script = [FAULT]
        s = await host_write(b, 1, DRW, 0x55)
        assert s == st(FAULT) and t.reqs[-1][3] == FAULT
        v, s = await host_read(b, 0, DP_DPIDR)  # the model would see a data phase as a header
        assert (v, s) == (t.dap.dpidr, st(OK))
        t.script = [NOACK]
        n0 = len(t.bits)
        v, s = await host_read(b, 0, DP_CTRLSTAT)
        assert (v, s) == (0, st(NOACK)), (v, hex(s))
        await b.send([0x10])  # line reset
        assert (await b.recv(1, timeout_ms=60)) == [0]
        tail = t.bits[n0:]
        # header 8, Trn 1, ACK 3, back-off 34 released (pull-up: 1), idle 2, reset 56 x 1, 2 x 0
        assert tail[12:12 + 34] == [1] * 34 and tail[46:48] == [0, 0], tail[:60]
        v, s = await host_read(b, 0, DP_DPIDR)
        assert (v, s) == (t.dap.dpidr, st(OK))
        assert not b.contention and t.wpar_err == 0
        dut._log.info(f"SWDG host retry {retry or 'default'}: FAULT, no reply and recovery PASS")


@cocotb.test(timeout_time=200, timeout_unit="ms")
# swd_host_gen.pe works between the bits, so its late flag is always set and says nothing (docs/swd.md)
@late_on_purpose
async def test_swdg_host_parity(dut):
    """A wrong RDATA parity is flagged in the status (bit 3) with the data as received;
    RESEND then returns the value with a good parity. WDATA parity of odd and even words
    is checked by the model."""
    b, t = await host_bench(dut)
    await host_setup(b, t)
    await host_connect(b, t)
    await host_write(b, 1, TAR, 0)
    await host_write(b, 1, CSW, 0x12)
    for d in (0x00000001, 0x00000003, 0xFFFFFFFF, 0x7FFFFFFF, 0x12345678):
        assert await host_write(b, 1, DRW, d) == st(OK)
    assert t.wpar_err == 0
    await host_write(b, 1, TAR, 0)
    v0, s = await host_read(b, 1, DRW)  # posted
    t.bad_rpar = 1
    v1, s1 = await host_read(b, 1, DRW)
    assert v1 == 0x00000001 and s1 == st(OK, perr=1), (hex(v1), hex(s1))
    v2, s2 = await host_read(b, 0, DP_RESEND)
    assert (v2, s2) == (0x00000001, st(OK)), (hex(v2), hex(s2))
    v3, s3 = await host_read(b, 0, DP_RDBUFF)
    assert (v3, s3) == (0x00000003, st(OK)), (hex(v3), hex(s3))
    dut._log.info("SWDG host RDATA parity error flagged, RESEND recovers, WDATA parity PASS")


@cocotb.test(timeout_time=600, timeout_unit="ms")
# swd_host_gen.pe works between the bits, so its late flag is always set and says nothing (docs/swd.md)
@late_on_purpose
async def test_swdg_host_max_swclk(dut):
    """Half period from the settings: the same transfers at HALF = 10 .. 1 ticks against
    the model (target output delay 0 and 30 ns). Reports the SWCLK periods measured on
    the pin inside the transfers (header to last data bit): the median is the bit rate,
    the longer ones are cycles the firmware stretches between bytes."""
    res = []
    b, t = await host_bench(dut)
    for delay in (0, 30):
        for half in (10, 6, 5, 4, 3, 2, 1):
            await host_setup(b, t, half=half, idle=1, delay_ns=delay)
            ok = True
            try:
                await host_connect(b, t)
                m = DapModel(t.dap.dpidr, t.dap.mem, gen=False)
                for apndp, a, d in ((0, DP_CTRLSTAT, CDBGPWRUPREQ), (1, TAR, 0x8),
                                    (1, CSW, 0x12), (1, DRW, 0xA5A5F00F), (1, DRW, 0x13579BDF)):
                    m.write(apndp, a, d)
                    ok &= await host_write(b, apndp, a, d) == st(OK)
                m.write(1, TAR, 0x8)
                await host_write(b, 1, TAR, 0x8)
                for apndp, a in ((0, DP_CTRLSTAT), (1, DRW), (1, DRW), (0, DP_RDBUFF)):
                    want = m.read(apndp, a)
                    ok &= await host_read(b, apndp, a) == (want[1], st(OK))
            except AssertionError as e:
                ok = False
                dut._log.info(f"SWDG host half {half} delay {delay}: {e}")
            ok &= t.wpar_err == 0 and not b.contention
            per = sorted(round((t.rises[i + 1] - t.rises[i]) / 1000) for r in t.reqs
                         for i in range(r[4] - 8, min(r[4] + 37, len(t.rises) - 1)))
            med = per[len(per) // 2] if per else 0
            res.append((delay, half, ok, med))
            dut._log.info(f"SWDG host HALF {half} ({1e6 / (2 * half * 40):.0f} kHz nominal) "
                          f"delay {delay} ns: {'pass' if ok else 'FAIL'}, SWCLK period in transfers "
                          f"median {med} ns ({1e6 / max(med, 1):.0f} kHz), min {per[0] if per else 0} ns, "
                          f"max {per[-1] if per else 0} ns")
            if half >= 4:
                # Bit width to the clock: from HALF 4 up the bit loops keep the nominal
                # period, so no SWCLK cycle in a transfer is shorter than 2 x HALF ticks
                # and the median is exactly that (longer ones are stretched between bytes).
                cyc = sorted(round((t.rises[i + 1] - t.rises[i]) / CLK_PS) for r in t.reqs
                             for i in range(r[4] - 8, min(r[4] + 37, len(t.rises) - 1)))
                assert cyc and cyc[0] == cyc[len(cyc) // 2] == 4 * half, \
                    f"HALF {half}: SWCLK periods {cyc[0]} .. {cyc[-1]} clocks, want {4 * half}"
    best ={d: min((h for d2, h, ok, *_ in res if d2 == d and ok), default=None) for d in (0, 30)}
    dut._log.info(f"SWDG host smallest working HALF: {best}")
    assert best[0] and best[0] <= 4
