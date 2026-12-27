# Stretto 의 상대 장치 모형: subject 를 보내고, 노드의 call 과 answer 와 컴퓨터가 받는 보고를 글의 한도로 확인함
"""The partner of Stretto on the four functions drive, line, level and other of the bench.

Subject says what the partner does after one call, and what the text demands of the node for it. Partner sends the subjects,
checks every change of A0 to A3 and looks at what the computer behind the node gets. The messages name the statements of
section 9 (R1 to R16). All times are in ns, if nothing else is said."""
from itertools import cycle

import cocotb
from cocotb.triggers import Event, ReadOnly, Timer
from cocotb.utils import get_sim_time

S = (0, 1, 2, 3)                            # S0 to S3 are on P0 to P3
A = (4, 5, 6, 7)                            # A0 to A3 are on P4 to P7
STEP = 1500
BEHIND = 11250                              # from a place to the note of the answer, 7.5 steps
EXACT = 80                                  # so far a note of the answer may be off
GIVE_UP = 250_000                           # from the call to the end of a frame without a subject
REST = 20_000                               # from the end of a frame to the next call, at least
CALL = 1_200_000                            # from the last event of section 5 to the call, at most
ON_ITS_WAY = 60_000                         # a byte needs this at most between the chip and the computer (BENCH.md)
RIGHT, WRONG, NONE = 0x4F, 0x58, 0x54       # the first byte of a report


def now():
    return round(get_sim_time("ns"))


async def until(time):
    if time > now():
        await Timer(time - now(), "ns")


def digits(data):
    """The digits of these bytes, the two highest bits of each byte first."""
    return [byte >> shift & 3 for byte in data for shift in (6, 4, 2, 0)]


def check(data):
    """The check byte of section 4."""
    k = 1
    for byte in data:
        k = (256 * k + byte) % 251
    return k


class Subject:
    """What the partner does after one call.

    items   one entry for each place with a change: a digit (a note) or a tuple of wires (a chord, or any change after a chord).
            No entry: no subject
    steps   the distances of the entries in places, 1 or 2, taken in turn. The last four notes are in a row, unless there is a
            chord
    off     how far the changes are off their places, -100 to 100, taken in turn. The first change is t0 and cannot be off
    spread  the same for the wires of a chord. On place 0 it is halved and moved, so that the first change is t0
    delay   from the call to t0, 5000 to 200000"""

    def __init__(self, items, steps=(1,), off=(0,), spread=(-100, 100), delay=20_000):
        self.items, self.delay = list(items), delay
        self.chord = next((i for i, item in enumerate(self.items) if isinstance(item, tuple)), None)
        self.notes = self.items[:self.chord]            # the digits of the notes that the node has to answer
        self.places, self.changes = [], []              # changes: (time after t0, wire)
        steps, off, wire, place = cycle(steps), cycle(off), 0, 0
        for i, item in enumerate(self.items):
            if i:
                place += 1 if self.chord is None and i > len(self.items) - 4 else next(steps)
            self.places.append(place)
            if isinstance(item, tuple) and len(item) > 1:
                offs = [each for each, _ in zip(cycle(spread), item)]
                if not i:
                    offs = [(each - min(offs)) // 2 for each in offs]
                self.changes += [(place * STEP + each, w) for each, w in zip(offs, item)]
            else:
                wire = item[0] if isinstance(item, tuple) else (wire + item) % 4
                self.changes.append((place * STEP + (next(off) if i else 0), wire))
        self.changes.sort(key=lambda change: change[0])
        n = len(self.notes)
        self.whole = self.chord is None and n % 4 == 0 and n >= 8
        data = [64 * a + 16 * b + 4 * c + d for a, b, c, d in zip(*[iter(self.notes)] * 4)]
        self.data, self.last = data[:-1], data[-1:]
        self.right = self.whole and self.last == [check(self.data)]
        self.rule = "R11" if not self.items else "R10" if self.chord is not None else "R9" if not self.whole else "R7" if self.right else "R8"

    def report(self):
        """What the computer gets."""
        return [RIGHT, len(self.data)] + self.data if self.right else [WRONG] if self.items else [NONE]

    def answer(self, own):
        """The answer to this subject with these own bytes of the command: (place, wire) for each note. Wire None: any wire."""
        n = len(self.notes)
        if self.whole:
            own = (own + [0] * n)[:len(self.data)]
            digit = digits(own + [check(self.data + own)])
        else:
            digit = digits(own + [0] * n)[:n]
            if self.chord is None:
                digit[max(n - 4, 0):] = [None] * min(n, 4)      # the last four may be anything
        wire, wanted = 0, []
        for place, s, o in zip(self.places, self.notes, digit):
            wire = None if o is None else (wire + (s ^ o)) % 4
            wanted.append((place, wire))
        return wanted


def message(data, last=None, **how):
    """The subject of these bytes with its check byte, or with another last byte."""
    return Subject(digits(data + [check(data) if last is None else last]), **how)


class Frame:
    """One command of the computer, and what has come of it."""

    def __init__(self, own, subject, before):
        self.own, self.subject, self.report = own, subject, subject.report()
        # so many bytes have gone to the node and have come back, when this command and its report are through
        self.sent = (before.sent if before else 0) + 1 + len(own)
        self.got = (before.got if before else 0) + len(self.report)
        self.call = self.t0 = self.last = self.end = None       # last: the last change of the subject
        self.heard = []                     # the answer: (time after t0, wire)


class Partner:
    """Meets the calls with the subjects that the test has planned, and checks what the node does.

    command(own, subject)   the computer sends this command, and the partner answers its call with this subject
    plan(own, subject)      the same, but the test itself sends the bytes that it returns, with send()
    await called()          waits for the next call, with its limit, and returns its frame
    await settle()          waits for the call, the frame and the report of each command so far, each with its limit
    await nothing(us)       in this time neither a call nor a byte may come
    await hold(us)          in this time the computer neither sends nor takes a byte"""

    def __init__(self, side, pc):
        self.side, self.pc = side, pc
        self.frames, self.calls, self.done = [], 0, 0           # so many frames have had their call, and their report
        self.put, self.sent_at = 0, []      # how many bytes the computer was given to send, and when each of them went
        self.put_at = self.free = now()     # when it was given the last ones, and when hold() let it go
        self.levels = [1] * 4               # of S0 to S3. The partner releases them until it changes them first
        self.changed, self.news = [], Event()                   # (time, wire): changes of A0 to A3 that wait for a check
        for i, pin in enumerate(A):
            assert side.level(pin) == 1, f"R1: A{i} is low before the first command"
            cocotb.start_soon(self._listen(i))
        for i in range(4):
            cocotb.start_soon(self._guard(i))
        for watch in (self._drivers(), self._sending(), self._run()):
            cocotb.start_soon(watch)

    # ---- the wires
    async def _listen(self, i):
        """Notes every change of an A wire."""
        level = 1
        while True:
            await self.side.line(A[i]).value_change
            time = now()
            await ReadOnly()                # what comes and goes in no time is no change
            if self.side.level(A[i]) != level:
                level = 1 - level
                self.changed.append((time, i))
                self.news.set()

    async def _guard(self, i):
        """When an S wire changes, it was the partner."""
        while True:
            await self.side.line(S[i]).value_change
            await ReadOnly()
            assert self.side.other(S[i]) is None, f"R1: the node drives S{i}"

    async def _drivers(self):
        """Looks all the time whether the node drives an S wire, because this cannot be seen if the wire has this level already."""
        while True:
            for i, pin in enumerate(S):
                assert self.side.other(pin) is None, f"R1: the node drives S{i}"
            await Timer(200, "ns")

    async def _run(self):
        """One frame after the other: the call, the subject and the answer."""
        while True:
            while not self.changed:
                self.news.clear()
                await self.news.wait()
            frame = self._call(*self.changed.pop(0))
            if not frame.subject.items:
                frame.last = frame.end = frame.call + GIVE_UP
                cocotb.start_soon(self._look(frame.end - 27_000))
                continue                    # the next change has to be a call, 20 us after this end or later
            frame.t0 = frame.call + frame.subject.delay
            frame.last = frame.t0 + frame.subject.changes[-1][0]
            frame.end = frame.t0 + frame.subject.places[-1] * STEP + BEHIND
            cocotb.start_soon(self._send(frame))
            await self._hear(frame)
            await until(frame.end + EXACT + 1)
            more = [f"A{wire} {(time - frame.t0) / 1000} us after t0" for time, wire in self.changed]
            assert not more, f"{frame.subject.rule}, R3: after the last note of the answer more wires change: {', '.join(more)}"

    def _call(self, time, wire):
        """Checks that this change is a call, and that it may come now. Returns its frame."""
        before = self.frames[self.calls - 1] if self.calls else None
        rule = "R2" if before else "R1, R2"
        if before:
            after = (time - before.end) / 1000
            assert time - before.end >= REST, f"{before.subject.rule}, R2: A{wire} changes at {after:+} us from the end of the frame; the next call comes at +20 us or later"
        assert self.calls < len(self.frames), f"{rule}: A{wire} changes without a command"
        frame = self.frames[self.calls]
        assert self.put - len(self.pc.out) >= frame.sent, f"{rule}: A{wire} changes before the computer has sent the whole command"
        assert wire == 0, f"R2, R3: A{wire} changes between two frames; the call is a change of A0"
        self.calls += 1
        frame.call = time
        return frame

    async def _send(self, frame):
        for time, wire in frame.subject.changes:
            await until(frame.t0 + time)
            self.levels[wire] = 1 - self.levels[wire]
            self.side.drive(S[wire], self.levels[wire])

    async def _hear(self, frame):
        """Checks the answer note by note: its time and its wire. Nothing else may change meanwhile."""
        rule = frame.subject.rule
        for k, (place, wire) in enumerate(frame.subject.answer(frame.own)):
            due = place * STEP + BEHIND
            await until(frame.t0 + due + EXACT + 1)
            if not self.changed:
                await Timer(500, "ns")      # to tell a late note from a missing one
            assert self.changed, f"{rule}, R3: note {k + 1} of the answer is missing, it is due {due / 1000} us after t0"
            time, got = self.changed.pop(0)
            time -= frame.t0
            assert abs(time - due) <= EXACT, f"{rule}, R3: A{got} changes {time / 1000} us after t0, note {k + 1} of the answer is due at {due / 1000} us"
            assert wire in (None, got), f"{rule}, R5, R6: note {k + 1} of the answer is on A{got} instead of A{wire}, own bytes {bytes(frame.own).hex(' ')}"
            frame.heard.append((time, got))

    # ---- the computer
    async def _sending(self):
        """Notes when each byte has left for the node."""
        while True:
            self.sent_at += [now()] * (self.put - len(self.pc.out) - len(self.sent_at))
            await Timer(1, "us")

    def _taken(self, n):
        """When the computer had taken n bytes in all."""
        return round(1000 * self.pc.got.at[n - 1]) if n else 0

    async def _look(self, time):
        """The computer pauses a little, so that it looks at the chip at this time. One look takes 22 to 25 us: a report that is there
        already comes before the 250 us are over, and is not hidden by the pace of the computer."""
        await until(time - 40_000)
        async with self.pc.lock:
            await until(time)
        self.free = now()                   # the report before may have had to wait for this pause

    def plan(self, own, subject):
        self.frames.append(Frame(own, subject, self.frames[-1] if self.frames else None))
        return [len(own)] + own

    def send(self, data):
        self.put += len(data)
        self.put_at = now()
        self.pc.out += data

    def command(self, own, subject):
        self.send(self.plan(own, subject))

    async def hold(self, us):
        async with self.pc.lock:
            await Timer(us, "us")
        self.free = now()

    async def settle(self):
        while self.done < len(self.frames):
            frame = await self.called()
            await until(frame.end)
            await self._reported(frame)
            self.done += 1

    async def called(self):
        """The limit of the call counts from the last event: a byte of the command has gone to the node, the frame before has
        ended, or the computer has taken the last byte of the report before."""
        frame, before = self.frames[self.done], self.frames[self.done - 1] if self.done else None
        while True:
            events = [self.put_at, self.free] + self.sent_at[:frame.sent][-1:]
            if before:
                events += [before.end, self._taken(before.got)]
            waited = (now() if frame.call is None else frame.call) - max(events)
            sent = min(len(self.sent_at), frame.sent) - frame.sent + len(frame.own) + 1
            assert waited <= CALL + ON_ITS_WAY, f"R2, R14: no call for {waited / 1000} us after {sent} of {len(frame.own) + 1} bytes of the command, the frame before and its report"
            if frame.call is not None:
                return frame
            await Timer(2, "us")

    async def _reported(self, frame):
        """Waits for the report and checks its bytes and their times. If the computer is late, the limit counts that much later."""
        rule, first = frame.subject.rule, frame.got - len(frame.report)
        while True:
            got = self.pc.got[first:frame.got]
            assert got == frame.report[:len(got)], f"{rule}, R14: the computer gets {bytes(got).hex(' ')} instead of {bytes(frame.report).hex(' ')}"
            limit = max(frame.end, self.free, self._taken(first)) + 200_000 + 10_000 * len(frame.report) + ON_ITS_WAY
            time = self._taken(frame.got) if len(got) == len(frame.report) else now()
            assert time <= limit, f"{rule}, R14: {len(got)} of {len(frame.report)} bytes of the report have come {(time - frame.end) / 1000} us after the end of the frame"
            if got:
                early = (frame.last - self._taken(first + 1)) / 1000
                assert early <= 0, f"{rule}, R14: the report comes {early} us before {'the last change of the subject' if frame.subject.items else '250 us after the call'}"
            if len(got) == len(frame.report):
                return
            await Timer(2, "us")

    async def nothing(self, us):
        """A change of an A wire fails in _run."""
        await Timer(us, "us")
        wanted = self.frames[self.done - 1].got if self.done else 0
        more = self.pc.got[wanted:]
        assert not more, f"R2, R14: the computer gets {bytes(more).hex(' ')} without a command"
