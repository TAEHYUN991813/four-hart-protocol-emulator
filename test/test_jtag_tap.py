# IEEE 1149.1 로 쓴 독립 JTAG host 모델과 TAP 기준 모델로 jtag_tap.pe(TAP 대상)를 검증하고, 최고 TCK 와 jtag.pe 와의 한 칩 루프백을 재는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/jtag_tap.md), COCOTB_TEST_MODULES=test_jtag_tap.

IEEE Std 1149.1 itself was not available. The models follow two Texas Instruments
documents that describe it (both state that they follow IEEE Std 1149.1-1990):
- [P] "IEEE Std 1149.1 (JTAG) Testability Primer", SSYA002C, 1997, chapter 3:
  Figure 3-3 TAP controller state diagram (TMS at the rising edge of TCK); "TMS and TDI
  are sampled on the rising edge of TCK, while TDO changes on the falling edge of TCK";
  Test-Logic-Reset is reached with TMS high and five or more TCKs; the IR capture value
  has the two least significant bits 01; BYPASS is all ones and selects a one-bit
  register; the IDCODE register is 32 bits, bit 0 = 1, and is selected after the TAP
  is reset ("access ... immediately available ... after the TAP has been reset").
- [S] SN54/74BCT8244A data sheet, SCBS042E, 1996, "state diagram description" and
  "bypass register": capture on the rising edge of TCK that leaves Capture-xR; on the
  first falling edge in Shift-xR TDO becomes active with the LSB of the register; the
  first shift is on the first rising edge after entering Shift-xR and the last on the
  rising edge that leaves it; on the first falling edge after entering Exit1-xR TDO
  goes back to high impedance; Update-xR acts on the falling edge after entering it;
  in Test-Logic-Reset the IR selects IDCODE (or BYPASS); the bypass register captures
  a logic 0 in Capture-DR.
The host model drives TMS and TDI on the falling edge of TCK, samples TDO on the rising
edge and parks TCK low. The reference TAP below is written from these rules; only the
host interface of jtag_tap.pe (instruction codes, the IDCODE address in the data memory,
the USER capture from gpi and update to gpo, the IR capture value 0001 beyond its two
LSBs) is taken from its document. A bus monitor checks, at every rising edge of TCK,
that TDO is driven only in Shift-IR / Shift-DR and equals the reference, and that TDO
(level or enable) never changes while TCK is high. Results are printed as 'TAP ...'.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, FallingEdge, First, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402

FW_DIR = os.path.join(HERE, "..", "firmware")
TAP_FW = os.environ.get("TAP_FW", os.path.join(FW_DIR, "jtag_tap.pe"))
HOST_FW = os.path.join(FW_DIR, "jtag.pe")
TICK_PS = 40000
TCK, TMS, TDI, TDO = 0, 1, 2, 3

# Host interface of jtag_tap.pe (docs/jtag_tap.md)
IR_LEN = 4
OP_IDCODE, OP_USER = 0b0001, 0b0010
IR_CAPTURE_DOC = 0b0001
IDC = 0x10
USER_LEN = 8
# jtag.pe settings (docs/jtag.md)
HALFH = 0x00

# ---------------------------------------------------------------- spec model
(TLR, RTI, SEL_DR, CAP_DR, SH_DR, EX1_DR, PAU_DR, EX2_DR, UPD_DR,
 SEL_IR, CAP_IR, SH_IR, EX1_IR, PAU_IR, EX2_IR, UPD_IR) = range(16)
NAMES = ["Test-Logic-Reset", "Run-Test/Idle", "Select-DR-Scan", "Capture-DR", "Shift-DR",
         "Exit1-DR", "Pause-DR", "Exit2-DR", "Update-DR", "Select-IR-Scan", "Capture-IR",
         "Shift-IR", "Exit1-IR", "Pause-IR", "Exit2-IR", "Update-IR"]
# [P] Figure 3-3: state -> (next for TMS 0, next for TMS 1)
NEXT = {
    TLR: (RTI, TLR), RTI: (RTI, SEL_DR),
    SEL_DR: (CAP_DR, SEL_IR), CAP_DR: (SH_DR, EX1_DR), SH_DR: (SH_DR, EX1_DR),
    EX1_DR: (PAU_DR, UPD_DR), PAU_DR: (PAU_DR, EX2_DR), EX2_DR: (SH_DR, UPD_DR),
    UPD_DR: (RTI, SEL_DR),
    SEL_IR: (CAP_IR, TLR), CAP_IR: (SH_IR, EX1_IR), SH_IR: (SH_IR, EX1_IR),
    EX1_IR: (PAU_IR, UPD_IR), PAU_IR: (PAU_IR, EX2_IR), EX2_IR: (SH_IR, UPD_IR),
    UPD_IR: (RTI, SEL_DR),
}


class RefTap:
    """Reference TAP from [P] and [S]: what TDO must show before each rising edge."""

    def __init__(self, idcode, gpi):
        self.idcode, self.gpi = idcode, gpi  # gpi: function returning the 5 input bits
        self.state = TLR
        self.ir = OP_IDCODE
        self.ir_sr = 0
        self.dr_name, self.dr_len, self.dr = "BYPASS", 1, 0
        self.tdo = None  # None: high impedance
        self.gpo = None  # last USER update, bits 5..0

    def selected(self):
        if self.ir == OP_IDCODE:
            return "IDCODE", 32, self.idcode
        if self.ir == OP_USER:
            return "USER", USER_LEN, self.gpi()
        return "BYPASS", 1, 0  # [S]: the bypass register captures a logic 0

    def rising(self, tms, tdi):
        s = self.state
        if s == CAP_DR:
            self.dr_name, self.dr_len, self.dr = self.selected()
        elif s == SH_DR:
            self.dr = (self.dr >> 1) | (tdi << (self.dr_len - 1))
        elif s == CAP_IR:
            self.ir_sr = IR_CAPTURE_DOC
        elif s == SH_IR:
            self.ir_sr = (self.ir_sr >> 1) | (tdi << (IR_LEN - 1))
        self.state = NEXT[s][tms]

    def falling(self):
        s = self.state
        if s == TLR:
            self.ir = OP_IDCODE
        elif s == SH_DR:
            self.tdo = self.dr & 1
        elif s == SH_IR:
            self.tdo = self.ir_sr & 1
        elif s in (EX1_DR, EX1_IR):
            self.tdo = None
        elif s == UPD_DR and self.dr_name == "USER":
            self.gpo = self.dr & 0x3F
        elif s == UPD_IR:
            self.ir = self.ir_sr


class Monitor:
    """Watches TCK, TMS, TDI and TDO on the pins, runs the reference TAP and records
    every disagreement. Works the same whether the test or the chip drives TCK."""

    def __init__(self, b, ref, tms_pin=TMS):
        self.b, self.ref, self.tms_pin = b, ref, tms_pin
        self.errors = []
        self.rises = 0
        self.t_fall = self.t_rise = None
        self.tdo_after_fall = []  # (ps from the fall to a TDO change)
        self.tdo_before_rise = []  # (ps from the last TDO change to the next rise)
        self.t_tdo = None
        self.tasks = [cocotb.start_soon(self._clock()), cocotb.start_soon(self._tdo())]

    def tdo_pin(self):
        oe = (int(self.b.dut.uio_oe.value) >> TDO) & 1
        return oe, self.b.level(TDO)

    async def _clock(self):
        b, tck = self.b, self.b.line(TCK)
        while True:
            await RisingEdge(tck)
            t = get_sim_time("ps")
            self.t_rise = t
            self.rises += 1
            oe, lv = self.tdo_pin()
            want = self.ref.tdo
            if want is None:
                if oe:
                    self.errors.append((t, NAMES[self.ref.state], "TDO driven", lv))
            elif not oe or lv != want:
                self.errors.append((t, NAMES[self.ref.state], f"TDO oe {oe} level {lv}", want))
            if self.t_tdo is not None and self.t_fall is not None and self.t_tdo > self.t_fall:
                self.tdo_before_rise.append(t - self.t_tdo)
            self.ref.rising(b.level(self.tms_pin), b.level(TDI))
            await FallingEdge(tck)
            self.t_fall = get_sim_time("ps")
            self.ref.falling()

    async def _tdo(self):
        b = self.b
        while True:
            await First(Edge(b.line(TDO)), Edge(b.dut.uio_oe))
            t = get_sim_time("ps")
            oe, lv = self.tdo_pin()
            if (oe, lv) == getattr(self, "_last", None):
                continue  # another pin's enable changed
            self._last = (oe, lv)
            if b.level(TCK):
                self.errors.append((t, NAMES[self.ref.state], "TDO changed while TCK high", lv))
            if self.t_fall is not None:
                self.tdo_after_fall.append(t - self.t_fall)
            self.t_tdo = t

    def stop(self):
        for t in self.tasks:
            t.cancel()


def bits_of(v, n):
    return [(v >> i) & 1 for i in range(n)]


def value_of(bits):
    return sum(v << i for i, v in enumerate(bits))


# ---------------------------------------------------------------- host model
class Host:
    """JTAG host from [P]: changes TMS and TDI on the falling edge of TCK, samples TDO on
    the rising edge, 50 % duty, TCK parked low between operations."""

    def __init__(self, b, period_ps):
        self.b = b
        self.set_period(period_ps)
        self.state = TLR
        b.drive(TCK, 0)
        b.drive(TMS, 1)
        b.drive(TDI, 0)
        b.drive(TDO, None)

    def set_period(self, period_ps):
        self.low_ps = period_ps // 2
        self.high_ps = period_ps - self.low_ps

    async def clock(self, seq):
        """seq: (tms, tdi) per TCK cycle. Returns the TDO level at each rising edge."""
        b, out = self.b, []
        for tms, tdi in seq:
            b.drive(TMS, tms)  # TCK is low: this is the falling edge (or later)
            b.drive(TDI, tdi)
            await Timer(self.low_ps, unit="ps")
            out.append(b.level(TDO))
            b.drive(TCK, 1)
            self.state = NEXT[self.state][tms]
            await Timer(self.high_ps, unit="ps")
            b.drive(TCK, 0)
        return out

    async def tms(self, bits, tdi=0):
        await self.clock([(t, tdi) for t in bits])

    async def reset(self):
        """Five TMS = 1 clocks reach Test-Logic-Reset from any state ([P]), then
        Run-Test/Idle."""
        await self.tms([1, 1, 1, 1, 1, 0])
        assert self.state == RTI

    async def shift(self, tdi, last_tms=1):
        seq = [(0, d) for d in tdi]
        if seq and last_tms:
            seq[-1] = (1, seq[-1][1])
        return await self.clock(seq)

    async def scan(self, kind, tdi):
        """Run-Test/Idle to Shift-xR, shift, Exit1-xR, Update-xR, Run-Test/Idle."""
        assert self.state == RTI
        await self.tms([1, 0, 0] if kind == "DR" else [1, 1, 0, 0])
        out = await self.shift(tdi)
        await self.tms([1, 0])
        assert self.state == RTI
        return out


def set_gpi(b, v):
    b.ui = (b.ui & 0x07) | ((v & 0x1F) << 3)
    b.dut.ui_in.value = b.ui


def gpo_of(b):
    return (int(b.dut.uo_out.value) >> 2) & 0x3F


async def load_tap(b, idcode, text=None):
    if text is None:
        with open(TAP_FW, encoding="utf8") as f:
            text = f.read()
    words, labels = assemble(text)
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x12, IDC] + bits_to_bytes(idcode))
    await b.xfer([0x02, labels["hart1"]])
    return words, labels


def bits_to_bytes(v):
    return [(v >> (8 * i)) & 0xFF for i in range(4)]


async def start_tap(dut, idcode, period_ps, gpi=0):
    b = Bench(dut)
    await b.start()
    set_gpi(b, gpi)
    host = Host(b, period_ps)
    await load_tap(b, idcode)
    ref = RefTap(idcode | 1, lambda: (b.ui >> 3) & 0x1F)
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 2])  # hart 1 (start address from the hart1 label)
    await ClockCycles(dut.clk, 20)
    mon = Monitor(b, ref)
    return b, host, ref, mon


async def restart(b, host, mon, idcode):
    """New IDCODE: stop, DATA_W, soft reset, run again. The monitor's reference restarts
    in Test-Logic-Reset as the firmware does."""
    await b.xfer([0x01, 0])
    await b.xfer([0x12, IDC] + bits_to_bytes(idcode))
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 2])
    await ClockCycles(b.dut.clk, 20)
    mon.ref.__init__(idcode | 1, mon.ref.gpi)
    host.state = TLR


def check_monitor(mon, what):
    assert not mon.errors, f"{what}: {len(mon.errors)} errors, first {mon.errors[:4]}"


# ---------------------------------------------------------------- workload
async def workload(dut, b, host, mon, rng):
    """One pass over the TAP features; returns nothing, raises on a difference."""
    ref = mon.ref
    await host.reset()
    tdo = await host.scan("DR", [0] * 32)
    assert value_of(tdo) == ref.idcode and tdo[0] == 1, f"IDCODE {value_of(tdo):#x}"
    tdo = await host.scan("IR", bits_of(OP_USER, 4))
    assert tdo[:2] == [1, 0], f"IR capture {tdo}"
    g = rng.randrange(32)
    set_gpi(b, g)
    tdi = [rng.randrange(2) for _ in range(USER_LEN)]
    tdo = await host.scan("DR", tdi)
    assert tdo == bits_of(g, USER_LEN), f"USER capture {tdo} gpi {g:#x}"
    await ClockCycles(dut.clk, 4)
    assert gpo_of(b) == value_of(tdi) & 0x3F, f"gpo {gpo_of(b):#x}"
    tdi = [rng.randrange(2) for _ in range(20)]
    tdo = await host.scan("DR", tdi)
    assert tdo == bits_of(g, 8) + tdi[:12], "USER, 20 bits"
    tdo = await host.scan("IR", bits_of(0b1111, 4))
    tdi = [rng.randrange(2) for _ in range(13)]
    tdo = await host.scan("DR", tdi)
    assert tdo == [0] + tdi[:-1], "BYPASS"
    tdo = await host.scan("IR", bits_of(OP_IDCODE, 4))
    tdi = [rng.randrange(2) for _ in range(40)]
    tdo = await host.scan("DR", tdi)
    assert tdo == bits_of(ref.idcode, 32) + tdi[:8], "IDCODE, 40 bits"
    check_monitor(mon, "workload")


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_tap_reset_and_idcode(dut):
    """Power-up in Test-Logic-Reset with IDCODE selected (no reset sequence first), five
    TMS = 1 clocks, IDCODE values from the data memory (bit 0 written as 0 reads as 1),
    and 40-bit IDCODE scans (after 32 bits the TDI bits come out)."""
    idcodes = [0x4BA00477, 0x13631093, 0x0000_0000, 0xFFFF_FFFE, 0x8000_0001]
    b, host, ref, mon = await start_tap(dut, idcodes[0], 1_000_000)
    rng = random.Random(1)
    for k, idc in enumerate(idcodes):
        if k:
            await restart(b, host, mon, idc)
        await host.tms([0])  # Test-Logic-Reset -> Run-Test/Idle, no reset sequence
        tdo = await host.scan("DR", [0] * 32)
        assert tdo[0] == 1, "IDCODE bit 0"
        assert value_of(tdo) == idc | 1, f"{value_of(tdo):#010x} != {idc | 1:#010x}"
        await host.reset()
        tdi = [rng.randrange(2) for _ in range(40)]
        tdo = await host.scan("DR", tdi)
        assert tdo == bits_of(idc | 1, 32) + tdi[:8]
        # the IDCODE register is captured again: its contents do not keep the TDI bits
        tdo = await host.scan("DR", [0] * 32)
        assert value_of(tdo) == idc | 1
        dut._log.info(f"TAP IDCODE written {idc:#010x}, read {value_of(tdo):#010x}")
    check_monitor(mon, "reset and IDCODE")
    dut._log.info(f"TAP reset and IDCODE: {mon.rises} TCK cycles, monitor errors 0")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_tap_registers(dut):
    """IR capture (01 in the two LSBs, 0001 as documented), IR scans of 0, 4, 5, 8 and 13
    bits (a 4-bit shift register), USER capture from gpi and update to gpo, USER scans of
    1 to 20 bits, BYPASS for 1111 and unused codes, IDCODE after IR scans."""
    idc = 0x2BA01477
    b, host, ref, mon = await start_tap(dut, idc, 1_000_000)
    rng = random.Random(2)
    await host.reset()

    # IR: capture value and over-length scans
    tdo = await host.scan("IR", bits_of(OP_USER, 4))
    assert tdo[:2] == [1, 0], f"IR capture LSBs {tdo}"
    assert value_of(tdo) == IR_CAPTURE_DOC
    for n in (5, 8, 13):
        tdi = [rng.randrange(2) for _ in range(n - 4)] + bits_of(OP_USER, 4)
        tdo = await host.scan("IR", tdi)
        assert tdo == bits_of(IR_CAPTURE_DOC, 4) + tdi[:n - 4], f"IR {n} bits: {tdo}"
        assert ref.ir == OP_USER
    dut._log.info("TAP IR: capture 0001 (LSBs 01), scans of 4, 5, 8, 13 bits: ok")

    # USER: capture from gpi, update to gpo, several lengths
    user = None
    for n in (8, 1, 7, 9, 15, 16, 17, 20):
        g = rng.randrange(32)
        set_gpi(b, g)
        tdi = [rng.randrange(2) for _ in range(n)]
        tdo = await host.scan("DR", tdi)
        stream = bits_of(g, 8) + tdi
        assert tdo == stream[:n], f"USER {n} bits"
        user = value_of(stream[n:n + 8])
        await ClockCycles(dut.clk, 4)
        assert gpo_of(b) == user & 0x3F, f"USER {n} bits: gpo {gpo_of(b):#x} != {user & 0x3F:#x}"
    dut._log.info("TAP USER: capture gpi, update gpo, scans of 1 to 20 bits: ok")

    # Capture-IR -> Exit1-IR -> Update-IR: the captured 0001 becomes the instruction
    await host.tms([1, 1, 0, 1, 1, 0])
    assert ref.ir == IR_CAPTURE_DOC
    tdo = await host.scan("DR", [0] * 32)
    assert value_of(tdo) == idc | 1, "IR scan without a shift loads the capture value"

    # BYPASS: all ones and unused codes
    for op in (0b1111, 0b0000, 0b0011, 0b0110, 0b1000, 0b1110):
        await host.scan("IR", bits_of(op, 4))
        for n in (1, 2, 9):
            tdi = [rng.randrange(2) for _ in range(n)]
            tdo = await host.scan("DR", tdi)
            assert tdo == [0] + tdi[:-1], f"BYPASS op {op:04b}, {n} bits: {tdo}"
    dut._log.info("TAP BYPASS (1111, 0000, 0011, 0110, 1000, 1110): one bit, captures 0: ok")

    # USER keeps gpo while other instructions run; IDCODE again
    await host.scan("IR", bits_of(OP_IDCODE, 4))
    assert value_of(await host.scan("DR", [0] * 32)) == idc | 1
    assert gpo_of(b) == user & 0x3F, "gpo kept"
    check_monitor(mon, "registers")
    dut._log.info(f"TAP registers: {mon.rises} TCK cycles, monitor errors 0")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_tap_pause(dut):
    """Scans split through Exit1-xR, Pause-xR (several cycles) and Exit2-xR back to
    Shift-xR, at every bit position of the IR and at byte boundaries of IDCODE; also
    Capture-xR -> Exit1-xR -> Pause -> Exit2 -> Shift and Exit2-xR -> Update-xR."""
    idc = 0x5A3C_9617
    b, host, ref, mon = await start_tap(dut, idc, 1_000_000, gpi=0x15)
    rng = random.Random(3)
    await host.reset()

    async def split_scan(kind, tdi, cuts, pause_cycles=2):
        await host.tms([1, 0, 0] if kind == "DR" else [1, 1, 0, 0])
        out, k = [], 0
        for c in list(cuts) + [len(tdi)]:
            part = tdi[k:c]
            out += await host.shift(part, last_tms=1)
            if c < len(tdi):
                await host.tms([0] * pause_cycles + [1, 0])  # Pause, Exit2, Shift
            k = c
        await host.tms([1, 0])
        return out

    for cuts in ([3], [7, 8], [8, 16, 24], [1, 2, 3, 31], [12, 33]):
        tdi = [rng.randrange(2) for _ in range(40)]
        tdo = await split_scan("DR", tdi, cuts)
        assert tdo == bits_of(idc, 32) + tdi[:8], f"IDCODE split at {cuts}"
    await host.scan("IR", bits_of(OP_USER, 4))
    for cuts in ([4], [1, 8, 10]):
        tdi = [rng.randrange(2) for _ in range(12)]
        tdo = await split_scan("DR", tdi, cuts)
        assert tdo == bits_of(0x15, 8) + tdi[:4], f"USER split at {cuts}"
    await host.scan("IR", bits_of(0b1111, 4))
    tdi = [rng.randrange(2) for _ in range(6)]
    assert await split_scan("DR", tdi, [1, 2, 5]) == [0] + tdi[:-1], "BYPASS split"
    for cuts in ([1], [2], [3], [1, 2, 3], [5], [4, 6]):
        tdi = [rng.randrange(2) for _ in range(8)]
        tdo = await split_scan("IR", tdi, cuts)
        assert tdo == bits_of(IR_CAPTURE_DOC, 4) + tdi[:4], f"IR split at {cuts}"
        assert ref.ir == value_of(tdi[4:])
    # Capture-DR -> Exit1 -> Pause -> Exit2 -> Shift-DR, and Exit2-DR -> Update-DR
    await host.scan("IR", bits_of(OP_IDCODE, 4))
    await host.tms([1, 0, 1, 0, 0, 1, 0])  # ... Capture-DR, Exit1, Pause x2, Exit2, Shift
    tdo = await host.shift([0] * 32)
    await host.tms([0, 1, 1, 0])  # Pause, Exit2, Update, Run-Test/Idle
    assert value_of(tdo) == idc
    await host.tms([1, 1, 0, 1, 0, 1, 0])  # IR: Capture, Exit1, Pause, Exit2, Shift
    tdo = await host.shift(bits_of(OP_USER, 4))
    await host.tms([1, 0])
    assert tdo == bits_of(IR_CAPTURE_DOC, 4) and ref.ir == OP_USER
    check_monitor(mon, "pause")
    dut._log.info(f"TAP pause: DR and IR scans split through Pause-xR at 21 places: ok, "
                  f"{mon.rises} TCK cycles, monitor errors 0")


# TMS paths from Run-Test/Idle to each state (Figure 3-3); a shift of 4 IR bits with
# USER where the path passes Shift-IR, so the IR is not IDCODE before the reset.
PATHS = {
    TLR: [1, 1, 1], RTI: [], SEL_DR: [1], CAP_DR: [1, 0], SH_DR: [1, 0, 0],
    EX1_DR: [1, 0, 1], PAU_DR: [1, 0, 1, 0], EX2_DR: [1, 0, 1, 0, 1], UPD_DR: [1, 0, 1, 1],
    SEL_IR: [1, 1], CAP_IR: [1, 1, 0], SH_IR: [1, 1, 0, 0],
    EX1_IR: [1, 1, 0, 0, 0, 0, 0, 1], PAU_IR: [1, 1, 0, 0, 0, 0, 0, 1, 0],
    EX2_IR: [1, 1, 0, 0, 0, 0, 0, 1, 0, 1], UPD_IR: [1, 1, 0, 0, 0, 0, 0, 1, 1],
}


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_tap_reset_from_every_state(dut):
    """From each of the 16 states, with USER or BYPASS selected, five TMS = 1 clocks
    reach Test-Logic-Reset ([P]) and IDCODE is selected after it; also from inside a
    shift and a pause."""
    idc = 0x0BADF00D | 1
    b, host, ref, mon = await start_tap(dut, idc, 800_000)
    await host.reset()
    for op in (OP_USER, 0b1111):
        for s, path in PATHS.items():
            await host.scan("IR", bits_of(op, 4))
            seq = [(t, 0) for t in path]
            if s in (EX1_IR, PAU_IR, EX2_IR, UPD_IR):  # rising edges 4..7 shift op in
                seq = [(t, (op >> (i - 4)) & 1 if 4 <= i <= 7 else 0) for i, t in enumerate(path)]
            await host.clock(seq)
            assert host.state == s, (NAMES[host.state], NAMES[s])
            await host.tms([1] * 5)
            await Timer(1, unit="ns")  # let the monitor take the last falling edge
            assert host.state == TLR and ref.ir == OP_IDCODE
            await host.tms([0])
            tdo = await host.scan("DR", [0] * 32)
            assert value_of(tdo) == idc, f"after {NAMES[s]}: {value_of(tdo):#x}"
        dut._log.info(f"TAP reset from all 16 states with IR {op:04b}: IDCODE after each")
    check_monitor(mon, "reset from every state")


async def speed_point(dut, b, host, mon, period_ps, seed):
    """Workload at one TCK period; the TAP is brought back with a slow reset first."""
    host.set_period(1_000_000)
    await host.reset()
    mon.errors.clear()
    mon.tdo_after_fall.clear()
    mon.tdo_before_rise.clear()
    host.set_period(period_ps)
    try:
        await workload(dut, b, host, mon, random.Random(seed))
        ok = True
        why = ""
    except AssertionError as e:
        ok, why = False, str(e).splitlines()[0][:120]
    after = max(mon.tdo_after_fall) / 1000 if mon.tdo_after_fall else 0
    before = min(mon.tdo_before_rise) / 1000 if mon.tdo_before_rise else 0
    # back in step whatever happened: five TMS = 1 clocks at a slow TCK bring the chip
    # and the reference to Test-Logic-Reset
    host.set_period(1_000_000)
    await host.reset()
    mon.errors.clear()
    return ok, why, after, before


@cocotb.test(timeout_time=900, timeout_unit="ms")
@no_late_at_end
async def test_tap_tck_speed(dut):
    """The same workload at TCK periods from 1000 ns down to 280 ns (50 % duty),
    including periods that are not a whole number of 40 ns ticks. Prints which pass and
    the TDO timing seen by the monitor (latest change after the fall, smallest lead
    before the rise)."""
    idc = 0x4BA00477
    b, host, ref, mon = await start_tap(dut, idc, 1_000_000)
    periods = [1000, 800, 640, 560, 520, 500, 480, 460, 440, 430, 420, 415, 410, 405,
               400, 390, 380, 370, 360, 350, 340, 330, 320, 300, 280]
    results = {}
    for k, p in enumerate(periods):
        ok, why, after, before = await speed_point(dut, b, host, mon, p * 1000, k)
        results[p] = ok
        dut._log.info(f"TAP TCK {p} ns ({1000 / p:.3f} MHz): {'pass' if ok else 'FAIL'} "
                      f"TDO after fall <= {after:.0f} ns, lead before rise >= {before:.0f} ns {why}")
    passing = [p for p in periods if all(results[q] for q in periods if q >= p)]
    best = min(passing)
    dut._log.info(f"TAP TCK: every period down to {best} ns passes ({1000 / best:.3f} MHz); "
                  f"results {results}")
    assert best <= 410, results  # measured 2026-11-11: 410 ns (2.44 MHz)


# ---------------------------------------------------------------- one chip loopback
def tms_cmd(bits):
    return [0x01, len(bits)] + [value_of(bits[i:i + 8]) for i in range(0, len(bits), 8)]


def shift_cmd(tdi):
    n = len(tdi)
    return [0x02, n & 0xFF, n >> 8] + [value_of(tdi[i:i + 8]) for i in range(0, n, 8)]


async def host_io(b, out, n_in, timeout_us=40000):
    """jtag.pe command bytes in, reply bytes out (both FIFOs are 4 bytes)."""
    got, i = [], 0
    deadline = get_sim_time("us") + timeout_us
    while i < len(out) or len(got) < n_in:
        assert get_sim_time("us") < deadline, f"timeout {i}/{len(out)} {len(got)}/{n_in}"
        st = (await b.status())[3]
        in_count, out_count = (st >> 4) & 7, st & 7
        if out_count:
            got += (await b.xfer([0x21] + [0] * out_count))[1:]
        if in_count < 4 and i < len(out):
            chunk = out[i:i + 4 - in_count]
            await b.xfer([0x20] + chunk)
            i += len(chunk)
        elif not out_count:
            await ClockCycles(b.dut.clk, 20)
    return got


async def loop_scan(b, kind, tdi):
    pre = [1, 0, 0] if kind == "DR" else [1, 1, 0, 0]
    got = await host_io(b, tms_cmd(pre) + shift_cmd(tdi) + tms_cmd([1, 0]), (len(tdi) + 7) // 8)
    return [(got[i // 8] >> (i % 8)) & 1 for i in range(len(tdi))]


async def loop_run(b, words, h1, half, idc, rng, tms_pin=TMS):
    """Load (if words), set HALF and IDCODE, run both harts and do the scan set; returns
    (result, late flag of hart 0, monitor)."""
    dut = b.dut
    await b.xfer([0x01, 0])
    if words:
        await b.load(words)
        await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await b.xfer([0x12, IDC] + bits_to_bytes(idc))
    await b.xfer([0x12, HALFH, half >> 8, half & 0xFF, 0])
    g = rng.randrange(32)
    set_gpi(b, g)
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 3])
    await ClockCycles(dut.clk, 40)
    mon = Monitor(b, RefTap(idc, lambda: (b.ui >> 3) & 0x1F), tms_pin)
    try:
        await host_io(b, tms_cmd([1, 1, 1, 1, 1, 0]), 0)
        tdo = await loop_scan(b, "DR", [0] * 32)
        assert value_of(tdo) == idc, f"IDCODE {value_of(tdo):#x}"
        tdo = await loop_scan(b, "IR", bits_of(OP_USER, 4))
        assert tdo[:2] == [1, 0], f"IR capture {tdo}"
        tdi = [rng.randrange(2) for _ in range(24)]
        tdo = await loop_scan(b, "DR", tdi)
        assert tdo == bits_of(g, 8) + tdi[:16], "USER"
        await ClockCycles(dut.clk, 10)
        assert gpo_of(b) == value_of(tdi[16:]) & 0x3F, f"gpo {gpo_of(b):#x}"
        await loop_scan(b, "IR", bits_of(0b1111, 4))
        tdi = [rng.randrange(2) for _ in range(17)]
        assert await loop_scan(b, "DR", tdi) == [0] + tdi[:-1], "BYPASS"
        await loop_scan(b, "IR", bits_of(OP_IDCODE, 4))
        tdi = [rng.randrange(2) for _ in range(40)]
        assert await loop_scan(b, "DR", tdi) == bits_of(idc, 32) + tdi[:8], "IDCODE 40"
        check_monitor(mon, f"HALF {half}")
        late0 = ((await b.status())[3] >> 3) & 1
        res = "pass"
    except AssertionError as e:
        res, late0 = "FAIL " + str(e).splitlines()[0][:100], None
    mon.stop()
    return res, late0, mon


@cocotb.test(timeout_time=900, timeout_unit="ms")
@no_late_at_end
async def test_tap_loopback(dut):
    """One chip scans itself: jtag.pe (unchanged) on hart 0 drives P0..P2 and reads P3,
    jtag_tap.pe on hart 1 reads P0..P2 and drives P3; the image is the two files one
    after the other. Each pin has one writer, so the harts do not undo each other's pin
    changes. The monitor checks every TCK cycle against the reference TAP. jtag.pe's
    TCK half period (HALF, data memory 0x00/0x01) is swept from 10 (its default) down.
    Then the same with TMS moved to P5 for both firmwares by assembler defines (P1 is
    driven by the FPGA board's peer), files unchanged."""
    with open(HOST_FW, encoding="utf8") as f:
        host_text = f.read()
    with open(TAP_FW, encoding="utf8") as f:
        tap_text = f.read()
    idc = 0x1BEEF0AD | 1
    b = Bench(dut)
    await b.start()
    words, labels = assemble(host_text + "\n" + tap_text)
    h1 = labels["hart1"]
    dut._log.info(f"TAP loopback image: {len(words)} words, hart 1 at {h1}")
    rng = random.Random(7)
    results = {}
    for k, half in enumerate((10, 8, 7, 6, 5, 4)):
        res, late0, mon = await loop_run(b, words if k == 0 else None, h1, half, idc, rng)
        results[half] = (res, late0)
        dut._log.info(f"TAP loopback HALF {half} (TCK {1000 / (2 * half * 40):.3f} MHz): "
                      f"{res}, hart 0 late {late0}, {mon.rises} TCK cycles")
    dut._log.info(f"TAP loopback results: {results}")
    words5, labels5 = assemble(host_text + "\n" + tap_text, {"TMS": 5, "TAP_TMS": 5})
    res5, late5, mon = await loop_run(b, words5, labels5["hart1"], 10, idc, rng, tms_pin=5)
    dut._log.info(f"TAP loopback with TMS on P5 (TCK P0, TDI P2, TDO P3), HALF 10: {res5}, "
                  f"hart 0 late {late5}, {mon.rises} TCK cycles")
    # measured 2026-11-11: HALF 6 (2.08 MHz) and slower pass
    assert all(results[h][0] == "pass" and results[h][1] == 0 for h in (10, 8, 7, 6)), results
    assert all(results[h][0] != "pass" for h in (5, 4)), results   # docs/jtag_tap.md: HALF 5 and 4 fail
    assert res5 == "pass" and late5 == 0, res5
