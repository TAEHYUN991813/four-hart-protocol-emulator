# TWINSTROKE 상대 장치 모형: DP 로 답하고, 노드가 본문(R1~R27)을 지키는지 선의 시각과 보고 byte 로 판정
"""The partner of TWINSTROKE (spec.md) for the tests of the node.

Partner  sits on the wires, written against drive(pin, level or None), line(pin), level(pin) and other(pin). It answers
         every exchange on DP and checks the wires: R1 to R5, and who drives which wire during the whole test.
Judge    (second half of the file) is the computer behind the node. It knows the commands, compares every exchange with the
         command it belongs to and every report byte with what the exchanges must cause: R5 to R27 with their times.

What is broken is collected in Partner.faults, each line with the statement of the text, the time, what the text demands and
what was seen; Judge.finish() raises it at the end of a test. Only a node that does not go on stops a test at once."""
import random
from collections import Counter, deque

import cocotb
from cocotb.triggers import First, ReadOnly, Timer
from cocotb.utils import get_sim_time

SEL, CK, DN, DP = 0, 1, 2, 3
NAME = ("SEL", "CK", "DN", "DP")
NS, US = 1000, 1000 * 1000            # all times are whole picoseconds


def now():
    return round(get_sim_time("ps"))


def us(t):
    return f"{t / US:.3f} us"


def hexa(data):
    return " ".join(f"{b:02X}" for b in data) or "(none)"


# ---- sections 4 to 6: the frame
def mix(start, data):
    """Section 5. The same step mixes and unmixes."""
    reg, out = start & 0x7FFF, []
    for byte in data:
        v = 0
        for i in range(7, -1, -1):
            top = reg >> 14 & 1
            v = v << 1 | (byte >> i & 1) ^ top
            reg = (reg << 1 & 0x7FFF) | (top ^ (reg >> 2 & 1))
        out.append(v)
    return out


def check(data):
    """Section 6."""
    c = 0xFF
    for byte in data:
        for i in range(8):
            f = (c >> 7) ^ (byte >> i & 1)
            c = (c << 1 & 0xFF) ^ (0xB5 if f else 0)
    return c


def frame(loss, start, payload):
    head = [loss << 7 | start >> 8, start & 0xFF] + mix(start, payload)
    return head + [check(head)]


def to_bytes(bits):
    return [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]


class Answer:
    """What the partner sends in one exchange. What is None is chosen by the partner: a random start value and payload, the
    loss flag as section 7 says, for each bit a random delay of 5 to 25 ns, the release 75 to 85 ns after the last fall.
    spoil(k, sent) turns the right frame into a wrong one: sent holds its bits 0 to k, the result goes on the wire for bit
    k; None releases DP."""

    def __init__(self, start=None, payload=None, loss=None, delay=None, release=None, spoil=None, name="right frame"):
        self.start, self.payload, self.loss = start, payload, loss
        self.delay, self.release, self.spoil, self.name = delay, release, spoil, name


def flip(*ks, **more):
    return Answer(spoil=lambda k, sent: sent[k] ^ (k in ks), name=f"frame with wrong bit {', '.join(map(str, ks))}", **more)


def silent(**more):
    return Answer(spoil=lambda k, sent: None, name="silent partner", **more)


def zeros(**more):
    return Answer(spoil=lambda k, sent: 0, name="frame of zeros", **more)


def late(m, **more):
    return Answer(spoil=lambda k, sent: sent[k - m] if k >= m else None, name=f"frame that comes {m} bits late", **more)


def cut(m, **more):
    return Answer(spoil=lambda k, sent: sent[k] if k < m else None, name=f"frame that stops after {m} bits", **more)


def as_seen(answer, n):
    """The frame of an answer with a given start value, payload and loss flag as the node sees it; a released wire is high."""
    sent, seen = [], []
    for k, bit in enumerate(b >> i & 1 for b in frame(answer.loss or 0, answer.start, answer.payload[:n]) for i in range(7, -1, -1)):
        sent.append(bit)
        level = answer.spoil(k, sent) if answer.spoil else bit
        seen.append(1 if level is None else level)
    return to_bytes(seen)


def is_right(data):
    return check(data[:-1]) == data[-1]


class Exchange:
    """One exchange as seen on the wires."""

    def __init__(self, t0, answer, loss, start):
        self.t0, self.answer, self.loss, self.start = t0, answer, loss, start
        self.sel, self.end, self.n, self.last = None, None, None, None    # rise of SEL, last fall of CK, n, number of bits
        self.ck, self.dn = [], []                                         # (time, level) of every change
        self.tx, self.rx = [], []                                         # the bits of node and partner at the falls of CK
        self.out, self.payload, self.sent = [], [], []                    # bytes, payload and bits of the right partner frame

    def decode(self):
        """What the node must see: only the wires count, not what the partner had in mind."""
        self.node, self.partner = to_bytes(self.tx), to_bytes(self.rx)
        self.node_right, self.right = is_right(self.node), is_right(self.partner)
        self.flag = self.partner[0] >> 7
        self.data = mix((self.partner[0] << 8 | self.partner[1]) & 0x7FFF, self.partner[2:-1])

    def __str__(self):
        kind = f"data exchange with n = {self.n}" if self.n else "sign of life"
        return (f"{kind} that began at {us(self.t0)} (partner: {self.answer.name}, loss flag {self.flag}, "
                f"{'right' if self.right else 'wrong'} check)")


class Partner:
    def __init__(self, side, wake=None, seed=1, born=None, log=None):
        """wake: a handle that changes when the node drives or releases a wire; without it the drivers are looked at every
        500 ns. born: the time of the partner's own start (section 7)."""
        self.side, self.log, self.rng = side, log or cocotb.log, random.Random(seed)
        self.lv = {SEL: 1, CK: 1, DN: 1}
        self.x, self.end, self.first_fall, self.moved = None, None, None, now()
        self.heard = now() if born is None else born      # end of the last right node frame, before it the partner's start
        self.resting, self.free, self.told = False, {}, False      # free: since when a wire is released or DP is driven
        self.faults, self.times, self.dead = [], Counter(), False
        self.early = []                                   # exchanges before the computer is there: the judge gets them later
        self.choose, self.done = (lambda t0: Answer()), self.early.append
        self.log_of = []                                  # one line for each exchange
        for task in (self._wires(), self._drivers(wake), self._stuck()):
            cocotb.start_soon(task)

    # ---- what is broken
    def broken(self, rule, text, t=None):
        if self.dead:
            return                                        # what follows is only a consequence
        self.times[rule] += 1
        line = f"{rule} broken at {us(now() if t is None else t)}: {text}"
        self.log.warning(line)
        if self.times[rule] <= 3:
            self.faults.append(line)
        if sum(self.times.values()) > 40:
            self.dead = True

    def stop(self, rule, text):
        """The node does not go on: the test ends here."""
        self.broken(rule, text)
        self.dead = True

    def verdict(self):
        for p in list(self.free):
            self._not_its_wire(p, "to the end of the test")
        if self.faults:
            more = {r: n - 3 for r, n in self.times.items() if n > 3}
            tail = [f"and {n} more times {r}" for r, n in more.items()]
            seen = [f"the last exchanges before the end of the test (of {len(self.log_of)}):"] + self.log_of[-6:]
            raise AssertionError("\n  ".join(self.faults + tail + seen))

    # ---- R1 and the drivers of the wires
    async def rest(self, start):
        """R1 for a node that started at the time start: waits until it drives its rest levels."""
        while not self.resting:
            if now() > start + 101 * US:                  # 1 us for the start of the program itself
                seen = ", ".join(f"{NAME[p]} {self.side.other(p)}" for p in (SEL, CK, DN))
                self.stop("R1", "100 us after its start the node must drive the rest levels SEL 1, CK 0, DN 1 (section 2); "
                          f"it drives {seen} (None: released)")
                self.verdict()
            await Timer(100, "ns")
            self._who()

    async def _drivers(self, wake):
        while True:
            await (First(wake.value_change, Timer(2, "us")) if wake is not None else Timer(500, "ns"))
            await ReadOnly()
            self._who()

    def _who(self):
        drv = {p: self.side.other(p) for p in (SEL, CK, DN, DP)}
        if (drv[SEL], drv[CK], drv[DN]) == (1, 0, 1):
            self.resting = True
        wrong = {p for p in (SEL, CK, DN) if self.resting and drv[p] is None} | ({DP} if drv[DP] is not None else set())
        for p in wrong - set(self.free):
            self.free[p] = now()
        for p in set(self.free) - wrong:
            self._not_its_wire(p, f"for {(now() - self.free[p]) / NS:g} ns")
        used = [p for p in (4, 5, 6, 7) if self.side.other(p) is not None]
        if used and not self.told:                        # not judged: the text only calls them unused
            self.told = True
            self.log.warning(f"note: the node drives {', '.join(f'P{p}' for p in used)}, which section 2 calls unused")

    def _not_its_wire(self, p, how_long):
        t = self.free.pop(p)
        if p == DP:
            self.broken("Section 2", f"the node drives DP {how_long}; only the partner drives DP, else it is released", t)
        else:
            self.broken("Section 2 (R1)", f"the node releases {NAME[p]} {how_long}; after its rest levels it releases no wire", t)

    # ---- the wires: one coroutine sees every change, when all levels of that moment are settled
    def _look(self, pin):
        try:
            return self.side.level(pin)
        except ValueError:                                # not yet defined before the reset
            return 1

    async def _wires(self):
        pins = (SEL, DN, CK)
        changes = [self.side.line(p).value_change for p in pins]
        while True:
            await First(*changes)
            await ReadOnly()
            t = now()
            for p in pins:
                v = self._look(p)
                if v != self.lv[p]:
                    self.lv[p] = v
                    self._edge(p, v, t)

    def _edge(self, pin, v, t):
        x = self.x
        if pin == SEL:
            self.moved = t
            if x is None:
                if v == 0:
                    self._begin(t)
            elif v == 1 and x.sel is None:
                x.sel = t
            elif v == 0 and x.end is not None:
                self.stop("R5", f"SEL falls {us(t - x.end)} after the end of the last exchange (the last fall of CK at {us(x.end)}); "
                          "the text demands at least 20 us")
            else:
                self.broken("R4", f"SEL {'rises' if v else 'falls'} again {(t - x.t0) / NS:g} ns after the fall that began the "
                            "exchange; it rises once in an exchange", t)
        elif pin == CK:
            self.moved = t
            if x is not None:
                self._clock(x, v, t)
            elif self.first_fall is None and v == 0:
                self.first_fall = self.end = t            # section 2: it counts as the end of an exchange
            else:
                self.broken("R2", f"CK {'rises' if v else 'falls'} outside of an exchange, where it must be low", t)
        elif x is not None:
            x.dn.append((t, v))
        else:
            self.broken("R3" if self.resting else "R1", f"DN goes {'high' if v else 'low'} outside of an exchange, where it "
                        "must be high", t)

    def _begin(self, t):
        if not self.resting:
            self.broken("R1", "SEL falls before the node drives its rest levels; after the start of the node it stays high", t)
            return
        if t - self.end < 20 * US:
            self.broken("R5", f"SEL falls {us(t - self.end)} after the end of the last exchange (the last fall of CK at "
                        f"{us(self.end)}); the text demands at least 20 us", t)
        a = self.choose(t)
        loss = int(t - self.heard > 3000 * US) if a.loss is None else a.loss
        self.x = Exchange(t, a, loss, self.rng.randrange(0x8000) if a.start is None else a.start)
        self.x.before = self.end                          # the end of the last exchange

    # ---- one exchange
    def _clock(self, x, v, t):
        x.ck.append((t, v))
        if x.end is not None:
            return                                        # a period too many: _judge_wires counts them
        k = len(x.sent)
        if v:                                             # bit k begins
            if k >= 16 and k % 8 == 0 and x.last is None:
                if self.lv[SEL]:
                    x.last, x.n = k + 8, k // 8 - 2
                elif k == 208:
                    self.broken("R4", f"SEL is still low at the rise of CK in bit {k}: more than 24 payload bytes")
            i, j = divmod(k, 8)
            if j == 0:
                x.out.append(self._next_byte(x, i))
            x.sent.append(x.out[i] >> (7 - j) & 1)
            level = x.answer.spoil(k, x.sent) if x.answer.spoil else x.sent[k]
            d = x.answer.delay
            d = self.rng.uniform(5, 25) if d is None else d(k) if callable(d) else d
            cocotb.start_soon(self._put(level, d))
        elif k > len(x.tx):
            x.tx.append(self.lv[DN])
            x.rx.append(self._look(DP))
            if len(x.tx) == x.last:
                x.end = t
                cocotb.start_soon(self._finish(x))

    def _next_byte(self, x, i):
        if i < 2:
            return (x.loss << 15 | x.start) >> (8 - 8 * i) & 0xFF
        if x.last is not None:
            return check(x.out)
        mine = x.answer.payload or []
        x.payload.append(mine[i - 2] if i - 2 < len(mine) else self.rng.randrange(256))
        return mix(x.start, x.payload)[-1]

    async def _put(self, level, delay):
        await Timer(round(delay * NS), "ps")
        self.side.drive(DP, level)

    async def _finish(self, x):
        await self._put(None, self.rng.uniform(75, 85) if x.answer.release is None else x.answer.release)
        rest = x.t0 + (240 + 960 * (x.n + 3) + 16) * NS - now()
        if rest > 0:
            await Timer(rest, "ps")
        await ReadOnly()
        self._judge_wires(x)
        x.decode()
        self.x, self.end = None, x.end
        if x.node_right:
            self.heard = x.end
        self.log_of.append(f"{x}: node {hexa(x.node)}, partner {hexa(x.partner)}")
        self.log.info(self.log_of[-1])
        self.done(x)

    def _judge_wires(self, x):
        """Section 3: every change and its time after the fall of SEL, within 15 ns."""
        n, what = x.n, f"in the exchange that began at {us(x.t0)} with n = {x.n}"
        want, seen = 180 + 960 * (n + 2), (x.sel - x.t0) / NS
        if abs(seen - want) > 15:
            self.broken("R4", f"SEL rises {seen:g} ns after its fall {what}; the text demands {want} ns, within 15 ns", x.sel)
        off = [(i, (t - x.t0) / NS, v, t) for i, (t, v) in enumerate(x.ck) if abs((t - x.t0) / NS - 240 - 60 * i) > 15]
        if off:
            i, seen, v, t = off[0]
            self.broken("R2", f"CK {'rises' if v else 'falls'} in bit {i // 2} {seen:g} ns after the fall of SEL {what}; the text "
                        f"demands {240 + 60 * i} ns, within 15 ns ({len(off)} of {len(x.ck)} edges are wrong)", t)
        if len(x.ck) != 16 * (n + 3):
            self.broken("R2", f"CK changes {len(x.ck)} times {what}; 8(n+3) periods are {16 * (n + 3)} changes")
        used = set()
        for t, v in x.dn:
            seen = (t - x.t0) / NS
            k = min(max(round((seen - 240) / 120), 0), 8 * (n + 3))
            if abs(seen - 240 - 120 * k) > 15:
                self.broken("R3", f"DN goes {'high' if v else 'low'} {seen:g} ns after the fall of SEL {what}; it may change only "
                            f"with a rise of CK, the nearest one is at {240 + 120 * k} ns, within 15 ns", t)
            elif k in used:
                self.broken("R3", f"DN changes twice at the rise of CK in bit {k} {what}", t)
            used.add(k)
        if self.lv[DN] != 1:
            self.broken("R3", f"DN is still low {(now() - x.t0) / NS:g} ns after the fall of SEL {what}; it must be back to high "
                        f"at {240 + 960 * (n + 3)} ns, within 15 ns")

    async def _stuck(self):
        """The periods of CK have no pauses (section 3)."""
        while True:
            await Timer(1, "us")
            x = self.x
            if x is not None and x.end is None and now() - x.t0 > 40 * US:
                self.x = None
                self.stop("R4", f"the exchange that began at {us(x.t0)} has not ended after 40 us; with 24 payload bytes it takes 26.1 us")
            elif x is not None and x.end is None and now() - self.moved > US:
                self.side.drive(DP, None)
                self.x = None
                self.stop("R2", f"CK stops in the exchange that began at {us(x.t0)}: {len(x.tx)} periods, SEL is "
                          f"{'high' if self.lv[SEL] else 'low'}; an exchange has 8(n+3) periods of 120 ns without pauses")


# ---- the computer and the order of things
class Command:
    """One command of the computer. ready[i], if there, is a function that says when the transfer of byte i may begin: a time,
    None while it is not known, or "still" if it is not known and the computer shall not touch the link until then."""

    def __init__(self, number, payload, start, answer, note, ready):
        self.number, self.n, self.start, self.payload = number, len(payload), start, list(payload)
        self.bytes = [self.n, start >> 8, start & 0xFF] + self.payload
        self.want = frame(0, start, self.payload)
        self.answer, self.note, self.ready = answer, note, ready or {}
        self.began, self.came, self.x = [], [], None      # begin and end of the transfer of each byte; its exchange

    def complete(self, t):
        return len(self.began) == len(self.bytes) and self.began[-1] < t

    def __str__(self):
        return f"command {self.number} ({hexa(self.bytes)}{'; it tries ' + self.note if self.note else ''})"


class Report:
    """The bytes that one exchange must send to the computer; rules[i] is the statement behind byte i."""

    def __init__(self, x, data, rules, why):
        self.x, self.data, self.rules, self.why = x, data, rules, why
        self.got, self.late = 0, False
        self.head = len(data) - (x.n if x.right else 0)   # the bytes before the partner's payload
        self.limit = (200 + 10 * len(data)) * US


class Judge:
    def __init__(self, partner, raw, seed=2):
        """raw(data) moves data on the link: 03 looks at the two queues of the chip, 20 gives a byte, 21 takes bytes."""
        self.p, self.raw, self.rng = partner, raw, random.Random(seed)
        partner.choose, partner.done = self._choose, self._done
        self.commands, self.at, self.todo = [], 0, deque()        # all commands, index of the next to be served, bytes to send
        self.signs_next, self.made, self.interval = deque(), 0, None   # answers for signs of life, their number so far
        self.missing, self.wrong_data, self.before, self.story = 0, False, None, []  # before: the count at the last reset
        self.items, self.deaf, self.skip = deque(), False, False  # reports still to come; computer does not read; out of step
        self.flow, self.room, self.taken, self.last_byte = [], 0, 0, 0
        self.byte = 5 * US                                        # one byte to the node takes so long; measured each time
        self.look, self.waits, self.moved, self.over = now(), [], now(), False
        self.all_reports = []                                     # (value, time) of every byte that the computer took
        self.turn = cocotb.triggers.Lock()
        self.seen = (0, False)
        for x in partner.early:
            self._done(x)
        self.task = cocotb.start_soon(self._computer())
        cocotb.start_soon(self._watch())

    # ---- for the tests
    def command(self, payload, start=None, answer=None, note="", ready=None):
        start = self.rng.randrange(0x8000) if start is None else start
        c = Command(len(self.commands) + 1, payload, start, answer or Answer(), note, ready)
        self.commands.append(c)
        self.todo.extend((c, i) for i in range(len(c.bytes)))
        return c

    def random_command(self, n, answer=None, note="", ready=None):
        return self.command([self.rng.randrange(256) for _ in range(n)], None, answer, note, ready)

    def signs(self, *answers):
        """What the partner answers in the next signs of life; after them self.other_signs() gives the answer."""
        self.signs_next.extend(answers)

    # three functions for Command.ready
    def later(self, t_us):
        """The transfer of this byte begins t_us after the byte before it has come."""
        return lambda: self.flow[-1] + round(t_us * US)

    def over_at(self, t):
        """This byte has come (its transfer is over) at the time t."""
        return lambda: t - self.byte

    def behind(self, t_us):
        """This byte has come t_us (more than 0) after the end of the exchange of the command before the next one. The computer
        keeps off the link until that exchange begins; all earlier reports have been taken by then."""
        i = len(self.commands) - 1

        def when():
            c, x = self.commands[i], self.p.x
            if c.x is not None:
                end = c.x.end
            elif self.at == i and x is not None and c.complete(x.t0):
                end = x.t0 + (180 + 960 * (c.n + 3)) * NS
            else:
                return "still" if self.at == i and c.complete(now()) and not self.items else None
            return end + round(t_us * US) - self.byte
        when.sure = True
        return when

    def when_empty(self):
        """This byte begins when the node has taken all bytes before it: then it and three more go to the node in one go."""
        return lambda: 0 if self.room == 4 else None

    async def until(self, done):
        while not done():
            if self.p.dead:
                self.p.verdict()
            await Timer(500, "ns")

    async def pause(self, t_us):
        t = now() + round(t_us * US)
        await self.until(lambda: now() >= t)

    async def served(self):
        """Every command so far has had its exchange and every report has come."""
        await self.until(lambda: self.at == len(self.commands) and not (self.items or self.skip or self.p.x))

    async def signs_made(self, k=1):
        """k more signs of life have been made and their reports, if any, have come."""
        goal = self.made + k
        await self.until(lambda: self.made >= goal and not (self.items or self.skip or self.p.x))

    async def hold(self, t_us):
        """A slow computer: nothing moves in either direction."""
        async with self.turn:
            await self.pause(t_us)
        self.moved = self.held = now()

    async def finish(self, extra=90):
        """The end of a test: for a while nothing more may come, then everything that was broken is raised."""
        await self.served()
        await self.pause(extra)
        self.over = True
        await self.task
        self.p.verdict()

    # ---- the link
    async def _computer(self):
        while not self.over:
            async with self.turn:
                when = self._when()
                sure = when and hasattr(self.todo[0][0].ready[self.todo[0][1]], "sure")
                if when == "still":
                    await Timer(100, "ns")
                elif sure and when < now() + 30 * US or when and self.room and now() < when < now() + 30 * US:
                    if when > now():                      # no look at the chip shortly before a byte with an exact time
                        await Timer(when - now(), "ps")
                    await self._send()                    # sure: there is room, the command before has gone out on the wires
                    while self.room > 0 and self.todo and self._when() == 0:
                        await self._send()
                else:
                    await self._cycle()

    def _when(self):
        """The time at which the next byte may begin; 0: at once, None: nothing to send, or not known yet."""
        if not self.todo:
            return None
        c, i = self.todo[0]
        return c.ready[i]() if i in c.ready else 0

    async def _send(self):
        c, i = self.todo.popleft()
        c.began.append(now())
        await self.raw([0x20, c.bytes[i]])
        c.came.append(now())
        self.byte = c.came[-1] - c.began[-1]
        self.flow.append(now())
        self.room -= 1
        self.moved = now()

    async def _cycle(self):
        s = now()
        st = (await self.raw([0x03, 0, 0, 0, 0]))[4]
        n_out, n_in = st & 7, st >> 4 & 7
        self.room = 4 - n_in
        self._not_taken(s, n_out, n_in)
        if n_out == 0:
            self._nothing_there(s)
        elif not self.deaf:
            data = (await self.raw([0x21] + [0] * n_out))[1:]
            self.waits.append((self.look, now()))
            self.moved = self.last_byte = now()
            for b in data:
                self._report_byte(b, now())
            self.taken = now()
        if n_out and self.deaf:
            self.held = now()
        else:
            self.look = s
        while self.room and self.todo:
            when = self._when()
            if when is None or when == "still" or when > now():
                break
            await self._send()

    def _not_taken(self, s, n_out, n_in):
        """Section 9: the node takes each command byte at most 3000 us after the latest of its three moments."""
        if n_in and not (n_out or self.items or self.p.x) and self.p.end is not None:
            latest = max(self.flow[-n_in], self.p.end, self.taken)
            if s > latest + 3000 * US:
                self.p.stop("Section 9 (R16)", f"the node has not taken a command byte that came at {us(self.flow[-n_in])}; it takes "
                            f"each at most 3000 us after the latest of its three moments, here {us(latest)}")

    def _waited(self, since):
        """How long report bytes may have waited for the computer after this time: from the last look that did not show
        them until they were taken."""
        total, upto = 0, since
        for a, b in self.waits[-60:]:
            if b > upto:
                total += b - max(a, upto)
                upto = b
        return total

    # ---- the report bytes
    def _nothing_there(self, s):
        """A look at the chip that began at the time s shows no report byte."""
        overdue = [s > r.x.end + r.limit + self._waited(r.x.end) for r in self.items]
        if self.skip:                                     # out of step: in step again when nothing can come any more
            if now() - self.last_byte > 100 * US and all(overdue):
                self.items.clear()
                self.skip = False
        elif self.items and overdue[0]:
            r = self.items[0]
            r.late = True
            if s > r.x.end + r.limit + self._waited(r.x.end) + 300 * US:
                self.p.broken(f"{r.rules[r.got]} (R15)", f"report byte {r.got + 1} of {len(r.data)}, 0x{r.data[r.got]:02X}, has not come "
                              f"{us(s - r.x.end)} after the end of its exchange, the limit is {us(r.limit)}: {r.why}")
                self.items.popleft()
                self.skip = r.got > 0

    def _report_byte(self, b, t):
        self.all_reports.append((b, t))
        if self.skip:
            self.extra += 1
            if self.extra > 1000:
                self.p.stop("Section 9", "the node does not stop sending report bytes: 1000 since the one named first")
            return
        self.extra = 0
        if not self.items:
            self.p.broken(*self._no_cause(b))
            self.skip = True
            return
        r = self.items[0]
        i, want = r.got, r.data[r.got]
        if r.late:
            self.p.broken("R15", f"report byte {i + 1} of {len(r.data)}, 0x{b:02X}, came {us(t - r.x.end)} after the end of its exchange; "
                          f"the limit is 200+10r us = {us(r.limit)} and the time that report bytes waited for the computer, here at "
                          f"most {us(self._waited(r.x.end))}: {r.why}")
            r.late, r.limit = False, 10 ** 12
        if b == 0xE2 != want and i < r.head:              # only signs of life give it, not the exchange whose report is due
            rule, text = self._no_cause(b)
            self.p.broken(rule, f"{text}; due was 0x{want:02X}: {r.why}")
            self.skip = True
            return
        if b != want:
            before, rule = hexa(v for v, _ in self.all_reports[-7:-1]), r.rules[i]
            if self.held > r.x.end and "R27" not in rule:
                rule = "R27 or " + rule                   # the computer was slow since then: it may be lost or overtaken
            self.p.broken(rule, f"report byte {i + 1} of {len(r.data)} is 0x{b:02X} instead of 0x{want:02X}; the computer got "
                          f"{before} before it: {r.why}")
            if i < r.head:                                # not one of the payload bytes: the rest cannot be compared
                self.skip = True
                return
        r.got += 1
        if r.got == len(r.data):
            self.items.popleft()

    def _no_cause(self, b):
        x, text = self.last_x, f"the report byte 0x{b:02X} came although nothing had caused it; "
        if b == 0xE2 and x is not None:                   # only signs of life count, also if the last exchange was another one
            if self.e2_given:
                return "R21", text + f"0xE2 was due for the third missing sign of life only, and that was before: {self._told()}"
            return self._count_rule(), text + f"signs of life missing since the last right frame: {self.missing}; so far: {self._told()}"
        if self.p.x is not None and self.p.x.end is None:
            return "R15", text + f"the exchange that began at {us(self.p.x.t0)} has not ended yet"
        if x is None:
            return "Section 9", text + "there has been no exchange yet"
        if x.n:
            rule = "R11" if x.right else "R12 (R26)" if b == 0xE3 and x.flag else "R12"
            return rule, text + f"the report of the last exchange was complete: {x}"
        return ("R20" if x.right else "R26" if b == 0xE3 else "R21"), text + f"the last exchange: {x}"

    # ---- signs of life that are missing
    def _told(self):
        return ", ".join(self.story[-9:]) or "nothing"

    def _count_rule(self):
        """R21 for the count from the start of the node, R22 as long as 0xE2 has not shown yet that the last right frame set the
        count to 0, R23 after a wrong data exchange."""
        fresh = self.before is None
        unproven = not fresh and (self.before == 3 or 0 < self.before <= 3 - self.missing)
        return " or ".join(["R21"] * fresh + ["R22"] * unproven + ["R23"] * self.wrong_data) or "R21"

    def _right(self, what):
        self.before = self.missing
        self.missing, self.wrong_data, self.e2_given = 0, False, False
        self.story.append(what)

    # ---- one exchange
    last_x, other_signs, e2_given, extra, held = None, Answer, False, 0, 0     # held: when the computer was slow last

    def _choose(self, t0):
        """SEL has fallen. The partner does not know yet whether this is a data exchange; the computer does, mostly."""
        self.seen = (self.taken, bool(self.items))
        c = self._next()
        if c and c.complete(t0):
            return c.answer
        return self.signs_next[0] if self.signs_next else self.other_signs()

    def _next(self):
        return self.commands[self.at] if self.at < len(self.commands) else None

    def _done(self, x):
        self.last_x, self.moved = x, now()
        c = self._next()
        if x.n == 0:
            self._sign(x, c, x.before, *self.seen)
        elif c and c.complete(x.t0):
            self._data(x, c, x.before, *self.seen)
        else:
            old = self.commands[self.at - 1] if self.at else None
            if old and x.node == old.want and not old.x.right:
                self.p.broken("R12", f"the node repeats the exchange of {old} after a wrong partner frame: {x}", x.t0)
            elif c and c.began:
                self.p.broken("Section 9 (R16)", f"a data exchange starts before the last byte of its {c} has come: {x}", x.t0)
            else:
                self.p.broken("R16", f"a data exchange without a command: {x}, node {hexa(x.node)}", x.t0)
            self.skip = True

    def _sign(self, x, c, end, taken, waiting):
        p, base, first = self.p, max(end, taken), c.came[0] if c and c.came else None
        self.made += 1
        if self.signs_next and x.answer is self.signs_next[0]:
            self.signs_next.popleft()
        if taken <= end:
            self.interval = x.t0 - end
        if x.node != [0, 0, 0x3C]:
            p.broken("R18", f"the node's sign of life is {hexa(x.node)} instead of 00 00 3C: {x}", x.t0)
        if x.t0 - end < 1000 * US:
            p.broken("R17", f"a sign of life starts {us(x.t0 - end)} after the end of the last exchange; the text demands at least "
                     "1000 us", x.t0)
        if first is not None and x.t0 > first + 20 * US:
            p.broken("R19", f"a sign of life starts {us(x.t0 - first)} after the first byte of {c}; from this byte to the end of its "
                     "exchange none may start, except within 20 us after the byte", x.t0)
        elif (first is None or first > x.t0) and not waiting and x.t0 - base > 1100 * US:
            p.broken("R24" if self.missing == 3 else "R17", f"a sign of life starts {us(x.t0 - end)} after the end of the last exchange "
                     + (f"and {us(x.t0 - taken)} after the computer took the last report byte" if taken else "(no report so far)")
                     + "; the text demands at most 1100 us after the later one", x.t0)
        if x.right:
            self._right("a right sign of life")
            if x.flag:
                self.items.append(Report(x, [0xE3], ["R25"], f"0xE3 is due for the right partner frame with loss flag 1: {x}"))
            return
        self.story.append("a missing sign of life")
        if self.missing < 3:
            self.missing += 1
            if self.missing == 3:
                self.e2_given = True
                why = f"0xE2 is due for the third missing sign of life: {self._told()}"
                self.items.append(Report(x, [0xE2], [self._count_rule()], why))

    def _data(self, x, c, end, taken, waiting):
        p = self.p
        c.x, self.at = x, self.at + 1
        old = self.commands[self.at - 2] if self.at > 1 else None
        again = f"; this is the frame of command {old.number} again" if old and x.node == old.want != c.want else ""
        if x.n != c.n:
            p.broken("R4 (R16)", f"SEL rises after {x.n} payload bytes, but n = {c.n} in {c}{again}", x.sel)
        elif x.node[:2] != c.want[:2]:
            p.broken("R6", f"the node's header is {hexa(x.node[:2])} instead of {hexa(c.want[:2])} in {c}{again}", x.t0)
        elif x.node[2:-1] != c.want[2:-1]:
            p.broken("R7", f"the node's payload on the wire is {hexa(x.node[2:-1])} instead of {hexa(c.want[2:-1])} in {c}", x.t0)
        elif x.node[-1] != c.want[-1]:
            p.broken("R8", f"the node's check is {x.node[-1]:02X} instead of {c.want[-1]:02X} after {hexa(x.node[:-1])} in {c}", x.t0)
        latest, limit = max(c.came[-1], end, taken), 200 + 10 * (c.n + 3)
        if not waiting and x.t0 - latest > limit * US:
            p.broken("R14", f"SEL falls {us(x.t0 - latest)} after the latest of the three moments of section 9 (last byte of the command "
                     f"{us(c.came[-1])}, end of the last exchange {us(end)}, last report byte taken {us(taken) if taken else 'none'}); the text demands at "
                     f"most 200+10(n+3) = {limit} us in {c}", x.t0)
        if x.right:
            self._right("a right data exchange")
            data = [0xE3] * x.flag + [x.n] + x.data
            tried = c.note.split(":")[0].split(" ")[0]        # what this command is for, if the report shows it
            rules = ["R25"] * x.flag + [f"{tried} (R11)" if tried in ("R9", "R10", "R13", "R27") else "R11"] * (x.n + 1)
        else:
            self.wrong_data = True
            self.story.append("a wrong data exchange")
            data, rules = [0xE1], ["R27 (R12)" if c.note.startswith("R27") else "R12 (R26)" if x.flag else "R12"]
        self.items.append(Report(x, data, rules, f"{hexa(data)} is due for {c}: {x}"))

    async def _watch(self):
        """A node that does not go on."""
        while not self.over:
            await Timer(5, "us")
            p, c = self.p, self._next()
            if p.x is not None or p.end is None:
                continue
            if now() - max(self.moved, p.moved) > 9000 * US:
                p.stop("Sections 7 and 9", "nothing has moved on the wires and on the link for 9000 us")
            if self.items or self.skip or c and c.began and len(c.came) < len(c.bytes):
                continue
            base = max(p.end, self.taken)
            if c and c.began:
                if now() > max(base, c.came[-1]) + (200 + 10 * (c.n + 3) + 300) * US:
                    p.stop("R14", f"no exchange has started {us(now() - max(base, c.came[-1]))} after the latest of the three moments of "
                           f"section 9; at most 200+10(n+3) = {200 + 10 * (c.n + 3)} us are allowed for {c}")
            elif now() > base + 1400 * US:
                p.stop("R24" if self.missing == 3 else "R17", f"no sign of life has started {us(now() - base)} after the later of the end "
                       "of the last exchange and the moment when the computer took the last report byte; at most 1100 us are allowed")
