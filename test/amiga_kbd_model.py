# Amiga 키보드 링크(KCLK, KDAT)의 키보드 모형과 컴퓨터 모형, 선 기록을 원문의 시간 값과 대조하는 판정 함수
# SPDX-License-Identifier: Apache-2.0
"""The two sides of the Amiga keyboard link and the checks of what each side puts on the
wires, written from the source only (no firmware existed when this was written).

Source: Commodore-Amiga, "Amiga Hardware Reference Manual", Third Edition, August 1991
(ISBN 0-201-56776-8), Appendix G "Keyboard Interface", pp. 357 to 364, and "The Keyboard",
p. 251. Page numbers below are the printed ones. docs/sources.tsv has the copy that was read.

What the source says, and where:
- p. 357: KCLK is always driven by the keyboard; KDAT by the keyboard and the computer; both
  are open-collector with pull-ups. Before a transmission both lines are high.
- p. 357: 8 bits per code; a data bit on KDAT, then a pulse on KCLK (low then high). After the
  end of the last KCLK pulse the keyboard pulls KDAT high again.
- p. 357: transmitted order 6-5-4-3-2-1-0-7 (the up/down flag last).
- p. 358: KDAT is active low: high is 0, low is 1.
- p. 358: KDAT is set about 20 us before KCLK goes low; KCLK is low for about 20 us; about
  another 20 us before KDAT changes; about 60 us per bit.
- p. 357: when the computer has received the eighth bit it must pulse KDAT low for at least
  1 us; the keyboard must be able to detect pulses of 1 us or more; software must pulse the
  line for 85 us. p. 251: the pulse must be at least 85 us for all keyboards.
- p. 251: the rising edge of the KCLK pulse clocks in the data.
- p. 359: no handshake within 143 ms of the last clock: the keyboard clocks out a 1 and waits
  for a handshake; if none arrives within 143 ms, another 1, and so on until one arrives. Then
  the "lost sync" code $F9 and the code that was garbled, again.
- p. 360: after power-up nothing is transmitted before sync, which is reached by clocking out
  1 bits "as described above"; no $F9 after this sync. Then $FD, the codes of the keys that
  are down (flag "down"), $FE.

Values the source does not give, chosen here (each is used where it is named):
- TOL: the source says "about" 20 us; a keyboard may be 2 us (10 %) off.
- time_limit(): the source gives no upper bound for the start of a resync clock after the
  143 ms; 5 %, but at least 1 ms, is allowed.
"""
import cocotb
from cocotb.queue import Queue
from cocotb.triggers import First, FallingEdge, RisingEdge, Timer
from cocotb.utils import get_sim_time

ORDER = (6, 5, 4, 3, 2, 1, 0, 7)  # p. 357: "The transmitted order is therefore 6-5-4-3-2-1-0-7"
T_SETUP = 20.0       # us, p. 358: KDAT set about 20 us before KCLK is pulled low
T_LOW = 20.0         # us, p. 358: KCLK stays low for about 20 us
T_HOLD = 20.0        # us, p. 358: another 20 us before KDAT is changed
TOL = 2.0            # us, chosen here: "about"
HS_DETECT = 1.0      # us, p. 357: the keyboard must detect pulses of 1 us or more
HS_SOFTWARE = 85.0   # us, p. 357 and p. 251: the pulse the computer's software must give
TIMEOUT_MS = 143     # ms, p. 359: handshake time-out from the last clock
LOST_SYNC = 0xF9     # p. 359, p. 364
INIT_STREAM = 0xFD   # p. 360, p. 364
TERM_STREAM = 0xFE   # p. 360, p. 364
ROUND = 1000         # ps, allowance for the rounding of the simulation in the two lower limits
ONE = "1"            # a single 1 bit clocked out to restore sync (p. 359), in a list of codes


def ps(us):
    return round(us * 1_000_000)


def now():
    return int(round(get_sim_time("ps")))


def us_of(t):
    return t / 1e6


def wait_us(us):
    return Timer(max(1, ps(us)), unit="ps")


def wire_bits(code):
    """The bits of an 8-bit code in the order they are sent (1 = KDAT low)."""
    return [1] if code == ONE else [(code >> i) & 1 for i in ORDER]


def code_of(bits):
    """The code whose bits arrived in this order."""
    assert len(bits) == 8
    return sum(b << i for b, i in zip(bits, ORDER))


def time_limit(timeout_ms):
    """Latest start (ms after the last clock) of a resync clock; chosen here, see above."""
    return timeout_ms + max(1.0, 0.05 * timeout_ms)


class Link:
    """KCLK and KDAT with their pull-ups. A model pulls a line low or releases it; nothing
    ever drives a line high. log[(party, line)] holds the intervals in which a party pulled
    the line low; the chip's own pulls come from its pin drivers (class ChipPins)."""

    def __init__(self, b, kclk, kdat):
        self.b = b
        self.pin = {"KCLK": kclk, "KDAT": kdat}
        self.pullers = {"KCLK": set(), "KDAT": set()}
        self.log = {}
        self.errors = []
        self.tasks = []

    def wire(self, line):
        return self.b.line(self.pin[line])

    def level(self, line):
        return self.b.level(self.pin[line])

    def note(self, party, line, low, t=None):
        t = now() if t is None else t
        iv = self.log.setdefault((party, line), [])
        is_open = bool(iv) and iv[-1][1] is None
        if low and not is_open:
            if iv and iv[-1][1] == t:
                iv[-1][1] = None  # released and pulled again in the same instant
            else:
                iv.append([t, None])
        elif not low and is_open:
            iv[-1][1] = t

    def pull(self, party, line, low):
        s = self.pullers[line]
        (s.add if low else s.discard)(party)
        self.b.drive(self.pin[line], 0 if s else None)
        self.note(party, line, low)

    def pulses(self, party, line):
        """[(start, end)] in ps; end is None while the line is still pulled."""
        return [(s, e) for s, e in self.log.get((party, line), []) if s != e]

    async def both_high(self):
        """p. 357: "Before the transmission starts, both KCLK and KDAT are high." """
        while True:
            await Timer(1, unit="ns")
            if not self.level("KCLK"):
                await RisingEdge(self.wire("KCLK"))
            elif not self.level("KDAT"):
                await RisingEdge(self.wire("KDAT"))
            else:
                return

    def start(self, coro):
        self.tasks.append(cocotb.start_soon(coro))
        return self.tasks[-1]

    def stop(self):
        for t in self.tasks:
            t.cancel()
        for line in ("KCLK", "KDAT"):
            for p in list(self.pullers[line]):
                self.pull(p, line, False)


class ChipPins:
    """Logs what the chip itself drives on the two pins: party "chip" while it holds a line
    low, party "chip high" while it drives a line high (never allowed, p. 357)."""

    def __init__(self, link):
        self.link = link
        link.start(self._run())

    async def _run(self):
        link, dut = self.link, self.link.b.dut
        while True:
            oe, out = int(dut.uio_oe.value), int(dut.uio_out.value)
            for line, p in link.pin.items():
                en, hi = (oe >> p) & 1, (out >> p) & 1
                link.note("chip", line, bool(en and not hi))
                link.note("chip high", line, bool(en and hi))
            await First(dut.uio_oe.value_change, dut.uio_out.value_change)


# ------------------------------------------------------------------ keyboard side

class Keyboard:
    """The keyboard: sends codes, waits for the handshake, restores sync.

    noise: numbers of KCLK pulses (counted from 0 over the life of the object) that never
    reach the line, as a glitch would lose them: p. 359 "Noise or other glitches may cause the
    keyboard to get out of sync with the computer". sent: what went out, codes and ONE."""

    def __init__(self, link, timeout_ms=TIMEOUT_MS, noise=(), gap_us=50.0,
                 setup=T_SETUP, low=T_LOW, hold=T_HOLD, party="kbd"):
        self.link, self.party = link, party
        self.timeout_ms, self.noise, self.gap_us = timeout_ms, set(noise), gap_us
        self.setup, self.low, self.hold = setup, low, hold
        self.order = ORDER
        self.nclk = 0
        self.last_clock = None
        self.sent = []

    async def clock_bit(self, bit):
        """One bit cell, p. 358: KDAT, 20 us, KCLK low 20 us, KCLK high, 20 us."""
        self.link.pull(self.party, "KDAT", bool(bit))
        await wait_us(self.setup)
        lost = self.nclk in self.noise
        self.nclk += 1
        if not lost:
            self.link.pull(self.party, "KCLK", True)
        await wait_us(self.low)
        self.link.pull(self.party, "KCLK", False)
        self.last_clock = now()
        await wait_us(self.hold)

    async def send_bits(self, bits):
        await self.link.both_high()
        await wait_us(self.gap_us)
        for b in bits:
            await self.clock_bit(b)
        self.link.pull(self.party, "KDAT", False)  # p. 357: KDAT high after the last pulse

    async def handshake(self):
        """True if the computer pulls KDAT low within the time-out of the last clock. The
        level is taken from the moment the keyboard has released KDAT, so a pulse that began
        while the last bit was still on the line counts by what is left of it."""
        await Timer(1, unit="ns")
        if self.link.level("KDAT"):
            left = self.last_clock + ps(self.timeout_ms * 1000) - now()
            timer = Timer(max(1, left), unit="ps")
            if await First(FallingEdge(self.link.wire("KDAT")), timer) is timer:
                return False
        t0 = now()
        await self.link.both_high()
        if now() - t0 < ps(HS_DETECT) - ROUND:
            self.link.errors.append(f"handshake pulse of {us_of(now() - t0):.3f} us, under 1 us (p. 357)")
        return True

    async def send_code(self, code):
        self.sent.append(code)
        await self.send_bits([(code >> i) & 1 for i in self.order])

    async def resync(self):
        """p. 359: a 1, wait for a handshake, another 1, ... until one arrives."""
        while True:
            self.sent.append(ONE)
            await self.send_bits([1])
            if await self.handshake():
                return

    async def transmit(self, code):
        """One code with its handshake; on a time-out resync, $F9, the code again (p. 359)."""
        await self.send_code(code)
        while not await self.handshake():
            await self.resync()
            await self.transmit(LOST_SYNC)
            await self.send_code(code)

    async def power_up(self, held=()):
        """p. 360: sync without $F9, then $FD, the keys that are down, $FE."""
        await self.resync()
        for code in (INIT_STREAM, *held, TERM_STREAM):
            await self.transmit(code)


class KeyboardUnit(Keyboard):
    """A keyboard fed like the chip in the keyboard role: the first byte is the number n of
    keys held at power-up, then their n codes, then the codes to send."""

    def __init__(self, link, **kw):
        super().__init__(link, **kw)
        self.host = Queue()

    async def run(self):
        await self.resync()
        await self.transmit(INIT_STREAM)
        for _ in range(await self.host.get()):
            await self.transmit(await self.host.get())
        await self.transmit(TERM_STREAM)
        while True:
            await self.transmit(await self.host.get())


# ------------------------------------------------------------------ computer side

class Hs:
    """When the computer pulses KDAT, and for how long. after="release": delay_us after the
    computer sees KDAT high again behind the last bit (looked at from T_HOLD + TOL after the
    last rising edge of KCLK on). after="clock": delay_us after that rising edge."""

    def __init__(self, delay_us=30.0, width_us=HS_SOFTWARE, after="release"):
        self.delay_us, self.width_us, self.after = delay_us, width_us, after


class Computer:
    """The computer: shifts KDAT in on the rising edge of KCLK (p. 251), low = 1 (p. 358),
    puts the bits back in place (p. 357) and pulses KDAT after the eighth bit (p. 357).

    have: bits already in the shift register, when it is in the middle of a character (p. 359,
    p. 360). noise: numbers of the KCLK pulses it misses. answer(i): the Hs of character i."""

    def __init__(self, link, have=(), noise=(), answer=None, party="cpu"):
        self.link, self.party = link, party
        self.bits, self.noise = list(have), set(noise)
        self.answer = answer or (lambda i: Hs())
        self.nclk = 0
        self.codes = []

    async def run(self):
        while True:
            await RisingEdge(self.link.wire("KCLK"))
            bit = 0 if self.link.level("KDAT") else 1
            n, self.nclk = self.nclk, self.nclk + 1
            if n in self.noise:
                continue
            self.bits.append(bit)
            if len(self.bits) == 8:
                self.codes.append(code_of(self.bits))
                self.bits = []
                self.link.start(self.pulse(now(), self.answer(len(self.codes) - 1)))

    async def pulse(self, rise, hs):
        if hs.after == "clock":
            await wait_us(hs.delay_us)
        else:
            await wait_us(T_HOLD + TOL)
            await Timer(1, unit="ns")
            if not self.link.level("KDAT"):
                await RisingEdge(self.link.wire("KDAT"))
            await wait_us(hs.delay_us)
        self.link.pull(self.party, "KDAT", True)
        await wait_us(hs.width_us)
        self.link.pull(self.party, "KDAT", False)


# ------------------------------------------------------------------ checks of the wires

def _about(t0, t1, nominal, tol, what):
    d = us_of(t1 - t0)
    assert nominal - tol - 1e-6 <= d <= nominal + tol + 1e-6, f"{what}: {d:.2f} us, not about {nominal:.0f} us"


def check_keyboard(link, who, expect, timeout_ms, cpu="cpu"):
    """Everything `who` put on the wires is `expect` (codes and ONE, in this order), with the
    timing of p. 358; no transmission starts before the handshake of the one before it has
    come and KDAT is high again (p. 357); without a handshake the next clock comes only after
    the time-out (p. 359)."""
    clk, dat = link.pulses(who, "KCLK"), link.pulses(who, "KDAT")
    hs = link.pulses(cpu, "KDAT")
    name = [t if t == ONE else f"{t:02X}" for t in expect]
    need = sum(len(wire_bits(t)) for t in expect)
    assert len(clk) == need, f"{len(clk)} KCLK pulses, {need} expected for {name}"
    assert all(e is not None for _, e in clk + dat), "a line is still pulled low at the end"
    pos = npull = 0
    last = None  # (fall, rise) of the last clock of the transmission before
    for k, tok in enumerate(expect):
        bits = wire_bits(tok)
        c = clk[pos:pos + len(bits)]
        pos += len(bits)
        what = f"transmission {k} ({name[k]})"
        for i, (fall, rise) in enumerate(c):
            _about(fall, rise, T_LOW, TOL, f"{what} bit {i}: KCLK low")
            if i:
                _about(c[i - 1][1], fall, T_HOLD + T_SETUP, 2 * TOL, f"{what} bit {i}: KCLK high before it")
        # KDAT: one pull for each run of 1 bits, from the setup of its first to the hold of its last
        begin, i = c[0][0] - ps(T_SETUP - TOL), 0
        while i < len(bits):
            if not bits[i]:
                i += 1
                continue
            j = i
            while j + 1 < len(bits) and bits[j + 1]:
                j += 1
            assert npull < len(dat), f"{what}: KDAT is not pulled low for bit {i}"
            s, e = dat[npull]
            npull += 1
            _about(s, c[i][0], T_SETUP, TOL, f"{what} bit {i}: KDAT low before KCLK low")
            _about(c[j][1], e, T_HOLD, TOL, f"{what} bit {j}: KDAT kept after KCLK high")
            if i == 0:
                begin = s
            i = j + 1
        if last is not None:
            got = [h for h in hs if last[1] <= h[0] < begin]
            if got:
                assert tok != ONE, f"{what}: a resync clock although the handshake came"
                assert got[-1][1] is not None and got[-1][1] <= begin, \
                    f"{what}: starts before KDAT is high again after the handshake (p. 357)"
            else:
                assert tok == ONE, f"{what}: sent without a handshake for the one before it"
                w = us_of(begin - last[0]) / 1000
                assert begin - last[0] >= ps(timeout_ms * 1000) - ROUND, \
                    f"{what}: resync clock {w:.3f} ms after the last clock, before {timeout_ms} ms (p. 359)"
                w = us_of(begin - last[1]) / 1000
                assert w <= time_limit(timeout_ms), \
                    f"{what}: resync clock only {w:.3f} ms after the last clock ({timeout_ms} ms, p. 359)"
        last = c[-1]
    assert npull == len(dat), f"KDAT pulled low {len(dat)} times, {npull} expected"


def check_computer(link, who, kbd="kbd"):
    """`who` never pulls KCLK (p. 357: always driven by the keyboard), and pulls KDAT once
    after every eighth KCLK pulse on the line, not before its rising edge (p. 251), for at
    least 85 us (p. 357), and at no other time."""
    clk, hs = link.pulses(kbd, "KCLK"), link.pulses(who, "KDAT")
    assert not link.pulses(who, "KCLK"), "the computer pulls KCLK low (p. 357)"
    assert len(hs) == len(clk) // 8, f"{len(hs)} handshake pulses for {len(clk)} clocks"
    for k, (s, e) in enumerate(hs):
        rise = clk[8 * k + 7][1]
        nxt = clk[8 * k + 8][0] if 8 * k + 8 < len(clk) else None
        assert s >= rise, f"character {k}: handshake before the eighth bit is in"
        assert nxt is None or s < nxt, f"character {k}: handshake only after the next clock"
        assert e is not None, f"character {k}: KDAT is still pulled low at the end"
        assert e - s >= ps(HS_SOFTWARE) - ROUND, f"character {k}: handshake of {us_of(e - s):.2f} us, under 85 us (p. 357)"


def check_open_collector(link):
    """p. 357: both signals are open-collector: the chip never drives one high."""
    for line in ("KCLK", "KDAT"):
        assert not link.pulses("chip high", line), f"the chip drives {line} high (p. 357: open-collector)"
