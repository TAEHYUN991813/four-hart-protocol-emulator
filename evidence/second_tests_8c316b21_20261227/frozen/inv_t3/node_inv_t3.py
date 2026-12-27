# 지어낸 프로토콜 inv_t3(SlotCall)의 노드 모형: 컴퓨터의 명령을 받아 요청을 보내고 응답을 읽어 보고하는, 본문대로 움직이는 단순한 노드
"""A simple node of protocol inv_t3 (SlotCall), written from spec.md alone.

Node(side, pc) works from the moment it is made. Every time that the text leaves to the node stands in RANGE. pace says
which value it takes from there: "mid", "fast" (always the lowest), "slow" (always the highest) or "mixed" (a random one each
time); times={name: ns} fixes single ones, also outside the range, for a node that is wrong on purpose."""
import random

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

CLK, FRM, DO, DI = 0, 1, 2, 3
US = 1000

RANGE = dict(                                       # ns
    frm_to_clk=(1800, 2200), clk_low=(700, 900), clk_high=(700, 900), byte_gap=(3800, 4200), clk_to_frm=(1500, 1700),
    do_set=(200, 400), do_end=(700, 900),           # DO after a CLK fall, and after the last CLK rise
    look=(-100, 100),                               # when the node looks at DI, from the CLK rise
    call_to_frm=(4000, 10000), deadline=(119000, 121000),
    start=(0, 200000), retry=(100000, 200000), after_reset=(100000, 300000),
    sign_every=(950000, 1050000), sign_low=(3600, 4400), count_from=(2000, 3600), count_to=(4400, 8000),
    missing=(3400000, 3600000), report=(0, 980000))
USUAL = dict(start=20000, report=20000)             # what a program at "mid" pace does with the two long ones


def check(data):
    """Section 6 with the register turned round: 0x86D mirrored in 12 bits is 0xB61."""
    r = 0xFFF
    for b in data:
        r ^= b
        for _ in range(8):
            r = r >> 1 ^ (0xB61 if r & 1 else 0)
    return int(f"{r:012b}"[::-1], 2)


class Node:
    LIMIT = 64                                      # payload bytes of a command

    def __init__(self, side, pc, pace="mid", times=None, seed=7, sign_first=None, after_reports=None):
        self.side, self.pc, self.pace = side, pc, pace
        self.times, self.rnd = dict(times or {}), random.Random(seed)
        self.sign_first = pace != "fast" if sign_first is None else sign_first      # a due sign goes before a waiting command
        self.after_reports = pace == "slow" if after_reports is None else after_reports     # a command waits for all reports
        self.in_step, self.s = False, 0
        self.busy = self.waiting = self.sign_on = False
        self.power = self.last_rise = self.last_sign = self.now()
        self.sign_end = self.end = self.last_given = self.di_fell = self.latest = -1e9
        self.queue = []                             # reports: [when it goes, bytes]
        self.timer, self.reported = 0, False
        for pin in (CLK, FRM, DO):
            side.drive(pin, 1)
        side.drive(DI, None)
        for job in (self.commands, self.signs, self.partner_signs, self.missing, self.reports):
            cocotb.start_soon(job())

    # ---- time
    @staticmethod
    def now():
        return round(get_sim_time("ps")) // 1000

    def t(self, name):
        """One value of RANGE by the pace of this node."""
        if name in self.times:
            return self.times[name]
        lo, hi = RANGE[name]
        if self.pace == "mid" and name in USUAL:
            return USUAL[name]
        x = {"fast": 0, "mid": 0.5, "slow": 1}.get(self.pace)
        return round((lo + (hi - lo) * (self.rnd.choice((0, 1, self.rnd.random())) if x is None else x)) / 20) * 20

    async def till(self, t):
        if t > self.now():
            await Timer(round(t - self.now()), "ns")

    # ---- the computer: commands in, reports out
    async def commands(self):
        while True:
            first = await self.pc.take()
            if first != 0x53:
                self.report([0x42])
                continue
            n = await self.pc.take()
            if n > self.LIMIT:
                await self.discard(n)
            else:
                await self.command(await self.payload_bytes(n))

    async def payload_bytes(self, n):
        return [await self.pc.take() for _ in range(n)]

    async def discard(self, n):
        await self.payload_bytes(n)
        self.report([0x42])

    def report(self, data):
        self.queue.append([self.now() + max(0, self.t("report") - 9 * US * len(data)), data])

    async def reports(self):
        while True:
            await Timer(1, "us")
            while self.queue:
                await self.till(self.queue[0][0])
                await self.hand_over(self.queue[0][1])
                self.queue.pop(0)
                self.last_given = self.now()

    async def hand_over(self, data):
        await self.pc.give(data)

    # ---- one command
    async def command(self, payload):
        """Waits for the start that the text allows, then the exchange: a reset if needed, and the data frame."""
        self.waiting, self.latest = True, 1e18
        base = max(self.now(), self.last_rise + 100 * US if self.last_rise > self.power else 0, self.end)
        if self.after_reports:
            while self.queue:
                await Timer(1, "us")
            base = max(base, self.last_given)
        self.latest = base + 200 * US
        await self.till(base + self.t("start"))
        await self.sign_over()
        self.busy, self.waiting = True, False
        cause = 0
        if not self.in_step:
            cause, _ = await self.exchange(self.frame(0x40, []))
            if not cause:
                self.in_step, self.s = True, 0
                await self.till(self.last_rise + self.t("after_reset"))
        if not cause:
            cause, got = await self.exchange(self.frame(self.s << 7, payload))
            if not cause:
                self.report([0x52, got[1], *got[2:-2]])
                self.s ^= 1
        if cause:
            self.in_step = False
            self.report([0x46, cause])
        self.busy, self.end = False, self.now()

    async def sign_over(self):
        while self.sign_on or self.now() < self.sign_end + 5 * US:
            await Timer(100, "ns")

    def frame(self, ctl, payload):
        c = check([ctl, len(payload), *payload])
        return [ctl, len(payload), *payload, c >> 8, c & 0xFF]

    async def exchange(self, request, tries=4):
        """(cause, response): sends the request up to four times."""
        for k in range(tries):
            if k:
                await self.till(self.failed + self.t("retry"))
            self.called_now = False
            await self.request(request)
            cause, got = 1, None
            self.called_now = await self.called()
            if self.called_now:
                got = await self.response()
                cause = self.judge(request, got)
            self.failed = self.now()
            if not cause:
                self.timer, self.reported = 0, False
                if got[0] & 0x20:
                    self.report([0x4D])
                break
        return cause, got

    def judge(self, request, got):
        if got[1] > 64:
            return 3
        if check(got[:-2]) != got[-2] << 8 | got[-1]:
            return 2
        return 3 if got[0] & 0xDF != request[0] or request[0] & 0x40 and got[1] else 0

    # ---- the wires of a frame
    async def clocks(self, k, act=None):
        """One CLK pulse, the k-th of the frame; act(fall) runs between the edges. Returns the time of the rise."""
        side = self.side
        await self.till(self.edge + self.t("frm_to_clk" if k == 0 else "byte_gap" if k % 8 == 0 else "clk_high"))
        side.drive(CLK, 0)
        fall = self.now()
        if act:
            await act(fall)
        await self.till(fall + self.t("clk_low"))
        side.drive(CLK, 1)
        self.edge = self.now()
        return self.edge

    async def request(self, data, bits=None):
        """bits: only so many of the frame, for a frame that is wrong on purpose."""
        self.side.drive(FRM, 0)
        self.edge = self.now()
        for k in range(bits or 8 * len(data)):
            bit = data[k // 8] >> (7 - k % 8) & 1

            async def put(fall):
                await self.till(fall + self.t("do_set"))
                self.side.drive(DO, bit)
            last = await self.clocks(k, put)
        await self.till(last + self.t("do_end"))
        self.side.drive(DO, 1)
        await self.frame_end(last)

    async def frame_end(self, last):
        await self.till(last + self.t("clk_to_frm"))
        self.side.drive(FRM, 1)
        self.last_rise = self.now()

    async def called(self):
        """Waits for the call; true when it came in time, then FRM is low again."""
        end = self.last_rise + self.t("deadline")
        while not self.last_rise < self.di_fell <= end:
            if self.now() >= end:
                return False
            await Timer(20, "ns")
        await self.till(self.di_fell + self.t("call_to_frm"))
        self.side.drive(FRM, 0)
        self.edge = self.now()
        return True

    def slots(self, n):
        return 2 if n > 64 else n + 4

    async def response(self):
        """Clocks the slots that LEN asks for, two when LEN is above 64. Returns the bytes."""
        got, k = [], 0
        while len(got) < 2 or len(got) < self.slots(got[1]):
            byte = 0
            for _ in range(8):
                look = self.t("look")
                if look < 0:                        # before the rise, so the CLK pulse is made here
                    level = await self.early_look(k, -look)
                else:
                    rise = await self.clocks(k)
                    await self.till(rise + look)
                    level = self.side.level(DI)
                byte, k = byte << 1 | level, k + 1
            got.append(byte)
        await self.frame_end(self.edge)
        return got

    async def early_look(self, k, early):
        seen = []

        async def look(fall):
            await self.till(fall + self.t("clk_low") - early)
            seen.append(self.side.level(DI))
        await self.clocks(k, look)
        return seen[0]

    # ---- signs and the timer
    async def signs(self):
        side, every, ref, dropped = self.side, self.t("sign_every"), None, False
        while True:
            if ref != max(self.last_rise, self.last_sign):
                ref, every, dropped = max(self.last_rise, self.last_sign), self.t("sign_every"), False
            left = ref + every - self.now()
            if left > 0:
                await Timer(min(left, 5 * US), "ns")
            elif dropped or self.busy or self.waiting and not (self.sign_first and self.now() + 10 * US < self.latest):
                dropped = True                      # the frame goes first; the next sign counts from its FRM rise
                await Timer(1, "us")
            else:
                self.sign_on, self.last_sign = True, self.now()
                side.drive(DO, 0)
                await Timer(self.t("sign_low"), "ns")
                side.drive(DO, 1)
                self.sign_on, self.sign_end = False, self.now()

    async def partner_signs(self):
        """Every low pulse on DI that lies wholly inside an FRM-high time and is long and short enough zeroes the timer."""
        line = self.side.line(DI)
        while True:
            await line.value_change
            if self.side.level(DI) == 0:
                start, whole = self.now(), self.side.level(FRM) == 1
                self.di_fell = start
                rise = self.last_rise
            elif whole and self.side.level(FRM) == 1 and rise == self.last_rise and \
                    self.t("count_from") <= self.now() - start <= self.t("count_to"):
                self.timer, self.reported = 0, False

    async def missing(self):
        limit = self.t("missing")
        while True:
            await Timer(2, "us")
            if self.side.level(FRM) == 1:
                self.timer += 2 * US
            if self.timer >= limit and not self.reported:
                self.reported = True
                self.report([0x4C])
