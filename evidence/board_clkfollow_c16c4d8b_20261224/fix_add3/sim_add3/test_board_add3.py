# 고친 clkfollow 보드 이미지와 처음 이미지를 칩 RTL 에서 가까운 주기 순서로 돌려 ADD3 의 예측을 만드는 cocotb 시험
"""Env: CF_DIR (board folder), CF_SIM_VCP (output), CF_KEY = cf_main (new firmware) | cf_old (first firmware).
The bench is that of test_board_clkfollow.py (clock ratio 37 ppm off, random phase, 16-bit capture); only the images
(chip_add3/) and the list of periods differ: two bases, steps of 9, 17 and 22 ticks and back, one load."""
import json, os, cocotb
from cocotb.triggers import ClockCycles
from cocotb.utils import get_sim_time
from late_check import no_late_at_end
import test_board_clkfollow as t0
import cf_common as cc
from test import Bench
CF, KEY = os.environ["CF_DIR"], os.environ["CF_KEY"]
TEXT = {"cf_main": "chip_add3/clkfollow_tx_board.pe", "cf_old": "chip/clkfollow_tx_board.pe"}
LIST = [p for b in (300, 1144) for p in (b, b + 9, b, b + 17, b, b + 22, b)]


class Host(t0.Host):
    async def load(self, key, phase):
        img = json.load(open(os.path.join(CF, "chip_add3", "images_board_clkfollow.json")))[key]
        words = await self.b.run_program(text=open(os.path.join(CF, TEXT[key]), encoding="utf8").read(), harts=1)
        assert words == img["words"], f"{key}: assembled words differ from the json"
        await ClockCycles(self.dut.clk, 200)
        self.w(f"# {get_sim_time('ps') / 1e12:.9f} phase {phase} image {key} round 1\n")


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_board_add3(dut):
    b = Bench(dut); await b.start()
    for pin in (0, 2, 3): b.drive(pin, 0)
    out = open(os.environ["CF_SIM_VCP"], "w"); h = Host(dut, b, out)
    h.w(f"# 0 sim tick_ps {t0.TICK_PS:.6f} rho_true {t0.TICK_PS / t0.CLK_PS:.9f} seed {t0.SEED}\n")
    await h.load(KEY, "NEAR" if KEY == "cf_main" else "NEAROLD"); prev = None
    for p in LIST:
        refs, ev = await h.burst(p); line = t0.true_line(KEY, p, refs, ev).strip() + f" step {'-' if prev is None else p - prev}"; prev = p
        h.w(line + "\n"); dut._log.info(line)
    out.close()
