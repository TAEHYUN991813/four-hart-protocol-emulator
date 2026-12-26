# inv_ds 의 상대 장치 모형과 판정기: 요청 프레임을 재고 답을 보내며, 보고의 내용과 시각을 본문의 문장 번호로 따짐
"""The partner of inv_ds, and the judge of everything that the text asks of the node.

  Partner(side)            stands on drive(pin, level or None), line(pin), level(pin) and other(pin) alone. It measures every
                           change of the node, answers as its plans say, and keeps the first thing that was wrong together
                           with the number of the statement (R1, R2, ...). check() raises it.
  Answer(frame, ...)       one plan: what the partner does with one request, right or wrong on purpose.
  Step(command, ...)       one command with the request, the answer and the report that belong to it.
  Talk(partner, pc, xfer)  the computer's side: sends the commands, judges when a request starts (5.1) and the reports (6).

All times are whole ns; a name or a comment says so where it is us."""
import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

ND, NS, PD, PS = 0, 1, 2, 3             # P0 to P3, in the order in which the text names the wires
NAME = ("ND", "NS", "PD", "PS")
MARK = 0xB7                             # section 4
BIT, TOL, US = 1600, 100, 1000          # section 2, in ns
LINK = 60 * US                          # 6.3: a tester that looks late allows so much more
READ = 15 * US                          # 5.1: a request may start so long before a tester sees the last byte of the report
WRITE = 6 * US                          # the transfer that brings one byte to the node
LAZY = 3000 * US                        # 6.1: while bytes of a command wait, so long never passes without a deed of the node
RULE = {1: "R13", 2: "R12", 3: "R11", 4: "R17", 5: "R18", 6: "R19", 7: "R20", 8: "R21", 9: "R22"}


def now():
    return round(get_sim_time("ns"))


async def until(t):
    if t > now():
        await Timer(t - now(), "ns")


def octets(data):
    return list(bytes.fromhex(data)) if isinstance(data, str) else list(data)


def hexa(data):
    return " ".join(f"{b:02X}" for b in data) or "nothing"


# ---- sections 3 and 4
def coded(payload):
    """The field bytes of a payload as the sender has to code it, without the fill."""
    out, i = [], 0
    while i < len(payload):
        run = 1
        while i + run < len(payload) and payload[i + run] == payload[i]:
            run += 1
        out += [MARK, run, payload[i]] if run > 2 or payload[i] == MARK else [payload[i]] * run
        i += run
    return out


def frame(h0, field=(), n=None, fill=(), check=None):
    """The 16 bytes of a frame. n, fill and check take the place of the right ones."""
    body = [h0, len(field) if n is None else n, *field, *fill]
    body += [0] * (15 - len(body))
    return body + [sum(body) % 255 if check is None else check]


def to_bits(data):
    out = []
    for i, byte in enumerate(data):
        out += [byte >> b & 1 for b in (range(8) if 2 <= i <= 14 else range(7, -1, -1))]
    return out


def to_bytes(bits):
    out = []
    for i in range(16):
        part = bits[8 * i:8 * i + 8]
        out.append(sum(v << b for b, v in enumerate(part if 2 <= i <= 14 else part[::-1])))
    return out


def blame(got, want):
    """The statement that a request breaks which is not the one that its command asks for."""
    mirror = [int(f"{b:08b}"[::-1], 2) for b in got]
    n = want[1]
    if all(w in pair for w, *pair in zip(want, got, mirror)):
        return "R6: bytes in the wrong bit order"
    if got[0] != want[0]:
        return "section 3, R11 to R13: H0 is not the code of the command, or the frame belongs to one that had to be dropped"
    if got[:15] == want[:15]:
        return "R7: wrong check"
    if got[2:2 + n] == want[2:2 + n]:
        return "R8: H1 is not the length of the coded payload" if got[1] != n else "R8: unused field bytes are not 00"
    at = next(i for i in range(n) if got[2 + i] != want[2 + i])
    i = 0
    while i + (size := 3 if want[2 + i] == MARK else 1) <= at:
        i += size
    if size == 3 and want[3 + i] < 3:
        return "R10: one or two bytes B7 are not one triple"
    return "R9: the runs are not coded as section 4 says" + ("" if size == 3 else " (a run of 1 or 2 bytes stays as it is)")


# ---- the partner
class Answer:
    """What the partner does with one request. By default the frame as the text wants it, 12 us after Z.

    frame   the 16 bytes, or None for no answer
    wait    us from Z to the first change of the frame
    slip    slip(k): ns by which change k is off t0 + k * 1600 ns; 128 and 129 are the two last changes of a high pair
    stop    only so many bits; the wires that are high go low down us after the last one, PS first, 200 ns apart
    pause   (k, us): a gap of so many us before bit k; everything after it is late by as much
    more    so many changes too many after bit 127; an even number, or one wire stays high
    pulse   changes before the frame: (us after Z, pin, level), ..."""

    def __init__(self, data=None, wait=12, slip=None, stop=None, down=5, pause=None, more=0, pulse=()):
        self.frame = None if data is None else octets(data)
        self.wait, self.slip, self.stop, self.down = wait, slip or (lambda k: 0), stop, down
        self.pause, self.more, self.pulse = pause, more, pulse
        self.first = self.last = self.f = None          # its first change, the change before a gap that is too long, bit 127
        self.wires = ""                                 # the wire of each bit, as the tables of section 7 have it

    def timeline(self, z):
        """All changes for a request that ended at z: (time, pin, level), ..."""
        out = [(z + round(us * US), pin, level) for us, pin, level in self.pulse]
        if self.frame is not None:
            bits, high = to_bits(self.frame) + [0, 1] * self.more, {PD: 0, PS: 0}
            bits = bits[:128 + self.more if self.stop is None else self.stop]
            t0 = t = z + round(self.wait * US)
            for k, bit in enumerate(bits):
                if self.pause and k == self.pause[0]:
                    self.last, t0 = t, t0 + round(self.pause[1] * US) - BIT
                t = t0 + k * BIT + (round(self.slip(k)) if k else 0)
                pin = PD if bit != high[PD] else PS
                high[pin] ^= 1
                out.append((t, pin, high[pin]))
                self.wires += "DS"[pin == PS]
                if k == 127:
                    self.f = t
            if self.stop is not None:                   # 5.2: a partner that stops inside a frame
                self.last, t = t, t + round(self.down * US)
                for pin in (PS, PD):
                    if high[pin]:
                        out.append((t, pin, 0))
                        t += 200
            elif high[PD]:                              # section 2: a pair that is left high
                k = len(bits)
                out += [(t0 + k * BIT + round(self.slip(k)), PS, 0), (t0 + k * BIT + BIT // 2 + round(self.slip(k + 1)), PD, 0)]
        self.first = out[0][0] if out else None
        return out

    def due(self, report, z):
        """6.3: the earliest moment of a report, and C."""
        error = report[1] if report[0] == 0x15 else 0
        if error == 4:
            return z + 50 * US, z + 52 * US
        if error == 5:
            return self.first, self.first
        if error == 6:
            return self.last + 1800, self.last + 4000
        return self.f, self.f


class Request:
    """One frame of the node: the time t0 of bit 0 and z of bit 127, the bits, the wire of each (D or S), the 16 bytes."""

    def __init__(self, t0, moved, want, answer):
        self.t0, self.moved, self.want, self.answer = t0, moved, want, answer
        self.z, self.n, self.bits, self.wires, self.data = None, 0, [], "", None

    def next(self):
        """When change number n has to come."""
        return self.t0 + (self.n * BIT if self.n < 129 else 128 * BIT + BIT // 2)


class Partner:
    def __init__(self, side, start=None):
        """start: when the node started, if that was before now."""
        self.side, self.faults = side, []
        self.plans, self.requests = [], []              # (wanted frame, Answer) for the requests to come; those that came
        self.current = None                             # the request that is on the wires, up to its last change
        self.born = now() if start is None else start
        self.awake = False                              # the node has driven both its wires low
        self.moved = self.changed = -10**9              # the last change of PD or PS, and of ND or NS
        self.playing = 0                                # answers and other changes that are still under way
        for pin in range(4):
            cocotb.start_soon(self._listen(pin))
        side.drive(PD, 0)
        side.drive(PS, 0)
        cocotb.start_soon(self._guard())

    # ---- for the tests
    def fault(self, text):
        self.faults.append(f"{text} (at {now() / US:.2f} us)")

    def check(self):
        assert not self.faults, self.faults[0]

    async def ready(self):
        while not self.awake:
            self.check()
            await Timer(1, "us")

    async def play(self, changes):
        """Changes of the partner's wires: (time, pin, level), ..."""
        self.playing += 1
        for t, pin, level in changes:
            await until(t)
            self.side.drive(pin, level)
        self.playing -= 1

    # ---- what the node does
    async def _guard(self):
        """Every us: who drives the wires, and changes that do not come."""
        while not self.faults:
            node = [self.side.other(pin) for pin in range(4)]
            r = self.current
            if node[PD] is not None or node[PS] is not None:
                self.fault("R1: the node drives PD or PS, which belong to the partner")
            elif not self.awake:
                self.awake = node[:2] == [0, 0]
                if 1 in node[:2]:
                    self.fault("R1, 5.1: the node drives ND or NS high before the first frame")
                elif not self.awake and now() - self.born > 1000 * US:
                    missing = " and ".join(NAME[p] for p in (ND, NS) if node[p] is None)
                    self.fault(f"R1, 5.1: the node does not drive {missing} low within 1000 us of its start")
            elif None in node[:2]:
                self.fault(f"R1: the node has released {NAME[node.index(None)]}")
            elif r and now() > r.next() + TOL:
                if r.n < 128:
                    self.fault(f"R5: the request stops after {r.n} bits: no change for {now() - self.changed} ns (R3)")
                else:
                    self.fault(f"R4: a pair left high: {'NS' if r.n == 128 else 'ND'} does not go low in time")
            await Timer(1, "us")

    async def _listen(self, pin):
        line = self.side.line(pin)
        while True:
            await line.value_change
            if pin in (PD, PS):
                self.moved = now()
            elif self.awake and not self.faults:
                self._change(pin, str(line.value))
            elif not self.awake and str(line.value) != "0":
                self.fault(f"R1, 5.1: {NAME[pin]} is high again before the first frame")

    def _change(self, pin, level):
        """One change on ND or NS."""
        t, both, self.changed = now(), self.changed == now(), now()
        if level not in ("0", "1") or self.side.other(pin) is None:
            return self.fault(f"R1: the node has released {NAME[pin]}, or two sides drive it")
        if both:
            closing = self.current and self.current.n > 128
            return self.fault(f"{'R4' if closing else 'R2'}: ND and NS change at the same time")
        if self.current is None and not self._start(t):
            return None
        r, k = self.current, self.current.n
        off = t - r.next()
        if k < 128 and abs(off) > TOL:
            return self.fault(f"R3: bit {k} changes {t - r.t0} ns after bit 0, wanted {k * BIT} +- {TOL} ns")
        if k >= 128 and (pin != (NS, ND)[k - 128] or abs(off) > TOL):
            return self.fault(f"R4: a pair left high: {NAME[pin]} goes low {t - r.t0} ns after bit 0, wanted "
                              f"{('NS', 'ND')[k - 128]} at {r.next() - r.t0} +- {TOL} ns")
        r.n += 1
        if k < 128:
            r.bits.append(self.side.level(ND))
            r.wires += "DS"[pin]
        if k == 127:
            self._complete(r, t)
        if r.n == 130 or (r.n == 128 and not self.side.level(ND)):
            self.current = None
        return None

    def _start(self, t):
        """The first change of a frame."""
        quiet = (t - self.moved) / US
        if self.requests and t < self.requests[-1].z + 8 * US:
            self.fault(f"R5: one more change {t - self.requests[-1].z} ns after bit 127, with a pair that needs none (R4)")
        elif not self.plans:
            self.fault("R11, R12, R13, 5.1: a request that no command asks for (a dropped command, or a request sent twice)")
        elif quiet < 100:
            self.fault(f"R14: a request starts {quiet:.2f} us after the last change of PD or PS")
        else:
            self.current = Request(t, self.moved, *self.plans.pop(0))
            self.requests.append(self.current)
        return not self.faults

    def _complete(self, r, z):
        """Bit 127: is it the right request? Only then the partner answers (5.2)."""
        r.z, r.data = z, to_bytes(r.bits)
        if r.data != r.want:
            self.fault(f"{blame(r.data, r.want)}: the request is {hexa(r.data)}, wanted {hexa(r.want)}")
        else:
            cocotb.start_soon(self.play(r.answer.timeline(z)))


# ---- the computer
class Step:
    """One command and what must follow. request None: no frame may come, the command is dropped.

    slow    {i: us}: the computer waits so long before it sends byte i of the command
    alone   the command is sent only after everything of the step before it is over, the partner's changes too; otherwise it
            waits in the queue of the node while that step still runs (6.1)
    hold    the command of the next step, four bytes at most, goes along with this one, and then the computer takes no byte for
            so many us: the next request may not start before the report of this step has reached the computer (5.1)
    rule    the statement that a wrong report breaks; without it the one of the wanted report"""

    def __init__(self, command, request=None, answer=None, report=(), slow=None, alone=False, rule=None, hold=0):
        self.command, self.report = octets(command), octets(report)
        self.request, self.answer = None if request is None else octets(request), answer or Answer()
        self.slow, self.alone, self.hold = slow or {}, alone, hold
        self.rush = len(self.command) > 8 and not slow
        self.rule = rule or (RULE[self.report[1]] if self.report[0] == 0x15 else "R23")
        self.last = None                                # the place of its last byte in all that the computer sends


RIGHT = object()


def error(number):
    return [0x15, number]


def exchange(code, payload=(), reply=(), data=RIGHT, report=None, slow=None, alone=False, rule=None, **how):
    """The step of a valid command. The partner answers with reply, or with the 16 bytes data (None: not at all); how: the
    further arguments of Answer. Without report the exchange has to end well."""
    if data is RIGHT:
        data = frame(code + 0x80, coded(reply))
    return Step([0x51, code, len(payload), *payload], frame(code, coded(payload)), Answer(data, **how),
                report or [0x06, code, len(reply), *reply], slow, alone, rule)


class Sent(list):
    """pc.out, with the time at which the computer began to send each byte."""

    def __init__(self):
        super().__init__()
        self.at = []

    def pop(self, index=-1):
        self.at.append(now())
        return super().pop(index)


class Talk:
    def __init__(self, partner, pc, xfer):
        self.partner, self.pc, self.xfer = partner, pc, xfer
        pc.out = Sent()
        self.given = self.judged = self.asked = 0       # bytes for the node, bytes of its reports, requests: all so far
        self.reached = -10**9                           # when the last byte of the last report came
        self.held, self.free = False, -10**9            # the computer does nothing now; it works again since

    async def tick(self):
        self.partner.check()
        await Timer(1, "us")

    async def hold(self, us):
        """A slow computer: nothing moves for so long."""
        async with self.pc.lock:
            self.held = True
            await Timer(round(us * US), "ns")
            self.held, self.free = False, now()

    async def run(self, steps):
        """The steps one after the other. Every command that may waits in the queue while the step before it still runs."""
        self.partner.plans += [(s.request, s.answer) for s in steps if s.request]
        for s, after in zip(steps, steps[1:] + [None]):
            if s.last is None:
                await self._feed(s, after)
            await self._taken(s)
            if after and after.last is None and not (after.rush or after.slow or after.alone or after.hold):
                await self._feed(after)
            await self._judge(s, await self._request(s) if s.request else None)

    async def end(self, us=150):
        """The end of a test: neither a frame nor a byte comes that no command asked for (5.1, 6.2)."""
        stop = now() + us * US
        while now() < stop or self.partner.playing or self.partner.current:
            await self._silent("6.2: every command gives exactly one report")
            await self.tick()
        assert not self.partner.plans, "a request is missing"

    # ---- the parts of a step
    async def _feed(self, s, after=None):
        """Gives a command to the computer; a long one goes over the link of the bench, 8 us for each byte instead of 22."""
        self.given += len(s.command)
        s.last = self.given - 1
        while (s.alone and self.partner.playing) or ((s.rush or s.slow or s.hold) and self.pc.out):
            await self.tick()
        if s.rush or s.hold:
            async with self.pc.lock:
                await self._send(s)
                if s.hold:
                    self.given += len(after.command)
                    after.last = self.given - 1
                    await self._send(after, len(s.report))
                    await Timer(s.hold, "us")
            self.free = now()
            return None
        for i, byte in enumerate(s.command):
            if i in s.slow:
                await self._taken(s, self.given - len(s.command) + i - 1)
                await Timer(s.slow[i], "us")
            self.pc.out.append(byte)
        return None

    async def _send(self, s, waiting=0):
        """A command over the link of the bench. So many bytes of the report before it may wait in the chip."""
        todo, since = list(s.command), now()
        while todo:
            state = (await self.xfer([0x03, 0, 0, 0, 0]))[4]                # bytes in the two queues of the chip
            if state & 7 > waiting:
                came = (await self.xfer([0x21] + (state & 7) * [0]))[1:]
                raise AssertionError(f"{s.rule}, R24, 6.2: {hexa(came)} comes before the last byte of the command is sent")
            room = 4 - (state >> 4 & 7)
            for byte in todo[:room]:
                self.pc.out.at.append(now())
                await self.xfer([0x20, byte])
                since = now()
            del todo[:max(room, 0)]
            self.partner.check()
            assert now() - since < LAZY + LINK, f"6.1: the node takes no byte of the computer for {LAZY // US} us"

    async def _taken(self, s, last=None):
        """Waits until the computer has sent the command (or its byte number last of all)."""
        last, seen, since = s.last if last is None else last, None, now()
        while len(self.pc.out.at) <= last:
            if len(self.partner.requests) > self.asked and self.partner.requests[self.asked].z:
                self.partner.check()
                raise AssertionError("5.1: the request starts before the whole command has arrived")
            await self._silent("6.2: a byte comes before the computer has sent the whole command")
            await self.tick()
            state = len(self.pc.out.at), self.partner.changed, self.held
            if state != seen or self.held:
                seen, since = state, now()
            assert now() - since < LAZY + LINK, f"6.1: the node takes no byte of the computer for {LAZY // US} us"

    async def _silent(self, why):
        """No byte may come now. If one does, waits for the rest of it and says what it is."""
        if len(self.pc.got) > self.judged:
            await Timer(100, "us")
            self.partner.check()
            came = self.pc.got[self.judged:]
            rule = RULE.get(came[1], "6.2") if len(came) > 1 and came[0] == 0x15 else "R23"
            raise AssertionError(f"{rule}, {why}: {hexa(came)} came")

    async def _request(self, s):
        """5.1: waits for the first change of the request, and judges its time."""
        arrived, p = self.pc.out.at[s.last], self.partner
        self.asked += 1
        while len(p.requests) < self.asked:
            await self._silent(f"5.1: a report instead of the request {hexa(s.request)}")
            met = max(arrived + WRITE, self.reached, p.moved + 100 * US)
            assert now() <= met + 1002 * US, f"R15: no request {(now() - met) // US} us after all of 5.1 is true"
            await self.tick()
        r = p.requests[self.asked - 1]
        met = max(arrived + WRITE, self.reached, r.moved + 100 * US)
        assert r.t0 <= met + 1000 * US, f"R15: the request starts {(r.t0 - met) / US:.2f} us after all of 5.1 is true"
        assert r.t0 >= arrived, "5.1: the request starts before the whole command has arrived"
        assert r.t0 >= self.reached - READ, \
            f"5.1: the request starts {(self.reached - r.t0) / US:.0f} us before the last report has reached the computer"
        while r.z is None:
            await self.tick()
        self.partner.check()                            # a wrong request has no answer, and so no times for a report
        return r

    async def _judge(self, s, r):
        """6.2 and 6.3: the bytes of the report and the time of each."""
        early = self.pc.out.at[s.last]
        early, c = r.answer.due(s.report, r.z) if r else (early, max(early + WRITE, self.reached))
        for m, want in enumerate(s.report):
            place = self.judged + m
            while len(self.pc.got) <= place:
                await self.tick()
                limit = max(c, self.free) + (300 + 100 * m) * US + LINK
                assert self.held or now() <= limit + 2 * US, \
                    f"{s.rule}, R24: byte {m + 1} of the report {hexa(s.report)} is missing, {(now() - c) // US} us after C"
            at = round(self.pc.got.at[place] * US)
            if self.pc.got[place] != want:
                await Timer(100, "us")
                raise AssertionError(f"{s.rule}: the report is {hexa(self.pc.got[self.judged:])}, wanted {hexa(s.report)}")
            assert at >= early, f"R24: byte {m + 1} of the report {hexa(s.report)} comes {early - at} ns too early"
            limit = max(c, self.free) + (300 + 100 * m) * US + LINK
            assert at <= limit, f"R24: byte {m + 1} of the report {hexa(s.report)} comes {(at - c) / US:.0f} us after C"
        self.judged += len(s.report)
        self.reached = at
