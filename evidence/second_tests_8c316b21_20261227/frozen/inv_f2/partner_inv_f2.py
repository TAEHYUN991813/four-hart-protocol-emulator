# Lamplight(inv_f2) 상대 장치 모형: DOWN 으로 묻고, UP 의 답과 컴퓨터로 가는 보고를 글의 R1 ~ R28 로 판정
"""The partner of Lamplight, written from spec.md alone. DOWN is P0, UP is P1 (section 2 names them in this order).

Frame    one thing to send on DOWN: right, wrong, or bits without a start word. Frame.fault is what the text says of it.
Partner  sends frames, watches both wires and their drivers during the whole test, holds the computer's reports against
         the text and collects every breach with its statement (R1 ...), its time, the demand and what was seen."""
import random

import cocotb
from cocotb.triggers import ReadOnly, Timer
from cocotb.utils import get_sim_time

DOWN, UP = 0, 1                              # P0, P1
NS, US = 1000, 1_000_000                     # all times are whole ps
BIT, HALF = 130 * NS, 65 * NS
RUN, START = 0xAA, 0xD8                      # on the wire 0 1 0 1 0 1 0 1 and 0 0 0 1 1 0 1 1
DATA, LIFE, ANSWER, EMPTY = 0x11, 0x22, 0x33, 0x44
KIND = {DATA: "DATA", LIFE: "LIFE", ANSWER: "ANSWER", EMPTY: "EMPTY"}
SETUP, LOAD, GOT, WRONG, LOST = 0xC1, 0xC2, 0xD1, 0xD2, 0xD3
SEEN = 80 * US                               # BENCH.md: up to 60 us from the program to pc.got; 20 us more for safety
FAULT = {1: "length", 2: "header check", 3: "payload check", 4: "kind"}


def now():
    return round(get_sim_time("ps"))


async def until(t):
    if t > now():
        await Timer(t - now(), "ps")


def us(t):
    return f"{t / US:.3f} us"


def hexs(data):
    return " ".join(f"{b:02X}" for b in data)


def named(rep):
    """A report in hexadecimal digits, WRONG with the name of its fault."""
    return hexs(rep) + (f" (WRONG, fault {rep[1]}: {FAULT[rep[1]]})" if rep[0] == WRONG and rep[1:] and rep[1] in FAULT else "")


# ---------------------------------------------------------------- section 4: the checks, section 3: the bits
def header_check(address, kind):
    c = 0x7FF
    for byte in (address, kind):
        for i in range(7, -1, -1):
            x = (byte >> i & 1) ^ (c >> 10)
            c = (c << 1) & 0x7FF
            if x:
                c ^= 0x595
    return c


def payload_check(data):
    return sum(data) % 255


def bits_of(data):
    return [b >> i & 1 for b in data for i in range(8)]


def bytes_of(bits):
    return [sum(b << i for i, b in enumerate(bits[k:k + 8])) for k in range(0, len(bits), 8)]


def frame_bits(address, kind, data, header=None, check=None, start=START):
    """The 96 bits; header (16 bits, low byte first) and check replace the right values."""
    h = header_check(address, kind) if header is None else header
    c = payload_check(data) if check is None else check
    return bits_of([RUN, RUN, start, address, kind, h & 255, h >> 8, *data, c])


def changes(bits, bit=BIT):
    """[(time, level, "m" middle or "b" border)] from the middle of bit 0; the wire rests high before and after."""
    out, level = [], 1
    for k, b in enumerate(bits):
        for half, want in enumerate((1 - b, b)):
            if want != level:
                out.append((round((k - 0.5 + half * 0.5) * bit), want, "b" if half == 0 else "m"))
                level = want
    if not level:
        out.append((round((len(bits) - 0.5) * bit), 1, "b"))
    return out


D8 = bits_of([START])


def start_word_end(bits):
    """Index of the bit at which the last eight bits seen equal 0xD8 for the first time, or None (section 3)."""
    return next((i for i in range(7, len(bits)) if bits[i - 7:i + 1] == D8), None)


# ---------------------------------------------------------------- section 9: what the text says of a wave on DOWN
def level_at(wave, t):
    level = 1
    for at, v in wave:
        if at > t:
            break
        level = v
    return level


def judge(wave):
    """(fault, end, bytes after the start word) of the first frame in a wave [(ps, level)]. The fault is None for bits
    without a start word, 0 for a right frame, else 1 to 4; the end is that of section 7."""
    bits, m, i, start = [wave[0][1]], wave[0][0], 1, None
    while True:
        while i < len(wave) and wave[i][0] - m < 97500:            # a change at the border, 65 ns after the middle
            i += 1
        missing = i == len(wave) or wave[i][0] - m > 165 * NS
        if start is not None and len(bits) == start + 73:          # bit 95 is in: DOWN high from 100 to 1000 ns after it?
            lows = [t for t, v in wave if v == 0 and m + 100 * NS < t <= m + 1000 * NS]
            if level_at(wave, m + 100 * NS) == 0:
                return 1, m + 100 * NS, bytes_of(bits[start + 1:])
            if lows:
                return 1, lows[0], bytes_of(bits[start + 1:])
            got = bytes_of(bits[start + 1:])
            fault = 2 if got[2] | got[3] << 8 != header_check(got[0], got[1]) else 3 if got[8] != payload_check(got[4:8]) \
                else 4 if got[1] not in (DATA, LIFE) else 0
            return fault, m + 65 * NS, got
        if missing:
            return (None if start is None else 1), m + 165 * NS, bytes_of(bits[start + 1:]) if start is not None else []
        m = wave[i][0]
        bits.append(wave[i][1])
        i += 1
        if start is None and bits[-8:] == D8:
            start = len(bits) - 1


class Frame:
    """One thing to send on DOWN. Without further arguments it is right. The arguments after the data break one thing each:
      start, header, check  another start word, header check (16 bits, low byte first) or payload check
      cut                   the last bit that is sent; low: DOWN then stays low for so many ns
      more                  surplus bits after bit 95; lows: [(from, to)] further lows, in ns after the middle of bit 95
      bits                  all bits by hand
      bit, shift            the bit time in ps, and shift(n, "m" or "b") in ps for the n-th change; the first has none
      then                  (ns, Frame) one more frame that starts so long after DOWN went high at the end of this one
    want is the fault that the author of a test expects: None, 0 or 1 to 4. The wave itself is judged by section 9."""

    def __init__(self, address=0, kind=DATA, data=(0, 0, 0, 0), want=0, what="", rule=None, start=START, header=None, check=None,
                 cut=None, low=0, more=(), lows=(), bits=None, bit=BIT, shift=None, then=None):
        self.address, self.kind, self.data, self.rule = address, kind, list(data), rule
        bits = list(bits) if bits is not None else frame_bits(address, kind, data, header, check, start)
        bits = bits[:None if cut is None else cut + 1] + list(more)
        wave = [(t + (shift(n, w) if shift and n else 0), v) for n, (t, v, w) in enumerate(changes(bits, bit))]
        last = max(t for n, (t, v, w) in enumerate(changes(bits, bit)) if w == "m")      # the middle of the last bit
        if low:                                                    # cut in the low half of a bit
            assert level_at(wave, last) == 0, "low needs a last bit 0"
            wave = [x for x in wave if x[0] <= last] + [(last + low * NS, 1)]
        for a, b in lows:
            wave += [(last + a * NS, 0), (last + b * NS, 1)]
        self.wave = sorted(wave)
        self.fault, self.end, self.got = judge(self.wave)
        assert self.fault == want, f"the test is wrong: {what} is judged as fault {self.fault}, not {want}"
        self.over = max(self.end, self.wave[-1][0])                # from here the 400 us to the next frame count
        self.what = f"{KIND.get(kind, f'kind {kind:02X}')} to {address:02X}" + (f" ({what})" if what else "") if self.fault == 0 \
            or not what else what
        if then:
            gap, second = then
            assert self.fault and gap < 2000, "only after a wrong frame, and before DOWN was high for 2 us, is it ignored"
            shift_by = self.wave[-1][0] + gap * NS
            self.wave = self.wave + [(t + shift_by, v) for t, v in second.wave]
            assert judge(self.wave)[:2] == (self.fault, self.end), "the second frame changes the fault of the first"
            self.over = second.over + shift_by


# ---------------------------------------------------------------- the frames of the node on UP
FIELDS = [(0, 16, "run"), (16, 24, "start word"), (24, 32, "address"), (32, 40, "kind"), (40, 56, "header check"), (56, 88, "data"), (88, 96, "payload check")]


def read_up(ch):
    """The bits of a node frame from its changes [(ps, level)]: the levels in the middle of the half bits. Text if it is none."""
    s, bits = ch[0][0], []
    for k in range(96):
        a, b = (level_at(ch, s + round((k + x) * BIT)) for x in (-0.25, 0.25))
        if a == b:
            return f"no Manchester bit {k}: both halves are {'high' if a else 'low'} at {(k * 130)} ns after its first change"
        bits.append(b)
    return bits


def show(ch):
    bits = read_up(ch)
    return bits if isinstance(bits, str) else "the bytes " + hexs(bytes_of(bits))


class Outbox(list):
    """pc.out, and in .times when each byte entered the node's queue: its transfer ends 5 us after the computer takes it out."""

    def __init__(self):
        super().__init__()
        self.times, self.count = [], 0

    def put(self, data):
        self.extend(data)
        self.count += len(data)
        return self.count - 1                                      # the number of the last byte

    def pop(self, i=0):
        self.times.append(now() + 5 * US)
        return super().pop(i)

    def entered(self, n):
        return self.times[n] if n < len(self.times) else None


class Due:
    """A report that the node owes: its bytes, the end of the frame that caused it, the latest time, the statement."""

    def __init__(self, data, end, rule, what):
        self.data, self.end, self.latest, self.rule, self.what, self.short = data, end, end + 320 * US, rule, what, None


class Watch:
    """The node's watch since the end of a right frame or the last byte of SETUP; late is the D of section 10."""

    def __init__(self, since, what, rule):
        self.since, self.what, self.rule, self.seen, self.late, self.missed = since, what, rule, False, 0, False
        self.first, self.wrong, self.short = since + 2400 * US, [], None

    @property
    def last(self):
        return self.since + 2800 * US + self.late


class Load:
    def __init__(self, data, first, last):
        self.data, self.first, self.last, self.used = list(data), first, last, False


# ---------------------------------------------------------------- the partner
class Partner:
    """wake: the driver signals of the node (dut.uio_oe or dut.b_oe): the drivers are looked at whenever one changes, whenever a
    wire changes, and every 2 us. drives_from: from when on the node must drive UP (50 us after its program starts)."""

    def __init__(self, side, pc, wake=(), drives_from=None, seed=1):
        self.side, self.pc, self.breaches, self.told = side, pc, [], set()
        self.rng, self.drives_from = random.Random(seed), now() if drives_from is None else drives_from
        pc.out = self.out = Outbox()
        self.t0 = self.free = self.watch = self.old = self.held = None
        self.own = self.group = self.mask = None
        self.loads, self.due, self.gone, self.parsed, self.last = [], [], [], 0, None
        self.up, self.up_done, self.wire, self.answered, self.went_on, self.alive = [], 0, 1, 0, 0, False
        side.drive(DOWN, 1)
        for job in [self._watch_up(), self._watch_down(), self._poll()] + [self._wake(h) for h in wake]:
            cocotb.start_soon(job)

    # ---- breaches
    def breach(self, rule, t, text, once=None):
        if once in self.told:
            return
        if once:
            self.told.add(once)
        since = f" = {us(t - self.t0)} after SETUP" if self.t0 is not None else ""
        self.breaches.append(f"{rule} broken at {us(t)}{since}: {text}")
        cocotb.log.warning(self.breaches[-1])

    def verdict(self, last=None):
        n = len(self.breaches)
        more = ([f"and {n - 12} more, in the log above"] if n > 12 else []) + ([last] if last else [])
        assert not n, (f"{n} breaches. " if n > 1 else "") + "\n  ".join(self.breaches[:12] + more)

    # ---- section 2: who drives, and R1 on UP
    def drive(self, level):
        self.wire = level
        self.side.drive(DOWN, level)

    def drivers(self):
        if self.side.other(DOWN) is not None:
            self.breach("R1 / section 2", now(), f"the node drives DOWN (P0) {'high' if self.side.other(DOWN) else 'low'}; it never may", "down")
        if self.side.other(UP) is not None:
            self.alive = True
        elif now() >= self.drives_from:
            self.breach("R1 / section 2", now(), "the node does not drive UP (P1); from 50 us after the start of its program on it always must", "up")

    async def _wake(self, handle):
        while True:
            await handle.value_change
            await ReadOnly()
            self.drivers()

    async def _poll(self):
        while True:
            await Timer(2, "us")
            await ReadOnly()
            self.drivers()

    async def _watch_down(self):
        while True:
            await self.side.line(DOWN).value_change
            await ReadOnly()
            self.drivers()
            v = str(self.side.line(DOWN).value)
            if v != str(self.wire):
                self.breach("R1 / section 2", now(), f"DOWN reads {v} while the partner drives {self.wire}: the node drives it too", "down")

    async def _watch_up(self):
        level = 1
        while True:
            await self.side.line(UP).value_change
            await ReadOnly()
            v = str(self.side.line(UP).value)
            if v not in "01":
                self.breach("R1", now(), f"UP reads {v}", "x")
            elif int(v) != level:
                level, self.alive = int(v), True
                self.up.append((now(), level))

    # ---- section 10: the commands of the computer
    async def setup(self, own, group, mask, loads=(), pause=None):
        """Gives SETUP, and the LOADs right behind it, and returns when the last byte of SETUP is in the node's queue: time 0 of the
        text. pause: (n, us): the computer rests so long before the n-th byte of SETUP."""
        self.own, self.group, self.mask = own, group, mask
        data = [SETUP, own, group, mask]
        if pause:
            self.out.put(data[:pause[0]])
            await Timer(pause[1], "us")
            data = data[pause[0]:]
        n = self.out.put(data)
        for x in loads:
            self.load(*x)
        while self.out.entered(n) is None:
            await Timer(1, "us")
        self.t0 = self.out.entered(n)
        await until(self.t0)
        self.free, self.watch = self.t0 + 400 * US, Watch(self.t0, "the last byte of SETUP", "R22")

    def load(self, *data, upto=5):
        """Gives the first bytes of a LOAD, all five without upto; more() gives the rest."""
        first = self.out.count
        self.out.put([LOAD, *data][:upto])
        self.loads.append(Load(data, first, first + 4))
        self.loads[-1].put = now()
        return self.loads[-1]

    def more(self, load, n=5):
        have = self.out.count - load.first
        self.out.put([LOAD, *load.data][have:have + n])
        load.put = now()

    def waits_since(self, load):
        """From when on the node has to take the bytes of a LOAD: the first is in its queue, and it holds no whole LOAD (section 10). Right
        behind SETUP the queue has room for it when the node takes SETUP, at the latest 400 us after the last byte of that."""
        first = self.out.entered(load.first)
        return max(load.put, self.t0 + 460 * US if first is None else first, self.answered, self.went_on)

    async def ready(self, load):
        """Until the last byte of a LOAD is 200 us in the node's queue; a node may leave the first one waiting for 1000 us (section 10)."""
        while self.out.entered(load.last) is None and now() <= self.waits_since(load) + 1121 * US:
            await Timer(1, "us")
        self.settle()
        await until((self.out.entered(load.last) or 0) + 201 * US)

    async def last_byte_at(self, load, t):
        """The last byte of a LOAD enters the node's queue at t: the computer looks at the node just before and sends it then."""
        await until(t - 45 * US)
        async with self.pc.lock:
            room = not self.out and (await self.raw([0x03, 0, 0, 0, 0]))[4] >> 4 < 4
            if room:
                await until(t - 5 * US)
                await self.raw([0x20, load.data[3]])
                self.out.count += 1
                self.out.times.append(now())
        if not room:                                               # a slow node still has bytes waiting: the normal way, later
            self.more(load, 1)

    # ---- one frame and what the node makes of it
    def place(self, address):
        if address == self.own:
            return "own"
        if address == 0xFF:
            return "broadcast"
        return "group" if address & self.mask == self.group & self.mask else "foreign"

    async def send(self, f, at=0):
        """Sends f at the time given, or as early as the text allows, and judges the answer."""
        assert not (self.held and self.due), "the test is wrong: the next frame has to wait for the computer (D)"
        start = max(self.free + 50 * NS, at, now() + 10 * NS) + self.rng.randrange(20 * NS)      # any phase of the chip's clock
        await until(start - 5 * NS)
        self.settle()
        self.quiet_up()
        if not (self.alive or self.pc.got) and len(self.breaches) > 1:
            self.verdict("Up to here the node has neither driven UP nor reported anything, so the test ends.")
        for t, level in f.wave:
            await until(start + t)
            self.drive(level)
        f.t, f.t_end = start, start + f.end
        self.last, self.free = f, start + f.over + 400 * US
        await until(start + f.over)
        await self._judge(f)
        return f

    def _next_load(self, f):
        """The answers that section 10 allows for DATA to the own address: [(kind, data, rule, load)]."""
        load = next((x for x in self.loads if not x.used), None)
        entered = None if load is None else self.out.entered(load.last)
        part = load is not None and self.out.entered(load.first) is not None
        empty = (EMPTY, [0] * 4, "R27" if part else "R7", None)
        if entered is None:
            return [empty]
        answer = (ANSWER, load.data, "R6" if load is self.loads[0] else "R26", load)
        return [answer] if entered <= f.t - 200 * US else [answer, empty]

    async def _judge(self, f):
        place = self.place(f.got[0]) if f.fault == 0 else None
        right, w = f.fault == 0, self.watch
        f.none = "R1 / section 9" if f.fault is None else "R19" if f.fault else {"own": "R8", "foreign": "R13"}.get(place, "R10")
        f.where = f"{f.what}, which ended at {us(f.t_end)}"
        if right and place != "foreign" and f.got[1] == DATA:
            self.due.append(Due([GOT, f.got[0], *f.got[4:8]], f.t_end, "R9", f.where))
        elif f.fault:
            self.due.append(Due([WRONG, f.fault], f.t_end, f.rule or f"R{13 + f.fault}", f.where))
        if right and place != "foreign" and f.got[1] == DATA or f.fault:
            cocotb.start_soon(self._all_out(self.due[-1]))
        if right:
            self.old = (w, f.t_end > w.last) if not w.seen and f.t_end >= w.first else None
            self.watch = Watch(f.t_end, f"the end of {f.what}", "R25" if w.seen else "R21")
        else:
            w.wrong.append(f.what)
        await until(f.t_end + 50 * US + 12430 * NS + US)
        if len(self.up) > self.up_done:                            # a late one: let it end
            await until(self.up[self.up_done][0] + 12430 * NS + US)
        ch, self.up_done = self.up[self.up_done:], len(self.up)
        wanted = []
        if place == "own":
            wanted = [(LIFE, [0] * 4, "R8", None)] if f.got[1] == LIFE else self._next_load(f)
        self._answer(f, ch, wanted)

    def _answer(self, f, ch, wanted):
        """Holds the changes on UP since the last check against the answers that are allowed."""
        if not wanted:
            if ch:
                self.breach(f.none, ch[0][0], f"{f.where}, gets no answer, but UP changes {len(ch)} times: {show(ch)}")
            return
        names = " or ".join(f"{KIND[k]} {hexs(d)}" for k, d, _, _ in wanted)
        if not ch:
            also = "R12, " if self.own & self.mask == self.group & self.mask else ""
            return self.breach(also + wanted[0][2], now(), f"no answer to {f.where}: UP did not change until {us(now() - f.t_end)} after that end; "
                               f"the text demands one {names}, 10 to 50 us after it")
        s, late = ch[0][0], [c for c in ch if c[0] > ch[0][0] + 12430 * NS]
        ch = ch[:len(ch) - len(late)]
        if not 10 * US - 50 * NS <= s - f.t_end <= 50 * US + 50 * NS:
            self.breach("R4", s, f"the answer to {f.where}, starts {us(s - f.t_end)} after that end; the text allows 10 to 50 us")
        if ch[-1][1] == 0 or late:
            t = late[0][0] if late else ch[-1][0]
            self.breach("R3", t, f"UP {'changes' if late else 'is low'} {(t - s) / NS:.0f} ns after the first change of the answer to {f.where}; from 12430 ns on it is high")
        off = max((((t - s + HALF // 2) % HALF - HALF // 2, t) for t, _ in ch), key=lambda x: abs(x[0]))
        if abs(off[0]) > 15 * NS:
            self.breach("R3", off[1], f"in the answer to {f.where}, a change comes {(off[1] - s) / NS:.0f} ns after the first one, {off[0] / NS:+.0f} ns off "
                        "the nearest border or middle of a bit; the text allows 15 ns")
        bits = read_up(ch)
        for kind, data, rule, load in wanted:
            if bits == frame_bits(0, kind, data):
                if load:
                    load.used, self.answered = True, s + 12430 * NS
                return
        if isinstance(bits, str):
            return self.breach("R2, R3", s, f"the answer to {f.where}, is not a frame of section 3: {bits}")
        got = bytes_of(bits)
        load = next((x for x in self.loads if got[4] == ANSWER and got[7:11] == x.data and (not x.used or x is self.loads[-1])), None)
        want = next((w for w in wanted if w[0] == got[4]), wanted[0])
        field = next(n for a, b, n in FIELDS if bits[a:b] != frame_bits(0, want[0], want[1])[a:b])
        rule = "R2" if field not in ("kind", "data") and got[4] == want[0] else want[2]
        if field == "data" and want[0] != ANSWER:
            rule += " / section 5"
        again = "; its data are those of a LOAD that was used before, and each serves once (R26)" if got[4] == ANSWER and got[7:11] != want[1] \
            and any(x.used and x.data == got[7:11] for x in self.loads) else ""
        self.breach(rule, s, f"the answer to {f.where}, has another {field} than the text demands: it is {hexs(got)}, right is {names} = "
                    + hexs(bytes_of(frame_bits(0, want[0], want[1]))) + again)
        if load:                                                   # those before it are lost: named once is enough
            self.answered = s + 12430 * NS
            for x in self.loads[:self.loads.index(load) + 1]:
                x.used = True

    def quiet_up(self):
        """R1: since the last check no frame was due."""
        ch, self.up_done = self.up[self.up_done:], len(self.up)
        if ch:
            after = f", {us(ch[0][0] - self.last.t_end)} after the end of {self.last.what}" if self.last else ""
            self.breach("R1", ch[0][0], f"UP changes {len(ch)} times where no frame of the node is due{after}: {show(ch)}")

    # ---- the reports
    def settle(self, final=False):
        """Takes the reports that came and holds them against those that are due."""
        got, at = self.pc.got, self.pc.got.at
        while self.parsed < len(got):
            p = self.parsed
            size = {GOT: 6, WRONG: 2, LOST: 1}.get(got[p])
            if size is None:
                self.breach("R28 / section 10", round(at[p] * US), f"the byte {got[p]:02X} came where a report has to start with D1, D2 or D3")
                self.parsed += 1
            elif p + size > len(got):
                break
            else:
                self.parsed += size
                self._report(list(got[p:p + size]), round(at[p] * US), round(at[p + size - 1] * US))
        part = f"; only {hexs(got[self.parsed:])} came" if self.parsed < len(got) else ""
        for d in [d for d in self.due if final or now() >= d.latest + SEEN]:
            if not self.held:
                self.due.remove(d)
                self.gone.append(d)
                self.breach(d.rule, now(), f"no report {named(d.data)} for {d.what}{part}; all its bytes are due 0 to 320 us after that end")
        if final and self.parsed < len(got):
            self.breach("R28 / section 10", now(), f"an incomplete report came: {hexs(got[self.parsed:])}")
        if self.old and self.old[1] and now() >= self.old[0].last + SEEN and not self.held:
            self._missing(self.old[0])
            self.old = None
        w = self.watch
        if w and not w.seen and not self.held and now() >= w.last + SEEN:
            self._missing(w)
        self._loads_taken()

    async def _all_out(self, d):
        """R20: 320 us after the end of the frame all bytes of its report have left the node: the computer has them, or the node's queue."""
        await until(d.latest)
        async with self.pc.lock:
            self.settle()
            if d in self.due and now() >= d.latest:                # else the computer stood still, and D counts
                t, n = now(), (await self.raw([0x03, 0, 0, 0, 0]))[4] & 7
                if len(self.pc.got) - self.parsed + n < len(d.data):
                    d.short = t

    def _loads_taken(self):
        """Section 10: without a whole LOAD the node takes a waiting LOAD byte within 1000 us. Its queue holds four, a LOAD has five."""
        load = next((x for x in self.loads if not x.used), None)
        if load is None or self.held or self.out.count <= load.last or self.out.entered(load.last) is not None:
            return
        base = self.waits_since(load)
        if now() > base + 1120 * US:                               # 1000 us, and what the computer needs for five bytes
            why = f"its first byte has waited there for {us(now() - base)} while the node held no whole LOAD" if self.out.entered(load.first) is not None \
                else f"the node has not even taken SETUP, {us(now() - self.t0)} after the last byte of that"
            self.breach("R26 / section 10", now(), f"the last byte of LOAD {hexs(load.data)} still has no room in the node's queue: {why}; the node takes a "
                        "waiting LOAD byte within 1000 us", ("taken", load.first))

    def _missing(self, w):
        w.seen = w.missed = True
        self.breach(w.rule, now(), f"no LOST (D3) came; {w.what} was at {us(w.since)}, and LOST is due 2400 to 2800 us after it" + self._wrong(w))

    @staticmethod
    def _wrong(w):
        return f"; wrong frames do not put it off (R24), and there were: {', '.join(w.wrong)}" if w.wrong else ""

    def _report(self, rep, first, last):
        if rep == [LOST]:
            return self._lost(first)
        if not self.due:
            f = self.last
            if f is None:
                return self.breach("R28 / section 10", first, f"the report {hexs(rep)} came before the partner sent anything")
            late = next((d for d in self.gone if d.data == rep), None)
            if late:
                self.gone.remove(late)
                return self.breach("R20", last, f"the last byte of the report {hexs(rep)} came only {us(last - late.end)} after the end of {late.what}; due are 0 to 320 us")
            if f.fault != 0:
                rule, gives = "R28 / section 9", "gives one WRONG and nothing else" if f.fault else "gives no report"
            elif f.got[1] == DATA and f.none != "R13":
                rule, gives = "R9", "gives one GOT and nothing else"
            else:
                rule, gives = {"R10": "R28 / section 6"}.get(f.none, f.none), "gives no report"
            return self.breach(rule, first, f"the report {named(rep)} came, but {f.where}, {gives}")
        d = self.due.pop(0)
        if self.old and self.old[1]:
            self.breach("R28 / section 10", first, f"the report {hexs(rep)} came before LOST, which was caused earlier; reports come in the order of their causes")
        if rep != d.data:
            self.breach(d.rule, first, f"the report {named(rep)} came for {d.what}; the text demands {named(d.data)}")
        elif first < d.end:
            self.breach("R20", first, f"the report {hexs(rep)} came {us(d.end - first)} before the end of {d.what}")
        elif d.short:
            self.breach("R20", last, f"the report {hexs(rep)} for {d.what}, was still incomplete {us(d.short - d.end)} after that end, with the bytes in the node's "
                        "queue counted; all its bytes are due 0 to 320 us after it")
        elif last > d.latest + SEEN:
            self.breach("R20", last, f"the last byte of the report {hexs(rep)} came {us(last - d.end)} after the end of {d.what}; due are 0 to 320 us, and "
                        "the computer needs up to 60 us more")

    def _lost(self, t):
        w = self.watch
        if self.old:
            w, self.old = self.old[0], None
        if w.missed:
            w.missed = False
            return self.breach(w.rule, t, f"LOST (D3) came only {us(t - w.since)} after {w.what}; the text allows it 2400 to 2800 us after it")
        if w.seen:
            return self.breach("R21", t, f"LOST (D3) came again {us(t - w.since)} after {w.what}, without a right frame since the LOST before" + self._wrong(w))
        w.seen = True
        if t < w.first:
            self.breach("R22" if w.rule == "R22" else "R21, R23", t, f"LOST (D3) came {us(t - w.since)} after {w.what}; the text allows it 2400 to 2800 us after it"
                        + ("" if w.rule == "R22" else ", and every right frame starts the watch again, whatever its address and kind"))
        elif w.short or t > w.last + SEEN:
            seen = f", and {us(w.short - w.since)} after it, it was not even in the node's queue" if w.short else ""
            self.breach(w.rule, t, f"LOST (D3) came {us(t - w.since)} after {w.what}{seen}; the text allows it {us(2400 * US)} to {us(w.last - w.since)} after it"
                        + self._wrong(w))

    # ---- waiting
    def now_us(self, x):
        """The time x us after the last byte of SETUP."""
        return self.t0 + round(x * US)

    async def raw(self, data):
        """One transfer on the link of the computer while this side holds pc.lock."""
        return await (self.pc.raw(data) if hasattr(self.pc, "raw") else self.pc.b.xfer(data))

    async def look_before(self, t, what):
        """R20: nothing is handed over before the end of a frame. The node's queue is read so that the transfer ends right before t."""
        await until(t - 50 * US)
        async with self.pc.lock:
            await until(t - 12300 * NS)
            n = (await self.raw([0x03, 0, 0, 0, 0]))[4] & 7
            if n and now() <= t:
                self.breach("R20", now(), f"{n} bytes of a report are in the node's queue {us(t - now())} before the end of {what}; they are due 0 to 320 us after it")

    async def quiet(self, t):
        """Until t; the reports that came are judged."""
        await until(t)
        self.settle()
        self.quiet_up()

    async def not_lost_yet(self):
        """Until the earliest time of LOST. A report reaches the computer late, so the node's queue is read until right before that time."""
        w = self.watch
        await until(w.first - 60 * US)
        async with self.pc.lock:                                   # the computer only looks more often here
            while now() <= w.first - 12300 * NS:                   # one look takes 12.2 us
                if now() > w.first - 25 * US:                      # the last one ends right before that time
                    await until(w.first - 12300 * NS)
                n = (await self.raw([0x03, 0, 0, 0, 0]))[4] & 7
                t = now()
                if n:
                    self.pc.got.extend((await self.raw([0x21] + [0] * n))[1:])
                    self.pc.got.at += [t / US] * n
        self.settle()

    async def lost(self):
        """Waits for LOST, and looks that it comes neither too early nor too late: at the latest time it is with the computer or in the queue."""
        w, looked = self.watch, False
        await self.not_lost_yet()
        while not w.seen:
            await Timer(5, "us")
            self.settle()
            if not w.seen and not looked and now() >= w.last - 40 * US:
                looked = True
                async with self.pc.lock:                           # early, so that the queue is read right at the latest time
                    await until(w.last)
                    t, n = now(), (await self.raw([0x03, 0, 0, 0, 0]))[4] & 7
                    if len(self.pc.got) == self.parsed and not n:
                        w.short = t
        self.quiet_up()

    async def hold(self):
        """The computer stands still from here on, in both directions, until go_on()."""
        await self.pc.lock.acquire()
        self.settle()
        self.held = now()

    def go_on(self):
        """The computer goes on: what waited, and the next frame, come D later (section 10)."""
        t, w = now(), self.watch
        if self.due:
            late = t - self.due[0].end
        else:
            late = t - w.first if w and not w.seen and t > w.first else 0
        for d in self.due:
            d.latest = d.end + 320 * US + late
        if w and late:
            w.late, self.free = late, max(self.free, self.last.t_end + 400 * US + late if self.last else 0)
        self.held, self.went_on = None, t
        self.pc.lock.release()

    async def finish(self):
        """The end of a test: everything due has come, nothing else, and UP rests."""
        await until(max(self.free, now()))
        self.settle(final=True)
        self.quiet_up()
        self.verdict()
