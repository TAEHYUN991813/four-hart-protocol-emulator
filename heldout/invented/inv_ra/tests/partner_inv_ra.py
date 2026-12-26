# 지어낸 프로토콜 inv_ra 의 상대 장치 모형: 프레임을 밀고 가져오며 노드의 답·보고·시각을 본문과 대조
"""The partner of protocol inv_ra (spec.md), written against drive, line, level and other.

Rules    what the text makes the node answer and report, without wires and times
Partner  drives the wires, measures every change of the node and compares it with Rules

Every failure is an AssertionError that starts with the statement (R1 to R21) or the section that was broken.
All times are in us. A test uses it like this:

    p = Partner(bench, pc)                      # at power-up
    await p.tell([0x53, 1, 0xAA])               # a command of the computer; the next push waits for its 2 ms
    await p.poll("DATA")                        # pushes POLL and fetches the answer, which must be DATA
    await p.close()                             # closing ACK
    await p.finish()                            # all reports have come, and no other
"""
import cocotb
from cocotb.triggers import Event, First, Timer
from cocotb.utils import get_sim_time

PINS = (0, 1, 2, 3, 4, 5)                       # REQ, ACK, D0, D1, D2, D3
TYPES = {1: "DATA", 2: "POLL", 3: "ACK", 4: "IDLE", 5: "NAK"}
CODE = {name: number for number, name in TYPES.items()}
FIELDS = ["H0 low", "H0 high", "LEN low", "LEN high", "CRC 3..0", "CRC 7..4", "CRC 11..8"]

TOL = 0.05                                      # both sides of every limit: the pins of the chip change on a grid of 20 ns
ONE = 0.06 + 0.001                              # the four data changes of a symbol lie this close together and count as one
LINK = 65                                       # a byte of the node needs up to 60 us to pc.got (BENCH.md)
REPORT = {0x52: "R5", 0x4B: "R12, R14", 0x58: "R15", 0x42: "R7", 0x46: "R17 to R19", 0x45: "R21"}
SENT = 10                                       # a byte has left pc.out this long before the chip surely has it


def now():
    return get_sim_time("ps") / 1e6


async def until(t):
    ps = round((t - now()) * 1e6)
    if ps > 0:
        await Timer(ps, "ps")


# ---------------------------------------------------------------- frames

def crc12(data):
    r = 0xFFF
    for byte in data:
        for i in range(8):
            f = (r >> 11 ^ byte >> i) & 1
            r = r << 1 & 0xFFF
            if f:
                r ^= 0x807
    return r


def frame(kind, s=0, payload=(), e=0, h0=None, n=None, crc=0, total=None, add=0):
    """The symbols of a frame. h0, n and total replace a field, crc is XORed to the right CRC, add appends symbols
    (or takes some away from the end)."""
    h0 = CODE[kind] | s << 4 | e << 5 if h0 is None else h0
    n = len(payload) if n is None else n
    c = crc12([h0, n]) ^ crc
    total = sum(payload) % 255 if total is None else total
    out = [h0 & 15, h0 >> 4, n & 15, n >> 4, c & 15, c >> 4 & 15, c >> 8]
    for b in payload:
        out += [b & 15, b >> 4]
    out += [total & 15, total >> 4]
    return out + [0] * add if add >= 0 else out[:add]


def body(sym):
    """The payload bytes of a frame."""
    return [a | b << 4 for a, b in zip(sym[7:-2:2], sym[8:-2:2])]


def judge(sym, closing_s=None):
    """Section 6: 0 for a correct pushed frame, else the code. closing_s is the S that a closing ACK needs, None in WAIT."""
    if len(sym) < 7:
        return 2
    h0, n = sym[0] | sym[1] << 4, sym[2] | sym[3] << 4
    if crc12([h0, n]) != sym[4] | sym[5] << 4 | sym[6] << 8:
        return 1
    kind = TYPES.get(h0 & 15)
    if kind is None or h0 & 0xE0 or (not 1 <= n <= 64 if kind == "DATA" else n != 0):
        return 2
    if len(sym) != 9 + 2 * n:
        return 2
    if sum(body(sym)) % 255 != sym[-2] | sym[-1] << 4:
        return 3
    if closing_s is None:
        return 0 if kind in ("DATA", "POLL") else 4
    return 0 if kind == "ACK" and h0 >> 4 & 1 == closing_s else 4


class Answer:
    """A frame that the node has to give: its symbols on the wires, with the armed fault in it."""

    def __init__(self, kind, s, e, payload, fault, rule):
        self.kind, self.s, self.e, self.payload, self.fault, self.rule = kind, s, e, list(payload), fault, rule
        self.sym = frame(kind, s, payload, e)
        if fault == 1:
            self.sym[-2] ^= 1                                       # R17
        self.answered = len(self.sym) - 2 if fault == 2 else len(self.sym)      # R18

    def __str__(self):
        return f"{self.kind} S={self.s} E={self.e}" + (f" N={len(self.payload)}" if self.payload else "") + (
            f" with fault {self.fault}" if self.fault else "")


class Rules:
    """The node as the text describes it. It is told what happened and keeps the answer and the reports that must come."""

    def __init__(self):
        self.state, self.x, self.fault, self.answer = "WAIT", 0, 0, None
        self.held, self.last_s, self.failed = None, None, 0         # payload, S of its last send, its failed sends
        self.waiting = []                                           # bytes of commands that the node cannot finish yet
        self.done = 0                                               # payloads and faults that the node has taken
        self.after = ""                                             # what a DATA after a failed or missing send proves
        self.due = []                                               # report bytes: [value, first, last, rule, name, by]

    def _report(self, data, first, last, rule, by=None):
        """The bytes come from first on and at most 2 ms after last or, if by is given, after the byte due[by] has come."""
        name = " ".join(f"{b:02X}" for b in data[:8]) + (" .." if len(data) > 8 else "")
        self.due += [[b, first, last, rule, name, by] for b in data]

    # ---- the computer
    def command(self, data, t):
        """The last byte of this command left the computer at t."""
        self.waiting += data
        self._take(t)

    def _take(self, t, by=None):
        """Carries out what does not have to wait. by: the place in due of the 4B or 58 that has set the commands free."""
        q = self.waiting
        while q:
            if q[0] == 0x53:
                if self.held is not None or len(q) < 2:             # R20: a wrong 53 waits, too
                    return
                if not 1 <= q[1] <= 64:
                    self._report([0x45, 2], t, t + SENT, "R20, R21" if by is not None else "R21", by)
                    del q[:2]
                    continue
                if len(q) < 2 + q[1]:
                    return
                self.held, self.last_s, self.failed, self.after = q[2:2 + q[1]], None, 0, ""
                self.done += 1
                del q[:2 + q[1]]
            elif q[0] == 0x46:
                if len(q) < 2:
                    return
                if 1 <= q[1] <= 3:
                    self.fault, self.done = q[1], self.done + 1
                else:
                    self._report([0x45, 3], t, t + SENT, "R21", by)
                del q[:2]
            else:
                self._report([0x45, 1], t, t + SENT, "R21", by)
                del q[:1]

    def blocked(self):
        return self.held is not None and self.waiting[:1] == [0x53]

    # ---- the frames; mark is the end mark
    def pushed(self, sym, mark):
        ended = mark + 100
        if self.state == "CLOSE":
            code = judge(sym, self.last_s)
            if code:
                self._report([0x42, code], ended, ended, "R7")
                self._fail(ended, ended)
            else:
                self._deliver(ended, "R12")
            self.state = "WAIT"
            return
        assert self.state == "WAIT", "the test pushes a frame though the answer is not fetched"
        fault, self.fault = self.fault, 0       # taken first: a 46 that this frame sets free counts only for later answers
        code, s, data = judge(sym), 0, []
        if code:
            self._report([0x42, code], ended, ended, "R7")
            kind, rule = "NAK", "R8"
        else:
            s = sym[1] & 1
            if TYPES[sym[0]] == "DATA":
                kind, rule = "ACK", "R6"
                if s == self.x:
                    rule, self.x = "R5", self.x ^ 1
                    self._report([0x52, sym[2] | sym[3] << 4] + body(sym), ended, ended, "R5")
            elif self.held is None:
                kind, rule = "IDLE", self.after or "R10"
                self.after = ""
            elif self.last_s is not None and s != self.last_s:
                kind, rule = "IDLE", "R14"
                self._deliver(ended, "R14")
            else:
                kind, data, rule = "DATA", self.held, (self.after or "R11") + (", R20" if self.blocked() else "")
        self.answer = Answer(kind, s, self.x, data, fault, rule)
        self.state = "ANSWER"

    def fetched(self, mark):
        """The fetched frame has ended; at least its first symbol was acknowledged, which has used up the fault."""
        a = self.answer
        if a.fault:
            self._report([0x46, a.fault], mark + 100, mark + 100, f"R{16 + a.fault}")
        if a.kind == "DATA":
            self.last_s = a.s
        self.state = "CLOSE" if a.kind == "DATA" else "WAIT"

    def silent(self, mark):
        """The partner does not fetch the answer, or does not close the DATA."""
        if self.state == "CLOSE":
            self._fail(mark + 1900, mark + 2100)
        else:
            self.fault = self.fault or self.answer.fault            # stays armed, unless a newer one has replaced it
            if self.answer.kind == "DATA":
                self.after = "R16"
        self.state = "WAIT"

    def _fail(self, first, last):
        self.failed, self.after = self.failed + 1, "R13, R16" if "R16" in self.after else "R13"
        if self.failed == 4:
            self._report([0x58], first, last, "R15")
            self._drop(first, "R15")

    def _deliver(self, t, rule):
        self._report([0x4B], t, t, rule)
        self._drop(t, "")

    def _drop(self, t, after):
        """The payload is gone. 4B or 58, the last byte in due, sets the waiting commands free."""
        self.held, self.last_s, self.failed, self.after = None, None, 0, after
        self._take(t, len(self.due) - 1)


# ---------------------------------------------------------------- the wires

class Partner:
    def __init__(self, bus, pc, pins=PINS):
        self.bus, self.pc, self.REQ, self.ACK, self.D = bus, pc, pins[0], pins[1], pins[2:]
        self.rules = Rules()
        self.y = 0                                  # S of the next POLL
        self.e = 0                                  # E of the latest correct node frame: S of the next new DATA
        self.mark = now()                           # end mark of the last frame; here power-up
        self.up = self.mark + 1000                  # from here on the levels of the node count (section 1)
        self.drives = self.up                       # the partner changes no wire before this time
        self.free = 0                               # no REQ change before this time
        self.lead = self.next_data = 0              # the same for a frame that gets an answer, and for a pushed DATA
        self.req, self.frames, self.done, self.closing = 1, 0, 0, False      # closing: the last pushed frame was one
        self.log = {pin: [] for pin in (self.ACK, *self.D)}     # changes on the wires: (time, level)
        self.used = 0                               # ACK changes that were due
        self.seen = 0                               # bytes of reports that have been compared
        self.stuck, self.behind, self.freed = False, False, 0   # the computer pauses, has a backlog, went on at this time
        self.event = Event()
        bus.drive(self.REQ, 1)
        self.tasks = [cocotb.start_soon(self._watch(pin)) for pin in self.log]

    async def _watch(self, pin):
        log, line = self.log[pin], self.bus.line(pin)
        while True:
            await line.value_change
            t, level = now(), self._level(pin)
            if log and log[-1][0] == t:             # two changes at the same moment are one, or none
                log.pop()
            if level != (log[-1][1] if log else 1):
                log.append((t, level))
            if pin == self.ACK:
                self.event.set()

    def _level(self, pin):
        try:
            return self.bus.level(pin)
        except ValueError:                          # x: both sides drive the wire
            return None

    async def _ack(self, limit):
        """The time of the next ACK change, None if none comes within the limit."""
        end, log = now() + limit, self.log[self.ACK]
        while len(log) <= self.used:
            rest = round((end - now()) * 1e6)
            if rest <= 0:
                return None
            self.event.clear()
            await First(self.event.wait(), Timer(rest, "ps"))
            await Timer(1, "ns")
        self.used += 1
        self._driven()
        return log[self.used - 1][0]

    def _no_ack(self, rule, what):
        """ACK has not changed once more, and the node still drives it."""
        more = self.log[self.ACK][self.used:]
        assert not more, f"{rule}: ACK changed at {more[0][0]:.2f} us {what}"
        self._driven()

    def _driven(self):
        assert self.bus.other(self.ACK) is not None, f"section 1: the node does not drive ACK (P{self.ACK}) at {now():.0f} us"

    def _toggle(self):
        self.req ^= 1
        self.bus.drive(self.REQ, self.req)
        return now()

    def _moves(self, since):
        """Times of the changes of D0..D3 from this time on."""
        return sorted(t for pin in self.D for t, _ in self.log[pin] if t >= since)

    def _released(self, rule, what):
        for k, pin in enumerate(self.D):
            assert self.bus.other(pin) is None, f"{rule}: the node drives D{k} {what}"

    def _rest(self):
        """The wires between two frames. What the node did with them in the first 1 ms after power-up does not count."""
        if not self.frames:
            self.used = sum(t < self.up for t, _ in self.log[self.ACK])
        self._no_ack("R1, section 1", "though no REQ change was waiting for it")
        assert self.bus.other(self.REQ) is None, "section 1: the node drives REQ"
        self._released("R3, section 1", "though it sends no frame")
        if not self.frames:
            assert self._level(self.ACK) == 1, "section 1: ACK is not high 1 ms after power-up"

    # ---- frames from the partner
    async def push(self, sym, start=201, setup=1, gap=2, release=1, skew=0):
        """Pushes the symbols of a frame.
        start: previous end mark to the first REQ change     setup: last change of D0..D3 to REQ, at least
        gap: ACK to the next REQ change                      release: last ACK change to the release of D0..D3
        skew: between the changes of D0, D1, D2 and D3"""
        early = setup + 3 * skew                    # D0 changes this long before REQ
        assert setup >= 1 and gap - early >= 1 - 1e-9 and 2 <= gap <= 40 and 1 <= release <= 40 and 3 * skew <= 0.06 + 1e-9
        closing = self.rules.state == "CLOSE"
        if not closing:
            await self._settle()
        drive = max(self.drives, self.next_data if sym[0] == 1 else 0, now() + 0.01)
        t = max(drive + early, self.free, self.mark + start, 0 if closing else self.lead)
        assert not closing or t <= self.mark + 1800, "the test closes at a time that the text forbids"
        await until(t - early)
        self.reports()
        self._rest()
        self.frames += 1
        rule, self.closing = "R9, section 1" if self.closing else "section 1", closing
        for i, v in enumerate(sym):
            if i:
                t = ta + gap
                await until(t - early)
            for k, pin in enumerate(self.D):
                self.bus.drive(pin, v >> k & 1)
                if skew and k < 3:
                    await Timer(round(skew * 1e6), "ps")
            await until(t)
            where = f"symbol {i + 1} of pushed frame {self.frames}"
            self._no_ack("R1", f"a second time for one REQ change, before {where}")
            self._released(rule, f"at {where}, while the partner sends")
            tr = self._toggle()
            ta = await self._ack(10)
            assert ta is not None, f"R1: no ACK within 10 us after the REQ change of {where}"
            assert 3 - TOL <= ta - tr <= 8 + TOL, f"R1: ACK comes {ta - tr:.2f} us after the REQ change of {where}, not 3 to 8 us"
            self._released(rule, f"at {where}, while the partner sends")
        await until(ta + release)
        for pin in self.D:
            self.bus.drive(pin, None)
        self.mark, self.drives = ta, ta + 200
        if sym[0] == 1:
            self.next_data = ta + 100 + 10000
        self.rules.pushed(sym, ta)

    async def data(self, payload, want="ACK", s=None, push={}, **how):
        """Pushes a DATA (new: S is the E of the latest correct node frame) and fetches the answer."""
        await self.push(frame("DATA", self.e if s is None else s, payload), **push)
        return await self.answer(want, **how)

    async def poll(self, want, push={}, **how):
        await self.push(frame("POLL", self.y), **push)
        return await self.answer(want, **how)

    async def close(self, **how):
        """The closing ACK with the S of the DATA."""
        assert self.rules.state == "CLOSE"
        await self.push(frame("ACK", self.rules.last_s), **how)

    # ---- frames from the node
    async def answer(self, want, lost=False, **how):
        """Fetches the answer. want is the type that the test expects. lost: the partner takes a correct frame for a wrong one."""
        a = self.rules.answer
        assert a.kind == want, f"the test expects {want}, the text {a}"
        sym, whole = await self.fetch(**how)
        if whole and not a.fault and not lost:
            self.e = a.e
            if a.kind == "DATA" and a.s == self.y:
                self.y ^= 1
        return sym

    async def fetch(self, start=200, gap=2, count=None, more=None):
        """Fetches the answer that Rules expects and checks every symbol. Returns the symbols and whether all have come.
        start: end mark of the pushed frame to the first REQ change     gap: ACK to the next REQ change
        count: stop after that many symbols                            more: one more REQ change that long after the last ACK"""
        a = self.rules.answer
        assert self.rules.state == "ANSWER" and 200 <= start <= 1800 and 2 <= gap <= 40 and (more is None or 2 <= more <= 40)
        await until(self.mark + start)
        self.reports()
        self._rest()
        self.frames += 1
        got, open_req = [], False                   # open_req: the last REQ change got no ACK, as it has to be
        for i, v in enumerate(a.sym[:count]):
            where = f"symbol {i + 1} ({self._field(i, len(a.sym))}) of fetched frame {self.frames}, {a}"
            if i:
                await until(ta + gap)
                self._held(ta, where)
            tr = self._toggle()
            if i >= a.answered:
                assert await self._ack(10) is None, f"R18: ACK for {where}: the last two symbols must be missing"
                ta, open_req = tr, True
                break
            late = a.fault == 3 and i == 4
            ta = await self._ack(33 if late else 10)
            rule = "R19" if late else f"{a.rule}, R2" if i == 0 else "R2, R19" if i == 4 else "R2, R18" if i == len(a.sym) - 2 else "R2"
            assert ta is not None, f"{rule}: no ACK within {33 if late else 10} us after the REQ change of {where}"
            got.append(self._symbol(a, i, v, tr, ta, late, where))
        whole = len(got) == len(a.sym)
        if more is not None:
            await until(ta + more)
            self._held(ta, "the REQ change after the last symbol")
            ta, open_req = self._toggle(), True
            assert await self._ack(10) is None, f"R4: ACK after a REQ change behind the last symbol of fetched frame {self.frames}, {a}"
        self.mark, self.drives = ta, ta + 200
        self.rules.fetched(ta)
        await self._ending(ta, open_req, f"fetched frame {self.frames}, {a}")
        return got, whole

    @staticmethod
    def _field(i, n):
        return FIELDS[i] if i < 7 else ("SUM low", "SUM high")[i - n + 2] if i >= n - 2 else f"P{(i - 7) // 2} {'high' if i % 2 == 0 else 'low'}"

    def _held(self, ta, where):
        moved = [t for t in self._moves(ta) if t > ta]
        assert not moved, f"R2, section 2: D0..D3 change {moved[0] - ta:.2f} us after ACK, before {where}"
        self._no_ack("R2", f"a second time for one REQ change, before {where}")

    def _symbol(self, a, i, v, tr, ta, late, where):
        value = 0
        for k, pin in enumerate(self.D):
            assert self.bus.other(pin) is not None, f"{a.rule}, R2, section 1: the node does not drive D{k} at the ACK of {where}"
            value |= (self._level(pin) or 0) << k
        fault = f"R{16 + a.fault}, " if a.fault else "R17, " if i >= len(a.sym) - 2 else ""
        assert value == v, f"{fault}{a.rule}: {where}: D3..D0 are {value:04b}, not {v:04b}"
        moves = self._moves(tr)
        if moves:
            first, last = moves[0] - tr, moves[-1] - tr
            assert last - first <= ONE, f"R2, section 2: the data of {where} change over {last - first:.3f} us, not 60 ns"
            assert 3 - ONE <= first <= 6 + ONE, f"R2: the data of {where} change {first:.2f} us after REQ, not 3 to 6 us"
        if late:
            assert 28 - TOL <= ta - tr <= 32 + TOL, f"R19: ACK of {where} comes {ta - tr:.2f} us after REQ, not 28 to 32 us"
        elif moves:
            assert ta - tr - first >= 1 - ONE and ta - tr - last <= 2 + ONE, f"R2: ACK of {where} comes {ta - tr - first:.2f} us after the data, not 1 to 2 us"
        else:
            assert 4 - TOL <= ta - tr <= 8 + TOL, f"R2: ACK of {where} comes {ta - tr:.2f} us after REQ, not 4 to 8 us (same data)"
        return value

    async def _ending(self, mark, open_req, what):
        """The end of a fetched frame: no more ACK, and D0..D3 are held and then released."""
        rule = "R4" if open_req else "R1"
        await until(mark + 100 - TOL)
        self._no_ack(rule, f"after the end mark of {what}")
        for k, pin in enumerate(self.D):
            assert self.bus.other(pin) is not None, f"R3: D{k} is released less than 100 us after the end mark of {what}"
        if not open_req:
            self._held(mark, f"100 us after the end mark of {what}")
        await until(mark + 150 + TOL)
        self._released("R3", f"150 us after the end mark of {what}")
        self._no_ack(rule, f"after the end mark of {what}")

    async def silent(self):
        """The partner does not fetch the answer, or does not close the DATA: no REQ change until 2.5 ms after the end mark.
        Returns when the node has surely given up; commands that shall come before that must be told before."""
        self.free = self.mark + 2500
        self.rules.silent(self.mark)
        await until(self.mark + 2101)

    # ---- the computer
    async def tell(self, *commands):
        """The computer sends these commands (or parts of one). None may come while an answer is running. Outside of WAIT a node
        may leave the bytes in the queue of the chip, so there only four can be sent for sure."""
        assert self.rules.state != "ANSWER" and not self.stuck, "the test sends a command at a time that the text forbids"
        await self._settle()
        if self.rules.held is None:                             # a 53, or its rest, waits until 4B or 58 has come
            await self._all()
        if self.frames:
            await until(self.mark + 101)
        for c in commands:
            waits = self.rules.held is not None and (self.rules.waiting + c)[0] == 0x53
            self.pc.out += c
            if waits:
                await Timer(30 * min(len(c), 6), "us")          # as many as the queue of the chip takes
            else:
                await self._sent()
            self.rules.command(c, now())
        if self.rules.state == "WAIT" and len(self.rules.waiting) <= 5:     # one for the program, four for the queue
            await self._sent()
        self.done, self.lead = self.rules.done, now() + SENT + 2000

    async def _sent(self):
        last, left = now(), len(self.pc.out)
        while self.pc.out:
            await Timer(2, "us")
            if len(self.pc.out) != left:
                last, left = now(), len(self.pc.out)
            self.reports()
            assert now() - last < 5000, f"section 8: the node has not taken a byte of the computer for 5 ms, {left} are left"

    async def _settle(self):
        """Commands that 4B or 58 has set free count 2 ms after that report and after their last byte. A 45 for one of them
        has to be there before the next frame, so that nobody can doubt its place among the reports."""
        if self.rules.done != self.done or any(d[5] is not None for d in self.rules.due[self.seen:]):
            await self._all()
        if self.rules.done != self.done:
            await self._sent()
            self.done, self.lead = self.rules.done, now() + SENT + 2000

    async def hold(self):
        """The computer takes the reports that are due and then stops: nothing moves between it and the chip."""
        await self._all()
        await self.pc.lock.acquire()
        self.stuck = True

    async def let_go(self):
        """The computer goes on and takes what has waited: each byte has 2 ms from now or from the byte before it. No other
        report may be caused before all of them have come, because the text lets only one 52 and one 42 wait."""
        self.pc.lock.release()
        self.stuck, self.behind, self.freed = False, True, now()
        await self._all()

    def reports(self):
        """Compares the bytes that have come with the reports that are due, their times too, and looks for a missing one."""
        got, due = self.pc.got, self.rules.due
        while self.seen < len(got):
            b, t = got[self.seen], got.at[self.seen]
            rule = f"{REPORT.get(b, 'section 8')} ({self.rules.answer.rule if self.rules.answer else 'no frame yet'})"
            rule = "R20, " * (b == 0x45 and self.rules.blocked()) + rule
            assert self.seen < len(due), f"{rule}: the node reports {b:02X} at {t:.0f} us though no report is due"
            value, first, _, rule, name, _ = due[self.seen]
            assert b == value, f"{rule}: report {name} is due, but {b:02X} comes instead of {value:02X}" + (
                f" ({REPORT[b]})" if b in REPORT else "")
            assert t >= first - TOL, f"{rule}, section 8: report {name} starts at {t:.0f} us, before its cause at {first:.0f} us"
            last = self._latest()
            assert t <= last + LINK, f"{rule}, section 8: a byte of report {name} comes at {t:.0f} us, later than {last:.0f} us"
            self.seen += 1
        self.behind = self.behind and self.seen < len(due)
        if self.seen < len(due) and not self.stuck:
            _, _, _, rule, name, _ = due[self.seen]
            last = self._latest()
            assert now() <= last + LINK, f"{rule}, section 8: report {name} has not come within 2 ms, until {last:.0f} us"

    def _latest(self):
        """The latest time of the next report byte: 2 ms after its cause or after the 4B or 58 that has set its command free;
        after a pause of the computer also 2 ms after the pause and after the byte before it."""
        (_, _, last, _, _, by), at = self.rules.due[self.seen], self.pc.got.at
        if by is not None:
            last = at[by]
        if self.behind:
            last = max(last, self.freed, at[self.seen - 1] if self.seen else 0)
        return last + 2000

    async def _all(self):
        self.reports()
        while self.seen < len(self.rules.due):
            await Timer(5, "us")
            self.reports()

    async def finish(self, quiet=100):
        """The end of a test: every report has come and no other one, and the wires are at rest."""
        assert self.rules.state == "WAIT" and not self.stuck, "the test ends within an exchange or a pause of the computer"
        await self._all()
        await until(max(self.mark + 100, now()) + quiet)
        if not self.frames:
            await until(self.up)
        self.reports()
        self._rest()
        for task in self.tasks:
            task.cancel()
