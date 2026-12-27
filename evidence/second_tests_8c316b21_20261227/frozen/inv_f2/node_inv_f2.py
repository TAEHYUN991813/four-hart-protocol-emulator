# Lamplight(inv_f2) 노드의 간단한 모형: DOWN 의 프레임을 검사해 UP 으로 답하고 컴퓨터에 보고 (글의 한계값과 일부러 넣은 잘못은 인자로 고름)
"""A simple node of Lamplight, class Node(side, pc). It works from the moment it is made.

The keyword arguments choose where in the ranges of the text the node lies; the defaults lie in the middle. bugs names things that it does
wrong on purpose: each name stands once in the code below, in self.bug("..."). For ./run model both come from the environment, for example
NODE_F2="answer=50 err=late bugs=load_stays,lost_repeats"."""
import os

import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time

DOWN, UP, NS, US = 0, 1, 1000, 1_000_000


def now():
    return round(get_sim_time("ps"))


def header_check(address, kind):
    c = 0x7FF
    for bit in f"{address:08b}{kind:08b}":
        x = int(bit) ^ c >> 10
        c = (c << 1 & 0x7FF) ^ (0x595 if x else 0)
    return c


class Node:
    def __init__(self, side, pc, answer=30.0, report=20.0, lost=2500.0, take=0.0, buffer=1, late="answer", err="none", release=0.0, begin=0.0, bugs=()):
        """answer, report, lost: us after the end of the frame. take: us until it takes a waiting LOAD byte. buffer: whole LOADs that it
        holds. late: its choice where ANSWER and EMPTY are both right. err: none, late, early, mixed (the 15 ns). release: UP is driven
        from then on. begin: so long the whole SETUP waits in the queue."""
        opts = dict(x.split("=") for x in os.environ.get("NODE_F2", "").split())
        g = lambda name, value: type(value)(opts.get(name, value))
        self.side, self.pc, self.bugs = side, pc, set(opts.get("bugs", ",".join(bugs)).split(",")) - {""}
        self.answer, self.report, self.lost, self.take = g("answer", answer), g("report", report), g("lost", lost), g("take", take)
        self.buffer, self.late, self.err, self.release = g("buffer", buffer), g("late", late), g("err", err), g("release", release)
        self.begin = g("begin", begin)
        self.setup, self.loads, self.part, self.reports, self.watch, self.given = None, [], [], [], None, 0
        for job in (self._start(), self._commands(), self._listen(), self._hand_over(), self._lost()):
            cocotb.start_soon(job)

    async def until(self, t):
        if t > now():
            await Timer(t - now(), "ps")

    def bug(self, name):
        return name in self.bugs

    async def _start(self):
        await Timer(1, "ns") if not self.release else await Timer(self.release, "us")
        self.side.drive(UP, None if self.bug("up_released") else 1)
        if self.bug("up_pulse"):                                   # a short low when the program starts
            self.side.drive(UP, 0)
            await Timer(100, "ns")
            self.side.drive(UP, 1)

    # ---- commands of the computer
    async def _byte(self):
        """The next byte of the computer. take() alone looks every 40 ns, which makes a long silence slow to simulate."""
        while not getattr(self.pc, "_in", True):
            await Timer(1, "us")
        return await self.pc.take()

    async def _commands(self):
        whole = None
        if self.begin:
            while len(self.pc._in) < 4:
                await Timer(1, "us")
            whole = now()
            await Timer(self.begin, "us")
        took = [await self._byte() for _ in range(4)]
        if self.bug("watch_from_first_byte"):
            self.watch = self.first
        assert took[0] == 0xC1
        self.setup = took[1:]
        if not self.bug("watch_from_first_byte") and not self.bug("no_lost_without_frame"):
            self.watch = whole or now()
        while True:
            while len(self.loads) >= self.buffer and not self.bug("load_overwrites") or self.bug("second_load_never") and self.given:
                await Timer(1, "us")
            if self.take:                                          # the slowest that the text allows: only the first byte waits
                while not self.pc._in:
                    await Timer(1, "us")
                await Timer(self.take, "us")
            assert await self._byte() == 0xC2, "no LOAD where one has to start"
            self.part = []
            while len(self.part) < 4:
                byte = await self._byte()
                self.part = [] if self.bug("load_restarts_at_c2") and byte == 0xC2 else self.part + [byte]
            self.given += 1
            self.loads = ([] if self.bug("load_overwrites") else self.loads) + [(now(), self.part)]
            self.part = []

    # ---- frames on DOWN
    async def _edge(self, t):
        """The next change of DOWN before t, or None."""
        if t <= now():
            return None
        timer = Timer(t - now(), "ps")
        return None if await First(self.side.line(DOWN).value_change, timer) is timer else now()

    async def _middle(self, m, k):
        """The middle change of the bit after the one with its middle at m."""
        while True:
            t = await self._edge(m + 165 * NS)
            if t is None and self.bug("rest_is_one") and self.side.level(DOWN):
                return m + 130 * NS                                # takes the high wire for a bit 1
            if t is None or t - m > 97 * NS:
                return t

    async def _frame(self):
        """One frame from its first change on: (fault or None, its end, its bytes after the start word)."""
        bits, m, first, start = [0], now(), now(), None
        while start is None or len(bits) < start + 72:
            t = await self._middle(m, len(bits))
            if t is None:
                got = [] if start is None else self._bytes(bits[start:])
                return (None if start is None else 1), m + 165 * NS, got
            if self.bug("own_bit_time") and abs(t - first - len(bits) * 130 * NS) > 25 * NS:
                return (None if start is None else 1), t, []
            m = t
            bits.append(self.side.level(DOWN))
            if bits[-8:] == [0, 0, 0, 1, 1, 0, 1, 1] and (start is None or self.bug("new_start_word")) and (len(bits) == 24 or not self.bug("fixed_start")):
                start = len(bits)
            if self.bug("early_wrong") and start and len(bits) == start + 32:
                head = self._bytes(bits[start:])
                if head[2] | head[3] << 8 != header_check(head[0], head[1]):
                    await self.pc.give([0xD2, 2])
        got = self._bytes(bits[start:])
        if not self.bug("header_first") or self._fault(got) != 2:
            await self.until(m + 100 * NS)
            if not self.bug("surplus_ignored") and (not self.side.level(DOWN) or await self._edge(m + (400 if self.bug("short_window") else 1000) * NS)):
                return 1, now(), got
        return self._fault(got), m + 65 * NS, got

    @staticmethod
    def _bytes(bits):
        return [int("".join(map(str, bits[k:k + 8][::-1])), 2) for k in range(0, len(bits), 8)]

    def _fault(self, got):
        header, check = got[2] | got[3] << 8, sum(got[4:8]) % 255
        if self.bug("fill_ignored"):
            header &= 0x7FF
        if self.bug("kind_first") and got[1] not in (0x11, 0x22):
            return 4
        if header != header_check(got[0], got[1]):
            return 2
        if got[8] != check and not (self.bug("ff_is_00") and got[8] == 0xFF and check == 0) and not (self.bug("life_unchecked") and got[1] == 0x22):
            return 3
        if self.bug("life_needs_zeros") and got[1] == 0x22 and any(got[4:8]):
            return 3
        return 0 if got[1] in (0x11, 0x22) or self.bug("kind_ignored") else 4

    async def _listen(self):
        self.first = now()
        while True:
            while self.side.level(DOWN):
                await self.side.line(DOWN).value_change
            t0 = now()
            fault, end, got = await self._frame()
            if self.setup is None:
                continue
            if self.bug("load_blocks") and self.part:              # reads the rest of a LOAD before it does anything else
                while self.part:
                    await Timer(1, "us")
                continue
            if fault == 0:
                await self._right(t0, end, got)
            elif fault:
                await self._wrong(fault, end, got)
            elif self.bug("no_start_is_wrong"):
                self._tell([0xD2, 1], end)
            while not self.side.level(DOWN):
                await self.side.line(DOWN).value_change

    async def _wrong(self, fault, end, got):
        own, group, mask = self.setup
        if self.bug("early_wrong") and fault == 2:                 # it is told already
            pass
        elif self.bug("foreign_kind_silent") and fault == 4 and got[0] not in (own, 0xFF) and got[0] & mask != group & mask:
            pass
        elif not (self.bug("foreign_wrong_silent") and got and got[0] not in (own, 0xFF) and got[0] & mask != group & mask):
            self._tell([0xD2, fault], end)
        if self.bug("wrong_restarts_watch") or self.bug("wrong_wakes_watch") and self.watch is None:
            self.watch = end
        if self.bug("wrong_uses_load") and self.loads:
            self.loads.pop(0)
        if self.bug("wrong_is_answered") and got[:1] == [own]:
            await self._send(end, 0x44, [0] * 4)
        if self.bug("wait_fixed_2us"):
            return await Timer(2, "us")
        while not self.bug("no_2us_rest"):                         # everything is ignored until DOWN has been high for 2 us
            if self.side.level(DOWN) and await self._edge(now() + 2 * US) is None:
                break
            if not self.side.level(DOWN):
                await self.side.line(DOWN).value_change

    async def _right(self, t0, end, got):
        (own, group, mask), address, kind, data = self.setup, got[0], got[1], got[4:8]
        in_group = address & mask == (group if self.bug("group_not_masked") else group & mask)
        mine = address == own and not (self.bug("group_before_own") and in_group)
        taken = mine or in_group or address == 0xFF and not self.bug("no_broadcast")
        if not (self.bug("foreign_no_restart") and not taken or self.bug("only_own_restarts") and not mine) and \
                not (self.bug("no_second_watch") and self.watch is None):
            self.watch = end
        if taken and (kind != 0x22 or self.bug("life_is_told")):
            self._tell([0xD1, own if self.bug("got_own_address") else address, *data], end)
        if mine or taken and self.bug("group_is_answered"):
            if kind == 0x22 and not self.bug("life_uses_load"):
                await self._send(end, 0x22, data if self.bug("life_echoes") else [0] * 4)
            else:
                if self.bug("answer_waits_for_computer"):
                    while self.reports:
                        await Timer(1, "us")
                await self.until(end + round(self.answer * US) - US)
                ready = [x for x in self.loads if self.late == "answer" or x[0] <= t0 - 199 * US]
                if self.bug("part_is_used") and self.part and not ready:
                    ready = [(0, (self.part + [0] * 4)[:4])]
                if ready:
                    if ready[0] in self.loads and not self.bug("load_stays"):
                        self.loads.remove(ready[0])
                    await self._send(end, 0x33, ready[0][1])
                else:
                    await self._send(end, 0x44, [0] * 4)
        elif taken and self.bug("group_uses_load") and self.loads:
            self.loads.pop(0)

    # ---- frames on UP
    async def _send(self, end, kind, data):
        check = sum(data) % 255
        if self.bug("sends_ff") and check == 0 and any(data):
            check = 0xFF
        header = header_check(0, kind)
        raw = [0xAA, 0xAA, 0xD8, 0x00, kind, header & 255, header >> 8, *data, check]
        bits = [b >> i & 1 for b in raw for i in range(8)]
        for again in range(2 if self.bug("answers_twice") else 1):
            t0, level, n = end + round(self.answer * US) + again * 100 * US, 1, 0
            for h in range(1, 193):                                # half bits from the middle of bit 0; the last one is the rest
                want = 1 if h == 192 else bits[h // 2] ^ 1 ^ h & 1
                if want != level:
                    off = 0 if n == 0 else {"none": 0, "late": 15, "early": -15, "mixed": 15 - n % 2 * 30}[self.err]
                    off += 16 if self.bug("change_off") and n == 40 else 0
                    await self.until(t0 + ((h - 1) * 65 + off) * NS)
                    self.side.drive(UP, want)
                    level, n = want, n + 1
            if self.bug("up_released_after"):
                self.side.drive(UP, None)

    # ---- reports
    def _tell(self, data, end):
        self.reports.append((data, end + round((min(self.report, 240) if len(data) > 2 else self.report) * US)))

    async def _hand_over(self):
        while True:
            while not self.reports:
                await Timer(1, "us")
            data, t = self.reports[0]
            await self.until(t)
            if self.bug("drops_when_full") and len(data) > 4:
                data = data[:4] if len(self.pc._back) == 0 and self.pc.lock.locked() else data
            await self.pc.give(data)
            self.reports.pop(0)

    async def _lost(self):
        while True:
            if self.watch is None:
                await Timer(1, "us")
                continue
            w = self.watch
            await self.until(w + round(self.lost * US))
            if self.watch == w:
                self.watch = now() if self.bug("lost_repeats") else None
                if self.bug("lost_cuts_in"):
                    await self.pc.give([0xD3])
                else:
                    self.reports.append(([0xD3], now()))
