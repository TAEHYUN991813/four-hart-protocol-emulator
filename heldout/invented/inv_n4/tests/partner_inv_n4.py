# Tessel-4 상대 장치의 모형: 프레임을 받아 답하고, 노드가 지켜야 할 규칙과 시간을 R 번호로 판정
"""The partner of the Tessel-4 node, and the computer's side of the checks.

  p = Partner(side, power_up)      works from the moment it is made, on drive(), line(), level() and other() alone
      p.expect(payload, answers)   the next command that has to come, and what the partner does after each of its attempts
      p.log, p.delivered           the attempts that it saw (class Attempt), the payloads that it handed on
      p.faults                     what the node did wrong; with strict=True the first fault ends the test at once
  d = Desk(pc, p, bench)           sends commands and checks what hangs on the computer: the reports, their times, the first
      d.send(payload, *answers)    edge of each command. d.bad(...) sends a bad command; await d.finish() ends every test
      d.free_at                    set it to now() when a computer that did not fetch its reports begins to fetch again: the
                                   times of the reports count from then on, and a frame may wait for the report before it

Every message starts with the statement of section 8 that was broken. Times are whole ns, the limits are those of the text;
they need no margin, because the bench shows an edge at the very time at which the node makes it. Only two moments are not
seen so exactly: power-up (POWER_SLACK), and what happens in the two queues of the chip (Link). There the tests take the
earliest or the latest time that is possible, whichever is better for the node."""
from functools import partial

import cocotb
from cocotb.triggers import Event, First, Timer
from cocotb.utils import get_sim_time

CK, D = 0, (1, 2, 3, 4)          # P0 = CK, P1 = D0, P2 = D1, P3 = D2, P4 = D3
US = 1000                        # ns
HALF = (4900, 5100)              # every high and every low time of CK
CHANGE = (800, 1200)             # a data change of the node, after the rising edge
SPREAD = 60                      # from the first of the four data wires to the last
RESEND = (30 * US, 100 * US)     # last falling edge to the first rising edge of a resend
AFTER_OK, AFTER_FAIL, AFTER_POWER = 30 * US, 1000 * US, 1000 * US
AFTER_BYTE, START, REPORT = 5 * US, 500 * US, 500 * US
NEW_FRAME, FORGET = 20 * US, 500 * US
POWER_SLACK = 1 * US             # power-up is known to 1 us: the program starts up to 0.3 us before the 50 us of start_node()
BYTE_SLACK = 1 * US              # a byte of the computer is in the queue of the chip at most so long after Link.entered
SILENCE = 2500 * US              # nothing moves for longer than any pause of the text (1500 us and a report): give up
SETTLE = 150 * US                # watched after the last change; a wrong resend comes within 100 us
RIGHT = "right"                  # 0x6 for SEQ 0, 0x9 for SEQ 1
FREE = (None,) * 4


def now():
    return round(get_sim_time("ns"))


def us(t):
    return f"{t / US:.2f} us"


def show(x):
    return "nothing" if x is None else str(x)


# ---- the frame

def crc5(data):
    r = 0x1F
    for byte in data:
        for i in range(8):
            f = (byte >> i & 1) ^ (r >> 4 & 1)
            r = (r << 1) & 0x1F
            if f:
                r ^= 0x1D
    return r


def table_order(n):
    return [i for c in range(8) for i in range(c, n, 8)]


def frame_bytes(payload, seq):
    n = len(payload)
    return [n, seq, crc5([n, seq])] + [payload[i] for i in table_order(n)] + [sum(payload) % 255]


def swapped(data):
    return [(b & 15) << 4 | b >> 4 for b in data]


def mirrored(data):
    return [int(f"{b >> 4:04b}"[::-1], 2) << 4 | int(f"{b & 15:04b}"[::-1], 2) for b in data]


def not_good(data):
    """Section 6: why the partner discards this frame, or None."""
    if not 1 <= data[0] <= 64:
        return f"R5: LEN is {data[0]}, allowed are 1 to 64"
    if data[1] > 1:
        return f"R5: SEQ is {data[1]:#04x}, only bit 0 may be set"
    if data[2] != crc5(data[:2]):
        return f"R5: the CRC byte is {data[2]:#04x}, for LEN {data[0]:#04x} and SEQ {data[1]:#04x} it is {crc5(data[:2]):#04x}"
    if data[-1] != sum(data[3:-1]) % 255:
        return f"R7: SUM is {data[-1]:#04x}, the payload gives {sum(data[3:-1]) % 255:#04x}"
    return None


# ---- what is planned and what was seen

class Answer:
    """What the partner does on D0..D3 after a frame. slots {k: nibble}: drive the nibble in window slot Wk, release it in the
    slot after it. A right partner has one k from 1 to 20 with RIGHT; {} means that its answer is lost. Only a wrong partner
    uses other nibbles, slot 0 (the turn slot), two slots in a row, or late: a nibble at rest, after the end of the window.

    drive and release: rising edge to the first wire that changes. spread: first wire to last. down: D3 first."""

    def __init__(self, slots=None, drive=1000, release=1000, spread=0, down=False, late=None):
        assert 300 <= drive <= drive + spread <= 1500 and 300 <= release <= release + spread <= 1500 and spread <= SPREAD
        self.slots, self.drive, self.release, self.spread = slots or {}, drive, release, spread
        self.pins, self.late = D[::-1] if down else D, late

    def decides(self, seq):
        """(k, nibble) of the first window value other than 0xF, or None."""
        for k in sorted(self.slots):
            nibble = self.nibble(k, seq)
            if k > 0 and nibble != 15:
                return k, nibble
        return None

    def nibble(self, k, seq):
        return right(seq) if self.slots[k] == RIGHT else self.slots[k]


def right(seq):
    return 0x9 if seq else 0x6


class Order:
    """One command that has to come over the wires."""

    def __init__(self, payload, seq, answers):
        self.payload, self.seq, self.frame = list(payload), seq, frame_bytes(payload, seq)
        self.answers = list(answers) or [Answer({3: RIGHT})]
        ends = [a.decides(seq) for a in self.answers]
        good = [e is not None and e[1] == right(seq) for e in ends]
        self.ok = True in good
        self.tries = good.index(True) + 1 if self.ok else 4
        assert len(self.answers) == self.tries, "a test must say what the partner does after each attempt, and no more"


class Attempt:
    """One attempt as the partner saw it."""

    def __init__(self, order, number, rise, earliest):
        self.order, self.number, self.rise, self.earliest = order, number, rise, earliest
        self.fall, self.slots, self.nibbles, self.answer, self.ok = None, 0, [], None, False
        self.why = "R14"                 # the statement at stake if this attempt fails and no resend comes


class Partner:
    def __init__(self, side, power_up=None, strict=True, blind=False):
        """blind: no command is expected, every good frame is answered in W3 (section 6 and nothing else)."""
        self.side, self.strict, self.blind = side, strict, blind
        self.power_up = now() if power_up is None else power_up
        self.orders, self.log, self.delivered, self.repeats, self.faults = [], [], [], 0, []
        self.idle_rule = "R1"            # broken by a frame that nobody asked for
        self.done = 0                    # orders that are finished
        self.limit = 8                   # a partner that is not strict notes so many faults and then stops
        self.state = "new"               # how the last attempt ended: new (none yet), ok, again, failed
        self.known = None                # the SEQ bit of the last delivered frame
        self.last_change, self.last_fall = now(), None
        self.slot, self.end, self.held, self.driving = 0, None, FREE, None
        self._edges, self._moves, self._mine, self._wake, self._said = [], [], {}, Event(), False
        self._seen, self._looked, self._hidden = FREE, now(), []
        for task in (*(self._listen(pin) for pin in (CK, *D)), self._run()):
            cocotb.start_soon(task)

    def expect(self, payload, answers=()):
        self.orders.append(Order(payload, len(self.orders) & 1, answers))
        return len(self.orders) - 1

    @property
    def busy(self):
        return self.state in ("again", "on") or self.done < len(self.orders)

    # ---- the wires

    async def _listen(self, pin):
        """Notes every change of one wire with its time; the partner's own changes are left out."""
        line = self.side.line(pin)
        while True:
            await line.value_change
            t = self.last_change = now()
            if pin == CK:
                self._edges.append((t, self.side.level(CK)))
                self._wake.set()
            elif self._mine.get(pin) != t:
                self._moves.append((t, D.index(pin)))

    async def _edge_by(self, t):
        """True as soon as CK has changed, False if time t comes first."""
        while not self._edges:
            left = t - now()
            if left <= 0:
                return False
            self._wake.clear()
            await First(self._wake.wait(), Timer(left, "ns"))
        return True

    def _next(self):
        t, level = self._edges.pop(0)
        if not level:
            self.last_fall = t
        return t

    def _put(self, pin, level):
        self._mine[pin] = now()
        self.side.drive(pin, level)

    def _node(self):
        """What the node drives on D0..D3."""
        return tuple(self.side.other(p) for p in D)

    def _here(self):
        a = self.log[-1] if self.log else None
        return f"command {a.order + 1}, attempt {a.number}, slot {self.slot}{self._window()}, at {us(now())}" if a else f"at {us(now())}"

    def _window(self):
        w = -1 if self.end is None else self.slot - self.end - 1
        return "" if w < 0 else " (turn slot)" if w == 0 else f" (W{w})" if w <= 20 else " (closing slot)"

    # ---- the partner's life

    async def _run(self):
        while len(self.faults) < self.limit:
            try:
                await self._rest()
                await self._attempt()
            except AssertionError as e:
                self.faults.append(str(e))
                if self.strict:
                    raise
                self._said = self.state != "on"          # a fault at rest is noted once
                await self._ignore()

    async def _ignore(self):
        """Section 6, any other frame: no drive, and no clock counts until CK has been low for 20 us."""
        for pin in D:
            self._put(pin, None)
        while True:
            while self._edges:
                self._next()
            high = self.side.level(CK)
            limit = now() + NEW_FRAME if high or self.last_fall is None else self.last_fall + NEW_FRAME - 1
            if not await self._edge_by(limit) and not high:
                break
        self._moves.clear()
        if self.state == "on":
            self._over(False)

    def _over(self, ok):
        """The attempt is over, and this is what the node has to think of it."""
        a = self.log[-1]
        a.fall, a.ok = self.last_fall, ok
        self.state = "ok" if ok else "again" if a.number < 4 else "failed"
        self.done += self.state != "again"

    # ---- between the attempts

    def _check_rest(self):
        ck, data = self.side.other(CK), self._node()
        moves, self._moves = self._moves, []
        if self._said:
            return
        assert ck == 0, f"R1: at rest the node must drive CK low, it drives {show(ck)} ({self._rest_name()}, at {us(now())})"
        for i, x in enumerate(data):
            assert x is None, f"R1: at rest the node must release D{i}, it drives {x} ({self._rest_name()}, at {us(now())})"
        for t, i in moves:
            raise AssertionError(f"R1, R3: the node changes D{i} while CK is at rest ({self._rest_name()}, at {us(t)})")

    def _rest_name(self):
        return f"after attempt {self.log[-1].number} of command {self.log[-1].order + 1}" if self.log else "before the first frame"

    async def _rest(self):
        """From the end of an attempt to the next rising edge, whose time is checked."""
        self.slot, self.end = 0, None
        while not self._edges:
            self._check_rest()
            if self.state == "again" and not self.blind and now() - self.last_fall >= 2 * RESEND[1]:
                a = self.log[-1]
                self.state, self.done = "failed", self.done + 1
                raise AssertionError(f"{a.why}: attempt {a.number} of command {a.order + 1} failed ({self._ending(a)}), but no resend has "
                                     f"started 200 us after its last falling edge at {us(a.fall)}; allowed are 30 to 100 us")
            await self._edge_by(now() + 10 * US)
        rise = self._next()
        for t, i in self._moves:
            raise AssertionError(f"R1, R3: the node changes D{i} before the first rising edge of a frame, at {us(t)}")
        self._drives_ck()
        gap = rise - (self.power_up if self.last_fall is None else self.last_fall)
        last = self.log[-1] if self.log else None
        if self.blind:
            assert last is None or gap >= NEW_FRAME, f"R2: a rising edge {us(gap)} after the last falling edge is no new frame (section 6), at {us(rise)}"
        earliest = None if self.blind else self._earliest(rise, gap, last)
        if self.last_fall is None or gap >= FORGET:
            self.known = None
        if not self.blind and self.done >= len(self.orders):
            rule = "R9, R10" if last and self.state == "ok" and gap <= RESEND[1] else self.idle_rule
            raise AssertionError(f"{rule}: a frame starts that no command asks for, {us(gap)} after {self._ending(last) if last else 'power-up'} (at {us(rise)})")
        self.log.append(Attempt(self.done, last.number + 1 if self.state == "again" else 1, rise, earliest))
        self.state, self._said = "on", False

    def _earliest(self, rise, gap, last):
        """Checks that a frame does not start too early, and returns the earliest time that the wires allow."""
        if last and gap <= 10 * US:
            what = "R13: CK goes on after W20" if not last.answer else f"{'R9' if last.ok else 'R11'}, R12: CK goes on after the closing slot"
            raise AssertionError(f"{what} ({self._ending(last)}): one more rising edge {us(gap)} after the last falling edge, at {us(rise)}")
        if self.state == "new":
            assert gap >= AFTER_POWER - POWER_SLACK, f"R22: the first rising edge comes {us(gap)} after power-up, allowed is 1000 us or later"
            return self.power_up + AFTER_POWER + POWER_SLACK
        if self.state == "again":
            rule = "R14" if last.why == "R14" or gap < RESEND[0] else f"{last.why}, R14"
            assert RESEND[0] <= gap <= RESEND[1], f"{rule}: the resend starts {us(gap)} after the last falling edge, allowed are 30 to 100 us (at {us(rise)})"
            return last.fall + RESEND[0]
        if self.state == "ok":
            assert gap >= AFTER_OK, f"R22: after a success the next frame starts {us(gap)} after the last falling edge, allowed is 30 us or later (at {us(rise)})"
            return last.fall + AFTER_OK
        rule = "R19" if gap > RESEND[1] else "R15, R19" if self.done < len(self.orders) else "R15"
        assert gap >= AFTER_FAIL, (f"{rule}: a rising edge {us(gap)} after the fourth failed attempt; there is no fifth "
                                   f"attempt, and the next command waits for 1000 us (at {us(rise)})")
        return last.fall + AFTER_FAIL

    @staticmethod
    def _ending(a):
        return f"nibble {a.answer[1]:#x} in W{a.answer[0]}" if a.answer else "no answer"

    # ---- one attempt

    async def _attempt(self):
        me = self.log[-1]
        order = None if self.blind else self.orders[me.order]
        plan = order.answers[me.number - 1] if order and me.number <= len(order.answers) else Answer({3: RIGHT})
        self.held, self.driving, self.slot = FREE, None, 0
        start, closing = me.rise, False
        while True:
            self.slot += 1
            me.slots = self.slot
            w = -1 if self.end is None else self.slot - self.end - 1            # 0 = turn slot, 1 to 20 = W1 to W20
            acts = self._acts(plan, w, me) if w >= 0 else []
            looks = [(790, self._still), (1210, self._hold), (3000, self._drives_ck), (4850, self._drives_ck)]
            if self.slot == 1 or w == 0:
                looks += [(at, self._look) for at in range(810, 1210, 20)]
            fall = await self._half(start, 1, looks + acts, "R2", "CK stays high")
            self._check_data(start)
            missing = "R2", "CK stops inside the frame"
            if w < 0:
                me.nibbles.append(sum(self.side.level(p) << i for i, p in enumerate(D)))
                if self.slot == 2:
                    self.end = 2 * self._length(me, order) + 8
                if self.slot == self.end:
                    self._take_frame(me, order)
                    missing = "R8, R13", "CK stops before the turn slot"
            elif closing:
                break
            elif w and self.driving not in (None, 15):
                me.answer, closing = (w, self.driving), True
                other = self.driving == right(1 - me.seq)
                me.why = "R10" if other else "R11"
                missing = f"{'R10, R11' if self.driving != right(me.seq) else 'R9'}, R12", f"no closing slot follows nibble {self.driving:#x} in W{w}"
            elif w == 20:
                break
            else:
                missing = "R13", f"CK stops after {'W' + str(w) if w else 'the turn slot'} although there was no answer"
            start = await self._half(fall, 0, [(2500, self._still)], *missing)
            for t, i in self._moves:
                raise AssertionError(f"{self._data_rule()}: the node changes D{i} {us(t - fall)} after the falling edge ({self._here()})")
        await self._wrong_end(plan, fall)
        self._over(me.answer is not None and me.answer[1] == right(me.seq))

    async def _half(self, start, level, acts, rule, what):
        """One half of a slot: does the acts at their times after `start`, then takes the edge that ends the half."""
        for at, act in sorted(acts, key=lambda x: x[0]):
            if await self._edge_by(start + at):
                break
            act()
        if not await self._edge_by(start + NEW_FRAME - 1):
            raise AssertionError(f"{rule}: {what}: no edge within 20 us ({self._here()})")
        t = self._next()
        name = "high" if level else "low"
        assert HALF[0] <= t - start <= HALF[1], f"R2: a {name} time of CK is {us(t - start)}, allowed are 4.9 to 5.1 us ({self._here()})"
        return t

    def _acts(self, plan, w, me):
        """The changes that the partner makes in this slot."""
        nibble = plan.nibble(w, me.seq) if w in plan.slots else None
        if nibble is None and self.driving is None:
            return []
        at = plan.release if nibble is None else plan.drive
        acts = [(at + plan.spread * k // 3, partial(self._put, pin, None if nibble is None else nibble >> D.index(pin) & 1))
                for k, pin in enumerate(plan.pins)]
        return acts + [(at + plan.spread, partial(setattr, self, "driving", nibble))]

    async def _wrong_end(self, plan, fall):
        """A wrong partner: it still drives in the closing slot, or it begins after the window."""
        for at, nibble in ((7 * US, plan.late), (17 * US, None)) if plan.late is not None else ((2 * US, None),) if self.driving is not None else ():
            while now() < fall + at:
                await Timer(fall + at - now(), "ns")
            for i, pin in enumerate(D):
                self._put(pin, None if nibble is None else nibble >> i & 1)
        self.driving = None

    # ---- what the node does on D0..D3

    def _data_rule(self):
        return "R3" if self.end is None or self.slot <= self.end + 1 else "R8"

    def _drives_ck(self):
        assert self.side.other(CK) == 1, f"R1: the node must always drive CK, while it is high it drives {show(self.side.other(CK))} ({self._here()})"

    def _look(self):
        """A data wire at 1 shows nothing when the node takes it or leaves it. Notes the two looks between which that happens."""
        seen = self._node()
        self._hidden += [(self._looked, now()) for a, b in zip(self._seen, seen) if a != b]
        self._seen, self._looked = seen, now()

    def _still(self):
        """No change since the last look: also one that the wire does not show, like the release of a wire at 1."""
        seen = self._node()
        self._seen, self._looked, self._hidden = seen, now(), []
        for i in range(4):
            assert seen[i] == self.held[i], (f"{self._data_rule()}: the node goes from {show(self.held[i])} to {show(seen[i])} on D{i} outside of 0.8 to "
                                             f"1.2 us after the rising edge ({self._here()})")

    def _hold(self):
        self._look()
        self.held = self._seen
        self._drives_ck()

    def _check_data(self, rise):
        """At the falling edge: when the node changed its data in this slot, and what it drives now."""
        moves, self._moves = self._moves, []
        for t, i in moves:
            assert self._data_rule() == "R3", f"R8: the node changes D{i} after its release ({self._here()})"
            assert CHANGE[0] <= t - rise <= CHANGE[1], f"R3: the node changes D{i} {us(t - rise)} after the rising edge, allowed are 0.8 to 1.2 us ({self._here()})"
        times = [(t, t) for t, i in moves] + self._hidden        # each change lies between two times
        if times:
            spread = max(a for a, b in times) - min(b for a, b in times)
            assert spread <= SPREAD, f"R3: the node changes its data wires over {spread} ns or more, allowed are 60 ns ({self._here()})"
        self._still()
        for i, x in enumerate(self.held):
            if self.end is None or self.slot <= self.end:
                assert x is not None, f"R8: the node does not drive D{i}; it drives D0..D3 until it releases them in slot 2N+9 ({self._here()})"
            else:
                assert x is None, f"R8: the node drives {x} on D{i}, which it releases in slot 2N+9 ({self._here()})"

    # ---- the frame

    def _again(self, me, seen):
        """The nibbles seen are those of the attempt before, which had the right answer."""
        old = self.log[-2] if len(self.log) > 1 else None
        return me.number == 1 and old and old.ok and old.nibbles[:len(seen)] == seen and (
            f"R9, R10: the frame that had the right answer ({self._ending(old)}) is sent again ({self._here()})")

    def _follow(self, me):
        """The frame of the next command."""
        return self.orders[me.order + 1].frame if me.order + 1 < len(self.orders) else []

    def _skipped(self, me):
        old = self.log[-2]
        return f"{old.why}: the next command follows, although attempt {old.number} failed ({self._ending(old)})"

    def _length(self, me, order):
        """LEN tells where the frame ends."""
        n = me.nibbles[0] | me.nibbles[1] << 4
        assert 1 <= n <= 64 or [n] in (swapped(order.frame[:1]) if order else [], mirrored(order.frame[:1]) if order else []), (
            f"R5, R20: LEN is {n:#04x}, allowed are 0x01 to 0x40 ({self._here()})")
        if order and n != order.frame[0]:
            want = order.frame[0]
            for name, other in (("the high nibble comes first", swapped([want])), ("D0 carries the highest bit", mirrored([want]))):
                assert [n] != other, f"R4: LEN is {n:#04x} instead of {want:#04x}: {name} ({self._here()})"
            assert not self._again(me, me.nibbles), self._again(me, me.nibbles)
            assert me.number == 1 or [n] != self._follow(me)[:1], self._skipped(me)
            raise AssertionError(f"{'R14' if me.number > 1 else 'R5'}: LEN is {n:#04x}, the command has {want:#04x} bytes ({self._here()})")
        return n

    def _take_frame(self, me, order):
        """The frame is complete: compare it with the command, then do what section 6 says."""
        data = [a | b << 4 for a, b in zip(me.nibbles[::2], me.nibbles[1::2])]
        if order and data != order.frame:
            raise AssertionError(f"{self._differs(me, data, order.frame)} ({self._here()})")
        why = not_good(data)
        assert why is None, f"{why} ({self._here()})"
        me.seq = data[1]
        payload = [None] * data[0]
        for i, b in zip(table_order(data[0]), data[3:-1]):
            payload[i] = b
        if self.known == me.seq:
            self.repeats += 1
        else:
            self.known = me.seq
            self.delivered.append(payload)

    def _differs(self, me, data, want):
        """Which statement a frame breaks that is not the wanted one."""
        at = next(i for i, (a, b) in enumerate(zip(data, want)) if a != b)
        names = ["LEN", "SEQ", "CRC"] + [f"payload byte {i}" for i in table_order(want[0])] + ["SUM"]
        text = f"byte {at + 1} of the frame ({names[at]}) is {data[at]:#04x}, it must be {want[at]:#04x}"
        if me.number > 1:
            if data == self._follow(me):
                return self._skipped(me)
            return f"R14: the resend differs from the frame before: {text}"
        if self._again(me, me.nibbles):
            return self._again(me, me.nibbles)
        for a, b in ((data, want), (data[3:-1], want[3:-1])):
            if a != b and a == swapped(b):
                return f"R4: the high nibble comes first: {text}"
            if a != b and a == mirrored(b):
                return f"R4: D0 carries the highest bit: {text}"
        if at == 1:
            return f"{'R18' if data[1] < 2 else 'R5'}: {text}"
        if at == 2:
            return f"R5: {text}"
        if at == len(want) - 1:
            return f"R7: {text}"
        return f"R6: the payload comes in {'another order than the table' if sorted(data[3:-1]) == sorted(want[3:-1]) else 'other bytes'}: {text}"


# ---- the computer's side

class Link:
    """Listens on the way between the computer and the chip.

    entered: when each byte of the computer came into the queue of the chip, at the earliest; that is when the node received it.
    sent: two times for each byte of the reports. At the first one the node had not yet handed it over, at the second one it had.
    So the way to the computer does not count."""

    def __init__(self, pc, bench=None):
        owner, name = (pc, "raw") if hasattr(pc, "raw") else (bench, "xfer")
        self._xfer = getattr(owner, name)
        setattr(owner, name, self.xfer)
        if bench is not None:
            bench.xfer = self.xfer
        self.entered, self.sent, self.last = [], [], now()
        self._fetched, self._looked = 0, now()

    async def xfer(self, data):
        begin = now()
        back = await self._xfer(data)
        if data[0] == 0x20:
            self.entered.append(now() - (now() - begin) // 8)        # the last bit is in a little before the end
        elif data[0] == 0x21:
            self._fetched += len(data) - 1
        elif data[0] == 0x03 and len(data) > 4:
            there = self._fetched + (back[4] & 7)
            self.sent += [(self._looked, now())] * (there - len(self.sent))
            self._looked = begin
        if data[0] in (0x20, 0x21):
            self.last = now()
        return back


class Job:
    """One command of the computer: the report that it must bring, the byte that completes it (or is bad), its order."""

    def __init__(self, name, rule, report, last, order=None):
        self.name, self.rule, self.report, self.last, self.order = name, rule, report, last, order


class Desk:
    def __init__(self, pc, partner, bench=None):
        self.pc, self.partner, self.link = pc, partner, Link(pc, bench)
        self.jobs, self.count, self.free_at, self.bad_rules = [], 0, 0, set()

    # ---- commands. order() and bad_order() only register one and return its bytes, for a test that feeds them itself

    def order(self, payload, *answers):
        assert 1 <= len(payload) <= 64 and set(payload) <= set(range(256)), "a test must send 1 to 64 bytes"
        i = self.partner.expect(payload, answers)
        o = self.partner.orders[i]
        self._job(f"01 {len(payload):02X} and {len(payload)} bytes", "R16" if o.ok else "R17", [0x10, o.tries] if o.ok else [0x11, 4], len(payload) + 2, i)
        return [0x01, len(payload), *payload]

    def bad_order(self, *data):
        rule = "R20" if len(data) == 2 else "R21"
        self.bad_rules.add(rule)
        self.partner.idle_rule = ", ".join(sorted(self.bad_rules))
        self._job("bad command " + " ".join(f"{b:02X}" for b in data), rule, [0x1F, data[-1]], len(data))
        return list(data)

    def _job(self, name, rule, report, length, order=None):
        self.count += length
        self.jobs.append(Job(name, rule, report, self.count - 1, order))

    def send(self, payload, *answers):
        self.pc.out += self.order(payload, *answers)

    def bad(self, *data):
        self.pc.out += self.bad_order(*data)

    async def pour(self, data):
        """A fast computer: it pushes the bytes as soon as the chip has room for them."""
        async with self.pc.lock:
            await self.push(data)

    async def push(self, data, fetch=True):
        """The same for a test that holds pc.lock. Without fetch the computer leaves all reports in the chip; then only five
        bytes fit for sure, the first one and four in the queue, because the node may wait to hand over a report."""
        data, start = list(data), now()
        while data:
            n_in, n_out = await self.look()
            if fetch and n_out:
                self.pc.got += (await self.link.xfer([0x21] + [0] * n_out))[1:]
            self.check()
            for _ in range(min(4 - n_in, len(data))):
                await self.link.xfer([0x20, data.pop(0)])
            self.not_silent(start)

    async def fill(self, data):
        """For a test that holds pc.lock: pushes what the queue of the chip can take now, fetches nothing, and returns the rest."""
        room = 4 - (await self.look())[0]
        for byte in data[:room]:
            await self.link.xfer([0x20, byte])
        return data[room:]

    async def look(self):
        """How many bytes wait in the two queues of the chip: from the computer, for the computer. Only while pc.lock is held."""
        counts = (await self.link.xfer([0x03, 0, 0, 0, 0]))[4]
        return counts >> 4 & 7, counts & 7

    # ---- the end of a test

    def moved(self):
        """The last change on the wires or the last byte, whichever is later."""
        return max(self.partner.last_change, self.link.last)

    def not_silent(self, start):
        """Ends a wait that began at `start`. It may begin long after the last byte, if the computer itself has made a pause."""
        assert now() - max(self.moved(), start) < SILENCE, self._nothing()

    def check_reports(self):
        """The reports so far, in the order of the commands."""
        got = list(self.pc.got)
        assert len(got) <= 2 * len(self.jobs), f"R16, R17: {len(got)} bytes came back for {len(self.jobs)} commands, the last are {bytes(got[-4:]).hex(' ')}"
        for i, job in enumerate(self.jobs[:len(got) // 2]):
            have = got[2 * i:2 * i + 2]
            assert have == job.report, (f"{self._blame(job, have)}: the report of command {i + 1} ({job.name}) is {bytes(have).hex(' ')}, "
                                                    f"it must be {bytes(job.report).hex(' ')}")

    def check(self, go_on=False):
        assert go_on or not self.partner.faults, self.partner.faults[0]
        self.check_reports()

    def _blame(self, job, have):
        """The statement behind a wrong report: a failed attempt that is called good, or the other way round, breaks the rule
        about the answer in the first place. A good command that is called bad was not read from its first byte, because the bad
        one before it took too much or too little."""
        if have[0] == 0x1F and job.order is not None and self.bad_rules:
            return f"{', '.join(sorted(self.bad_rules))}, {job.rule}"
        tries = [a for a in self.partner.log if a.order == job.order and a.fall] if job.order is not None else []
        if tries and (have == [0x10, tries[-1].number] or have[0] == 0x11 and tries[-1].number < 4) and not tries[-1].ok:
            return f"{tries[-1].why}, {job.rule}"
        return f"R9, R10, {job.rule}" if tries and tries[-1].ok and have[0] == 0x11 else job.rule

    def _nothing(self):
        p, n = self.partner, len(self.pc.got) // 2
        text = f"nothing has moved for {us(now() - self.moved())} (at {us(now())})"
        if n < len(self.jobs) and (self.jobs[n].order is None or self.jobs[n].order < p.done):
            job = self.jobs[n]
            return f"{job.rule}, R23: no report for command {n + 1} ({job.name}), {text}"
        return f"R22: no frame for command {p.done + 1} on the wires, {text}"

    async def finish(self, go_on=False):
        """Waits for everything that was asked for, then for silence, and checks the times. go_on: a partner that is not
        strict may have noted faults."""
        pc, p, start = self.pc, self.partner, now()
        while len(pc.got) < 2 * len(self.jobs) or p.busy or pc.out or now() - self.moved() < SETTLE:
            self.check(go_on)
            self.not_silent(start)
            await Timer(5, "us")
        self.check(go_on)
        self.check_times()
        want = [o.payload for o in p.orders]
        assert p.blind or p.delivered == want, f"R14, R18: the partner delivered {len(p.delivered)} payloads for {len(want)} commands, or other ones"

    def check_times(self):
        at = [round(t * US) for t in self.pc.got.at]
        finished, ready = 0, now()                         # the report before this one: when it had reached the computer, and from when on it existed
        for i, job in enumerate(self.jobs):
            name = f"command {i + 1} ({job.name})"
            came = self.link.entered[job.last]             # the last byte of the command, or the offending one
            if job.order is not None:
                tries = [a for a in self.partner.log if a.order == job.order]
                rise, early = tries[0].rise, came + AFTER_BYTE
                late, since = max(came + BYTE_SLACK + AFTER_BYTE, tries[0].earliest) + START, f"the last byte came at {us(came)}"
                if ready < self.free_at < self.link.sent[2 * i - 1][1] and finished + START > late:      # section 7: that report had to wait for the computer
                    late, since = finished + START, f"the report before it had reached the computer at {us(finished)}"
                assert rise >= early, f"R22: the first rising edge of {name} comes {us(early - rise)} too early, at {us(rise)}; the last byte came at {us(came)}"
                assert rise <= late, f"R22: the first rising edge of {name} comes {us(rise - late)} too late, at {us(rise)}; {since}"
                cause = ready = tries[-1].fall
                assert self.link.sent[2 * i][1] > cause, f"R23: the node hands over the report of {name} before the last falling edge at {us(cause)}"
            else:
                cause, ready = max(came + BYTE_SLACK, finished), came
            after, limit = self.link.sent[2 * i + 1][0], max(cause, self.free_at) + REPORT
            assert after <= limit, f"R23: the report of {name} is not yet handed over {us(after - limit + REPORT)} after its cause, allowed are 500 us (at {us(after)})"
            finished = at[2 * i + 1]
