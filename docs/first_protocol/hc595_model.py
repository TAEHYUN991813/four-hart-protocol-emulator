# 74HC595 의 동작과 입력 타이밍 한계만으로 쓴 모델(펌웨어, 어셈블러, 시뮬레이터를 쓰지 않음)
# SPDX-License-Identifier: Apache-2.0
"""A 74HC595 seen from its three inputs, written from the data sheet and not from the firmware.

Limits: Texas Instruments SCLS041J (December 1982, revised October 2021), section 6.6 Timing
Requirements, column SN74HC595, row VCC = 2 V. The table has rows for 2 V, 4.5 V and 6 V; a part
on 3.3 V lies between the first two, so the slower one is used.
The hold time (SER after SRCLK rising) is 0 ns there, so no later change of SER can break it.
"""

T_W = 100        # ns, SRCLK or RCLK high or low
T_SU_SER = 125   # ns, SER before SRCLK rising
T_SU_RCLK = 94   # ns, SRCLK rising before RCLK rising
T_CLK = 200      # ns, SRCLK period (fclock 5 MHz at most)


class Hc595:
    def __init__(self, t, ser, srclk, rclk):
        self.now = {"SER": ser, "SRCLK": srclk, "RCLK": rclk}
        self.last = {}      # (line, level) -> time of its last change to that level
        self.start = t
        self.shift = 0
        self.clocks = 0     # SRCLK rising edges since the last latch
        self.latched = []   # (QH..QA as a byte, clocks) at every RCLK rising edge
        self.least = {}     # limit name -> (smallest time seen, limit), in ns
        self.errors = []

    def _check(self, name, since, t, limit):
        if since is None:
            return
        self.least[name] = min(self.least.get(name, (t - since, limit)), (t - since, limit))
        if t - since < limit:
            self.errors.append(f"{name}: {t - since:g} ns, the data sheet asks for {limit} ns (at {t:g} ns)")

    def inputs(self, t, ser, srclk, rclk):
        """The levels of the three lines from time t (ns) on."""
        new = {"SER": ser, "SRCLK": srclk, "RCLK": rclk}
        rise = {n for n in new if new[n] and not self.now[n]}
        for line in ("SRCLK", "RCLK"):
            if new[line] != self.now[line]:
                self._check(f"{line} {'low' if new[line] else 'high'}", self.last.get((line, self.now[line])), t, T_W)
        if "SRCLK" in rise:
            self._check("SRCLK period", self.last.get(("SRCLK", 1)), t, T_CLK)
        for line in new:
            if new[line] != self.now[line]:
                self.last[line, new[line]] = t
        self.now = new
        if "SRCLK" in rise:
            changed = max(self.last.get(("SER", 0), self.start), self.last.get(("SER", 1), self.start))
            self._check("SER before SRCLK", changed, t, T_SU_SER)
            self.shift = (self.shift << 1 | ser) & 0xFF     # QA takes SER, QA goes to QB, ... QG to QH
            self.clocks += 1
        if "RCLK" in rise:
            self._check("SRCLK before RCLK", self.last.get(("SRCLK", 1)), t, T_SU_RCLK)
            self.latched.append((self.shift, self.clocks))
            self.clocks = 0
