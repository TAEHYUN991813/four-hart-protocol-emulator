# Arm ADIv5.2(IHI 0031G)·OpenOCD swd.h·RP2040 데이터시트로 쓴 독립 SWD multi-drop host·target 모델로 swd_md.pe 의 dormant, Selection Alert, TARGETSEL, DPIDR v2, TARGETID, DLPIDR, SWD-to-dormant 를 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/swd_md.pe. Run from a private run directory (docs/swd_md.md),
COCOTB_TEST_MODULES=test_swd_md; SWD_MD_FW selects another firmware file (controls).

The models are written from Arm Debug Interface Architecture Specification ADIv5.0 to
ADIv5.2, IHI 0031G (2022):
- B4.1.5 and B4.2: LSB first; header Start, APnDP, RnW, A2, A3, Parity (even), Stop 0,
  Park 1; ACK 001 OK, 100 FAULT in time order; B4.3.1: the target reads SWDIO and
  changes it on the rising edge of SWCLK; B4.3.3: a line reset is at least 50 cycles
  high and two idle cycles;
- B4.1.7: a multi-drop SW-DP is dormant out of power-on reset; B5.3.4: dormant to SWD is
  at least 8 cycles high, the 128-bit Selection Alert 19BC0EA2 E3DDAFE9 86852D95
  6209F392 sent LSB first, 4 cycles low, the SWD activation code 0101 1000 (1Ah LSB
  first), then the target is in the protocol error state until a line reset; B5.3.3:
  SWD to dormant is at least 50 cycles high then E3BCh LSB first, only seen in the reset
  state;
- B4.3.4 and B2.2.11: after a line reset every target is selected; a TARGETSEL write
  (header 99h) is not answered (5 cycles nobody drives), and selects the target whose
  TARGETID[27:0] and DLPIDR[31:28] match the data, deselecting the others until the
  next line reset; a parity error deselects; then a DPIDR read; B4.2.5: with protocol
  version 2 a protocol error right after a line reset is a lockout;
- B2.2.4, B2.2.9, B2.2.10: DPIDR VERSION 2 in bits 15..12; SELECT.DPBANKSEL picks
  TARGETID (2) and DLPIDR (3) at DP 04h; DLPIDR TINSTANCE 31..28, PROTVSN 3..0.
OpenOCD src/jtag/swd.h gives the same sequences as byte arrays (the alert as 92 f3 09 62 95
2d 85 86 e9 af dd e3 a2 0e bc 19); the RP2040 data sheet 2.3.4 gives TARGETSEL values of a
real multi-drop part (core 0 01002927h). Only pins, host commands and data memory
addresses come from the firmware header. Results are printed as 'SWDMD ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import Edge, First, ReadOnly, RisingEdge, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("SWD_MD_FW", os.path.join(HERE, "..", "firmware", "swd_md.pe"))
CLK, IO = 0, 1
H_HALF = 0x00
T_STATE, T_ACT, T_TSOK, T_TSNO, T_PERR, T_DORM, T_BANK = range(0x10, 0x17)
T_DPIDR, T_TID, T_DLP = 0xA0, 0xA4, 0xA8
DPIDR_CHIP = 0x0BC12477         # DPv2 (bits 15..12 = 2), MIN, designer Arm
TARGETID = 0x01002927           # RP2040 core 0 (2.3.4)
ALERT_BYTES = [0x92, 0xF3, 0x09, 0x62, 0x95, 0x2D, 0x85, 0x86,
               0xE9, 0xAF, 0xDD, 0xE3, 0xA2, 0x0E, 0xBC, 0x19]
ALERT = [(b >> i) & 1 for b in ALERT_BYTES for i in range(8)]
ACT = [(0x1A >> i) & 1 for i in range(8)]
DORMANT = [(0xE3BC >> i) & 1 for i in range(16)]
OK, FAULT, NOREPLY = 1, 4, 7


def text():
    with open(FW, encoding="utf8") as f:
        return f.read()


def bits(v, n):
    return [(v >> i) & 1 for i in range(n)]


def val(b):
    return sum(x << i for i, x in enumerate(b))


def header(apndp, rnw, a):
    """B4.2: Start, APnDP, RnW, A[2:3], even parity, Stop, Park."""
    a2, a3 = (a >> 2) & 1, (a >> 3) & 1
    return [1, apndp, rnw, a2, a3, (apndp + rnw + a2 + a3) & 1, 0, 1]


def parity(v):
    return bin(v).count("1") & 1


WAKE = [1] * 8 + ALERT + [0] * 4 + ACT + [1] * 56 + [0, 0]
LINE_RESET = [1] * 56 + [0, 0]
TO_DORMANT = [1] * 56 + DORMANT


class ModelHost:
    """SWD host: SWDIO changes after the falling edge and is read just before the rising
    edge; SWCLK half period half_ps."""

    def __init__(self, b, half_ps=1_000_000):
        self.b, self.h = b, half_ps
        b.drive(CLK, 1)
        b.drive(IO, 1)

    async def cyc(self, v):
        """One cycle: SWCLK low, SWDIO = v (None: let go), wait, read, SWCLK high, wait."""
        self.b.drive(CLK, 0)
        if v is not None:
            self.b.drive(IO, v)
        else:
            self.b.drive(IO, None)
        await Timer(self.h, unit="ps")
        got = self.b.level(IO)
        self.b.drive(CLK, 1)
        await Timer(self.h, unit="ps")
        return got

    async def seq(self, bs):
        for v in bs:
            await self.cyc(v)

    async def xfer(self, apndp, rnw, a, wdata=None, targetsel=False):
        """Returns (ACK, data, parity good) for a read, (ACK, None, None) for a write."""
        await self.seq(header(apndp, rnw, a))
        await self.cyc(None)                       # turnaround
        ack = val([await self.cyc(None) for _ in range(3)])
        if targetsel or (ack == OK and not rnw):
            await self.cyc(None)                   # turnaround
            await self.seq(bits(wdata, 32) + [parity(wdata)])
            await self.seq([0, 0])
            return ack, None, None
        if ack == OK and rnw:
            d = [await self.cyc(None) for _ in range(33)]
            await self.cyc(None)                   # turnaround
            await self.seq([0, 0])
            return ack, val(d[:32]), d[32] == parity(val(d[:32]))
        if ack == FAULT:
            await self.cyc(None)
        else:
            for _ in range(34):
                await self.cyc(None)
        await self.seq([0, 0])
        return ack, None, None

    async def targetsel(self, v, bad_parity=False):
        await self.seq(header(0, 0, 0xC))
        for _ in range(5):
            await self.cyc(None)                   # nobody drives
        await self.seq(bits(v, 32) + [parity(v) ^ (1 if bad_parity else 0)])
        await self.seq([0, 0])


class ModelTarget:
    """A multi-drop SW-DP on SWDIO (driven through the bench's external driver)."""

    def __init__(self, b, dpidr, tid, inst):
        self.b, self.dpidr, self.tid, self.inst = b, dpidr, tid, inst
        self.dlpidr = (inst << 28) | 1
        self.ones, self.log, self.state = 0, [], "dormant"
        self.bank, self.cs = 0, 0
        cocotb.start_soon(self._run())

    async def bit(self):
        await RisingEdge(self.b.line(CLK))
        v = self.b.level(IO)
        self.ones = self.ones + 1 if v else 0
        return v

    async def out(self, vals):
        for v in vals:
            await RisingEdge(self.b.line(CLK))
            await Timer(30_000, unit="ps")
            self.b.drive(IO, v)

    async def release(self):
        await RisingEdge(self.b.line(CLK))
        await Timer(30_000, unit="ps")
        self.b.drive(IO, None)

    async def reply_read(self, v):
        await self.out(bits(OK, 3) + bits(v, 32) + [parity(v)])
        await self.release()
        await self.bit()                           # turnaround

    async def reply_write(self):
        await self.out(bits(OK, 3))
        await self.release()
        await self.bit()
        d = [await self.bit() for _ in range(33)]
        return val(d[:32]), d[32] == parity(val(d[:32]))

    async def line_reset(self):
        """Wait for 50 or more 1s and a 0 (B4.3.3)."""
        while True:
            before = self.ones
            v = await self.bit()
            if not v and before >= 50:
                return

    async def _run(self):
        while True:
            self.state = "dormant"
            hist = []
            while not (len(hist) >= 136 and hist[-128:] == ALERT and all(hist[-136:-128])):
                hist = (hist + [await self.bit()])[-136:]
            for _ in range(4):
                await self.bit()
            if [await self.bit() for _ in range(8)] != ACT:
                continue
            self.log.append("activated")
            self.state = "lockout"
            await self.line_reset()
            if await self._swd():
                continue

    async def _header(self):
        while not await self.bit():
            pass
        return [1] + [await self.bit() for _ in range(7)]

    async def _swd(self):
        """SWD protocol from a line reset; returns True when it goes dormant."""
        while True:
            self.state, zeros, sel = "reset", 1, None
            while True:
                v = await self.bit()
                if v:
                    break
                zeros += 1
            h = [1] + [await self.bit() for _ in range(7)]
            if h == [1, 1, 1, 1, 0, 1, 1, 1] and zeros == 2:
                rest = [await self.bit() for _ in range(6)]
                if [0, 0] + h + rest == DORMANT:
                    self.log.append("dormant")
                    return True
            if h == header(0, 0, 0xC):
                for _ in range(5):
                    await self.bit()
                d = [await self.bit() for _ in range(33)]
                v = val(d[:32])
                ok = d[32] == parity(v) and (v & 0x0FFFFFFF) == (self.tid & 0x0FFFFFFF) and v >> 28 == self.inst
                self.log.append(("targetsel", hex(v), ok))
                if not ok:
                    self.state = "deselected"
                    await self.line_reset()
                    continue
                h = await self._header()
            if h != header(0, 1, 0):
                self.state = "lockout"
                await self.line_reset()
                continue
            await self.reply_read(self.dpidr)
            self.state = "active"
            if await self._active():
                return True

    async def _active(self):
        while True:
            while True:
                before = self.ones
                v = await self.bit()
                if v:
                    break
            h = [1] + [await self.bit() for _ in range(7)]
            if h == [1] * 8:
                self.state = "lockout"
                await self.line_reset()
                return False
            if h[6] != 0 or h[7] != 1 or sum(h[1:6]) % 2:
                self.state = "lockout"
                await self.line_reset()
                return False
            apndp, rnw, a = h[1], h[2], h[3] * 4 + h[4] * 8
            self.log.append(("req", apndp, rnw, a))
            if apndp or (rnw and a == 8):
                await self.out(bits(FAULT, 3))
                await self.release()
                await self.bit()
                continue
            if rnw:
                v = {0: self.dpidr, 0xC: 0}.get(a)
                if a == 4:
                    v = {0: self.cs, 2: self.tid, 3: self.dlpidr}.get(self.bank, 0)
                await self.reply_read(v)
            elif a == 0xC:
                for _ in range(5 + 33):
                    await self.bit()
            else:
                v, good = await self.reply_write()
                if good and a == 8:
                    self.bank = v & 0xF
                if good and a == 4 and self.bank == 0:
                    self.cs = v & 0x50000000 | (v & 0x50000000) << 1


class Bus:
    """Records SWCLK, SWDIO and who drives SWDIO: the chip (uio_oe bit 1) and the bench."""

    def __init__(self, b):
        self.b, self.ev = b, []
        cocotb.start_soon(self._run())

    async def _run(self):
        d = self.b.dut
        while True:
            await First(Edge(d.p0), Edge(d.p1), Edge(d.uio_oe), Edge(d.ext_oe))
            await ReadOnly()
            self.ev.append((now_clk(), int(d.p0.value), int(d.p1.value), int(d.uio_oe.value) >> IO & 1,
                            int(d.ext_oe.value) >> IO & 1))

    def clashes(self):
        return [e for e in self.ev if e[3] and e[4]]

    def chip_changes_while_low(self):
        """Changes of the chip's SWDIO drive (enable or level) while SWCLK is low."""
        out, prev = [], None
        for e in self.ev:
            if prev is not None and prev[3] + e[3] and (e[3] != prev[3] or (e[3] and e[2] != prev[2])) \
                    and not e[1]:
                out.append(e[0])
            prev = e
        return out


def wire_bits(bus, since=0):
    """SWDIO at every rising edge of SWCLK (the level just before it)."""
    out, prev = [], None
    for e in bus.ev:
        if e[0] < since:
            prev = e
            continue
        if prev is not None and e[1] and not prev[1]:
            out.append(prev[2])
        prev = e
    return out


async def start_target(dut, inst=1):
    b = Bench(dut)
    await b.start()
    bus = Bus(b)
    data = {T_STATE: 0, T_ACT: 0, T_TSOK: 0, T_TSNO: 0, T_PERR: 0, T_DORM: 0, T_BANK: 0}
    for i in range(4):
        data[T_DPIDR + i] = (DPIDR_CHIP >> (8 * i)) & 0xFF
        data[T_TID + i] = (TARGETID >> (8 * i)) & 0xFF
        data[T_DLP + i] = (((inst << 28) | 1) >> (8 * i)) & 0xFF
    words, _ = await load(b, text(), 2, data=data)
    h = ModelHost(b)
    return b, bus, h, words


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_swd_md_model(dut):
    """The model alone: the alert from OpenOCD's bytes equals the B5.3.4 binary value and
    the LFSR description; header bytes of TARGETSEL and DPIDR read; activation code."""
    v = 0x19BC0EA2E3DDAFE986852D956209F392
    assert ALERT == bits(v, 128)
    s, lf = 0x49, [0]
    for _ in range(127):
        lf.append(s & 1)
        s = (s >> 1) | ((((s >> 0) ^ (s >> 1) ^ (s >> 3) ^ (s >> 6)) & 1) << 6)
    assert lf == ALERT
    assert val(header(0, 0, 0xC)) == 0x99 and val(header(0, 1, 0)) == 0xA5
    assert ACT == [0, 1, 0, 1, 1, 0, 0, 0]
    dut._log.info("SWDMD model: alert = 19BC0EA2...F392 LSB first = OpenOCD bytes = LFSR; TARGETSEL 99h, "
                  "DPIDR read A5h, activation 0,1,0,1,1,0,0,0")


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_swd_md_target(dut):
    """Hart 1 alone (TINSTANCE 1), model host at 500 kHz: dormant out of reset; wake;
    DPIDR without TARGETSEL; TARGETSEL and DPIDR; TARGETID, DLPIDR, CTRL/STAT by SELECT;
    another instance deselects; a TARGETSEL with a parity error; a protocol error after a
    line reset; SWD to dormant and back."""
    b, bus, h, words = await start_target(dut)
    st = lambda: mem(b, T_STATE)  # noqa: E731
    await h.seq(LINE_RESET)
    r = await h.xfer(0, 1, 0)
    assert r[0] == NOREPLY and (await st())[0] == 0, "dormant target answered"
    await h.seq(WAKE)
    assert (await mem(b, T_ACT))[0] == 1
    r = await h.xfer(0, 1, 0)
    assert r == (OK, DPIDR_CHIP, True), r
    await h.seq(LINE_RESET)
    t0 = now_clk()
    await h.targetsel((1 << 28) | (TARGETID & 0x0FFFFFFF))
    assert not [e for e in bus.ev if e[0] > t0 and e[3]], "the chip drove SWDIO during TARGETSEL"
    assert (await st())[0] == 3
    assert await h.xfer(0, 1, 0) == (OK, DPIDR_CHIP, True)
    assert (await h.xfer(0, 0, 8, 2))[0] == OK
    assert await h.xfer(0, 1, 4) == (OK, TARGETID, True)
    assert (await h.xfer(0, 0, 8, 3))[0] == OK
    assert await h.xfer(0, 1, 4) == (OK, (1 << 28) | 1, True)
    assert (await h.xfer(0, 0, 8, 0))[0] == OK
    assert (await h.xfer(0, 0, 4, 0x50000000))[0] == OK
    assert await h.xfer(0, 1, 4) == (OK, 0xF0000000, True)
    assert (await h.xfer(1, 1, 0))[0] == FAULT
    res = ["selected and read: DPIDR, TARGETID, DLPIDR, CTRL/STAT F0000000h, AP FAULT"]
    await h.seq(LINE_RESET)
    await h.targetsel((2 << 28) | (TARGETID & 0x0FFFFFFF))
    assert (await st())[0] == 5
    assert (await h.xfer(0, 1, 0))[0] == NOREPLY
    assert (await h.xfer(0, 0, 8, 2))[0] == NOREPLY
    await h.seq(LINE_RESET)
    assert await h.xfer(0, 1, 0) == (OK, DPIDR_CHIP, True)
    res.append("instance 2 deselects it until the next line reset")
    await h.seq(LINE_RESET)
    await h.targetsel((1 << 28) | (TARGETID & 0x0FFFFFFF), bad_parity=True)
    assert (await h.xfer(0, 1, 0))[0] == NOREPLY
    await h.seq(LINE_RESET)
    r = await h.xfer(0, 1, 4)                      # not DPIDR, not TARGETSEL: lockout
    assert r[0] == NOREPLY and (await st())[0] == 1
    assert (await h.xfer(0, 1, 0))[0] == NOREPLY
    await h.seq(LINE_RESET)
    assert (await h.xfer(0, 1, 0))[0] == OK
    res.append("TARGETSEL parity error and a CTRL/STAT read after a line reset are not answered")
    await h.seq(TO_DORMANT)
    assert (await st())[0] == 0 and (await mem(b, T_DORM))[0] == 1
    await h.seq(LINE_RESET)
    assert (await h.xfer(0, 1, 0))[0] == NOREPLY
    await h.seq(WAKE)
    assert await h.xfer(0, 1, 0) == (OK, DPIDR_CHIP, True)
    res.append("SWD to dormant and woken again")
    cnt = await mem(b, T_ACT, 5)
    low = bus.chip_changes_while_low()
    assert not low, f"the chip changed SWDIO while SWCLK was low at {low[:4]}"
    assert await late(b) == (0, 0)
    dut._log.info(f"SWDMD target 500 kHz: {'; '.join(res)}; counters (activations, TARGETSEL match, no "
                  f"match, protocol errors, dormant) {cnt}; SWDIO changed only after rising edges; "
                  f"words {len(words)}")


async def start_host(dut, targets, half=0):
    b = Bench(dut)
    await b.start()
    bus = Bus(b)
    mts = [ModelTarget(b, d, TARGETID, i) for d, i in targets]
    words, _ = await load(b, text(), 1, data={H_HALF: half})
    return b, bus, mts, words


def tsel_bytes(inst):
    v = (inst << 28) | (TARGETID & 0x0FFFFFFF)
    return [0x0C] + [(v >> (8 * i)) & 0xFF for i in range(4)]


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_swd_md_host(dut):
    """Hart 0 alone with two model targets (TINSTANCE 0 and 1): wake, TARGETSEL 0, DPIDR,
    DLPIDR by SELECT; line reset, TARGETSEL 1, DPIDR; SWD to dormant; the wire bits of
    the wake and dormant sequences equal OpenOCD's arrays; the host lets go of SWDIO for
    the 5 TARGETSEL cycles."""
    b, bus, (ta, tb), words = await start_host(dut, [(0x11111111, 0), (0x22222222, 1)])
    h = Host(b)
    t0 = now_clk()
    h.out += [0x12]
    await h.wait_got(1, 2000)
    wb = wire_bits(bus, t0)
    assert wb[1:1 + len(WAKE)] == WAKE or wb[:len(WAKE)] == WAKE, f"wake bits {wb[:20]}"
    assert ta.state == "reset" and tb.state == "reset", (ta.state, tb.state)
    h.out += tsel_bytes(0) + [0x02] + [0x08, 3, 0, 0, 0] + [0x06]
    await h.wait_got(1 + 1 + 5 + 1 + 5, 4000)
    g = h.got[1:]
    assert g[0] == NOREPLY and g[1:6] == bits_bytes(0x11111111) + [OK], g
    assert g[6] == OK and g[7:12] == bits_bytes(1) + [OK], g
    h.out += [0x10] + tsel_bytes(1) + [0x02]
    await h.wait_got(13 + 1 + 1 + 5, 4000)
    g2 = h.got[13:]
    assert g2[2:7] == bits_bytes(0x22222222) + [OK], g2
    assert ta.state == "deselected" and tb.state == "active"
    t1 = now_clk()
    h.out += [0x13]
    await h.wait_got(21, 2000)
    db = wire_bits(bus, t1)
    await h.stop()
    assert db[:len(TO_DORMANT)] == TO_DORMANT, f"dormant bits {db[:24]}"
    assert ta.state == "dormant" or tb.state == "dormant"
    ts = [x for x in ta.log + tb.log if isinstance(x, tuple) and x[0] == "targetsel"]
    assert [t[2] for t in ts] == [True, False, False, True], ts
    assert not bus.clashes()
    assert await late(b) == (0, 0)
    dut._log.info(f"SWDMD host 500 kHz: wake sequence {len(WAKE)} bits as OpenOCD's; TARGETSEL 0 -> DPIDR "
                  f"11111111h, DLPIDR 00000001h; TARGETSEL 1 -> DPIDR 22222222h; dormant sequence as "
                  f"OpenOCD's; TARGETSEL decoded by the models {ts}; no drive clash; words {len(words)}")


def bits_bytes(v):
    return [(v >> (8 * i)) & 0xFF for i in range(4)]


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_swd_md_loopback(dut):
    """Both harts and a model target on one SWD bus: the chip host wakes both, selects the
    chip target (TINSTANCE 1) and reads DPIDR and TARGETID, selects the model (TINSTANCE
    2) and reads its DPIDR, then a TARGETSEL nobody matches gets no answer."""
    b = Bench(dut)
    await b.start()
    bus = Bus(b)
    mt = ModelTarget(b, 0x33333333, TARGETID, 2)
    data = {H_HALF: 0, T_STATE: 0, T_ACT: 0, T_TSOK: 0, T_TSNO: 0, T_PERR: 0, T_DORM: 0, T_BANK: 0}
    for i in range(4):
        data[T_DPIDR + i] = (DPIDR_CHIP >> (8 * i)) & 0xFF
        data[T_TID + i] = (TARGETID >> (8 * i)) & 0xFF
        data[T_DLP + i] = (((1 << 28) | 1) >> (8 * i)) & 0xFF
    words, _ = await load(b, text(), 3, data=data)
    h = Host(b)
    h.out += [0x12] + tsel_bytes(1) + [0x02] + [0x08, 2, 0, 0, 0] + [0x06]
    await h.wait_got(1 + 1 + 5 + 1 + 5, 4000)
    g = h.got
    assert g[2:7] == bits_bytes(DPIDR_CHIP) + [OK] and g[8:13] == bits_bytes(TARGETID) + [OK], g
    h.out += [0x10] + tsel_bytes(2) + [0x02]
    await h.wait_got(13 + 1 + 1 + 5, 4000)
    assert h.got[15:20] == bits_bytes(0x33333333) + [OK], h.got[13:]
    h.out += [0x10] + tsel_bytes(5) + [0x02]
    await h.wait_got(20 + 1 + 1 + 5, 4000)
    assert h.got[-1] == NOREPLY, h.got[20:]
    st = (await h.mem(T_STATE))[0]
    cnt = await h.mem(T_ACT, 5)
    await h.stop()
    assert not bus.clashes(), bus.clashes()[:3]
    assert await late(b) == (0, 0)
    dut._log.info(f"SWDMD loopback: chip target DPIDR {DPIDR_CHIP:08x} and TARGETID {TARGETID:08x}, model "
                  f"target DPIDR 33333333h, TARGETSEL 5 not answered; chip target state {st}, counters "
                  f"{cnt}; no drive clash; words {len(words)}")
