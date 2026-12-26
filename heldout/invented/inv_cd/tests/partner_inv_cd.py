# 지어낸 버스 inv_cd 의 상대 장치 모형: 요청을 받아 재고 ready 와 답을 주며, 노드의 보고와 시작 시각까지 판정
"""The partner of inv_cd, which is also the judge of the node.

Partner(side)      the partner's end of CLK and DATA, written against drive, line, level and other. It watches both wires all
                   the time, takes requests, gives ready and answers. When the node leaves the text it raises AssertionError;
                   the message begins with the statement of section 11 that was broken.
Talk(partner, pc)  the computer behind the node: it sends commands and judges the reports, their times, and the time at which
                   each request starts.

Times are whole picoseconds inside; arguments are in us or ns, as the text gives them. A limit that ends a wait counts from
the last change on the wires or the last byte. The time of a report is the one at which it reaches the computer."""
from collections import deque, namedtuple

import cocotb
from cocotb.triggers import Event, First, Timer
from cocotb.utils import get_sim_time

NS, US = 1000, 1_000_000                    # in ps
NEVER = 1 << 60

# sections 2, 5 and 8, in ns: from, to, and the statement that a time outside of it breaks
LOW, PERIOD, SETUP, RELEASE = (1150, 1350, "R3"), (2400, 2600, "R3"), (525, 725, "R4"), (525, 725, "R8")
HOLD, FIRST_LOW, FIRST_PERIOD = (39_000, 41_000, "R19"), (2400, 2600, "R20"), (3650, 3850, "R20")

LINK = 60 * US                              # a byte needs at most so long from the node's program to pc.got (BENCH.md)
BYTE = 10 * US                              # and up to so long from pc.out into the node: one transfer of the link
START = 501 * US                            # section 9: 500, and 1 for the doubt about the moment of power-up
STUCK = 2000 * US                           # no byte taken, no wire changed: the node does not take its command
LINE = "R23", "200 us after the last rise and 50 us of high DATA have to pass before a request"


def now():
    return round(get_sim_time("ps"))


# ---- frames (sections 3 and 4)
def mixed(start, data):
    """The payload as sent. The same steps take the mixing away again."""
    stage = [start >> k & 1 for k in range(7)]              # stage[0] is stage 1 of the text, stage[6] stage 7
    out = []
    for byte in data:
        sent = 0
        for k in range(8):
            sent |= (byte >> k & 1 ^ stage[6]) << k
            stage = [stage[6] ^ stage[3]] + stage[:6]
        out.append(sent)
    return out


def xor(data):
    x = 0
    for byte in data:
        x ^= byte
    return x


def frame(hdr, data, length=None, check=0):
    """The bytes of a frame on the wire. For wrong frames: `length` stands in the place of LEN, `check` is xored into CHK."""
    body = [hdr, len(data) if length is None else length] + mixed(hdr & 0x7F, data)
    return body + [xor(body) ^ check]


def bits(data, flip=()):
    """The bits of the bytes in wire order, 9 for each. The bytes whose numbers are in `flip` get a wrong parity bit."""
    out = []
    for n, byte in enumerate(data):
        eight = [byte >> k & 1 for k in range(8)]
        out += eight + [sum(eight) + (n in flip) & 1]
    return out


def values(seen):
    """The bytes of a list of bits, without their parity bits."""
    return [sum(b << k for k, b in enumerate(seen[i:i + 8])) for i in range(0, len(seen), 9)]


def show(seen):
    """Bits as the text writes them: data bits 0 to 7, a space, parity."""
    return "".join(map(str, seen[:8])) + " " + "".join(map(str, seen[8:]))


Change = namedtuple("Change", "t pin level free")           # free: from when on a request was allowed, just before it


class Partner:
    """last: the last rise of the last frame (R of a request, S of an answer); begun: the first change of the last request;
    accepts: whether a correct partner accepts that request; turn: the statement that a change out of turn breaks, and why."""

    def __init__(self, side, clk=0, data=1, up=None, poll=500, outputs=()):
        self.side, self.clk, self.data = side, clk, data
        self.up = now() if up is None else up               # when the node was powered up
        self.level = {clk: 1, data: 1}                      # the two wires
        self.rise = {clk: -NEVER, data: -NEVER}             # their last rises
        self.node = None                                    # what the node drives on DATA
        self.changes = deque()                              # what the node did and nobody has looked at yet
        self.broken, self.news = None, Event()
        self.last, self.begun, self.accepts = self.up, None, False
        self.turn = LINE
        self.tasks = [cocotb.start_soon(c) for c in (self._watch(clk), self._watch(data), self._drives(poll, outputs))]

    # ---- the watch
    async def _watch(self, pin):
        if self.side.level(pin) == 0:
            self._break("R1", f"{'CLK' if pin == self.clk else 'DATA'} is low at the start, both wires have to rest high", now())
        while True:
            await self.side.line(pin).value_change
            t = now()
            await Timer(1, "step")                          # everything that changes at this moment has settled
            try:
                level = self.side.level(pin)
            except ValueError:
                self._break("R2", "both sides drive DATA, with different levels", t)
                continue
            if level != self.level[pin]:
                free, self.level[pin] = self.free(), level
                if level:
                    self.rise[pin] = t
                if pin == self.clk:
                    self._add(Change(t, pin, level, free))
                self._look(t, free)

    async def _drives(self, poll, outputs):
        """Looks at what the node drives, also when the wire does not show it: every `poll` ns and at each change of the handles
        in `outputs`."""
        while True:
            await First(Timer(poll, "ns"), *(handle.value_change for handle in outputs))
            t = now()
            await Timer(1, "step")
            self._look(t, self.free())

    def _look(self, t, free):
        """What the node drives at this moment."""
        if self.side.other(self.clk) is None:
            self._break("R1", "the node does not drive CLK, which it has to hold high or low all the time", t)
        drives = self.side.other(self.data)
        if drives == 1:
            self._break("R2", "the node drives DATA high", t)
        if drives != self.node:
            self.node = drives
            self._add(Change(t, self.data, 1 if drives is None else drives, free))

    def _add(self, change):
        self.changes.append(change)
        self.news.set()

    def _break(self, rule, text, t):
        self.broken = self.broken or f"{rule}: {text} (at {t / US:.3f} us)"
        self.news.set()

    def free(self):
        """From when on the line is free if nothing changes any more (section 9)."""
        if not (self.level[self.clk] and self.level[self.data]):
            return NEVER
        return max(self.rise[self.clk] + 200 * US, self.rise[self.data] + 50 * US, self.up + 200 * US)

    # ---- waiting
    def fail(self, rule, text, t=None):
        self.drive(None)
        raise AssertionError(f"{rule}: {text} (at {(now() if t is None else t) / US:.3f} us)")

    def _check(self):
        if self.broken:
            self.drive(None)
            raise AssertionError(self.broken)

    async def at(self, t):
        """Waits up to the time t."""
        self._check()
        while now() < t:
            self.news.clear()
            await First(self.news.wait(), Timer(t - now(), "ps"))
            self._check()

    async def _next(self, until):
        """The next change that the node makes, or None if it makes none up to the time `until`."""
        self._check()
        while not self.changes:
            if now() > until:
                return None
            self.news.clear()
            await First(self.news.wait(), Timer(until + NS - now(), "ps"))
            self._check()
        return self.changes.popleft() if self.changes[0].t <= until else None

    async def _pull(self, after):
        """Pulls DATA low `after` us behind the last rise; up to then the node may not touch a wire."""
        D = self.last + round(after * US)
        assert now() <= D, "error in the test: it is too late for this ready"
        await self.quiet(D)
        self.drive(0)
        return D

    async def quiet(self, until):
        """Waits up to the time `until`; the node may not touch a wire."""
        await self.at(until)
        if self.changes and self.changes[0].t <= until:
            self._stray(self.changes[0])

    async def pause(self, us):
        """Lets time pass. A request may start in it, but not before the line is free."""
        await self.at(now() + us * US)
        if self.changes and self.changes[0].t < self.changes[0].free:
            self._stray(self.changes[0])

    def _stray(self, change):
        wire, since = "CLK" if change.pin == self.clk else "DATA", (change.t - self.last) / US
        if change.t < self.up + 200 * US:
            self.fail("R1", f"the node changes {wire} in the first 200 us after power-up", change.t)
        rule, why = self.turn
        ready = rule in ("R10", "R21") and (change.free == NEVER or since < 150)        # it may be the clock after a ready
        pulse = rule in ("R11", "R13") and since < 20                                   # it may be one pulse too many
        if rule in ("R10", "R11", "R13", "R21") and (change.pin == self.data or not (ready or pulse)):
            rule, why = LINE
        self.fail(rule, f"the node changes {wire} {since:.2f} us after the last rise: {why}", change.t)

    # ---- frames
    def drive(self, bit):
        """DATA low for 0; released for 1 and None."""
        self.side.drive(self.data, 0 if bit == 0 else None)

    async def _pulse(self, what, before, period, low, data, since="the fall before", missing=None):
        """One pulse of CLK: its fall, its rise, and the changes of DATA ahead of the fall. `before`: the time of `since`;
        `missing`: the statement for a pulse that does not come, if it is not the one of `period`."""
        moved = []
        while (c := await self._next(before + period[1] * NS)) and c.pin == self.data:
            moved.append(c)
        if not c:
            self.fail(missing or period[2], f"{what}: no fall of CLK up to {period[1]} ns after {since}")
        fall = c.t
        if fall < before + period[0] * NS:
            self.fail(period[2], f"{what}: CLK falls {(fall - before) / NS:.0f} ns after {since}, "
                                 f"{period[0]} to {period[1]} are allowed", fall)
        c = await self._next(fall + low[1] * NS)
        if not c:
            self.fail(low[2], f"{what}: CLK stays low for more than {low[1]} ns")
        if c.pin == self.data:
            self.fail(data, f"{what}: the node changes DATA while CLK is low", c.t)
        if c.t < fall + low[0] * NS:
            self.fail(low[2], f"{what}: CLK is low for {(c.t - fall) / NS:.0f} ns, {low[0]} to {low[1]} are allowed", c.t)
        return fall, c.t, moved

    async def request(self, want, fault=0, latest=lambda: (NEVER, ""), early=""):
        """Takes a request that has to carry the bits `want`, with the fault of section 8 or none (0). latest() gives the time
        up to which it has to start, as far as that is known at the moment, and what is wrong if it does not."""
        while not (first := await self._next(min(latest()[0], now() + 20 * US))):
            if now() > latest()[0]:
                self.fail("R24", latest()[1])
        if first.t < first.free:
            self._stray(first)
        self.changes.appendleft(first)
        n, level, seen, falls, rises = len(want), 1, [], [], []
        for i in range(n):
            what = f"request pulse {i + 1} of {n}"
            period = FIRST_PERIOD if fault == 3 and i == 1 else PERIOD if i else (0, *SETUP[1:])
            low = FIRST_LOW if fault == 3 and i == 0 else HOLD if fault == 2 and i == n - 1 else LOW
            before, since = (falls[-1], "the fall before") if i else (first.t, "the first change of DATA")
            fall, rise, moved = await self._pulse(what, before, period, low, "R4", since)
            for c in moved:
                if not SETUP[0] * NS <= fall - c.t <= SETUP[1] * NS:
                    self.fail("R4", f"{what}: DATA changes {(fall - c.t) / NS:.0f} ns before the fall, "
                                    f"{SETUP[0]} to {SETUP[1]} are allowed", c.t)
            if len(moved) > 1:
                self.fail("R4", f"{what}: DATA changes {len(moved)} times ahead of one bit", moved[-1].t)
            level = moved[0].level if moved else level
            seen.append(level)
            falls.append(fall)
            rises.append(rise)
        self.last, self.begun = rise, first.t
        if not level:
            c = await self._next(rise + RELEASE[1] * NS)
            if not c:
                self.fail("R8", f"DATA is still low {RELEASE[1]} ns after the last rise of the request")
            if c.pin == self.clk:
                self.fail("R3", f"the request has more than its {n} clock pulses", c.t)
            if c.t < rise + RELEASE[0] * NS:
                self.fail("R8", f"DATA is released {(c.t - rise) / NS:.0f} ns after the last rise of the request, "
                                f"{RELEASE[0]} to {RELEASE[1]} are allowed", c.t)
        if c := await self._next(rise + 10 * US):           # the frame ends with 10 us of idle
            if c.pin == self.clk:
                self.fail("R3", f"the request has more than its {n} clock pulses", c.t)
            self.fail("R8", "the node changes DATA after the request", c.t)
        self._content(seen, want, fault, early)
        self.accepts = self._accepted(falls, rises, seen)
        self.turn = ("R21", "a faulty request never gets an answer clock, and the line is not free") if fault else \
                    ("R10", "there was no ready in time, so no clock may come, and the line is not free")

    def _content(self, seen, want, fault, early):
        """Compares a request with the one that the command asks for."""
        for i in range(0, len(want), 9):
            got, due = seen[i:i + 9], want[i:i + 9]
            if got != due:
                name = {0: "HDR", 9: "LEN", len(want) - 9: "CHK"}.get(i, f"PAYLOAD {i // 9 - 2}")
                rule = "R18" if fault == 1 and name == "CHK" else "R5" if got[:8] in (due[:8], due[7::-1]) else \
                       "R7" if name.startswith("PAYLOAD") else "R6"
                self.fail(early + rule, f"{name} of the request is {show(got)} on the wire, {show(due)} is due")

    @staticmethod
    def _accepted(falls, rises, seen):
        """Section 5: what a correct partner asks of a request before it gives ready."""
        data = values(seen)
        return (data[0] < 0x80 and data[1] <= 64 and len(falls) == 9 * (data[1] + 3)
                and not any(sum(seen[i:i + 9]) & 1 for i in range(0, len(seen), 9)) and xor(data) == 0
                and all(2400 * NS <= b - a <= 2600 * NS for a, b in zip(falls, falls[1:]))
                and all(b - a < 5 * US for a, b in zip(falls, rises)))

    async def answer(self, sent, ready=15, delay=500, end=None):
        """Gives ready `ready` us after R, then the bits `sent`, each one `delay` ns (a number, or a function that gives one)
        after a rise. The node has to clock as many pulses as the LEN in these bits asks for. `end`: what DATA does after S,
        as pairs (us after S, 0 or None); without it the partner releases DATA as it should. Returns S."""
        assert self.accepts, "error in the test: no correct partner gives ready to this request"
        delay = delay if callable(delay) else lambda d=delay: d
        length = values(sent[:18])[1]
        n, rule = (1 + 9 * (length + 3), "R11") if length <= 64 else (28, "R13")
        D = await self._pull(ready)
        first = await self._next(D + 20 * US)
        if not first:
            self.fail("R9", f"no turn pulse up to 20 us after the ready (which came {ready} us after R)")
        if first.pin == self.data:
            self.fail("R11", "the node pulls DATA low after the ready; it has to keep it released (section 6)", first.t)
        if first.t < D + 5 * US:
            self.fail("R9", f"the turn pulse comes {(first.t - D) / US:.2f} us after the ready, 5 to 20 are allowed", first.t)
        self.changes.appendleft(first)
        fall = first.t
        for i in range(n):
            what = f"answer pulse {i + 1} of {n}"
            period = (*PERIOD[:2], "R11") if i else (0, 0, "R11")
            fall, rise, moved = await self._pulse(what, fall, period, (*LOW[:2], "R11"), "R11", missing=rule)
            if moved:
                self.fail("R11", f"{what}: the node drives DATA in the answer; it has to keep it released (section 6)", moved[0].t)
            if i < n - 1:
                await self.at(rise + delay() * NS)
                self.drive(sent[i])
        self.last = rise
        self.turn = rule, f"the answer was over after its {n} clock pulses"
        for us, level in end or [(delay() / 1000, None)]:
            await self.quiet(rise + round(us * US))
            self.drive(level)
        await self.quiet(max(now(), rise + 10 * US))
        return rise

    async def pull(self, after, hold):
        """A ready at the wrong time or to the wrong request: DATA low `after` us behind R, for `hold` us. No clock may come.
        Returns the time at which DATA fell."""
        D = await self._pull(after)
        await self.quiet(D + round(hold * US))
        self.drive(None)
        return D


class Out(list):
    """pc.out, which also keeps in .at the time (ps) at which each byte left for the node."""

    def __init__(self):
        super().__init__()
        self.at = []

    def pop(self, *where):
        self.at.append(now())
        return super().pop(*where)


class Talk:
    def __init__(self, partner, pc):
        self.p, self.pc = partner, pc
        self.out = pc.out = Out()
        self.commands = deque()                             # announced and not yet judged: bytes, number of the last byte
        self.announced = self.seen = 0                      # bytes of all commands so far; bytes of the reports judged
        self.sent = self.done = 0                           # when the last command was sent, when the last report was complete
        self.early = ""                                     # "R24 or " while commands wait that a wrong node could mix up

    # ---- commands
    def expect(self, command):
        """Announces a command whose bytes the test puts into pc.out itself."""
        self.announced += len(command)
        self.commands.append((list(command), self.announced - 1))
        self.sent = now()

    def send(self, *commands):
        for command in commands:
            self.expect(command)
            self.out.extend(command)

    def _stuck(self):
        """Up to when something has to move, while the node has not yet taken all bytes of its command."""
        return max(self.sent, self.done, *self.out.at[-1:], *self.p.rise.values()) + STUCK

    async def taken(self):
        """Between a request and its ready: waits until the node has all bytes that were sent."""
        while self.out:
            if now() > self._stuck():
                self.p.fail("R24", f"the node does not take the last {len(self.out)} bytes from the computer")
            await self.p.quiet(now() + 5 * US)
        await self.p.at(self.out.at[-1] + BYTE)

    async def request(self, want=None):
        """The request of the next command, with all its times; `want`: its bits, if the text gives them. Returns the fault."""
        command, last = self.commands.popleft()
        fault = command[1] if command[0] == 2 else 0
        seed, _, *data = command[2:] if fault else command[1:]

        def latest():
            if len(self.out.at) <= last:
                return self._stuck(), f"the node does not take the last {last + 1 - len(self.out.at)} bytes of the command"
            return max(self.out.at[last] + BYTE, self.done, self.p.free()) + START, \
                "no request up to 500 us after the last of: last byte of the command, report before it, line free (section 9)"

        await self.p.request(want or bits(frame(seed, data, check=int(fault == 1))), fault, latest, self.early)
        if len(self.out.at) <= last or self.p.begun < self.out.at[last]:
            self.p.fail("R24", "the request starts before the node has the whole command (section 9)", self.p.begun)
        if self.p.begun < self.done - LINK:
            self.p.fail("R24", "the request starts before the report of the command before is handed over (section 9)", self.p.begun)
        return fault

    # ---- reports
    async def report(self, want, earliest, latest, rule):
        """The next report has to be `want`. Its first byte has to reach the computer between the two times, all of it within
        5 ms after that."""
        got, k, rule = self.pc.got, self.seen, self.early + rule
        while len(got) == k:
            if now() > latest:
                self.p.fail(rule, f"no report, {show_bytes(want)} is due")
            await self.p.pause(5)
        first = round(got.at[k] * US)
        end = first + 5000 * US
        while True:
            have = list(got[k:k + len(want)])
            if have != want[:len(have)]:
                self.p.fail(rule, f"the report is {show_bytes(have)}, {show_bytes(want)} is due", first)
            if first < earliest:
                self.p.fail(rule, f"the report comes {(earliest - first) / US:.1f} us too early (section 10)", first)
            if first > latest:
                self.p.fail(rule, f"the report comes {(first - latest) / US:.1f} us too late (section 10)", first)
            if len(have) == len(want):
                break
            if now() > end:
                self.p.fail(rule, f"the report is not complete 5 ms after its first byte: {show_bytes(have)}")
            await self.p.pause(5)
        self.seen += len(want)
        self.done = round(got.at[self.seen - 1] * US)
        if self.done > end:
            self.p.fail(rule, f"the report is complete {(self.done - end) / US:.1f} us later than 5 ms after its first byte", self.done)

    async def good(self, start, data, ready=15, delay=500, end=None, rule="R12"):
        """The partner answers the next request with `data`, mixed from `start` on, and the node reports it."""
        await self.request()
        S = await self.p.answer(bits(frame(0x80 | start, data)), ready, delay, end)
        await self.report([0, len(data), *data], S + 10 * US, S + 300 * US, rule)

    async def wrong(self, status, rule, sent, end=None, ready=15, delay=500):
        """The partner answers the next request with the wrong bits `sent` or with a wrong end; the node reports `status`."""
        await self.request()
        S = await self.p.answer(sent, ready, delay, end)
        await self.report([status], S + 5 * US, S + 300 * US, rule)

    async def unanswered(self, late=None):
        """The next request gets no ready, or one `late` us after R, which is after 120: no clock, and report 01 or 07."""
        fault = await self.request()
        R = self.p.last
        if late:
            self.p.turn = "R21" if fault else "R10", "a ready later than 120 us after R has to be ignored"
            await self.p.pull(late, 55)
        await self.report([7 if fault else 1], R + 100 * US, R + 400 * US, "R21" if fault else "R10")

    async def refused(self, ready, hold=55):
        """A wrong partner gives ready to a faulty request: no clock, and report 08."""
        assert await self.request() and not self.p.accepts, "error in the test: this request has no fault"
        D = await self.p.pull(ready, hold)
        await self.report([8], D, D + 300 * US, "R21")

    async def bad(self):
        """The next command is a bad one: report 09 after its last byte, whether the line is free or not, and nothing on the
        wires."""
        _, last = self.commands.popleft()
        self.p.turn = "R22", "a bad command changes no wire"
        while len(self.out.at) <= last:
            if len(self.pc.got) > self.seen:
                self.p.fail("R22", f"report {show_bytes(self.pc.got[self.seen:])} before the last byte of the bad command")
            if now() > self._stuck():
                self.p.fail("R22", f"the node does not take the last {last + 1 - len(self.out.at)} bytes of the bad command")
            await self.p.quiet(now() + 5 * US)
        came = self.out.at[last]
        await self.report([9], came, max(came + BYTE, self.done) + 300 * US, "R22")
        self.p.turn = LINE

    async def nothing(self, us, rule, why):
        """For so long the node may neither touch a wire nor report."""
        self.p.turn = rule, why
        await self.p.quiet(now() + us * US)
        if len(self.pc.got) > self.seen:
            self.p.fail(rule, f"report {show_bytes(self.pc.got[self.seen:])}, but {why}")
        self.p.turn = LINE

    async def finish(self, us=60):
        """After the last report: every command had its one report, and nothing more comes."""
        assert not self.commands, "error in the test: commands without a judgement"
        await self.nothing(us, "R24", "every command has had its report, and the node repeats nothing (section 7)")


def show_bytes(data):
    return " ".join(f"{b:02X}" for b in data)
