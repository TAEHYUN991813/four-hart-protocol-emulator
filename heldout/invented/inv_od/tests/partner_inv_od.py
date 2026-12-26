# inv_od 버스의 상대 장치(partner) 모형: 요청을 보내고, 노드의 모든 움직임과 보고를 글의 한계로 검사
"""The partner of the inv_od bus and the computer's side of the checks: everything that spec.md demands of the node.

The partner needs four functions of a bench: drive(pin, level or None), line(pin), level(pin) and other(pin).

  talk = Talk(bench, pc, born)          partner and computer together; born is the time of the power-on in ns
  await talk.power_on()                 R2: CLK is low within 1 ms
  load = talk.load(payload, fault)      the computer sends a command (talk.bad(...) sends a wrong one, R24)
  await talk.ready(load)                R2, R3: CLK stays low until the command is complete, then it is released in time
  await talk.exchange(payload)          a good request; the answer must be the loaded one (R4 to R12, R17 to R22)
  await talk.refuse(frame, code, rule)  a wrong request (R13 to R16)
  await talk.done()                     every report came, in order and in time, and nothing else (R13 to R15, R18, R23, R24)

Every check that fails raises AssertionError. Its message begins with the statement that was broken.

How it watches: each change of the two wires that the partner did not make itself is kept with its time. The function that
runs next must explain it, or the test fails. While the node has to leave both wires alone, a change is an error at once."""
from bisect import bisect_right
from collections import deque, namedtuple

import cocotb
from cocotb.triggers import Event, First, ReadOnly, Timer
from cocotb.utils import get_sim_time

MARK = 0x7D
US = 1000                          # every time in this file is in ns
EPS = 1                            # for the rounding of a time

# What the text allows, (earliest, latest)
START_TO_FALL = (1150, 1350)       # 5.1 step 2: start mark to the fall of bit 1
FALL_TO_DATA = (500, 750)          # 5.1 step 3: fall to the change of DATA
LOW = (1190, 1310)                 # 5.1 step 4: fall to the release of CLK
HIGH = (1190, 1310)                # 5.1 step 6: rise to the next fall
HIGH_AFTER_HOLD = (1190, 1750)     # 5.1 step 6: the same after a hold by the partner
HIGH_F3 = (3650, 3850)             # 7.2: high time of bit 12 with F = 03
LAST_TO_FREE = (1150, 1350)        # 5.1 step 7: last rise to the release of DATA
FREE_AFTER_HOLD = (1150, 1750)     # 5.1 step 7: the same if the partner held the last bit
TO_ANSWER = (5 * US, 10 * US)      # 5.3: rise of request bit 128 to the start mark of the answer
TO_PULL = (20 * US, 25 * US)       # 5.3 and 6: last rise to the pull of CLK
REJECT_LOW = (20 * US, 30 * US)    # 6: that pull to the release, after a rejection
GIVE_UP = (100 * US, 120 * US)     # 5.4: fall of a held bit to the abort
POWER_ON = 1000 * US               # 5.2: CLK is low by then, and the partner makes no start before
MIN_BUSY = 10 * US                 # 5.2: pull to the release after a command, at least
MAX_BUSY = 300 * US                # 5.2: the latest of the pull, the last command byte and the last report byte to the release
NO_RISE = 16 * US                  # 6: after so long without a rise the request has a missing end
REPORT = 500 * US                  # 7.3: what the node may need until the computer has the whole report

# What the bench adds to the times of the text (BENCH.md)
BYTE_IN = 8 * US                   # a byte needs about 5 us on its way to the chip
BYTE_OUT = 60 * US                 # a byte needs up to 60 us from the program to pc.got, and three more come with it
LOOK = 35 * US                     # each look of the computer brings four bytes at most; it needs 34 us if it sends a byte too
QUEUE = 4                          # the chip takes so many bytes before its program asks for one
POLL = 10                          # how often the partner looks at the node's side of CLK while it pulls CLK itself
STUCK = 3000 * US                  # no byte and no wire moves for so long: the node does not go on

Pace = namedtuple("Pace", "start data low high free")          # how the partner sends: START_TO_FALL, FALL_TO_DATA, ...
MIDDLE = Pace(1250, 625, 1250, 1250, 1250)
FASTEST = Pace(1150, 500, 1190, 1190, 1150)
SLOWEST = Pace(1350, 750, 1310, 1310, 1350)
LATE_DATA = Pace(1150, 750, 1190, 1190, 1150)                  # DATA as shortly before the rise as the text allows

C, D = 0, 1                        # the two wires in the lists of the partner
NAME = ("CLK", "DATA")


def now():
    return round(get_sim_time("ns"))   # whole ns: cocotb starts each later test 1 ps later, and such times do not add up exactly


def us(t):
    return f"{t / US:.3f} us"


def hexa(data):
    return " ".join(f"{b:02X}" for b in data)


# ---------------------------------------------------------------- frames (sections 3 and 4)
def run_code(payload):
    """The coded bytes of a payload."""
    out, i = [], 0
    while i < len(payload):
        n = 1
        while i + n < len(payload) and payload[i + n] == payload[i]:
            n += 1
        out += [MARK, n, payload[i]] if n >= 3 or payload[i] == MARK else [payload[i]] * n
        i += n
    return out


def run_decode(coded):
    """The payload of coded bytes, or None if they are a wrong run code."""
    out, i = [], 0
    while i < len(coded):
        if coded[i] != MARK:
            out.append(coded[i])
            i += 1
            continue
        if i + 2 >= len(coded):
            return None
        n, value = coded[i + 1], coded[i + 2]
        if n == 0 or n > 64 or (n < 3 and value != MARK):
            return None
        out += [value] * n
        i += 3
    return out if len(out) <= 64 else None


def frame(header, field, pad=(), check=None):
    """The 16 bytes of a frame. pad: values of the first padding bytes, the others are 00. check: None = the right one."""
    body = ([header] + list(field) + list(pad) + [0] * 14)[:15]
    return body + [sum(body) % 255 if check is None else check]


def to_bits(data):
    """The bits of a frame in wire order: bytes 1 and 16 most significant bit first, the others least significant first."""
    return [byte >> n & 1 for k, byte in enumerate(data, 1) for n in (range(7, -1, -1) if k in (1, 16) else range(8))]


def to_bytes(bits):
    """The other way round, for all whole bytes."""
    out = []
    for k in range(len(bits) // 8):
        eight = bits[8 * k:8 * k + 8]
        out.append(sum(b << n for n, b in enumerate(eight[::-1] if k in (0, 15) else eight)))
    return out


# ---------------------------------------------------------------- the partner on the two wires
class Partner:
    def __init__(self, bench, clk=0, data=1, born=0):
        self.b, self.pin, self.born = bench, (clk, data), born
        self.mine = [False, False]                 # does the partner pull this wire?
        self.moved = [None, None]                  # when the partner changed that last
        self.seen = [bench.level(clk), bench.level(data)]
        self.queue, self.flag = deque(), Event()   # (time, wire, level) of every change that the node made
        self.alone = None                          # set while the node must leave both wires alone: the statement
        self.broken = None                         # the first error that the watch found
        self.pulled, self.doubt = born, 0          # when the node pulled CLK low last, and how much earlier it may have been
        self.gave_up = None                        # the earliest time of the last abort
        self.freed = None                          # when the node released CLK after an abort, if the partner still held it then
        self.high = None                           # when CLK rose for the ready state
        self.last = None                           # the last rise of a request that counts (its start mark if there was none)
        self.data = 1                              # DATA as far as the changes in the queue were taken
        self.tasks = [cocotb.start_soon(self._watch(p)) for p in self.pin]

    def stop(self):
        for task in self.tasks:
            task.cancel()
        self._free(C)
        self._free(D)

    # ---- watching
    async def _watch(self, pin):
        line = self.b.line(pin)
        while True:
            await line.value_change
            await ReadOnly()                       # all changes of this moment are over now
            self._note()

    def _note(self):
        t = now()
        for w in (C, D):
            try:
                level = self.b.level(self.pin[w])
            except ValueError:
                self._break(f"R1: at {us(t)} one side drives {NAME[w]} high while the other pulls it low")
                continue
            if self.b.other(self.pin[w]) == 1:
                self._break(f"R1: at {us(t)} the node drives {NAME[w]} high instead of releasing it")
            if level == self.seen[w]:
                continue
            self.seen[w] = level
            if self.moved[w] == t and level != self.mine[w]:
                continue                           # the partner did it
            if self.alone:
                self._break(f"{self.alone}, but at {us(t)} the node {'releases' if level else 'pulls'} {NAME[w]}")
            self.queue.append((t, w, level))
        self.flag.set()

    def _break(self, text):
        self.broken = self.broken or text

    def _check(self):
        assert self.broken is None, self.broken

    def _fail(self, rule, text):
        self._check()
        raise AssertionError(f"{rule}: {text} (at {us(now())})")

    def _range(self, rule, what, time, limits, slack=EPS):
        if not limits[0] - slack <= time <= limits[1] + EPS:
            self._fail(rule, f"{what}: {us(time)}, allowed are {limits[0] / US:g} to {limits[1] / US:g} us")

    def _still(self):
        """The node drives neither wire. Seen on its own side, so it shows even while the partner pulls the wire."""
        self._check()
        for w in (C, D):
            drives = self.b.other(self.pin[w])
            if drives is not None:
                self._fail(self.alone, f"the node {'drives' if drives else 'pulls'} {NAME[w]} {'high' if drives else 'low'}")

    async def _at(self, t):
        left = t - now()
        if left > 0:
            await Timer(round(left * 1000), "ps")
        self._check()

    async def _next(self, until):
        """The next change that the node made, (time, wire, level), or None if there is none up to the time `until`."""
        while True:
            self._check()
            if self.queue:
                if self.queue[0][0] > until + EPS:
                    return None
                t, w, level = self.queue.popleft()
                if w == D:
                    self.data = level
                return t, w, level
            left = until + EPS + 1 - now()
            if left <= 0:
                return None
            self.flag.clear()
            await First(self.flag.wait(), Timer(round(left * 1000), "ps"))
            await Timer(1, "ns")                   # out of the read-only phase

    def _pull(self, w):
        self.mine[w], self.moved[w] = True, now()
        self.b.drive(self.pin[w], 0)

    def _free(self, w):
        self.mine[w], self.moved[w] = False, now()
        self.b.drive(self.pin[w], None)

    # ---- power-on, busy and ready (5.2)
    async def power_on(self):
        """R2: the node pulls CLK low within 1 ms after the power-on."""
        while self.seen[C] or self.queue:
            e = await self._next(self.born + POWER_ON)
            if e is None:
                self._fail("R2", "CLK is not low 1 ms after the power-on")
            if e[1] == C and e[2] == 0:
                self._down(e[0])
                return

    def _down(self, t, doubt=0):
        """The node has pulled CLK low at t, or up to `doubt` before that."""
        self.pulled, self.doubt = t, doubt

    async def ready(self, command):
        """R2, R3: CLK stays low until the computer has sent the valid command, then the node releases it in time."""
        while True:
            e = (self.freed, C, 1) if self.freed else await self._next(now() + 20 * US)
            t, sent = e[0] if e else now(), command.sent
            if sent is None:                       # no limit: the node waits for the computer
                if now() - max(command.moved(), self.pulled) > STUCK:
                    self._fail("R3", f"the node takes no more bytes of the command {command}")
            elif t > max(self.pulled, sent + BYTE_IN, command.desk.all_reported()) + MAX_BUSY + EPS:
                self._fail("R3", f"CLK is still low 300 us after the latest of its pull, the last byte of the command {command} "
                                 f"and the last byte of the reports before")
            if e is None:
                continue
            if e[1] == D:
                if t <= self.born + POWER_ON:      # "releases DATA and pulls CLK low within 1 ms"
                    continue
                self._fail("R2", f"DATA moves at {us(t)} while the node is busy; it leaves DATA released then")
            if sent is None or t < sent:
                self._fail("R2, R3", f"CLK is released at {us(t)}, before the computer has sent all of the valid command {command}")
            if t < self.pulled - self.doubt + MIN_BUSY - EPS:
                self._fail("R3", f"CLK is released {us(t - self.pulled)} after its pull, at least 10 us are demanded")
            return self._ready(self.moved[C] if self.freed else t)

    def _ready(self, t):
        self.high, self.freed = t, None
        self.alone = "R1: in ready state both wires are high and the node leaves them alone"
        if self.queue:
            self._fail(self.alone, f"the node moves {NAME[self.queue[0][1]]} at {us(self.queue[0][0])}")
        if self.seen[D] == 0 and not self.mine[D]:
            self._fail(self.alone, "DATA is low")
        self._still()

    async def stays_busy(self, time, rule):
        """The node holds CLK low and leaves DATA released for this time."""
        e = await self._next(now() + time)
        if e is not None:
            self._fail(rule, f"the node moves {NAME[e[1]]} at {us(e[0])}, but it must hold CLK low and wait for a command")

    async def disturb(self):
        """Changes in ready state that are no start, because DATA never falls while CLK is high. The node ignores them (5.2)."""
        self.alone = "R1: in ready state only a fall of DATA with CLK high is a start, other changes are ignored"
        await self._at(self.high + 5 * US)
        for w, pull in ((C, 1), (C, 0),                            # a clock with DATA high
                        (C, 1), (D, 1), (D, 0), (C, 0),            # DATA falls and rises while CLK is low
                        (C, 1), (D, 1), (C, 0), (D, 0)):           # CLK rises with DATA low, then DATA rises
            await self._at(now() + 2 * US)
            self._still()
            (self._pull if pull else self._free)(w)
            if (w, pull) == (C, 0):
                self.high = now()
        await self._at(now() + 30 * US)                            # a node that took it for a start would reject it by now
        self._still()

    # ---- the request (5.1, 5.2)
    async def request(self, data, pace=MIDDLE, wait=5 * US, gaps=None, stop=None, keep=False):
        """Sends the 16 bytes of a request and checks that the node leaves the wires alone meanwhile.

        pace   a Pace, or a random.Random that draws new times for each bit
        wait   time from the rise of CLK to the start mark, at least 5 us
        gaps   {bit: (half, time)}: the rise of that bit comes `time` after the rise before it (after the start mark for
               bit 1). half says where the time is spent: "low", "high", or "shake": high, and DATA moves meanwhile and
               is wrong at the fall. A time over 16 us is a missing end: self.last stays at the rise before the gap (6),
               and the request must be over before the node pulls CLK, 20 us after that rise
        stop   (bit, half): give the frame up in the "low" half of that bit or in the "high" half after its rise. Bit 0
               has only a high half: the time after the start mark
        keep   after a stop: hold DATA as it is until the node has pulled CLK, instead of releasing it at once"""
        def draw():
            if isinstance(pace, Pace):
                return pace
            return Pace(*(pace.randint(*limits) for limits in (START_TO_FALL, FALL_TO_DATA, LOW, HIGH, LAST_TO_FREE)))

        p = draw()
        start = max(self.high + wait, self.born + POWER_ON + US, now() + 10)
        await self._at(start)
        self._still()
        self._pull(D)
        self.alone = "R1 (5.2): the node pulls no wire during a request"
        if gaps:
            self.alone = "R14 (5.2, 6): a gap of up to 8 us between two rises is accepted, and low and high times are not checked"
        self.last = last = start
        if stop == (0, "high"):
            return await self._give_up(start + 1250, keep)
        fall = start + p.start
        for n, bit in enumerate(to_bits(data), 1):
            half, gap = (gaps or {}).get(n, (None, 0))
            if gap > NO_RISE:
                self.alone = "R14 (6): after a missing end the node pulls CLK 20 us after the last rise before the gap, not earlier"
            if half in ("high", "shake"):
                fall = last + gap - p.low
            if half == "shake":
                level = self.mine[D]
                for k in range(1, 4):              # DATA falls and rises with CLK high
                    await self._at(last + k * 1200)
                    self._still()
                    (self._free if level == k % 2 else self._pull)(D)
            await self._at(fall)
            self._still()
            self._pull(C)
            await self._at(fall + p.data)
            self._still()
            (self._free if bit else self._pull)(D)
            if stop == (n, "low"):
                return await self._give_up(fall + 1250, keep)
            rise = last + gap if half else fall + p.low
            await self._at(rise)
            self._still()
            self._free(C)
            if self.last == last and rise - last <= NO_RISE:
                self.last = rise
            last = rise
            if stop == (n, "high"):
                return await self._give_up(rise + 1250, keep)
            free, p = p.free, draw()
            fall = rise + p.high
        if self.last == last:
            self.alone = "R11 (5.3): the node leaves both wires alone for 5 us after the rise of request bit 128"
        await self._at(last + free)
        await self._let_go()

    async def _let_go(self):
        """Releases DATA; from here on the node may act."""
        self._still()
        self._free(D)
        await self._at(now() + 2)
        self._still()
        self.alone, self.data = None, 1

    async def _give_up(self, t, keep):
        self.alone = "R14 (6): the node pulls CLK 20 us after the last rise, not earlier"
        await self._at(t)
        if keep:
            self._still()
            self.alone, self.data = None, 1
        else:
            await self._let_go()

    # ---- after a request that the node must refuse (6)
    async def rejected(self, rule):
        """No answer; CLK low 20 to 25 us after the last rise that counts, and released 20 to 30 us after that."""
        slack = EPS
        if self.mine[C]:                           # the partner stopped with CLK low, so the wire does not show the pull
            slack = 20
            await self._at(self.last + TO_PULL[0] - 2)
            if self.b.other(self.pin[C]) is not None:
                self._fail(rule, "the node pulls CLK less than 20 us after the last rise (the start mark if there was none)")
            while self.b.other(self.pin[C]) is None:
                if now() > self.last + TO_PULL[1] + EPS:
                    self._fail(rule, "the node has not pulled CLK 25 us after the last rise (the start mark if there was none)")
                await self._at(now() + POLL)
            pulled = now()
            if self.queue:
                self._fail(rule, f"the node moves {NAME[self.queue[0][1]]} after a request that it must reject")
        else:
            e = await self._next(self.last + 2 * TO_PULL[1])
            if e is None:
                self._fail(rule, "the node does not pull CLK low after a request that it must reject")
            if e[1] == D:
                self._fail(rule, f"the node answers a request that it must reject: start mark {us(e[0] - self.last)} after its last rise")
            pulled = e[0]
            self._range(rule, "pull of CLK after the last rise of a rejected request (the one before the gap, if a rise came later)",
                        pulled - self.last, TO_PULL)
        self._down(pulled)
        await self._at(pulled + 3 * US)
        for w in (D, C):                           # CLK stays low: the node holds it
            if self.mine[w]:
                self._free(w)
                await self._at(now() + US)
        e = await self._next(pulled + 2 * REJECT_LOW[1])
        if e is None:
            self._fail(rule, "CLK is still low 60 us after the pull of a rejection; no command is needed for its release")
        if e[1] == D:
            self._fail(rule, f"the node moves DATA at {us(e[0])}, after a rejection")
        self._range(rule, "CLK low after a rejection", e[0] - pulled, REJECT_LOW, slack)
        self._ready(e[0])

    # ---- the answer (5.1, 5.3, 5.4, 7.2)
    async def answer(self, want, fault=0, holds=None, abort=None, about="", waiting=False):
        """Takes the answer after a good request, checks all its times and compares it with `want` (16 bytes).

        holds  {bit: (pull, release)}: the partner holds CLK low; both times count from the fall of that bit
        abort  (bit, pull, release): a hold that is so long that the node gives up
        about  what a wrong content means in this test, for the message
        waiting  the next command is in the queue, so after an abort the node may release CLK before the partner does
        Returns the time of the last rise, or of the abort."""
        count = 120 if fault == 2 else 128
        whole = "R20: with F = 02 exactly 120 bits are sent" if fault == 2 else "R4: an answer has 128 bits"
        rise = self.last                           # of request bit 128
        e = await self._next(rise + 4 * TO_ANSWER[1])
        if e is None:
            self._fail("R11", f"no answer 40 us after the rise of request bit 128 {about}")
        if e[1] == C:
            self._fail("R11", f"the node pulls CLK {us(e[0] - rise)} after a good request and does not answer it {about}")
        self._range("R11", "start mark of the answer after the rise of request bit 128", e[0] - rise, TO_ANSWER)
        rise, limits, rule, what = e[0], START_TO_FALL, "R5", "fall of bit 1 after the start mark"
        bits, longest = [], 0
        for n in range(1, count + 1):
            e = await self._next(rise + 10 * US)
            if e is None:
                self._fail(whole.split(":")[0], f"the answer ends after {n - 1} bits.{whole.split(':')[1]}")
            if e[1] == D and e[2] and n > 1 and LAST_TO_FREE[0] - EPS <= e[0] - rise <= FREE_AFTER_HOLD[1] + EPS:
                self._fail(whole.split(":")[0], f"the answer ends after {n - 1} bits, DATA is released {us(e[0] - rise)} "
                                                f"after the rise.{whole.split(':')[1]}")
            if e[1] == D:
                place = f"the rise of bit {n - 1}" if n > 1 else "the start mark"
                self._fail("R5", f"DATA changes {us(e[0] - rise)} after {place}, while CLK is high")
            self._range(rule, what, e[0] - rise, limits)
            longest = max(longest, e[0] - rise)
            fall, hold = e[0], (holds or {}).get(n)
            if abort and abort[0] == n:
                end = await self._aborted(n, fall, *abort[1:], waiting)
                self._compare(to_bits(want)[:len(bits)], bits, want, about)
                return end
            rise = await (self._held(n, fall, *hold) if hold else self._bit(n, fall))
            bits.append(self.data)
            limits, rule, what = HIGH, "R5", f"fall of bit {n + 1} after the rise of bit {n}"
            if hold:
                limits, rule, what = HIGH_AFTER_HOLD, "R5, R17", what + ", which the partner held"
            if fault == 3 and n == 12:
                limits, rule = HIGH_F3, "R21"
        e = await self._next(rise + 2 * TO_PULL[1])
        if bits[-1] == 0 and e is not None and e[1] == D:
            self._range("R5", "release of DATA after the last rise", e[0] - rise, FREE_AFTER_HOLD if hold else LAST_TO_FREE)
            e = await self._next(rise + 2 * TO_PULL[1])
        elif bits[-1] == 0 and (e is None or e[0] - rise > 3 * US):
            self._fail("R5", "DATA is not released after the last bit of the answer")
        if e is None:
            self._fail("R12", "CLK is not low 50 us after the last rise of the answer")
        if e[1] == D:
            self._fail("R5", f"DATA changes {us(e[0] - rise)} after the last rise of the answer")
        if e[0] - rise < 5 * US:
            self._fail(whole.split(":")[0], f"CLK falls again {us(e[0] - rise)} after bit {count}.{whole.split(':')[1]}")
        self._range("R12", "pull of CLK after the last rise of the answer", e[0] - rise, TO_PULL)
        self._down(e[0])
        self._compare(to_bits(want)[:count], bits, want, about)
        judged = [name for name, true in (("missing end", count < 128), ("wrong length", longest > 2 * US),
                                          ("wrong check", count == 128 and sum(to_bytes(bits)[:15]) % 255 != to_bytes(bits)[15]))
                  if true]                         # how the partner judges an answer (7.2)
        if judged != [[], ["wrong check"], ["missing end"], ["wrong length"]][fault]:
            self._fail(("R22", "R19", "R20", "R21")[fault], f"the answer with F = {fault:02X} has these faults: {judged}")
        return rise

    def _data_change(self, n, time, rule="R5"):
        if not FALL_TO_DATA[0] - EPS <= time <= FALL_TO_DATA[1] + EPS:
            held = "" if rule == "R5" else ", which the partner holds"
            self._fail(rule, f"DATA changes {us(time)} after the fall of bit {n}{held}; allowed are 0.5 to 0.75 us")

    async def _bit(self, n, fall):
        """From the fall of a bit to its rise."""
        while True:
            e = await self._next(fall + 4 * US)
            if e is None:
                self._fail("R5", f"CLK is still low 4 us after the fall of bit {n}")
            if e[1] == C:
                self._range("R5", f"low time of bit {n}", e[0] - fall, LOW)
                return e[0]
            self._data_change(n, e[0] - fall)

    async def _pass(self, n, fall, t, rule="R5"):
        """Lets the time pass up to t while the partner holds bit n; DATA may only change where the text allows it."""
        while True:
            e = await self._next(t - 5)
            if e is None:
                return await self._at(t)
            if e[1] == C:
                self._fail("R5", f"low time of bit {n}: {us(e[0] - fall)}")
            self._data_change(n, e[0] - fall, rule)

    async def _hold(self, n, fall, pull):
        """The partner pulls CLK in the low half. The node releases it at its normal time all the same."""
        await self._pass(n, fall, fall + pull)
        self._pull(C)
        await self._pass(n, fall, fall + LOW[0] - 2)
        if self.b.other(self.pin[C]) is None:
            self._fail("R5", f"the node releases CLK less than 1.19 us after the fall of bit {n}")
        await self._pass(n, fall, fall + LOW[1] + 2)

    async def _wait_held(self, n, fall, end, rule):
        """The node waits for the rise: it pulls nothing and leaves DATA as it is."""
        while True:
            if self.b.other(self.pin[C]) is not None:
                self._fail(rule, f"the partner holds bit {n}: {us(now() - fall)} after its fall the node pulls CLK, "
                                 f"but it must have released it after 1.19 to 1.31 us and wait for the rise")
            if now() >= end:
                return
            await self._pass(n, fall, min(now() + US, end), rule)

    async def _held(self, n, fall, pull, release):
        await self._hold(n, fall, pull)
        await self._wait_held(n, fall, fall + release, "R17")
        self._free(C)
        await self._at(fall + release + 2)
        return fall + release

    async def _aborted(self, n, fall, pull, release, waiting):
        """R18: 100 to 120 us after the fall the node releases DATA and pulls CLK. It must hold CLK until the partner releases it,
        unless a command is waiting: then ready() judges when the node released CLK."""
        await self._hold(n, fall, pull)
        await self._wait_held(n, fall, fall + GIVE_UP[0] - 2, "R18")
        while self.b.other(self.pin[C]) is None:
            if now() > fall + GIVE_UP[1] + EPS:
                self._fail("R18", f"the partner holds bit {n} for 120 us and the node has not given the answer up")
            await self._at(now() + POLL)
        self._down(now(), POLL)
        self.gave_up = fall + GIVE_UP[0]
        await self._while_held(fall + GIVE_UP[1] + 2)
        if self.b.other(self.pin[D]) is not None:
            self._fail("R18", f"the node has given the answer up in bit {n}, but it still pulls DATA")
        e = await self._next(now())
        if e is not None and e[0] < fall + GIVE_UP[0] - EPS:
            self._fail("R17, R18", f"the partner holds bit {n}, and DATA changes {us(e[0] - fall)} after its fall")
        await self._while_held(fall + release)
        self._free(C)
        await self._at(now() + 2)
        if self.freed is None and self.seen[C] and not self.queue:
            self.freed = self.moved[C]             # both sides released it at the same moment
        if self.freed and not waiting:
            self._fail("R18", "after the abort the node must hold CLK low and wait for a command")
        return self.pulled

    async def _while_held(self, t):
        """Until t the partner holds CLK, so only the node's own side shows when the node releases it."""
        while now() < t:
            await self._at(min(now() + POLL, t))
            if self.freed is None and self.b.other(self.pin[C]) is None:
                self.freed = now()

    def _compare(self, want, got, data, about):
        """The bits of the answer against the wanted ones; the message names the first wrong byte and its statement."""
        if got == want:
            return
        n = next(i for i in range(len(want)) if got[i] != want[i])
        k = n // 8 + 1
        length = data[0] & 15
        eight, right = got[8 * k - 8:8 * k], want[8 * k - 8:8 * k]
        if eight == right[::-1]:
            rule, what = "R6", "the bits are in the wrong order"
        elif k == 16:
            rule, what = ("R7", "the check") if sum(data[:15]) % 255 == data[15] else ("R19", "the check with F = 01")
        elif k > 1 + length:
            rule, what = "R10", "the padding"
        else:
            rule, what = "R8, R9", "the header with LEN" if k == 1 else "the coded payload"
        self._fail(rule, f"bit {n + 1} of the answer, byte {k}, is wrong ({what}): "
                         f"the node sent {hexa(to_bytes(got))}, right is {hexa(data[:len(want) // 8])} {about}")


# ---------------------------------------------------------------- the computer behind the node (section 7)
class Sent(list):
    """pc.out, with the time in .at at which the computer took each byte to send it."""

    def __init__(self):
        super().__init__()
        self.at = []

    def pop(self, i=-1):
        self.at.append(now())
        return super().pop(i)


class Command:
    """A command that the computer sends: its bytes, and when the last of them left."""

    def __init__(self, desk, data, payload=None, fault=0):
        self.desk, self.data, self.payload, self.fault, self.made = desk, data, payload, fault, now()
        desk.promised += len(data)
        self.end = desk.promised

    def __str__(self):
        return hexa(self.data[:12]) + (" ..." if len(self.data) > 12 else "")

    @property
    def sent(self):
        at = self.desk.out.at
        return at[self.end - 1] if len(at) >= self.end else None

    def moved(self):
        """When the computer last had a byte taken from it or was given one to send."""
        return max([self.made, self.desk.touched] + self.desk.out.at[-1:])


class Desk:
    """The computer: sends commands and checks the reports with their times."""

    def __init__(self, bench, pc):
        self.pc, self.link = pc, getattr(bench, "xfer", None) or pc.raw
        self.out = pc.out = Sent()
        self.promised = 0                          # bytes of all commands so far, also of those that wait for their time
        self.touched = 0
        self.due, self.known = [], 0               # reports that must come, and bytes of pc.got that are explained
        self.back = 0                              # when a slow computer looked at the node again

    def send(self, data, payload=None, fault=0, pauses=None):
        """pauses {index: time}: the computer waits that long before it sends this byte, after the one before has left."""
        assert self.promised == len(self.out.at) + len(self.out), "the test sends a command into the pauses of another one"
        command, self.touched = Command(self, list(data), payload, fault), now()
        if pauses:
            cocotb.start_soon(self._slowly(command, pauses))
        else:
            self.out.extend(data)
        return command

    async def _slowly(self, command, pauses):
        for i, byte in enumerate(command.data):
            if i in pauses:
                while self.out:
                    await Timer(1, "us")
                await Timer(pauses[i], "ns")
            self.touched = now()
            self.out.append(byte)

    async def rush(self, data):
        """Sends a long command faster than pc.out does: up to four bytes for each look at the node's queue."""
        while self.out:
            await Timer(5, "us")
            moved = max([self.touched] + self.out.at[-1:])
            assert now() - moved < STUCK, f"R24: the node takes no more bytes; {len(self.out)} bytes of the commands before are left"
        command, rest = Command(self, list(data)), list(data)
        async with self.pc.lock:
            moved = now()
            while rest:
                counts = (await self.link([0x03, 0, 0, 0, 0]))[4]
                if counts & 7:
                    self.pc.got += (await self.link([0x21] + [0] * (counts & 7)))[1:]
                for byte in rest[:4 - (counts >> 4 & 7)]:
                    moved = now()
                    self.out.at.append(moved)
                    await self.link([0x20, byte])
                    del rest[0]
                assert now() - moved < STUCK, f"R24: the node takes no more bytes of the command {command}"
        return command

    async def away(self, time):
        """A slow computer: it does not look at the node for this time."""
        async with self.pc.lock:
            self.back = now() + time
            await Timer(time, "ns")

    def expect(self, data, rule, first, last):
        """This report must come next: complete not before `first` and not after `last` (functions, the text's times)."""
        self.due.append((data, rule, first, last))

    def _limit(self, last, end):
        """When the computer must have the first `end` bytes of pc.got. The text gives the node 500 us, up to `last`, and adds the
        time that the computer needs to fetch the bytes (7.3): these are all that it had not yet when the 500 us began, also those
        of the reports before. After a pause of the computer the 500 us begin again."""
        begin = max(last - REPORT, self.back)
        fetched = end - bisect_right(self.pc.got.at, begin / US)
        return begin + REPORT + BYTE_OUT + LOOK * ((fetched - 1) // 4)

    def all_reported(self):
        """When the computer had the last byte of the reports up to now or, while some are missing, when it must have them."""
        got, end = self.pc.got, self.known
        times = [got.at[end - 1] * US if end else 0]
        for data, _, _, last in self.due:
            end += len(data)
            times.append(got.at[end - 1] * US if len(got) >= end else self._limit(last(), end))
        return max(times)

    async def settle(self):
        """Every report that is due has come: the right bytes in the right order, and in time."""
        got = self.pc.got
        for data, rule, first, last in self.due:
            end = self.known + len(data)
            while len(got) < end:
                limit = self._limit(last(), end)
                assert now() <= limit + 5 * US, (f"{rule}: the report {hexa(data)} must be there {us(last())} at the latest, but "
                                                 f"at {us(now())} the computer has only: {hexa(got[self.known:]) or 'nothing'}")
                await Timer(5, "us")
            part = got[self.known:end]
            assert part == data, f"{rule}: the report must be {hexa(data)}, but the node sent {hexa(part)}"
            at = got.at[end - 1] * US
            limit = self._limit(last(), end)
            assert at >= first() - EPS, f"{rule}: the report {hexa(data)} is complete at {us(at)}, before its cause at {us(first())}"
            assert at <= limit, f"{rule}: the report {hexa(data)} is complete at {us(at)}, too late; {us(last())} is the end by the text"
            self.known = end
        self.due.clear()


# ---------------------------------------------------------------- both together
class Talk:
    def __init__(self, bench, pc, born, clk=0, data=1):
        self.partner, self.desk = Partner(bench, clk, data, born), Desk(bench, pc)
        self.loaded = None                         # the command whose answer the node has now
        self.behind = []                           # bad commands that wait until that answer is used up, with their codes
        self.old = 0                               # the fault of the answer before

    def stop(self):
        self.partner.stop()

    async def power_on(self):
        await self.partner.power_on()

    def load(self, payload, fault=0, pauses=None):
        """The computer sends Load, or Load faulty if fault is 1 to 3."""
        data = ([2, fault] if fault else [1]) + [len(payload)] + list(payload)
        return self.desk.send(data, list(payload), fault, pauses)

    async def load_fast(self, payload):
        """The same as load for a long payload, in a third of the time."""
        command = await self.desk.rush([1, len(payload)] + list(payload))
        command.payload = list(payload)
        return command

    def bad(self, data, code):
        """The computer sends a bad command: E1 and the code must come, and CLK must stay low (talk.ready sees to that).
        While an answer is loaded the command waits in the queue, and its E1 comes after the reports of that answer."""
        self._bad(self.desk.send(data), code)

    async def bad_and_long(self, data, code):
        self._bad(await self.desk.rush(data), code)

    def _bad(self, command, code):
        if self.loaded:
            self.behind.append((command, code))
            return
        pulled = self.partner.pulled               # the pull after which the node takes the command (7.3)
        self.desk.expect([0xE1, code], f"R24 (bad command {command})", lambda: command.sent or 0,
                         lambda: max(pulled, (command.sent or command.moved() + STUCK) + BYTE_IN) + REPORT)

    def _nothing_taken(self, t):
        """The next command waits in the queue as long as an answer is loaded (7.1). The queue of the chip has four bytes; one more
        may be in the hands of the program (questions.md, 9)."""
        ahead = bisect_right(self.desk.out.at, t) - self.loaded.end
        assert ahead <= QUEUE + 1, (f"R3 (5.2, 7.1): the node takes a command only while no answer is loaded, but at {us(t)} it has "
                                    f"already taken {ahead - QUEUE} bytes of the next one")

    async def ready(self, command):
        await self.partner.ready(command)
        self.loaded = command

    async def exchange(self, payload=(), coded=None, pad=(), holds=None, abort=None, about="", **how):
        """One good request and its answer. coded: another run code than the usual one. The rest: Partner.request, answer."""
        coded = run_code(list(payload)) if coded is None else coded
        payload, load = run_decode(coded), self.loaded
        await self.partner.request(frame(len(coded), coded, pad), **how)
        field = run_code(load.payload)
        want = frame(0x80 | len(field), field)
        if load.fault == 1:
            want[15] = (want[15] + 1) % 255
        try:
            end = await self.partner.answer(want, load.fault, holds, abort, about, waiting=self.desk.promised > load.end)
        except AssertionError as error:            # the sign of the old fault in an answer that has none
            sign = ("no sign", "byte 16, is wrong", "the answer ends after 120 bits", "fall of bit 13 after")[self.old]
            if load.fault == 0 and sign in str(error):
                raise AssertionError(f"R22, {error}") from error
            raise
        self._nothing_taken(end)
        self.loaded, self.old = None, load.fault   # used up, also by an abort
        first = self.partner.gave_up if abort else end
        self.desk.expect([0x81, len(payload)] + payload + [0x82, 4 if abort else load.fault],
                         "R18, R23" if abort else "R23", lambda: first, lambda: end + REPORT)
        behind, self.behind = self.behind, []
        for command, code in behind:               # now the node takes them
            self._bad(command, code)

    async def refuse(self, data, code, rule, **how):
        """One wrong request: no answer, and the report E0 with the code. The loaded answer stays."""
        await self.partner.request(data, **how)
        last = self.partner.last
        await self.partner.rejected(rule)
        self._nothing_taken(self.partner.pulled)
        self.desk.expect([0xE0, code], rule, lambda: last + (8 * US if code == 1 else 0), lambda: last + REPORT)

    async def done(self):
        """All reports that are due came, no others, and the wires did nothing that no function has explained."""
        await self.desk.settle()
        await Timer(BYTE_OUT, "ns")
        more = self.desk.pc.got[self.desk.known:]
        assert not more, f"R23: the node sent bytes that no event explains: {hexa(more)}"
        self.partner._check()
        if self.partner.queue:
            t, w, level = self.partner.queue[0]
            self.partner._fail("R2", f"the node {'releases' if level else 'pulls'} {NAME[w]} at {us(t)} for no reason")
