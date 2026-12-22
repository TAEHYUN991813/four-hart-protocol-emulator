# Microchip tinyAVR 1-series 데이터시트 33장(UPDI)으로 쓴 독립 UPDI target 모델로 updi.pe(programmer)의 활성화, 8E2 문자, SYNCH, BREAK, LDCS/STCS, SIB 읽기를 clock 단위로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/updi.md), COCOTB_TEST_MODULES=test_updi;
UPDI_FW selects another firmware file (controls).

The target model is written from the Microchip ATtiny417/814/816/817 data sheet
(DS40002288A, 2020), chapter 33 "UPDI - Unified Program and Debug Interface" and 36.21
"UPDI Timing", not from the firmware:
- 33.3.1, Figure 33-3: a DATA frame is a start bit, 8 data bits, an even parity bit and
  two stop bits; IDLE is 12 or more high bits, BREAK 12 or more low bits; SYNCH is 55h
  and sets the baud rate; a wrong parity or stop bit is an error (PESIG 1 or 2,
  Table 33-7).
- 33.3.1.2: two BREAKs bring the UPDI back from any state; 33.3.2.3: in the error state
  only a BREAK is taken; recovery = BREAK, SYNCH, LDCS of STATUSB (PESIG), which clears
  it on read.
- 33.3.2.1.1, Figure 33-4 and Table 36-36: the programmer pulls the line low for 0.2 to
  1 us (TDeb0); the UPDI then holds it low 10 to 200 us (TUPDI); the programmer leaves
  it released for 200 us to 14 ms (TDebZ) before the SYNCH; no SYNCH within 65536 UPDI
  clocks (16.4 ms at 4 MHz) disables the UPDI.
- 33.3.2.4: the UPDI waits GTVAL guard bits (CTRLA, 128 after reset, 2 for GTVAL 6)
  before answering; the programmer should leave at least one idle bit after it.
- 33.3.3, Figure 33-7: LDCS = 100 0 aaaa, STCS = 110 0 aaaa (no answer), KEY = 111 0 0
  S CC (S = 1: send the SIB, CC = 01: 16 bytes); every instruction after a SYNCH.
- 33.3.7, Figure 33-19: SIB bytes 0..6 Family_ID, 7 reserved, 8..10 NVM_VERSION,
  11..13 OCD_VERSION, 14 reserved, 15 DBG_OSC_FREQ, as ASCII.
- 33.5: STATUSA 00h (UPDIREV in bits 7..4), STATUSB 01h (PESIG), CTRLA 02h (GTVAL 2..0).
Only the host interface (command bytes, answers, data memory addresses) is taken from
docs/updi.md. Results are printed as 'UPDI ...' lines.
"""
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, FallingEdge, First, ReadOnly, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import CLK_PS, Bench  # noqa: E402

FW = os.environ.get("UPDI_FW", os.path.join(HERE, "..", "firmware", "updi.pe"))
UPDI = 0
SIB_TEXT = b"tinyAVR P:0D:1-3"
GT_BITS = {0: 128, 1: 64, 2: 32, 3: 16, 4: 8, 5: 4, 6: 2}


def now():
    return get_sim_time("ps")


def parity(v):
    return bin(v).count("1") & 1


class Target:
    """UPDI target (chapter 33): open drain on the line, the chip's drive seen through
    uio_oe. Records the programmer's frames with clock times."""

    def __init__(self, b, t_updi_us=50, rev=1):
        self.b, self.dut = b, b.dut
        self.line = b.line(UPDI)
        self.t_updi, self.rev = t_updi_us, rev
        self.state = "off"
        self.regs = {0: rev << 4, 1: 0, 2: 0, 3: 0}
        self.bit_ps = None
        self.log, self.frames, self.errors = [], [], []
        self.chip = []                 # (clock, chip pulls low?)
        self.bad_parity_next = False   # answer the next LDCS with a wrong parity
        self.flag_rx_error = False     # take the next received frame as a parity error
        self.last_tx_end = None
        self.tx_ends = []              # end of every frame the target sent (ps)
        cocotb.start_soon(self._chipwatch())
        cocotb.start_soon(self._run())

    async def _chipwatch(self):
        while True:
            await Edge(self.dut.uio_oe)
            await ReadOnly()
            self.chip.append((round(now() / CLK_PS), int(self.dut.uio_oe.value) & 1))

    def pull(self, low):
        self.b.drive(UPDI, 0 if low else None)

    async def release(self):
        """Let go and wait 1 ns, so the line's new level is seen by the next look."""
        self.pull(False)
        await Timer(1, unit="ns")

    def level(self):
        return self.b.level(UPDI)

    async def _fall(self, timeout_ps=None):
        if self.level() == 0:
            return True
        if timeout_ps is None:
            await FallingEdge(self.line)
            return True
        r = await First(FallingEdge(self.line), Timer(timeout_ps, unit="ps"))
        return not isinstance(r, Timer)

    async def _frame(self):
        """A frame from the programmer, from its start bit: (value, parity ok, stops ok)
        or 'break' when the line stays low for 12 bits or more."""
        t0 = now()
        bits = []
        for k in range(1, 12):
            await Timer(round((k + 0.5) * self.bit_ps - (now() - t0)), unit="ps")
            bits.append(self.level())
        if not any(bits[:9]) and bits[9] == 0 and bits[10] == 0:
            while self.level() == 0:
                await RisingEdge(self.line)
            n = (now() - t0) / self.bit_ps
            return ("break", n)
        v = sum(b << i for i, b in enumerate(bits[:8]))
        self.frames.append((t0, v))
        return (v, (sum(bits[:9]) & 1) == 0, bits[9] == 1 and bits[10] == 1)

    async def _send(self, v, bad=False):
        if self.last_rx_end is not None:
            gap = (now() - self.last_rx_end) / self.bit_ps
            self.log.append(("gt", round(gap, 2)))
        for bit in [0] + [v >> i & 1 for i in range(8)] + [parity(v) ^ bad, 1, 1]:
            self.pull(bit == 0)
            await Timer(round(self.bit_ps), unit="ps")
        await self.release()
        self.last_tx_end = now()
        self.tx_ends.append(now())

    async def _guard(self):
        await Timer(round(GT_BITS[self.regs[2] & 7] * self.bit_ps), unit="ps")

    async def _run(self):
        self.last_rx_end = None
        while True:
            if self.state == "off":
                await self._fall()
                t0 = now()
                await Timer(50, unit="ns")
                self.pull(True)                       # the edge detector holds the line low
                await Timer(self.t_updi, unit="us")
                drv = [c for c in self.chip if c[0] * CLK_PS >= t0 - 1000]
                tdeb0 = (drv[1][0] - drv[0][0]) * CLK_PS / 1e6 if len(drv) >= 2 else None
                await self.release()
                t_rel = now()
                ok = await self._fall(round(16.4e9))
                if not ok:
                    self.log.append(("enable", "no SYNCH"))
                    continue
                t_deb_rel = drv[1][0] * CLK_PS if len(drv) >= 2 else t_rel
                tdebz = (now() - t_deb_rel) / 1e6          # from the programmer's release
                # SYNCH: falling edges at 0, 2, 4, 6, 8 bit times
                t_s = now()
                falls = [t_s]
                for _ in range(4):
                    await FallingEdge(self.line)
                    falls.append(now())
                bit = (falls[-1] - falls[0]) / 8
                await RisingEdge(self.line)
                self.bit_ps = bit
                await Timer(round(2.5 * bit), unit="ps")
                self.log.append(("enable", tdeb0, round(tdebz, 1), round(1e12 / bit)))
                self.state = "idle"
                self.last_rx_end = now()
                self.need_sync = False
                continue
            if not await self._fall(round(30e9)):
                continue
            r = await self._frame()
            if r[0] == "break":
                self.log.append(("break", round(r[1], 1)))
                self.regs[2] = 0
                self.state = "sync"
                await Timer(round(1 * self.bit_ps), unit="ps")
                continue
            v, pok, sok = r
            self.last_rx_end = now() + self.bit_ps / 2
            if self.flag_rx_error:
                pok, self.flag_rx_error = False, False
            if self.state == "err":
                continue
            if not (pok and sok):
                self.regs[1] = 1 if not pok else 2
                self.state = "err"
                self.errors.append(v)
                continue
            if self.state == "sync":
                if v != 0x55:
                    continue
                self.state = "inst"
                continue
            if self.state == "idle":                  # right after the enable SYNCH
                self.state = "inst"
            if v == 0x55 and self.state == "inst":
                continue
            self.log.append(("inst", v))
            op = v >> 5
            if op == 0b100:                           # LDCS
                a = v & 0xF
                await self._guard()
                val = self.regs.get(a, 0)
                await self._send(val, bad=self.bad_parity_next)
                self.bad_parity_next = False
                if a == 1:
                    self.regs[1] = 0                  # PESIG cleared on read
            elif op == 0b110:                         # STCS
                await self._fall()
                d, pok, sok = await self._frame()
                self.last_rx_end = now() + self.bit_ps / 2
                if pok and sok:
                    self.regs[v & 0xF] = d
            elif v == 0xE5:                           # KEY, SIB, 16 bytes
                await self._guard()
                for c in SIB_TEXT:
                    await self._send(c)
                    self.last_rx_end = None
            self.state = "sync"
            self.last_rx_end = now()


def chip_frames(t, bit_clk):
    """The programmer's frames from its drive changes: every change on the bit grid of
    its frame; returns the frame starts in clocks."""
    starts, bad = [], []
    i = 0
    while i < len(t.chip):
        c0, on = t.chip[i]
        if on and i + 1 < len(t.chip) and t.chip[i + 1][0] - c0 < bit_clk // 2:
            i += 2                                 # the enable pulse
            continue
        if on:
            j = i
            while j + 1 < len(t.chip) and t.chip[j + 1][0] - c0 <= 11 * bit_clk:
                j += 1
            for c, _ in t.chip[i:j + 1]:
                if (c - c0) % bit_clk:
                    bad.append(c - c0)
            starts.append(c0)
            i = j + 1
        else:
            i += 1
    return starts, bad


async def boot(dut, settings=None):
    b = Bench(dut)
    await b.start()
    with open(FW, encoding="utf8") as f:
        words, labels = assemble(f.read())
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x12, 0x00] + [0] * 8)
    for addr, data in (settings or {}).items():
        await b.xfer([0x12, addr] + list(data))
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])
    await ClockCycles(dut.clk, 40)
    return b, len(words)


async def mem(b, addr, n=1):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def late(b):
    return (await b.status())[3] >> 3 & 1


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_updi_session(dut):
    """Enable, LDCS STATUSA, STCS CTRLA (guard time 2 bits), LDCS CTRLA, KEY with SIB;
    the enable pulse, TDebZ, the SYNCH baud, every frame 8E2 with every edge on its bit
    grid, at least one idle bit before each programmer frame after the target spoke."""
    b, words = await boot(dut)
    t = Target(b)
    await b.send([0x01])
    st, a = await b.recv(2, 10)
    assert (st, a) == (0, 0x10), f"STATUSA {st} {a:#x}"
    await b.send([0x04, 0x02, 0x06])
    assert (await b.recv(1, 10))[0] == 0
    await b.send([0x03, 0x02])
    st, c = await b.recv(2, 10)
    assert (st, c) == (0, 0x06) and t.regs[2] == 6, (st, c)
    await b.send([0x05])
    st, n = await b.recv(2, 20)
    sib = bytes(await mem(b, 0xA0, 16))
    assert (st, n) == (0, 16) and sib == SIB_TEXT, (st, n, sib)
    en = [x for x in t.log if x[0] == "enable"][0]
    _, tdeb0, tdebz, baud = en
    assert 0.2 <= tdeb0 <= 1.0, f"TDeb0 {tdeb0} us"
    assert 200 <= tdebz <= 14000, f"TDebZ {tdebz} us"
    bit_clk = 800
    starts, bad = chip_frames(t, bit_clk)
    assert not bad, f"edges off the bit grid: {bad[:5]}"
    gts = [x[1] for x in t.log if x[0] == "gt"]
    insts = [x[1] for x in t.log if x[0] == "inst"]
    assert insts == [0x80, 0xC2, 0x82, 0xE5], [hex(v) for v in insts]
    idle = []                                   # programmer start bits after a target frame
    for s in starts:
        prev = [e for e in t.tx_ends if e < s * CLK_PS]
        if prev and s * CLK_PS - prev[-1] < 20 * bit_clk * CLK_PS:
            idle.append((s * CLK_PS - prev[-1]) / (bit_clk * CLK_PS))
    assert idle and min(idle) >= 1, f"idle bits before the programmer's frames {idle}"
    assert await late(b) == 0
    dut._log.info(f"UPDI session: TDeb0 {tdeb0:.2f} us, TDebZ {tdebz:.1f} us, SYNCH {baud} bit/s; STATUSA 10h, "
                  f"CTRLA written and read 06h, SIB '{sib.decode()}'; instructions {[hex(v) for v in insts]}; "
                  f"{len(starts)} programmer frames, every edge on the {bit_clk}-clock grid; at least "
                  f"{min(idle):.2f} idle bits after a target frame; target guard before answers {sorted(set(gts))} "
                  f"bits; words {words}")


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_updi_errors(dut):
    """An answer with a wrong parity (status 2); the target put in its error state
    (instructions ignored, status 1); recovery with two BREAKs, SYNCH and LDCS STATUSB
    (PESIG 1, then cleared)."""
    b, _ = await boot(dut)
    t = Target(b)
    await b.send([0x01])
    assert await b.recv(2, 10) == [0, 0x10]
    t.bad_parity_next = True
    await b.send([0x03, 0x00])
    st, _ = await b.recv(2, 10)
    assert st == 2, f"wrong parity reported {st}"
    t.flag_rx_error = True                       # the next instruction byte goes wrong
    await b.send([0x03, 0x00])
    st, _ = await b.recv(2, 20)
    assert st == 1 and t.state == "err", f"error state: status {st}, model {t.state}"
    await b.send([0x03, 0x00])
    assert (await b.recv(2, 20))[0] == 1, "answered in the error state"
    await b.send([0x02])
    st, sig = await b.recv(2, 20)
    breaks = [x[1] for x in t.log if x[0] == "break"]
    assert st == 0 and sig == 1 and len(breaks) >= 2 and min(breaks) >= 12, (st, sig, breaks)
    await b.send([0x03, 0x01])
    assert await b.recv(2, 10) == [0, 0], "PESIG not cleared by the read"
    assert await late(b) == 0
    dut._log.info(f"UPDI errors: a wrong parity reported 2; in the error state the target ignored two LDCS "
                  f"(status 1); recovery: BREAKs of {breaks} bits, STATUSB PESIG 1, then 0")


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_updi_absent(dut):
    """No target: the enable gets no answer (status 1)."""
    b, _ = await boot(dut)
    await b.send([0x01])
    st, _ = await b.recv(2, 10)
    assert st == 1, f"status {st}"
    dut._log.info("UPDI absent: no target, the enable answered status 1")
