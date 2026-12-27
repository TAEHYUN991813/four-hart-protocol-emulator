# inv_fs 상대 장치 모형: 핀 배치, 3절의 시간 상수, 프레임을 만들고 판정하는 순수 함수, 교환 하나와 노드 쪽 선 감시, 6~9절의 상태
"""Model of the partner of inv_fs (spec.md): Partner is its side of the wires, Link its side of sections 6 to 9."""
from collections import namedtuple
from types import SimpleNamespace

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

# The pins in the order in which section 2 names the wires
SEL, CLK, PD, ND = 0, 1, 2, 3           # P0, P1, P2, P3

# Times in ns, (least, most) where the text gives a range
ND_ON = (40, 125)                       # 3.1  fall of SEL -> the node drives ND, high until the first bit
FIRST_RISE = (4000, 10000)              # 3.2  fall of SEL -> first rise of CLK
PERIOD = 340                            # 3.2  period of CLK
PERIOD_TOLERANCE = 0.002                # 3.2  0.2 percent of the period
HALF = 170                              # 3.2  CLK high, CLK low
EDGE_TOLERANCE = 5                      # 3.2  every edge of CLK, around its time
PD_CHANGE = 5                           # 3.3  PD changes at most this far from the rise of CLK
ND_CHANGE = (40, 125)                   # 3.3  rise of CLK -> change of ND
PD_STEADY = (155, 155)                  # 3.4  before and after the fall of CLK that takes the bit
ND_STEADY = (30, 195)                   # 3.4  the same for ND
SEL_HOLD = (400, 2000)                  # 3.5  last fall of CLK -> rise of SEL, PD and ND keep the last bit
PD_HIGH = 5                             # 3.5  PD goes high at most this far from the rise of SEL
ND_OFF = (40, 125)                      # 3.5  rise of SEL -> the node releases ND
STUCK = (100_000, 110_000)              # 9    fall of SEL -> the node releases ND if SEL has not risen


def header_check(flags):
    """Section 5: 8 bit cyclic redundancy check, polynomial 0x23, start value 0, least significant bit first."""
    c = flags
    for _ in range(8):
        c = (c >> 1) ^ (0xC4 if c & 1 else 0)
    return c


def payload_check(payload):
    """Section 5: the sum of all payload bytes modulo 255."""
    return sum(payload) % 255


def frame(payload, a, s):
    """Section 4: the bytes of a frame. payload is None or 1 to 16 bytes; without a payload S is 0, whatever s is."""
    flags = 0xB0 + 2 * a + (4 + s if payload else 0)
    return [flags, header_check(flags)] + ([*payload, payload_check(payload)] if payload else [])


Judged = namedtuple("Judged", "kind p a s payload")     # kind: "header wrong", "payload wrong" or "good"


def judge(bits, data):
    """Section 9, points 1 to 4: bits is the number of bits that came, data the whole bytes among them."""
    if bits < 16 or data[0] >> 3 != 0b10110 or data[1] != header_check(data[0]):
        return Judged("header wrong", None, None, None, None)
    p, a, s = (data[0] >> 2) & 1, (data[0] >> 1) & 1, data[0] & 1
    if not p:
        return Judged("good", 0, a, s, None)
    rest = list(data[2:])
    while rest and rest[-1] == 0xFF:
        rest.pop()
    if bits > 152 or bits % 8 or len(rest) < 2 or rest[-1] != payload_check(rest[:-1]):
        return Judged("payload wrong", 1, a, s, None)
    return Judged("good", 1, a, s, rest[:-1])


Exchange = namedtuple("Exchange", "bits start end")     # the bits of ND, the fall and the rise of SEL in us


def now():                              # in ps, as all times inside the class
    return round(get_sim_time("ps"))


async def until(t):
    """Waits for the time t in ps."""
    if t > now():
        await Timer(t - now(), "ps")


def to_bits(data):
    """The bits of the bytes in the order of the wire."""
    return [(byte >> k) & 1 for byte in data for k in range(8)]


def whole_bytes(bits):
    """The whole bytes among the bits, least significant bit first."""
    return [sum(bits[i + k] << k for k in range(8)) for i in range(0, len(bits) - 7, 8)]


class Partner:
    """The partner's side of the wires (section 3), and a watcher of the node's side for the whole test."""

    def __init__(self, side, strict=True):
        self.side, self.strict, self.faults = side, strict, []      # strict: the first fault ends the test
        # Is SEL low, and since when; was it low for 100 us before that; the last rise of CLK in this exchange
        self.low, self.edge, self.stuck, self.clk_rose = False, -10**12, False, None
        for pin, level in ((SEL, 1), (CLK, 0), (PD, 1)):
            side.drive(pin, level)
        for trigger, look in ((side.line(SEL).value_change, self._sel), (side.line(CLK).value_change, self._clk),
                              (side.line(ND).value_change, self._nd), (Timer(487, "ns"), self._drivers)):
            cocotb.start_soon(self._watch(trigger, look))

    async def exchange(self, data, first=5000, hold=1000, period=PERIOD, skew=(0, 0, 0), rng=None, bits=None,
                       pd_low=False, low=None):
        """One exchange with the bytes data on PD. Times in ns. first: fall of SEL to first rise of CLK; hold: last fall
        of CLK to rise of SEL; skew: how far the rises of CLK, its falls, and the changes of PD from the rise are off
        their times, with rng a random part of it for every edge. For wrong exchanges: bits: their number, whatever the
        length rule says; pd_low: PD is stuck low; low: SEL stays low for this time."""
        def off(k):
            return round(1000 * (rng.uniform(-abs(skew[k]), abs(skew[k])) if rng else skew[k]))
        start, got, send = now(), [], to_bits(data)
        count, last = len(send) if bits is None else bits, start + round(first * 1000)
        self.side.drive(SEL, 0)
        self.side.drive(PD, 0 if pd_low else 1)
        while len(got) < count:
            time = start + round(1000 * (first + len(got) * period))
            rise = time + (off(0) if got else 0)        # the first rise is the zero of all others
            level = 0 if pd_low else send.pop(0) if send else 1
            await self._drive_at((rise, CLK, 1), (rise + off(2), PD, level))
            last = time + round(500 * period) + off(1)
            await until(last)
            got.append(self.side.level(ND))
            self.side.drive(CLK, 0)
            count = 152 if len(got) == 3 and got[2] and bits is None else count     # 19 bytes if the node's P is 1
        end = last + round(hold * 1000) if low is None else start + round(low * 1000)
        await self._drive_at((end, SEL, 1), (end + off(2), PD, 1))
        return Exchange(got, start / 1e6, end / 1e6)

    async def _drive_at(self, *steps):
        for t, pin, level in sorted(steps):
            await until(t)
            self.side.drive(pin, level)

    def _broken(self, statement, text):
        self.faults.append(f"{statement}: {text} (at {now() / 1e6:.3f} us)")
        assert not self.strict, self.faults[-1]

    async def _watch(self, trigger, look):
        while True:
            await trigger
            look()

    def _drivers(self):
        """Who drives the wires now: section 2, 3.1, 3.5 and R12."""
        for pin, name in ((SEL, "SEL"), (CLK, "CLK"), (PD, "PD")):
            if self.side.other(pin) is not None:
                self._broken("section 2", f"the node drives {name}")
        driven, t, rule = self.side.other(ND) is not None, (now() - self.edge) / 1000, None
        if self.low and (t < ND_ON[0] if driven else ND_ON[1] < t < STUCK[0]):
            rule = "3.1"
        elif self.low and driven and t > STUCK[1]:
            rule = "R12"
        elif not self.low and (t > ND_OFF[1] if driven else t < ND_OFF[0] and not self.stuck):
            rule = "3.5"
        if rule:
            does, edge = "drives" if driven else "does not drive", "fall" if self.low else "rise"
            self._broken(rule, f"the node {does} ND {t} ns after the {edge} of SEL")

    def _sel(self):
        low = str(self.side.line(SEL).value) == "0"
        self.stuck, self.clk_rose = not low and now() - self.edge >= STUCK[0] * 1000, None
        self.low, self.edge = low, now()
        cocotb.start_soon(self._limits(self.edge))

    async def _limits(self, edge):
        """Looks just before and just after every limit that counts from this edge of SEL."""
        for t in (0, ND_ON[0] * 1000 - 1, ND_ON[1] * 1000 + 1, STUCK[0] * 1000 - 1, STUCK[1] * 1000 + 1):
            await until(edge + t)
            if self.edge == edge:
                self._drivers()

    def _clk(self):
        self.clk_rose = now() if str(self.side.line(CLK).value) == "1" else self.clk_rose
        self._drivers()

    def _nd(self):
        self._drivers()
        t, bit = (now() - self.edge) / 1000, None if self.clk_rose is None else (now() - self.clk_rose) / 1000
        if self.low and STUCK[0] <= t <= STUCK[1] and self.side.other(ND) is None:
            return                                      # R12: the node lets go
        if bit is None and (self.low or t > ND_OFF[1]):
            self._broken("R1", f"ND changes {t} ns after SEL {'fell' if self.low else 'rose'}, before a rise of CLK")
        if bit is not None and not ND_CHANGE[0] <= bit <= ND_CHANGE[1]:
            self._broken("R2", f"ND changes {bit} ns after a rise of CLK, allowed are 40 to 125")


Entry = namedtuple("Entry", "n start end pd bits nd said")      # one exchange; nd is None after a missing end


class Link:
    """The partner's own side of sections 6 to 9. All times in us; they may be changed at any moment.

    send(payload) gives it a payload. plan(...) says how a coming exchange differs from the right one. log has an Entry
    for every exchange, events (time, what) for everything that the partner would tell its user, named like the
    reports of section 10: A1 delivered, D1 new payload, E1, E2, F1 failed, E4 node missing; and "again" for a payload
    that has come again."""

    def __init__(self, partner, start=None, begin=1500, gap=650, idle=2000):
        self.partner, self.start = partner, now() / 1e6 if start is None else start
        self.begin, self.gap, self.idle = begin, gap, idle      # section 6: 1000 to 2000, 600 to 700, 1990 to 2010
        self.a, self.got = 1, []                                # the own A, and the payloads taken
        self.node_a, self.queue, self.own = None, [], None      # A of the last good header, None: wait for a new one
        self.seen, self.missing = self.start, False             # section 8
        self.count, self.plans, self.log, self.events = 0, {}, [], []
        self.moved, self.on = 0, True                           # the next exchange starts so much later than it would
        self.task = cocotb.start_soon(self._run())

    def send(self, payload):
        self.queue.append(list(payload))

    def plan(self, skip=0, **how):
        """How the next exchange, or the one skip exchanges later, is done: the parameters of Partner.exchange; pd: a
        function that gets the right bytes for PD and gives back others; nd: a function that gets the bits of ND and
        gives back those that the partner hears; gap: it starts so long after the last end."""
        self.plans.setdefault(self.count + 1 + skip, {}).update(how)

    def _due(self):
        """Section 6: when the next exchange starts, as things stand now."""
        if not self.log:
            return self.start + self.begin
        last, plan = self.log[-1], self.plans.get(self.count + 1, {})
        if "gap" in plan or len(last.bits) > 16:
            return last.end + plan.get("gap", self.gap)
        due = last.start + self.idle
        if self.own or self.queue and self.node_a is not None:  # earlier with a payload to send
            due = min(due, max(now() / 1e6, self.own.end + 900.001 if self.own else 0))
        return max(due, last.end + 600)

    async def _run(self):
        while self.on:
            due = round((self._due() + self.moved) * 1e6)
            if now() < due:
                await Timer(min(due - now(), 5_000_000), "ps")
                self._timers()
            else:
                await self._exchange()

    async def stop(self):
        """No exchange starts any more; waits for the end of the one that is going on."""
        self.on = False
        await self.task

    async def _exchange(self):
        self.count, self.moved = self.count + 1, 0
        how, t = self.plans.pop(self.count, {}), now() / 1e6
        change, hear, _ = how.pop("pd", list), how.pop("nd", list), how.pop("gap", None)
        if self.own is None and self.queue and self.node_a is not None:         # section 7, points 1 and 2
            self.own = SimpleNamespace(payload=self.queue.pop(0), s=1 - self.node_a, sent=0, end=-1e9)
        sending = self.own is not None and t > self.own.end + 900               # section 7, point 4
        pd = change(frame(self.own.payload, self.a, self.own.s) if sending else frame(None, self.a, 0))
        bits, start, end = await self.partner.exchange(pd, **how)
        stuck = end - start >= STUCK[0] / 1000
        if sending:
            self.own.sent += 1
            self.own.end = start + STUCK[0] / 1000 if stuck else end
        self._timers()
        if how.get("pd_low"):
            pd = [0] * (len(bits) // 8 + 1)
        nd = None if stuck else judge(len(bits), whole_bytes(hear(bits)))
        self.log.append(Entry(self.count, start, end, pd, bits, nd, [] if stuck else self._conclude(nd, end)))

    def _say(self, t, *what):
        self.events += [(t, w) for w in what]
        return list(what)

    def _timers(self):
        """Section 7, point 5: the fourth sending is not acknowledged. Section 8: no good header for 5 ms."""
        if self.own and self.own.sent == 4 and now() / 1e6 >= self.own.end + 900:
            self._say(self.own.end + 900, "F1")
            self.own = self.node_a = None
        if not self.missing and now() / 1e6 >= self.seen + 5000:
            self._say(self.seen + 5000, "E4")
            self.missing = True

    def _conclude(self, nd, end):
        """Section 9: what the end of an exchange brings."""
        if nd.kind == "header wrong":
            return self._say(end, "E1")
        said, self.seen, self.missing, self.node_a = [], end, False, nd.a
        if self.own and nd.a == self.own.s:
            said, self.own = ["A1"], None
        if nd.kind == "payload wrong":
            said.append("E2")
        elif nd.p and nd.s == self.a:
            said.append("again")
        elif nd.p:
            self.a = nd.s
            self.got.append(nd.payload)
            said.append("D1")
        return self._say(end, *said)


class Referee:
    """Judges the node: its frames in the log of Link and its reports to the computer; the wires are the watcher's part.

    command() hands a command to the computer, go_on() the bytes that command() has kept back, hold() keeps the computer
    away for a while, finish() ends a test. After every exchange the referee goes through everything from the start on, up to
    the first fault. All times in us."""
    REPORT = 400        # section 10: the last byte of a report comes at most so long after its cause
    BENCH = 60          # BENCH.md: a byte needs up to so long from the program to pc.got
    INTO_CHIP = 10      # a byte that has left pc.out is in the chip at most so long after
    NO_CAUSE = {0xA1: "R16", 0xE1: "R10", 0xE2: "R11", 0xE3: "R12", 0xF1: "R18", 0xE4: "R20"}

    def __init__(self, link, pc, strict=True):
        self.link, self.pc, self.strict, self.fault = link, pc, strict, None
        self.commands, self.put, self.kept, self.holds = [], 0, [], []
        cocotb.start_soon(self._watch())

    def command(self, payload, keep=0):
        self.kept = [len(payload), *payload]
        self.commands.append(SimpleNamespace(payload=list(payload), last=self.put + len(self.kept), given=None, came=None))
        self.go_on(keep)

    def go_on(self, keep=0):
        n = len(self.kept) - keep
        self.pc.out += self.kept[:n]
        self.put, self.kept = self.put + n, self.kept[n:]
        if not self.kept:
            self.commands[-1].given = now() / 1e6

    async def hold(self, us):
        """The computer moves no byte for this time, and the next exchange starts so much later (section 10)."""
        async with self.pc.lock:
            self.link.moved += us
            self.holds.append((now() / 1e6, now() / 1e6 + us))
            await Timer(us, "us")

    async def finish(self):
        """The partner starts no more exchanges, every report gets the time that it may take; 100 us for too many."""
        await self.link.stop()
        rest = now() + 100_000_000
        self.check()
        while not self.fault and (now() < rest or any(w.must for w in self.want)):
            await Timer(20, "us")
            self.check()

    async def _watch(self):
        before, judged = now() / 1e6, 0
        while not self.fault:
            await Timer(2, "us")
            for c in self.commands:                     # when can the last byte of the command have come?
                if c.came is None and self.put - len(self.pc.out) >= c.last:
                    c.came = (before, now() / 1e6 + self.INTO_CHIP)
            before = now() / 1e6
            if len(self.link.log) > judged:
                judged = len(self.link.log)
                self.check()

    def check(self):
        """Judges everything from the start on. To be called between two exchanges."""
        self.node = SimpleNamespace(a=1, partner_a=None, own=None, done=None, last="", before="", missing=False,
                                    free=None)
        self.node.seen = self.link.start
        self.want, self.taken, self.waiting = [], 0, list(self.commands)
        try:
            for e in self.link.log:
                self._times(e.start)
                self._reports(e.start)
                self._taken(e.start)
                self._frame(e)
                self._end(e)
            self._times(now() / 1e6)
            self._reports(now() / 1e6)
            self._taken(now() / 1e6)
        except AssertionError as fault:
            self.fault = self.fault or str(fault)
            if self.strict:
                raise

    def _held(self, since):
        """The pauses of the computer that ended after this moment: every latest time that counts from it moves by them. The
        node's earliest times, those of section 3 and the partner's own 900 us stay (section 10)."""
        return sum(b - a for a, b in self.holds if b > since)

    def _want(self, cause, statement, *report):
        statement = "R22" if self._held(cause) else statement
        limit = cause + self.REPORT + self.BENCH + self._held(cause)
        self.want.append(SimpleNamespace(cause=cause, limit=limit, statement=statement, report=list(report), must=True))

    def _times(self, t):
        """What happens by itself until the time t: sections 7, point 5, and 8."""
        n = self.node
        if n.own and n.own.sent == 4 and t >= n.own.end + 900:
            self._want(n.own.end + 900, "R18", 0xF1)
            n.own, n.partner_a, n.done = None, None, (n.own.payload, "R18")
        if not n.missing and t >= n.seen + 5000:
            self._want(n.seen + 5000, "R20", 0xE4)
            n.missing = True

    def _taken(self, t):
        """Section 10, R13: when a whole command waits and section 7 allows a new payload, the last byte has to leave the
        computer within 600 us, plus 25 us for each byte of the command."""
        n, c = self.node, self.waiting[0] if self.waiting else None
        if c and c.given and n.free:
            since = max(c.given, n.free)
            limit = since + 600 + 25 * (1 + len(c.payload)) + self._held(since)
            assert (c.came[0] if c.came else t) <= limit, (
                f"R13: the command {bytes([len(c.payload), *c.payload]).hex(' ')} was not taken by {limit:.3f} us")

    AFTER = {"header wrong": "R10", "payload wrong": "R11", "stuck": "R12"}     # what the last frame must not change

    def _frame(self, e):
        """The frame of the node in the exchange e: R3, R4, R5, R9, R13 to R19, R22."""
        n, t, own, payload, s = self.node, e.start, self.node.own, [], 0
        c, may, must = self.waiting[0] if self.waiting else None, False, False
        if own:
            payload, s, rule = own.payload, own.s, "R15"
            if own.sent < 4 and t >= own.end + 900:
                may, must, rule = True, t >= own.end + 1000 + self._held(own.end), "R17"
        elif n.partner_a is None:
            rule = "R19"
        else:
            rule = "R13"
            if c and c.came and t >= c.came[0]:
                payload, s = c.payload, 1 - n.partner_a
                may, must = True, t >= c.came[1] + 600 + self._held(c.came[1])
        assert len(e.bits) > 2 or may == must, "fault of the test: nobody can tell whether this exchange was a sending"
        p = e.bits[2] if len(e.bits) > 2 else must
        where = f"exchange {e.n} at {t:.3f} us, ND {bytes(whole_bytes(e.bits)).hex(' ')}"
        if p and not may and n.done and to_bits(n.done[0]) == e.bits[16:16 + 8 * len(n.done[0])]:
            rule = n.done[1]                            # delivered or failed, and sent again all the same
        assert may or not p, f"{rule}: a payload that is not allowed in {where}"
        assert p or not must, f"{rule}: the payload {bytes(payload).hex(' ')} is missing in {where}"
        right = to_bits(frame(payload if p else None, n.a, s))
        pairs = zip(e.bits, right + [1] * len(e.bits))
        k = next((k for k, (bit, want) in enumerate(pairs) if bit != want), None)
        if k is not None:
            if k < 16:
                rule = self.AFTER.get(n.last, "R5") if k == 1 else "R3" if k > 0 else "R4" if not p else "R17" if own else "R14"
            elif not p or k >= len(right):
                rule = "R4" if not p else "section 4"
            elif k < len(right) - 8:
                rule = "R17" if own else "R22"
            else:
                rule = "R9" if sum(payload) in (255, 510) else "section 5"
            raise AssertionError(f"{rule}: bit {k % 8} of byte {k // 8 + 1} is wrong in {where}, right are "
                                 f"{bytes(whole_bytes(right)).hex(' ')} and ones")
        if p:
            if not own:
                own = n.own = SimpleNamespace(payload=self.waiting.pop(0).payload, s=s, sent=0, end=None)
                n.free = None
            own.sent, own.end = own.sent + 1, min(e.end, t + STUCK[0] / 1000)

    def _end(self, e):
        """What the end of the exchange e brings to the node: section 9."""
        n, came = self.node, (to_bits(e.pd) + [1] * len(e.bits))[:len(e.bits)]
        n.before = n.last
        if e.end - e.start >= STUCK[0] / 1000:
            n.last = "stuck"
            self._want(e.start + STUCK[0] / 1000, "R12", 0xE3)
            return self._times(e.end)
        self._times(e.end)
        f = judge(len(came), whole_bytes(came))
        n.last = f.kind
        if f.kind == "header wrong":
            return self._want(e.end, "R10", 0xE1)
        for w in self.want:                             # section 8: a good header within 5.4 ms may prevent the report
            w.must = w.must and not (w.report == [0xE4] and e.end <= w.limit - self.BENCH)
        n.seen, n.missing, n.partner_a = e.end, False, f.a
        if n.own and n.own.s == f.a:
            self._want(e.end, "R16", 0xA1)
            n.own, n.done = None, (n.own.payload, "R16")
        if not n.own:
            n.free = n.free or e.end                    # since when section 7 allows a new payload
        if f.kind == "payload wrong":
            self._want(e.end, "R11", 0xE2)
        elif f.p and f.s != n.a:
            n.a = f.s
            rule = "R9" if sum(f.payload) in (255, 510) else "R8" if f.payload[-1] == 0xFF else "R6"
            self._want(e.end, rule, 0xD1, len(f.payload), *f.payload)

    def _reports(self, t):
        """Compares the bytes that the computer got until the time t with the reports that had to come."""
        self.want.sort(key=lambda w: w.cause)
        while True:
            got = [byte for byte, at in zip(self.pc.got[self.taken:], self.pc.got.at[self.taken:]) if at <= t]
            w = self.want[0] if self.want else None
            if got and not (w and got[:len(w.report)] == w.report[:len(got)]):
                if w and not w.must:
                    self.want.pop(0)
                    continue
                raise AssertionError(f"{self._why(got, w)}: the computer got {bytes(got).hex(' ')} by {t:.3f} us, "
                                     f"right is {bytes(w.report).hex(' ') if w else 'nothing'}")
            if not w or t <= w.limit and len(got) < len(w.report):
                return
            text = f"{w.statement}: {bytes(w.report).hex(' ')}"
            at = self.pc.got.at[self.taken:self.taken + len(w.report)]
            assert len(got) >= len(w.report) or not w.must, f"{text} did not come by {w.limit:.3f} us, only {got}"
            if got:
                assert w.cause <= at[0], f"{text} came at {at[0]:.3f} us, before its cause at {w.cause:.3f}"
                assert at[-1] <= w.limit, f"{text} was there at {at[-1]:.3f} us, the limit is {w.limit:.3f}"
                self.taken += len(at)
            self.want.pop(0)

    def _why(self, got, w):
        """The statement that the bytes got break, while the report w (or None) had to come."""
        code = got[0]
        if w and code == w.report[0]:
            return w.statement
        for x in self.want:
            if x.report[0] == code:                     # it came in the place of w: only too early, or is w missing?
                behind = got[len(x.report):len(x.report) + len(w.report)]
                return "R21" if x.cause == w.cause and behind == w.report else w.statement
        if code == 0xD1 or code == 0xA1 and self.node.last in ("header wrong", "stuck"):
            return self.AFTER.get(self.node.last, "R7")
        if code in (0xE1, 0xE2) and (self.node.before, self.node.last) == ("stuck", "good"):
            return "R12"                                # the exchange after a missing end is a normal one
        return self.NO_CAUSE.get(code, "section 10")


# ---- Section 12 as the text has it, the times in us after the start
# the exchange: fall of SEL, first rise of CLK, rise of SEL, bits, PD and ND (then ones), what the computer gets after it
EXAMPLES = ((1500.000, 1505.000, 1511.270, 16, "B2 F6", "B2 F6", ""),
            (2200.000, 2205.000, 2216.710, 32, "B6 C1 3C 3C", "B2 F6 FF FF", "D1 01 3C"),
            (2866.710, 2871.710, 2877.980, 16, "B2 F6", "B0 29", ""),
            (4866.710, 4871.710, 4924.220, 152, "B2 F6", "B4 1E 10 F7 08", ""),
            (5574.220, 5579.220, 5585.490, 16, "B0 29", "B0 29", "A1"),
            (7000.000, 7005.000, 7057.510, 152, "B5 B5 01 FF 01", "B5 B5 5A A5 FF 00", "D1 02 01 FF"),
            (7707.510, 7712.510, 7718.780, 16, "B2 F6", "B2 F6", "A1"))
# the rows of bits that stand beside these bytes, the first bit on the wire on the left
ROWS = {"B2": "01001101", "F6": "01101111", "B6": "01101101", "C1": "10000011", "3C": "00111100", "B0": "00001101",
        "29": "10010100", "B4": "00101101", "1E": "01111000", "10": "00001000", "F7": "11101111", "08": "00010000",
        "B5": "10101101", "01": "10000000", "5A": "01011010", "A5": "10100101", "00": "00000000", "FF": "11111111"}


async def record(side, seen):
    """Puts a list [fall of SEL, first rise of CLK, rise of SEL, bits of PD, bits of ND] for every exchange into seen.
    It takes everything from the wires, the bits at the falls of CLK."""
    async def clock():
        while True:
            await side.line(CLK).value_change
            if side.level(SEL):                         # the partner takes the wire to its rest
                continue
            if side.level(CLK):
                seen[-1][1] = seen[-1][1] or get_sim_time("us")
            else:
                seen[-1][3] += str(side.level(PD))
                seen[-1][4] += str(side.level(ND))

    cocotb.start_soon(clock())
    while True:
        await side.line(SEL).value_change
        if side.level(SEL):
            seen[-1][2] = get_sim_time("us")
        else:
            seen.append([get_sim_time("us"), None, None, "", ""])


async def examples(side, pc, link, referee):
    """Plays both examples one after the other and compares everything on the wires with the text, bit by bit. Needs a link
    that begins 1500 us after the start and has not begun yet."""
    seen, start = [], link.start
    cocotb.start_soon(record(side, seen))
    link.plans = {2: {"gap": 2200.000 - 1511.270}, 6: {"gap": 7000.000 - 5585.490}}     # the text picks these two starts
    for t, command, payload in ((2000, None, [0x3C]), (2930, [0x10, 0xF7], None), (5905, [0x5A, 0xA5, 0xFF], None),
                                (6500, None, [0x01, 0xFF])):    # the last bytes come at about 3000 and 6000
        await until(round((start + t) * 1e6))
        if command:
            referee.command(command)
        else:
            link.send(payload)
    await until(round((start + EXAMPLES[-1][2] + 1) * 1e6))
    assert len(seen) == len(EXAMPLES), seen
    for n, (row, was) in enumerate(zip(EXAMPLES, seen), 1):
        assert [round(t - start, 3) for t in was[:3]] == list(row[:3]), (n, row, was)
        for name, text, bits in (("PD", row[4], was[3]), ("ND", row[5], was[4])):
            want = "".join(ROWS[byte] for byte in text.split()).ljust(row[3], "1")
            assert bits == want, f"exchange {n}, {name}: {bits}, the text has {want}"
    await referee.finish()
    assert pc.got == [byte for row in EXAMPLES for byte in bytes.fromhex(row[6])], bytes(pc.got).hex(" ")


if __name__ == "__main__":
    h = lambda text: list(bytes.fromhex(text))  # noqa: E731
    c = 0xB2                                            # section 5: the eight steps for 0xB2
    for want in h("59 E8 74 3A 1D CA 65 F6"):
        c = (c >> 1) ^ (0xC4 if c & 1 else 0)
        assert c == want
    for head, *args in (("B0 29", None, 0, 0), ("B2 F6", None, 1, 0), ("B4 1E", [1], 0, 0), ("B5 B5", [1], 0, 1),
                        ("B6 C1", [1], 1, 0), ("B7 6A", [1], 1, 1)):    # section 5: all headers in use
        assert frame(*args)[:2] == h(head) and header_check(h(head)[0]) == h(head)[1], head
    assert header_check(0) == 0 and sum(h("10 F7")) == 263 and payload_check(h("10 F7")) == 0x08
    assert payload_check(h("FF")) == payload_check(h("01 FE")) == payload_check(h("5A A5 FF")) == 0x00
    one, two = [0x3C], h("10 F7")
    for n, bits, *sides in ((1, 16, ("B2 F6", None, 1, 0), ("B2 F6", None, 1, 0)),     # examples 1 and 2: PD, ND
                            (2, 32, ("B6 C1 3C 3C", one, 1, 0), ("B2 F6", None, 1, 0)),
                            (3, 16, ("B2 F6", None, 1, 0), ("B0 29", None, 0, 0)),
                            (4, 152, ("B2 F6", None, 1, 0), ("B4 1E 10 F7 08", two, 0, 0)),
                            (5, 16, ("B0 29", None, 0, 0), ("B0 29", None, 0, 0)),
                            (6, 152, ("B5 B5 01 FF 01", h("01 FF"), 0, 1), ("B5 B5 5A A5 FF 00", h("5A A5 FF"), 0, 1)),
                            (7, 16, ("B2 F6", None, 1, 0), ("B2 F6", None, 1, 0))):
        for text, payload, a, s in sides:
            assert frame(payload, a, s) == h(text), (n, text)
            line = h(text) + [0xFF] * (bits // 8 - len(h(text)))
            assert judge(bits, line) == ("good", int(payload is not None), a, s, payload), (n, text)
    good = h("B6 C1 3C 3C")                             # section 9: every way to be wrong, one at a time
    for bits, data in ((15, h("B2")), (16, h("00 00")), (16, h("B2 F7")), (16, [0xBA, header_check(0xBA)])):
        assert judge(bits, data).kind == "header wrong", data
    for bits, data in ((160, good + [0xFF] * 16), (33, good), (16, good[:2]), (24, good[:3]), (32, h("B6 C1 3C 3D"))):
        assert judge(bits, data)[:4] == ("payload wrong", 1, 1, 0), (bits, data)
    assert judge(21, h("B2 F6")) == judge(160, h("B2 F6") + 18 * [0]) == ("good", 0, 1, 0, None)
    print("partner_inv_fs: all asserts hold")
