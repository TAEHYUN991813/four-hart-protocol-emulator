# 칩이 스텝 모터 구동기(A4988 꼴 STEP/DIR)를 부리는 호스트일 때, A4988 데이터시트의 논리 시간으로 쓴 모델로 위치·주기·펄스 폭을 판정하고 sigrok 기대값을 남기는 시험
"""sigrok row stepper_motor (heldout/sigrok_list, batch A).

Model: Allegro A4988 datasheet, logic timing: one microstep per rising STEP edge, the
direction is the DIR level at that edge; STEP high >= 1 us, STEP low >= 1 us, DIR set-up
>= 200 ns before and hold >= 200 ns after the rising edge. Written from the datasheet, not
from the decoder; only the text format of expect.json follows the decoder ('%0.0f' and the
sample rate of the VCD, 100 MHz)."""
import json
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, late, load  # noqa: E402
from test import Bench  # noqa: E402

STEP, DIR = 0, 1
CLK_NS = 20
RATE = 100_000_000  # sample rate of the VCD that judge_row.py writes (10 ns unit)
# (DIR, steps, period in ticks): 250k, 100k, 10k, 1k steps/s
MOVES = [(1, 6, 2500), (0, 3, 25000), (1, 9, 250), (0, 4, 100), (0, 2, 2500)]


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_stepper_motor(dut):
    b = Bench(dut)
    await b.start()
    with open(os.environ["ROW_FW"], encoding="utf8") as f:
        await load(b, f.read(), 1)
    step, dirl = Edges(b, STEP), Edges(b, DIR)
    host = Host(b)
    for d, n, p in MOVES:
        host.out += [d, n, p >> 8, p & 0xFF]
    await host.wait_sent(timeout_us=100_000)
    await Timer(sum(n * p for _, n, p in MOVES) * 40 + 200_000, unit="ns")
    await host.stop()
    assert (await late(b))[0] == 0

    # A4988 model on the recorded lines
    rises = [c for c, v in step.ev if v == 1]
    falls = [c for c, v in step.ev if v == 0]
    want_dirs = [d for d, n, _ in MOVES for _ in range(n)]
    assert len(rises) == len(want_dirs), f"{len(rises)} steps, commanded {len(want_dirs)}"
    for i, r in enumerate(rises):
        f = next(c for c in falls if c > r)
        assert (f - r) * CLK_NS >= 1000, f"step {i}: STEP high {(f - r) * CLK_NS} ns < 1 us"
        if i + 1 < len(rises):
            assert (rises[i + 1] - f) * CLK_NS >= 1000, f"step {i}: STEP low < 1 us"
        lv = dirl.level_at(r)
        for c, _ in dirl.ev:
            assert not (r - 10 < c <= r + 10), f"step {i}: DIR moved {(c - r) * CLK_NS} ns from STEP"
        assert lv == want_dirs[i], f"step {i}: DIR {lv}, commanded {want_dirs[i]}"
    k = 0
    for _, n, p in MOVES:
        for j in range(1, n):
            assert rises[k + j] - rises[k + j - 1] == 2 * p, f"step {k + j}: period"
        k += n
    pos, positions = 0, []
    for d in want_dirs:
        pos += 1 if d else -1
        positions.append(pos)
    dut._log.info(f"stepper: {len(rises)} steps, final position {pos}")

    # what the sigrok stepper_motor decoder must print (unit steps): for each step after
    # the first, the speed from the previous step and the position before this step
    # Only the position class goes to the judge: judge_row.py writes the VCD timescale as
    # "10.0 ns", which sigrok-cli 0.7.2 cannot parse, so the decoder gets no sample rate
    # and prints no speed (notes/batch_A.md). The speed text it would print is logged.
    anns, speeds = [], []
    for i in range(1, len(rises)):
        ss, es = 2 * rises[i - 1], 2 * rises[i]
        speeds.append("%0.0f steps/s" % (RATE / (es - ss)))
        anns.append((ss, es, "%0.0f steps" % positions[i - 1]))
    anns.sort()
    dut._log.info(f"stepper speeds (decoder format, not judged by sigrok here): {speeds}")
    out = os.environ["ROW_OUT"]
    flip_at = rises[1] * CLK_NS  # the DIR level of the second step
    with open(os.path.join(out, "expect.json"), "w") as f:
        json.dump({"pd": "stepper_motor:step=p0:dir=p1", "ann": "stepper_motor=position",
                   "expect": [t for _, _, t in anns],
                   "flip": {"ch": "p1", "t_ns": flip_at - 100, "dur_ns": 200},
                   "speed": "규격"}, f, ensure_ascii=False, indent=1)
    await ClockCycles(dut.clk, 10)
