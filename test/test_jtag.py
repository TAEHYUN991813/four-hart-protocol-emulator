# 범용 JTAG 어댑터 펌웨어(jtag.pe)를 IEEE 1149.1 TAP 상태도로 쓴 독립 TAP 모델(1개, 2개 체인)로 검증하고 TCK 속도 한계를 재는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/jtag.md), COCOTB_TEST_MODULES=test_jtag.

The TAP model is written from the IEEE 1149.1 TAP rules (the 16-state controller diagram
and the register rules) as secondary sources describe them, not from the firmware; the
IEEE text was not read (docs/jtag.md, Sources):
- the controller changes state on the rising edge of TCK, following TMS;
- Capture-xR loads the selected register on the rising edge that leaves the state;
  Shift-xR shifts it one stage toward TDO on each rising edge (TDI enters at the far end);
- Update-xR latches on the falling edge; Test-Logic-Reset sets the instruction to IDCODE;
- TDO changes only on the falling edge, is driven only in Shift-IR and Shift-DR and is
  released (pulled up) otherwise;
- the IR captures a value whose two least significant bits are 01; BYPASS (all ones and
  every unused code) is one bit that captures 0; IDCODE is 32 bits with bit 0 = 1.
Two models in series form a chain (the chip's TDI goes to the first one, the last one's
TDO comes back to the chip). Results are printed as 'JTAG ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, FallingEdge, First, RisingEdge, Timer
from cocotb.utils import get_sim_time
from late_check import late_on_purpose, no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("JTAG_FW", os.path.join(HERE, "..", "firmware", "jtag.pe"))
TICK_PS = 40000
TCK, TMS, TDI, TDO = 0, 1, 2, 3

# ---------------------------------------------------------------- TAP model
(TLR, RTI, SEL_DR, CAP_DR, SH_DR, EX1_DR, PAU_DR, EX2_DR, UPD_DR,
 SEL_IR, CAP_IR, SH_IR, EX1_IR, PAU_IR, EX2_IR, UPD_IR) = range(16)
NEXT = {  # state: (next state for TMS = 0, for TMS = 1)
    TLR: (RTI, TLR), RTI: (RTI, SEL_DR),
    SEL_DR: (CAP_DR, SEL_IR), CAP_DR: (SH_DR, EX1_DR), SH_DR: (SH_DR, EX1_DR),
    EX1_DR: (PAU_DR, UPD_DR), PAU_DR: (PAU_DR, EX2_DR), EX2_DR: (SH_DR, UPD_DR),
    UPD_DR: (RTI, SEL_DR),
    SEL_IR: (CAP_IR, TLR), CAP_IR: (SH_IR, EX1_IR), SH_IR: (SH_IR, EX1_IR),
    EX1_IR: (PAU_IR, UPD_IR), PAU_IR: (PAU_IR, EX2_IR), EX2_IR: (SH_IR, UPD_IR),
    UPD_IR: (RTI, SEL_DR),
}


class Tap:
    def __init__(self, name, ir_len, idcode, op_idcode, op_user, user_len, ir_capture):
        self.name, self.ir_len, self.idcode = name, ir_len, idcode
        self.op_idcode, self.op_user, self.op_bypass = op_idcode, op_user, (1 << ir_len) - 1
        self.user_len, self.ir_capture = user_len, ir_capture
        assert ir_capture & 3 == 1 and idcode & 1
        self.state = TLR
        self.ir = op_idcode
        self.ir_sr = self.dr_sr = self.user = 0
        self.dr_name, self.dr_len = "BYPASS", 1
        self.tdo = None
        self.scans = []  # (kind, register, tdi bits, tdo bits), logged at Update
        self.bits_in, self.bits_out = [], []

    def select(self):
        if self.ir == self.op_idcode:
            return "IDCODE", 32, self.idcode
        if self.ir == self.op_user:
            return "USER", self.user_len, self.user
        return "BYPASS", 1, 0

    def rising(self, tms, tdi):
        s = self.state
        if s == CAP_DR:
            self.dr_name, self.dr_len, self.dr_sr = self.select()
            self.bits_in, self.bits_out = [], []
        elif s == SH_DR:
            self.bits_in.append(tdi)
            self.bits_out.append(self.dr_sr & 1)
            self.dr_sr = (self.dr_sr >> 1) | (tdi << (self.dr_len - 1))
        elif s == CAP_IR:
            self.ir_sr = self.ir_capture
            self.bits_in, self.bits_out = [], []
        elif s == SH_IR:
            self.bits_in.append(tdi)
            self.bits_out.append(self.ir_sr & 1)
            self.ir_sr = (self.ir_sr >> 1) | (tdi << (self.ir_len - 1))
        self.state = NEXT[s][tms]

    def falling(self):
        s = self.state
        if s == TLR:
            self.ir = self.op_idcode
        elif s == UPD_IR:
            self.ir = self.ir_sr
            self.scans.append(("IR", "IR", self.bits_in, self.bits_out))
        elif s == UPD_DR:
            if self.dr_name == "USER":
                self.user = self.dr_sr
            self.scans.append(("DR", self.dr_name, self.bits_in, self.bits_out))
        self.tdo = (self.dr_sr & 1 if s == SH_DR else self.ir_sr & 1 if s == SH_IR else None)


class Chain:
    """TAPs in series on the bench pins; checks that TMS and TDI change only while TCK
    is low and records the times of the TCK rising edges."""

    def __init__(self, b, taps, tdo_delay_ps=0):
        self.b, self.taps, self.tdo_delay_ps = b, taps, tdo_delay_ps
        self.rises, self.falls, self.violations = [], [], []
        b.drive(TDO, None)
        self.tasks = [cocotb.start_soon(self._clock()), cocotb.start_soon(self._watch())]

    async def _clock(self):
        b, tck = self.b, self.b.line(TCK)
        while True:
            await RisingEdge(tck)
            self.rises.append(get_sim_time("ps"))
            tms, tdi = b.level(TMS), b.level(TDI)
            ins = [tdi] + [1 if t.tdo is None else t.tdo for t in self.taps[:-1]]
            for t, i in zip(self.taps, ins):
                t.rising(tms, i)
            await FallingEdge(tck)
            self.falls.append(get_sim_time("ps"))
            for t in self.taps:
                t.falling()
            if self.tdo_delay_ps:
                cocotb.start_soon(self._drive_later(self.taps[-1].tdo))
            else:
                b.drive(TDO, self.taps[-1].tdo)

    async def _drive_later(self, value):
        """A target whose TDO changes some time after TCK falls (clock-to-output delay)."""
        await Timer(self.tdo_delay_ps, unit="ps")
        self.b.drive(TDO, value)

    async def _watch(self):
        b = self.b
        while True:
            await First(Edge(b.line(TMS)), Edge(b.line(TDI)))
            if b.level(TCK):
                self.violations.append(get_sim_time("ps"))

    def stop(self):
        for t in self.tasks:
            t.cancel()


def bits_of(v, n):
    return [(v >> i) & 1 for i in range(n)]


def value_of(bits):
    return sum(v << i for i, v in enumerate(bits))


def pack(bits):
    return [value_of(bits[i:i + 8]) for i in range(0, len(bits), 8)]


def unpack(data, n):
    return [(data[i // 8] >> (i % 8)) & 1 for i in range(n)]


# ---------------------------------------------------------------- host side
def tms_cmd(bits):
    assert 1 <= len(bits) <= 255
    return [0x01, len(bits)] + pack(bits)


def shift_cmd(tdi, exit_=True):
    n = len(tdi)
    return [0x02 if exit_ else 0x03, n & 0xFF, n >> 8] + pack(tdi)


async def jtag_start(b, half=0):
    if not getattr(b, "jtag_loaded", False):
        with open(FW, encoding="utf8") as f:
            words, _ = assemble(f.read())
        await b.xfer([0x01, 0])
        await b.load(words)
        b.jtag_loaded = True
    await b.xfer([0x01, 0])
    await b.xfer([0x12, 0, half >> 8, half & 0xFF, 0])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 1])


async def jtag_io(b, out, n_in, timeout_us=20000):
    """Stream command bytes into the FIFO and collect n_in reply bytes at the same time
    (the 4-byte FIFOs would otherwise fill up in both directions)."""
    got, i = [], 0
    deadline = get_sim_time("us") + timeout_us
    while i < len(out) or len(got) < n_in:
        assert get_sim_time("us") < deadline, f"timeout: sent {i}/{len(out)}, got {len(got)}/{n_in}"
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


async def scan(b, kind, tdi):
    """Run-Test/Idle to Shift-xR, shift, Exit1-xR to Update-xR to Run-Test/Idle."""
    pre = [1, 0, 0] if kind == "DR" else [1, 1, 0, 0]
    got = await jtag_io(b, tms_cmd(pre) + shift_cmd(tdi) + tms_cmd([1, 0]), (len(tdi) + 7) // 8)
    return unpack(got, len(tdi))


async def reset_to_idle(b):
    await jtag_io(b, tms_cmd([1, 1, 1, 1, 1, 0]), 0)


def tap_a():
    return Tap("A", 4, 0x4BA00477, op_idcode=0b1110, op_user=0b1010, user_len=77, ir_capture=0b0101)


def tap_b():
    return Tap("B", 6, 0x13631093, op_idcode=0b001001, op_user=0b000010, user_len=300,
               ir_capture=0b110001)


async def settle(b, chain, timeout_us=20000):
    """Wait until the firmware has clocked everything it was sent: the TAPs are back in
    Run-Test/Idle, TCK is low and the FIFO to the core is empty."""
    deadline = get_sim_time("us") + timeout_us
    idle = lambda: all(t.state == RTI for t in chain.taps) and b.level(TCK) == 0  # noqa: E731
    while True:
        if idle() and ((await b.status())[3] >> 4) & 7 == 0:
            await ClockCycles(b.dut.clk, 10)
            if idle():
                return
        assert get_sim_time("us") < deadline, "TAP did not return to Run-Test/Idle"
        await ClockCycles(b.dut.clk, 50)


async def checked_scan(b, chain, kind, tdi):
    """Scan, then check the chip against the model: the bits the first TAP received are
    the TDI bits sent, and the TDO bits returned are the ones the last TAP showed."""
    before = [len(t.scans) for t in chain.taps]
    tdo = await scan(b, kind, tdi)
    await settle(b, chain)
    for t, n in zip(chain.taps, before):
        assert len(t.scans) == n + 1, f"TAP {t.name}: {len(t.scans) - n} scans logged"
    assert chain.taps[0].scans[-1][2] == tdi, "TDI bits at the first TAP"
    assert chain.taps[-1].scans[-1][3] == tdo, "TDO bits from the last TAP"
    return tdo


async def new_bench(dut, taps, half=0):
    b = Bench(dut)
    await b.start()
    chain = Chain(b, taps)
    await jtag_start(b, half)
    chain.violations.clear()  # soft reset releases every pin at once (pulled high)
    return b, chain


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_jtag_single_tap(dut):
    """IDCODE after reset, IR capture, BYPASS, the 77-bit USER register written and read
    back, and DR scans of many lengths (1 to 300 bits)."""
    a = tap_a()
    b, chain = await new_bench(dut, [a])
    rng = random.Random(3)
    await reset_to_idle(b)
    await settle(b, chain)
    tdo = await checked_scan(b, chain, "DR", [0] * 32)
    assert value_of(tdo) == a.idcode, hex(value_of(tdo))
    dut._log.info(f"JTAG IDCODE after reset: {value_of(tdo):#010x}")

    tdo = await checked_scan(b, chain, "IR", bits_of(a.op_user, 4))
    assert value_of(tdo) == a.ir_capture and a.ir == a.op_user
    user = [0] * a.user_len  # reference value of USER, from the register rules
    for n in (1, 7, 8, 9, 15, 16, 17, 31, 33, 64, 76, 77, 78, 100, 255, 256, 300):
        tdi = [rng.randrange(2) for _ in range(n)]
        stream = user + tdi
        tdo = await checked_scan(b, chain, "DR", tdi)
        assert tdo == stream[:n], f"length {n}"
        user = stream[n:n + a.user_len]
        assert a.user == value_of(user), f"length {n}: USER"
        dut._log.info(f"JTAG USER DR scan {n} bits: ok")

    for op in (a.op_bypass, 0b0000, 0b0110):  # BYPASS and two unused codes
        await checked_scan(b, chain, "IR", bits_of(op, 4))
        for n in (1, 8, 13, 40):
            tdi = [rng.randrange(2) for _ in range(n)]
            tdo = await checked_scan(b, chain, "DR", tdi)
            assert tdo == [0] + tdi[:-1], f"bypass op {op:#x} length {n}"
    dut._log.info("JTAG BYPASS (0b1111, 0b0000, 0b0110): ok")

    await checked_scan(b, chain, "IR", bits_of(a.op_idcode, 4))
    tdo = await checked_scan(b, chain, "DR", [1] * 40)
    assert tdo == bits_of(a.idcode, 32) + [1] * 8, "IDCODE then TDI after 32 bits"
    assert not chain.violations, chain.violations
    st = await b.status()
    assert (st[3] >> 3) & 1 == 0, "late flag"


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_jtag_two_taps(dut):
    """Two TAPs in a chain: both IDCODEs after reset, a 10-bit IR scan, BYPASS in one
    TAP with the 300-bit USER register of the other, and IDCODE behind a BYPASS."""
    a, bb = tap_a(), tap_b()  # a next to the chip's TDI, bb next to its TDO
    b, chain = await new_bench(dut, [a, bb])
    rng = random.Random(4)
    await reset_to_idle(b)
    tdo = await checked_scan(b, chain, "DR", [0] * 64)
    assert value_of(tdo[:32]) == bb.idcode and value_of(tdo[32:]) == a.idcode
    dut._log.info(f"JTAG chain IDCODEs: {value_of(tdo[:32]):#010x} {value_of(tdo[32:]):#010x}")

    # The first bits shifted in travel through A into B.
    tdo = await checked_scan(b, chain, "IR", bits_of(bb.op_user, 6) + bits_of(a.op_bypass, 4))
    assert tdo == bits_of(bb.ir_capture, 6) + bits_of(a.ir_capture, 4)
    assert a.ir == a.op_bypass and bb.ir == bb.op_user
    first = [rng.randrange(2) for _ in range(301)]
    tdo = await checked_scan(b, chain, "DR", first)
    assert tdo == [0] * 300 + [0], "USER starts at 0, then A's bypass bit"
    assert bb.user == value_of(first[:300])
    second = [rng.randrange(2) for _ in range(301)]
    tdo = await checked_scan(b, chain, "DR", second)
    assert tdo == first[:300] + [0], "USER read back behind A's BYPASS"

    await checked_scan(b, chain, "IR", bits_of(bb.op_bypass, 6) + bits_of(a.op_idcode, 4))
    tdo = await checked_scan(b, chain, "DR", [0] * 33)
    assert tdo[0] == 0 and value_of(tdo[1:]) == a.idcode
    dut._log.info("JTAG chain: 10-bit IR, 301-bit DR through BYPASS + USER, IDCODE behind BYPASS: ok")
    assert not chain.violations, chain.violations


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_jtag_pause_and_stay(dut):
    """One DR scan split over several commands: stay in Shift-DR (0x03), leave to
    Exit1-DR, wait in Pause-DR, come back through Exit2-DR, and an IR scan through
    Pause-IR. The TMS paths are host-given sequences."""
    a = tap_a()
    b, chain = await new_bench(dut, [a])
    rng = random.Random(5)
    await reset_to_idle(b)
    await checked_scan(b, chain, "IR", bits_of(a.op_user, 4))
    old = [rng.randrange(2) for _ in range(77)]
    await checked_scan(b, chain, "DR", old)
    parts = [[rng.randrange(2) for _ in range(n)] for n in (30, 20, 27, 10)]
    out = (tms_cmd([1, 0, 0]) + shift_cmd(parts[0], False) + shift_cmd(parts[1], False)
           + shift_cmd(parts[2]) + tms_cmd([0, 0, 0, 1, 0]) + shift_cmd(parts[3])
           + tms_cmd([1, 0]))
    nbytes = sum((len(p) + 7) // 8 for p in parts)
    got = await jtag_io(b, out, nbytes)
    tdo, k = [], 0
    for p in parts:
        nb = (len(p) + 7) // 8
        tdo += unpack(got[k:k + nb], len(p))
        k += nb
    tdi = sum(parts, [])
    await settle(b, chain)
    assert a.scans[-1][2] == tdi and a.scans[-1][3] == tdo, "one 87-bit scan in the model"
    assert tdo == (old + tdi)[:87]
    assert a.user == value_of((old + tdi)[87:87 + 77])
    assert a.state == RTI

    # IR scan: 2 bits, Exit1-IR, Pause-IR, Exit2-IR, the last 2 bits.
    ir = bits_of(a.op_idcode, 4)
    out = (tms_cmd([1, 1, 0, 0]) + shift_cmd(ir[:2]) + tms_cmd([0, 1, 0]) + shift_cmd(ir[2:])
           + tms_cmd([1, 0]))
    got = await jtag_io(b, out, 2)
    await settle(b, chain)
    assert unpack(got[:1], 2) + unpack(got[1:], 2) == bits_of(a.ir_capture, 4)
    assert a.ir == a.op_idcode
    tdo = await checked_scan(b, chain, "DR", [0] * 32)
    assert value_of(tdo) == a.idcode
    dut._log.info("JTAG pause and stay: 87-bit DR in four commands, IR through Pause-IR: ok")


@cocotb.test(timeout_time=300, timeout_unit="ms")
# the sweep goes on to settings that are late on purpose; the test reads the flag per setting
@late_on_purpose
async def test_jtag_tck_speed(dut):
    """TCK half period from the data memory. Within a byte the rising edges must be
    2 x HALF ticks apart and the late flag must stay clear; between bytes TCK low may
    be longer. The data must be right at every setting."""
    results = {}
    b = None
    for half in (0, 1000, 37, 10, 5, 4, 3, 2, 1):
        a = tap_a()
        if b is None:
            b, chain = await new_bench(dut, [a], half)
        else:
            chain.stop()
            chain = Chain(b, [a])
            await jtag_start(b, half)
            chain.violations.clear()
        rng = random.Random(half)
        await reset_to_idle(b)
        tdo = await checked_scan(b, chain, "DR", [0] * 32)
        assert value_of(tdo) == a.idcode
        await checked_scan(b, chain, "IR", bits_of(a.op_user, 4))
        tdi = [rng.randrange(2) for _ in range(77)]
        await checked_scan(b, chain, "DR", tdi)
        chain.rises.clear()
        chain.falls.clear()
        tdo = await checked_scan(b, chain, "DR", [0] * 77)
        assert tdo == tdi, f"half {half}"
        h = half or 10
        # Rising edges of the 77 shift bits: in groups of 8 within each TDI byte.
        r = chain.rises[3:3 + 77]
        # Byte boundaries and the last bit (TMS goes high before it) may be longer.
        inner = [r[i + 1] - r[i] for i in range(75) if (i + 1) % 8]
        f = chain.falls[3:3 + 77]
        high = [fi - ri for ri, fi in zip(r, f)]
        gaps = [r[i + 1] - r[i] for i in range(76) if (i + 1) % 8 == 0 or i == 75]
        late = ((await b.status())[3] >> 3) & 1
        exact = set(inner) == {2 * h * TICK_PS}
        results[half] = (min(inner) // TICK_PS, max(inner) // TICK_PS, min(high) // TICK_PS, late)
        dut._log.info(f"JTAG TCK HALF {half} ({h}): rise to rise {min(inner) / 1e3:.0f}.."
                      f"{max(inner) / 1e3:.0f} ns, high {min(high) / 1e3:.0f} ns, late {late}, "
                      f"exact {exact}; byte gaps {min(gaps) / 1e3:.0f}..{max(gaps) / 1e3:.0f} ns")
        if h >= 4:
            assert exact and not late, results[half]
        assert not chain.violations, chain.violations
    dut._log.info(f"JTAG TCK results (min, max rise-to-rise ticks, min high ticks, late): {results}")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_jtag_errors(dut):
    """A shift of 0 bits does nothing; an unknown command byte is stored at ERR and the
    firmware halts (STATUS shows hart 0 halted)."""
    a = tap_a()
    b, chain = await new_bench(dut, [a])
    await reset_to_idle(b)
    await settle(b, chain)
    rises = len(chain.rises)
    await jtag_io(b, [0x02, 0, 0, 0x01, 0], 0)
    await ClockCycles(dut.clk, 200)
    assert len(chain.rises) == rises, "no TCK for zero-length commands"
    tdo = await checked_scan(b, chain, "DR", [0] * 32)
    assert value_of(tdo) == a.idcode
    await jtag_io(b, [0x7E], 0)
    await ClockCycles(dut.clk, 100)
    st = await b.status()
    assert st[0] >> 6 & 1, "hart 0 halted"
    assert (await b.xfer([0x13, 2, 0]))[2] == 0x7E, "ERR"
    dut._log.info("JTAG errors: zero-length shift and TMS ignored, unknown command 0x7E halts with ERR = 0x7E")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_jtag_tdo_delay(dut):
    """Longest TDO clock-to-output delay of the target (TCK fall to TDO change) at which
    the data is still read right, for two TCK speeds."""
    b = Bench(dut)
    await b.start()
    chain = None
    best = {}
    for half in (4, 10):
        best[half] = None
        for delay_ns in range(0, 40 * (half + 2), 20):
            a = tap_a()
            if chain:
                chain.stop()
            chain = Chain(b, [a], tdo_delay_ps=delay_ns * 1000)
            await jtag_start(b, half)
            rng = random.Random(delay_ns)
            await reset_to_idle(b)
            await scan(b, "IR", bits_of(a.op_user, 4))  # TDI only: not affected by the delay
            tdi = [rng.randrange(2) for _ in range(77)]
            await scan(b, "DR", tdi)
            tdo = await scan(b, "DR", [0] * 77)
            await settle(b, chain)
            ok = tdo == tdi and a.scans[-1][3] == tdo
            dut._log.info(f"JTAG TDO delay HALF {half}, {delay_ns} ns: {'pass' if ok else 'FAIL'}")
            if not ok:
                break
            best[half] = delay_ns
    dut._log.info(f"JTAG longest TDO delay that passes (ns): {best}")
    assert best[4] is not None and best[4] >= 80 and best[10] >= 300, best
