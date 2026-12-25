# 보드와 같은 host 순서로 칩 abz.pe 를 돌리고 A, B, Z 핀 변화를 G474 TIM3 encoder x4 와 TIM2 ETR 모델로 세어 이동마다 예측을 쓰는 cocotb 시험
"""Prediction of the ABZ board run (G474 TIM3 encoder and TIM2 ETR against firmware/abz.pe).

The chip is driven by abz_seq.py through pehost.Chip on host_cocotb's pin layer, as the
board does with DemoChip. The G474 side is modelled from RM0440 Table 296 (encoder x4,
SMS = 0011, CC1P = CC2P = 0) with TI1 = B (PA6, chip P1) and TI2 = A (PA7, chip P0):
  TI1 (B) rising: down if A high, up if A low;  TI1 falling: up if A high, down if A low;
  TI2 (A) rising: up if B high, down if B low;  TI2 falling: down if B high, up if B low;
and TIM2 counts rising edges of Z (PA5). Both counters are set to 0 after the start, as
the board's driver does ('Z' to the G474 once the generator drives A = B = 0, Z = 1).
Writes abz_prediction_20261123.json with, per move, the TIM3 count (0..65535), the Z count
and the chip's own counter (CNT, CERR, CIDX, CLAST). It also checks the TIM3 model against
the plain arithmetic (forward n states: -n; reverse: +n).
"""
import json
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, First

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..", "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "test"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from host_cocotb import CocotbPins, in_thread  # noqa: E402
from pehost.chip import Chip  # noqa: E402
import abz_seq  # noqa: E402

PA, PB, PZ = 0, 1, 2


class G474Model:
    def __init__(self, dut):
        self.dut, self.tim3, self.tim2, self.on = dut, 0, 0, False
        self.last = None

    def lv(self):
        v = int(self.dut.uio_out.value) & int(self.dut.uio_oe.value)
        return v & 1, (v >> 1) & 1, (v >> 2) & 1

    async def run(self):
        self.last = self.lv()
        while True:
            await First(Edge(self.dut.uio_out), Edge(self.dut.uio_oe))
            a, b, z = self.lv()
            pa, pb, pz = self.last
            if self.on:
                if b != pb and a == pa:
                    self.tim3 += (-1 if a else 1) if b else (1 if a else -1)
                elif a != pa and b == pb:
                    self.tim3 += (1 if b else -1) if a else (-1 if b else 1)
                elif a != pa and b != pb:
                    self.tim3 += 0                  # not counted by the model; the chip would show CERR
                if z and not pz:
                    self.tim2 += 1
            self.last = (a, b, z)


@cocotb.test(timeout_time=4000, timeout_unit="ms")
async def test_abz_board(dut):
    words, labels = assemble(open(os.path.join(ROOT, "firmware", "abz.pe"), encoding="utf8").read(), {})
    pins = CocotbPins(dut, pulldown=0)
    await in_thread(pins.clock, 50_000_000)
    chip = Chip(pins)
    await in_thread(chip.hard_reset, 50)
    g = G474Model(dut)
    cocotb.start_soon(g.run())
    await in_thread(abz_seq.start, chip, words, labels["hart1"])
    await ClockCycles(dut.clk, 20000)            # the counter hart builds its table (~26 us)
    g.tim3, g.tim2, g.on, g.last = 0, 0, True, g.lv()
    dut._log.info("ABZ_BOARD start: A B Z = %s" % (g.lv(),))
    out, ok = [], True
    for k, mv in enumerate(abz_seq.MOVES["moves"]):
        chipc = await in_thread(abz_seq.move, chip, k, mv, chip.p.wait)
        await ClockCycles(dut.clk, 10)
        exp = sum((-m["states"] if not m["reverse"] else m["states"]) for m in abz_seq.MOVES["moves"][:k + 1])
        rec = {"move": k, "tim3": g.tim3 & 0xFFFF, "tim3_signed": g.tim3, "z": g.tim2, "chip": chipc}
        ok &= g.tim3 == exp
        out.append(rec)
        dut._log.info("ABZ_BOARD move %d %s: TIM3 %d (arithmetic %d) Z %d chip %s" % (k, mv, g.tim3, exp, g.tim2, chipc))
    if os.environ.get("ABZ_WRITE") == "1":
        with open(os.path.join(HERE, "abz_prediction_20261123.json"), "w") as f:
            json.dump({"rule": "abz-board-v1", "source": "test_abz_board.py (RTL of src/, icarus)",
                       "moves": abz_seq.MOVES, "after_each_move": out}, f, indent=1)
            f.write("\n")
    assert ok, "TIM3 model differs from the arithmetic"
