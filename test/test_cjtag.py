# OpenOCD·SEGGER·TI 자료로 쓴 독립 cJTAG OScan1 probe 모델(escape, OAC/EC/CP, nTDI/TMS/TDO packet, keeper)로 cjtag.pe + jtag_tap.pe 한 칩 loopback 을 clock 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/cjtag.pe in front of firmware/jtag_tap.pe. Run from a private run
directory (docs/cjtag.md), COCOTB_TEST_MODULES=test_cjtag; CJTAG_FW selects another
adapter file (controls).

IEEE 1149.7 was not read (IEEE sells it). The probe model is written from:
- OpenOCD src/jtag/drivers/ftdi.c (commit 4900bcdf): cjtag_reset_online_activate():
  TCKC 0 and TMSC 0, a reset escape of 8 TMSC edges with TCKC high, 3 TCKC pulses with
  TMSC 0, a selection escape of 6 edges, then OAC 0011, EC 0001, CP 0000 (each set while
  TCKC is low and taken at the rising edge, first bit first); OScan1: three TCKC cycles
  per TAP clock, TMSC = the complement of TDI, then TMS, then a cycle with TMSC let go in
  which the target sends TDO; the probe changes TMSC on the falling edge and reads TDO on
  the rising edge;
- SEGGER knowledge base "J-Link cJTAG specifics" (2024): reset escape 8 or more TMSC
  changes while TCKC is high, selection escape 7, the short activation 0Ch, 08h, 00h in 4
  bits each; the target lets go of TMSC on the rising edge of TCKC and a keeper holds the
  last level;
- TI CC2538 user's guide SWRU319C table 6-1: TMSC is driven by the chip only while TCK is
  low; TI CC13x0/CC26x0 TRM SWCU117I table 5-3: OScan1 = nTDI, TMS, TDO.
The deselection count (4 or 5 edges) was not found in a public text; it is the one the
adapter documents. The TAP behind is checked as an IEEE 1149.1 TAP (IDCODE 32 bits with
bit 0 = 1, IR capture 01 in its two LSBs, BYPASS one bit), as in test_jtag_tap.py. Only
pins and data memory addresses come from the firmware headers. Results are printed as
'CJTAG ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import Edge, First, ReadOnly, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import late, mem, now_clk  # noqa: E402
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402

FW_DIR = os.path.join(HERE, "..", "firmware")
FW = os.environ.get("CJTAG_FW", os.path.join(FW_DIR, "cjtag.pe"))
TCKC, TMSC = 4, 5
A_ON, A_RST, A_SEL, A_DES, A_ACT, A_BAD, A_EDG, A_CLK = range(8)
IDC = 0x10
IDCODE = 0x4BA00477
TLR, RTI, SDS, CDR, SDR, E1D, PDR, E2D, UDR, SIS, CIR, SIR, E1I, PIR, E2I, UIR = range(16)
NEXT = {TLR: (RTI, TLR), RTI: (RTI, SDS), SDS: (CDR, SIS), CDR: (SDR, E1D), SDR: (SDR, E1D),
        E1D: (PDR, UDR), PDR: (PDR, E2D), E2D: (SDR, UDR), UDR: (RTI, SDS), SIS: (CIR, TLR),
        CIR: (SIR, E1I), SIR: (SIR, E1I), E1I: (PIR, UIR), PIR: (PIR, E2I), E2I: (SIR, UIR),
        UIR: (RTI, SDS)}


def image():
    with open(FW, encoding="utf8") as f:
        a = f.read()
    with open(os.path.join(FW_DIR, "jtag_tap.pe"), encoding="utf8") as f:
        return a + f.read()


class Probe:
    """cJTAG probe on TCKC (push-pull) and TMSC (driven or let go; a keeper holds the last
    level). Records every TMSC change with the chip's TMSC enable and TCKC level."""

    def __init__(self, b, half_ps=2_000_000):
        self.b, self.dut, self.h = b, b.dut, half_ps
        self.drv, self.val = True, 0
        self.ev = []                 # (clock, tckc, tmsc, chip drives tmsc)
        b.drive(TCKC, 0)
        b.drive(TMSC, 0)
        cocotb.start_soon(self._keeper())

    async def _keeper(self):
        d = self.dut
        while True:
            await First(Edge(d.p5), Edge(d.uio_oe), Edge(d.p4))
            await ReadOnly()
            lv, oe = int(d.p5.value), (int(d.uio_oe.value) >> TMSC) & 1
            self.ev.append((now_clk(), int(d.p4.value), lv, oe))
            await Timer(1, unit="ps")
            if not self.drv:
                self.b.drive(TMSC, lv)          # the keeper: hold what is on the line

    def tmsc(self, v):
        self.drv, self.val = True, v
        self.b.drive(TMSC, v)

    def let_go(self):
        self.drv = False

    async def clk(self, v=None):
        """One TCKC cycle: TMSC = v (None: let go) while TCKC is low, rise, read, fall."""
        if v is None:
            self.let_go()
        else:
            self.tmsc(v)
        await Timer(self.h, unit="ps")
        self.b.drive(TCKC, 1)
        got = self.b.level(TMSC)
        await Timer(self.h, unit="ps")
        self.b.drive(TCKC, 0)
        return got

    async def escape(self, edges, step_ps=1_000_000):
        """TCKC high, `edges` TMSC changes, TCKC low; TMSC ends where it started if even."""
        self.tmsc(self.b.level(TMSC))
        await Timer(self.h, unit="ps")
        self.b.drive(TCKC, 1)
        await Timer(step_ps, unit="ps")
        v = self.b.level(TMSC)
        for _ in range(edges):
            v ^= 1
            self.tmsc(v)
            await Timer(step_ps, unit="ps")
        self.b.drive(TCKC, 0)

    async def activate(self, oac=(0, 0, 1, 1), ec=(0, 0, 0, 1), cp=(0, 0, 0, 0)):
        """OpenOCD's cjtag_reset_online_activate()."""
        self.tmsc(0)
        await self.escape(8)
        for _ in range(3):
            await self.clk(0)
        await self.escape(6)
        for v in list(oac) + list(ec) + list(cp):
            await self.clk(v)

    async def jtag(self, seq):
        """OScan1 packets for (tms, tdi) TAP clocks; returns TDO of each."""
        out = []
        for tms, tdi in seq:
            await self.clk(1 - tdi)
            await self.clk(tms)
            out.append(await self.clk(None))
            self.tmsc(self.b.level(TMSC))
        return out


class Tap:
    """The TAP behind, driven through the probe: state tracking and scans."""

    def __init__(self, probe):
        self.p, self.state = probe, TLR

    async def clocks(self, seq):
        out = await self.p.jtag(seq)
        for tms, _ in seq:
            self.state = NEXT[self.state][tms]
        return out

    async def reset(self):
        await self.clocks([(1, 0)] * 5 + [(0, 0)])
        assert self.state == RTI

    async def scan(self, kind, tdi):
        assert self.state == RTI
        await self.clocks([(t, 0) for t in ((1, 0, 0) if kind == "DR" else (1, 1, 0, 0))])
        seq = [(0, d) for d in tdi]
        seq[-1] = (1, seq[-1][1])
        out = await self.clocks(seq)
        await self.clocks([(1, 0), (0, 0)])
        assert self.state == RTI
        return out


def bits(v, n):
    return [(v >> i) & 1 for i in range(n)]


def val(b):
    return sum(x << i for i, x in enumerate(b))


async def start(dut, half_ps=2_000_000, defines=None):
    b = Bench(dut)
    await b.start()
    p = Probe(b, half_ps)
    words, labels = assemble(image(), defines)
    await b.xfer([0x01, 0])
    await b.load(words)
    h1 = labels["hart1"]
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await b.xfer([0x01, 4])
    await b.xfer([0x12, A_ON] + [0] * 8 + [0] * 8 + bits_bytes(IDCODE))
    await b.xfer([0x01, 3])
    return b, p, Tap(p), words, labels


def bits_bytes(v):
    return [(v >> (8 * i)) & 0xFF for i in range(4)]


def chip_drive_windows(p):
    """Every stretch in which the chip drives TMSC: (start, end) clocks with the TCKC
    level history; checks that it starts while TCKC is low and returns the delays of the
    release after the rising edge."""
    rel, starts = [], []
    last_rise = None
    prev = None
    for c, k, lv, oe in p.ev:
        if prev is not None:
            if k and not prev[1]:
                last_rise = c
            if oe and not prev[3]:
                assert not k, f"chip drives TMSC at {c} while TCKC is high"
                starts.append(c)
            if not oe and prev[3]:
                assert k and last_rise is not None, f"chip lets go of TMSC at {c} while TCKC is low"
                rel.append(c - last_rise)
        prev = (c, k, lv, oe)
    return starts, sorted(set(rel))


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_cjtag_idcode(dut):
    """OpenOCD's activation, then over OScan1: TAP reset, IR capture, IDCODE (32 bits),
    BYPASS (one-bit delay), USER (gpo update, gpi capture); TMSC driven by the chip only
    while TCKC is low."""
    b, p, tap, words, labels = await start(dut)
    await p.activate()
    on, act = (await mem(b, A_ON))[0], (await mem(b, A_ACT))[0]
    assert (on, act) == (1, 1), (on, act)
    await tap.reset()
    ir = await tap.scan("IR", [1, 0, 0, 0])                # IDCODE
    assert ir[:2] == [1, 0], f"IR capture {ir}"
    idc = val(await tap.scan("DR", [0] * 32))
    assert idc == IDCODE, hex(idc)
    await tap.scan("IR", [1, 1, 1, 1])                     # BYPASS
    pat = [1, 0, 1, 1, 0, 0, 1, 0]
    out = await tap.scan("DR", pat + [0])
    assert out == [0] + pat, f"bypass {out}"
    await tap.scan("IR", [0, 1, 0, 0])                     # USER
    b.ui = (b.ui & 0x07) | (0x15 << 3)
    b.dut.ui_in.value = b.ui
    cap = val(await tap.scan("DR", bits(0x2A, 8)))
    gpo = (int(dut.uo_out.value) >> 2) & 0x3F
    assert cap == 0x15 and gpo == 0x2A, (hex(cap), hex(gpo))
    clk = (await mem(b, A_CLK))[0]
    starts, rel = chip_drive_windows(p)
    assert await late(b) == (0, 0)
    dut._log.info(f"CJTAG OScan1 at TCKC 250 kHz: activation by OAC 0011 EC 0001 CP 0000, IR capture "
                  f"{ir}, IDCODE {idc:08x}, BYPASS delays by one bit, USER captured {cap:02x} and set gpo "
                  f"{gpo:02x}; {clk} TAP clocks; the chip drove TMSC {len(starts)} times, each from a "
                  f"low TCKC, letting go {rel} clocks after the rising edge; image {len(words)} words")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_cjtag_escapes(dut):
    """Deselection (4 edges) and a refused activation code leave the TAP alone; a reset
    escape while online takes the TAP to Test-Logic-Reset (IR back to IDCODE); a second
    activation works; 3 edges are no escape and take the adapter offline (a broken
    packet)."""
    b, p, tap, _, _ = await start(dut)
    await p.activate()
    await tap.reset()
    await tap.scan("IR", [1, 1, 1, 1])                     # BYPASS selected
    await p.escape(4)                                       # deselection
    c0 = (await mem(b, A_CLK))[0]
    await p.jtag([(1, 0)] * 6)                              # ignored
    assert (await mem(b, A_ON))[0] == 0 and (await mem(b, A_CLK))[0] == c0
    assert (await mem(b, A_DES))[0] == 1
    await p.escape(6)
    for v in (0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 0):        # JScan3 code (OAC 0001): refused
        await p.clk(v)
    assert (await mem(b, A_ON))[0] == 0 and (await mem(b, A_BAD))[0] == 1
    await p.escape(6)
    for v in (0, 0, 1, 1, 0, 0, 0, 1, 0, 0, 0, 0):
        await p.clk(v)
    assert (await mem(b, A_ON))[0] == 1
    tap.state = RTI                                         # the TAP did not move
    out = await tap.scan("DR", [1, 0, 1, 0])
    assert out == [0, 1, 0, 1], f"still BYPASS {out}"
    await p.escape(3)                                       # 1 to 3 edges: no escape, offline
    assert (await mem(b, A_ON))[0] == 0 and (await mem(b, A_EDG))[0] == 3
    await p.escape(10)                                      # reset: TAP to Test-Logic-Reset
    assert (await mem(b, A_ON))[0] == 0 and (await mem(b, A_RST))[0] == 2
    await p.activate()
    tap.state = TLR
    await tap.clocks([(0, 0)])
    idc = val(await tap.scan("DR", [0] * 32))
    assert idc == IDCODE, f"after the reset escape the IR is IDCODE: {idc:08x}"
    edg = (await mem(b, A_EDG))[0]
    assert await late(b) == (0, 0)
    dut._log.info(f"CJTAG escapes: deselection stops the TAP clocks, JScan3 code refused, BYPASS kept "
                  f"over the deselection, 3 edges took it offline, a 10-edge reset escape sets IDCODE again "
                  f"({idc:08x}); last escape {edg} edges")


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_cjtag_speed(dut):
    """IDCODE over OScan1 at TCKC 500 kHz, 833 kHz and 1 MHz (activation at 250 kHz):
    reports which rates read it right."""
    b, p, tap, _, _ = await start(dut)
    await p.activate()
    res = {}
    for half in (1_000_000, 600_000, 500_000):
        p.h = half
        await tap.reset()
        idc = val(await tap.scan("DR", [0] * 32))
        res[round(1e9 / (2 * half))] = idc == IDCODE
        p.h = 2_000_000
        await p.activate()
    assert res[500], res
    dut._log.info(f"CJTAG speed (TCKC kHz -> IDCODE right): {res}")
