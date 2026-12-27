# 끝 조각(TAIL)만 켜고 TAIL2 는 끈 줄 모드 프레임이 제때 끝나 다음 프레임이 바로 나가는지 핀에서 확인하는 시험
# SPDX-License-Identifier: Apache-2.0
"""A line-mode frame with TAIL and without TAIL2 ends after its tail, and the line is free for the next frame
(docs/pblock.md, "Line mode in the chip", line setting 14). Pins and host link only.

Written for mutants of the fifth campaign (v4) that no test had caught when it stopped.
Run: make COCOTB_TEST_MODULES=test_open_tail"""
import cocotb
from late_check import no_late_at_end

from test import Bench
from test_open_line import DATA, SEND, load, run_frames
from test_su_linemode import bits_of, eth_w


@cocotb.test(timeout_time=20, timeout_unit="ms")
@no_late_at_end
async def test_two_frames_with_a_tail(dut):
    """The firmware sends the same frame twice, the second `txframe` starts when the line is free. TAIL holds the
    lane at 1 for five units of 4 clocks: each frame is its bits and then 20 clocks at 1, and there are two frames."""
    b = Bench(dut)
    await b.start()
    await load(b, SEND.format(pins=0xCE, ctrl="0xA4", n=len(DATA)))
    await eth_w(b, DATA)
    fr = await run_frames(b, ([0, 0x80], [10, 0], [14, 0x91]), 1200)
    assert len(fr) == 2, f"{len(fr)} frames on the line, want 2: {[(k, len(v)) for k, v in fr]}"
    for _, v in fr:
        v = [x[0] for x in v]
        assert v[3:3 + 32 * len(DATA):4] == bits_of(DATA) and v[1 + 32 * len(DATA):] == [1] * 20, v
