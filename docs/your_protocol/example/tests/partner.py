# 예제 Ternwire 의 상대 장치 모형: 노드의 프레임을 읽으며 글의 시간을 모두 확인하고, 검사 자리로 답함
"""The partner of Ternwire on the four functions drive, line, level and other of the bench."""
import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time

W = 0                                       # the wire is on P0


def now():
    return round(get_sim_time("ns"))


class Partner:
    """Reads one frame after the other into `frames`, as (byte, pulses in us, start, end), and answers.

    plan: how to answer the next frames, one tuple for each: the digit (None: the right one), the time in ns from the sixth
    pulse to the answer (None: no answer), and what is added to the length of the answer in ns. Without an entry the
    right answer comes after 5 us."""

    def __init__(self, side):
        self.side, self.plan, self.frames, self.answering = side, [], [], False
        cocotb.start_soon(self._drivers())
        cocotb.start_soon(self._run())

    async def _drivers(self):
        """Looks all the time at what the node drives, because a wire that is driven high looks like a released one."""
        while True:
            node = self.side.other(W)
            assert node != 1, "R1: the node drives W high"
            assert node is None or not self.answering, "R5: the node drives W before the frame has ended"
            await Timer(100, "ns")

    async def _until(self, level, limit=None, what=""):
        """Waits until W has this level, at most until the time `limit`. Returns the time."""
        while self.side.level(W) != level:
            if limit is None:
                await self.side.line(W).value_change
            else:
                assert now() < limit, what
                await First(self.side.line(W).value_change, Timer(limit - now(), "ns"))
        return now()

    async def _run(self):
        end = None
        while True:
            start = fall = await self._until(0)
            assert end is None or start - end >= 5000, f"R9: the next frame begins {start - end} ns after the end of the last one"
            digits = []
            for i in range(6):
                if i:
                    fall = await self._until(0, rise + 1100, f"R3: W stays high after pulse {i}")
                    assert abs(fall - rise - 1000) <= 60, f"R3: W is high for {fall - rise} ns after pulse {i}"
                rise = await self._until(1, fall + 3100, f"R2: pulse {i + 1} lasts longer than 3 us")
                digits.append(round((rise - fall) / 1000) - 1)
                assert digits[-1] in (0, 1, 2) and abs(rise - fall - 1000 * (digits[-1] + 1)) <= 60, f"R2: pulse {i + 1} lasts {rise - fall} ns"
            self.answering = True
            digit, delay, longer = self.plan.pop(0) if self.plan else (None, 5000, 0)
            if delay is None:
                await Timer(12000, "ns")
            else:
                await Timer(delay, "ns")
                self.side.drive(W, 0)
                await Timer(1000 * ((sum(digits) % 3 if digit is None else digit) + 1) + longer, "ns")
                self.side.drive(W, None)
            end = await self._until(1, now() + 100, "R5: W stays low after the answer")
            self.answering = False
            self.frames.append((sum(d * 3 ** (5 - i) for i, d in enumerate(digits)), [d + 1 for d in digits], start, end))
