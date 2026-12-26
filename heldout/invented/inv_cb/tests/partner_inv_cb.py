# 지어낸 규약 Longburst 의 상대 장치 모형: REQ 로 요청을 보내고, ANS 의 답과 컴퓨터로 가는 보고를 본문대로 검사
"""The partner of the bus "Longburst" (spec.md), with the computer's view of the node next to it.

  p = Partner(side, pc)                  side: drive, line, level, other; pc: the computer behind the node
  await p.command([0x41, 1, 0x7E])       a command to the idle node; its reply and the time of the reply are checked
  await p.request(c=0x80, data=[1, 2])   a good request; the reports and the answer that is due, or the silence, are checked
  await p.wrong(bursts, e, "R8")         a wrong request (a list of burst lengths): silence and the report 45 e
  await p.finish()                       nothing more may come

The partner knows what the node must have now (loaded answer, armed fault, reference event), so it knows which answer is
due. Whatever breaks the text ends the test with a message that begins with the statement (R1, R2, ...), or with the
section of spec.md where no statement has a number for it. All times are in us."""
import math

import cocotb
from cocotb.triggers import Event, First, Timer
from cocotb.utils import get_sim_time

REQ, ANS = 0, 1                           # the wires in the order of the text: REQ = P0, ANS = P1

PERIOD, LOW, GAP = 27.778, 13.889, 350.0    # nominal: 36 kHz, half of it low, 350 us between two bursts
SAME = 40.0                               # a falling edge at most this long after the previous one: same burst
OVER = 100.0                              # a burst is over this long after its last falling edge
QUIET = 1000.0                            # no falling edge for this long: the end mark is missing
POWER_ON = 10000.0
LINK = 60.0                               # BENCH.md: a byte needs up to 60 us from the program to pc.got
TAKE = 1200.0                             # an idle node takes a command byte at most this long after it was sent
STALL = 5000.0                            # a later byte of a report: after the byte before it, or after the last edge on the wires
EPS = 0.002                               # rounding of the simulated time

# The bursts of the two examples, copied from section 9 of the text.
EXAMPLE_1 = (("80", "24 12 12 12 12 12 12 12"), ("FF", "24 24 24 24 24 24 24 24"), ("FF", "24 24 24 24 24 24 24 24"),
             ("01", "12 12 12 12 12 12 12 24"), ("02", "12 12 12 12 12 12 24 12"), ("A8", "24 12 24 12 24 12 12 12"))
ANSWER_1 = (("80", "24 12 12 12 12 12 12 12"), ("00", "12 12 12 12 12 12 12 12"), ("01", "12 12 12 12 12 12 12 24"),
            ("A5", "24 12 24 12 12 24 12 24"), ("3C", "12 12 24 24 24 24 12 12"), ("6A", "12 24 24 12 24 12 24 12"))
EXAMPLE_2 = (("00", "12 12 12 12 12 12 12 12"), ("04", "12 12 12 12 12 24 12 12"), ("D2", "24 24 12 24 12 12 24 12"),
             ("43", "12 24 12 12 12 12 24 24"))
ANSWER_2 = (("00", "18 12 12 12 12 12 12 12"), ("04", "12 12 12 12 12 24 12 12"), ("EC", "24 24 24 12 24 24 12 12"),
            ("7E", "12 24 24 24 24 24 24 12"), ("48", "12 24 12 12 24 12 12 12"))


def table(rows):
    """Bytes and burst lengths of an example, with its end mark."""
    return [int(h, 16) for h, _ in rows], [int(n) for _, row in rows for n in row.split()] + [48]


def now():
    return get_sim_time("us")


def hexs(data):
    return " ".join(f"{b:02X}" for b in data[:12]) + (f" .. ({len(data)} bytes)" if len(data) > 12 else "") or "nothing"


def check(data):
    """K: byte number i turned left by i mod 8 places, all of them exclusive-ored."""
    k = 0
    for i, b in enumerate(data):
        k ^= (b << i % 8 | b >> 8 - i % 8) & 0xFF
    return k


def frame(c, t, data):
    head = [c, t >> 8, t & 0xFF, *data]
    return head + [check(head)]


def bursts(data, zero=12, one=24, end=48):
    """The burst lengths of a frame, most significant bit first. zero and one: a length, or several that are used in turn.
    end=None leaves the end mark out."""
    row = [one if b >> i & 1 else zero for b in data for i in range(7, -1, -1)] + ([] if end is None else [end])
    return [n if isinstance(n, int) else n[i % len(n)] for i, n in enumerate(row)]


class Partner:
    def __init__(self, side, pc):
        self.side, self.pc = side, pc
        self.loaded, self.armed, self.ref = None, 0, None   # what the node must have now: answer, fault, reference event
        self.after_fault = False                            # the answer before was a faulty one (R20)
        self.gone = "without a loaded answer (R17)"          # why no answer is loaded, for the messages
        self.idle = now() + POWER_ON                        # from here on the node must be idle
        self.free = self.idle                               # from here on the partner may start a request
        self.queued = []                                    # commands sent while the node is busy
        self.seen = 0                                       # bytes of pc.got that are already checked
        self.first = self.last = None                       # first and last falling edge of the last request
        self.got = []                                       # bursts on ANS: [first fall, last fall, periods]
        self.used = 0                                       # bursts of self.got that are already checked
        self.rise = None                                    # last rising edge on ANS
        self.edge = now()                                   # last edge on the two wires
        self.due, self.begun = False, False                 # may ANS move now; has the answer begun
        self.why = "no request came yet"                    # why ANS may not move
        self.trouble, self.alarm = None, Event()
        self._req(None)
        self._raise()
        cocotb.start_soon(self._watch())

    def _req(self, level):
        self.side.drive(REQ, level)
        self.edge = now()

    # ---- the wire ANS -------------------------------------------------------------------------------------------------
    def _found(self, text):
        """Keeps the first thing that was wrong. The coroutine of the test raises it at its next step."""
        if self.trouble is None:
            self.trouble = f"{text} (at {now():.2f} us)"
            self.alarm.set()

    def _raise(self):
        if self.side.other(REQ) is not None:
            self._found("section 1: the node drives REQ, which only the partner drives")
        if self.side.other(ANS) == 1:
            self._found("R1: the node drives ANS high, a sender only drives its wire low or releases it")
        if not self.due and self.side.other(ANS) == 0:
            self._found(f"R1: the node drives ANS low although it has nothing to send: {self.why}")
        assert self.trouble is None, self.trouble

    def _fail(self, text):
        self._found(text)
        self._raise()

    async def _watch(self):
        """Every change of ANS: sorts the falling edges into bursts and checks R1, R2 and R3 on the way."""
        line = self.side.line(ANS)
        while True:
            await line.value_change
            t = self.edge = now()
            if self.side.level(ANS):
                self.rise = t
                low = t - self.got[-1][1] if self.got else 0
                if not 13.4 - EPS <= low <= 14.4 + EPS:
                    self._found(f"R2: a low pulse on ANS lasts {low:.2f} us, allowed are 13.4 to 14.4 us")
                if self.side.other(ANS) is not None:
                    self._found("R1: the node drives ANS high after a pulse instead of releasing it")
                continue
            if not self.due:
                self._found(f"R1: ANS falls although the node has nothing to send: {self.why}")
            step = t - self.got[-1][1] if self.got else SAME + 1
            if step > SAME:
                if self.begun and not 330 - EPS <= t - self.rise <= 370 + EPS:
                    self._found(f"R3: a gap of {t - self.rise:.2f} us between two bursts of the answer, allowed are 330 to 370 us")
                self.begun = True
                self.got.append([t, t, 1])
                continue
            if not 27.5 - EPS <= step <= 28.1 + EPS:
                self._found(f"R2: {step:.2f} us from one falling edge on ANS to the next, allowed are 27.5 to 28.1 us")
            self.got[-1][1:] = [t, self.got[-1][2] + 1]

    async def until(self, t):
        """Waits until the time t, but not longer than until something is wrong on ANS."""
        if t > now():
            await First(Timer(max(1, round((t - now()) * 1000)), "ns"), self.alarm.wait())
        self._raise()

    async def _burst(self):
        """The next burst of the answer as soon as it is over; None if no burst begins in time."""
        i = self.used
        while len(self.got) == i:
            if now() > self.rise + QUIET:
                return None
            await self.until(now() + 20)
        while len(self.got) == i + 1 and now() < self.got[i][1] + OVER - EPS:
            await self.until(self.got[i][1] + OVER)
            if self.got[i][2] > 60:
                self._fail("R4: a burst of the answer goes on after 60 periods, the longest one has 48")
        if len(self.got) == i + 1 and not self.side.level(ANS):
            self._fail("R2: ANS stays low, a low pulse lasts 13.4 to 14.4 us")
        self.used += 1
        return self.got[i]

    # ---- the reports to the computer ------------------------------------------------------------------------------------
    async def _byte(self, i, limit):
        """True when byte number i of all reports is there, False if it is not there by the time limit()."""
        while len(self.pc.got) <= i:
            if now() > limit():
                return False
            await self.until(now() + 20)
        return True

    async def _starts(self, want, lo, hi, rule, what):
        """The first byte of the next report: its value, and its time at the computer, from lo to hi."""
        i = self.seen
        if not await self._byte(i, lambda: hi + LINK):
            self._fail(f"{rule}: no report for {what}, {hexs(want)} should be there by now")
        if self.queued and want[0] in (0x45, 0x4E, 0x52, 0x53) and self.pc.got[i] in (0x3F, 0x61, 0x66):
            self._fail("R21: a command that was sent during the frame is answered before the node is idle")
        if self.pc.got[i] != want[0]:
            await self.until(now() + 300)                   # for the rest of the wrong report
            self._fail(f"{rule}: the report for {what} is {hexs(self.pc.got[i:])} instead of {hexs(want)}")
        at = self.pc.got.at[i]
        if at < lo - EPS:
            self._fail(f"{rule}: the report {hexs(want)} for {what} comes {lo - at:.1f} us too early")
        if at > hi + LINK:
            self._fail(f"{rule}: the report {hexs(want)} for {what} comes {at - hi:.1f} us too late")

    async def report(self, want, lo, hi, rule, what):
        """The next report is want, its first byte at the computer from lo to hi, each later one in time after the one before."""
        await self._starts(want, lo, hi, rule, what)
        i = self.seen
        for n in range(1, len(want)):
            if not await self._byte(i + n, lambda: max(self.pc.got.at[i + n - 1], self.edge) + STALL + LINK):
                self._fail(f"{rule}: the report for {what} stops after {hexs(self.pc.got[i:])}, it should be {hexs(want)}. The next "
                           f"byte is due 5 ms after the byte before it or after the last edge on the wires (section 6)")
            if self.pc.got[i + n] != want[n]:
                self._fail(f"{rule}: byte {n} of the report for {what} is {self.pc.got[i + n]:02X} instead of {want[n]:02X}, "
                           f"the report should be {hexs(want)}")
        self.seen += len(want)

    def _no_more(self, when):
        if len(self.pc.got) > self.seen:
            self._fail(f"section 6: {when} the node reports {hexs(self.pc.got[self.seen:])} without a cause; before: {self.why}")

    # ---- commands ---------------------------------------------------------------------------------------------------------
    def _effect(self, cmd, rule):
        """What a command does to the node: (the reply that is due, the statement, a name for the messages)."""
        if cmd[0] == 0x41 and cmd[1] <= 60:
            self.loaded = list(cmd[2:])
            return [0x61, cmd[1]], rule, f"the load {hexs(cmd)}"
        if cmd[0] == 0x41:
            self.loaded, self.gone = None, "after a load that was refused (R22)"
            return [0x3F, 0x41], "R22", f"the load {hexs(cmd)} with n = {cmd[1]}"
        if cmd[0] == 0x46 and cmd[1] <= 3:
            self.armed = cmd[1]
            return [0x66, cmd[1]], rule, f"the command {hexs(cmd)}"
        return [0x3F, cmd[0]], rule, f"the wrong command {hexs(cmd)}"

    async def _sent(self):
        """Waits until the computer has sent everything. Returns two times: before and after the last byte left."""
        left, since, before = len(self.pc.out), now(), now()
        while self.pc.out:
            before = now()
            await self.until(now() + 10)
            if len(self.pc.out) < left:
                left, since = len(self.pc.out), now()
            if now() > max(since, self.idle) + TAKE + LINK:
                self._fail(f"section 6: the idle node takes no command byte within 1.2 ms, {left} are still waiting")
        return before, now()

    async def command(self, cmd, pause=0):
        """Sends one command to the idle node. pause: the time between two bytes of a slow computer."""
        for i, b in enumerate(cmd):
            if i and pause:
                await self.until(now() + pause)
            self.pc.out.append(b)
        before, after = await self._sent()
        # C0 is the later one of "last byte sent" and "node idle". After power on the node may be idle before the 10 ms are
        # over, so a reply before that is right as well.
        want, rule, what = self._effect(cmd, "section 6")
        await self.report(want, max(before, self.idle if self.last else 0), max(after + 20, self.idle) + 1200, rule, what)

    async def part(self, data):
        """The first bytes of a command that is not complete yet: no reply. queue() gets the whole command later."""
        self.pc.out += data
        sent = (await self._sent())[1] + 20
        if data[0] == 0x41 and self.loaded is not None:
            await self.until(max(sent, self.idle) + TAKE)   # by now the node must have the byte 41
            self.loaded, self.gone = None, "after the byte 41, which removes the loaded answer (section 6)"
        await self.until(sent + LINK)                       # by now a usual node has all of them

    def queue(self, cmd, sent=0):
        """A command of the computer while the node is busy: it must act when the node is idle again (R21).
        sent: so many of its bytes went to the node with part() before the request."""
        self.pc.out += cmd[sent:]
        self.queued.append(cmd)

    async def _queued(self):
        """The replies to the commands that waited: not before the node is idle, one after the other."""
        c0 = max(self.idle, (await self._sent())[1] + 20) if self.queued else 0
        for cmd in self.queued:
            want, rule, what = self._effect(cmd, "R21")
            await self.report(want, self.idle, c0 + 1200, rule, what + ", sent during the frame,")
            c0 = max(c0, self.pc.got.at[self.seen - 1])
        self.queued = []

    # ---- requests -----------------------------------------------------------------------------------------------------------
    def count(self, t):
        """The partner's own time count at the time t."""
        return 0xFFFF if self.ref is None else min(0xFFFF, round((t - self.ref) * 1000) // 1000000)

    async def pulses(self, n, period=PERIOD, low=LOW):
        """One burst on REQ. Returns the time of its last falling edge, at its last rising edge."""
        for i in range(n):
            if i:
                await Timer(round((period - low) * 1000), "ns")
            self._req(0)
            fall = now()
            await Timer(round(low * 1000), "ns")
            self._req(None)
        return fall

    async def send(self, lengths, period=PERIOD, low=LOW, gap=GAP):
        """The bursts of a frame. gap: one value, or a list of gaps that is used in turn."""
        gaps = gap if isinstance(gap, (list, tuple)) else [gap]
        self.first = now()
        for i, n in enumerate(lengths):
            if i:
                await Timer(round(gaps[i % len(gaps)] * 1000), "ns")
            self.last = await self.pulses(n, period, low)
            self._raise()

    async def _start(self, at):
        """Waits until the next request may start, or until the time at."""
        await self.until(max(self.free, at or 0))
        if at and now() > at + 1:
            raise RuntimeError(f"the test itself is late: a request planned for {at:.0f} us starts at {now():.0f} us")
        self._no_more("before the next request")
        self.why = "a request is still coming in"

    async def request(self, c=0, data=(), t=None, periods=(12, 24, 48), at=None, during=None, noise=False, slow=False,
                      note="", rule="R12", **timing):
        """A good request and everything that must follow it.
        t: the time count in it, the partner's own one if None    at: when to start; as early as allowed if None
        periods: of bit 0, bit 1 and the end mark                 during: called 0.1 ms after the start (for commands)
        noise: bursts on REQ while the node has to ignore it      slow: the computer moves no byte until the answer is over"""
        if slow:
            await self.pc.lock.acquire()
        await self._start(at)
        sent = frame(c, self.count(now()) if t is None else t, data)
        what = f"the good request {hexs(sent)}{' ' if note else ''}{note}"
        want = [0x52, *sent[:3], len(data), *data]
        answer, fault = self.loaded, self.armed             # fixed at the first falling edge of the request
        if during:
            cocotb.start_soon(self._later(during))
        await self.send(bursts(sent, *periods), **timing)
        end = self.last
        if c == 0x80:
            self.ref = end
        self.due, self.begun, self.used = answer is not None, False, len(self.got)
        self.why = f"{what} came {self.gone}"
        size = 0 if answer is None else 8 * (4 + len(answer)) + (fault != 2)
        disturb = cocotb.start_soon(self._noise(end, size, 47 if fault != 2 else 11)) if noise else None
        if not slow:
            await self._starts(want, end + 100, end + 1000, rule, what)
        if answer is None:
            await self.report(want, end + 100, end + 1000, rule, what)
            await self.report([0x4E], end + 100, end + 2000, "R17", f"the missing answer to {what}")
            self.idle, self.free = end + 1000, end + 4000
        else:
            got = await self._answer(c, answer, fault, end)
            last = self.got[-1][1]
            if slow:
                await self.until(last + 1200)
                self.pc.lock.release()
            await self.report(want, end + 100, now() + STALL if slow else end + 1000, rule, what)
            await self.report([0x53, fault, *got[1:3]], last + 100, now() + STALL if slow else last + 1000, "section 6",
                              f"the answer {hexs(got)} with fault {fault}")
            self.idle, self.free = last + 1000, last + 2000
        if disturb:
            await disturb
            self.why += "; REQ moved while the node had to ignore it (section 5)"
        await self._queued()

    async def _later(self, during):
        await Timer(100, "us")
        during()

    async def _noise(self, end, size, steps):
        """Bursts on REQ from 150 us after the request on, as long as the node has to ignore REQ: until 1.0 ms after the
        request, or after the last falling edge of the answer, which has size bursts and steps periods in the last one."""
        base = self.used
        await Timer(150, "us")
        for n in [12, 24] * 1000:
            stop = end if not size else self.got[base + size - 1][0] + steps * 27.5 if len(self.got) >= base + size else math.inf
            if now() + n * PERIOD > stop + 900 or self.trouble:
                break
            await self.pulses(n)
            await Timer(round(GAP * 1000), "ns")

    async def _answer(self, c, data, fault, end):
        """Reads the answer burst by burst and returns its bytes."""
        rule = "R19" if fault else "R20" if self.after_fault else "R14"
        tell = f"the answer with fault {fault}" if fault else "the answer"
        while len(self.got) == self.used:
            if now() > end + 1800 + EPS:
                self._fail(f"{'R20' if self.after_fault else 'R13'}: no answer 1.8 ms after the last falling edge of the request, "
                           f"the reports of the node are {hexs(self.pc.got[self.seen:])}")
            await self.until(now() + 20)
        start = self.got[self.used][0]
        if not end + 1200 - EPS <= start <= end + 1800 + EPS:
            self._fail(f"R13: the answer starts {(start - end) / 1000:.3f} ms after the request, allowed are 1.2 to 1.8 ms")
        got, bits = [], 8 * (4 + len(data))
        for i in range(bits):
            b = await self._burst()
            if b is None:
                self._fail(f"{rule}: {tell} stops after {i} of {bits} bits, so far it is {hexs(got)}")
            n = b[2]
            if i == 0 and fault == 3:
                if n != 18:
                    self._fail(f"R19: with fault 3 the first bit of C has {n} periods instead of 18")
                n = 24 if c & 0x80 else 12
            if i == 0 and n == 18:
                self._fail(f"{rule}: {tell} begins with a bit of 18 periods, as only fault 3 has it")
            if n == 48:
                self._fail(f"{rule}: the end mark of {tell} comes after {i} bits instead of {bits}")
            if n not in (12, 24):
                self._fail(f"R4: bit {i} of {tell} has {n} periods, a bit has 12 or 24")
            if i % 8 == 0:
                got.append(0)
            got[-1] = got[-1] << 1 | (n == 24)
            if i % 8 == 7:
                self._answer_byte(got, c, data, fault, start, rule, tell)
        if fault == 2:
            await self.until(self.got[-1][1] + QUIET)
            if len(self.got) > self.used:
                self._fail("R19: with fault 2 a burst follows the last bit of K, but the end mark must be missing")
        else:
            b = await self._burst()
            if b is None:
                self._fail(f"{rule}: {tell} has no end mark after {hexs(got)}")
            if b[2] != 48:
                self._fail(f"R4: a burst of {b[2]} periods where the end mark of {tell} is due, it has 48")
        self.due, self.why = False, f"{tell}, {hexs(got)}, is over"
        self.after_fault = fault != 0
        if fault:
            self.armed = 0
        else:
            self.loaded, self.gone = None, "after the loaded answer was used up (R18)"
        return got

    def _answer_byte(self, got, c, data, fault, start, rule, tell):
        """Checks the byte of the answer that has just become complete."""
        i, b = len(got) - 1, got[-1]
        if i == 0 and b != c:
            self._fail(f"R14: {tell} has C = {b:02X}, the request had {c:02X}")
        if i == 2:
            t = got[1] << 8 | b
            if c == 0x80 and t != 1:
                self._fail(f"R15: the answer to a request with C = 80 has T = {t:04X} instead of 0001")
            if c != 0x80 and self.ref is None and t != 0xFFFF:
                self._fail(f"R16: T = {t:04X} before any reference event, it must be FFFF")
            if c != 0x80 and self.ref is not None:
                true = (start - self.ref) / 1000
                off = 1 + true / 1000                       # 1 ms plus 0.1 %, around the time itself and around its whole ms
                if not min(0xFFFF, math.floor(true) - off) <= t <= min(0xFFFF, true + off):
                    self._fail(f"section 4: the answer has T = {t} ms, but it starts {true:.2f} ms after the reference event")
        if 3 <= i < 3 + len(data) and b != data[i - 3]:
            self._fail(f"{'R20' if rule == 'R20' else 'R14'}: data byte {i - 2} of {tell} is {b:02X} instead of {data[i - 3]:02X}, "
                       f"loaded is {hexs(data)}")
        if i == 3 + len(data):
            k = check(got[:-1]) ^ (0xFF if fault == 1 else 0)
            if b != k:
                self._fail(f"{rule}: K of {tell} is {b:02X} instead of {k:02X}{' (inverted)' if fault == 1 else ''}, "
                           f"before it came {hexs(got[:-1])}")

    async def wrong(self, lengths, e, rule, note="", stays_low=0, during=None, **timing):
        """A wrong request: no answer, and the report 45 e. stays_low: REQ falls once and stays low for this time.
        during: called 0.1 ms after the start (for commands)."""
        await self._start(None)
        what = f"{note or 'the wrong request'} (bursts {str(lengths[:12])[1:-1]}{' ..' * (len(lengths) > 12)})"
        if during:
            cocotb.start_soon(self._later(during))
        if stays_low:
            self._req(0)
            self.last = now()
        else:
            await self.send(lengths, **timing)
        end = self.last
        self.why = f"{what} gets no answer ({rule})"
        await self.report([0x45, e], end + 1000, end + 1500, rule, what)
        if stays_low:
            await self.until(end + stays_low)
            self._req(None)
        self.idle, self.free = end + 1000, end + 4000
        await self._queued()

    async def finish(self):
        """Nothing more may come, neither on ANS nor at the computer."""
        await self.until(max(now(), self.idle) + 1500)
        self._no_more("at the end")
