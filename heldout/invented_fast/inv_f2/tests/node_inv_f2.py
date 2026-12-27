# Lamplight(inv_f2) 노드 모형: DOWN 의 틀을 읽어 UP 으로 답하고 GOT, WRONG, LOST 를 컴퓨터에 보고하는 대조용 노드
"""A simple node of Lamplight, on drive(pin, level or None), line(pin), level(pin) and other(pin) of its side of the wires.

Node(side, pc) works from the moment it is made. The other arguments move it inside the limits of the text; wrong names
mistakes that it makes on purpose (the keys of MISTAKES)."""
import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time

DOWN, UP = 0, 1
NS, US = 1_000, 1_000_000                   # times are whole picoseconds
DATA, LIFE, ANSWER, EMPTY = 0x11, 0x22, 0x33, 0x44
MISTAKES = {
    "late answer": "starts its answers 60 us after the frame",
    "releases UP": "stops driving UP between its frames",
    "slow bits": "sends bits of 130.5 ns",
    "answers the group": "answers DATA to a group address too",
    "modulo 256": "calculates the payload check modulo 256",
    "no fill bits": "does not look at the five fill bits",
    "own frames only": "tests only frames with its own address",
    "wrong starts watch": "starts its watch again after a wrong frame",
    "LOST again": "repeats LOST while the partner stays silent",
    "eats the LOAD": "uses a LOAD for DATA with a wrong payload check",
    "waits for the rest": "stops until a LOAD is complete",
    "takes the next": "does not wait for 2 us of high after a wrong frame",
    "watch before length": "starts its watch at bit 95 of a right frame and looks for surplus bits only then",
}


def now():
    return round(get_sim_time("ps"))


def header_check(address, kind):
    """The remainder of the 16 bits and 11 zeros by x^11 + 0x595; the start value 0x7FF is added to the first 11 bits."""
    v = (address << 8 | kind) << 11 ^ 0x7FF << 16
    for i in range(26, 10, -1):
        if v >> i & 1:
            v ^= 0xD95 << (i - 11)
    return v


def payload_check(data):
    """The sum with the carry added at the low end; 0xFF is the other name of 0x00."""
    s = 0
    for d in data:
        s += d
        s = (s & 0xFF) + (s >> 8)
    return 0 if s == 0xFF else s


class Node:
    def __init__(self, side, pc, answer_us=25, report_us=40, lost_us=2500, load_us=0, shelf=99, shake=0, wrong=()):
        """answer_us: from the end of a frame to the answer; report_us: to the last byte of GOT or WRONG; lost_us: LOST;
        load_us: until a LOAD may be used; shelf: how many LOADs it holds; shake: ns by which every other change is off."""
        self.side, self.pc, self.down, self.wrong = side, pc, side.line(DOWN), wrong
        self.answer_us, self.report_us, self.lost_us = answer_us, report_us, lost_us
        self.load_us, self.shelf, self.shake = load_us, shelf, shake
        self.own = None
        self.loads = []                     # (data, time from which it is ready)
        self.reports = []                   # (time of the last byte, bytes)
        self.since = None                   # start of the watch
        side.drive(UP, 1)
        for job in (self._commands(), self._frames(), self._tell(), self._watch()):
            cocotb.start_soon(job)

    # ---- the computer

    async def _commands(self):
        while True:
            command = await self.pc.take()
            if command == 0xC1:
                own = await self.pc.take()
                self.group, self.mask = await self.pc.take(), await self.pc.take()
                self.own, self.since = own, now()
            elif command == 0xC2:
                if "waits for the rest" in self.wrong:
                    self.since, self.own, own = None, None, self.own
                data = [await self.pc.take() for _ in range(4)]
                if "waits for the rest" in self.wrong:
                    self.since, self.own = now(), own
                self.loads.append((data, now() + self.load_us * US))
                while len(self.loads) >= self.shelf:
                    await Timer(1, "us")

    async def _tell(self):
        """Hands over the reports, the last byte of each at its time."""
        while True:
            if self.reports:
                at, data = min(self.reports)
                if now() >= at - 45 * US:
                    self.reports.remove((at, data))
                    await self.pc.give(data[:-1])
                    if now() < at:
                        await Timer(at - now(), "ps")
                    await self.pc.give(data[-1:])
                    continue
            await Timer(1, "us")

    async def _watch(self):
        while True:
            await Timer(1, "us")
            if self.since is not None and now() >= self.since + self.lost_us * US:
                self.reports.append((now(), [0xD3]))
                self.since = now() if "LOST again" in self.wrong else None

    # ---- frames from the partner

    async def _next(self, last):
        """The next bit and the time of its middle change; None when that is missing 165 ns after the one before."""
        while True:
            await First(self.down.value_change, Timer(last + 165 * NS - now(), "ps"))
            if now() >= last + 165 * NS:
                return None, now()
            if now() > last + 97 * NS:
                return self.side.level(DOWN), now()

    async def _frames(self):
        while True:
            await self.down.value_change
            if self.side.level(DOWN) == 0:
                fault = await self._frame()
                if fault and "takes the next" not in self.wrong:
                    await self._high()

    async def _high(self):
        """Until DOWN has been high for 2 us."""
        while True:
            t = now()
            await First(self.down.value_change, Timer(2, "us"))
            if self.side.level(DOWN) == 1 and now() - t >= 2 * US:
                return

    async def _frame(self):
        """Reads one frame from its first change on; returns its fault, or None if there was no start word."""
        seen, last = [0], now()
        while seen[-8:] != [0, 0, 0, 1, 1, 0, 1, 1]:
            bit, last = await self._next(last)
            if bit is None:
                return None
            seen.append(bit)
        bits = []
        while len(bits) < 72:
            bit, last = await self._next(last)
            if bit is None:
                return self._bad(1, last, None)
            bits.append(bit)
        await Timer(100, "ns")
        if self.side.level(DOWN) == 1:
            await First(self.down.value_change, Timer(900, "ns"))
        address, kind, low, high, *data, pay = [sum(b << i for i, b in enumerate(bits[k:k + 8])) for k in range(0, 72, 8)]
        if now() < last + 1000 * NS:
            if ("watch before length" in self.wrong and kind in (DATA, LIFE) and pay == payload_check(data)
                    and low | high << 8 == header_check(address, kind)):
                self.since = last + 65 * NS
            return self._bad(1, now(), address)
        end = last + 65 * NS
        check = low | high << 8
        if "no fill bits" in self.wrong:
            check &= 0x7FF
        if check != header_check(address, kind):
            return self._bad(2, end, address)
        if pay != (sum(data) % 256 if "modulo 256" in self.wrong else payload_check(data)):
            if "eats the LOAD" in self.wrong:
                self.loads = self.loads[1:]
            return self._bad(3, end, address)
        if kind not in (DATA, LIFE):
            return self._bad(4, end, address)
        if self.own is None:
            return 0
        self.since = end
        own = address == self.own
        group = address == 0xFF or address & self.mask == self.group & self.mask
        if (own or group) and kind == DATA:
            self.reports.append((end + self.report_us * US, [0xD1, address, *data]))
        if own or group and kind == DATA and "answers the group" in self.wrong:
            await self._answer(kind, end)
        return 0

    def _bad(self, fault, end, address):
        if self.own is not None and not ("own frames only" in self.wrong and address != self.own):
            self.reports.append((end + self.report_us * US, [0xD2, fault]))
            if "wrong starts watch" in self.wrong:
                self.since = end
        return fault

    # ---- frames to the partner

    async def _answer(self, asked, end):
        start = end + (60 if "late answer" in self.wrong else self.answer_us) * US
        await Timer(start - now(), "ps")
        kind, data = LIFE if asked == LIFE else EMPTY, [0, 0, 0, 0]
        if asked == DATA and self.loads and self.loads[0][1] <= now():
            kind, data = ANSWER, self.loads.pop(0)[0]
        check = header_check(0, kind)
        bit = 130_500 if "slow bits" in self.wrong else 130 * NS
        half = 0
        for byte in (0xAA, 0xAA, 0xD8, 0, kind, check & 0xFF, check >> 8, *data, payload_check(data)):
            for i in range(8):
                for level in (1 - (byte >> i & 1), byte >> i & 1):      # the half before the middle, the half after it
                    at = start + (half - 1) * bit // 2 + (self.shake * NS * (1 if half % 4 > 1 else -1) if half > 1 else 0)
                    if at > now():
                        await Timer(at - now(), "ps")
                    self.side.drive(UP, level)
                    half += 1
        await Timer(start + 12_415 * NS - now(), "ps")
        self.side.drive(UP, None if "releases UP" in self.wrong else 1)
