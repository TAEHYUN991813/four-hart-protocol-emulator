# 시작 때 D+/D- SE0 구동을 더한 재열거 USB 펌웨어(usb_fs_pb_reenum.pe)의 SE0 길이·해제·이후 열거를 칩 패드에서 재는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run: make -B COCOTB_TEST_MODULES=test_usb_fs_pb_reenum

firmware/usb_fs_pb_reenum.pe is firmware/usb_fs_pb.pe with one step added at the very start:
D+ (P0) and D- (P1) driven to 0 (SE0) for SE0_MS ms, then both released, before the Protocol
Block setup and before `high PU`. On the board the 1.5 kOhm D+ pull-up is fixed to 3.3 V, so this
SE0 is the only disconnect the host can see when the chip is reloaded (USB 2.0 7.1.7.3: SE0 for
more than TDDIS 2.5 us is a disconnect; the host then waits for the attach and enumerates).

The pins are judged at the chip's pad signals of test/tb.v: uio_oe[0], uio_out[0] (D+),
uio_oe[1], uio_out[1] (D-) and uio_oe[2], uio_out[2] (PU, the attach in simulation). 'SE0 driven
by the chip' means uio_oe[1:0] = 11 and uio_out[1:0] = 00 at once.

The board value is SE0_MS 10 (10 ms). The tests assemble a text copy with SE0_MS 1 and SE0_PMS 2
(2 periods of 2500 ticks: 200 us, far above TDDIS 2.5 us), by substituting the two .equ lines.

  test_usb_reenum_se0          the SE0 starts within START of the run command, lasts SE0 to
                               SE0 + TOL, D+ and D- are never driven high before the attach, both
                               are released within REL after the SE0 and before PU goes high.
  test_usb_reenum_enumerates   after the SE0 the device answers the host model of test_usb_fs.py
                               with the sequence of its turn_run (test_usb_fs_turn_pb): reset,
                               GET_DESCRIPTOR(device, 64) at address 0, reset, SET_ADDRESS(7),
                               descriptors, SET_CONFIGURATION, HID requests, six reports, a report
                               sent again after a lost ACK, two tokens that are not ours; every
                               turnaround judged by turn_check.
  test_usb_reenum_control      the same judgement on the unchanged firmware/usb_fs_pb.pe: it must
                               find no SE0 driven by the chip before the attach (the check of the
                               first test fails there).
Lines start with 'REENUM'.
"""
import os
import re
import sys

import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from late_check import no_late_at_end  # noqa: E402
from test import CLK_PS  # noqa: E402
from test_usb_fs import (UsbPB, assemble, bench, enumerate_device, poll_reports,  # noqa: E402
                         turn_check)

FW_DIR = os.path.join(HERE, "..", "firmware")
REENUM_FW = os.path.join(FW_DIR, "usb_fs_pb_reenum.pe")
PLAIN_FW = os.path.join(FW_DIR, "usb_fs_pb.pe")

# ---------------------------------------------------------------- expected values
TICK_PS = 2 * CLK_PS                     # one hart tick = two clocks (docs/architecture.md): 40 ns
BOARD = {"SE0_MS": 10, "SE0_PMS": 10, "SE0_PER": 2500}   # the .equ values of the firmware file
TEST = {"SE0_MS": 1, "SE0_PMS": 2}       # substituted for the simulation
SE0_PER = BOARD["SE0_PER"]


def se0_ps(v):
    """SE0 length the firmware's timer gives: SE0_MS x SE0_PMS periods of SE0_PER ticks."""
    return v["SE0_MS"] * v["SE0_PMS"] * v.get("SE0_PER", SE0_PER) * TICK_PS


BOARD_SE0_PS = se0_ps(BOARD)             # 10 ms
SE0_PS = se0_ps(TEST)                    # 200 us
TDDIS_PS = 2500000                       # USB 2.0 7.1.7.3: SE0 longer than 2.5 us = disconnect
# The SE0 starts with the firmware's second instruction (low DM); the hart starts when the run
# command (CTRL 0x01 1) is taken, within that command's transfer. Bound: 25 ticks (1 us) after
# the transfer returned.
START_TICKS = 25
START_PS = START_TICKS * TICK_PS
# Duration (both pins driven 0 at once): from low DM to rel DP. The last twait ends exactly
# SE0_MS x SE0_PMS periods after tset (the instruction after low DM), and rel DP follows two djnz
# later, so the length is the timer's SE0 plus a few ticks; both edges pass the same pad path.
# Window: SE0 to SE0 + 25 ticks (1 us).
TOL_TICKS = 25
TOL_PS = TOL_TICKS * TICK_PS
# rel DM is the instruction after rel DP: both enables are off within 5 ticks (200 ns) of the end.
REL_TICKS = 5
REL_PS = REL_TICKS * TICK_PS
assert SE0_PS > TDDIS_PS and BOARD_SE0_PS > TDDIS_PS


def log_expect(tag):
    cocotb.log.info(
        f"REENUM {tag} expect: clock {CLK_PS} ps, tick {TICK_PS} ps; board SE0_MS "
        f"{BOARD['SE0_MS']} x SE0_PMS {BOARD['SE0_PMS']} x SE0_PER {SE0_PER} ticks = "
        f"{BOARD_SE0_PS / 1e9:g} ms; this run SE0_MS {TEST['SE0_MS']} SE0_PMS {TEST['SE0_PMS']}: "
        f"SE0 {SE0_PS / 1e6:g} us (> TDDIS {TDDIS_PS / 1e6:g} us); start at most {START_PS / 1e6:g} us "
        f"({START_TICKS} ticks) after the run command; duration {SE0_PS / 1e6:g} to "
        f"{(SE0_PS + TOL_PS) / 1e6:g} us (tolerance +{TOL_TICKS} ticks); both released within "
        f"{REL_PS / 1e3:g} ns ({REL_TICKS} ticks) of the SE0 end and before PU goes high; D+ and "
        f"D- never driven high before the attach")


def fw_text(path, over=None):
    """The firmware text, with the .equ lines of `over` substituted (one each)."""
    with open(path, encoding="utf8") as f:
        text = f.read()
    for name, v in (over or {}).items():
        text, n = re.subn(rf"^\.equ {name},\s*\d+", f".equ {name}, {v}", text, flags=re.M)
        assert n == 1, (name, n)
    return text


def board_values_match():
    """The test's BOARD dictionary is the firmware file's .equ values."""
    with open(REENUM_FW, encoding="utf8") as f:
        text = f.read()
    for name, v in BOARD.items():
        m = re.search(rf"^\.equ {name},\s*(\d+)", text, flags=re.M)
        assert m and int(m.group(1)) == v, (name, m and m.group(1), v)


class UsbPBRun(UsbPB):
    """UsbPB with a firmware text; keeps the times around the run command."""

    def __init__(self, text, name="pb"):
        self.text, self.name = text, name
        self.t_run0 = self.t_run1 = None

    async def start(self, b):
        from line_presets import commands
        words, _ = assemble(self.text)
        await b.xfer([0x01, 0])
        await b.load(words)
        await b.xfer([0x46, 0])              # SU_OWN: hart 0
        await b.xfer([0x02, 0])
        await b.xfer([0x01, 4])              # soft reset
        for c in commands("usb_fs"):
            await b.xfer(c)
        self.t_run0 = get_sim_time("ps")
        await b.xfer([0x01, 1])              # run
        self.t_run1 = get_sim_time("ps")
        return len(words)


class PadRec:
    """Every change of the chip's pad signals uio_oe[2:0], uio_out[2:0]: (ps, oe, out)."""

    def __init__(self, dut):
        self.dut = dut
        self.rows = [(get_sim_time("ps"),) + self._read()]
        cocotb.start_soon(self._run())

    def _read(self):
        return int(self.dut.uio_oe.value) & 7, int(self.dut.uio_out.value) & 7

    async def _run(self):
        while True:
            await First(self.dut.uio_oe.value_change, self.dut.uio_out.value_change)
            t = get_sim_time("ps")
            await Timer(1, unit="ps")        # both vectors settled
            s = self._read()
            if s != self.rows[-1][1:]:
                self.rows.append((t,) + s)

    def attach_time(self):
        return next((t for t, oe, out in self.rows if oe & out & 4), None)

    async def wait_attach(self, us):
        for _ in range(us):
            if self.attach_time() is not None:
                return self.attach_time()
            await Timer(1, unit="us")
        raise AssertionError(f"no attach (PU high) within {us} us")


def judge_se0(rows, t_run0, t_run1, t_att):
    """Check 1 on the pad record up to the attach t_att. Returns (m, faults): m the measured
    values, faults a list of strings (empty = the SE0 step is there as specified)."""
    faults, ivs, start = [], [], None
    seg = [(t, oe, out) for t, oe, out in rows if t < t_att]
    for t, oe, out in seg:
        se0 = (oe & 3) == 3 and (out & 3) == 0
        if se0 and start is None:
            start = t
        elif not se0 and start is not None:
            ivs.append((start, t))
            start = None
    if start is not None:
        ivs.append((start, t_att))
    high = [(t, oe, out) for t, oe, out in seg if oe & out & 3]
    m = {"se0": [((a - t_run1) / 1e6, (b - a) / 1e6) for a, b in ivs], "high": high}
    if high:
        faults.append(f"D+ or D- driven high before the attach: {high[:3]}")
    if not ivs:
        faults.append("no SE0 driven by the chip before the attach")
        return m, faults
    if len(ivs) > 1:
        faults.append(f"SE0 drive in {len(ivs)} pieces")
    a, b = ivs[0]
    m["start_us"], m["dur_us"] = (a - t_run1) / 1e6, (b - a) / 1e6
    if a < t_run0:
        faults.append(f"SE0 before the run command ({(a - t_run0) / 1e6:.3f} us)")
    if a > t_run1 + START_PS:
        faults.append(f"SE0 starts {m['start_us']:.3f} us after the run command (bound {START_PS / 1e6:g})")
    if not SE0_PS <= b - a <= SE0_PS + TOL_PS:
        faults.append(f"SE0 lasts {m['dur_us']:.3f} us (expected {SE0_PS / 1e6:g} to "
                      f"{(SE0_PS + TOL_PS) / 1e6:g})")
    after = [(t, oe, out) for t, oe, out in seg if t >= b]
    t_rel = next((t for t, oe, out in after if oe & 3 == 0), None)
    if t_rel is None:
        faults.append("D+ and D- not both released before the attach")
    else:
        m["rel_ns"] = (t_rel - b) / 1e3
        m["rel_to_attach_us"] = (t_att - t_rel) / 1e6
        if t_rel - b > REL_PS:
            faults.append(f"both released {m['rel_ns']:.0f} ns after the SE0 end (bound {REL_PS / 1e3:g})")
        drv = [(t, oe, out) for t, oe, out in seg if t > t_rel and oe & 3]
        if drv:
            faults.append(f"D+ or D- driven again between the release and the attach: {drv[:3]}")
    return m, faults


async def run_to_attach(dut, text, tag):
    b, h = await bench(dut)
    rec = PadRec(dut)
    unit = UsbPBRun(text)
    nwords = await unit.start(b)
    t_att = await rec.wait_attach(int(SE0_PS / 1e6) + 500)
    m, faults = judge_se0(rec.rows, unit.t_run0, unit.t_run1, t_att)
    cocotb.log.info(f"REENUM {tag}: {nwords} words; run command {unit.t_run0 / 1e6:.3f}.."
                    f"{unit.t_run1 / 1e6:.3f} us, attach {t_att / 1e6:.3f} us; measured {m}; "
                    f"faults {faults}")
    return b, h, unit, m, faults


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_usb_reenum_se0(dut):
    """Check 1 on usb_fs_pb_reenum.pe (SE0_MS 1, SE0_PMS 2): the chip drives SE0 from the start,
    for the timer's length, releases both lines and only then raises PU."""
    log_expect("SE0")
    board_values_match()
    _, _, _, m, faults = await run_to_attach(dut, fw_text(REENUM_FW, TEST), "SE0")
    assert faults == [], faults
    cocotb.log.info(f"REENUM SE0 PASS: start {m['start_us']:.3f} us after the run command, "
                    f"{m['dur_us']:.3f} us of SE0, released {m['rel_ns']:.0f} ns after it, "
                    f"{m['rel_to_attach_us']:.3f} us before PU")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_usb_reenum_enumerates(dut):
    """After the SE0 the device answers as usb_fs_pb.pe in test_usb_fs.turn_run."""
    log_expect("ENUM")
    b, h, unit, m, faults = await run_to_attach(dut, fw_text(REENUM_FW, TEST), "ENUM")
    assert faults == [], faults
    await h.wait_attach(us=10)               # the host model sees the attach (PU) too
    await enumerate_device(h, b, " reenum")
    await poll_reports(h, b, 6, " reenum")
    r1 = await h.in_tr(7, 1, "EP1 IN", ack=False)
    r2 = await h.in_tr(7, 1, "EP1 IN")
    assert r1[1] == r2[1] and r1[2][0] == r2[2][0], (r1, r2)
    assert await h.in_tr(3, 1, None) == "TIMEOUT"
    assert await h.in_tr(7, 2, None) == "TIMEOUT"
    lo, hi = turn_check(h, f"REENUM TURN {unit.name}", unit.name)
    cocotb.log.info(f"REENUM ENUM PASS: enumerated after {m['dur_us']:.3f} us of SE0, "
                    f"turnaround {lo:.2f}..{hi:.2f} bit times")


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_usb_reenum_control(dut):
    """Negative control: check 1 on the unchanged usb_fs_pb.pe finds no SE0 driven by the chip
    before the attach, so the check fails there."""
    log_expect("CONTROL")
    _, _, _, m, faults = await run_to_attach(dut, fw_text(PLAIN_FW), "CONTROL")
    assert m["se0"] == [], m
    assert "no SE0 driven by the chip before the attach" in faults, faults
    cocotb.log.info(f"REENUM CONTROL PASS: usb_fs_pb.pe drives no SE0 before the attach "
                    f"(check 1 faults: {faults})")
