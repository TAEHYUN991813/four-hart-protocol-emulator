# 보드와 같은 host 순서로 칩 jtag.pe(TCK=P0, TMS=P2, TDI=P3, TDO=P1)를 돌리고 RM0440 대로 쓴 G474 TAP 두 개(경계 스캔 + Cortex-M4) 체인 모델에서 TDO 를 받아 예측을 쓰는 cocotb 시험
"""Prediction of the G474 JTAG board run (firmware/jtag.pe against the G474's two TAPs).

The chip is driven by jtag_seq.py through pehost.Chip on host_cocotb's pin layer, as the
board does with DemoChip. The G474 side is a chain of two TAP models:

  JTDI (chip P3) -> boundary scan TAP -> Cortex-M4 TAP -> JTDO (chip P1)

From RM0440 Rev 9 (docs/st_docs_1119/rm0440.txt of the integration tree):
  47.5      two serially connected TAPs, the boundary scan TAP (IR 5 bits) and the
            Cortex-M4 with FPU TAP (IR 4 bits); an IR scan of the chain is 9 bits; a TAP
            in BYPASS adds 1 bit to a data scan;
  Fig. 688  JTDI -> boundary scan TAP TDI, its TDO -> Cortex-M4 TAP TDI, its TDO -> JTDO;
  47.6.2    boundary scan IDCODE 0x16469041 (category 3 devices; this G474 reads DEV_ID
            0x469 at 0xE0042000, docs/overview.md);
  47.6.3    Cortex-M4 TAP IDCODE 0x4BA00477;
  47.4.3    TCK has an internal pull-down (modelled: P0 reads 0 when the chip does not
            drive it); JTDO floats (P1 is left to the bench's pull-up outside Shift-xR).
From IEEE 1149.1 as test/test_jtag_tap.py cites it (TI SSYA002C, SCBS042E), not from
RM0440 [assumed for the G474]: the controller state diagram; TMS and TDI sampled on the
rising edge of TCK, TDO changing on the falling edge and driven only in Shift-xR; the
IDCODE instruction selected in Test-Logic-Reset; BYPASS = all ones, a 1-bit register that
captures 0; an IR capture value whose two least significant bits are 01. The other IR
capture bits are not in RM0440: the model captures 00001 (boundary scan) and 0001
(Cortex-M4, the JTAG-DP value of Arm's ADIv5) [assumed]; judge_jtag.py compares only the
two least significant bits of each.
Writes jtag_prediction_20261123.json (JTAG_WRITE=1). JTAG_CONTROL=swap reverses the chain (a
control that must fail and writes nothing).
"""
import json
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..", "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "test"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from host_cocotb import CocotbPins, in_thread  # noqa: E402
from pehost.chip import Chip  # noqa: E402
import jtag_seq  # noqa: E402

DEFINES = {"TCK": 0, "TMS": 2, "TDI": 3, "TDO": 1}
BSC_ID, M4_ID = 0x16469041, 0x4BA00477

(TLR, RTI, SEL_DR, CAP_DR, SH_DR, EX1_DR, PAU_DR, EX2_DR, UPD_DR,
 SEL_IR, CAP_IR, SH_IR, EX1_IR, PAU_IR, EX2_IR, UPD_IR) = range(16)
NEXT = {  # state: (next for TMS = 0, for TMS = 1)
    TLR: (RTI, TLR), RTI: (RTI, SEL_DR),
    SEL_DR: (CAP_DR, SEL_IR), CAP_DR: (SH_DR, EX1_DR), SH_DR: (SH_DR, EX1_DR),
    EX1_DR: (PAU_DR, UPD_DR), PAU_DR: (PAU_DR, EX2_DR), EX2_DR: (SH_DR, UPD_DR),
    UPD_DR: (RTI, SEL_DR),
    SEL_IR: (CAP_IR, TLR), CAP_IR: (SH_IR, EX1_IR), SH_IR: (SH_IR, EX1_IR),
    EX1_IR: (PAU_IR, UPD_IR), PAU_IR: (PAU_IR, EX2_IR), EX2_IR: (SH_IR, UPD_IR),
    UPD_IR: (RTI, SEL_DR),
}


class Tap:
    """One TAP with IDCODE (selected by Test-Logic-Reset) and BYPASS (IR all ones)."""

    def __init__(self, name, ir_len, idcode, ir_capture):
        self.name, self.ir_len, self.idcode, self.ir_capture = name, ir_len, idcode, ir_capture
        self.state, self.ir = TLR, "IDCODE"
        self.ir_sr = self.dr_sr = 0
        self.dr_len, self.tdo = 1, None
        self.updates = []

    def rising(self, tms, tdi):
        s = self.state
        if s == CAP_DR:
            if self.ir == "IDCODE":
                self.dr_len, self.dr_sr = 32, self.idcode
            elif self.ir == (1 << self.ir_len) - 1:
                self.dr_len, self.dr_sr = 1, 0
            else:
                raise AssertionError("%s: instruction %r not modelled" % (self.name, self.ir))
        elif s == SH_DR:
            self.dr_sr = (self.dr_sr >> 1) | (tdi << (self.dr_len - 1))
        elif s == CAP_IR:
            self.ir_sr = self.ir_capture
        elif s == SH_IR:
            self.ir_sr = (self.ir_sr >> 1) | (tdi << (self.ir_len - 1))
        self.state = NEXT[s][tms]

    def falling(self):
        s = self.state
        if s == TLR:
            self.ir = "IDCODE"
        elif s == UPD_IR:
            self.ir = self.ir_sr
            self.updates.append(("IR", self.ir_sr))
        self.tdo = self.dr_sr & 1 if s == SH_DR else self.ir_sr & 1 if s == SH_IR else None


class G474Pins(CocotbPins):
    """host_cocotb's pins plus the G474's JTDO on P1 (driven only in Shift-xR)."""
    tdo = None

    def _ext(self):
        low = self.pulldown & ~self.pulled & ~self.host_oe & 0xFF
        oe, out = self.host_oe | low, self.host_out & self.host_oe
        if self.tdo is not None:
            oe |= 1 << DEFINES["TDO"]
            out = (out & ~(1 << DEFINES["TDO"])) | (self.tdo << DEFINES["TDO"])
        self.dut.ext_oe.value = oe
        self.dut.ext_out.value = out


async def g474(dut, pins, taps, stats):
    """The chain on the pad levels: TCK = P0, TMS = P2, TDI = P3; TDO to P1."""
    def lv():
        return CocotbPins._level(dut.uio_in)
    last = lv() >> DEFINES["TCK"] & 1
    while True:
        await Edge(dut.uio_in)
        v = lv()
        tck = v >> DEFINES["TCK"] & 1
        if tck == last:
            continue
        last = tck
        if tck:
            stats["rises"] += 1
            tms, tdi = v >> DEFINES["TMS"] & 1, v >> DEFINES["TDI"] & 1
            ins = [tdi] + [1 if t.tdo is None else t.tdo for t in taps[:-1]]
            for t, i in zip(taps, ins):
                t.rising(tms, i)
        else:
            for t in taps:
                t.falling()
            pins.tdo = taps[-1].tdo
            pins._ext()


def decode(r):
    idv, irv, byv = (jtag_seq.value(r[k]) for k in ("idcode", "ir", "bypass"))
    tdi_by = jtag_seq.value(jtag_seq.BYPASS_TDI)
    length = next((d for d in range(0, 32) if byv == (tdi_by << d) & 0xFFFFFFFF), None)
    return {"idcode_first": "0x%08X" % (idv & 0xFFFFFFFF), "idcode_second": "0x%08X" % (idv >> 32 & 0xFFFFFFFF),
            "idcode_tail": "0x%02X" % (idv >> 64), "ir_tdo": "0x%03X" % irv,
            "bypass_tdo": "0x%08X" % byv, "bypass_length": length}


@cocotb.test(timeout_time=2000, timeout_unit="ms")
async def test_jtag_board(dut):
    words, _ = assemble(open(os.path.join(ROOT, "firmware", "jtag.pe"), encoding="utf8").read(), DEFINES)
    img = json.load(open(os.path.join(HERE, "images_jtag.json")))["jtag"]
    assert img["words"] == words, "images_jtag.json is not jtag.pe with the defines"
    pins = G474Pins(dut, pulldown=1 << DEFINES["TCK"])   # G474 JTCK pull-down (RM0440 47.4.3)
    await in_thread(pins.clock, 50_000_000)
    chip = Chip(pins)
    await in_thread(chip.hard_reset, 50)
    taps = [Tap("boundary scan", 5, BSC_ID, 0b00001), Tap("Cortex-M4", 4, M4_ID, 0b0001)]
    control = os.environ.get("JTAG_CONTROL") == "swap"   # control: chain order reversed, must fail
    if control:
        taps.reverse()
    stats = {"rises": 0}
    cocotb.start_soon(g474(dut, pins, taps, stats))
    await ClockCycles(dut.clk, 10)
    runs, ok, before = [], True, 0
    want_rises = (len(jtag_seq.TO_SHIFT_DR) + jtag_seq.IDCODE_BITS + 2 * len(jtag_seq.UPD_TO_IDLE)
                  + len(jtag_seq.TO_SHIFT_IR) + jtag_seq.IR_BITS + len(jtag_seq.UPD_TO_SHIFT_DR) + jtag_seq.BYPASS_BITS)
    for half in jtag_seq.HALVES:
        r = await in_thread(jtag_seq.run, chip, words, half)
        d = decode(r)
        d["tck_rises"], before = stats["rises"] - before, stats["rises"]
        good = (d["idcode_first"] == "0x%08X" % M4_ID and d["idcode_second"] == "0x%08X" % BSC_ID
                and d["idcode_tail"] == "0x5A" and d["bypass_length"] == 2 and r["err"] == 0
                and d["tck_rises"] == want_rises and all(t.ir == (1 << t.ir_len) - 1 for t in taps))
        ok &= good
        r["decoded"] = d
        runs.append(r)
        dut._log.info("JTAG_BOARD HALF %d %s: %s (TCK rises wanted %d)"
                      % (half, "ok" if good else "WRONG", json.dumps(d), want_rises))
    await in_thread(chip.stop)
    if os.environ.get("JTAG_WRITE") == "1" and not control:
        with open(os.path.join(HERE, "jtag_prediction_20261123.json"), "w") as f:
            json.dump({"rule": "jtag-board-v1", "source": "test_jtag_board.py (RTL of src/, icarus)",
                       "defines": DEFINES, "chain_from_tdi": ["boundary scan (IR 5, 0x16469041)",
                                                             "Cortex-M4 (IR 4, 0x4BA00477)"],
                       "ir_judged_mask": "0x033", "runs": runs}, f, indent=1)
            f.write("\n")
    assert ok, "prediction differs from RM0440 values"
