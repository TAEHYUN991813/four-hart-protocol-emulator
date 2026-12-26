# FourDrop 노드의 단순 모형: 본문(spec.md)대로 요청을 받고 응답하며, 표 VARIANTS 로 가장 느리게·빠르게·일부러 틀리게 만들 수 있음
"""A simple model of the FourDrop node, on the same drive(pin, level or None), line(pin), level(pin) and other(pin) as the
partner. Node(side, pc) works from the moment it is made. Every further argument replaces an attribute of __init__: a time
or a rule. VARIANTS has such sets by name, for nodes at the ends of the time ranges and for nodes that are wrong on purpose."""
import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time


def now():
    return get_sim_time("ps") / 1e6         # us


def after(us):
    return Timer(max(1, round(us * 1000)), "ns")


def order(n):
    """The payload byte numbers in the order on the wires."""
    return sorted(range(n), key=lambda i: i % 4)


def odd(byte):
    return byte.bit_count() & 1


def fold(data):
    x = 0
    for b in data:
        x ^= b
    return x


def judge(pulses, skip=()):
    """The code of a bad frame, or None. `skip` leaves out single conditions, for a node that is wrong."""
    groups = [pulses[i:i + 5] for i in range(0, len(pulses), 5)]
    data = [value(g) for g in groups]
    shape = {
        "pulses": len(pulses) % 5 != 0,
        "short": len(pulses) < 10,
        "long": len(pulses) > 330,
        "parity wire": any(len(g) == 5 and g[4] > 1 for g in groups),
        "upper bits": data[0] & 0xF8 != 0,
        "kind": data[0] & 6 in (2, 6),
        "acknowledge": data[0] & 6 == 4 and len(pulses) > 10}
    if any(bad for name, bad in shape.items() if name not in skip):
        return 3
    if "parity" not in skip and any(g[4] & 1 != odd(value(g)) for g in groups if len(g) == 5):
        return 1
    if "check" not in skip and fold(data):
        return 2


def value(group):
    return sum(k * 4 ** i for i, k in enumerate(group[:4]))


def pauses(n, us):
    """A time for every pulse: 1 us, but `us` before each n-th."""
    count = [0]

    def time():
        count[0] += 1
        return 1.0 if count[0] % n else us
    return time


class Node:
    def __init__(self, side, pc, pins=(0, 1, 2, 3, 4), **other):
        self.side, self.pc, self.D, self.A, self.pins = side, pc, pins[:4], pins[4], pins
        # times in us; a function gives a new one each time
        self.ack = self.free = 1.0          # as receiver: Dk low to A low, Dk released to A released
        self.hold = self.gap = 1.0          # as sender: A low to Dk released, A released to the next Dk low
        self.end = 100                      # this pause ends a frame
        self.wait = 50                      # for a step of the other side, then it is a fault
        self.high = 100                     # all wires high for so long after power-up and after a fault
        self.begin, self.begin_last = 200, 590      # from t0 of a request to the reply: planned, latest
        self.again, self.again_last = 3000, 3290    # from t0 of the last frame to the next send
        self.tell = 0                       # a report is complete so long after its cause; 0: as soon as possible
        # rules
        self.order, self.unorder, self.odd, self.fold, self.judge = order, order, odd, fold, judge
        self.head = lambda s: 2 | s
        self.wrong = ()                     # other things done wrong on purpose, by name
        for name, new in other.items():
            assert hasattr(self, name), name
            setattr(self, name, new)
        # state
        self.s = None                       # sequence bit of the open exchange
        self.sends, self.payload, self.loaded = 0, [], None
        self.t0 = self.due = self.last = None       # t0 of the last frame; when to send next, planned and latest
        self.reports = []                   # (bytes, when to hand them over)
        for task in (self._wires(), self._commands(), self._reports()):
            cocotb.start_soon(task)

    # ---- the wires

    def _low(self, pin):
        return self.side.line(pin).value == 0

    def _any_d(self):
        return any(self._low(pin) for pin in self.D)

    def _any(self):
        return self._any_d() or self._low(self.A)

    def _let(self, pin):
        self.side.drive(pin, 1 if "drives high" in self.wrong else None)

    def _time(self, name):
        time = getattr(self, name)
        return time() if callable(time) else time

    async def _until(self, done, limit=None):
        """True as soon as done() holds, False at the time `limit`."""
        while not done():
            if limit is not None and now() >= limit - 0.0005:
                return False
            changes = [self.side.line(pin).value_change for pin in self.pins]
            await First(*changes, *([] if limit is None else [after(limit - now())]))
        return True

    async def _at(self, time):
        if time > now():
            await after(time - now())

    async def _all_high(self):
        """Ignores the wires until all five have been high for long enough; returns since when."""
        while True:
            await self._until(lambda: not self._any())
            t = now()
            if not await self._until(self._any, t + self.high):
                return t

    async def _wires(self):
        await self._all_high()
        while True:
            if not await self._until(self._any, self.due):
                await self._planned()
            elif self._any_d():
                await self._listen()
            elif not await self._until(lambda: self._any_d() or not self._any(), self.last):
                await self._fault()                             # A is low, the reply cannot begin in time
            elif self.due and not self._any():
                self.due = max(self.due, now() + 150)
                if self.due > self.last:
                    await self._fault()

    def _plan(self, reply=False):
        """The next send: as the reply to a request, or by the timer."""
        if self.s is None:
            self.due = self.last = None
        elif reply:
            self.due, self.last = self.t0 + self._time("begin"), self.t0 + self.begin_last
        else:
            self.due, self.last = self.t0 + self._time("again"), self.t0 + self.again_last

    async def _fault(self):
        for pin in self.pins:
            self._let(pin)
        self._report([0x84, 4], now())
        self.t0 = await self._all_high()
        self._plan()

    async def _listen(self):
        pulses = []
        while True:
            t1 = now()
            ack = self._time("ack")
            await self._at(t1 + ack - 0.1)
            low = [k for k in range(4) if self._low(self.D[k])]
            if len(low) > 1 and "takes doubled wires" not in self.wrong:
                return await self._fault()
            await self._at(t1 + ack)
            self.side.drive(self.A, 0)
            t2 = now()
            if not await self._until(lambda: not any(self._low(self.D[k]) for k in low), t2 + self.wait):
                return await self._fault()
            await self._at(now() + self._time("free"))
            self._let(self.A)
            t4 = now()
            pulses += low[:1]
            if not await self._until(self._any_d, t4 + self._time("end")):
                break
        self.t0 = t4
        code = self.judge(pulses)
        if code:
            self._report([0x84, code], t4)
            return self._plan()
        data = [value(pulses[i:i + 5]) for i in range(0, len(pulses), 5)]
        s, wires = data[0] & 1, data[1:-1]
        if data[0] & 4:
            if s == self.s:
                self._close()
            return self._plan()
        payload = [0] * len(wires)
        for i, b in zip(self.unorder(len(wires)), wires):
            payload[i] = b
        if s == self.s:
            if "reports a repeat" in self.wrong:
                self._report([0x81, len(payload), *payload], t4)
            return self._plan(self.sends < 4)
        if self.s is not None and "no 82 for a new request" not in self.wrong:
            self._close()
        self._report([0x81, len(payload), *payload], t4)
        self.s, self.sends = s, 0
        if self.loaded is not None or "keeps the payload" not in self.wrong:
            self.payload = self.loaded or []
        self.loaded = None
        self._plan(True)

    def _close(self):
        self._report([0x82, 1 if "always counts 1" in self.wrong else self.sends], self.t0)
        self.s = None

    async def _planned(self):
        if self.sends == 4:
            self._report([0x83], self.due)
            self.s = None
            self._plan()
        elif self.reports and now() < self.last:
            self.due = min(now() + 5, self.last)                # the reports go first
        else:
            await self._send()

    async def _send(self):
        self.sends += 1
        body = [self.head(self.s), *(self.payload[i] for i in self.order(len(self.payload)))]
        t1 = t4 = now() - 100
        for byte in [*body, self.fold(body)]:
            for k in [byte & 3, byte >> 2 & 3, byte >> 4 & 3, byte >> 6, self.odd(byte)]:
                await self._at(max(t4 + self._time("gap"), t1 + 2))
                t1 = now()
                self.side.drive(self.D[k], 0)
                if not await self._until(lambda: self._low(self.A), t1 + self.wait):
                    return await self._fault()
                await self._at(now() + self._time("hold"))
                self._let(self.D[k])
                if not await self._until(lambda: not self._low(self.A), now() + self.wait):
                    return await self._fault()
                t4 = now()
        self.t0 = t4
        self._plan()

    # ---- the computer

    def _report(self, data, cause):
        """Queues a report. The link takes four bytes at once and four more every 29 us."""
        when = cause + max(0, self._time("tell") - (0 if len(data) <= 4 else 50 + 29.2 * ((len(data) - 1) // 4 - 1)))
        if self.reports and self.reports[-1][1] > when:
            self.reports[-1] = (self.reports[-1][0], when)
        self.reports.append((data, when))

    async def _reports(self):
        while True:
            if self.reports:
                await self._at(self.reports[0][1])
                await self.pc.give(self.reports[0][0])
                self.reports.pop(0)
            else:
                await after(0.5)

    async def _commands(self):
        while True:
            byte = await self.pc.take()
            while self.s is not None or self.loaded is not None:
                await after(0.5)
            if byte != 1:
                self._bad_command()
                continue
            n = await self.pc.take()
            if not 1 <= n <= 0x40:
                self._bad_command()
            data = [await self.pc.take() for _ in range(n)]
            if 1 <= n <= 0x40:
                self.loaded = data

    def _bad_command(self):
        if "no 85" not in self.wrong:
            self._report([0x85], now())


VARIANTS = {
    "text": {},
    # nodes that keep to the text, at the ends of its ranges
    "slowest": dict(ack=9.95, free=9.95, hold=9.95, gap=19.95, end=109, wait=54.5, high=105, begin=595, begin_last=595,
                    again=3290, tell=495),
    "fastest": dict(ack=0.5, free=0.5, hold=0.5, gap=0.5, end=91, wait=45.5, begin=150.5, again=2805),
    # nodes that do one thing wrong
    "R1 drives high": dict(wrong=("drives high",)),
    "R2 A low late": dict(ack=10.2),
    "R2 A released early": dict(free=0.3),
    "R3 late": dict(hold=10.2),
    "R4 late after each byte": dict(gap=pauses(5, 25)),
    "section 3 too long": dict(order=lambda n: [0] * 70),
    "R6 even parity": dict(odd=lambda b: 1 - odd(b)),
    "R7 without the header": dict(fold=lambda d: fold(d[1:])),
    "R8 rows": dict(order=lambda n: list(range(n))),
    "R9 rows": dict(unorder=lambda n: list(range(n))),
    "R10 early": dict(begin=140),
    "R10 late": dict(begin=620, begin_last=620),
    "R10 other s": dict(head=lambda s: 3 - s),
    "R11 no parity": dict(judge=lambda p: judge(p, ("parity",))),
    "R12 no check": dict(judge=lambda p: judge(p, ("check",))),
    "R13 short": dict(judge=lambda p: judge(p, ("short",))),
    "R13 upper bits": dict(judge=lambda p: judge(p, ("upper bits",))),
    "R14 gives up early": dict(wait=43),
    "R14 gives up late": dict(wait=57),
    "R14 doubled wires": dict(wrong=("takes doubled wires",)),
    "R14 listens early": dict(high=90),
    "R15 reports a repeat": dict(wrong=("reports a repeat",)),
    "R18 always 1": dict(wrong=("always counts 1",)),
    "R19 no 82": dict(wrong=("no 82 for a new request",)),
    "R20 keeps the payload": dict(wrong=("keeps the payload",)),
    "R22 no 85": dict(wrong=("no 85",)),
}
