# inv_fd 버스의 상대 장치 모형: 전송과 컴퓨터의 명령을 만들고, 노드의 ND 파형과 보고를 spec.md 의 문장과 시각으로 판정
"""The partner of the protocol inv_fd and the judge of its node, written from spec.md alone against drive(pin, level or
None), line(pin), level(pin) and other(pin).

  p = Partner(side, pc, drives)              SEL, CK and PD go to rest, ND is watched from now on; drives: the signals
                                             behind other(pin), so that no change of what the node drives is missed
  await p.command(0x01, 0x23, 0x40, 0xF0)    the computer sends a command (or several) and gets the reports
  nd = await p.transfer(frame(0x23, data))   one transfer; nd: the eight bytes that ND carried
  await p.missing_end(...)                   a transfer in which SEL stays low
  await p.leave_answer()                     the answer behind the mark is not fetched
  await p.finish()                           every report has come, and nothing else comes

The partner keeps the values that the commands set, works out from them what each transfer must cause, and judges
  - every change of ND: it lies in a window of the text (both ends belong to it), and after the window the level is right,
  - every report: its bytes, its place in the order and its time at the computer,
  - what the node drives: nothing but ND, and ND only low.
When the node breaks the text, the call that sees it raises AssertionError. The message begins with the statement, R1 to
R22, or with the section if no statement covers the case. ValueError means that the test itself breaks the text."""
from collections import namedtuple

import cocotb
from cocotb.triggers import First, ReadOnly, Timer
from cocotb.utils import get_sim_time

NS, US = 1_000, 1_000_000                 # every time inside is a whole number of ps
WAY = 60                                  # us from the program to the computer: "up to 60 us" (BENCH.md)
STUCK = 1000                              # us without any movement of a command: the node does not take it
# Section 4.1 in ns. start: SEL fall to first CK rise; high, low: CK; data: CK rise to PD change; stop: last CK fall to
# SEL rise; rest: SEL rise to PD high
LIMITS = {"start": (5_000, 20_000), "high": (740, 860), "low": (740, 860), "data": (200, 400), "stop": (2_000, 20_000),
          "rest": (1_000, 2_000)}
USUAL = {"start": 8_000, "high": 800, "low": 800, "data": 300, "stop": 4_000, "rest": 1_500}
SHORTEST = {name: low for name, (low, high) in LIMITS.items()}
LONGEST = {name: high for name, (low, high) in LIMITS.items()}


def now():
    return round(get_sim_time("ps"))


def check(data):
    """Section 2: the check of the bytes 0 to 6."""
    return sum(data[:7]) % 255


def frame(address, payload):
    body = [address, *payload]
    if len(body) != 7:
        raise ValueError("a frame has six payload bytes")
    return body + [check(body)]


def wire_bits(data):
    """The bits of the bytes in their order on the wire. A text of 0 and 1 is already in this order."""
    if isinstance(data, str):
        return [int(c) for c in data if c in "01"]
    return [byte >> i & 1 for byte in data for i in range(8)]


def wire_bytes(bits):
    """The whole bytes in a list of wire bits."""
    return [sum(b << i for i, b in enumerate(bits[k:k + 8])) for k in range(0, len(bits) - 7, 8)]


def text(data):
    return " ".join(f"{b:02X}" for b in data) or "nothing"


def span(ps):
    return f"{ps / NS:.0f} ns" if abs(ps) < 2 * US else f"{ps / US:.2f} us"


# ND may change from t0 + lo to t0 + hi, t0 being the time of `edge`; then it has the level. rule: the statement that a
# change at a wrong time breaks; wrong: what to say if the level never comes; then: why ND is steady afterwards; once: ND
# goes to the level and stays there (a bit of an answer only has to be right at the end of its window)
Window = namedtuple("Window", "t0 lo hi level rule what edge wrong then once")


class Due:
    """A report that must come: complete lo to hi us after its cause t0. For a command, t0 is open (None) until its last
    byte, number `end` of all bytes, has left the computer and SEL is high."""

    def __init__(self, data, t0, lo, hi, rule, what, end=0):
        self.data, self.t0, self.lo, self.hi, self.rule, self.what = data, t0, lo, hi, rule, what
        self.end, self.have = end, 0


class Partner:
    def __init__(self, side, pc, drives, pins=(0, 1, 2, 3), sel=1):
        self.side, self.pc = side, pc
        self.SEL, self.CK, self.PD, self.ND = pins
        # the node's values as the commands have set them (sections 3 and 5: all 00 at power-up)
        self.values, self.answer = (0, 0, 0), [0] * 6
        self.setups = self.answers = 0                 # how often SETUP and ANSWER were accepted
        self.served = False                            # these answer bytes have served a request already
        self.refused = False                           # the last SETUP was refused, the values are older
        # ND
        self.changes, self.windows = [], []            # what ND did, what it may do
        self.level = self.goal = 1                     # ND now, and after the last window
        self.why = "section 6: at power-up the node releases ND"
        # reports
        self.due, self.seen, self.heard = [], 0, 0     # expected; bytes judged so far; time of the last whole report
        self.put, self.sent, self.part = 0, 0, []      # bytes given to the computer, bytes sent, a command not yet whole
        self.moved = self.awake = now()                # last movement of a command byte; the computer looks since then
        self.silent = self.blame = "R2" if sel else "section 6"   # who forbids an answer, and a report
        self.last = "power-up"
        # the transfer
        self.pending = self.sending = None             # the answer that the mark announces; the one on the wire
        self.nd, self.request = [], []                 # ND and PD at each CK fall of the last transfer
        self.low = not sel                             # SEL is low
        self.rise = self.fall = self.cause = now()
        self.edge = now(), "the start"
        side.drive(self.SEL, sel)
        side.drive(self.CK, 0)
        side.drive(self.PD, 1)
        self.task = cocotb.start_soon(self._watch(drives))
        if side.level(self.ND) != 1:
            self.fail(self.why)

    def stop(self):
        self.task.cancel()

    def fail(self, message):
        raise AssertionError(f"{message} [{now() / US:.2f} us]")

    # ------------------------------------------------------------------------------------------------ judging
    async def _watch(self, drives):
        """Notes each change of what the node does with ND, also where the wire does not show it: a high level on the released
        wire, or a low one under the answer of another node."""
        line, was = self.side.line(self.ND), (1, None)
        while True:
            await First(*[s.value_change for s in (line, *drives)])
            await ReadOnly()                           # what lasts no time does not count
            driven = self.side.other(self.ND)
            level = int(driven != 0) if str(line.value) in ("0", "1") else None
            if (level, driven) != was:
                was = level, driven
                self.changes.append((now(), level, driven))

    def look(self):
        """Judges everything that happened before now."""
        self._judge_nd(now())
        if self.side.other(self.ND) == 1:
            self.fail("R1: the node drives ND high")
        for pin in range(8):
            if pin != self.ND and self.side.other(pin) is not None:
                name = {self.SEL: "SEL", self.CK: "CK", self.PD: "PD"}.get(pin)
                self.fail(f"section 1: the node drives {name}, which is the partner's wire" if name else
                          f"section 1: the node drives P{pin}, which is not used")
        self._judge_reports(now())

    def _window(self, t0, lo, hi, level, rule, what, edge, wrong, then, once=True):
        self.windows.append(Window(t0, lo, hi, level, rule, what, edge, wrong, then, once))
        self.goal = level

    def _judge_nd(self, t):
        while True:
            w = self.windows[0] if self.windows else None
            when, level, driven = self.changes[0] if self.changes and self.changes[0][0] < t else (None, None, None)
            if driven == 1:
                self.fail(f"R1: the node drives ND high {span(when - self.edge[0])} after {self.edge[1]}")
            if when is not None and level is None:
                self.fail("section 1: ND has no defined level")
            if when is not None and w and w.t0 <= when < w.t0 + w.lo:
                self._wrong_time(w, when)
            if when is not None and (w is None or when < w.t0):
                self._moved(self.why, when, level)
            if when is not None and when <= w.t0 + w.hi:
                if w.once and level != w.level:
                    self._moved(w.then, when, level)
                self.level = level
                self.changes.pop(0)
            elif w and w.t0 + w.hi < t:
                if self.level != w.level:
                    if when is not None and level == w.level:
                        self._wrong_time(w, when)
                    self.fail(f"{w.wrong}: ND is still {'released' if self.level else 'low'} {span(w.hi)} after {w.edge}")
                self.why = w.then
                self.windows.pop(0)
            else:
                return

    def _moved(self, why, when, level):
        self.fail(f"{why}, but ND went {'high' if level else 'low'} {span(when - self.edge[0])} after {self.edge[1]}")

    def _wrong_time(self, w, when):
        self.fail(f"{w.rule}: {w.what} came {span(when - w.t0)} after {w.edge}, allowed are {span(w.lo)} to {span(w.hi)}")

    def _judge_reports(self, t):
        sent = self.put - len(self.pc.out)
        if sent != self.sent or self.low or self.awake is None:
            self.sent, self.moved = sent, t
        for d in self.due:
            if d.t0 is None and sent >= d.end and not self.low:
                d.t0 = self.cause = t
        got = self.pc.got
        while self.seen < len(got):
            # E1 for a frame with a right check: the node has not taken the bits that were on PD
            misread = "R3, " if got[self.seen] == 0xE1 and not (self.due and self.due[0].have) else ""
            if not self.due:
                self.fail(f"{misread}{self.blame}: the computer got {text(got[self.seen:])}, nothing is due after {self.last}")
            # Section 7.2: a command report may come before or after the reports of the transfers.
            d = self.due[0]
            other = next((o for o in self.due if bool(o.end) != bool(d.end)), None)
            if other and not d.have and d.data[0] != got[self.seen] == other.data[0]:
                self.due.remove(other)
                self.due.insert(0, other)
                d = other
            # the report of a transfer in the place of a command's: the last transfer must not cause it
            stray = self.silent if d.end and not d.have and got[self.seen] in (0x90, 0xA0, 0xE1, 0xE2, 0xE3, 0xE4) else ""
            if d.t0 is None and self.low:
                rule = "R21" if got[self.seen] == d.data[0] else self.silent
                self.fail(f"{rule}: the computer got {text(got[self.seen:])} while SEL is low; {d.what} has to wait for its rise")
            if d.t0 is None:
                self.fail(f"{stray or 'section 7.1'}: the computer got {text(got[self.seen:])} before {d.what} was sent as a "
                          "whole")
            if got[self.seen] != d.data[d.have]:
                self.fail(f"{misread if d.data[0] == 0x90 else ''}{stray or d.rule}: {text(d.data)} is due for {d.what}, "
                          f"the computer got {text(got[self.seen - d.have:][:len(d.data)])}")
            d.have += 1
            self.seen += 1
            if d.have == len(d.data):
                came = round(got.at[self.seen - 1] * US)
                if came < d.t0 + d.lo * US:
                    self.fail(f"{d.rule}: {text(d.data)} for {d.what} came {span(came - d.t0)} after its cause, not before "
                              f"{d.lo} us is right")
                if self.awake is not None and came > self._limit(d):
                    self._late(d, came)
                self.heard = came
                self.due.pop(0)
        if self.due and self.awake is not None:
            d = self.due[0]
            if d.t0 is not None and t > self._limit(d):
                self._late(d, None)
            if d.t0 is None and not self.low and t > self.moved + STUCK * US:
                self.fail(f"section 7.1: the node does not take {d.what}: {len(self.pc.out)} bytes wait at the computer, "
                          f"none moved for {STUCK} us")

    def _limit(self, d):
        """Section 7.2, last paragraph: the limit counts from the cause or from when the computer is awake; for commands in a
        row from the report before, if this is later. The test adds the way to the computer."""
        return max(d.t0, self.awake, self.heard if d.end else 0) + (d.hi + WAY) * US

    def _late(self, d, came):
        got = self.pc.got[self.seen - d.have:self.seen]
        self.fail(f"{d.rule}: {text(d.data)} for {d.what} " + (
            f"was complete {span(came - d.t0)} after its cause, limit {d.hi} us" if came else
            f"is not complete {d.hi} us after its cause, the computer got {text(got)}"))

    # ------------------------------------------------------------------------------------------------ waiting
    async def _until(self, t):
        """Waits until the time t and judges on the way. Returns at once if t is over."""
        while True:
            self.look()
            left = t - now()
            if left <= 0:
                return
            await Timer(min(left, 2 * US), "ps")

    async def wait(self, us):
        await self._until(now() + round(us * US))

    async def reports(self):
        """Waits for every report that is due. The limits of the reports end the wait."""
        while self.due:
            await self.wait(2)

    async def finish(self, quiet=200):
        """The end of a test: every report has come, ND is at rest, and nothing more comes for a while."""
        await self.reports()
        await self._until(max(self.cause + quiet * US, *[w.t0 + w.hi + 1 for w in self.windows], 0))
        if self.pending or self.low or self.part or self.level != 1:
            raise ValueError("the test ends in the middle of something")
        self.stop()

    # ------------------------------------------------------------------------------------------------ the computer
    async def command(self, *data):
        """The computer sends these bytes while SEL is high and gets the report of each command in them."""
        if self.pending:
            raise ValueError("a slow node reports too late to fetch the answer: use command_before_fetch")
        await self.reports()                           # section 7.2: the reports of a transfer come first
        self._send(data)
        await self.reports()

    async def command_before_fetch(self, *data):
        """Commands behind an own request whose answer is not fetched yet. True: their reports came early enough for the
        fetch. False: this node is too slow for it (the text allows that), and the answer was left."""
        await self.reports()
        self._send(data)
        while self.due and now() < self.rise + 890 * US:
            await self.wait(2)
        if not self.due:
            return True
        cocotb.log.warning("R20 is not checked here: the node reports too late for a command between a request and its fetch")
        await self.leave_answer()
        await self.reports()
        return False

    async def trickle(self, data, pauses):
        """Like command, but the computer waits the next of `pauses` (us) before each byte after the first."""
        await self.reports()
        for byte, pause in zip(data, [0, *pauses], strict=True):
            await self.wait(pause)
            self._send([byte])
        await self.reports()

    async def doze(self, us):
        """The computer moves no byte in either direction for so many us from now on."""
        await self.pc.lock.acquire()
        self.awake = None

        async def wake():
            await Timer(us, "us")
            self.awake = now()
            self.pc.lock.release()
        cocotb.start_soon(wake())

    def _send(self, data):
        for byte in data:
            self.pc.out.append(byte)
            self.put += 1
            self.part.append(byte)
            if len(self.part) == {1: 4, 2: 7}.get(self.part[0], 1):
                self._expect_command(self.part)
                self.part = []
            else:
                self.blame, self.last = "section 7.1", f"the unfinished command {text(self.part)}"

    def _expect_command(self, c):
        if c[0] == 1 and c[1] not in (0x00, 0xFF):
            self.values, self.setups, self.refused = tuple(c[1:]), self.setups + 1, False
            report, rule = [0x81], "section 7.1"
        elif c[0] == 2:
            self.answer, self.answers, self.served = list(c[1:]), self.answers + 1, False
            report, rule = [0x82], "section 7.1"
        else:
            report, rule, self.refused = [0xE5, c[0]], "R22", self.refused or c[0] == 1
        self.blame, self.last = rule, f"the command {text(c)}"
        self.due.append(Due(report, None, 0, 500, rule, self.last, self.put))

    # ------------------------------------------------------------------------------------------------ the bus
    async def transfer(self, data, clocks=64, gap=50, times=None, send=(), other=()):
        """One transfer with `data` on PD and any number of clocks that 200 us allow. SEL falls `gap` us after its last rise,
        or at once if this is over. times: changes of USUAL, a number of ns or a function that gives one for each clock.
        send: bytes that the computer sends from the SEL fall on (allowed if the transfer itself causes no report). other:
        the answer of another node, for which the last request was: its mark, these bytes and its release are on ND."""
        times = {**USUAL, **(times or {})}
        if send:
            await self.reports()
        if other:
            if self.pending or now() > self.rise + 40 * US:
                raise ValueError("this node answers, or the mark of the other one comes too late")
            await self._until(self.rise + 20 * US)
            self.side.drive(self.ND, 0)
        await self._select(gap)
        self._send(send)
        await self._clock(wire_bits(data), clocks, times, other=wire_bits(other))
        await self._until(now() + self._pick(times, "stop"))
        self._deselect(clocks)
        if send and any(d.end == 0 for d in self.due):
            raise ValueError("a command during a transfer that has reports of its own")
        await self._until(self.rise + self._pick(times, "rest"))
        self.side.drive(self.PD, 1)
        if other:
            await self._until(self.rise + 3700 * NS)
            self.side.drive(self.ND, None)
        return wire_bytes(self.nd)

    async def missing_end(self, data=(), clocks=0, gap=50, times=None, keep=500, late=(), send=()):
        """A transfer in which SEL stays low for `keep` us or longer. late: bytes that the partner clocks out when every
        node has given up the transfer. send: commands that the computer sends after the report E3, SEL being low."""
        times = {**USUAL, **(times or {})}
        await self._select(gap)
        await self._clock(wire_bits(data), clocks, times)
        if now() >= self.fall + 300 * US or keep < 500:
            raise ValueError("a missing end has no CK edge from 300 to 400 us after its SEL fall and lasts at least 500 us")
        self.why = "R16: ND stays released"
        if self.goal == 0:
            self._window(self.fall, 300 * US, 400 * US, 1, "R16", "the release of ND", "the SEL fall",
                         "R16: ND must be released by 400 us after the SEL fall", self.why)
        self.last, self.silent, self.blame = "a missing end", "R16", "R16"
        self.due.append(Due([0xE3], self.fall, 300, 900, "R16", self.last))
        self.sending = None
        await self._until(self.fall + 410 * US)
        await self._ignored(late, send, self.fall + keep * US, times)

    async def low_from_power_up(self, late=(), send=()):
        """For Partner(..., sel=0): SEL has been low since power-up, at least 50 us ago. Clocks and commands come, then SEL
        rises. No transfer lasts between 200 and 500 us, so this one, whenever it began, lasts longer."""
        self.why = "section 6: with SEL low at power-up the node waits and leaves ND released"
        await self._ignored(late, send, now() + 450 * US, USUAL)

    async def _ignored(self, late, send, end, times):
        """SEL is low and the node waits for its rise, which causes nothing."""
        if late:
            self.last += " and clocks that the node ignores"
            await self._clock(wire_bits(late), 8 * len(late), times, now() + 5 * US)
        if send:
            await self.reports()
            self._send(send)
            await self.wait(250)
        await self._until(max(end, now() + self._pick(times, "stop")))
        self._drive(self.SEL, 1, "the SEL rise")
        self.low, self.rise, self.cause = False, now(), now()
        await self._until(self.rise + self._pick(times, "rest"))
        self.side.drive(self.PD, 1)

    async def leave_answer(self, send=()):
        """The answer is not fetched: SEL stays high for 1200 us after the request. send: a command that the computer sends
        when it has the report of the request; its own report may come before or after E4."""
        if send:
            await self.reports()
            self._send(send)
        if not self.pending or now() > self.rise + 950 * US:
            raise ValueError("there is no answer to leave, or it is too late to say so")
        self.pending = None
        self._window(self.rise, 1000 * US, 1100 * US, 1, "R17", "the end of the mark", "the SEL rise of the request",
                     "R17: an answer that nobody fetches must be dropped", "R17: the dropped answer leaves ND released")
        self.last, self.silent, self.blame = "an answer that was not fetched", "R17", "R17"
        self.due.append(Due([0xE4], self.rise, 1000, 1600, "R17", self.last))
        await self._until(self.rise + 1200 * US)

    def _pick(self, times, name):
        value = times[name]() if callable(times[name]) else times[name]
        low, high = LIMITS[name]
        if not low <= value <= high:
            raise ValueError(f"{name} = {value} ns is not allowed for the partner")
        return round(value * NS)

    def _drive(self, pin, level, name):
        self.side.drive(pin, level)
        self.edge = now(), name

    async def _select(self, gap):
        while any(d.end for d in self.due):            # section 7.1: no transfer before the report of a command
            await self.wait(2)
        await self._until(self.rise + round(gap * US))
        pause = now() - self.rise
        if self.low or self.part or pause < 50 * US or self.pending and pause > 900 * US:
            raise ValueError(f"no transfer may start now, {span(pause)} after the last one")
        self._drive(self.SEL, 0, "the SEL fall")
        self.low, self.fall, self.data = True, now(), 1
        self.noted = self.values, self.answer
        self.sending, self.pending, self.nd, self.request = self.pending, None, [], []
        self.why = f"{self.silent}: ND stays released in a transfer without an answer"
        if self.sending:
            self.why = "R6: the mark stays until the first CK rise"
            data, values, chained = self.sending
            self.rule = ("R20" if values != (self.values[0], self.answer) else "R19" if not self.answers or self.served else
                         "R18" if chained else "R7")
            self.served = self.served or values[1] == self.answer

    async def _clock(self, bits, clocks, times, start=None, other=()):
        at = start or self.fall + self._pick(times, "start")
        if not clocks:
            await self._until(at)
        for i in range(clocks):
            await self._until(at)
            self._drive(self.CK, 1, f"CK rise {i + 1}")
            if self.sending and i <= 64:
                self._answer_window(at, i)
            await self._until(at + self._pick(times, "data"))
            if i < len(bits):                          # behind the last bit PD keeps its level
                self.data = bits[i]
                self.side.drive(self.PD, bits[i])
            if i < len(other):
                self.side.drive(self.ND, None if other[i] else 0)
            at += self._pick(times, "high")
            await self._until(at)
            self.nd.append(self.side.level(self.ND))
            self.request.append(self.data)
            self._drive(self.CK, 0, f"CK fall {i + 1}")
            at += self._pick(times, "low") if i + 1 < clocks else 0

    def _answer_window(self, at, i):
        data = self.sending[0]
        if i == 64:
            bit, what = 1, "the release of ND"
            wrong = "section 4.2: ND must be released after a 65th CK rise"
        else:
            bit, what = data[i // 8] >> i % 8 & 1, f"bit {i % 8} of byte {i // 8} of the answer"
            rule = "R7" if self.rule == "R19" and i // 8 in (0, 7) else self.rule     # R19 speaks of the bytes 1 to 6
            wrong = f"{rule}: {what} must be {bit}, the answer is {text(data)} (or it comes too late, R4)"
        then = {63: "R7: the last bit stays until the SEL rise", 64: "section 4.2: ND stays released after a 65th CK rise"
                }.get(i, f"R4: ND is steady after {what}")
        self._window(at, 200 * NS, 500 * NS, bit, "R4", what, f"CK rise {i + 1}", wrong, then, once=i == 64)

    def _deselect(self, clocks):
        """The SEL rise, and all that it must cause."""
        if now() > self.fall + 200 * US:
            raise ValueError("a transfer with an end lasts at most 200 us")
        data = wire_bytes(self.request[:64])
        self._drive(self.SEL, 1, "the SEL rise")
        t = self.rise = self.cause = now()
        self.low = False
        (own, group, mask), answer = self.noted
        sending, self.sending = self.sending, None
        self.last = f"a transfer with {clocks} clocks and PD {text(data)}"
        kind = 0
        if clocks != 64:
            self.silent = "R15"
            self.due.append(Due([0xE2, clocks], t, 0, 500, "R15", self.last))
        else:
            if sending:
                self.due.append(Due([0xA0], t, 0, 500, "R8", "a whole answer"))
                if wire_bytes(self.nd) != sending[0]:
                    self.fail(f"{self.rule}: the partner took {text(wire_bytes(self.nd))}, the answer is {text(sending[0])}")
            if data[7] != check(data):
                self.silent = "R14"
                self.due.append(Due([0xE1], t, 0, 500, "R14", self.last))
            else:
                kind, self.silent = self._class(data[0], own, group, mask)
                if self.refused:
                    self.silent = "R22, " + self.silent
                if kind:
                    rule = "R18" if kind == 1 and sending else self.silent
                    self.due.append(Due([0x90, kind, *data[:7]], t, 0, 500, rule, self.last))
        mark = "R18" if sending else "R5"
        self.blame, self.why = self.silent, f"{self.silent}: no mark follows {self.last}"
        if kind == 1:
            self.why = f"{mark}: the mark comes 6 us after the SEL rise or later"
        if sending and self.goal == 0:
            rule = "R7" if clocks == 64 else "section 4.2"
            self._window(t, 3 * US, 9 * US // 2, 1, rule, "the release of ND", "the SEL rise",
                         f"{rule}: ND must be released at the end of an answer transfer", self.why)
        if kind == 1:
            self._window(t, 6 * US, 40 * US, 0, mark, "the mark", "the SEL rise", f"{mark}: no mark after an own request",
                         "R6: the mark stays until the first CK rise")
            body = [own, *answer]
            self.pending = body + [check(body)], (own, answer), bool(sending)

    def _class(self, x, own, group, mask):
        """Section 3: the kind of a right request (0: no report) and the statement that says so."""
        fits = mask != 0 and x & mask == group & mask
        if x == 0x00:
            return 0, "R13" if self.setups else "R2"
        if x == 0xFF:
            return 3, "R9" if self.setups else "R2, R9"
        if x == own:
            return 1, "R12" if fits else "R5"
        if fits:
            return 2, "R10"
        return 0, "R2" if not self.setups else "R13" if mask else "R11, R13"
