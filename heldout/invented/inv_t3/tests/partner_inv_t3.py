# 상대 장치 모형(inv_t3, SlotCall): 요청을 판정해 부르고 응답하며, 노드가 본문을 지키는지 시각의 한계까지 보는 심판
"""The partner of SlotCall, and the judge of the node that it talks to.

  p = Partner(side, pc)     side: drive, line, level and other; pc: the computer behind the node. It works from then on.
  p.send(data)              the computer gives the command 53, n, data;  p.say(...) gives bare bytes
  p.answers.append(data)    what the partner's application answers to the next new data frame
  p.plans.append(Plan(...)) how the next correct request is treated: when the call comes, what noise does to the answer
  await p.done()            until every command has ended and every report has come
  await p.rest(us)          lets time go by
  async with p.hold():      the computer does not read, and sends nothing
  await p.rush()            the computer sends what it has as fast as the chip takes it
  p.log, p.delivered        the frames as they were on the wires; what the application was given
  p.reports(), p.alarms()   the bytes of all complete reports but 4C, which may come between any two others; the number of 4C

The first statement that the node breaks ends p.done() and p.rest() with an AssertionError that names it: R1 to R22 of
section 11, or the section where the statement has no number. Every time in here is a whole number of ns. All limits are
those of the text, both ends allowed; a limit that ends a wait counts from the last change on the wires or the last byte."""
import heapq
from collections import deque, namedtuple

import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time

CLK, FRM, DO, DI = 0, 1, 2, 3           # the wires in the order of section 2, from P0 on
NAME = ("CLK", "FRM", "DO", "DI")
US = 1000
NEVER = -10 ** 12
LINK = 60 * US                          # a byte needs up to 60 us from the node to pc.got (BENCH.md)
RESET, MISSED = 0x40, 0x20              # bits Z and M of CTL


def now():
    return round(get_sim_time("ns"))


def text(data):
    return " ".join(f"{b:02X}" for b in data) or "nothing"


def check(data):
    """Section 6."""
    reg = 0xFFF
    for byte in data:
        for i in range(8):
            t = (reg >> 11) ^ (byte >> i & 1)
            reg = reg << 1 & 0xFFF
            if t:
                reg ^= 0x86D
    return reg


def frame(ctl, payload=()):
    """Section 5."""
    body = [ctl, len(payload), *payload]
    return body + [check(body) >> 8, check(body) & 0xFF]


def verdict(request, answer):
    """What the node must find when it reads this answer (section 7): the cause (0: good), the slots that it clocks, the
    statement and the reason."""
    if answer[1] > 64:
        return 3, 2, "R14", f"LEN {answer[1]} is above 64"
    slots = answer[1] + 4
    seen = (answer + [0xFF] * 68)[:slots]                   # after its last bit the partner leaves DI high
    if seen[-2] << 8 | seen[-1] != check(seen[:-2]):
        return 2, slots, "R10", "its check is wrong"
    differs = answer[0] ^ request[0]
    if differs & 0xC0:
        return 3, slots, "R15", "its S or Z differs from the request"
    if differs & 0x1F:
        return 3, slots, "section 7 (Judging, 3)", "bits 4 to 0 of its CTL are not zero"
    if request[0] & RESET and answer[1]:
        return 3, slots, "section 7 (Judging, 3)", f"a reset response with LEN {answer[1]}"
    return 0, slots, "R16", "it is good"


# ---- what can happen to an answer on its way: functions for Plan(wire=...)
def flip(slot, mask):
    """Noise changes these bits of one slot; the check does not fit any more."""
    return lambda data: [b ^ (mask if k == slot else 0) for k, b in enumerate(data)]


def ctl(mask):
    """These bits of CTL are the wrong way round, and the check fits."""
    return lambda data: frame(data[0] ^ mask, data[2:-2])


def body(payload):
    """Another payload, and the check fits."""
    return lambda data: frame(data[0], payload)


def length(n):
    """LEN is n; nothing else changes."""
    return lambda data: [data[0], n, *data[2:]]


class Plan:
    """What the partner does with one correct request. Without arguments it keeps to the text.

    call    the call comes so many us after the FRM rise (the text: 5 to 100); None: it does not call
    wire    a function that changes the answer on its way
    di      ns from a CLK fall to the new bit on DI (200 to 500)
    free    ns from the FRM rise to the release of DI (200 to 1000)
    narrow  DI has the bit only from 500 ns after the CLK fall to 120 ns after the CLK rise, and the other level elsewhere
    noise   DI moves during the request, with a pulse of 4.0 between the slots; the node ignores DI then
    note    the partner has missed the node's sign before it builds this answer
    bump    no call, and a pulse of 4.0 on DI that the FRM fall of the next attempt cuts; if that comes too late for it, the
            pulse lasts 9.0, and if it comes too early, there is none. So it never counts as a sign, and never as a call"""

    def __init__(self, call=10, wire=None, di=350, free=600, narrow=False, noise=False, note=False, bump=False):
        assert call is None or 5 <= call <= 118.98 or call > 121, "the text leaves open what the node does with this call"
        self.call, self.wire, self.di, self.free = None if bump else call, wire, di, free
        self.narrow, self.noise, self.note, self.bump = narrow, noise, note, bump


class Out(list):
    """pc.out that notes when the computer takes a byte out to send it; the node has it 5 to 6 us later."""

    def __init__(self):
        super().__init__()
        self.at = []

    def pop(self, i=-1):
        self.at.append(now())
        return super().pop(i)


Want = namedtuple("Want", "data lo hi rule why")            # a report that must come; its cause lies between lo and hi
Command = namedtuple("Command", "data last")                # last: number of its last byte in the stream


class Desk:
    """The computer's side of the judge: which commands the node has got, and which reports must come when (section 9)."""

    def __init__(self, pc, fault):
        self.pc, self.fault = pc, fault
        pc.out = self.out = Out()
        self.said, self.part = 0, []                        # bytes in the stream; the command that is not complete yet
        self.good, self.bad = deque(), deque()              # commands for the wires; last bytes of the bad commands
        self.want, self.miss = deque(), deque()             # reports to come; windows of 4C: [earliest, latest, must it come]
        self.seen, self.hint = 0, ""                        # bytes of pc.got that are judged; what happened last
        self.told, self.alarms = [], 0                      # the reports so far, without 4C; how many 4C
        self.held, self.free, self.given = False, NEVER, now()      # does the test hold the link; when it let go; last say()
        self.pauses = []                                    # when the computer did not read: [from, until]
        self.running, self.ended = False, (NEVER, NEVER)    # is an exchange running; the end of the last: earliest, latest
        self.odd = False                                    # was the last command a bad one

    def say(self, data):
        for byte in data:
            self.out.append(byte)
            self.part.append(byte)
            p = self.part
            if p[0] != 0x53:
                self.bad.append(self.said)
                self.part = []
            elif len(p) > 1 and len(p) == p[1] + 2:
                if p[1] > 64:
                    self.bad.append(self.said)
                else:
                    self.good.append(Command(p[2:], self.said))
                self.part = []
            self.said += 1
        self.given = now()

    def came(self, k):
        """When the computer began to send byte k; None if it has not."""
        return self.out.at[k] if k < len(self.out.at) else None

    def last(self):
        return round(self.pc.got.at[-1] * US) if self.pc.got.at else NEVER

    def waits(self, before):
        """Is a report on its way that belongs in front of the command whose last byte is this one?"""
        return bool(self.want or self.miss or self.bad and self.bad[0] < before)

    def busy(self):
        return bool(self.good or self.bad or self.want or any(m[2] for m in self.miss))

    def hold(self, on):
        self.held = on
        if on:
            self.pauses.append([now(), NEVER])
        else:
            self.pauses[-1][1] = self.free = now()

    def exchange(self, lo=None, hi=None):
        """An exchange begins, or it has ended between lo and hi."""
        self.running = lo is None
        self.ended = self.ended if lo is None else (lo, hi)

    def look(self, t):
        # a bad command has its turn after the commands before it and their exchanges
        while self.bad and self.came(self.bad[0]) is not None and not self.running and \
                not (self.good and self.good[0].last < self.bad[0]):
            t0, self.odd = self.came(self.bad.popleft()), True
            self.want.append(Want([0x42], max(t0, self.ended[0]), max(t0 + 7 * US, self.ended[1]), "R17", "a bad command"))
        got = self.pc.got
        while self.seen < len(got):
            k, size = self.seen, 2 if got[self.seen] in (0x46, 0x52) else 1
            if got[k] == 0x52 and len(got) > k + 1:
                size += got[k + 1]
            if len(got) < k + size and self.want:
                break
            size = min(size, len(got) - k)                  # nothing is due: its first byte is one too many
            self.seen += size
            self._report(list(got[k:k + size]), round(got.at[k] * US), round(got.at[k + size - 1] * US))
        if self.held:
            return
        while self.miss and not self.miss[0][2] and t > self._end(self.miss[0][1]):
            self.miss.popleft()                             # it could have come and did not have to
        if self.want and t > self._end(self.want[0].hi):
            w = self.want[0]
            self.fault(f"{w.rule}: the report {text(w.data)} ({w.why}) has not arrived completely 1000 after its cause; "
                       f"the computer has {text(got[self.seen:]) if self.seen < len(got) else 'nothing'} of it")
        elif self.miss and t > self._end(self.miss[0][1]):
            self.fault("R19: no 4C came although the node's timer for the partner's sign has passed 3600")

    def _end(self, hi):
        """The 1000 after a cause, which wait while the computer does not read, and the way to the computer."""
        return hi + 1000 * US + LINK + sum(max(0, t1 - max(t0, hi)) for t0, t1 in self.pauses)

    def _report(self, data, t0, t1):
        if data == [0x4C]:
            if not self.miss or t0 < self.miss[0][0]:
                self.fault("R19: 4C came, but the node's timer for the partner's sign is not at 3400 (it reports once, "
                           "advances only while FRM is high, and returns to zero at a sign and at a good response)")
            else:
                self.miss.popleft()
                self.alarms += 1
            return
        self.told += data
        name = {0x42: "R17", 0x46: "R12", 0x4D: "R20", 0x52: "R16"}.get(data[0], "section 9")
        if not self.want:
            return self.fault(f"{name}: the computer got {text(data)}, but no report is due{self.hint}")
        w = self.want.popleft()
        if data != w.data:
            self.fault(f"{w.rule}: the computer got {text(data)}, the text wants {text(w.data)} ({w.why})")
        elif t0 < w.lo:
            self.fault(f"{w.rule}: the report {text(data)} came {(w.lo - t0) / US:.1f} us before its cause ({w.why})")
        elif t1 > self._end(w.hi):
            self.fault(f"{w.rule}: the report {text(data)} was complete {(t1 - w.hi) / US:.0f} us after its cause, limit 1000")


class Frame:
    """The frame that is on the wires, as the judge follows it."""

    def __init__(self, t, request, slots):
        self.t0, self.request, self.slots = t, request, slots
        self.falls = self.rises = 0
        self.fell = self.rose = t                           # the last edges of CLK
        self.moved, self.bits = False, []                   # has DO moved since the last CLK fall; the bits on DO
        self.hint = "" if request or slots == 2 else ", so the node has read another LEN on DI (section 3)"


class Exchange:
    """The command that is running, as the judge follows it."""

    def __init__(self, data):
        self.data, self.reset, self.bytes, self.tries = data, False, None, 0


class Heard:
    """A request as the partner hears it."""

    def __init__(self, t):
        self.bits, self.falls, self.t, self.wrong = [], 0, t, None      # t: last edge of CLK

    def bytes(self):
        return [int("".join(map(str, self.bits[k:k + 8])), 2) for k in range(0, len(self.bits) - 7, 8)]


class Hold:
    """The computer does not read inside this block, and nothing moves on its link."""

    def __init__(self, partner):
        self.lock, self.desk = partner.pc.lock, partner.desk

    async def __aenter__(self):
        await self.lock.acquire()
        self.desk.hold(True)

    async def __aexit__(self, *_):
        self.desk.hold(False)
        self.lock.release()


class Partner:
    """sign: width of the partner's signs in us, "usual" (4.0) or None (it makes none). up: the node has been running for so
    many us already. judge=False: only the partner, without the judge."""

    def __init__(self, side, pc=None, sign="usual", up=50, judge=True):
        t = now()
        self.side, self.pc, self.sign = side, pc, sign
        self.answers, self.plans, self.usual = deque(), deque(), Plan
        self.pick = lambda lo, middle, hi: middle           # how the partner chooses its own times (us)
        self.log, self.delivered, self.silent, self.faults = [], [], [], []
        self.agenda, self.count, self.limits, self.lv = [], 0, {}, [1, 1, 1]
        self.frm_rose = self.frm_fell = NEVER
        self.lows = 0                                       # FRM-low time so far
        # the partner: section 7 (Partner rules) and section 8
        self.mode, self.heard, self.calling, self.plan, self.wire, self.k = None, None, None, None, None, 0
        self.s_known, self.stored, self.note = None, None, False
        self.t_up, self.own, self.heard_sign, self.low = t, NEVER, NEVER, None
        self.clock = [t, 0]                                 # its timer for the node's sign: last zero, FRM-low time since
        # the judge: what the text lets the node do next
        self.judging = judge and pc is not None
        self.desk = Desk(pc, self.fault) if pc is not None else None
        self.power = (t - (up + 5) * US, t - (up - 1) * US)     # the start of the node's program lies between these
        self.frame = self.run = self.called = self.next = None
        self.in_step, self.s, self.after = False, 0, "power-up"
        self.sign0 = self.sign1 = NEVER                     # start and end of the node's last sign
        self.period, self.gap = 1000 * US, 270 * US         # its last distances: two signs; FRM rise to the attempt after no call
        self.miss = [*self.power, 0, 0, None]               # its timer for our sign: earliest and latest zero, FRM-low time, state, window
        self.lead = 22 * US                                 # from letting go of the link to the arrival of a byte
        self._idle()
        self._at(t + 5 * US, self._tick)
        self._plan_sign()
        self.task = cocotb.start_soon(self._loop())

    # ---- for the tests
    def say(self, *data):
        self.desk.say(data)

    def send(self, data):
        self.desk.say([0x53, len(data), *data])

    def pulse(self, us):
        """A low pulse on DI, at the next step of the partner."""
        self._at(now(), lambda: self._pulse(round(us * US)))

    def reports(self):
        return self.desk.told

    def alarms(self):
        return self.desk.alarms

    def high(self):
        """How long FRM has been high since the partner began, in ns; asked while it is high."""
        return now() - self.t_up - self.lows

    def broken(self):
        if self.faults:
            raise AssertionError(self.faults[0])

    async def until(self, ready):
        """Waits for ready(). It ends at the latest when the judge's own limits do."""
        while not self.faults and not ready():
            await Timer(5, "us")
        self.broken()

    async def rest(self, us):
        end = now() + round(us * US)
        await self.until(lambda: now() >= end)

    async def done(self):
        await self.until(lambda: not (self.run or self.frame or self.desk.busy()))

    def overdue(self):
        """Has the node's timer for our sign passed 3600 since its last return to zero?"""
        return self.miss[3] == 2

    def hold(self):
        return Hold(self)

    async def rush(self):
        """The computer sends all that it has: after each look as many bytes as the chip has room for. It reads as well."""
        link = self.side.xfer if hasattr(self.side, "xfer") else self.pc.raw
        async with self.pc.lock:
            while self.pc.out and not self.faults:
                state = (await link([0x03] + [0] * 6))[4]
                if state & 7:
                    self.pc.got += (await link([0x21] + [0] * (state & 7)))[1:]
                most = 1 if state & 7 else 4                # so that no report needs longer than LINK
                for _ in range(min(most, 4 - (state >> 4 & 7), len(self.pc.out))):
                    await link([0x20, self.pc.out.pop(0)])
        self.broken()

    async def byte_at(self, byte, t):
        """The computer sends one byte so that it arrives at time t, as near as its pace allows. Until shortly before, the
        link does what it does."""
        await self.until(lambda: now() >= t - self.lead - 60 * US)
        async with self.hold():
            self.say(byte)
            await self.until(lambda: now() >= t - self.lead - 5 * US)
            await Timer(max(1, t - self.lead - now()), "ns")
            t0, k = now(), self.desk.said - 1
        await self.until(lambda: self.desk.came(k) is not None)
        self.lead = self.desk.came(k) - t0 + 5 * US

    def stop(self):
        self.task.cancel()

    # ---- the loop: first the changes of the wires, then what is due
    async def _loop(self):
        changes = [self.side.line(pin).value_change for pin in (CLK, FRM, DO)]
        while True:
            t = now()
            for pin in (CLK, FRM, DO):
                v = self._level(pin)
                if v != self.lv[pin]:
                    self.lv[pin] = v
                    if pin == FRM and v:
                        self.frm_rose, low = t, t - self.frm_fell
                        self.lows += low
                        self.miss[2] += low                 # both timers stand still while FRM is low
                        if self.clock is not None:
                            self.clock[1] += low
                    if self.judging:
                        self._judge(pin, v, t)
                    if pin == FRM and not v:
                        self.frm_fell = t
                    self._hear(pin, v, t)
            while self.agenda[0][0] <= t:
                heapq.heappop(self.agenda)[2]()
            for name, (limit, words) in list(self.limits.items()):
                if t > limit + 1 and name == "sign" and self.judging and self._start()[0] is not None:
                    del self.limits[name]                   # a complete command waits: its frame may go first and drop the sign
                elif t > limit + 1:
                    self.fault(words)
            due = min([self.agenda[0][0], *(limit + 2 for limit, _ in self.limits.values())])
            await First(*changes, Timer(max(1, due - now()), "ns"))

    def _level(self, pin):
        try:
            return self.side.level(pin)
        except ValueError:
            self.fault(f"R1: both sides drive {NAME[pin]}, with different levels")
            return self.lv[pin]

    def _at(self, t, what):
        self.count += 1
        heapq.heappush(self.agenda, (t, self.count, what))

    def fault(self, words):
        """The node broke the text. The first one counts; after it the judge is silent and the partner goes on."""
        if self.judging:
            self.judging = False
            self.faults.append(f"{words}  [at {now() / US:.2f} us]")
        self.limits.clear()

    def _span(self, t, lo, hi, words):
        if not lo - 1 <= t <= hi + 1:
            self.fault(f"{words}: {t / US:.2f} us, limits {lo / US:g} to {hi / US:g}")

    def _tick(self):
        t = now()
        self._at(t + 5 * US, self._tick)
        if self.lv[FRM] and self.clock is not None and t - sum(self.clock) >= 3500 * US:
            self.note, self.clock = True, None              # the partner's timer reports once
        if not self.judging:
            return
        for pin in (CLK, FRM, DO):
            if self.side.other(pin) is None:
                return self.fault(f"R1: the node does not drive {NAME[pin]}; the text has it high or low, at rest high")
        if self.side.other(DI) is not None:
            return self.fault("R1: the node drives DI, which belongs to the partner")
        self._timer(t)
        self.desk.look(t)
        if self.run or self.frame or not self.judging:
            return
        came, _, hi = self._start()
        if hi is not None and t > hi:
            return self.fault("section 7 (Start): the command is complete and FRM has not fallen 200 after the latest of its last "
                              f"byte, 100 after the last FRM rise and the last report {self._story()}")
        at = self.desk.out.at
        if self.pc.out and not self.desk.held and not self.desk.want and not self.desk.miss and came is None and \
                t > max(at[-1] if at else NEVER, self.frm_rose, self.desk.last(), self.desk.free,
                        self.desk.given) + 2000 * US:
            self.fault("section 9: the node has not taken a byte of the computer for 2000 us although nothing is running")

    # ---- the judge: what the node drives
    def _story(self):
        return {"power-up": "(first command after power-up)", "failure": "(after a failed command)"}.get(self.after, "")

    def _idle(self):
        """No exchange is running: from now on the node makes its signs (section 8)."""
        t = max(self.frm_rose, self.sign0)
        since = "power-up" if t == NEVER else "the last FRM rise" if self.frm_rose > self.sign0 else "the start of the last sign"
        self.limits["sign"] = ((self.power[1] if t == NEVER else t) + 1050 * US, f"R18: no sign of the node 1050 after {since}")
        self.since = (self.power if t == NEVER else (t, t)) + (since,)

    def _start(self):
        """When the last byte of the next command came, and the earliest and the latest start (section 7, Start)."""
        d = self.desk
        came = d.came(d.good[0].last) if d.good else None
        if came is None:
            return None, None, None
        free = self.frm_rose + 100 * US
        hi = None if d.waits(d.good[0].last) or d.held else max(came + 7 * US, free, d.last(), d.free) + 200 * US
        return came, max(came, free, self.sign1 + 5 * US), hi

    def _judge(self, pin, v, t):
        f = self.frame
        if f is None and pin == FRM and not v:
            self._open(t)
        elif f is None and pin == DO:
            self._sign_moves(v, t)
        elif f is None:
            self.fault(f"R1: {NAME[pin]} {'rose' if v else 'fell'} while FRM is high")
        elif pin == FRM:
            self._close(f, t)
        elif pin == CLK:
            self._clock(f, v, t)
        else:
            self._data(f, v, t)

    def _sign_moves(self, v, t):
        if v:
            self._span(t - self.sign0, 3600, 4400, "R18: width of the node's sign")
            self.sign1 = t
            self.limits.pop("width", None)
            return self._idle()
        if self.run:
            return self.fault("R18: DO fell while an exchange is running and FRM is high; signs wait for its end")
        lo, hi, since = self.since
        if not lo + 950 * US - 1 <= t <= hi + 1050 * US + 1:
            return self.fault(f"R18: a sign of the node started {(t - min(hi, lo + 5 * US)) / US:.1f} us after {since}, limits 950 to 1050")
        self.period, self.sign0 = t - max(self.sign0, self.frm_rose, self.power[0] + 5 * US), t
        self.limits.pop("sign", None)
        self.limits["width"] = (t + 4400, "R18: the node's sign lasts longer than 4.4")

    def _open(self, t):
        """FRM falls."""
        self.limits.clear()
        self._timer(t)
        if not self.lv[DO]:
            return self.fault("section 7 (Start), R18: FRM fell in the middle of a sign, it must wait until 5 after its end")
        if not self.lv[CLK]:
            return self.fault("R1: CLK is low at the FRM fall")
        if self.called is not None:
            self._span(t - self.called, 4000, 10000, "R8: from the partner's call to the FRM fall")
            self.called, self.found = None, verdict(self.run.bytes, self.wire)
            self.frame = Frame(t, False, self.found[1])
        else:
            if self.run and self.run.tries == 4:
                return self.fault(f"section 7 (Start): FRM fell {(t - self.frm_rose) / US:.1f} us after the FRM rise of a fourth "
                                  "attempt; without a call that attempt ends at 119 at the earliest")
            if self.run:
                lo, hi, words = self.next
                self._span(t - self.frm_rose, lo, hi, words)
                self.gap = t - self.frm_rose if lo > 200 * US else self.gap
                self.run.tries += 1
            else:
                self._begin(t)
            if not self.judging:
                return
            self.frame = Frame(t, True, len(self.run.bytes))
        self.limits["clk"] = (t + 2200, "R2: no CLK fall 2.2 after the FRM fall")

    def _begin(self, t):
        """The first frame of a command."""
        came, lo, hi = self._start()
        if came is None and (self.desk.good or self.desk.part):
            return self.fault("section 7 (Start): FRM fell before the last byte of the command arrived")
        if came is None:
            failed, odd, soon = self.after == "failure", self.desk.odd, t < self.frm_rose + 330 * US
            both = failed and odd and soon
            return self.fault("R11, R17: FRM fell after four failed attempts, and only a bad command has come since" if both
                              else "R17: FRM fell after a bad command, which touches no wire" if odd
                              else "R11: FRM fell after four failed attempts, and no new command is there" if failed
                              else "R1, section 7 (Start): FRM fell without a command")
        if t < lo - 1:
            why = "100 after the last FRM rise" if lo == self.frm_rose + 100 * US else \
                "5 after the end of the node's sign" if lo == self.sign1 + 5 * US else "the arrival of the command's last byte"
            return self.fault(f"section 7 (Start): FRM fell {(lo - t) / US:.2f} us too early, before {why}")
        if hi is not None and t > hi + 1:
            return self.fault(f"section 7 (Start): FRM fell {(t - hi) / US:.1f} us too late, over 200 after the latest of the "
                              "command's last byte, 100 after the last FRM rise and the last report")
        self.run, self.desk.odd = Exchange(self.desk.good.popleft().data), False
        self.desk.exchange()
        self._new_frame(not self.in_step)
        self.run.tries = 1

    def _new_frame(self, reset):
        r = self.run
        r.reset, r.tries, r.bytes = reset, 0, frame(RESET) if reset else frame(self.s << 7, r.data)

    def _clock(self, f, v, t):
        if not v:
            if f.falls == 8 * f.slots:
                return self.fault(f"{'R4' if f.request or f.slots > 2 else 'R14'}: a CLK pulse after the last of the {f.slots} slots{f.hint}")
            if not f.falls:
                self._span(t - f.t0, 1800, 2200, "R2: from the FRM fall to the first CLK fall")
            elif f.falls % 8:
                self._span(t - f.rose, 700, 900, "R2: CLK high between two pulses of a byte")
            else:
                self._span(t - f.rose, 3800, 4200, "R2, R3: CLK high between two bytes")
            f.falls, f.fell, f.moved = f.falls + 1, t, False
            self.limits["clk"] = (t + 900, "R2: CLK is low for more than 900 ns")
            return
        self._span(t - f.fell, 700, 900, "R2: CLK low")
        f.rises, f.rose = f.rises + 1, t
        if f.request:
            f.bits.append(self.lv[DO])
            if f.rises % 8 == 0:
                self._byte(f)
        if f.rises == 8 * f.slots:
            self.limits.pop("clk", None)
            words = f"R2, R4: FRM is still low 1.7 after the last CLK rise of a frame of {f.slots} slots"
            self.limits["frm"] = (t + 1700, words if f.request or f.slots > 2 else f"R14: {words[8:]}, the response's LEN is above 64")
            if not self.lv[DO]:
                self.limits["do"] = (t + 900, "R2: DO does not go high within 900 ns after the last CLK rise of the frame")
        elif f.rises % 8:
            self.limits["clk"] = (t + 900, "R2: CLK is high for more than 900 ns between two pulses of a byte")
        else:
            self.limits["clk"] = (t + 4200, f"R2, R4: no CLK fall 4.2 after slot {f.rises // 8 - 1}; the frame has {f.slots} slots")

    def _byte(self, f):
        """A byte of a request is complete."""
        r, k = self.run, f.rises // 8 - 1
        bits = "".join(map(str, f.bits[-8:]))
        if bits == f"{r.bytes[k]:08b}":
            return
        part = {0: "CTL", 1: "LEN", f.slots - 2: "CHK high", f.slots - 1: "CHK low"}.get(k, f"payload byte {k - 2}")
        if bits[::-1] == f"{r.bytes[k]:08b}":
            rule = "R3: the high bit goes first"
        elif r.tries > 1:
            rule = "R10: a repeated request has the same bytes"
        elif k == 0 and r.reset:
            rule = "R13: after a failure a reset frame comes first" if self.after == "failure" else "R6: a reset frame comes first"
        elif k == 0 and int(bits, 2) == RESET:
            rule = "section 7 (Reset): a reset frame although the node is in step, its last response was good"
        else:
            rule = "R7: S" if k == 0 else "R4: LEN" if k == 1 else "R5: the check" if k >= f.slots - 2 else "R3: the payload"
        self.fault(f"{rule}: {part} is {int(bits, 2):02X}, the text wants {r.bytes[k]:02X} (request {text(r.bytes)})")

    def _data(self, f, v, t):
        """DO moves while FRM is low."""
        if not f.request:
            self.fault("R1, section 3 (Response): DO moved during a response; it stays high then")
        elif f.rises == 8 * f.slots:
            self.limits.pop("do", None)
            self._span(t - f.rose, 700, 900, "R2: from the last CLK rise of the frame to the change of DO")
        elif not f.falls:
            self.fault("R2: DO moved before the first CLK fall")
        elif f.moved:
            self.fault("R2: DO moved twice after one CLK fall; the node holds each bit until the next")
        else:
            f.moved = True
            self._span(t - f.fell, 200, 400, "R2: from a CLK fall to the next bit on DO")

    def _close(self, f, t):
        """FRM rises."""
        self.limits.clear()
        self.frame = None
        if f.rises != 8 * f.slots or not self.lv[CLK]:
            return self.fault(f"R4: FRM rose after {f.rises} of {8 * f.slots} CLK pulses; the frame has {f.slots} slots{f.hint}")
        self._span(t - f.rose, 1500, 1700, "R2: from the last CLK rise to the FRM rise")
        if not self.lv[DO]:
            return self.fault("R2: DO is low at the FRM rise")
        if f.request:
            self.next = (219 * US, 321 * US, "R9: without a call in time, from the FRM rise to the next attempt")
            return self._at(t + 119 * US - 10, lambda: self._no_call(t))     # the node may give up at 119 sharp
        cause, _, rule, why = self.found
        if cause:
            self.desk.hint = f": the response was wrong, {why} ({rule})"
            self.next = (100 * US, 200 * US, f"R10: after a wrong response ({why}), from its FRM rise to the next attempt")
            return self._failed(cause, t, t, rule, why)
        self.desk.hint = ""
        self._zero(t)
        r = self.run
        if self.wire[0] & MISSED:
            self.desk.want.append(Want([0x4D], t, t, "R20", "a good response had M = 1"))
        if r.reset:
            self.in_step, self.s = True, 0
            self._new_frame(False)
            self.next = (100 * US, 300 * US, "section 7 (Reset): from the reset response's FRM rise to the data frame")
            self.limits["frm"] = (t + 300 * US, "section 7 (Reset): no data frame 300 after a good reset response")
            return
        n = self.wire[1]
        self.desk.want.append(Want([0x52, n, *self.wire[2:2 + n]], t, t, "R16", "a good response to a data frame"))
        self.s ^= 1
        self.desk.exchange(t, t)
        self.run, self.after = None, "success"
        self._idle()

    def _no_call(self, rose):
        if self.judging and self.run and self.frm_rose == rose and self.lv[FRM] and self.called is None:
            self.desk.hint = ": the partner did not call in time (R9)"
            self._failed(1, rose + 119 * US, rose + 121 * US, "R9", "no call came")

    def _failed(self, cause, lo, hi, rule, why):
        """An attempt failed, between lo and hi."""
        if self.run.tries < 4:
            self.limits["frm"] = (self.frm_rose + self.next[1], f"{rule}: no new attempt {self.next[1] // US} after the last FRM "
                                                                f"rise, attempt {self.run.tries} had failed: {why}")
            return
        self.desk.want.append(Want([0x46, cause], lo, hi, f"R12 ({rule})", f"the cause of the fourth attempt: {why}"))
        self.desk.exchange(lo, hi)
        self.in_step, self.run, self.after = False, None, "failure"
        self._idle()

    def _timer(self, t):
        """The node's timer for our sign (section 8): it advances only while FRM is high. State 0: running, 1: it may have
        reported, 2: it must have. The window is [earliest, latest, must it come]; the latest moves on while FRM is low."""
        lo, hi, low, state, window = self.miss
        if not self.judging:
            return
        low += t - self.frame.t0 if self.frame else 0
        if state == 0 and t >= lo + low + 3400 * US:
            state, window = 1, [lo + low + 3400 * US, 0, False]
            self.desk.miss.append(window)
        if state == 1:
            window[1] = hi + low + 3600 * US
            if t >= window[1]:
                state, window[2] = 2, True
        self.miss[3:] = state, window

    def _zero(self, t):
        self._timer(t)
        self.miss = [t, t, 0, 0, None]

    # ---- the partner: what it hears and does
    def _hear(self, pin, v, t):
        if pin == FRM and not v:
            self.low = None
            self.mode, self.k = "answer" if self.calling is not None else "request", 0
            self.heard = Heard(t)
        elif pin == FRM:
            mode, self.mode = self.mode, None
            if mode == "answer":
                self.log.append(("answer", (self.wire + [0xFF] * 68)[:self.k // 8]))
                self._at(t + self.plan.free, lambda: self._di(1))
            else:
                self._judge_request(t)
            self._plan_sign()
        elif pin == DO and self.mode is None:
            if not v:
                self.low = t
            elif self.low is not None and 2000 <= t - self.low <= 8000:
                self.heard_sign, self.clock = t, [t, 0]
                self._plan_sign()
        elif pin == CLK and self.mode == "answer":
            self._answer_bit(v, t)
        elif pin == CLK and self.mode == "request":
            self._request_bit(v, t)

    def _request_bit(self, v, t):
        h = self.heard
        if v:
            h.bits.append(self.lv[DO])
        else:
            data = h.bytes()
            if len(data) > 1 and len(h.bits) >= 8 * (data[1] + 4):
                h.wrong = "another CLK fall after the last slot"
            if t - h.t > 20 * US:
                h.wrong = "CLK stayed high for more than 20"
            last = len(data) > 1 and h.falls >= 8 * (data[1] + 3)
            if self.plans and self.plans[0].noise and not last:
                self._at(t + 300, lambda k=h.falls: self._di(1 - k % 2))
                if h.falls % 8 == 7:
                    self._at(t + 4300, lambda: self._di(1))
            h.falls += 1
        h.t = t

    def _judge_request(self, t):
        """The FRM rise of a request (section 7, Partner rules)."""
        h, data = self.heard, self.heard.bytes()
        self.log.append(("request", data))
        n = data[1] if len(data) > 1 else 0
        if len(data) > 1 and n > 64:
            h.wrong = "LEN above 64"
        elif len(data) < 2 or len(h.bits) < 8 * (n + 4):
            h.wrong = "FRM rose before the 8th CLK rise of the last slot"
        elif t - h.t > 10 * US:
            h.wrong = "FRM was low for more than 10 after the last CLK rise"
        elif not h.wrong and data[n + 2] << 8 | data[n + 3] != check(data[:n + 2]):
            h.wrong = "wrong check"
        elif not h.wrong and data[0] & 0x3F:
            h.wrong = "bits 5 to 0 of CTL are not zero"
        elif not h.wrong and data[0] & RESET and (data[0] & 0x80 or n):
            h.wrong = "a reset frame with S = 1 or a payload"
        if h.wrong:
            return self.silent.append(h.wrong)              # no call, and nothing changes
        plan = self.plans.popleft() if self.plans else self.usual()
        self.clock = [t, 0]
        self.note |= plan.note
        s, payload = data[0] >> 7, data[2:2 + n]
        if data[0] & RESET:
            self.s_known, answer = None, self._build(RESET, [])
        elif s == self.s_known:
            answer = self.stored
        else:
            self.delivered.append(payload)
            self.s_known = s
            answer = self.stored = self._build(s << 7, self.answers.popleft() if self.answers else [b ^ 0xFF for b in payload])
        wire = plan.wire(list(answer)) if plan.wire else list(answer)
        if plan.bump:
            self._at(t + self.gap - 2 * US, lambda: self._bump(t))
        if plan.call is not None:
            self._at(t + round(plan.call * US), lambda: self._call(plan, wire, t))

    def _build(self, control, payload):
        control, self.note = control | (MISSED if self.note else 0), False
        return frame(control, payload)

    def _call(self, plan, wire, rose):
        if self.mode or self.frm_rose != rose:
            return                                          # the node did not wait for it
        t = now()
        self.plan, self.wire, self.calling = plan, wire, t
        self._di(0)
        self._at(t + 20500, lambda: self._give_up(t))
        if self.judging and t - rose <= 119 * US:
            self.called = t
            self.limits["frm"] = (t + 10 * US, "R8: FRM has not fallen 10 after the partner's call, "
                                               f"which came {(t - rose) / US:.1f} us after the FRM rise")

    def _give_up(self, called):
        if self.calling == called:                          # no CLK fall has come
            self.calling = None
            self._di(1)

    def _answer_bit(self, v, t):
        k = self.k if not v else self.k - 1
        bit = self.wire[k // 8] >> 7 - k % 8 & 1 if k < 8 * len(self.wire) else 1
        if v:
            if self.side.other(DI) is not None:
                self.fault("R1: the node drives DI during a response")
            if self.plan.narrow:
                self._at(t + 120, lambda: self._di(1 - bit))
            return
        self.calling = None
        self.k += 1
        if self.plan.narrow:
            self._at(t + 200, lambda: self._di(1 - bit))
            self._at(t + 500, lambda: self._di(bit))
        else:
            self._at(t + self.plan.di, lambda: self._di(bit))

    def _di(self, bit):
        self.side.drive(DI, None if bit else 0)

    def _plan_sign(self):
        """Section 8: 500 after the latest FRM rise or end of a node's sign, or 1000 after the start of its own last sign."""
        base = max(self.frm_rose, self.heard_sign)
        if base > self.own:
            due = base + round(self.pick(450, 500, 550) * US)
        else:
            due = max(self.own, self.t_up) + round(self.pick(950, 1000, 1050) * US)
        self.sign_due = due
        self._at(due, lambda: self._sign(due))

    def _sign(self, due):
        if due != self.sign_due or self.sign is None or not self.lv[FRM]:
            return
        self.own = now()
        self._pulse(round((self.pick(3.6, 4.0, 4.4) if self.sign == "usual" else self.sign) * US))
        self._plan_sign()

    def _pulse(self, width):
        if not self.lv[FRM]:
            return
        t = now()
        self._di(0)
        self._at(t + width, lambda: self._pulse_end(t, width))

    def _bump(self, rose):
        if self.lv[FRM] and self.frm_rose == rose:          # not after the next request: there it would be a call
            self._di(0)
            self._at(now() + 3500, lambda: self._at(now() + (5500 if self.lv[FRM] else 500), lambda: self._di(1)))

    def _pulse_end(self, t, width):
        """Only a pulse that lay wholly in an FRM-high time counts for the node."""
        self._di(1)
        if self.lv[FRM] and self.frm_fell < t:
            assert not 2000 <= width < 3600 and not 4400 < width <= 8000, "the text leaves open whether the node counts this pulse"
            if 3600 <= width <= 4400:
                self._zero(now())
