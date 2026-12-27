# 예제 Ternwire 의 노드 모형: ./run model 에서 칩 자리에 서고, MISTAKE 가 이름 붙인 잘못을 일부러 함
"""A simple node for Ternwire. It shows that the tests can be passed, and with MISTAKE that they notice mistakes."""
import os

import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time

W = 0                                       # the wire is on P0
MISTAKES = {                                # what the node does wrong: the test that must notice it
    "last_digit_first": "test_examples",    # R4
    "long_pause": "test_examples",          # R3: 1.2 us between two pulses
    "drives_high": "test_bytes",            # R1
    "no_rest": "test_bytes",                # R9: the next frame begins 2 us after the last one
    "believes_every_answer": "test_answers",            # R7
    "gives_up_early": "test_answers",       # R8: 9 us after the sixth pulse
    "loses_the_fifth_report": "test_slow_computer",     # R11
}


class Node:
    def __init__(self, side, pc):
        self.side, self.pc, self.wrong = side, pc, os.environ.get("MISTAKE")
        cocotb.start_soon(self._run())

    async def _answer(self):
        """The digit of the answer, or None if no answer begins in time."""
        line = self.side.line(W)
        late = Timer(9 if self.wrong == "gives_up_early" else 12, "us")
        if await First(line.falling_edge, late) is late:
            return None
        start = get_sim_time("ns")
        await line.rising_edge
        return round((get_sim_time("ns") - start) / 1000) - 1

    async def _run(self):
        frames = 0
        while True:
            byte = await self.pc.take()
            await Timer(2 if self.wrong == "no_rest" else 6, "us")
            digits = [byte // weight % 3 for weight in (243, 81, 27, 9, 3, 1)]
            if self.wrong == "last_digit_first":
                digits.reverse()
            for i, d in enumerate(digits):
                if i:
                    await Timer(1200 if self.wrong == "long_pause" else 1000, "ns")
                self.side.drive(W, 0)
                await Timer(d + 1, "us")
                self.side.drive(W, 1 if self.wrong == "drives_high" else None)
            answer = await self._answer()
            right = answer == sum(digits) % 3 or self.wrong == "believes_every_answer"
            frames += 1
            if self.wrong != "loses_the_fifth_report" or frames != 5:
                await self.pc.give([0x54 if answer is None else 0x4B if right else 0x45])
