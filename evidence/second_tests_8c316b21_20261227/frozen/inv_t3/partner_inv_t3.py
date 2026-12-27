# 지어낸 프로토콜 inv_t3(SlotCall)의 상대 장치 모형: 요청을 판정해 부르고 응답하며, 노드가 본문의 문장을 어기면 문장 번호와 시각을 적어 알림
"""The partner of protocol inv_t3 (SlotCall), written from spec.md alone.

  Wires    records the four wires and checks the timing of section 3 (R1 to R4) while the edges come
  Judge    an expected node: it knows which frame, sign and report the text allows or demands next, and until when
  Partner  the partner's behaviour (calls, responses, signs) on top of both

Every breach becomes one line in Partner.errors: the statement, the time, what the text demands, what was seen. The waits
of the tests (done, idle, until) raise AssertionError as soon as there is one. Times are in ns inside, in us in messages."""
import random

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

CLK, FRM, DO, DI = 0, 1, 2, 3                       # P0 to P3, in the order in which the text names the wires
NAME = {CLK: "CLK", FRM: "FRM", DO: "DO", DI: "DI"}
US = 1000


def now():
    """Whole ns. cocotb starts every test some ps later than the last one, the same for all events of the test."""
    return round(get_sim_time("ps")) // 1000


def us(t):
    return f"{t / US:.2f} us"


def hexs(data):
    return " ".join(f"{b:02X}" for b in data)


def short(data):
    """At most ten bytes, for the messages."""
    return hexs(data) if len(data) <= 10 else f"{hexs(data[:8])} ... ({len(data)} bytes)"


def check12(data):
    """Section 6: bytes in frame order, bit 0 first."""
    r = 0xFFF
    for b in data:
        for i in range(8):
            t = (r >> 11) ^ (b >> i & 1)
            r = r << 1 & 0xFFF
            if t:
                r ^= 0x86D
    return r


def frame(ctl, payload=()):
    """The bytes of a request or a response, section 5."""
    body = [ctl, len(payload), *payload]
    c = check12(body)
    return body + [c >> 8, c & 0xFF]


RESET = frame(0x40)


def bits_of(data):
    return [b >> i & 1 for b in data for i in range(7, -1, -1)]


def bytes_of(bits):
    return [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits) // 8 * 8, 8)]


def judge_response(request, got):
    """The cause by section 7, "Judging a response", in its order; 0 for a good response. got: the bytes on DI."""
    n = got[1]
    if n > 64:
        return 3
    c = check12(got[:n + 2])
    if got[n + 2:n + 4] != [c >> 8, c & 0xFF]:
        return 2
    if (got[0] ^ request[0]) & 0xC0 or got[0] & 0x1F or (request[0] & 0x40 and n):
        return 3
    return 0


def sealed(body):
    """Any CTL, LEN and payload with the check that belongs to them."""
    c = check12(body)
    return [*body, c >> 8, c & 0xFF]


def longer(n):
    """A response whose only fault is LEN = n above 64: the payload and the check would fit."""
    return lambda good: sealed([good[0], n, *(i * 7 & 0xFF for i in range(n))])


# Wrong responses, one thing broken at a time: {name: (function from the good response to the bytes on DI, cause)}
WRONG = {"S inverted": (lambda r: sealed([r[0] ^ 0x80, *r[1:-2]]), 3), "Z inverted": (lambda r: sealed([r[0] ^ 0x40, *r[1:-2]]), 3)}
for _b in range(5):
    WRONG[f"CTL bit {_b} set"] = (lambda r, b=_b: sealed([r[0] | 1 << b, *r[1:-2]]), 3)
for _b in range(4, 8):
    WRONG[f"CHK high bit {_b} set"] = (lambda r, b=_b: [*r[:-2], r[-2] | 1 << b, r[-1]], 2)
WRONG["LEN bit 1 flipped"] = (lambda r: [r[0], r[1] ^ 2, *r[2:]], 2)
WRONG["CHK high bit 3 flipped"] = (lambda r: [*r[:-2], r[-2] ^ 8, r[-1]], 2)
WRONG["CHK low bit 0 flipped"] = (lambda r: [*r[:-1], r[-1] ^ 1], 2)
WRONG["CTL bit 7 flipped"] = (lambda r: [r[0] ^ 0x80, *r[1:]], 2)          # check and S are wrong: the check is judged first
WRONG["CTL bit 5 flipped"] = (lambda r: [r[0] ^ 0x20, *r[1:]], 2)
for _n in (65, 128, 255):
    WRONG[f"LEN {_n}"] = (longer(_n), 3)


class Frame:
    """What the wires did from an FRM fall to the FRM rise."""

    def __init__(self, kind, fall):
        self.kind, self.fall, self.rise = kind, fall, None
        self.falls, self.rises = [], []             # times of the CLK edges
        self.do = []                                # (time, level) of the changes of DO
        self.bits = []                              # the level of DO (request) or DI (response) at each CLK rise

    def data(self):
        return bytes_of(self.bits)

    def place(self, k):
        return f"bit {7 - k % 8} of slot {k // 8}"


class Wires:
    """Watches the wires and checks R1 to R4. The subclass gets request_seen, response_seen, sign_seen and more."""

    def __init__(self, side):
        self.side = side
        self.errors, self.log = [], []
        self.fr = None                              # the frame that is running
        self.level = {p: side.level(p) for p in (CLK, FRM, DO, DI)}
        self.sign_start = None                      # DO fell at this time while FRM was high
        for pin, act in ((CLK, self._clk), (FRM, self._frm), (DO, self._do), (DI, self._di)):
            if pin != DI and self.level[pin] != 1:
                self.fail("R1", now(), f"{NAME[pin]} high at rest", f"{NAME[pin]} is low")
            cocotb.start_soon(self._watch(pin, act))

    def fail(self, rule, t, demand, seen):
        self.errors.append(f"{rule} broken at {us(t)}: the text demands {demand}; seen: {seen}")
        self.log.append(f"{us(t)} *** {rule}")

    def note(self, t, text):
        self.log.append(f"{us(t)} {text}")

    def within(self, rule, t, value, lo, hi, what):
        """value, lo and hi in ns, limits included."""
        if not lo <= value <= hi:
            self.fail(rule, t, f"{what} of {lo / US:g} to {hi / US:g} us", f"{value / US:.3f} us")

    async def _watch(self, pin, act):
        line = self.side.line(pin)
        while True:
            await line.value_change
            try:
                lv = self.side.level(pin)
            except ValueError:                      # x on tb_wires.v
                self.fail("R1", now(), f"one driver for {NAME[pin]}", "node and partner drive it to different levels")
                continue
            if lv != self.level[pin]:
                self.level[pin] = lv
                act(now(), lv)

    # ---- section 3
    def _clk(self, t, lv):
        f = self.fr
        if f is None:
            self.fail("R1", t, "CLK high while FRM is high", f"CLK goes {'high' if lv else 'low'} outside a frame")
            return
        k = len(f.falls)
        if lv == 0:
            if k == 0:
                self.within("R2", t, t - f.fall, 1800, 2200, f"{f.kind}: FRM fall to first CLK fall")
            elif k % 8:
                self.within("R2", t, t - f.rises[-1], 700, 900, f"{f.kind}: CLK high before {f.place(k)}")
            else:
                self.within("R2/R3", t, t - f.rises[-1], 3800, 4200,
                            f"{f.kind}: CLK high from the 8th rise of slot {k // 8 - 1} to the 1st fall of slot {k // 8}")
            f.falls.append(t)
            self.clk_fell(f, k)
        elif k:
            self.within("R2", t, t - f.falls[-1], 700, 900, f"{f.kind}: CLK low in {f.place(k - 1)}")
            f.rises.append(t)
            f.bits.append(self.level[DO if f.kind == "request" else DI])
            if self.side.other(DI) is not None:
                self.fail("R1", t, "DI driven by the partner only", f"the node drives DI to {self.side.other(DI)}")
        if len(f.falls) > 68 * 8:
            self.fail("R4", t, "at most 68 slots in a frame", "more than 544 CLK pulses")

    def _frm(self, t, lv):
        if lv == 0:
            if self.level[DO] == 0:
                self.fail("R18 (section 8)", t, "a node sign wholly inside an FRM-high time",
                          "FRM falls while DO is low")
                self.sign_start = None
            self.fr = Frame(self.kind_of_fall(t), t)
            self.frame_starts(self.fr)
            return
        f, self.fr = self.fr, None
        if f is None:
            return
        f.rise = t
        if not f.rises or len(f.falls) != len(f.rises):
            self.fail("R2", t, "whole CLK pulses inside every frame",
                      f"FRM rises after {len(f.falls)} falls and {len(f.rises)} rises of CLK")
        else:
            self.within("R2", t, t - f.rises[-1], 1500, 1700, f"{f.kind}: last CLK rise to FRM rise")
        self._check_do(f)
        self.log.append(f"{us(f.fall)} to {us(t)} {f.kind} {hexs(f.data())}" + (f" + {len(f.bits) % 8} bits" if len(f.bits) % 8 else ""))
        (self.request_seen if f.kind == "request" else self.response_seen)(f)

    def _do(self, t, lv):
        if self.fr is not None:
            self.fr.do.append((t, lv))
        elif lv == 0:
            self.sign_start = t
            self.sign_starts(t)
        elif self.sign_start is not None:
            start, self.sign_start = self.sign_start, None
            self.within("R18 (section 8)", t, t - start, 3600, 4400, "a node sign, DO low while FRM is high,")
            self.note(start, f"node sign, {(t - start) / US:.2f} us long")
            self.sign_seen(start, t)

    def _di(self, t, lv):
        if self.side.other(DI) is not None:
            self.fail("R1", t, "DI driven by the partner only", f"the node drives DI to {self.side.other(DI)}")
        if lv == 0:
            self.di_low, self.di_whole = t, self.fr is None
        else:
            self.pulse_seen(self.di_low, t, self.di_whole and self.fr is None and self.last_fall < self.di_low)

    def _check_do(self, f):
        """DO against the CLK edges of a whole frame; the first breach of the frame is enough."""
        if f.kind == "response":
            if f.do:
                self.fail("R2", f.do[0][0], "DO high during a response",
                          f"DO goes {'high' if f.do[0][1] else 'low'} {us(f.do[0][0] - f.fall)} after its FRM fall")
            return
        if not f.rises:
            return
        for t, lv in f.do:
            k = sum(x <= t for x in f.falls) - 1
            after = t - f.falls[k] if k >= 0 else None
            if k >= 0 and 200 <= after <= 400:
                continue
            if k == len(f.falls) - 1 and lv == 1 and t > f.rises[-1]:
                if not 700 <= t - f.rises[-1] <= 900:
                    self.fail("R2", t, "DO going high 0.7 to 0.9 us after the last CLK rise of the request",
                              f"DO goes high {(t - f.rises[-1]) / US:.3f} us after it")
                    return
                continue
            where = "before the first CLK fall" if k < 0 else f"{after / US:.3f} us after the CLK fall of {f.place(k)}"
            self.fail("R2", t, "DO changing only 0.2 to 0.4 us after a CLK fall of the request",
                      f"DO goes {'high' if lv else 'low'} {where}")
            return
        if self.level[DO] == 0:
            self.fail("R2", f.rise, "DO going high 0.7 to 0.9 us after the last CLK rise of the request",
                      "DO still low at the FRM rise")


class Report:
    RULE = {0x52: "R16", 0x46: "R12", 0x4D: "R20", 0x42: "R17", 0x4C: "R19"}

    def __init__(self, data, lo, hi, cause):
        self.data, self.lo, self.hi, self.cause = list(data), lo, hi, cause     # the cause lies between lo and hi
        self.rule = self.RULE[data[0]]


class Command:
    def __init__(self, data, lo, hi):
        self.data, self.lo, self.hi = data, lo, hi                              # its last byte arrived between lo and hi
        self.bad = data[0] != 0x53 or data[1] > 64
        self.payload = data[2:]


class Judge(Wires):
    """The node as the text describes it: which frame, sign and report may come, and which must have come by now."""

    def __init__(self, side, pc, power=None):
        self.pc = pc
        self.t0 = now()
        self.power = power or (self.t0 - 5 * US, self.t0)   # the node's program started between these two times
        self.in_step, self.s, self.was_in_step = False, 0, False
        self.cmds, self.part = [], []       # complete commands that wait; the bytes of an incomplete one
        self.sending = None                 # the bytes of the running exchange's present frame
        self.payload, self.tries = None, 0
        self.fresh = []                     # the payloads whose data frame has been sent
        self.latency = None                 # from the arrival of the last command to its first FRM fall
        self.next = None                    # (lo, hi, rule, words) for the next FRM fall inside an exchange
        self.awaiting = False               # the partner is going to call
        self.call_at = None                 # a timely call that has no FRM fall yet
        self.end = None                     # (lo, hi): the last attempt of the last command ended here
        self.failed_last = self.last_bad = False
        self.last_rise = self.last_fall = -1
        self.sign_ref = self.power          # the node's signs count from here
        self.sign_end = -1e9
        self.want, self.rep = [], []        # reports that are due, in order; the bytes of the one that is coming in
        self.read, self.last_report = 0, -1e9
        self.reports = []                   # every whole report that came: (bytes, time of the last byte)
        self.holds = []                     # [from, to] while the test keeps the computer from reading
        self.high = 0                       # FRM-high time up to the last FRM fall
        self.high_from = self.t0
        self.spans = [dict(ref=self.power[0] - self.t0, sure=self.power[1] - self.t0, may=None, must=None, got=None)]
        super().__init__(side)
        self.outbox = pc.out = Outbox(pc.out)

    # ---- commands
    def arrivals(self):
        for t, b in self.outbox.taken[:]:
            self.outbox.taken.pop(0)
            self.arrived(b, t + 4500, t + 5200)
        while self.sending is None and self.cmds and self.cmds[0].bad:
            c = self.cmds.pop(0)
            lo, hi = (max(a, b) for a, b in zip((c.lo, c.hi), self.end or (0, 0)))
            self.want.append(Report([0x42], lo, hi, f"bad command {hexs(c.data[:3])}"))
            self.last_bad = True

    def arrived(self, b, lo, hi):
        """A byte reached the chip between lo and hi."""
        self.part.append(b)
        p = self.part
        if p[0] != 0x53 or len(p) > 1 and len(p) == 2 + p[1]:
            self.part = []
            self.cmds.append(Command(p, lo, hi))
            self.note(hi, f"the command {short(p)} has arrived")

    def start_window(self, t):
        """(lo, why, hi) for the first FRM fall of the command that is next; hi None while a report is still due, or when the
        computer stopped after the command had arrived."""
        c = self.cmds[0]
        lo = [(c.lo, "the arrival of the command's last byte"), (self.sign_end + 5 * US, "5 us after the end of the node's sign")]
        hi = [c.hi, self.last_report]
        if self.end:
            lo += [(self.end[0], "the end of the previous command's last attempt")]
        if self.last_rise >= 0:
            lo += [(self.last_rise + 100 * US, "100 us after the previous FRM rise")]
            hi += [self.last_rise + 100 * US]
        stopped = any(b is None or b > c.hi + 5 * US for _, b in self.holds)
        return *max(lo), None if stopped or self.pending(t) else max(hi) + 200 * US

    # ---- frames
    def kind_of_fall(self, t):
        return "request" if self.call_at is None else "response"

    def frame_starts(self, f):
        t = f.fall
        self.timers(t)
        self.high, self.high_from, self.last_fall = self.high_time(t), None, t
        if f.kind == "response":
            self.within("R8", t, t - self.call_at, 4000, 10000, "FRM fall after the fall of a timely call")
            self.call_at = None
            return
        self.arrivals()
        if self.awaiting:                                   # between the request and the partner's call
            self.fail("R8", t, "FRM high until the partner calls (DI low 5 us or more after the FRM rise of the request)",
                      f"FRM falls {us(t - self.last_rise)} after that rise, and DI has not fallen since")
            self.awaiting = False
            return
        if self.next is not None:                           # the frame that follows inside an exchange
            lo, hi, rule, words = self.next
            if t < lo or t > hi and not self.excused(lo):
                self.fail(rule, t, f"{words} between {us(lo)} and {us(hi)}", f"FRM falls at {us(t)}")
            self.next, self.tries = None, self.tries + 1
            if self.tries == 1:
                self.fresh.append(self.payload)
            return
        if not self.cmds:
            if self.part:
                self.fail("section 7 (Start)", t, "no frame before the last byte of the command has arrived",
                          f"FRM falls after {len(self.part)} bytes of it: {hexs(self.part[:8])}")
            elif self.failed_last:
                self.fail("R11", t, "no frame sent over four times", "FRM falls again after the fourth failed attempt")
            elif self.last_bad:
                self.fail("R17", t, "no frame for a bad command", "FRM falls after a bad command, and no good one waits")
            elif self.end:
                self.fail("section 7 (Success)", t, "that a good response ends the exchange (M = 1 is no fault), and no frame without a command",
                          f"FRM falls though the response at {us(self.end[0])} was good and no command is left")
            else:
                self.fail("section 7 (Start)", t, "no frame without a command", "FRM falls though no command has been given")
            self.sending = self.sending or RESET
            return
        lo, why, hi = self.start_window(t)
        c = self.cmds.pop(0)
        self.last_bad = False
        if t < lo:
            self.fail("section 7 (Start)", t, f"a first FRM fall no earlier than {why}, {us(lo)}", f"FRM falls at {us(t)}")
        if hi is not None and t > hi:
            self.fail("section 7 (Start)", t, f"a command's first FRM fall by {us(hi)}", f"FRM falls at {us(t)}")
        if t > self.sign_ref[1] + 1050 * US and c.lo > self.sign_ref[1] + 1050 * US:
            self.sign_missing(t)
        self.payload, self.tries = c.payload, 1
        self.sending = frame(self.s << 7, c.payload) if self.in_step else RESET
        self.latency = t - c.hi
        if self.in_step:
            self.fresh.append(c.payload)

    def excused(self, since):
        """Section 9: an exchange may stand still while the computer does not read."""
        return any(b is None or b > since for _, b in self.holds)

    def request_seen(self, f):
        self.rises(f.rise)
        data, want = f.data(), self.sending
        if data == want and len(f.bits) == 8 * len(want):
            return
        again = "the same bytes in every sending of a frame: " if self.tries > 1 else ""
        what = "reset frame" if want == RESET else "data frame"
        i = next((i for i, (a, b) in enumerate(zip(data, want)) if a != b), None)
        if again:
            rule = "R10" if self.last_cause == 2 else "section 7 (Attempts)"
        elif i is None:
            rule = "R4"
        elif i == 0:
            rule = "section 7 (Reset)" if self.in_step and data == RESET else "R7" if self.in_step else "R13" if self.was_in_step or self.failed_last else "R6"
        else:
            rule = "R5" if i >= len(want) - 2 else "section 5 (LEN)" if i == 1 else "section 5 (payload)"
        self.fail(rule, f.rise, f"{again}the {what} {short(want)} ({len(want)} slots)", f"{short(data)} ({len(f.bits)} CLK pulses)"
                  + (f", slot {i} is {data[i]:02X} instead of {want[i]:02X}" if i is not None and len(want) > 10 else ""))

    def rises(self, t):
        self.last_rise = self.high_from = t
        self.sign_ref = (t, t)

    def no_call(self):
        """The partner does not call in time: the attempt fails at the deadline of section 4."""
        self.attempt_failed(self.last_rise + 119 * US, self.last_rise + 121 * US, 1, "R9")

    def response_seen(self, f):
        self.rises(f.rise)
        data, n = f.data(), len(f.bits)
        if n < 16:
            self.fail("R4", f.rise, "at least the slots 0 and 1 in a response", f"{n} CLK pulses")
            return
        slots = 2 if data[1] > 64 else data[1] + 4
        if n != 8 * slots:
            self.fail("R14" if data[1] > 64 else "R4", f.rise, f"{slots} slots in a response with LEN = {data[1]}",
                      f"{n} CLK pulses, {n / 8:g} slots")
            return
        cause = judge_response(self.sending, data)
        if cause:
            self.note(f.rise, f"that response is wrong, cause {cause:02X}")
            rule = "R10" if cause == 2 else "R14" if data[1] > 64 else "R15" if (data[0] ^ self.sending[0]) & 0xC0 else "section 7 (Judging 3)"
            self.attempt_failed(f.rise, f.rise, cause, rule)
            return
        self.timers(f.rise)
        self.zero(f.rise)
        if data[0] & 0x20:
            self.want.append(Report([0x4D], f.rise, f.rise, "good response with M = 1"))
        if self.sending == RESET:
            self.in_step, self.was_in_step, self.s = True, True, 0
            self.sending, self.tries = frame(0, self.payload), 0
            self.next = (f.rise + 100 * US, f.rise + 300 * US, "R6 (section 7, Reset)", "the data frame's FRM fall 100 to 300 us after the good reset response,")
        else:
            self.want.append(Report([0x52, data[1], *data[2:-2]], f.rise, f.rise, "good data response"))
            self.s ^= 1
            self.finish(f.rise, f.rise, False)

    def attempt_failed(self, lo, hi, cause, rule):
        self.last_cause = cause
        if self.tries < 4:
            self.next = (lo + 100 * US, hi + 200 * US, rule,
                         f"the next attempt (number {self.tries + 1}) 100 to 200 us after the failure with cause {cause:02X},")
            return
        self.in_step = False
        self.want.append(Report([0x46, cause], lo, hi, f"fourth failed attempt, cause {cause:02X}"))
        self.finish(lo, hi, True)

    def finish(self, lo, hi, failed):
        self.sending = self.next = None
        self.end, self.failed_last = (lo, hi), failed
        self.arrivals()

    # ---- signs of the node
    def sign_missing(self, t):
        self.fail("R18", t, "a node sign 950 to 1050 us after the later of the last FRM rise and the last sign start, "
                  f"so by {us(self.sign_ref[1] + 1050 * US)}", "DO high all the time")

    def sign_starts(self, t):
        lo, hi = self.sign_ref[0] + 950 * US, self.sign_ref[1] + 1050 * US
        if self.sending is not None:
            self.fail("R18", t, "no node sign while an exchange is running", "DO falls between two frames of an exchange")
        elif not lo <= t <= hi:
            self.fail("R18", t, "a node sign 950 to 1050 us after the later of the last FRM rise and the last sign start, "
                      f"so between {us(lo)} and {us(hi)}", f"DO falls at {us(t)}")
        self.sign_ref = (t, t)

    def sign_seen(self, start, end):
        self.sign_end = end

    # ---- the node's timer for a missing sign, and 4C
    def high_time(self, t):
        return self.high + (t - self.high_from if self.high_from is not None else 0)

    def timers(self, t):
        s, h = self.spans[-1], self.high_time(t)
        if s["may"] is None and h - s["ref"] >= 3400 * US:
            s["may"] = t - (h - s["ref"] - 3400 * US)
        if s["must"] is None and h - s["sure"] >= 3600 * US:
            s["must"] = t - (h - s["sure"] - 3600 * US)

    def zero(self, t, sure=True):
        """The timer returns to zero; sure = False: the text leaves open whether it does."""
        self.timers(t)
        h = self.high_time(t)
        if sure:
            self.spans[-1]["end"] = t
            self.spans = [s for s in self.spans if s["may"] is not None and s["got"] is None]
            self.spans.append(dict(ref=h, sure=h, may=None, must=None, got=None))
        else:
            self.spans[-1]["sure"] = h

    def pulse_seen(self, start, end, whole):
        """A low pulse on DI. One that began in FRM-high time may be a sign."""
        width = end - start
        if whole and 3600 <= width <= 4400:
            self.note(start, f"partner sign, {us(width)} long: the node's timer returns to zero")
            self.zero(end)
        elif self.di_whole and 2000 <= width <= 8000:
            self.zero(end, sure=False)
        elif whole:
            self.note(start, f"DI low for {us(width)}: no sign")

    def open_time(self, a, b):
        """How long the computer was reading between a and b."""
        return b - a - sum(max(0, min(b, b if y is None else y) - max(a, x)) for x, y in self.holds)

    def pending(self, t):
        """Whether a report is due, or a 4C may be."""
        return bool(self.want) or any(s["may"] is not None and s["got"] is None and self.open_time(s.get("end", t), t) <= self.way(5)
                                      for s in self.spans)

    def got_4c(self, at):
        self.timers(now())
        for s in self.spans:
            if s["got"] is None and s["may"] is not None and s["may"] <= at and self.open_time(s.get("end", at), at) <= self.way(75):
                s["got"] = self.last_report = at
                self.reports.append(([0x4C], at))
                self.note(at, "report 4C")
                return
        s = self.spans[-1]
        high = f"{(self.high_time(at) - s['ref']) / US:.0f} us of FRM-high time after the timer's last zero"
        self.fail("R19", at, "4C once, 3400 to 3600 us of FRM-high time after the timer's last zero, plus the time of the report",
                  ("a second 4C " if s["got"] else "4C ") + high)

    # ---- reports
    @staticmethod
    def way(k):
        """1000 us to hand over a report, then the way of k bytes to the computer (four of them in up to 35 us)."""
        return (1000 + 60 + 35 * ((k + 3) // 4)) * US

    def read_reports(self):
        got = self.pc.got
        while self.read < len(got) and not self.errors:
            b, at = got[self.read], round(got.at[self.read] * US)
            self.read += 1
            if not self.rep and b == 0x4C:
                self.got_4c(at)
                continue
            if not self.want:
                rule, words = Report.RULE.get(b, "section 9 (Reports)"), "no report but those whose cause has come"
                if self.next is not None and self.tries and b in (0x52, 0x4D):
                    rule, words = self.next[2], "no success after a failed attempt"
                self.fail(rule, at, words, f"the byte {b:02X} at the computer while no report is due (the last bytes: {hexs(got[-12:])})")
                return
            r = self.want[0]
            self.rep.append(b)
            if self.rep != r.data[:len(self.rep)]:
                k = len(self.rep)
                self.fail(r.rule, at, f"the report {short(r.data)} after the {r.cause}, its bytes together",
                          f"its byte {k} is {b:02X} instead of {r.data[k - 1]:02X}")
            elif at < r.lo:
                self.fail(r.rule, at, f"the report {short(r.data)} after its cause ({r.cause}) at {us(r.lo)}", f"it comes at {us(at)}")
            elif len(self.rep) == len(r.data):
                self.want.pop(0)
                self.reports.append((r.data, at))
                self.note(at, f"report {hexs(r.data)}")
                self.rep, self.last_report = [], at

    # ---- what must have come by now
    def overdue(self, t):
        if self.side.other(DI) is not None:
            self.fail("R1", t, "DI driven by the partner only", f"the node drives DI to {self.side.other(DI)}")
        k = -len(self.rep)
        for r in self.want:
            k += len(r.data)
            if self.open_time(r.hi, t) > self.way(k):
                self.fail(r.rule, t, f"the report {short(r.data)} within 1000 us (and its way) after the {r.cause} at {us(r.hi)}",
                          f"{len(self.rep) if r is self.want[0] else 0} bytes of it")
                return
        for s in self.spans:
            if s["got"] is None and s["must"] is not None and self.open_time(s["must"], t) > self.way(k + 1):
                self.fail("R19", t, f"4C: the node's timer reached 3600 us at {us(s['must'])}", "no 4C 1000 us (and its way) later")
                return
        if self.fr is not None:
            last = max([self.fr.fall] + self.fr.falls[-1:] + self.fr.rises[-1:])
            if t - last > 4400:
                self.fail("R2", t, "the next edge of CLK or FRM at most 4.2 us after the last one inside a frame", f"none for {us(t - last)}")
        elif self.call_at is not None:
            if t - self.call_at > 10100:
                self.fail("R8", t, f"FRM low 4 to 10 us after the call that began at {us(self.call_at)}, "
                          f"{us(self.call_at - self.last_rise)} after the FRM rise of the request", "FRM still high")
        elif self.next is not None:
            lo, hi, rule, words = self.next
            if t > hi and not self.excused(lo):
                self.fail(rule, t, f"{words} between {us(lo)} and {us(hi)}", "FRM still high")
        elif self.sending is None and self.cmds:
            hi = self.start_window(t)[2]
            if hi is not None and t > hi:
                self.fail("section 7 (Start)", t, f"the first FRM fall of the command {short(self.cmds[0].data)} by {us(hi)}", "FRM still high")
        elif self.sending is None and self.sign_start is None and t > self.sign_ref[1] + 1050 * US:
            self.sign_missing(t)

    def tick(self, t):
        self.arrivals()
        self.timers(t)
        self.read_reports()
        if not self.errors:
            self.overdue(t)


class Outbox(list):
    """pc.out, which remembers when the computer took each byte to send it."""

    def __init__(self, data=()):
        super().__init__(data)
        self.taken = []

    def pop(self, i=-1):
        b = super().pop(i)
        self.taken.append((now(), b))
        return b


class Partner(Judge):
    """The partner itself. plan holds one dict for each correct request to come, in order; an empty dict, or no entry, is a
    good answer after a random allowed time. Keys: call (us from the FRM rise to the call, None = no call), wire (a function
    from the good response to the bytes that go on the wire), hold (us that a call without a CLK fall lasts), miss (True: the
    partner has just noted a missing node sign, so a response that it builds now has M = 1)."""

    def __init__(self, side, pc, power=None, seed=1, app=None, plan=(), signs=True):
        self.rnd = random.Random(seed)
        self.plan, self.signs = list(plan), signs
        self.app = app or (lambda payload: payload[::-1])
        self.known = self.stored = None             # the remembered S and the response that belongs to it
        self.missed, self.miss_ref = False, 0       # the note "node sign missing" and the timer behind it
        self.delivered, self.refused, self.requests = [], [], []
        self.answer = None
        self.usual = dict                           # makes the answer when the plan is empty
        self.di_time = lambda: self.rnd.choice((200, 500, self.rnd.randrange(200, 501, 10)))
        self.widths = lambda: self.rnd.choice((3600, 4000, 4400))
        super().__init__(side, pc, power)
        self.pull(None)
        self.sign_at = self.t0 + self.rnd.randrange(950, 1048) * US
        cocotb.start_soon(self._ticker())

    def pull(self, level):
        self.side.drive(DI, 0 if level == 0 else None)

    async def _later(self, delay, level):
        await Timer(round(delay), "ns")
        self.pull(level)

    async def _ticker(self):
        while True:
            await Timer(2, "us")
            t = now()
            self.tick(t)
            if not self.missed and self.miss_ref is not None and self.high_time(t) - self.miss_ref >= 3500 * US:
                self.missed, self.miss_ref = True, None
                self.note(t, "the partner notes a missing node sign")
            if self.signs and t >= self.sign_at and self.fr is None and self.answer is None:
                self.sign_at = t + self.rnd.randrange(950, 1048) * US
                cocotb.start_soon(self.pulse(self.widths()))

    async def pulse(self, width):
        """A low pulse on DI, width in ns."""
        self.pull(0)
        await Timer(width, "ns")
        self.pull(None)

    # ---- the request, judged at its FRM rise
    def wrong_request(self, f):
        """Why the partner does not call (section 7, Partner rules); None for a correct request."""
        d, n = f.data(), len(f.rises)
        if n < 16 or n < 8 * (d[1] + 4) and d[1] <= 64:
            return "FRM rose before the 8th CLK rise of the last slot"
        if d[1] > 64:
            return "LEN above 64"
        last = 8 * (d[1] + 4)
        if len(f.falls) > last:
            return "another CLK fall after the last slot"
        if f.rise - f.rises[last - 1] > 10 * US:
            return "FRM still low 10 us after the last CLK rise"
        if max(b - a for a, b in zip([f.fall] + f.rises, f.falls)) > 20 * US:
            return "CLK high over 20 us inside the frame"
        c = check12(d[:-2])
        if d[-2:] != [c >> 8, c & 0xFF]:
            return "check"
        if d[0] & 0x3F:
            return "CTL bits 5 to 0 not zero"
        if d[0] & 0x40 and (d[0] & 0x80 or d[1]):
            return "reset frame with S = 1 or LEN not 0"
        return None

    def request_seen(self, f):
        super().request_seen(f)
        self.sign_at = f.rise + self.rnd.randrange(450, 548) * US
        why = self.wrong_request(f)
        if why:
            self.refused.append(why)
            self.note(f.rise, f"the partner does not call: {why}")
            self.no_call()
            return
        d = f.data()
        self.requests.append((f.fall, d))
        self.miss_ref = self.high_time(f.rise)
        p = self.plan.pop(0) if self.plan else self.usual()
        self.missed = self.missed or p.get("miss", False)
        m = 0x20 if self.missed else 0
        if d[0] & 0x40:
            self.known, good = None, frame(0x40 | m)
            self.missed = False
        elif d[0] & 0x80 == self.known:
            good = self.stored
        else:
            self.delivered.append(d[2:-2])
            self.known, good = d[0] & 0x80, frame(d[0] | m, list(self.app(d[2:-2]))[:64])
            self.stored, self.missed = good, False
        call = p.get("call", self.rnd.choice((5, 100, self.rnd.uniform(5, 100))))
        if call is None:
            self.note(f.rise, "the partner does not call")
            self.no_call()
            return
        assert 5 <= call <= 119 or call > 121, "the text leaves open what the node does with this call"
        if call > 121:
            self.no_call()
        else:
            self.awaiting = True
        cocotb.start_soon(self._call(call, p.get("wire", list)(good), call <= 119, p.get("hold", 20.5)))

    # ---- the call and the response
    async def _call(self, delay, wire, timely, hold):
        await Timer(round(delay * US), "ns")
        if self.fr is not None:
            return                                          # the judge has a word for that FRM fall
        began, self.answer, self.clocked = now(), bits_of(wire), False
        self.note(began, f"the partner calls, {us(began - self.last_rise)} after the FRM rise" + ("" if timely else ": too late"))
        self.call_at, self.awaiting = began if timely else None, False
        self.pull(0)
        await Timer(round(hold * US), "ns")
        if not self.clocked:                                # no CLK fall: the partner releases DI
            self.pull(None)
            self.answer = None

    def clk_fell(self, f, k):
        if f.kind == "response" and self.answer is not None:
            self.clocked = True
            bit = self.answer[k] if k < len(self.answer) else 1
            cocotb.start_soon(self._later(self.di_time(), None if bit else 0))

    def response_seen(self, f):
        self.answer = None
        cocotb.start_soon(self._later(self.rnd.choice((200, 1000, self.rnd.randrange(200, 1001, 10))), None))
        self.sign_at = f.rise + self.rnd.randrange(450, 548) * US
        super().response_seen(f)

    def sign_seen(self, start, end):
        super().sign_seen(start, end)
        self.sign_at = end + self.rnd.randrange(450, 548) * US
        if 3600 <= end - start <= 4400:
            self.miss_ref = self.high_time(end)

    # ---- for the tests: the computer
    def send(self, *data):
        """The computer sends these bytes, one after the other."""
        for d in data:
            self.pc.out.extend([d] if isinstance(d, int) else d)

    def command(self, payload):
        self.send([0x53, len(payload), *payload])

    async def hold(self):
        """The computer stops: it neither reads nor sends until release()."""
        await self.pc.lock.acquire()
        self.holds.append([now(), None])
        self.note(now(), "the computer stops")

    def release(self):
        self.holds[-1][1] = now()
        self.pc.lock.release()
        self.note(now(), "the computer goes on")

    async def link(self, data):
        return await (getattr(self.pc, "raw", None) or self.side.xfer)(data)

    async def one(self, b):
        """While the computer is held and the chip has room: hands over one byte, which arrives 5 us after the start."""
        t = now()
        await self.link([0x20, b])
        self.arrived(b, t + 4500, now() + 200)

    async def push(self, data):
        """While the computer is held: hand these bytes to the chip at once, as fast as it takes them. Returns when the last
        one has arrived."""
        data, room = list(data), 0
        while data:
            while not room:
                room = 4 - ((await self.link([0x03] + [0] * 6))[4] >> 4 & 7)
                self.ok()                                   # a node that takes no bytes breaks something else soon
            await self.one(data.pop(0))
            room -= 1

    # ---- for the tests: waiting
    def story(self):
        return "\n  ".join(self.errors[:3] + [f"what happened before that (the node's program started at {us(self.power[0])}):"] + self.log[-14:])

    def ok(self):
        assert not self.errors, self.story()

    async def until(self, cond, what, quiet=6000):
        """Waits for cond(). Fails at once when the node has broken the text, or when FRM has not moved and no byte has moved
        for `quiet` us. The judge ends every wait for something that the text demands, so quiet is a second net."""
        size = None
        while not cond():
            self.ok()
            if size != (len(self.pc.out), len(self.pc.got)):
                size, moved = (len(self.pc.out), len(self.pc.got)), now()
            assert now() - max(moved, self.last_fall, self.last_rise) < quiet * US, \
                f"no byte and no frame for {quiet} us while the test waits for {what} (at {us(now())})\n  {self.story()}"
            await Timer(2, "us")
        self.ok()

    def quiet(self):
        return not (self.pc.out or self.outbox.taken or self.part or self.cmds or self.sending or self.want or self.rep)

    async def done(self):
        """Until every command given is finished and its reports have come."""
        await self.until(self.quiet, "the end of the commands")

    async def wait(self, t):
        """Lets t us pass, with every check running."""
        end = now() + t * US
        await self.until(lambda: now() >= end, f"{t} us to pass", t + 10)
