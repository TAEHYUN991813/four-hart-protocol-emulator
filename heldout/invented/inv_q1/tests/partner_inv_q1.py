# FourDrop 상대(partner) 모형: 요청과 확인 프레임을 보내고, 노드가 선과 컴퓨터에 하는 모든 일을 본문의 문장(R1~R22)과 시간으로 판정
"""The partner of a FourDrop node (spec.md), written against drive(pin, level or None), line(pin), level(pin), other(pin).

It plays the steps of the partner and checks every step of the node, with its time limits, and the reports at the computer.
A message begins with the statement that was broken (R1 to R22), or with the section if no statement has the rule. All
times are in us. A limit that ends a wait counts from the last change on the wires or from the last byte.

    p = Partner(side, pc)               side: the bench of the chip or a Side of tb_wires.v; pc: the computer
    t0 = await p.request(s, payload)    a good request; p.t0 is always the t0 of the last frame on the wires
    await p.reply(s, payload)           the reply of the node, all its times and its contents; it began at p.first
    await p.asked(payload, t0, p.first) the report 81 of that request
    await p.acknowledge(s)
    await p.report([0x82, 1], p.t0, 90, 500, "R18")"""
import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time

EPS = 0.03      # one clock of the chip and a little: every change of its pins lies on a grid of 0.02
LINK = 60       # a byte needs up to so long from the program of the node to pc.got (BENCH.md)
SHORT = 16      # a longer report may be later, by 8 us for each of its bytes (section 7)
PAUSE = 150.5   # all five wires are high for at least 150 before a side begins a frame


def now():
    return get_sim_time("ps") / 1e6


def after(us):
    return Timer(max(1, round(us * 1000)), "ns")


# ---- the contents of the frames

def parity(byte):
    return bin(byte).count("1") % 2


def pulses_of(data):
    """The numbers k of the wires Dk, five for each byte."""
    return [k for b in data for k in (b & 3, b >> 2 & 3, b >> 4 & 3, b >> 6 & 3, parity(b))]


def by_columns(payload):
    """The order on the wires: a table of four columns, written row by row and sent column by column."""
    rows = [list(payload[i:i + 4]) for i in range(0, len(payload), 4)]
    return [row[c] for c in range(4) for row in rows if c < len(row)]


def xor(data):
    x = 0
    for b in data:
        x ^= b
    return x


def frame(header, payload=()):
    """The bytes on the wires: header, payload in its order, check byte."""
    data = [header, *by_columns(payload)]
    return data + [xor(data)]


def verdict(pulses):
    """What the node has to say about a frame of the partner (section 6): the code 3, 1 or 2, or None for a good one."""
    data = [pulses[i:i + 5] for i in range(0, len(pulses), 5)]
    values = [sum(k << 2 * j for j, k in enumerate(p[:4])) for p in data]
    if len(pulses) % 5 or not 2 <= len(data) <= 66 or any(p[4] > 1 for p in data) or values[0] not in (0, 1, 4, 5):
        return 3
    if values[0] in (4, 5) and len(data) > 2:
        return 3
    if any(p[4] != parity(v) for p, v in zip(data, values)):
        return 1
    return 2 if xor(values) else None


def show(data):
    return " ".join(f"{b:02X}" for b in data) or "nothing"


class Partner:
    def __init__(self, side, pc, pins=(0, 1, 2, 3, 4)):         # the pins of D0, D1, D2, D3 and A
        self.side, self.pc, self.pins, self.D, self.A = side, pc, tuple(pins), tuple(pins[:4]), pins[4]
        self.name = dict(zip(pins, ("D0", "D1", "D2", "D3", "A")))
        self.hold = self.gap = 0.5          # as sender: from A low to Dk released, from A released to the next Dk low
        self.answer = self.free = 0.5       # as receiver: from Dk low to A low, from Dk released to A released
        self.t0 = now()                     # since when all five wires are high
        self.first = None                   # when the last frame of the node began
        self.seen = None                    # between which times the node sees the fault that was made last
        self.checked = 0                    # so many bytes of pc.got are checked
        self.broken = None                  # the first thing that the watch has found
        self.changed = now()                # the last change on the wires
        self._may((), "R1: at rest the node releases all five wires")
        cocotb.start_soon(self._watch())

    # ---- looking at the node all the time

    def _may(self, pins, why):
        """From now on the node may pull only these pins low; `why` is the rule that it breaks otherwise."""
        self.allowed, self.why = tuple(pins), why

    async def _watch(self):
        while True:
            held = []
            for pin in self.pins:
                level = self.side.other(pin)
                if level == 1:
                    self._note(f"R1: the node drives {self.name[pin]} high")
                elif level == 0:
                    held.append(self.name[pin])
                    if pin not in self.allowed:
                        self._note(f"{self.why}, but it pulls {self.name[pin]} low")
            if len(held) > 1:
                self._note(f"section 2: the node pulls {' and '.join(held)} low together")
            sample = Timer(1, "us")
            if await First(*[self.side.line(pin).value_change for pin in self.pins], sample) is not sample:
                self.changed = now()

    def _note(self, text):
        if self.broken is None:
            self.broken = f"{text} (seen at {now():.2f} us)"

    def _fail(self, text):
        rest = show(self.pc.got[self.checked:])
        raise AssertionError(f"{text} [at {now():.2f} us; bytes at the computer that are not checked yet: {rest}]")

    def _check(self):
        if self.broken:
            self._fail(self.broken)

    # ---- waiting

    def _low(self, pin):
        try:
            return self.side.level(pin) == 0
        except ValueError:                  # x on tb_wires.v
            self._fail(f"R1: the node drives {self.name[pin]} high while the partner pulls it low")

    def _some_d(self):
        return any(self._low(pin) for pin in self.D)

    def _node_d(self):
        return any(self.side.other(pin) == 0 for pin in self.D)

    async def _until(self, done, limit):
        """True as soon as done() holds, False when the time `limit` comes first."""
        while True:
            self._check()
            if done():
                return True
            if now() >= limit - 0.0005:
                return False
            await First(*[self.side.line(pin).value_change for pin in self.pins], after(limit - now()))

    async def _wait(self, limit):
        await self._until(lambda: False, limit)

    async def _edge(self, pin, low, since, lo, hi, why):
        """The node pulls the wire low, or releases it, lo to hi us after `since`. Returns when."""
        name, step = self.name[pin], "low" if low else "released"
        if not await self._until(lambda: self._low(pin) == low, since + hi + EPS):
            self._fail(f"{why}: {name} is not {step} within {hi} us")
        if now() < since + lo - EPS:
            self._fail(f"{why}: {name} is {step} after {now() - since:.2f} us, not after {lo} to {hi} us")
        return now()

    async def silent(self, until, why=None):
        """The node does nothing on the wires up to the time `until`."""
        self._may((), why or self.why)
        await self._wait(until)

    @staticmethod
    def _pick(time):
        return time() if callable(time) else time

    # ---- the partner as sender

    async def send(self, pulses, at=PAUSE, hold={}, gap={}, pace=2, late={}, stuck=None, race=False):
        """Sends pulses, the first `at` us after t0, or at once if that is over. A pulse is the number k of Dk, or a tuple of
        several wires that go low together, which ends the frame. hold, gap: other times than self.hold and self.gap for
        single pulses, by their number from 0. pace: from one step 1 to the next, at least. late={i: j}: in pulse i the wire Dj
        is low for a moment after step 2. stuck: in this pulse Dk stays low until the node has given up. Returns t0; with
        race=True it returns None if the node begins a frame before or at the same moment."""
        if race:
            self._may(self.D, "section 5: before its reply the node only listens")
            if await self._until(self._some_d, self.t0 + at):
                return None
        else:
            await self.silent(self.t0 + at)
        t1 = t4 = now() - 100
        for i, k in enumerate(pulses):
            await self._wait(max(t4 + gap.get(i, self._pick(self.gap)), t1 + pace))
            if isinstance(k, tuple):
                return await self._doubled(k)
            wire, what = self.D[k], f"pulse {i + 1} of the partner, on D{k}"
            t1 = now()
            self.side.drive(wire, 0)
            self._may((self.A,), "section 1: while the partner sends, the node drives only A")
            if race and i == 0:
                self._may(self.pins, "")
                await self._until(lambda: self._low(self.A) or self._node_d(), t1 + 10)
                if self._node_d():
                    self.side.drive(wire, None)
                    return None
                self._may((self.A,), "section 5: a D wire went low before the reply, so the node only listens")
            t2 = await self._edge(self.A, True, t1, 0.5, 10, f"R2, {what}")
            if stuck == i:
                return await self._stuck(wire, t2)
            wait = hold.get(i, self._pick(self.hold))
            if i in late:
                what += f" (D{late[i]} low after step 2 is no fault, section 4)"
                await self._wait(t2 + 0.5)
                self.side.drive(self.D[late[i]], 0)
                await self._wait(t2 + 1.5)
                self.side.drive(self.D[late[i]], None)
                wait = 2
            if await self._until(lambda: not self._low(self.A), t2 + wait):
                self._fail(f"{'R14 (a change within 45 us is accepted)' if wait > 10 else 'R2'}, {what}: A released "
                           f"{now() - t2:.2f} us after it went low, while D{k} is still low")
            t3 = now()
            self.side.drive(wire, None)
            t4 = await self._edge(self.A, False, t3, 0.5, 10, f"R2, {what}")
            self._may((), "R1: between two pulses of the partner the node releases all five wires")
        self.t0 = t4
        self._may((), "R1: at rest the node releases all five wires")
        return t4

    async def _stuck(self, wire, t2):
        t = await self._edge(self.A, False, t2, 45, 55, f"R14, {self.name[wire]} stays low and the node gives up")
        self.seen = (t2 + 45, t + 1)
        await self.silent(t + 20, f"R14: after giving up at a stuck {self.name[wire]} the node ignores the wires")
        self.side.drive(wire, None)
        self.t0 = now()
        return self.t0

    async def _doubled(self, wires):
        t1, names = now(), " and ".join(f"D{k}" for k in wires)
        for k in wires:
            self.side.drive(self.D[k], 0)
        self.seen = (t1, t1 + 10)           # the node reads the D wires before its step 2
        self._may((self.A,), "section 1: while the partner sends, the node drives only A")
        await self._wait(t1 + 12)
        await self.silent(t1 + 20, f"R14: with {names} low together the node releases all wires")
        for k in wires:
            self.side.drive(self.D[k], None)
        self.t0 = now()
        return self.t0

    async def noise(self, pin, at=98, us=15):
        """This wire is low for a while, though the five wires have been high for less than 100 us: the node has to ignore it,
        and the 100 us begin again."""
        await self.silent(self.t0 + at)
        assert now() < self.t0 + 99, "noise() was called too late, the wires have been high for 100 us"
        self.side.drive(pin, 0)
        await self.silent(now() + us)
        self.side.drive(pin, None)
        self.t0 = now()

    # ---- the partner as receiver

    async def receive(self, lo, hi, why, answer={}, free={}, fault=None, stay=75):
        """Takes a frame that the node begins lo to hi us after t0 and returns its pulses; it began at self.first. answer,
        free: other times than self.answer and self.free for single pulses, by their number from 0. fault=(i, "answer"): A
        never goes low in pulse i; fault=(i, "free"): it stays low there, `stay` us after step 3. The node has to give up."""
        since, pulses = self.t0, []
        self._may(self.D, f"{why}: the node sends its reply")
        if not await self._until(self._some_d, since + hi + EPS):
            self._fail(f"{why}: the node has begun no reply {hi} us after t0")
        self.first = now()
        if self.first < since + lo - EPS:
            self._fail(f"{why}: the node begins a reply {self.first - since:.1f} us after t0, not {lo} to {hi} us")
        while True:
            i, t1 = len(pulses), now()
            if i == 330:
                self._fail("section 3: the reply goes on after 330 pulses, and a frame has 66 bytes at most")
            await self._wait(t1 + 0.1)                  # two wires may fall in the same moment
            low = [k for k in range(4) if self._low(self.D[k])]
            if len(low) != 1:
                self._fail(f"section 2: in pulse {i + 1} of the node {len(low)} of the wires D0 to D3 are low, not one")
            k, wire = low[0], self.D[low[0]]
            what = f"pulse {i + 1} of the node, on D{k}"
            if fault == (i, "answer"):
                t = await self._edge(wire, False, t1, 45, 55, f"R14, {what}: A stays high and the node gives up")
                self.seen, self.t0 = (t1 + 45, t + 1), t
                self._may((), "R14: after a fault the node releases all wires")
                return [*pulses, k]
            wait = answer.get(i, self._pick(self.answer))
            if await self._until(lambda: not self._low(wire), t1 + wait):
                self._fail(f"{'R14 (a change within 45 us is accepted)' if wait > 10 else 'R3'}, {what}: released "
                           f"{now() - t1:.2f} us after it went low, before A was low")
            t2 = now()
            self.side.drive(self.A, 0)
            t3 = await self._edge(wire, False, t2, 0.5, 10, f"R3, {what}")
            pulses.append(k)
            if fault == (i, "free"):
                self.seen = (t3 + 45, t3 + 55)
                await self.silent(t3 + stay, f"R14, {what}: A stays low, so the node gives up and ignores the wires")
                self.side.drive(self.A, None)
                self.t0 = now()
                return pulses
            await self._wait(t3 + free.get(i, self._pick(self.free)))
            t4 = now()
            self.side.drive(self.A, None)
            await self._wait(t4 + 0.001)
            if not await self._until(self._some_d, t4 + 110):
                break
            if not (0.5 - EPS <= now() - t4 <= 20 + EPS and now() - t1 >= 2 - EPS):
                self._fail(f"R4: pulse {i + 2} of the node begins {now() - t4:.2f} us after A was released and "
                           f"{now() - t1:.2f} us after the pulse before")
        self.t0 = t4
        self._may((), "R1: at rest the node releases all five wires")
        return pulses

    def read(self, pulses):
        """The bytes of a frame of the node (R6, R7)."""
        if len(pulses) % 5:
            self._fail(f"R6: the node sent {len(pulses)} pulses, not five for each byte")
        data = []
        for i in range(0, len(pulses), 5):
            p = pulses[i:i + 5]
            data.append(p[0] | p[1] << 2 | p[2] << 4 | p[3] << 6)
            if p[4] != parity(data[-1]):
                self._fail(f"R6: byte {i // 5 + 1} of the reply is {data[-1]:02X}, and its parity pulse is on D{p[4]}")
        if len(data) < 2 or xor(data):
            self._fail(f"R7: the node sent {show(data)}, the check byte after {show(data[:-1])} must be {xor(data[:-1]):02X}")
        return data

    # ---- the frames of an exchange

    async def request(self, s, payload=(), **times):
        return await self.send(pulses_of(frame(s, payload)), **times)

    async def acknowledge(self, s, **times):
        t0 = await self.send(pulses_of(frame(4 | s)), **times)
        self.why = "R18: after an acknowledge the node sends nothing"
        return t0

    async def reply(self, s, payload=(), lo=150, hi=600, why="R10", rule=None, **times):
        """A whole reply with the sequence bit s and this payload; `rule` is the statement that decides about the payload."""
        self.same(await self.receive(lo, hi, why, **times), pulses_of(frame(2 | s, payload)), s, payload, rule)

    def same(self, pulses, want, s, payload, rule=None):
        """The pulses of a reply are these, which are the reply with the sequence bit s and this payload."""
        data, body = self.read(pulses), by_columns(payload)
        if data[0] == 3 - s:
            self._fail(f"R10: the header of the reply is {data[0]:02X}, not {2 | s:02X} with the s of the request")
        if data[0] != 2 | s:
            self._fail(f"R6: the first byte of the reply is {data[0]:02X}, not the header {2 | s:02X} with its low bits first")
        if data[1:-1] != body:
            rule = "R8" if sorted(data[1:-1]) == sorted(body) else rule or ("R21" if body else "R20")
            self._fail(f"{rule}: the payload of the reply on the wires is {show(data[1:-1])}, not {show(body)}")
        if pulses != want:
            self._fail(f"R6: the pulses of the reply are {pulses}, not {want}")

    async def broken_reply(self, s, payload, fault, lo=150, hi=600, why="R15", stay=75):
        """A reply in which A fails in pulse i, as in receive(); up to there it is the right one. Then the report of the fault."""
        pulses, want = await self.receive(lo, hi, why, fault=fault, stay=stay), pulses_of(frame(2 | s, payload))
        if pulses != want[:len(pulses)]:
            self._fail(f"{why}: the reply begins with the pulses {pulses}, not {want[:len(pulses)]}")
        await self.fault("A never low" if fault[1] == "answer" else "A never released")

    async def wrong(self, pulses, what, **times):
        """A bad frame and its report."""
        code = verdict(pulses)
        rule = {3: "R13", 1: "R11", 2: "R12"}[code]
        t0 = await self.send(pulses, **times)
        self.why = f"{rule}: a bad frame ({what}) gets no answer"
        await self.report([0x84, code], t0, 90, 500, f"{rule}, {what}")

    # ---- the computer

    async def report(self, data, since, lo, hi, why):
        """The next report is `data`, handed over lo to hi us after `since`. Returns when the last byte came."""
        limit = since + hi + LINK + (8 * len(data) if len(data) > SHORT else 0)
        what = f"{why}: report {show(data)}"
        while True:
            self._check()
            got = self.pc.got[self.checked:self.checked + len(data)]
            if got != data[:len(got)]:
                self._fail(f"{what} expected, but the computer got {show(got)}")
            if len(got) == len(data):
                break
            if now() > limit:
                self._fail(f"{what} not handed over within {hi:.0f} us")
            await Timer(4, "us")
        at = self.pc.got.at[self.checked + len(data) - 1]
        if not since + lo - EPS <= at <= limit:
            self._fail(f"{what} came {at - since:.0f} us after its cause, the text has {lo:.0f} to {hi:.0f} us and the link "
                       f"needs up to {limit - since - hi:.0f} us")
        self.checked += len(data)
        return at

    async def asked(self, payload, since, first=None, why="R9"):
        """The report of a new request with t0 = since: 90 to 500 us later, and before the first pulse of the reply."""
        data = [0x81, len(payload), *payload]
        at = await self.report(data, since, 90, 500, why)
        if first is not None and len(data) <= SHORT and at > first + LINK:
            self._fail(f"section 7: report {show(data)} came {at - first:.0f} us after the first pulse of the reply, not before it")

    async def fault(self, why):
        """The report of the fault that was made last."""
        await self.report([0x84, 4], self.seen[0], 0, self.seen[1] - self.seen[0] + 500, f"R14, {why}")

    def no_report(self, why):
        """Up to now nothing came that is not checked."""
        if len(self.pc.got) > self.checked:
            self._fail(f"{why}: no report expected")

    async def sent(self, left=0, why="section 7"):
        """Waits until the computer has sent all but `left` of its bytes. Returns when the last of them was in the chip."""
        n, t = len(self.pc.out), now()
        while len(self.pc.out) > left:
            self._check()
            await Timer(4, "us")
            if len(self.pc.out) != n:
                n, t = len(self.pc.out), now()
            if now() > max(t, self.changed) + 2000:
                self._fail(f"{why}: the node takes no byte of the computer for 2 ms, {n} are left")
        return now() + 5

    async def say(self, data, why="section 7"):
        """The computer sends these bytes. Returns when the last one was in the chip."""
        self.pc.out += data
        return await self.sent(0, why)

    def load(self, payload):
        """The computer sends a reply payload, while the test goes on. Await loaded() with the result before the request."""
        return cocotb.start_soon(self.say([1, len(payload), *payload]))

    async def loaded(self, load, over=0):
        """1 ms after its last byte the payload is in the reply to the next request. If an exchange was open at the last byte,
        the 1 ms begins at its end, `over`."""
        await self.silent(max(await load, over) + 1000)

    async def exchange(self, s, payload=(), reply=(), rule=None, **times):
        """A clean exchange from the request to the report of the acknowledge."""
        t0 = await self.request(s, payload, **times)
        await self.reply(s, reply, rule=rule)
        await self.asked(payload, t0, self.first)
        await self.acknowledge(s)
        await self.report([0x82, 1], self.t0, 90, 500, "R18")

    async def finish(self, us=60):
        """The end of a test: nothing more on the wires and nothing more at the computer."""
        await self.silent(now() + us)
        self.no_report("section 7, after the last report")


# ---- the examples of section 10, copied from the text

def table(text):
    """The pulses of a table of the text; its two ways to write a byte must agree."""
    pulses = []
    for line in text.strip().splitlines():
        byte, bits, wires = (part.strip() for part in line.strip(" |").split("|"))
        five = [int(w[1]) for w in wires.split("(")[0].split()]
        assert int(byte, 16) == int(bits, 2) == sum(k << 2 * i for i, k in enumerate(five[:4])) and len(five) == 5, line
        pulses += five
    return pulses


REQUEST_1 = table("""
| 00 | 00000000 | D0 D0 D0 D0 D0 |
| 41 | 01000001 | D1 D0 D0 D1 D0 |
| 45 | 01000101 | D1 D1 D0 D1 D1 |
| 42 | 01000010 | D2 D0 D0 D1 D0 |
| 43 | 01000011 | D3 D0 D0 D1 D1 |
| 44 | 01000100 | D0 D1 D0 D1 D0 |
| 41 | 01000001 | D1 D0 D0 D1 D0 |""")
REPLY_1 = table("""
| 02 | 00000010 | D2 D0 D0 D0 D1 |
| 10 | 00010000 | D0 D0 D1 D0 D1 |
| 50 | 01010000 | D0 D0 D1 D1 D0 |
| 20 | 00100000 | D0 D0 D2 D0 D1 |
| 60 | 01100000 | D0 D0 D2 D1 D0 |
| 30 | 00110000 | D0 D0 D3 D0 D0 |
| 40 | 01000000 | D0 D0 D0 D1 D1 |
| 72 | 01110010 | D2 D0 D3 D1 D0 |""")
ACKNOWLEDGE_1 = table("""
| 04 | 00000100 | D0 D1 D0 D0 D1 |
| 04 | 00000100 | D0 D1 D0 D0 D1 |""")
DAMAGED_2 = table("""
| 01 | 00000001 | D1 D0 D0 D0 D1 |
| 01 | 00000001 | D1 D0 D0 D0 D1 |
| 05 | 00000101 | D1 D1 D0 D0 D1 (parity pulse wrong) |
| 02 | 00000010 | D2 D0 D0 D0 D1 |
| 06 | 00000110 | D2 D1 D0 D0 D0 |
| 03 | 00000011 | D3 D0 D0 D0 D0 |
| 04 | 00000100 | D0 D1 D0 D0 D1 |
| 06 | 00000110 | D2 D1 D0 D0 D0 |""")
REQUEST_2 = table("""
| 01 | 00000001 | D1 D0 D0 D0 D1 |
| 01 | 00000001 | D1 D0 D0 D0 D1 |
| 05 | 00000101 | D1 D1 D0 D0 D0 |
| 02 | 00000010 | D2 D0 D0 D0 D1 |
| 06 | 00000110 | D2 D1 D0 D0 D0 |
| 03 | 00000011 | D3 D0 D0 D0 D0 |
| 04 | 00000100 | D0 D1 D0 D0 D1 |
| 06 | 00000110 | D2 D1 D0 D0 D0 |""")
REPLY_2 = table("""
| 03 | 00000011 | D3 D0 D0 D0 D0 |
| 5A | 01011010 | D2 D2 D1 D1 D0 |
| 59 | 01011001 | D1 D2 D1 D1 D0 |""")
ACKNOWLEDGE_2 = table("""
| 05 | 00000101 | D1 D1 D0 D0 D0 |
| 05 | 00000101 | D1 D1 D0 D0 D0 |""")


async def example_1(p, load=None):
    """A clean exchange. `load`: the command of the example, if the computer is sending it already."""
    await p.loaded(load or p.load([0x10, 0x20, 0x30, 0x40, 0x50, 0x60]))
    t0 = await p.send(REQUEST_1)
    p.same(await p.receive(150, 600, "R10"), REPLY_1, 0, [0x10, 0x20, 0x30, 0x40, 0x50, 0x60])
    await p.asked([0x41, 0x42, 0x43, 0x44, 0x45], t0, p.first)
    t0 = await p.send(ACKNOWLEDGE_1)
    await p.report([0x82, 0x01], t0, 90, 500, "R18")


async def example_2(p, load=None):
    """A damaged request and a lost acknowledge. `load`: as above."""
    await p.loaded(load or p.load([0x5A]))
    t0 = await p.send(DAMAGED_2)
    p.why = "R11: a request with a wrong parity gets no reply"
    await p.report([0x84, 0x01], t0, 90, 500, "R11")
    t0 = await p.send(REQUEST_2, at=1000.5)
    p.same(await p.receive(150, 600, "R10"), REPLY_2, 1, [0x5A])
    await p.asked([1, 2, 3, 4, 5, 6], t0, p.first)
    p.same(await p.receive(2800, 3300, "R16"), REPLY_2, 1, [0x5A])
    t0 = await p.send(ACKNOWLEDGE_2)
    await p.report([0x82, 0x02], t0, 90, 500, "R18")
