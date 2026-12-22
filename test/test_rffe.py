# MIPI RFFE v1.10 (SPMI 겸용 frame 층)으로 쓴 독립 master·slave 모델로 rffe.pe 의 SSC, 명령 frame, 홀수 parity, register/extended 읽기와 쓰기, bus park, USID 프로그래밍을 clock 단위로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/rffe.pe. Run from a private run directory (docs/rffe.md),
COCOTB_TEST_MODULES=test_rffe; RFFE_FW selects another firmware file (controls).

The models are written from "MIPI Alliance Specification for RF Front-End Control
Interface (RFFE)" v1.10 (26 Jul 2011), read from the copy a vendor hosts in a public
forum (every page is marked "MIPI Alliance Member Confidential"; see docs/rffe.md):
- 4.2.2: data is written on the rising edge of SCLK by master and slaves and read on the
  falling edge; 4.2.1: SCLK starts and ends low; 6.3: idle is SCLK 0, SDATA 0 held by a
  pull-down (5.1: in the master);
- 6.2.1 / Figure 23: SSC = SDATA 1 for one SCLK period, then 0 for one, SCLK low; the
  command frame starts on the next rising edge;
- 6.1: MSB first; 6.2.2.1: command frame SA3..SA0 C7..C0 P; 6.2.2.2: data and address
  frames D7..D0 P; 6.2.3: odd parity over the frame (0x63 has P = 1, 0x4C has P = 0);
- 4.2.2.1 / 6.2.4: bus park: the device letting go drives SDATA 0 while SCLK is high and
  releases it at the falling edge; one at the end of every sequence and, in a read, one
  after the command or address frame (by the master);
- Table 12: Extended Register Write 0000 BC, Read 0010 BC (BC = bytes - 1), Register Write
  010 A, Read 011 A, Register 0 Write 1 D6..D0; 6.7.2: the address counts up per byte;
- 6.5: SID 0 is broadcast, writes only; Table 11: a command or address parity error
  drops the sequence, a data parity error only that byte; 6.2.2.3: No Response Frame =
  nine 0s;
- 6.8.3 / Table 14: USID programming by Register Writes of PRODUCT_ID (1Dh), MANUFACTURER
  ID[7:0] (1Eh) and {00, MID[9:8], USID} (1Fh) in order; Table 15: registers 1Ch..1Fh.
SPMI: the same frame layer (RFFE v1.10 Annex B, Table 25); state command codes from
Linux include/linux/spmi.h (RESET 10h, SLEEP 11h, SHUTDOWN 12h, WAKEUP 13h).
Only pins, host bytes and data memory addresses come from the firmware header. SCLK is
lowered to 1 MHz and below (the specification allows 32 kHz to 26 MHz). Results are
printed as 'RFFE ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import Edge, FallingEdge, First, ReadOnly, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Host, late, load, mem, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("RFFE_FW", os.path.join(HERE, "..", "firmware", "rffe.pe"))
SCLK, SDATA = 0, 1
M_HALF, S_MODE, S_STATE, S_SEQ, S_PERR, S_PRG, S_USID = range(7)
MBUF, SREG = 0xA0, 0xC0
PROD, MID = 0xC4, 0x102
PAD = 1         # clocks the pad rule delays a push-pull high from release (docs/dual_role.md)


def text():
    with open(FW, encoding="utf8") as f:
        return f.read()


# ---------------------------------------------------------------- RFFE model
def par(bits):
    """6.2.3: the parity bit that makes the number of ones in the frame odd."""
    return 1 - sum(bits) % 2


def byte_bits(v, n=8):
    return [(v >> (n - 1 - i)) & 1 for i in range(n)]


def cmd_frame(sa, c):
    b = byte_bits(sa, 4) + byte_bits(c)
    return b + [par(b)]


def data_frame(d):
    b = byte_bits(d)
    return b + [par(b)]


def frame_value(bits):
    """(value, parity good) of a 9-bit frame."""
    v = 0
    for x in bits[:8]:
        v = (v << 1) | x
    return v, sum(bits) % 2 == 1


class Recorder:
    """Every change of SCLK, SDATA and the chip's SDATA output enable, with clocks."""

    def __init__(self, b):
        self.b, self.ev = b, []
        cocotb.start_soon(self._run())

    async def _run(self):
        d = self.b.dut
        while True:
            await First(Edge(d.p0), Edge(d.p1), Edge(d.uio_oe))
            await ReadOnly()
            self.ev.append((now_clk(), int(d.p0.value), int(d.p1.value), int(d.uio_oe.value) >> SDATA & 1))


class ModelMaster:
    """RFFE master on SCLK and SDATA with a half period of `half_ps`; SDATA changes
    `chg_ps` after each rising edge; released SDATA is held low (the pull-down)."""

    def __init__(self, b, half_ps=1_000_000, chg_ps=50_000):
        self.b, self.h, self.chg = b, half_ps, chg_ps
        b.drive(SCLK, 0)
        b.drive(SDATA, 0)

    async def ssc(self):
        b = self.b
        await Timer(self.h, unit="ps")
        b.drive(SDATA, 1)
        await Timer(2 * self.h, unit="ps")
        b.drive(SDATA, 0)
        await Timer(2 * self.h, unit="ps")

    async def bit(self, v):
        """Drive one bit: SCLK up, SDATA after chg, SCLK down; returns SDATA at the fall."""
        b = self.b
        b.drive(SCLK, 1)
        if v is not None:
            await Timer(self.chg, unit="ps")
            b.drive(SDATA, v)
            await Timer(self.h - self.chg, unit="ps")
        else:
            await Timer(self.h, unit="ps")
        got = b.level(SDATA)
        b.drive(SCLK, 0)
        await Timer(self.h, unit="ps")
        return got

    async def bits(self, bits):
        for v in bits:
            await self.bit(v)

    async def park(self):
        """Bus park by the master: 0 while SCLK is high, then released (pull-down)."""
        await self.bit(0)

    async def read_frames(self, n):
        out = []
        for _ in range(n):
            fb = [await self.bit(None) for _ in range(9)]
            out.append(frame_value(fb))
        await self.bit(None)          # the slave's bus park
        return out

    async def seq(self, sa, c, frames=(), read=0, bad_cmd_parity=False):
        await self.ssc()
        cf = cmd_frame(sa, c)
        if bad_cmd_parity:
            cf[-1] ^= 1
        await self.bits(cf)
        for f in frames:
            await self.bits(f)
        if read:
            await self.park()
            return await self.read_frames(read)
        await self.park()
        return None

    async def reg_write(self, sa, a, d, bad=False):
        f = data_frame(d)
        if bad:
            f[-1] ^= 1
        await self.seq(sa, 0x40 | a, [f])

    async def reg_read(self, sa, a):
        return (await self.seq(sa, 0x60 | a, read=1))[0]

    async def reg0_write(self, sa, d):
        await self.seq(sa, 0x80 | d)

    async def ext_write(self, sa, a, data, bad_at=None):
        fr = [data_frame(a)]
        for i, d in enumerate(data):
            f = data_frame(d)
            if i == bad_at:
                f[-1] ^= 1
            fr.append(f)
        await self.seq(sa, len(data) - 1, fr)

    async def ext_read(self, sa, a, n):
        return await self.seq(sa, 0x20 | (n - 1), [data_frame(a)], read=n)


class ModelSlave:
    """RFFE slave (USID `usid`, registers `regs`): waits for an SSC (SDATA rising while
    SCLK is low), reads frames at falling edges, answers reads on rising edges with its
    own bus park. Records every sequence as (sa, command, [frames])."""

    def __init__(self, b, usid, regs, bad_read_parity=False):
        self.b, self.usid, self.regs = b, usid, regs
        self.log, self.errors, self.bad = [], [], bad_read_parity
        cocotb.start_soon(self._run())

    async def _fall_bit(self):
        await RisingEdge(self.b.line(SCLK))
        await FallingEdge(self.b.line(SCLK))
        return self.b.level(SDATA)

    async def _frame(self, n):
        return [await self._fall_bit() for _ in range(n)]

    async def _send(self, d, bad=False):
        b = self.b
        f = data_frame(d)
        if bad:
            f[-1] ^= 1
        for v in f:
            await RisingEdge(b.line(SCLK))
            await Timer(20_000, unit="ps")
            b.drive(SDATA, v)
            await FallingEdge(b.line(SCLK))
        await RisingEdge(b.line(SCLK))       # bus park
        await Timer(20_000, unit="ps")
        b.drive(SDATA, 0)
        await FallingEdge(b.line(SCLK))
        b.drive(SDATA, 0)                    # released: the pull-down holds 0

    async def _run(self):
        b = self.b
        sclk, sdata = b.line(SCLK), b.line(SDATA)
        while True:
            await RisingEdge(sdata)
            if b.level(SCLK):
                continue
            await FallingEdge(sdata)
            if b.level(SCLK):
                self.errors.append("SSC: SCLK rose before SDATA fell")
                continue
            cf = await self._frame(13)
            sa = sum(cf[i] << (3 - i) for i in range(4))
            c = sum(cf[4 + i] << (7 - i) for i in range(8))
            if sum(cf) % 2 != 1:
                self.errors.append(f"command frame parity {cf}")
            entry = (sa, c, [])
            self.log.append(entry)
            if c & 0x80:
                await self._fall_bit()              # bus park
            elif c & 0xE0 == 0x40:
                entry[2].append(frame_value(await self._frame(9)))
                await self._fall_bit()
            elif c & 0xE0 == 0x60:
                a = c & 0x1F
                await self._fall_bit()              # the master's bus park
                await self._send(self.regs.get(a, 0), self.bad)
            elif c & 0xF0 == 0x00:
                for _ in range((c & 0xF) + 2):
                    entry[2].append(frame_value(await self._frame(9)))
                await self._fall_bit()
            elif c & 0xF0 == 0x20:
                a = frame_value(await self._frame(9))
                entry[2].append(a)
                await self._fall_bit()
                for i in range((c & 0xF) + 1):
                    for v in data_frame(self.regs.get(a[0] + i, 0)):
                        await RisingEdge(sclk)
                        await Timer(20_000, unit="ps")
                        b.drive(SDATA, v)
                        await FallingEdge(sclk)
                await RisingEdge(sclk)
                await Timer(20_000, unit="ps")
                b.drive(SDATA, 0)
                await FallingEdge(sclk)
            else:
                await self._fall_bit()              # command alone, bus park


def sdata_changes(rec):
    """SDATA changes with the SCLK level at that moment: (clock, sdata, sclk)."""
    out, prev = [], None
    for c, k, d, oe in rec.ev:
        if prev is not None and d != prev:
            out.append((c, d, k))
        prev = d
    return out


def check_master_wave(rec, half_clk):
    """Chip master: SCLK high and low exactly half_clk; every SSC is SDATA 1 then 0 for
    one SCLK period each with SCLK low (the 1 one clock shorter by the pad rule), the first
    rising edge one period after; every other SDATA change while SCLK is high; the chip
    releases SDATA within 2 clocks after a falling edge (bus park). Returns (number of
    SSCs, release delays)."""
    ev = rec.ev
    first = next(i for i, e in enumerate(ev) if e[1] == 0)   # from the firmware's first SCLK low
    ev = ev[first:]
    sclk = [(c, k) for i, (c, k, d, oe) in enumerate(ev) if i == 0 or k != ev[i - 1][1]]
    hi = {b[0] - a[0] for a, b in zip(sclk, sclk[1:]) if a[1] == 1}
    assert hi == {half_clk}, f"SCLK high times {sorted(hi)}"
    lo = {b[0] - a[0] for a, b in zip(sclk, sclk[1:]) if a[1] == 0 and b[0] - a[0] < 4 * half_clk}
    bad = [a[0] for a, b in zip(sclk, sclk[1:]) if a[1] == 0 and half_clk < b[0] - a[0] < 4 * half_clk]
    if bad:
        i = [a[0] for a in sclk].index(bad[0])
        ctx = [(c - bad[0], k) for c, k in sclk[max(0, i - 30):i + 4]]
        dch = [(c - bad[0], d) for c, d, k in sdata_changes(rec) if abs(c - bad[0]) < 1600]
    assert lo <= {half_clk}, f"SCLK low times inside sequences {sorted(lo)}: {ctx} sdata {dch}"
    ch = [x for x in sdata_changes(rec) if x[0] >= ev[0][0]]
    nssc, i = 0, 0
    while i < len(ch):
        c, d, k = ch[i]
        if k == 1:
            i += 1
            continue
        # a change while SCLK is low: must be an SSC. It rises from the idle bus (SDATA
        # released, held low by the pull-down), and the pad rule (docs/dual_role.md, Pad
        # timing) enables a push-pull high from release one clock after the instruction:
        # the 1 lasts one SCLK period less one clock. 6.2.1 asks for one SCLKint period
        # and gives no tolerance (266: SCLKint to SCLK timing is implementation-specific);
        # the nearest numeric limit, the SCLK duty cycle of Table 2 (45 to 55 %), lets an
        # edge sit 5 % of the period off.
        assert d == 1 and i + 1 < len(ch), f"SDATA {d} at clock {c} while SCLK low"
        c2, d2, k2 = ch[i + 1]
        assert d2 == 0 and k2 == 0 and c2 - c == 2 * half_clk - PAD, f"SSC high {c2 - c} clocks"
        assert abs(c2 - c - 2 * half_clk) <= 0.05 * 2 * half_clk, f"SSC high {c2 - c} clocks"
        rise = next(cc for cc, kk in sclk if cc > c2 and kk == 1)
        assert rise - c2 == 2 * half_clk, f"SSC low {rise - c2} clocks"
        nssc += 1
        i += 2
    rel = []
    for j, (c, k, d, oe) in enumerate(ev):
        if j and ev[j - 1][3] == 1 and oe == 0:
            fall = max(cc for cc, kk in sclk if cc <= c and kk == 0)
            rel.append(c - fall)
            assert d == 0, "SDATA released while high"
    assert rel and max(rel) <= 2, f"release after the falling edge {sorted(set(rel))} clocks"
    return nssc, sorted(set(rel))


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_rffe_model(dut):
    """The model alone: the parity examples of 6.2.3, frame layouts, command codes."""
    assert data_frame(0x63)[-1] == 1 and data_frame(0x4C)[-1] == 0
    assert cmd_frame(0x5, 0x41) == [0, 1, 0, 1, 0, 1, 0, 0, 0, 0, 0, 1, 1]
    assert all(sum(data_frame(v)) % 2 == 1 for v in range(256))
    assert frame_value(data_frame(0xA5)) == (0xA5, True)
    dut._log.info("RFFE model: parity of 0x63 is 1 and of 0x4C is 0 (6.2.3), frames odd for all bytes")


async def start_slave(dut, usid=5, regs=None, mode=0):
    b = Bench(dut)
    await b.start()
    m = ModelMaster(b)
    rec = Recorder(b)
    r = {i: (i * 7 + 3) & 0xFF for i in range(0x1C)}
    r.update({0x1C: 0, 0x1D: PROD, 0x1E: MID & 0xFF, 0x1F: ((MID >> 8) << 4) | usid})
    if regs:
        r.update(regs)
    data = {SREG + i: v for i, v in r.items()}
    data.update({S_MODE: mode, S_STATE: 0, S_SEQ: 0, S_PERR: 0, S_PRG: 0, S_USID: 0})
    words, _ = await load(b, text(), 2, data=data)
    await Timer(20, unit="us")
    return b, m, rec, r, words


def check_slave_wave(rec):
    """Chip slave: it drives SDATA only after rising edges and changes it only while
    SCLK is high; it lets go after a falling edge. Returns the release delays."""
    rel, drive = [], []
    sclk_hist = []
    for j, (c, k, d, oe) in enumerate(rec.ev):
        if j and k != rec.ev[j - 1][1]:
            sclk_hist.append((c, k))
        if j and oe != rec.ev[j - 1][3]:
            last = sclk_hist[-1]
            if oe:
                assert last[1] == 1, f"slave drives at {c} while SCLK low"
                drive.append(c - last[0])
            else:
                assert last[1] == 0, f"slave lets go at {c} while SCLK high"
                rel.append(c - last[0])
        if j and d != rec.ev[j - 1][2] and oe and rec.ev[j - 1][3]:
            assert k == 1, f"slave changes SDATA at {c} while SCLK low"
    return sorted(set(drive)), sorted(set(rel))


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_rffe_slave(dut):
    """Hart 1 alone (USID 5), model master at 500 kHz: Register Write and Read, Register 0
    Write, Extended Write of 4 and Read of 4 (two of them above 1Fh: No Response Frames),
    broadcast write, broadcast read ignored, another USID ignored, a command parity error,
    a data parity error inside an Extended Write, the USID programmed to 9 and used."""
    b, m, rec, regs, words = await start_slave(dut)
    h = Host(b)
    await m.reg_write(5, 0x03, 0xA7)
    assert await m.reg_read(5, 0x03) == (0xA7, True)
    await m.reg0_write(5, 0x55)
    r0 = (await h.mem(SREG))[0]
    assert r0 == (regs[0] & 0x80) | 0x55, f"register 0 {r0:02x}"
    await m.ext_write(5, 0x08, [1, 2, 3, 4])
    assert (await h.mem(SREG + 8, 4)) == [1, 2, 3, 4]
    got = await m.ext_read(5, 0x1E, 4)
    assert got == [(MID & 0xFF, True), (((MID >> 8) << 4) | 5, True), (0, False), (0, False)], got
    await m.reg_write(0, 0x04, 0x3C)              # broadcast write
    assert (await h.mem(SREG + 4))[0] == 0x3C
    before = await h.mem(SREG, 32)
    await m.seq(0, 0x60 | 0x04, read=1)           # broadcast read: no answer
    await m.reg_write(6, 0x04, 0x99)              # another slave
    await m.seq(5, 0x40 | 0x05, [data_frame(0x11)], bad_cmd_parity=True)
    after = await h.mem(SREG, 32)
    assert after == before, "a write went through that should not"
    perr0 = (await h.mem(S_PERR))[0]
    await m.ext_write(5, 0x10, [0xA1, 0xA2, 0xA3], bad_at=1)
    assert (await h.mem(SREG + 0x10, 3)) == [0xA1, before[0x11], 0xA3]
    perr = (await h.mem(S_PERR))[0]
    assert perr == perr0 + 1 == 2, f"parity errors {perr0} {perr}"
    # USID programming, method 1: 1Dh, 1Eh, 1Fh in order
    await m.reg_write(5, 0x1D, PROD)
    await m.reg_write(5, 0x1E, MID & 0xFF)
    await m.reg_write(5, 0x1F, ((MID >> 8) << 4) | 9)
    assert await m.reg_read(9, 0x1F) == (((MID >> 8) << 4) | 9, True)
    assert (await h.mem(S_USID))[0] == 9
    # the wrong order does nothing
    await m.reg_write(9, 0x1E, MID & 0xFF)
    await m.reg_write(9, 0x1D, PROD)
    await m.reg_write(9, 0x1F, ((MID >> 8) << 4) | 3)
    assert await m.reg_read(9, 0x03) == (0xA7, True)
    seq = (await h.mem(S_SEQ))[0]
    await h.stop()
    drive, rel = check_slave_wave(rec)
    assert await late(b) == (0, 0)
    dut._log.info(f"RFFE slave 500 kHz: writes, reads, Register 0, extended 4+4 with No Response "
                  f"Frames above 1Fh, broadcast, foreign USID, parity errors (count {perr}), USID 5 -> 9 "
                  f"by 1Dh/1Eh/1Fh and not by the wrong order; {seq} sequences taken; the slave drives "
                  f"{drive} clocks after a rising edge and lets go {rel} after a falling edge; words {len(words)}")


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_rffe_slave_speed(dut):
    """Hart 1 alone: the same write/read pair at SCLK 1 MHz, 833 kHz and 714 kHz; the
    fastest rate with every sequence right is reported (writes and reads)."""
    b, m, rec, regs, words = await start_slave(dut)
    h = Host(b)
    res = {}
    for half in (500_000, 600_000, 700_000):
        m.h = half
        ok = True
        for a, d in ((0x02, 0x5A), (0x07, 0xC3)):
            await m.reg_write(5, a, d)
            ok &= (await m.reg_read(5, a)) == (d, True)
        await m.ext_write(5, 0x10, [0x11, 0x22])
        ok &= (await m.ext_read(5, 0x10, 2)) == [(0x11, True), (0x22, True)]
        res[round(1e9 / (2 * half))] = ok
    await h.stop()
    assert res[714], f"results {res}"
    dut._log.info(f"RFFE slave speed: SCLK kHz -> all right: {res}")


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_rffe_spmi_state(dut):
    """Hart 1 in SPMI mode: SLEEP and WAKEUP (11h, 13h) taken, also broadcast; in RFFE
    mode the same code is reserved and ignored."""
    b, m, rec, regs, _ = await start_slave(dut, mode=1)
    h = Host(b)
    await m.seq(5, 0x11)
    assert (await h.mem(S_STATE))[0] == 0x11
    await m.seq(0, 0x13)
    assert (await h.mem(S_STATE))[0] == 0x13
    await m.seq(5, 0x1A)                          # TRANSFER_BUS_OWNERSHIP: not taken
    assert (await h.mem(S_STATE))[0] == 0x13
    await h.stop()
    b2 = b
    await b2.xfer([0x01, 0])
    await b2.xfer([0x12, S_MODE, 0, 0])
    await b2.xfer([0x01, 4])
    await b2.xfer([0x01, 2])
    await m.seq(5, 0x12)
    assert (await mem(b2, S_STATE))[0] == 0, "RFFE mode took a state command"
    dut._log.info("RFFE SPMI state commands: SLEEP and broadcast WAKEUP taken in SPMI mode, 1Ah not, "
                  "SHUTDOWN ignored in RFFE mode")


async def start_master(dut, half=0, usid=5, bad=False):
    b = Bench(dut)
    await b.start()
    b.drive(SDATA, 0)                            # the pull-down
    regs = {i: (0x30 + i) for i in range(32)}
    slv = ModelSlave(b, usid, regs, bad_read_parity=bad)
    rec = Recorder(b)
    words, _ = await load(b, text(), 1, data={M_HALF: half})
    return b, slv, rec, regs, words


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_rffe_master(dut):
    """Hart 0 alone at its default 500 kHz, model slave USID 5: every host command; the
    model decodes the sequences and checks parity; SSC, SCLK, data change and bus park
    timing checked on the recorded edges."""
    b, slv, rec, regs, words = await start_master(dut)
    h = Host(b)
    h.out += [1, 5, 0x03, 0xA7]
    h.out += [2, 5, 0x04]
    h.out += [3, 5, 0x55]
    h.out += [4, 5, 0x10, 3, 0xDE, 0xAD, 0xBE]
    h.out += [5, 5, 0x08, 4]
    h.out += [6, 5, 0x11]
    await h.wait_got(1 + 2 + 1 + 1 + 5 + 1, 2000)
    await h.stop()
    want = [0, 0, 0x34, 0, 0, 0, 0x38, 0x39, 0x3A, 0x3B, 0]
    assert h.got == want, f"answers {h.got}"
    lg = slv.log
    assert [(sa, c) for sa, c, _ in lg] == [(5, 0x43), (5, 0x64), (5, 0xD5), (5, 0x02), (5, 0x23), (5, 0x11)], lg
    assert lg[0][2] == [(0xA7, True)]
    assert lg[3][2] == [(0x10, True), (0xDE, True), (0xAD, True), (0xBE, True)]
    assert lg[4][2] == [(0x08, True)]
    assert not slv.errors, slv.errors
    nssc, rel = check_master_wave(rec, 50)
    assert nssc == 6
    assert await late(b) == (0, 0)
    dut._log.info(f"RFFE master 500 kHz: 6 sequences decoded by the model with odd parity; answers {h.got}; "
                  f"SCLK high and low 50 clocks; {nssc} SSCs high {100 - PAD} clocks (one SCLK period less the "
                  f"pad rule's clock) and low 100; SDATA "
                  f"released {rel} clocks after the falling edge; words {len(words)}")


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_rffe_master_fast(dut):
    """Hart 0 alone at half period 13 ticks (962 kHz), and a read with a wrong parity from
    the model: status 1."""
    b, slv, rec, regs, _ = await start_master(dut, half=13, bad=True)
    h = Host(b)
    h.out += [1, 5, 0x02, 0x77]
    h.out += [2, 5, 0x02]
    await h.wait_got(3, 2000)
    await h.stop()
    assert h.got == [0, 1, 0x32], h.got
    assert slv.log[0][2] == [(0x77, True)]
    nssc, rel = check_master_wave(rec, 26)
    assert await late(b) == (0, 0)
    dut._log.info(f"RFFE master 962 kHz: write decoded, read with even parity reported as status 1; "
                  f"SCLK half 26 clocks; late flag 0")


@cocotb.test(timeout_time=40, timeout_unit="ms")
@no_late_at_end
async def test_rffe_loopback(dut):
    """Both harts on the same two pins: the master writes and reads the slave, programs
    its USID from 5 to 12 and reads it back on the new one."""
    b = Bench(dut)
    await b.start()
    b.drive(SDATA, 0)
    rec = Recorder(b)
    data = {SREG + i: i for i in range(0x1D)}
    data.update({SREG + 0x1D: PROD, SREG + 0x1E: MID & 0xFF, SREG + 0x1F: ((MID >> 8) << 4) | 5,
                 M_HALF: 0, S_MODE: 0, S_SEQ: 0, S_PERR: 0, S_PRG: 0})
    words, _ = await load(b, text(), 3, data=data)
    h = Host(b)
    h.out += [1, 5, 0x06, 0x66, 2, 5, 0x06]
    h.out += [4, 5, 0x0A, 2, 0x12, 0x34, 5, 5, 0x0A, 3]
    h.out += [1, 5, 0x1D, PROD, 1, 5, 0x1E, MID & 0xFF, 1, 5, 0x1F, ((MID >> 8) << 4) | 12]
    h.out += [2, 12, 0x06]
    await h.wait_got(1 + 2 + 1 + 4 + 3 + 2, 4000)
    await h.stop()
    assert h.got == [0, 0, 0x66, 0, 0, 0x12, 0x34, 0x0C, 0, 0, 0, 0, 0x66], h.got
    assert (await mem(b, S_PERR))[0] == 0
    assert await late(b) == (0, 0)
    dut._log.info(f"RFFE loopback: write/read, extended write 2 and read 3, USID 5 -> 12 and read on 12: "
                  f"{h.got}; no parity errors; words {len(words)}")
