# TWINSTROKE 상대 장치 모형이자 심판: DP 로 답하면서 선, 프레임, 시각, 보고를 본문에 대어 보고 어긴 문장 번호를 말함
"""The partner of TWINSTROKE (inv_fm), and the judge of the node.

Partner(side) is written against drive(pin, level or None), line(pin), level(pin) and other(pin). watch() makes it look at
the wires, attach() shows it the computer behind the node. From then on it
  - answers every exchange: with a right frame of its own choice, or with what a test has put into data_answers (for the
    next exchanges that serve a command) and sign_answers (for the next signs of life),
  - holds every change of the wires, their drivers, every frame, every start of an exchange and every report byte against
    the text, all the time.
The first thing that breaks the text stays in .fault, with the statement in front, and every wait of this class raises it.
A limit counts from the last event that the text names (the end of an exchange, a command byte that came, a report byte
that was taken), never from the start of a wait. All times are in ps unless a name or a comment says something else."""
import random
from dataclasses import dataclass

import cocotb
from cocotb.triggers import First, ReadOnly, Timer
from cocotb.utils import get_sim_time

NS, US = 1000, 1000000
LINK = 6 * US           # a command byte is in the chip at most so long after the computer began to send it (5 us, BENCH.md)
FETCH = 60              # us that a byte needs at most between the program and the computer, which looks only now and then (BENCH.md)
QUEUE = 45              # us that each report byte before it may have waited, too: a node may hand over the next one only then


def now():
    return round(get_sim_time("ps"))


def hexa(data):
    return " ".join(f"{b:02X}" for b in data) or "nothing"


def mix(start, data):
    """Section 5: payload to wire, and wire to payload."""
    stages, out = start & 0x7FFF, []        # bit i holds stage i+1
    for byte in data:
        for i in range(7, -1, -1):
            last = stages >> 14
            byte ^= last << i
            stages = (stages << 1 & 0x7FFF) | (last ^ (stages >> 2 & 1))
        out.append(byte)
    return out


def check(data):
    """Section 6: the check of header and payload as they are on the wire."""
    c = 0xFF
    for byte in data:
        for i in range(8):
            f = (c >> 7) ^ (byte >> i & 1)
            c = (c << 1 & 0xFF) ^ (0xB5 if f else 0)
    return c


def command(n, start, payload):
    """Section 9: the bytes of a command."""
    return [n, start >> 8, start & 0xFF] + list(payload)


@dataclass
class Answer:
    """What the partner does in one exchange. Answer() is a right frame, with the open choices left to chance."""
    start: int = None       # its start value
    payload: list = None    # its payload before mixing; the first n bytes are used
    loss: int = None        # its loss flag; None: by the rule of section 7
    flip: tuple = ()        # these bits go out inverted: ("header", 0..15), ("payload", 0..8n-1), ("check", 0..7), in wire order
    quiet: int = None       # it leaves DP released from this bit of the frame on; 0: a silent partner
    stuck: int = None       # DP stays at this level during the whole frame
    late: int = 0           # the whole frame comes so many bits late
    delay: int = None       # ns from the rise of CK to the new bit; None: another one from 5 to 25 in every bit
    release: int = None     # ns from the last fall of CK to the release of DP; None: one from 75 to 85
    deaf: bool = False      # it takes the node's frame for a wrong one and drops it


class Command:
    def __init__(self):
        self.data, self.first, self.last = [], None, None

    def add(self, value, t):
        self.data.append(value)
        if self.first is None:
            self.first = t + LINK           # the first byte has come by then
        self.last = t + LINK

    @property
    def complete(self):
        return bool(self.data) and len(self.data) == self.data[0] + 3


class Exchange:
    def __init__(self, t0, answer, frame):
        self.t0, self.answer, self.frame = t0, answer, frame
        self.n = self.end = self.check_at = self.index = None
        self.ck, self.dn = [], []                       # (time after the fall of SEL, new level)
        self.node_bits, self.partner_bits = [], []      # DN and DP at every fall of CK
        self.sent, self.line, self.byte = [], [], 0


class Outbox(list):
    """pc.out that tells when the computer begins to send a byte."""

    def __init__(self, tell):
        super().__init__()
        self.tell = tell

    def pop(self, index=-1):
        value = super().pop(index)
        self.tell(value)
        return value


class Hold:
    """async with partner.hold(): the computer neither sends nor takes a byte by itself."""

    def __init__(self, partner):
        self.p = partner

    async def __aenter__(self):
        await self.p.pc.lock.acquire()
        self.p.held = True

    async def __aexit__(self, *_):
        self.p.held, self.p.free = False, now()
        self.p.pc.lock.release()


class Partner:
    def __init__(self, side, seed=1, pins=(0, 1, 2, 3), enables=None):
        """pins: SEL, CK, DN, DP. enables: a handle that changes whenever the node drives or releases a wire; without it
        the drivers are looked at with every change of a wire and every 2 us."""
        self.side, self.pins, self.enables = side, pins, enables
        self.rng = random.Random(seed)
        self.data_answers, self.sign_answers = [], []
        self.fault = None
        self.log, self.x = [], None             # the exchanges that are over, and the one that runs
        self.started = None                     # the latest moment at which the node can have started
        self.rest = self.end = None             # first fall of CK; end of the last exchange
        self.heard = now()                      # end of the last right node frame, before that the partner's own start
        self.pc = self.link = None
        self.commands, self.served = [], 0
        self.want, self.reports = [], []        # wanted report bytes (value, statement, why); (first, how many, exchange) of each report
        self.seen = 0                           # report bytes that were compared already
        self.held, self.free = False, 0         # the computer is stopped; when it came back
        self.missing, self.spoilt, self.reset = 0, False, False
        self.moved = now()                      # last change on the wires or last byte
        self.idle = now()                       # when pc.out was empty for the last time
        self.levels = (1, 1, 1, 1)
        self.driven = set()                     # the wires that the node has driven so far

    # ---- set up
    def watch(self):
        cocotb.start_soon(self._wires())
        cocotb.start_soon(self._clock())

    def attach(self, pc, link, started, on_for=0):
        """pc: the computer. link: xfer() of the bench, used only while pc.lock is held. started: the latest moment at which
        the node can have started. on_for: for so many us the partner has been on by then."""
        self.pc, self.link, self.started = pc, link, started
        self.heard = started - on_for * US
        pc.out = Outbox(self._byte)

    # ---- waits for the tests: each of them ends with the first broken statement
    def raise_fault(self):
        if self.fault is not None:
            raise self.fault

    async def until(self, done):
        while True:
            self.raise_fault()
            if done():
                return
            if now() - self.moved > 8000 * US:
                raise AssertionError("nothing has moved for 8000 us and no statement asks for more: the test waits in vain")
            await Timer(1, "us")

    async def pause(self, us):
        end = now() + round(us * US)
        while now() < end:
            self.raise_fault()
            await Timer(min(end - now(), 5 * US), "ps")
        self.raise_fault()

    async def exchanges(self, total):
        """Waits until so many exchanges are over since the start; returns the last of them."""
        await self.until(lambda: len(self.log) >= total)
        return self.log[total - 1]

    async def all_served(self):
        """Waits until every command has had its exchange and every report byte has come."""
        await self.until(lambda: not self.pc.out and self.x is None and self.served == len(self.commands)
                         and self.seen == len(self.want))

    async def finish(self, quiet_us=100):
        """For the end of a test: everything is served, and then nothing more comes that the text does not ask for."""
        await self.all_served()
        await self.pause(quiet_us)
        await self.all_served()

    # ---- the computer
    def hold(self):
        return Hold(self)

    async def burst(self, data):
        """The computer at full speed: 5 us for a byte while the chip has room, instead of about 22."""
        async with self.pc.lock:
            await self.feed(data)

    async def feed(self, data, take=True, us=None, room=0):
        """Sends bytes while the caller holds pc.lock, and takes report bytes if `take`. Returns what is left after `us`. room:
        for so many bytes the chip has room for sure, because every command before has had its exchange."""
        data, end, begun = list(data), None if us is None else now() + us * US, now()
        while data and (end is None or now() < end):
            self.raise_fault()
            if not room:
                queues = (await self.link([0x03, 0, 0, 0, 0]))[4]
                if take and queues & 7:
                    self.pc.got += (await self.link([0x21] + [0] * (queues & 7)))[1:]
                room = 4 - (queues >> 4 & 7)
            for _ in range(min(room, len(data))):
                self._byte(data[0])
                await self.link([0x20, data.pop(0)])
            room = 0
            if end is None:
                self._stuck(now(), begun)
        return data

    def _stuck(self, t, offered):
        """Section 9: the node takes a command byte at most 3000 us after the latest of three moments: it came, the last exchange
        ended, the computer took the last report byte. Then there is room for the next byte, if the computer has one.
        offered: since when it has had one."""
        if t - max(self.moved, self.free, offered) > (3000 + FETCH) * US:
            self._broken("section 9", "the computer offers command bytes, and the node has taken none for 3000 us")

    async def all_taken(self):
        """Section 9 for a command that has stopped more than 3000 us ago: the node has taken all bytes that came."""
        async with self.pc.lock:
            waiting = (await self.link([0x03, 0, 0, 0, 0]))[4] >> 4 & 7
        if waiting:
            self._broken("section 9", f"the node leaves command bytes in the chip for more than 3000 us ({waiting} wait)")

    async def take_one(self):
        """Takes one report byte, if there is one, while the caller holds pc.lock."""
        if (await self.link([0x03, 0, 0, 0, 0]))[4] & 7:
            self.pc.got += (await self.link([0x21, 0]))[1:]

    def _byte(self, value):
        """The computer begins to send this byte."""
        self.moved = now()
        if not self.commands or self.commands[-1].complete:
            self.commands.append(Command())
        self.commands[-1].add(value, now())

    # ---- judging
    @staticmethod
    def _broken(statement, text):
        raise AssertionError(f"{statement} broken: {text}")

    def _keep(self, error):
        if self.fault is None:
            self.fault = AssertionError(f"{error} [at {now() / US:.3f} us, {len(self.log)} exchanges before]")

    def _taken(self, index=-1):
        """When the computer took a report byte."""
        return round(self.pc.got.at[index] * US) if self.pc is not None and self.pc.got else 0

    async def _wires(self):
        lines = [self.side.line(pin) for pin in self.pins]
        wake = [line.value_change for line in lines] + ([] if self.enables is None else [self.enables.value_change])
        await ReadOnly()
        while self.fault is None:
            try:
                new = tuple(str(line.value) for line in lines)
                for name, level in zip(("SEL", "CK", "DN", "DP"), new):
                    if level not in "01":
                        self._broken("section 2", f"node and partner drive {name} against each other")
                new = tuple(map(int, new))
                self._drivers()
                old, self.levels = self.levels, new
                if new != old:
                    self._step(now(), old, new)
            except AssertionError as error:
                self._keep(error)
            await First(*wake)
            await ReadOnly()                    # both ends of a zero-width glitch lie in one step of the simulator

    async def _clock(self):
        while self.fault is None:
            await Timer(2, "us")
            try:
                self._compare()
                self._limits(now())
                self._drivers()
            except AssertionError as error:
                self._keep(error)

    def _drivers(self):
        """Section 2: the node drives SEL, CK and DN within 100 us, in any order, releases none of them later, and never drives DP."""
        sel, ck, dn, dp = self.pins
        if self.side.other(dp) is not None:
            self._broken("section 2", "the node drives DP, which belongs to the partner")
        for name, pin in (("SEL", sel), ("CK", ck), ("DN", dn)):
            if self.side.other(pin) is not None:
                self.driven.add(pin)
            elif pin in self.driven:
                self._broken("section 2", f"the node has released {name}")
            elif self.started is not None and now() > self.started + 100 * US:
                self._broken("R1" if self.rest is None else "section 2",
                             f"the node does not drive {name}, more than 100 us after its start")

    def _step(self, t, old, new):
        """One moment at which wires changed."""
        sel, ck, dn, dp = new
        if new[:3] != old[:3]:
            self.moved = t
        if self.end is None:                                    # before the rest levels
            if not sel or not dn:
                self._broken("R1", f"{'DN' if sel else 'SEL'} went low before the first fall of CK")
            if not ck:
                self.rest = self.end = t                        # counts as the end of an exchange
                if self.started is not None and t > self.started + 100 * US:
                    self._broken("R1", f"CK went low {(t - self.started) / US:.1f} us after the start, at most 100 us are allowed")
            return
        x = self.x
        if x is None:
            if ck != old[1]:
                self._broken("R2", f"CK went {'high' if ck else 'low'} outside of an exchange")
            if dn != old[2]:
                self._broken("R3", f"DN went {'high' if dn else 'low'} outside of an exchange")
            if not sel and old[0]:
                self._begin(t)
            return
        at = t - x.t0
        if sel != old[0]:
            if sel and x.n is None:
                self._sel_rose(x, at)
            elif not sel and len(x.node_bits) == 8 * (x.n + 3):
                self._broken("R5", f"SEL fell again {at / NS:.0f} ns after its last fall, right after the end of the exchange")
            else:
                self._broken("R4", f"SEL moved again {at / NS:.0f} ns after its fall")
        if dn != old[2]:
            x.dn.append((at, dn))
        if ck != old[1]:
            x.ck.append((at, ck))
            if ck:
                self._send_bit(x, sel)
            else:
                x.node_bits.append(dn)
                x.partner_bits.append(dp)
                if x.check_at is not None and len(x.node_bits) == 8 * (x.check_at + 1):
                    wait = x.answer.release
                    cocotb.start_soon(self._put(self.rng.randint(75, 85) if wait is None else wait, None))

    # ---- the partner's side of an exchange
    def _begin(self, t):
        """SEL fell. What is known now decides later whether this start was in time."""
        gap = t - self.end
        if gap < 20 * US:
            self._broken("R5", f"SEL fell {gap / US:.2f} us after the end of the last exchange, at least 20 us are wanted")
        waiting = self.commands[self.served] if self.served < len(self.commands) else None
        ready = waiting is not None and waiting.complete        # then this should be its exchange
        answers = self.data_answers if ready else self.sign_answers
        answer = answers.pop(0) if answers else Answer()
        loss = int(t - self.heard > 3000 * US) if answer.loss is None else answer.loss
        start = self.rng.randrange(0x8000) if answer.start is None else answer.start
        payload = [self.rng.randrange(256) for _ in range(24)] if answer.payload is None else list(answer.payload)
        payload += [0] * (24 - len(payload))
        x = self.x = Exchange(t, answer, [loss << 7 | start >> 8, start & 0xFF] + mix(start, payload))
        x.command = waiting if ready else None
        x.first = waiting.first if waiting is not None else None
        x.before = self.end
        x.owed = self.pc is not None and len(self.pc.got) < len(self.want)      # the computer has not taken all reports
        x.base = max(self.end, self._taken())
        cocotb.start_soon(self._guard(x))

    def _send_bit(self, x, sel):
        """CK rose. The partner looks at SEL where a byte begins, from the third byte on, and puts its next bit on DP."""
        k, a = (len(x.ck) - 1) // 2, x.answer
        byte, bit = divmod(k, 8)
        if bit == 0:
            if x.check_at is not None:
                x.byte = 0xFF                                   # more periods than the text allows; judged at the end
            elif byte >= 2 and sel:
                x.check_at, x.byte = byte, check(x.sent)
            else:
                x.byte = x.frame[byte] if byte < len(x.frame) else 0
            x.sent.append(x.byte)
        field = ("header", k) if k < 16 else ("payload", k - 16) if x.check_at is None else ("check", k - 8 * x.check_at)
        x.line.append((x.byte >> (7 - bit) & 1) ^ (field in a.flip))
        level = x.line[k - a.late] if k >= a.late else None
        if a.stuck is not None:
            level = a.stuck
        if a.quiet is not None and k >= a.quiet:
            level = None
        cocotb.start_soon(self._put(self.rng.randint(5, 25) if a.delay is None else a.delay, level))

    async def _put(self, ns, level):
        await Timer(ns, "ns")
        self.side.drive(self.pins[3], level)

    def _sel_rose(self, x, at):
        n = (at - 180 * NS + 480 * NS) // (960 * NS) - 2
        due = 180 + 960 * (min(max(n, 0), 24) + 2)
        if abs(at - due * NS) > 15 * NS:
            self._broken("R4", f"SEL rose {at / NS:.0f} ns after its fall; the nearest time 180+960(n+2) is {due} ns, +-15 ns")
        x.n, x.up = n, at
        cocotb.start_soon(self._close(x))

    async def _guard(self, x):
        await Timer(180 + 960 * 26 + 16, "ns")
        if x.n is None and self.fault is None:
            try:
                self._broken("R4", f"SEL is still low {180 + 960 * 26 + 16} ns after its fall, and n ends at 24"
                                   f" (CK made {len(x.node_bits)} periods)")
            except AssertionError as error:
                self._keep(error)

    async def _close(self, x):
        """Judges the exchange when its last change, DN back to high, must have happened."""
        await Timer(x.t0 + (240 + 960 * (x.n + 3) + 16) * NS - now(), "ps")
        if self.fault is None:
            try:
                self._changes(x)
                (self._data if x.n else self._sign)(x)
                self._expect(x)
            except AssertionError as error:
                self._keep(error)
                return
            if not x.answer.deaf:
                self.heard = x.end                              # the frame was right, or _data or _sign had complained
            x.index = len(self.log)
            self.log.append(x)
            self.x = None

    # ---- what the node did in the exchange
    def _changes(self, x):
        """Section 3: the node makes the changes of the table, each within 15 ns of its time, and no others."""
        n, bits = x.n, 8 * (x.n + 3)
        for i in range(2 * bits):
            due = 240 + 60 * i
            if i == len(x.ck):
                if i >= 16 * (n + 2):
                    self._broken("R4", f"{i / 2 - 8 * (n + 2):g} periods of CK follow the rise of SEL (n = {n}), eight are wanted")
                self._broken("R2", f"CK makes {i / 2:g} periods, wanted are 8(n+3) = {bits} for n = {n}")
            if abs(x.ck[i][0] - due * NS) > 15 * NS:
                self._broken("R2", f"CK {'fell' if i % 2 else 'rose'} in bit {i // 2} of n = {n} at {x.ck[i][0] / NS:.0f} ns after "
                                   f"the fall of SEL, wanted {due} +-15 ns")
        if len(x.ck) > 2 * bits:
            self._broken("R2", f"CK makes {len(x.ck) / 2:g} periods, wanted are 8(n+3) = {bits} for n = {n}")
        used = None
        for at, _ in x.dn:
            k = (at - 180 * NS) // (120 * NS)                   # the nearest time 240+120k
            if not 0 <= k <= bits or abs(at - (240 + 120 * k) * NS) > 15 * NS:
                self._broken("R3", f"DN changed {at / NS:.0f} ns after the fall of SEL (n = {n}), not with a rise of CK or at the end")
            if k == used:
                self._broken("R3", f"DN changed twice around the rise of CK in bit {k} of n = {n}")
            used = k
        if not self.levels[2]:
            self._broken("R3", f"DN is not back to high at 240+960(n+3) = {240 + 960 * (n + 3)} ns (n = {n})")
        x.node, x.partner = ([int("".join(map(str, side[i:i + 8])), 2) for i in range(0, bits, 8)]
                             for side in (x.node_bits, x.partner_bits))
        x.end = self.end = x.t0 + x.ck[-1][0]

    def _data(self, x):
        n, node, last = x.n, x.node, self.log[-1] if self.log else None
        order = "R13 and R16" if last is not None and last.n and not last.right else "R16"
        if x.command is None or node[:3] != self._wire(x.command)[:3]:
            if last is not None and last.n and node == last.node:
                self._broken("R12" if not last.right else "R16", "the last data exchange was repeated")
            if any(later.complete and node == self._wire(later) for later in self.commands[self.served + 1:]):
                self._broken(order, "this is the frame of a later command, the one that is next was left out")
        if x.command is None:
            self._broken("R16", f"a data exchange (n = {n}) began, but no command was complete")
        data = x.command.data
        if n != data[0]:
            self._broken(order, f"the exchange has n = {n}, the command that is next has n = {data[0]}")
        if node[:2] != data[1:3]:
            self._broken("R6", f"the node's header is {hexa(node[:2])}, bytes 2 and 3 of the command are {hexa(data[1:3])}")
        wire = self._wire(x.command)
        if node[2:-1] != wire[2:-1]:
            self._broken("R7", f"payload on the wire {hexa(node[2:-1])}, wanted {hexa(wire[2:-1])} (start value {hexa(data[1:3])}, n = {n})")
        if node[-1] != wire[-1]:
            self._broken("R8", f"the node's check is {node[-1]:02X}, wanted {wire[-1]:02X} for {hexa(node[:-1])}")
        limit = 200 + 10 * (n + 3)
        late = x.t0 - max(x.base, x.command.last)
        if not x.owed and late > (limit + 1) * US:
            self._broken("R14", f"the data exchange (n = {n}) began {late / US:.1f} us after the latest moment of section 9, limit {limit} us")
        self.served += 1

    @staticmethod
    def _wire(command):
        """The node's frame for a command."""
        data = command.data
        frame = data[1:3] + mix(data[1] << 8 | data[2], data[3:])
        return frame + [check(frame)]

    def _sign(self, x):
        since = (x.t0 - x.before) / US
        if x.first is not None and x.t0 > x.first + 20 * US:
            self._broken("R19", f"a sign of life began {(x.t0 - x.first) / US:.1f} us after the first byte of a command, limit 20 us")
        if x.t0 - x.before < 1000 * US:
            self._broken("R17", f"a sign of life began {since:.1f} us after the end of the last exchange, at least 1000 us are wanted")
        if x.first is None and not x.owed and x.t0 > x.base + 1101 * US:        # after a command byte only R19 holds
            self._broken(self._after_e2("R17"), f"a sign of life began {(x.t0 - x.base) / US:.1f} us after the end of the last exchange "
                                                f"or the last report byte, at most 1100 us are allowed")
        if x.node != [0, 0, 0x3C]:
            self._broken("R18", f"the node's sign of life is {hexa(x.node)}, wanted 00 00 3C")
        if x.command is not None:                               # it came within 20 us after the first byte of a short command
            self.data_answers.insert(0, x.answer)

    def _after_e2(self, statement):
        return "R24" if self.missing == 3 else statement

    # ---- reports
    def _expect(self, x):
        """Sections 7 to 9: what this exchange must report. Taken from the levels on DP at the falls of CK."""
        n, frame = x.n, x.partner
        x.right, x.loss = check(frame[:-1]) == frame[-1], frame[0] >> 7
        report = []
        if x.right:
            self.reset, self.spoilt = self.reset or self.missing > 0, False
            self.missing = 0
            if x.loss:
                report.append((0xE3, "R25", "right partner frame with loss flag 1"))
            if n:
                payload = mix(frame[0] << 8 | frame[1], frame[2:-1])
                report += [(b, "R11", f"right partner frame {hexa(frame)}") for b in [n] + payload]
        elif n:
            self.spoilt = True                          # a wrong data exchange since the last right partner frame
            report.append((0xE1, "R12", f"wrong partner frame {hexa(frame)}"))
        elif self.missing < 3:
            self.missing += 1
            if self.missing == 3:
                report.append((0xE2, self._count_broken(), "third missing sign of life in a row"))
        if report:
            self.reports.append((len(self.want), len(report), x))
            self.want += report
        x.report = [b for b, _, _ in report]

    def _count_broken(self):
        """What a wrong count of the missing signs of life breaks: R21, and what may have led the count astray."""
        return " and ".join(["R21"] + ["R22"] * self.reset + ["R23"] * self.spoilt)

    def _compare(self):
        """The bytes that came, against the bytes that are wanted."""
        if self.pc is None:
            return
        got = self.pc.got
        while self.seen < len(got):
            value, self.moved = got[self.seen], now()
            if self.seen >= len(self.want):
                self._extra(value)
            byte, statement, why = self.want[self.seen]
            if value != byte:
                first, r, x = next(report for report in self.reports if report[0] <= self.seen < report[0] + report[1])
                before = self.log[x.index - 1] if x.index else None
                if value == 0xE3 and statement == "R12":
                    statement = "R26"
                elif value == 0xE1 and statement == "R11" and before is not None and before.n and not before.right:
                    statement = "R13"
                elif value == 0xE2 and self.seen == first:      # told for this exchange, or for the sign of life before it
                    statement = "R21 and R23" if statement == "R12" else "R21"
                self._broken(self._if_away(x, statement), f"report byte {self.seen - first + 1} of {r} is {value:02X}, wanted {byte:02X}: {why}")
            self.seen += 1

    def _if_away(self, x, statement):
        """R27 may be broken, too, if the computer took nothing for a while after this exchange."""
        return f"{statement} and R27" if self.free > x.end else statement

    def _extra(self, value):
        """A report byte that nothing has caused."""
        if self.x is not None:
            self._broken("R15", f"report byte {value:02X} came before the end of the exchange")
        if not self.log:
            self._broken("section 9", f"report byte {value:02X} came before the first exchange")
        last = self.log[-1]
        if last.n:
            statement = "R11" if last.right else "R26" if value == 0xE3 else "R23" if value == 0xE2 else "R12"
        elif last.right:
            statement = "R25" if last.loss else "R20"
        elif value == 0xE3:
            statement = "R26"
        else:
            statement = self._count_broken() if self.missing < 3 else "R21 and R23" if self.spoilt else "R21"
        what = "data exchange" if last.n else "sign of life"
        self._broken(statement, f"report byte {value:02X} came, but the last {what} ({'right' if last.right else 'wrong'} partner frame "
                                f"{hexa(last.partner)}) reports {hexa(last.report)}; {self.missing} signs of life missing in a row")

    # ---- what must have happened by now
    def _limits(self, t):
        if self.started is None:
            return
        if self.rest is None:
            if t > self.started + 100 * US:
                self._broken("R1", "CK did not go low within 100 us after the start of the node")
            return
        if not self.pc.out:
            self.idle = max(self.idle, t)
        elif not self.held:
            self._stuck(t, self.idle)
        got = len(self.pc.got)
        while self.reports and got >= self.reports[0][0] + self.reports[0][1]:
            self.reports.pop(0)
        if self.reports:                                # the computer has not taken the last report byte, the node may wait
            first, r, x = self.reports[0]
            limit = 200 + 10 * r
            base = max(x.end, self.free, self._taken(first - 1) if first else 0)
            late = t - base - (limit + FETCH + QUEUE * (got - first)) * US      # waiting for the computer is added (section 9)
            if late > 0 and not self.held:
                byte, statement, why = self.want[got]
                self._broken(self._if_away(x, f"R15 and {statement}"),
                             f"report byte {got - first + 1} of {r} ({byte:02X}) has not come {(t - base) / US:.0f} us after the end of the "
                             f"exchange, limit {limit} us: {why}")
            return
        if self.x is not None:
            return
        base = max(self.end, self._taken())
        waiting = self.commands[self.served] if self.served < len(self.commands) else None
        if waiting is None:
            if t > base + 1101 * US:
                self._broken(self._after_e2("R17"), f"no sign of life {(t - base) / US:.0f} us after the end of the last exchange or the "
                                                    f"last report byte, limit 1100 us")
        elif waiting.complete:
            limit = 200 + 10 * len(waiting.data)
            late = t - max(base, waiting.last)
            if late > (limit + 1) * US:
                after = self.log and self.log[-1].n and not self.log[-1].right
                self._broken("R13 and R14" if after else "R14", f"no data exchange (n = {waiting.data[0]}) {late / US:.0f} us after the "
                                                                f"latest moment of section 9, limit {limit} us")
