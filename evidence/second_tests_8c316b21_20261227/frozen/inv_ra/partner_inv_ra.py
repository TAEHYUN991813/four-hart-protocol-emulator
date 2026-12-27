# 지어낸 버스 inv_ra 의 상대(partner) 모형: 프레임을 밀어 넣고 가져오면서 노드가 규격대로 하는지 시각까지 검사
"""The partner of protocol inv_ra and the computer behind the node, as the text spec.md describes them.

  p = Partner(side, pc, seed)      side: drive(pin, level or None), line(pin), level(pin), other(pin)
  p.send(0x53, 2, 0xA5, 0x5A)      bytes of the computer
  await p.push(frame(POLL, s=0))   pushes a frame at the first moment that the text allows (or later: at=...)
  await p.fetch()                  fetches the answer and compares it with the one that the text demands
  await p.finish()                 last reports, then the verdict: raises if a statement was broken

Class Law follows sections 4 to 8 beside the node: it knows which answer and which reports are due. Every broken
statement becomes a line "R3 broken at 1234.56 us, frame 5 (...): the text demands ...; seen: ...". The test goes on
after it as long as the wires still make sense, so that one run shows all of them. All times inside are in ns."""
import random

import cocotb
from cocotb.triggers import Event, First, ReadOnly, Timer
from cocotb.utils import get_sim_time

REQ, ACK, D = 0, 1, (2, 3, 4, 5)                     # node pins (section 1): P0 REQ, P1 ACK, P2-P5 D0-D3
DATA, POLL, ACKF, IDLE, NAK = 1, 2, 3, 4, 5          # TYPE (section 3)
NAMES = {DATA: "DATA", POLL: "POLL", ACKF: "ACK", IDLE: "IDLE", NAK: "NAK"}
US, MS = 1000, 1000000
COMPUTER = 100 * US                                  # a byte needs up to 60 us from the program to pc.got (BENCH.md)


def now():
    return round(get_sim_time("ns"))


# ---- frames (section 3)
def crc12(h0, length):
    reg = 0xFFF
    for byte in (h0, length):
        for i in range(8):
            f = (reg >> 11 ^ byte >> i) & 1
            reg = reg << 1 & 0xFFF
            if f:
                reg ^= 0x807
    return reg


def nibbles(*data):
    return [x for b in data for x in (b & 15, b >> 4)]


def frame(kind, s=0, payload=(), e=0, bits=0, n=None, crc=0, total=0):
    """The symbols of a frame. For wrong ones: bits = more bits of H0, n = another LEN, crc and total = bits to invert."""
    h0 = kind | s << 4 | e << 5 | bits
    n = len(payload) if n is None else n
    c = crc12(h0, n) ^ crc
    return nibbles(h0, n) + [c & 15, c >> 4 & 15, c >> 8] + nibbles(*payload) + nibbles(sum(payload) % 255 ^ total)


def show(sym):
    """A frame in words, for the messages."""
    if len(sym) < 7:
        return f"{len(sym)} symbols {''.join(f'{x:X}' for x in sym)}"
    h0, n, crc = sym[0] | sym[1] << 4, sym[2] | sym[3] << 4, sym[4] | sym[5] << 4 | sym[6] << 8
    body = [a | b << 4 for a, b in zip(sym[7::2], sym[8::2])]
    text = f"{NAMES.get(h0 & 15, 'TYPE %d' % (h0 & 15))} S={h0 >> 4 & 1} E={h0 >> 5 & 1} N={n}"
    text += f", {len(sym)} symbols: {h0:02X} {n:02X} CRC {crc:03X}" + (" (wrong)" if crc != crc12(h0, n) else "")
    text += " rest " + " ".join(f"{b:02X}" for b in body[:6]) + (" .. " + " ".join(f"{b:02X}" for b in body[-3:]) if len(body) > 6 else "")
    return text


def field(i, n):
    """The name of symbol i (from 0) of a frame with N = n."""
    head = ["H0 low", "H0 high", "LEN low", "LEN high", "CRC 3..0", "CRC 7..4", "CRC 11..8"]
    if i < 7:
        return head[i]
    if i < 7 + 2 * n:
        return f"P{(i - 7) // 2} {'high' if (i - 7) % 2 else 'low'}"
    return {0: "SUM low", 1: "SUM high"}.get(i - 7 - 2 * n, "after the last symbol")


def verdict(sym, place, s_sent):
    """Section 6: the code of a pushed frame, 0 if it is right. place: WAIT or CLOSE."""
    if len(sym) < 7:
        return 2
    h0, n = sym[0] | sym[1] << 4, sym[2] | sym[3] << 4
    if sym[4] | sym[5] << 4 | sym[6] << 8 != crc12(h0, n):
        return 1
    kind, s = h0 & 15, h0 >> 4 & 1
    if kind not in NAMES or h0 & 0xE0 or not (1 <= n <= 64 if kind == DATA else n == 0):
        return 2
    if len(sym) != 9 + 2 * n:
        return 2
    body = [a | b << 4 for a, b in zip(sym[7::2], sym[8::2])]
    if sum(body[:-1]) % 255 != body[-1]:
        return 3
    if place == "WAIT":
        return 0 if kind in (DATA, POLL) else 4
    return 0 if kind == ACKF and s == s_sent else 4


# ---- the computer behind the node (section 8)
class Outbox(list):
    """pc.out that remembers when each byte left for the chip."""

    def __init__(self):
        super().__init__()
        self.left = []

    def pop(self, i=-1):
        self.left.append(now())
        return super().pop(i)


class Report:
    """A report that is due. Its cause lies between lo and hi; byte: index of the offending byte of a 45; after: the
    report (4B or 58) that freed the command that causes this one."""

    def __init__(self, data, rule, lo, hi, why, byte=None, after=None):
        self.data, self.rule, self.lo, self.hi, self.why = bytes(data), rule, lo, hi, why
        self.byte, self.after, self.at = byte, after, []

    def here(self):
        return len(self.at) == len(self.data)

    def __str__(self):
        text = self.data.hex(" ").upper()
        return text if len(text) < 24 else f"{text[:11]} .. {text[-2:]} ({len(self.data)} bytes)"


class Desk:
    def __init__(self, pc, complain):
        self.pc, self.complain, self.out = pc, complain, Outbox()
        pc.out = self.out
        self.due, self.turn, self.seen, self.count = [], 0, 0, 0
        self.waiting = lambda: False                 # does a second 53 wait? (Law)
        self.stray = {0x52: "R5", 0x42: "R7", 0x4B: "R12", 0x58: "R15", 0x46: "R17/R18/R19", 0x45: "R21"}    # report without a cause
        self.lost = self.paused = False              # lost: the reports no longer fit the list, comparing makes no sense
        self.pause_end = 0

    def expect(self, *a, **k):
        self.due.append(Report(*a, **k))
        return self.due[-1]

    async def pause(self):
        """The computer stops: no byte moves in either direction."""
        await self.pc.lock.acquire()
        self.paused = True

    def resume(self):
        self.paused, self.pause_end = False, now()
        self.pc.lock.release()

    def limits(self, r):
        """Earliest and latest time at which the next byte of report r may reach the computer."""
        lo, hi, never = r.lo, r.hi, 1 << 62
        if r.byte is not None:
            if r.byte >= len(self.out.left):
                return never, never                  # the offending byte has not been sent yet
            lo, hi = max(lo, self.out.left[r.byte]), max(hi, self.out.left[r.byte] + 10 * US)
        if r.after is not None:
            if not r.after.here():
                return lo, never
            hi = max(hi, r.after.at[-1])
        hi += 2 * MS + COMPUTER
        if self.paused:
            return lo, never
        if lo < self.pause_end:                      # after a pause: 2 ms from its end or from the byte before
            before = r.at[-1] if r.at else self.due[self.due.index(r) - 1].at[-1] if self.due.index(r) else 0
            hi = max(hi, max(self.pause_end, before) + 2 * MS + COMPUTER)
        return lo, hi

    def _next(self, byte):
        """The report that has to come next. The text does not say whether the end of the frame or the 4B (58) itself frees
        a waiting command, so the 45 of a freed one may also follow reports that were caused before the 4B arrived."""
        r = self.due[self.turn]
        if r.after is not None and not r.at and byte != r.data[0]:
            i = next((i for i in range(self.turn, len(self.due)) if self.due[i].after is None), None)
            if i and self.due[i].data[0] == byte and self.due[i].lo <= r.after.at[-1]:
                self.due.insert(self.turn, self.due.pop(i))
        return self.due[self.turn]

    def check(self):
        """Compares what has come with what is due."""
        got = self.pc.got
        while self.seen < len(got) and not self.lost:
            byte, t = got[self.seen], round(got.at[self.seen] * US)
            rest = " ".join(f"{b:02X}" for b in got[self.seen:self.seen + 6])
            if self.turn == len(self.due):
                last = f"the last report due was {self.due[-1]} ({self.due[-1].why})" if self.due else "none was due so far"
                rule = "R20" if byte == 0x45 and self.waiting() else self.stray.get(byte, "section 8")
                self.complain(rule, "a report only for a cause of its list, once", f"bytes {rest} at {t / US:.1f} us without a cause; {last}")
                self.lost = True
                return
            r = self._next(byte)
            if byte != r.data[len(r.at)]:
                self.complain("R20" if byte == 0x45 and self.waiting() else r.rule, f"the report {r} ({r.why})", f"byte {len(r.at) + 1} of it is {byte:02X} at {t / US:.1f} us (from there on: {rest})")
                self.lost = True
                return
            lo, hi = self.limits(r)
            r.at.append(t)
            self.seen += 1
            if t < lo:
                self.complain("section 8", f"no report before its cause: {r} ({r.why}) not before {lo / US:.1f} us", f"byte {len(r.at)} of it at {t / US:.1f} us")
            elif t > hi:
                self.complain("section 8", f"each byte of {r} ({r.why}) at most 2 ms after its cause, so by {hi / US:.1f} us with 100 us for the computer", f"byte {len(r.at)} of it at {t / US:.1f} us")
            if r.here():
                self.turn += 1
        if self.turn < len(self.due) and not self.lost:
            r = self.due[self.turn]
            hi = self.limits(r)[1]
            if now() > hi:
                self.complain(r.rule, f"the report {r} ({r.why}) at most 2 ms after its cause, so by {hi / US:.1f} us with 100 us for the computer", f"{len(r.at)} of its {len(r.data)} bytes have come" + (", the last at %.1f us" % (r.at[-1] / US) if r.at else ""))
                self.lost = True

    async def settle(self):
        """Waits until every report that is due has come, or its time is over."""
        self.check()
        moved, sent = now(), len(self.out.left)
        while self.turn < len(self.due) and not self.lost:
            await Timer(20, "us")
            self.check()
            if len(self.out.left) != sent or not self.out or self.waiting():
                moved, sent = now(), len(self.out.left)
            if now() - moved > 3 * MS and not self.lost:
                self.complain("section 8", "that the node takes the commands in their order", f"no byte taken for 3 ms, {len(self.out)} still wait")
                self.lost = True


# ---- the node by the text (sections 4 to 8)
class Answer:
    def __init__(self, kind, s, e, payload, rule, why):
        self.kind, self.s, self.e, self.payload, self.rule, self.why, self.fault = kind, s, e, bytes(payload), rule, why, 0

    def symbols(self):
        sym = frame(self.kind, self.s, self.payload, self.e)
        if self.fault == 1:
            sym[-2] ^= 1                             # wrong check: bit 0 of the first SUM symbol
        return sym

    def __str__(self):
        return f"{NAMES[self.kind]} S={self.s} E={self.e} N={len(self.payload)}" + (f" with fault {self.fault:02X}" if self.fault else "")


class TestError(Exception):
    """The test itself breaks a rule that the text sets for the partner or the tester: not a fault of the node."""


class Law:
    def __init__(self, desk):
        self.desk = desk
        self.x, self.place, self.answer = 0, "WAIT", None            # WAIT, ANSWER or CLOSE
        self.held, self.sends, self.last_s, self.fault = None, 0, None, 0
        self.held_by = self.fault_by = None          # the report (4B or 58) that freed this command, if it had to wait
        self.dropped = None                          # the last 4B or 58
        desk.waiting = self.blocked
        self.queue, self.base = [], 0                # bytes of commands not yet carried out, index of the first of them

    # ---- commands
    def send(self, data):
        self.desk.out.extend(data)
        self.desk.count += len(data)
        self.queue += data
        self._run(None)

    def blocked(self):
        return bool(self.queue) and self.queue[0] == 0x53 and self.held is not None

    def _run(self, freed):
        """Carries out the commands in their order until one has to wait for a report or for bytes."""
        q = self.queue
        while q and not self.blocked():
            good = q[0] == 0x46 or q[0] == 0x53 and len(q) > 1 and 1 <= q[1] <= 64
            size = 1 if q[0] not in (0x46, 0x53) else 2 + (q[1] if q[0] == 0x53 and good else 0)
            if len(q) < size:
                return
            cmd, q[:size] = q[:size], []
            last = self.base + min(size, 2) - 1      # the byte that can offend
            self.base += size
            if cmd[0] == 0x53 and good:
                self.held, self.sends, self.last_s = bytes(cmd[2:]), 0, None
                self.held_by = freed or (self.dropped if self.dropped and not self.dropped.here() else None)
            elif cmd[0] == 0x46 and cmd[1] in (1, 2, 3):
                self.fault, self.fault_by = cmd[1], freed
            else:
                code = {0x53: 2, 0x46: 3}.get(cmd[0], 1)
                self.desk.expect([0x45, code], "R21", freed.lo if freed else 0, 0, "bad command " + bytes(cmd).hex(" ").upper(), last, freed)

    def sure_at(self, poll, soon=False):
        """From when on (ns) the commands count for a pushed frame: 2 ms after the last byte was sent and, unless soon,
        after the report that freed a waiting command (a freed 53 matters to a right POLL only). None: not known yet."""
        left = self.desk.out.left
        if self.desk.out and not self.blocked():
            return None
        t = left[-1] + 10 * US + 2 * MS if left else 0
        for by in (self.held_by if poll else None, self.fault_by):
            if by is not None and not soon:
                if not by.here():
                    return None
                t = max(t, by.at[-1] + 2 * MS)
        return t

    def _counts(self, by, first):
        """Section 8: a command that waited for report `by` counts if that was 2 ms before the first REQ change."""
        if by is None or by.here() and first >= by.at[-1] + 2 * MS:
            return True
        if first < by.lo + 2 * MS:
            return False
        raise TestError("the text does not say whether the freed command counts for this frame")

    # ---- frames; end = end mark
    def pushed(self, sym, first, end):
        ended = end + 100 * US
        code = verdict(sym, self.place, self.last_s)
        self.desk.stray[0x52] = "R7" if code else "R5" if sym[1] & 1 == self.x else "R6"
        self.desk.stray[0x4B] = "R12" if self.place == "CLOSE" else "R14"
        if code:
            self.desk.expect([0x42, code], "R7", ended, ended, f"wrong frame in {self.place}: {show(sym)}")
        if self.place == "CLOSE":
            self.place = "WAIT"
            if code:
                self._failed(ended, ended, "a wrong closing frame")
            else:
                self._drop(0x4B, "R12", ended, ended, "matching closing ACK")
            return code
        self.place = "ANSWER"
        kind, s = sym[0], sym[1] & 1 if len(sym) > 1 else 0
        if code:
            a = Answer(NAK, 0, self.x, b"", "R8", "a wrong frame in WAIT")
        elif kind == DATA and s == self.x:
            self.x ^= 1
            body = bytes(a | b << 4 for a, b in zip(sym[7:-2:2], sym[8:-2:2]))
            self.desk.expect(bytes([0x52, len(body)]) + body, "R5", ended, ended, "new DATA")
            a = Answer(ACKF, s, self.x, b"", "R5", "new DATA")
        elif kind == DATA:
            a = Answer(ACKF, s, self.x, b"", "R6", "repeated DATA")
        elif self.held is not None and not self._counts(self.held_by, first):
            rule = "R15 and section 8" if self.held_by.data[0] == 0x58 else "section 8"
            a = Answer(IDLE, s, self.x, b"", rule, f"the {self.held_by} came less than 2 ms before, so the 53 that waited for it counts only later")
        elif self.held is not None and self.last_s is not None and s != self.last_s:
            self._drop(0x4B, "R14", ended, ended, "POLL whose S differs from that of the last send")
            a = Answer(IDLE, s, self.x, b"", "R14", "POLL whose S differs from that of the last send")
        elif self.held is not None:
            rule, why = ("R13", f"payload held, {self.sends} sends failed") if self.sends else ("R11", "payload held")
            a = Answer(DATA, s, self.x, self.held, rule, why)
        else:
            gone = self.dropped is not None and self.dropped.data[0] == 0x58
            a = Answer(IDLE, s, self.x, b"", "R15" if gone else "R10", "POLL, payload given up" if gone else "POLL, nothing held")
        if self.fault and self._counts(self.fault_by, first):
            a.fault = self.fault
            a.rule = ("R17", "R18", "R19")[a.fault - 1]
        self.answer = a
        return code

    def fetched(self, end):
        """At least the first symbol of the answer got its ACK."""
        ended, a = end + 100 * US, self.answer
        self.answer, self.place = None, "CLOSE" if a.kind == DATA else "WAIT"
        if a.fault:
            self.fault = 0
            self.desk.expect([0x46, a.fault], a.rule, ended, ended, f"faulty frame sent ({a})")
        if a.kind == DATA:
            self.sends, self.last_s = self.sends + 1, a.s

    def unfetched(self):
        self.answer, self.place = None, "WAIT"

    def unclosed(self, end):
        self.place = "WAIT"
        self._failed(end + 1900 * US, end + 2100 * US, "no closing frame in time")

    def _failed(self, lo, hi, why):
        if self.sends == 4:
            self._drop(0x58, "R15", lo, hi, f"fourth failed send, {why}")

    def _drop(self, byte, rule, lo, hi, why):
        self.held = None
        self.dropped = self.desk.expect([byte], rule, lo, hi, why)
        self._run(self.dropped)


# ---- the wires (section 2)
SILENCE = ("section 2", "one ACK change per accepted REQ change, and none without")


class Partner:
    def __init__(self, side, pc, seed=0):
        self.side, self.rng = side, random.Random(seed)
        self.desk = Desk(pc, self.complain)
        self.law = Law(self.desk)
        self.broken, self.times, self.story, self.count = [], {}, [], 0
        self.where = "before the first frame"
        self.y = 0                                   # section 5: S of the next new DATA of the node
        self.req, self.req_at, self.ack_at = 1, 0, 0
        self.due, self.acked = False, Event()        # due: an ACK change is allowed now
        self.silence = SILENCE
        self.last_change = now()                     # the end mark of a frame, once it is over
        self.not_before = now() + MS                 # first REQ change at least 1 ms after power-up
        self.data_end = None                         # end mark of the last pushed frame of TYPE 1
        self.changes, self.release = [], None
        side.drive(REQ, 1)
        cocotb.start_soon(self._watch_ack(now() + MS))
        for pin in D:
            cocotb.start_soon(self._watch_data(pin))

    # ---- what was seen
    def complain(self, rule, demand, seen, where=None):
        key = (rule, demand[:30])
        self.times[key] = self.times.get(key, 0) + 1
        if self.times[key] <= 3:
            self.broken.append(f"{rule} broken at {now() / US:.2f} us, {where or self.where}: the text demands {demand}; seen: {seen}")

    def stop(self, rule, demand, seen):
        """The frames cannot go on after this."""
        self.complain(rule, demand, seen)
        raise AssertionError(self.summary())

    def summary(self):
        more = sum(self.times.values()) - 1
        return "\n".join([self.broken[0] + (f" [and {more} more, below]" if more else "")] + self.broken[1:12] + self._before())

    def _before(self):
        return ["What went before (us):"] + [f"  {t / US:.1f} {text}" for t, text in self.story[-14:]]

    def _wrong_test(self, text):
        """The test cannot go on. If the node has broken a statement before, that is the reason to report."""
        return AssertionError(self.summary()) if self.broken else TestError("\n".join([text] + self._before()))

    def tell(self, text):
        self.story.append((now(), text))

    def _node_data(self):
        return [self.side.other(p) for p in D]

    async def _watch_ack(self, up):
        await Timer(up - now(), "ns")
        if self.side.other(ACK) != 1:
            self.complain("section 1", "ACK driven high from 1 ms after power-up", {0: "driven low", None: "not driven"}[self.side.other(ACK)])
        if self._node_data() != [None] * 4:
            self.complain("section 1", "D0..D3 released from 1 ms after power-up", f"the node drives {self._node_data()}")
        while True:
            await self.side.line(ACK).value_change
            self.last_change = self.ack_at = now()
            if not self.due:
                self.complain(*self.silence, "ACK changed")
            self.due = False
            self.acked.set()

    async def _watch_data(self, pin):
        line = self.side.line(pin)
        before = str(line.value)
        while True:
            await line.value_change
            await ReadOnly()                         # a change of zero width in the simulator is none
            if str(line.value) != before:
                before = str(line.value)
                self.changes.append((now(), pin))

    async def _watch_release(self, value, name):
        """R3: after a fetched frame. value: the last symbol, None after a REQ change that got no ACK."""
        mark, seen = self.last_change, None
        early, late = mark + 100 * US - 20, mark + 150 * US + 20
        while now() < late and seen is None:
            if None in self._node_data():
                seen = now()
            elif now() == early and value is not None and self.changes:
                self.complain("R2", "that the node holds the last symbol until its release", f"D0..D3 changed {(self.changes[0][0] - mark) / US:.2f} us after the end mark", name)
            await Timer(min(US, *(t - now() for t in (early, late) if t > now())), "ns") if seen is None else None
        if seen is not None and seen <= early:
            self.complain("R3", "D0..D3 released 100 to 150 us after the end mark", f"released by {(seen - mark) / US:.2f} us after it", name)
        await self._until(late)
        if self._node_data() != [None] * 4:
            self.complain("R3", "D0..D3 released 100 to 150 us after the end mark", f"150 us after it the node drives {self._node_data()}", name)

    # ---- small steps
    async def _until(self, t):
        if t > now():
            await Timer(t - now(), "ns")

    def _put(self, value):
        for i, pin in enumerate(D):
            self.side.drive(pin, None if value is None else value >> i & 1)

    def _toggle(self, due):
        if self.side.other(ACK) is None:
            self.complain("section 1", "that ACK is always driven by the node", "ACK is not driven")
        self.req ^= 1
        self.side.drive(REQ, self.req)
        self.req_at = self.last_change = now()
        self.due, self.silence = due, SILENCE
        self.acked.clear()
        self.changes.clear()

    async def _ack_within(self, limit):
        if not self.acked.is_set():
            await First(self.acked.wait(), Timer(limit, "ns"))
        return self.acked.is_set()

    async def _later(self, limit):
        """The frame is broken already; for the message: does the ACK still come?"""
        if await self._ack_within(40 * US):
            return f"ACK only {(self.ack_at - self.req_at) / US:.2f} us after this REQ change"
        return f"no ACK within {limit + 40} us after this REQ change"

    def _pace(self, pace, i):
        """When D is set and REQ toggled for symbol i (from 0), in ns after the previous ACK change: D from 1 us on, REQ
        2 to 40 us, 1 us between them. pace: fast, slow, random, mixed, or {symbol number from 1: us before its REQ}."""
        if pace == "slow":
            return (39 if i % 2 else 1) * US, 40 * US
        if pace == "random" or pace == "mixed" and self.rng.random() < 0.15:
            r = self.rng.randrange(2000, 40001, 20)
            return self.rng.randrange(1000, r - 999, 20), r
        r = round((pace.get(i + 1, 2) if isinstance(pace, dict) else 2) * US)
        return r - US, r

    # ---- between the frames
    async def _wait_for(self, at, lead, sym=None, soon=False):
        """Until `lead` ns before the first REQ change: the earliest one that the text allows, or `at` us after the end
        mark. Counts from the last change on the wires. sym: the pushed frame, None for a fetched one."""
        gap = 200 * US + (0 if sym is None else lead)
        moved, sent = now(), len(self.desk.out.left)
        while True:
            t = max(self.last_change + gap, self.not_before)
            if at is not None:
                t = max(t, self.last_change + round(at * US))
            if sym and sym[0] == DATA and self.data_end is not None:
                t = max(t, self.data_end + 10100 * US)              # 10 ms after it has ended
            if sym and self.law.place == "WAIT":
                sure = self.law.sure_at(sym[0] == POLL and not verdict(sym, "WAIT", None), soon)
                if sure is None:
                    self.desk.check()
                    if len(self.desk.out.left) != sent or self.law.blocked():
                        moved, sent = now(), len(self.desk.out.left)
                    if self.desk.lost:
                        self.stop("section 8", "the report that frees the waiting command", "the reports went wrong before")
                    if self.desk.out and now() - moved > 3 * MS:
                        self.stop("section 8", "that the node takes the commands", f"no byte taken for 3 ms, {len(self.desk.out)} still wait")
                    await Timer(10, "us")
                    continue
                t = max(t, sure)
            if t - lead <= now():
                break
            await Timer(t - lead - now(), "ns")
        self.desk.check()

    # ---- a pushed frame
    async def push(self, sym, name=None, at=None, pace="fast", soon=False, lead=1, let_go=None):
        """lead: us from D0..D3 to the first REQ change; let_go: us from the last ACK change to the release (1 to 40).
        Returns the code that the text gives this frame (0: right)."""
        place, back = self.law.place, self.last_change
        if place == "ANSWER":
            raise self._wrong_test("the partner has to fetch the answer or to skip it")
        self.count += 1
        name = f"frame {self.count} (pushed {'closing ' if place == 'CLOSE' else ''}{name or show(sym)})"
        self.where = name + ", before it"
        await self._wait_for(at, lead * US, sym, soon)
        self.tell(name)
        if self._node_data() != [None] * 4:          # two drivers on one line: no frame can go on
            self.stop("R3" if self.release else "section 1", "D0..D3 released by the node before the partner drives them",
                      f"the node drives {self._node_data()}")
        self._put(sym[0])
        first = now() + lead * US
        if place == "CLOSE" and first > back + 1800 * US:
            raise self._wrong_test("a closing frame begins at most 1.8 ms after the end mark")
        for i in range(len(sym)):
            self.where = f"{name}, symbol {i + 1} of {len(sym)}"
            if i:
                d, r = self._pace(pace, i)
                await self._until(self.ack_at + d)
                self._put(sym[i])
                await self._until(self.ack_at + r)
            else:
                await self._until(first)
            self._toggle(True)
            if not await self._ack_within(10 * US):
                self.stop("R1", "ACK 3 to 8 us after every pushed REQ change", await self._later(10))
            took = self.ack_at - self.req_at
            if not 3 * US <= took <= 8 * US:
                self.complain("R1", "ACK 3 to 8 us after every pushed REQ change", f"{took / US:.2f} us")
            if self._node_data() != [None] * 4:
                self.stop("R9" if place == "WAIT" and self.closed else "section 1", "that only the partner drives D0..D3 while it pushes" +
                          (" (a closing frame is never answered)" if self.closed else ""), f"the node drives {self._node_data()}")
        if sym[0] == DATA:
            self.data_end = self.last_change
        self.closed = place == "CLOSE"
        try:
            code = self.law.pushed(sym, first, self.last_change)
        except TestError as e:
            raise self._wrong_test(str(e)) from None
        await self._until(self.ack_at + round((let_go or (40 if pace == "slow" else 1)) * US))
        self._put(None)
        return code

    closed = False                                   # the frame before was a closing one

    async def poll(self, s=None, **k):
        await self.push(frame(POLL, self.y if s is None else s), f"POLL S={self.y if s is None else s}", **k)

    async def close(self, s=None, **k):
        s = self.law.last_s if s is None else s
        return await self.push(frame(ACKF, s), f"ACK S={s}", **k)

    # ---- a fetched frame
    async def fetch(self, like=None, at=None, pace="fast", upto=None, extra=None, table=None):
        """like: "ACK S=0 E=1", what the test itself expects; table: the same as a table of the text. upto: stop after so many symbols. extra: one more REQ change
        so many us (2 to 40) after the ACK of the last symbol; it must stay without ACK (R4)."""
        a = self.law.answer
        if a is None or like is not None and not str(a).startswith(like) or table is not None and a.symbols() != table:
            raise self._wrong_test(f"the test expects {like}, by the text the answer is {a}")
        n, sym, got = len(a.payload), a.symbols(), []
        there = len(sym) - 2 if a.fault == 2 else len(sym)          # symbols that get an ACK
        self.count += 1
        name = f"frame {self.count} (fetched {a}, {a.why})"
        self.where = name + ", before it"
        await self._wait_for(at, 0)
        self.tell(name + (f", first {upto} symbols" if upto else ""))
        if self.last_change + 1800 * US < now():
            raise self._wrong_test("a fetched frame begins at most 1.8 ms after the end mark")
        if self._node_data() != [None] * 4:
            self.complain("section 1", "D0..D3 released before the frame runs", f"the node drives {self._node_data()}")
        for i in range(upto or len(sym)):
            self.where = f"{name}, symbol {i + 1} ({field(i, n)})"
            if i:
                await self._until(self.ack_at + self._pace(pace, i)[1])
                self._held()
            if i == there:
                await self._no_ack("R18", "that the node answers only the first 7 + 2N symbols (fault 02)")
                break
            self._toggle(True)
            late = a.fault == 3 and i == 4
            if not await self._ack_within((40 if late else 10) * US):
                fits = got == sym[:i] and not (a.fault == 2 and i > 6)
                self.stop(a.rule if not fits else "R19" if late else "R2", f"{a} with {there} symbols, each with an ACK",
                          f"{await self._later(40 if late else 10)}; so far came {show(got)}")
            self._times("R19" if late else "R2", late)
            got.append(sum(self.side.level(p) << j for j, p in enumerate(D)))
        else:
            if extra and not upto:
                await self._until(self.ack_at + round(extra * US))
                self._held()
                self.where = name + ", one REQ change more"
                await self._no_ack("R4", "no ACK for a REQ change after the last symbol")
                sym = sym[:there]
        self.law.fetched(self.last_change)
        self.closed = False
        self.where = name
        self.release = cocotb.start_soon(self._watch_release(got[-1] if self.req_at < self.ack_at else None, name))
        if got != sym[:len(got)]:
            at = next(i for i, x in enumerate(got) if x != sym[i])
            say = self.stop if (got[0] == DATA) != (a.kind == DATA) else self.complain
            say(a.rule, show(sym[:len(got)]), f"{show(got)}; symbol {at + 1} ({field(at, n)}) differs")
        elif a.kind == DATA and not a.fault and not extra and len(got) == len(sym) and a.s == self.y:
            self.y ^= 1                              # a new payload, taken

    def _held(self):
        if self.changes:
            t, pin = self.changes[0]
            self.complain("R2", "that the node holds D0..D3 until the next REQ change", f"D{pin - D[0]} changed {(t - self.ack_at) / US:.2f} us after the ACK change")

    async def _no_ack(self, rule, demand):
        """A REQ change that has to stay without ACK. It is the new end mark."""
        self._toggle(False)
        self.silence = (rule, demand)
        await Timer(10 * US + 20, "ns")

    def _times(self, rule, late):
        """R2 and R19: the times of one fetched symbol, whose ACK change has just come."""
        moved, ack = [t - self.req_at for t, _ in self.changes], self.ack_at - self.req_at         # ns
        window = "28 to 32 us after REQ" if late else "1 to 2 us after the data"
        if moved:
            first, last = min(moved), max(moved)     # the changes within 60 ns count as one
            if last - first > 60:
                self.complain("section 2", "the data changes of one symbol within 60 ns", f"changes {first / US:.2f} to {last / US:.2f} us after REQ")
            if last < 3 * US or first > 6 * US:
                self.complain(rule, "D0..D3 set 3 to 6 us after REQ", f"{first / US:.2f} us")
            if not late and (ack - first < US or ack - last > 2 * US):
                self.complain(rule, f"ACK {window}", f"{(ack - last) / US:.2f} us after them, {ack / US:.2f} us after REQ")
        elif not late and not 4 * US <= ack <= 8 * US:
            self.complain(rule, "ACK 4 to 8 us after REQ if the data stay the same", f"{ack / US:.2f} us")
        if late and not 28 * US <= ack <= 32 * US:
            self.complain(rule, f"ACK {window} for symbol 5 (fault 03)", f"{ack / US:.2f} us")
        if None in self._node_data():
            self.complain("section 1", "all of D0..D3 driven by the node while it sends", f"at the ACK change it drives {self._node_data()}")
        self.changes.clear()

    # ---- frames that the partner leaves out: no REQ change until 2.5 ms after the end mark (section 4)
    def skip_fetch(self):
        self.tell(f"the partner does not fetch {self.law.answer}")
        self.law.unfetched()
        self.not_before = self.last_change + 2500 * US

    def skip_closing(self):
        self.tell("the partner sends no closing frame")
        self.law.unclosed(self.last_change)
        self.not_before = self.last_change + 2500 * US

    # ---- the computer
    async def ended(self):
        """Until the frame has ended: only then may the computer send again (section 8)."""
        await self._until(self.last_change + 100 * US)

    def send(self, *data):
        if self.law.place == "ANSWER" or self.count and now() < self.last_change + 100 * US:
            raise self._wrong_test("a tester sends no command until the answer has ended")
        text = " ".join(f"{b:02X}" for b in data[:12]) + (f" .. ({len(data)} bytes)" if len(data) > 12 else "")
        self.tell("the computer sends " + text)
        self.law.send(data)

    async def finish(self, quiet=100):
        """The end of a test: the last reports, a short silence, then the verdict."""
        self.where = f"after frame {self.count}"
        if self.release is not None:
            await self.release
        await self.desk.settle()
        await Timer(quiet, "us")
        self.desk.check()
        if self.broken:
            raise AssertionError(self.summary())
