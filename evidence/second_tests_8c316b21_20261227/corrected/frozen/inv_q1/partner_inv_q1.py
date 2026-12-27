# FourDrop 상대 장치(partner) 모형: 요청과 확인을 보내고 응답을 받으면서 노드가 R1 ~ R22 를 시간까지 지키는지 검사
"""The partner of a FourDrop node, written against drive(pin, level or None), line(pin), level(pin) and other(pin).

Every check says which statement of the text (R1, R2, ...) is broken, what the text demands and what was seen. All times
are in us of simulation time. The partner itself keeps to the text unless a test asks it for something else."""
from collections import deque

import cocotb
from cocotb.triggers import Event, First, Timer
from cocotb.utils import get_sim_time

D = (0, 1, 2, 3)                # D0 to D3 are P0 to P3
A = 4                           # A is P4
WIRES = D + (A,)
NAME = ("D0", "D1", "D2", "D3", "A")
EPS = 0.021                     # one clock of the chip (20 ns), given to the node at every limit
LINK = 60.0                     # BENCH.md: a byte needs up to 60 us from the program to pc.got


def now():
    return get_sim_time("ns") / 1000.0


def hexs(data):
    return " ".join(f"{b:02X}" for b in data) or "nothing"


DEAF = "R1/R2: only the receiver of a pulse drives A, and at rest all wires are released (sections 1 and 2)"
IGNORE = "R14: after a wire fault the node ignores the wires until all five have been high for 100 us (section 4)"


class Broken(AssertionError):
    """A statement of the text is broken."""


# ---------------------------------------------------------------- the coding of section 3

def parity(b):
    return bin(b).count("1") & 1


def byte_pulses(b, par=None):
    """The five pulses of a byte: the wire number of each. par replaces the parity pulse."""
    return [b & 3, b >> 2 & 3, b >> 4 & 3, b >> 6 & 3, parity(b) if par is None else par]


def pulses_of(data):
    return [k for b in data for k in byte_pulses(b)]


def send_order(n):
    """Row i div 4, column i mod 4; column 0 from top to bottom, then 1, 2 and 3; empty cells skipped."""
    rows = (n + 3) // 4
    return [4 * r + c for c in range(4) for r in range(rows) if 4 * r + c < n]


def xor(data):
    x = 0
    for b in data:
        x ^= b
    return x


def frame(header, payload=()):
    """The bytes of a good frame in the order of the wires."""
    payload = list(payload)
    return [header] + [payload[i] for i in send_order(len(payload))] + [header ^ xor(payload)]


def request(s, payload=()):
    return frame(0x00 | s, payload)


def reply(s, payload=()):
    return frame(0x02 | s, payload)


def acknowledge(s):
    return frame(0x04 | s)


# ---------------------------------------------------------------- the partner

class Partner:
    """The primitives: sleep, send (a frame of pulses), receive (a reply), and a guard that watches all five wires."""

    def __init__(self, bench):
        self.b = bench
        self.failed = None              # the message of the first broken statement
        self._stop = Event()
        self.a_ok = False               # the node may hold A low now
        self.d_ok = False               # the node may send now
        self.quiet = "R1: at rest all wires are released"      # what is broken if the node pulls a D wire low now
        self.deaf = DEAF                                        # what is broken if it pulls A low now
        self.lines = [bench.line(p) for p in WIRES]
        self.trace = deque(maxlen=12)
        self.got = None                 # the bytes at the computer (pc.got), for the report of a failure
        self._seen = [None] * 5
        self.high_since = now()         # the moment all five wires became high
        self.t0 = self.t1 = -1e9        # t0 of the last frame, the last step 1 of this side
        self.pulses_seen = 0            # pulses that the node acknowledged
        self._task = cocotb.start_soon(self._watch())

    # ---- broken statements
    def _note(self, stmt, demand, seen):
        if self.failed is None:
            last = "; ".join(self.trace) or "none"
            self.failed = f"{stmt} broken at {now():.2f} us. The text demands: {demand}. Seen: {seen}.\n  last changes of drive: {last}"
            if self.got is not None:
                n = len(self.got)
                self.failed += "\n  last bytes at the computer: " + (
                    "; ".join(f"{self.got[i]:02X} at {self.got.at[i]:.1f}" for i in range(max(0, n - 6), n)) or "none")
        self._stop.set()

    def fail(self, stmt, demand, seen):
        self._look()
        self._note(stmt, demand, seen)
        raise Broken(self.failed)

    def check(self):
        if self.failed is not None:
            raise Broken(self.failed)

    # ---- the guard
    async def _watch(self):
        high = all(self.b.level(p) for p in WIRES)
        while self.failed is None:
            await First(*[ln.value_change for ln in self.lines], Timer(1000, "ns"))
            t = now()
            await Timer(1, "ns")                                # both drivers have settled
            self._look()
            was, high = high, all(self.b.other(p) != 0 for p in WIRES) and all(self.b.level(p) for p in WIRES)
            if high and not was:
                self.high_since = t

    def _look(self):
        """Who drives what, now: notes what the text forbids at any time."""
        out = [self.b.other(p) for p in WIRES]
        for p in WIRES:
            if out[p] != self._seen[p]:
                if self._seen[p] is not None or out[p] is not None:
                    word = {0: "low", 1: "HIGH", None: "released"}[out[p]]
                    self.trace.append(f"node {NAME[p]} {word} {now():.2f}")
                self._seen[p] = out[p]
        if self.failed is not None:
            return
        for p in WIRES:
            if out[p] == 1:
                return self._note("R1", "the node only drives a wire low or releases it, it never drives high (section 1)",
                                  f"it drives {NAME[p]} high")
        low = [p for p in D if out[p] == 0]
        if out[A] == 0 and not self.a_ok:
            stmt, demand = self.deaf.split(": ", 1)
            return self._note(stmt, demand, "the node pulled A low")
        if low and not self.d_ok:
            stmt, demand = self.quiet.split(": ", 1)
            return self._note(stmt, demand, f"the node pulled {' and '.join(NAME[p] for p in low)} low")
        if len(low) > 1:
            return self._note("R3/R6", "a pulse is one D wire low, all other D wires released (section 2)",
                              f"the node holds {' and '.join(NAME[p] for p in low)} low together")

    # ---- driving and waiting
    def drive(self, pin, level):
        self.b.drive(pin, level)
        self.trace.append(f"partner {NAME[pin]} {'released' if level is None else 'low'} {now():.2f}")

    def stop(self):
        """Takes the partner off the wires."""
        self._task.cancel()
        for p in WIRES:
            self.b.drive(p, None)

    async def until(self, t):
        """Sleep until the time t; ends at once if the guard has seen something."""
        self.check()
        dt = round((t - now()) * 1000)
        if dt > 0:
            await First(Timer(dt, "ns"), self._stop.wait())
        self.check()

    async def sleep(self, us):
        await self.until(now() + us)

    async def level(self, pin, want, t):
        """Wait until the wire has the level; returns the moment, or None if it has not come by the time t."""
        line = self.b.line(pin)
        while True:
            self.check()
            if self.b.level(pin) == want:
                return now()
            dt = round((t - now()) * 1000)
            if dt <= 0:
                return None
            await First(line.value_change, Timer(dt, "ns"), self._stop.wait())

    # ---- the partner as the sender (R2)
    async def pulse(self, k, hold=0.5, late=None, what="a pulse", race=False):
        """One pulse on Dk, steps 1 to 4; returns the moment of step 4.
        hold: step 3 comes so long after step 2. late: another D wire goes low 0.1 us after step 2 and is released before
        step 3. race: the node may begin its own frame until it has pulled A; then this side gives way and None comes back."""
        self.check()
        self.a_ok = True
        t1 = self.t1 = now()
        self.drive(k, 0)
        if race:
            if not await self._race(k, t1, what):
                return None
        t2 = await self.level(A, 0, t1 + 60)
        demand = "the receiver pulls A low 0.5 to 10 us after the sender has pulled Dk low (section 2, step 2)"
        if t2 is None:
            self.fail("R2", demand, f"A stayed high for 60 us after {NAME[k]} went low at {t1:.2f} us, {what}")
        if not 0.5 - EPS <= t2 - t1 <= 10 + EPS:
            self.fail("R2", demand, f"A low {t2 - t1:.2f} us after {NAME[k]} went low at {t1:.2f} us, {what}")
        t3 = t2 + hold
        demand = "the receiver holds A low until it has seen Dk released (section 2)"
        if hold > 10:
            demand += "; it waits for step 3 for 45 us at least (section 4)"
        if late is not None:
            await self.until(t2 + 0.1)
            self.drive(late, 0)
            what += f", {NAME[late]} low from {t2 + 0.1:.2f} us, after step 2"
            up = await self.level(A, 1, t3 - 0.2)
            self.drive(late, None)
            if up is not None:
                self.fail("R2/R14", demand + "; another D wire going low after the reading is no fault (section 4)",
                          f"A high again {up - t2:.2f} us after step 2 while {NAME[k]} was still low, {what}")
        up = await self.level(A, 1, t3)
        if up is not None:
            self.fail("R2", demand, f"A high again {up - t2:.2f} us after step 2 while {NAME[k]} was still low, {what}")
        self.drive(k, None)
        t3 = now()
        t4 = await self.level(A, 1, t3 + 60)
        demand = "the receiver releases A 0.5 to 10 us after the sender has released Dk (section 2, step 4)"
        if t4 is None:
            self.fail("R2", demand, f"A still low 60 us after {NAME[k]} was released at {t3:.2f} us, {what}")
        if not 0.5 - EPS <= t4 - t3 <= 10 + EPS:
            self.fail("R2", demand, f"A released {t4 - t3:.2f} us after {NAME[k]} was released at {t3:.2f} us, {what}")
        self.a_ok = False
        self.pulses_seen += 1
        return t4

    async def stuck(self, k, more, what):
        """Step 3 does not come: the node gives up and releases A; Dk goes high `more` us after that. Returns t0."""
        self.a_ok = True
        t1 = self.t1 = now()
        self.drive(k, 0)
        t2 = await self.level(A, 0, t1 + 60)
        if t2 is None or not 0.5 - EPS <= t2 - t1 <= 10 + EPS:
            self.fail("R2", "the receiver pulls A low 0.5 to 10 us after the sender has pulled Dk low (section 2, step 2)",
                      f"A {'stayed high for 60' if t2 is None else f'low {t2 - t1:.2f}'} us after {NAME[k]} went low at {t1:.2f} us, {what}")
        up = await self.level(A, 1, t2 + 100)
        if up is None or not 45 - EPS <= up - t2 <= 55 + EPS:
            self.fail("R14", "a receiver that waits for step 3 gives up after 50 us and releases all its wires: not before 45 us, by "
                      "55 us (section 4)", f"A was {'still low 100' if up is None else f'released {up - t2:.2f}'} us after step 2 at "
                      f"{t2:.2f} us while {NAME[k]} stayed low, {what}")
        self.a_ok, self.deaf = False, IGNORE
        await self.until(up + more)
        self.drive(k, None)
        self.t0, self.seen = now(), (t2 + 45, t2 + 55)
        return self.t0

    async def double(self, wires, us, what):
        """Several D wires go low together: the node must not acknowledge. Returns t0, the moment all are high again."""
        self.deaf = ("R14: a receiver that sees two or more D wires low between steps 1 and 2 has a wire fault: it releases all its "
                     "wires and acknowledges nothing until all five have been high for 100 us (sections 4 and 6)")
        t1 = self.t1 = now()
        for w in wires:
            self.drive(w, 0)
        await self.until(t1 + us)
        for w in wires:
            self.drive(w, None)
        self.t0, self.seen = now(), (t1, t1 + 10)
        return self.t0

    async def poke(self, pin, us, why=IGNORE):
        """A wire goes low for a while at a time when the node ignores the wires. Returns the moment it is high again."""
        self.deaf = why
        self.drive(pin, 0)
        await self.sleep(us)
        self.drive(pin, None)
        self.t0 = now()
        return self.t0

    async def hold_a(self, start, end, why):
        """The partner holds A low from start to end, outside of any pulse. why: what is broken if the node sends meanwhile."""
        self.quiet = why
        await self.until(start)
        self.drive(A, 0)
        await self.until(end)
        self.drive(A, None)
        self.t0 = now()
        return self.t0

    async def _race(self, k, t1, what):
        """Until A goes low the node may begin a frame of its own. True: A is low, the node receives."""
        while now() < t1 + 60:                                  # each turn waits for a change or 100 ns
            await First(*[ln.value_change for ln in self.lines], Timer(100, "ns"), self._stop.wait())
            self.check()
            if any(self.b.other(p) == 0 for p in D):
                self.drive(k, None)                             # section 5: the partner releases its wire
                self.a_ok = False
                return False
            if self.b.level(A) == 0:
                self.d_ok = False
                return True
        self.fail("R2", "the receiver pulls A low 0.5 to 10 us after the sender has pulled Dk low (section 2, step 2)",
                  f"A stayed high for 60 us after {NAME[k]} went low at {t1:.2f} us, {what}")

    async def send(self, pulses, gap=0.5, hold=0.5, pause=None, late=None, name="a frame", start=None, race=False, fault=None):
        """A frame, given as a list of pulses (see pulses_of). Returns its t0.
        gap, hold: a number or a function of the pulse number. pause: {pulse number: us of rest before it}. late: {pulse
        number: wire that goes low after step 2}. start: the time of the first step 1 (now, if None).
        race: see pulse(); None comes back if the node was first, which it may be at any time from 150 us after t0 of the last
        frame on, also before start (section 5). fault: (i, "stuck", us): Dk of pulse i stays low until so long
        after the node has given up; (i, wires, us): pulse i pulls these wires low together for so long; the frame ends there."""
        if race:
            await self.until(max(self.t0, self.high_since) + 150 - 0.03)
            self.d_ok = True
            if await self.d_low(start or now()) is not None:
                return None
        if start is not None:
            await self.until(start)
        gap_of = gap if callable(gap) else lambda i: gap
        hold_of = hold if callable(hold) else lambda i: hold
        pause, late, t4 = pause or {}, late or {}, None
        self.first, self.deaf = now(), DEAF
        if now() - self.high_since < 150 - EPS:                 # the partner has to keep section 3 itself
            raise RuntimeError(f"wrong test: {name} begins {now() - self.high_since:.2f} us after the last wire became high")
        for i, k in enumerate(pulses):
            if i:
                await self.until(max(t4 + pause.get(i, gap_of(i)), self.t1 + 2.0))
            what = f"pulse {i % 5 + 1} of byte {i // 5} of {name}" + (f", after a pause of {pause[i]} us" if i in pause else "")
            if fault and fault[0] == i:
                return await (self.stuck(k, fault[2], what) if fault[1] == "stuck" else self.double(fault[1], fault[2], what))
            t4 = await self.pulse(k, hold_of(i), late.get(i), what, race and i == 0)
            if t4 is None:
                return None
        self.t0 = t4
        return t4

    # ---- the partner as the receiver (R3, R4, R6 to R8)
    async def d_low(self, t):
        """Wait until the time t for a D wire going low; returns the moment, or None."""
        while True:
            self.check()
            if any(self.b.level(p) == 0 for p in D):
                return now()
            dt = round((t - now()) * 1000)
            if dt <= 0:
                return None
            await First(*[self.lines[p].value_change for p in D], Timer(dt, "ns"), self._stop.wait())

    async def receive(self, base, lo, hi, expect, stmt="R10", why="the reply begins", pstmt="R8", d2=0.5, d4=0.5, fault=None,
                      bump=None):
        """A frame of the node. It must begin lo to hi us after base and be the bytes of expect. d2, d4: the delay of steps
        2 and 4, a number or a function of the pulse number. fault: ("step2", i): pulse i is not answered at all;
        ("step4", i, us): A stays low so long after step 3 of pulse i. bump: (wire, us): the partner begins a frame together
        with the node: its wire goes low with the first pulse and is released so long after it. Returns t0 of the frame."""
        d2_of = d2 if callable(d2) else lambda i: d2
        d4_of = d4 if callable(d4) else lambda i: d4
        want, got, t4 = pulses_of(expect), [], None
        demand = f"{why} {lo} to {hi} us after {base:.2f} us"
        self.check()
        self.d_ok = True
        t1 = await self.d_low(base + hi + 300)
        if t1 is None:
            self.fail(stmt, demand, f"no D wire went low until {now():.2f} us, {now() - base:.0f} us after it")
        self.start = t1
        if not lo - EPS <= t1 - base <= hi + EPS:
            self.fail(stmt, demand, f"it began at {t1:.2f} us, {t1 - base:.2f} us after it")
        if t1 - self.high_since < 150 - EPS:
            self.fail(stmt + "/section 3", "a side begins a new frame only after all five wires have been high for at least 150 us",
                      f"the node began a frame {t1 - self.high_since:.2f} us after the last wire became high")
        while True:
            i = len(got)
            what = f"pulse {i % 5 + 1} of byte {i // 5} of the reply"
            k = next((p for p in D if self.b.other(p) == 0), None)
            if k is None:                                       # cannot be a loop without time: the partner drives no D wire now
                self.fail("R3", "the sender holds Dk low until it has seen A low (section 2)", f"a D wire went low at {t1:.2f} us and "
                          f"was released at once, {what}")
            if fault and fault[:2] == ("step2", i):
                return await self._no_step2(k, t1, what)
            if bump and not i:
                self.drive(bump[0], 0)
                await self.until(t1 + bump[1])
                self.drive(bump[0], None)
                what += f", with which the partner pulled {NAME[bump[0]]} low for {bump[1]} us (both begin together, section 5)"
            up = await self.level(k, 1, t1 + d2_of(i))
            demand = "the sender holds Dk low until it has seen A low, for 45 us at least (sections 2 and 4)"
            if up is not None:
                self.fail("R3", demand, f"{NAME[k]} released {up - t1:.2f} us after step 1 while A was still high, {what}")
            self.drive(A, 0)
            t2 = now()
            t3 = await self.level(k, 1, t2 + 60)
            demand = "the sender releases Dk 0.5 to 10 us after the receiver has pulled A low (section 2, step 3)"
            if t3 is None:
                self.fail("R3", demand, f"{NAME[k]} still low 60 us after A went low at {t2:.2f} us, {what}")
            if not 0.5 - EPS <= t3 - t2 <= 10 + EPS:
                self.fail("R3", demand, f"{NAME[k]} released {t3 - t2:.2f} us after A went low at {t2:.2f} us, {what}")
            got.append(k)
            stuck = fault and fault[:2] == ("step4", i)
            early = await self.d_low(t3 + (fault[2] if stuck else d4_of(i)))
            if early is not None:
                self.fail("R4", "the next step 1 comes 0.5 to 20 us after step 4, so not before the receiver has released A (section 2)",
                          f"a D wire went low at {early:.2f} us while A was still low since {t2:.2f} us, {what}")
            self.drive(A, None)
            t4 = self.t0 = now()
            if stuck:
                self.d_ok, self.seen = False, (t3 + 45, t3 + 55)
                return t4
            if got == want:
                self.d_ok = False
                self.quiet = ("R16/R7: the reply ends with its check byte, and the node begins no other frame until 2.8 ms after "
                              "t0 of the last frame on the wires (sections 3 and 5)")
                return t4
            nxt = await self.d_low(t4 + 111)
            if nxt is None:
                self.d_ok = False
                self.compare(got, expect, pstmt)
            what = f"pulse {len(got) % 5 + 1} of byte {len(got) // 5} of the reply"
            demand = ("the next step 1 of the same frame comes 0.5 to 20 us after step 4 and at least 2 us after the previous "
                      "step 1 (section 2)")
            if not 0.5 - EPS <= nxt - t4 <= 20 + EPS or nxt - t1 < 2 - EPS:
                self.fail("R4", demand, f"{what} began {nxt - t4:.2f} us after step 4 and {nxt - t1:.2f} us after the previous step 1")
            t1 = nxt

    async def _no_step2(self, k, t1, what):
        up = await self.level(k, 1, t1 + 80)
        demand = "a sender that waits for step 2 gives up after 50 us and releases all its wires: not before 45 us, by 55 us (section 4)"
        if up is None or not 45 - EPS <= up - t1 <= 55 + EPS:
            self.fail("R14/R3", demand, f"{NAME[k]} was " + (f"released {up - t1:.2f} us" if up else "still low 80 us") +
                      f" after step 1 at {t1:.2f} us, {what}, which got no A")
        self.d_ok, self.seen, self.t0 = False, (t1 + 45, t1 + 55), up
        return up

    def compare(self, got, expect, pstmt):
        """The reply has ended and is not the expected one: says which statement that breaks."""
        seen = f"{len(got)} pulses: " + " ".join("".join(str(k) for k in got[i:i + 5]) for i in range(0, len(got), 5))
        want = f"the reply on the wires is {hexs(expect)}"
        if len(got) % 5:
            self.fail("R6", "each byte is five pulses (section 3); " + want, seen + " (wire numbers)")
        rows = [got[i:i + 5] for i in range(0, len(got), 5)]
        data = [r[0] | r[1] << 2 | r[2] << 4 | r[3] << 6 for r in rows]
        seen = f"{hexs(data)} (wire numbers of the pulses: {' '.join(''.join(map(str, r)) for r in rows)})"
        for i, r in enumerate(rows):
            if r[4] != parity(data[i]):
                self.fail("R6", f"the fifth pulse of a byte is its parity, D0 for 0 and D1 for 1 (section 3); {want}",
                          f"byte {i} is {data[i]:02X} with the parity pulse on D{r[4]}; {seen}")
        if data[0] != expect[0]:
            self.fail("R10" if data[0] ^ expect[0] == 1 else "R6/R10", "the header of a reply is 02 or 03 with the s of the request "
                      f"(sections 3 and 5); {want}", seen)
        if len(data) < 2 or data[-1] != xor(data[:-1]):
            self.fail("R7", f"the check byte is the exclusive or of the header and all payload bytes (section 3); {want}", seen)
        if sorted(data) == sorted(expect):
            self.fail("R8", f"the payload goes out in the 4-column order (section 3); {want}", seen)
        self.fail(pstmt, want, seen)


# ---------------------------------------------------------------- the computer behind the node

KIND = {0x81: "R9/R15", 0x82: "R18", 0x83: "R17", 0x84: "R11 to R14", 0x85: "R22"}      # the statement about each report
BAD = {1: ("R11", "a wrong parity bit"), 2: ("R12", "a wrong check byte"), 3: ("R13", "a wrong shape"), 4: ("R14", "a wire fault")}


class Reports:
    """The reports of the node, read in order from pc.got. A report is compared byte by byte, and the time of its last byte
    with the table of section 7; it may be looked at long after it came, so the wires never wait for it."""

    def __init__(self, partner, pc):
        self.p, self.pc, self.i = partner, pc, 0
        self.note = ""                  # more about the situation, for the report of a failure

    async def expect(self, data, lo, hi, stmt, why):
        """The next report is data, handed over from lo to hi. Returns the time at which its last byte came."""
        data, n = list(data), self.i + len(data)
        demand = f"{why}: the report {hexs(data)}, handed over between {lo:.1f} and {hi:.1f} us (and up to 60 us later at the computer){self.note}"
        while len(self.pc.got) < n:
            have = list(self.pc.got[self.i:])
            if have != data[:len(have)]:
                break
            if now() > hi + LINK + 1:
                self.p.fail(stmt, demand, f"{'nothing' if not have else 'only ' + hexs(have)} came")
            await self.p.sleep(5)
        have = list(self.pc.got[self.i:n])
        if have != data:
            before = f" (after {hexs(self.pc.got[max(0, self.i - 12):self.i])})" if self.i else ""
            if have[0] != data[0]:                              # this report is missing, or another one came that nothing caused
                stmt += f" or {KIND.get(have[0], 'section 7')}"
            self.p.fail(stmt, demand, f"{hexs(have)} came{before}, at {self.pc.got.at[self.i]:.1f} us")
        last = self.pc.got.at[n - 1]
        if not lo - EPS <= last <= hi + LINK + EPS:
            self.p.fail(stmt, demand, f"its last byte came at {last:.1f} us")
        self.i = n
        return last

    async def new(self, t0, payload, start=None, stmt="R9", hi=None):
        """81: a new request with this t0. start: the first pulse of the reply, which a report up to 16 bytes comes before."""
        data = [0x81, len(payload)] + list(payload)
        top = hi or t0 + 500 + (8 * len(data) if len(data) > 16 else 0)
        last = await self.expect(data, t0 + 90, top, stmt, f"a new request with t0 = {t0:.1f} us is reported 90 to 500 us after it, "
                                 "the payload in its original order (section 7)")
        if start and len(data) <= 16 and last > start + LINK + EPS:
            self.p.fail(stmt, f"the report {hexs(data)} is handed over before the first pulse of the reply (section 7), which was at "
                        f"{start:.1f} us", f"its last byte came at {last:.1f} us, more than the 60 us of the link later")

    async def over(self, t0, count, stmt="R18", hi=None):
        """82: the exchange is acknowledged by a frame with this t0."""
        await self.expect([0x82, count], t0 + 90, hi or t0 + 500, stmt, f"the acknowledge or new request with t0 = {t0:.1f} us closes the "
                          f"exchange, whose reply was begun {count} times; reported 90 to 500 us after t0 (section 7)")

    async def given_up(self, t0, hi=None):
        await self.expect([0x83], t0 + 2800, hi or t0 + 3800, "R17", "after four sends the node gives up, 2.8 to 3.8 ms after "
                          f"t0 = {t0:.1f} us of the last frame (sections 5 and 7)")

    async def bad(self, t0, code, hi=None, what=""):
        stmt, name = BAD[code]
        await self.expect([0x84, code], t0 + 90, hi or t0 + 500, stmt, f"a frame with {name}{what and ' (' + what + ')'} and "
                          f"t0 = {t0:.1f} us is reported 90 to 500 us after it (sections 6 and 7)")

    async def fault(self, seen, what, hi=None):
        """84 04: a fault that the node has seen between the two times of seen."""
        await self.expect([0x84, 4], seen[0], hi or seen[1] + 500, "R14", f"a wire fault ({what}), seen between {seen[0]:.1f} and "
                          f"{seen[1]:.1f} us, is reported up to 500 us after that (sections 4 and 7)")

    async def command(self, lo, hi, what):
        await self.expect([0x85], lo, hi, "R22", f"a bad command ({what}) is reported up to 500 us after the byte reaches the node "
                          "(section 7)")

    async def none(self, us):
        """For so long no further report comes."""
        for part in [20] * int(us // 20) + [us % 20]:
            await self.p.sleep(max(part, 0))
            if len(self.pc.got) > self.i:
                more = list(self.pc.got[self.i:])
                self.p.fail(KIND.get(more[0], "R9") + "/section 7", "every cause gives one report, and all of them have come: " +
                            (hexs(self.pc.got[:self.i][-12:])), f"{hexs(more)} came too, at {self.pc.got.at[self.i]:.1f} us")


class Talk:
    """The partner, the computer and its reports together: the words in which the tests are written."""

    def __init__(self, bench, pc):
        self.pc, self.p = pc, Partner(bench)
        self.p.got = pc.got
        self.r = Reports(self.p, pc)
        self.t0 = now() - 1000          # t0 of the last frame on the wires
        self.ready = 0                  # 1 ms after the computer's last byte
        self.owed = []                  # reports that must still come, in the order of their causes
        self.starts = {}                # t0 of a request: the first pulse of its first reply

    # ---- reports: a test notes what the node owes and goes on with the wires; the check follows when the bytes are there
    def new(self, t0, payload, stmt="R9", **more):
        self.owed.append((2 + len(payload), lambda: self.r.new(t0, payload, self.starts.get(t0), stmt, **more)))

    def over(self, t0, count, stmt="R18", **more):
        self.owed.append((2, lambda: self.r.over(t0, count, stmt, **more)))

    def given_up(self, t0, **more):
        self.owed.append((1, lambda: self.r.given_up(t0, **more)))

    def bad(self, t0, code, what="", **more):
        self.owed.append((2, lambda: self.r.bad(t0, code, what=what, **more)))

    def fault(self, what, seen=None, **more):
        seen = seen or self.p.seen
        self.owed.append((2, lambda: self.r.fault(seen, what, **more)))

    def command(self, lo, hi, what):
        self.owed.append((1, lambda: self.r.command(lo, hi, what)))

    async def settle(self, wait=True):
        """Check the owed reports; without wait only those whose bytes have come. A report that nothing has caused is wrong."""
        while self.owed and (wait or len(self.pc.got) >= self.r.i + self.owed[0][0]):
            await self.owed.pop(0)[1]()
        if not self.owed:
            await self.r.none(0)

    async def tell(self, data, whole=True):
        """The computer sends bytes; returns when the last one has been sent. whole: a good command ends with them, and the next
        request waits for the 1 ms of section 7."""
        self.pc.out += list(data)
        await self.sent(whole)

    async def sent(self, whole=True, left=0, stmt="R21/section 7"):
        """Wait until the node or the link has all bytes of the computer but the last ones, as many as left."""
        n, t = len(self.pc.out), now()
        while len(self.pc.out) > left:
            if len(self.pc.out) != n:
                n, t = len(self.pc.out), now()
            if now() - t > 4000:
                self.p.fail(stmt, "the node takes commands while no exchange is open and no loaded payload is waiting",
                            f"it took no byte for 4 ms, {n} bytes are left")
            await self.p.sleep(5)
        await self.p.sleep(25)                                  # the last byte is still on the link
        if whole:
            self.ready = now() + 1000

    async def load(self, payload):
        await self.tell([0x01, len(payload)] + list(payload))

    def earliest(self, rest=150.0):
        """The first moment at which the partner may begin a frame (section 3)."""
        return max(self.t0 + rest, self.p.t0 + rest, self.p.high_since + rest, now())

    async def frame(self, data, rest=150.0, name=None, start=None, pulses=None, quiet=None, **style):
        """Any frame of the partner, at the earliest moment or at start. Returns its t0. quiet: the statement that is broken if
        the node sends something now."""
        await self.settle(wait=False)
        self.p.quiet = quiet or self.p.quiet
        name = name or f"the frame {hexs(data[:12])}{' ...' if len(data) > 12 else ''}"
        t0 = await self.p.send(pulses or pulses_of(data), start=max(start or 0, self.earliest(rest)), name=name, **style)
        self.t0 = t0 or self.t0
        return t0

    async def request(self, s, payload=(), start=0, **style):
        """A request; it waits until a payload is loaded for certain, 1 ms after the last byte of the command (section 7)."""
        return await self.frame(request(s, payload), start=max(start, self.ready),
                                **{"name": f"the request {hexs(request(s, payload)[:12])}", **style})

    async def ack(self, s, **style):
        self.p.quiet = "R18: a good acknowledge closes the exchange, no further reply (sections 5 and 9)"
        return await self.frame(acknowledge(s), **{"name": f"the acknowledge {hexs(acknowledge(s))}", **style})

    async def answer(self, s, payload=(), lo=150, hi=600, **more):
        """The reply to the last frame, or its next send; returns its t0."""
        t = self.t0
        more.setdefault("why", "the reply to a good request begins")
        self.t0 = await self.p.receive(t, lo, hi, reply(s, payload), **more)
        self.starts.setdefault(t, self.p.start)
        return self.t0

    async def again(self, s, payload=(), stmt="R16", **more):
        """The next send by the timer, 2.8 to 3.3 ms after t0 of the last frame on the wires."""
        more.setdefault("why", "the unacknowledged reply is sent again")
        return await self.answer(s, payload, 2800, 3300, stmt=stmt, pstmt=more.pop("pstmt", "R16/R15"), **more)

    async def exchange(self, s, payload=(), answer=(), pstmt="R8", ack=None, **style):
        """A clean exchange: request, reply, acknowledge, and the reports 81 and 82 01."""
        t0 = await self.request(s, payload, **style)
        self.new(t0, payload)
        await self.answer(s, answer, pstmt=pstmt)
        self.over(await self.ack(s, **(ack or {})), 1)

    async def end(self, us=570):
        """All owed reports come, and until so long after the last frame nothing more happens, on the wires or at the computer (a
        report is due 500 us after its cause and needs up to 60 us to the computer)."""
        await self.settle()
        await self.r.none(max(self.t0, self.p.t0) + us - now())
        self.p.check()
