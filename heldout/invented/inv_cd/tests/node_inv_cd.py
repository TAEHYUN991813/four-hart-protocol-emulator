# 지어낸 버스 inv_cd 를 말하는 노드의 간단한 모형: 컴퓨터의 명령을 받아 요청을 보내고, 답을 읽어 보고
"""Node(side, pc): the chip of inv_cd as the text describes it. It works from the moment it is made.

Each time that the text gives as a range can be set, in ns: Node(side, pc, low=1350). Without further arguments all times lie
inside their ranges; Node(side, pc, **EARLY) and Node(side, pc, **LATE) stand at the two ends of all of them. The text limits
the time at which a report reaches the computer; that is up to 60 us after the node has handed it over (BENCH.md)."""
import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time

CLK, DATA = 0, 1

TIMES = dict(
    quiet=200_000,                                          # after power-up
    since_rise=200_000, since_low=50_000, start=2_000,      # the line is free; the request starts this much later
    setup=625, low=1250, period=2500, release=625,          # the request
    hold=40_000, first_low=2500, first_period=3750,         # faults 02 and 03
    watch=10_000, give_up=120_000, turn=10_000,             # the ready: from when, up to when; then the turn pulse
    look=0, look_end=7_000,                                 # looks at DATA: from each fall, from the last rise
    none=120_000, good=10_000, wrong=7_000, refused=0, bad=0)   # reports handed over: from R, S, S, the ready, the last byte
EARLY = dict(start=0, setup=725, low=1150, period=2400, release=525, hold=39_000, first_low=2400, first_period=3650,
             give_up=100_100, turn=5_000, look=-290, look_end=5_000, none=100_100, wrong=5_000)
LATE = dict(start=500_000, setup=525, low=1350, period=2600, release=725, hold=41_000, first_low=2600, first_period=3850,
            turn=20_000, look=1350 + 290, look_end=9_500, none=340_000, good=240_000, wrong=240_000, refused=240_000, bad=240_000)


def now():
    return round(get_sim_time("ps"))


async def at(t):
    if t > now():
        await Timer(t - now(), "ps")


class Node:
    def __init__(self, side, pc, **times):
        assert times.keys() <= TIMES.keys(), times
        self.side, self.pc = side, pc
        self.t = {name: ns * 1000 for name, ns in {**TIMES, **times}.items()}
        self.up = self.clk_rise = self.data_change = now()
        self.clk_rise -= self.t["since_rise"]               # no rise yet
        side.drive(CLK, 1)
        side.drive(DATA, None)
        self.tasks = [cocotb.start_soon(self._watch_data()), cocotb.start_soon(self._run())]

    async def _watch_data(self):
        while True:
            await self.side.line(DATA).value_change
            self.data_change = now()

    async def _run(self):
        while True:
            await self.pc.give(await self.command())

    async def command(self):
        """Takes one command, carries it out and returns its report."""
        take, t = self.pc.take, self.t
        kind = await take()
        fault = seed = length = 0
        if kind in (1, 2):
            fault = await take() if kind == 2 else 0
            seed, length = await take(), await take()
        data = [await take() for _ in range(length)]
        came = now()
        if kind not in (1, 2) or kind == 2 and fault not in (1, 2, 3) or seed > 0x7F or length > 64:
            await at(came + t["bad"])
            return [9]
        await self.line_free(came)
        R = await self.send(self.request(seed, data, fault), fault)
        ready = await self.ready(R)
        if ready is None:
            await at(R + t["none"])
            return [7 if fault else 1]
        if fault:
            await at(ready + t["refused"])
            return [8]
        seen, S = await self.receive(ready)
        await at(S + t["look_end"])
        report = self.judge(seen, self.side.level(DATA))
        await at(S + t["wrong" if report[0] else "good"])
        return report

    # ---- the request
    async def line_free(self, came):
        """Section 9: the command is complete since `came`; waits until both wires have been high for long enough."""
        t = self.t
        while True:
            go = t["start"] + max(came, self.up + t["quiet"], self.clk_rise + t["since_rise"], self.data_change + t["since_low"])
            if self.side.level(DATA) and now() >= go:
                return
            change = self.side.line(DATA).value_change
            if await (First(change, Timer(go - now(), "ps")) if self.side.level(DATA) else change) is change:
                self.data_change = now()

    def bits(self, byte):
        """Data bits 0 to 7, then even parity."""
        return [int(b) for b in f"{byte:08b}"[::-1]] + [bin(byte).count("1") % 2]

    def mix(self, start, data):
        """Section 4, with stage 1 in bit 0 and stage 7 in bit 6 of a number; the same for both directions."""
        out = []
        for byte in data:
            for k in range(8):
                byte ^= (start >> 6) << k
                start = (start << 1 | (start >> 6 ^ start >> 3) & 1) & 0x7F
            out.append(byte)
        return out

    def request(self, seed, data, fault):
        body = [seed, len(data)] + self.mix(seed, data)
        check = fault == 1
        for byte in body:
            check ^= byte
        return [b for byte in body + [check] for b in self.bits(byte)]

    async def send(self, bits, fault):
        """Sends the bits and returns the time of the last rise."""
        t, level = self.t, 1
        fall = now() + (0 if bits[0] else t["setup"])
        for i, bit in enumerate(bits):
            if bit != level:
                await at(fall - t["setup"])
                self.side.drive(DATA, None if bit else 0)
                level = bit
            await at(fall)
            self.side.drive(CLK, 0)
            long = fault == 3 and i == 0
            await at(fall + t["first_low" if long else "hold" if fault == 2 and i == len(bits) - 1 else "low"])
            self.side.drive(CLK, 1)
            self.clk_rise = now()
            fall += t["first_period" if long else "period"]
        await at(self.clk_rise + t["release"])
        self.side.drive(DATA, None)
        return self.clk_rise

    # ---- the answer
    async def ready(self, R):
        """The time at which DATA fell, or None."""
        await at(R + self.t["watch"])
        while self.side.level(DATA):
            left = R + self.t["give_up"] - now()
            if left <= 0:
                return None
            await First(self.side.line(DATA).value_change, Timer(left, "ps"))
        return now()

    async def receive(self, ready):
        """Clocks the answer. Returns its bits and the time of the last rise."""
        t, seen, count, fall = self.t, [], 28, ready + self.t["turn"]
        while count:
            for when, what in sorted([(0, 0), (t["low"], 1), (t["look"], None)], key=lambda step: step[0]):
                await at(fall + when)
                if what is None:
                    seen.append(self.side.level(DATA))      # the first one belongs to the turn pulse
                else:
                    self.side.drive(CLK, what)
                    self.clk_rise = now() if what else self.clk_rise
            fall += t["period"]
            count -= 1
            if len(seen) == 19:                             # turn pulse, HDR and LEN
                count += 9 * self.payload(seen[1:])
        return seen[1:], self.clk_rise

    def values(self, seen):
        return [int("".join(map(str, seen[i:i + 8]))[::-1], 2) for i in range(0, len(seen), 9)]

    def payload(self, seen):
        """How many payload bytes the LEN of an answer announces."""
        length = self.values(seen)[1]
        return length if length <= 64 else 0

    def judge(self, seen, end):
        """Section 7: the report of an answer."""
        data = self.values(seen)
        check = 0
        for byte in data:
            check ^= byte
        if data[1] > 64:
            return [2]
        if any(sum(seen[i:i + 9]) % 2 for i in range(0, len(seen), 9)):
            return [3]
        if check:
            return [4]
        if data[0] < 0x80:
            return [5]
        if not end:
            return [6]
        return [0, data[1]] + self.mix(data[0] & 0x7F, data[2:-1])
