# X-10 기술 문서로 쓴 TW523 인터페이스 모형(제로 크로싱, 송신 포락선 검사, 수신 포락선)과 시험을 시험하는 O.E.M. 제품 모형
# SPDX-License-Identifier: Apache-2.0
"""Both sides of the four-wire connection between a TW523 and an O.E.M. product.

Source, cited below as [TN p.N] with the page number printed on the page:
  X-10 POWERHOUSE, "TECHNICAL NOTE: The X-10 POWERHOUSE Power Line Interface Model #
  PL513 / PSC04 and Two-Way Power Line Interface Model # TW523 / PSC05", 12 pages, no
  revision printed (docs/sources.tsv, pick x10_tw523).
Everything here is written from it and from nothing else. Where it leaves a point open,
the reading taken is marked "READING".

Tw523      the interface: drives the zero crossing detect output (terminal 1) and the "X-10
           received" output (terminal 3), reads the transmit input (terminal 4), judges
           every envelope on it, and receives what is transmitted, its own product's codes
           included [TN p.3].
OemModel   a product that follows the source, with switches that plant one fault each. It
           stands in for the chip to test the tests: see test_x10_model_* in
           test_x10_tw523.py.

Time: the model counts half cycles of the mains ("hc"); half cycle k starts at the zero
crossing k of the AC line. All times of the source are in microseconds here and go through
Scale, which shrinks every one of them by the same factor in the scaled tests.
"""
import cocotb
from cocotb.triggers import RisingEdge, Timer
from cocotb.utils import get_sim_time

# ------------------------------------------------------------------ numbers of the source
HALF_US = 1e6 / 120             # half a cycle of 60 Hz [TN p.4 Figures 1 and 2: 8.333 ms]
BURST_US = (0, 2778, 5556)      # the three bursts of a binary 1 [TN p.4 Figure 1: 2.778 ms, 5.556 ms]
ENV_MIN_US = 1000 - 50          # envelope 1 ms -50 us +100 us [TN p.5 Transmission Timing
ENV_MAX_US = 1000 + 100         #   Diagrams; p.6 Figure 6; p.9 "Width of X-10 envelope"]
ENV_NEAR_US = 50                # envelope "within 50 us of this zero crossing detect" [TN p.5; p.4
#                                 Transmission Theory], a delay: "Max. allowable delay from zero xing
#                                 detect = 50 us" [TN p.6 Figure 6; p.9 AC characteristics]
ZC_DELAY_MAX_US = 100           # zero crossing detect after the zero crossing of the line,
#                                 "either transition" [TN p.4; p.5; p.6 Figure 6; p.9]
RX_FALL_US = 100                # a received "1": low from about 100 us after zero crossing,
RX_WIDTH_US = 1100              #   1.1 ms long [TN p.3 X-10 Code Reception]
RX_FALL_MAX_US = 200            # its limits: low no later than 200 us after the zero crossing
RX_RISE_MIN_US = 1000           #   point, high again no earlier than 1 ms after it [TN p.7 Figure 9]
BLOCK_HC = 2 * 11               # a complete code: eleven cycles [TN p.4]: start 2, house 4, key 5
GAP_HC = 2 * 3                  # silence between pairs: at least 3 cycles [TN p.4; p.5 NOTE 1]

START = (1, 1, 1, 0)            # start code, one bit per half cycle [TN p.4 Figure 4; p.5]

# [TN p.5 Figure 5], as printed: H1 H2 H4 H8
HOUSE = {"A": "0110", "B": "1110", "C": "0010", "D": "1010", "E": "0001", "F": "1001",
         "G": "0101", "H": "1101", "I": "0111", "J": "1111", "K": "0011", "L": "1011",
         "M": "0000", "N": "1000", "O": "0100", "P": "1100"}
# [TN p.5 Figure 5], as printed: D1 D2 D4 D8 D16
KEY = {"1": "01100", "2": "11100", "3": "00100", "4": "10100", "5": "00010", "6": "10010",
       "7": "01010", "8": "11010", "9": "01110", "10": "11110", "11": "00110", "12": "10110",
       "13": "00000", "14": "10000", "15": "01000", "16": "11000",
       "All Units Off": "00001", "All Lights On": "00011", "On": "00101", "Off": "00111",
       "Dim": "01001", "Bright": "01011", "All Lights Off": "01101", "Extended Code": "01111",
       "Hail Request": "10001", "Hail Acknowledge": "10011", "Pre-Set Dim (D8=0)": "10101",
       "Pre-Set Dim (D8=1)": "10111", "Extended Data": "11001", "Status = on": "11011",
       "Status = off": "11101", "Status Request": "11111"}


def number(printed):
    """A code of Figure 5 as the number its column names give: H1 H2 H4 H8 and D1 D2 D4 D8
    D16 weigh 1, 2, 4, 8, 16. House A (0110) is 6, key 2 (11100) is 7."""
    return sum(1 << i for i, c in enumerate(printed) if c == "1")


def code(house, key):
    """(house number, key number) of a house letter and a key name of Figure 5."""
    return number(HOUSE[house]), number(KEY[key])


def name(c):
    h = [n for n, p in HOUSE.items() if number(p) == c[0]]
    k = [n for n, p in KEY.items() if number(p) == c[1]]
    return f"{h[0] if h else c[0]}/{k[0] if k else c[1]}"


def block_bits(c):
    """The 22 half cycles of one block: start code, then H1 H2 H4 H8 D1 D2 D4 D8 D16, each as
    the bit and its complement on the next half cycle [TN p.4 Figure 4]."""
    out = list(START)
    for v, n in ((c[0], 4), (c[1], 5)):
        for i in range(n):
            bit = (v >> i) & 1
            out += [bit, 1 - bit]
    return out


def read_block(bits):
    """The code of 22 half cycles, or None if they are no block (start code or a complement
    wrong)."""
    if len(bits) != BLOCK_HC or tuple(bits[:4]) != START:
        return None
    vals = []
    for i in range(4, BLOCK_HC, 2):
        if bits[i] == bits[i + 1]:
            return None
        vals.append(bits[i])
    return sum(b << i for i, b in enumerate(vals[:4])), sum(b << i for i, b in enumerate(vals[4:]))


def follow(bits, want):
    """Compare what was transmitted, one value per half cycle, with want = [(code, blocks), ...]:
    the blocks of one entry follow each other without a gap, and between two entries the line is
    silent for at least 3 cycles [TN p.4; p.5 NOTE 1]. An error is raised at the first half cycle
    that differs. Returns (first half cycle of each entry, number of entries that are complete,
    silent half cycles at the end)."""
    k, starts = 0, []
    for g, (c, n) in enumerate(want):
        quiet = 0
        while k < len(bits) and not bits[k]:
            k, quiet = k + 1, quiet + 1
        if k == len(bits):
            return starts, g, quiet
        assert not g or quiet >= GAP_HC, (f"{name(c)} starts at half cycle {k}, {quiet} half cycles after "
                                          f"{name(want[g - 1][0])}; at least {GAP_HC} of silence are needed")
        starts.append(k)
        full = block_bits(c) * n
        part = bits[k:k + len(full)]
        for i, (got, exp) in enumerate(zip(part, full)):
            assert got == exp, (f"{name(c)}: half cycle {k + i} (block {i // BLOCK_HC + 1} of {n}, position "
                                f"{i % BLOCK_HC} of 0 to {BLOCK_HC - 1}) is {got}, not {exp}")
        if len(part) < len(full):
            return starts, g, 0
        k += len(full)
    assert not any(bits[k:]), f"something is transmitted after the last block: {bits[k:]}"
    return starts, len(want), len(bits) - k


class Scale:
    """Times in simulation: factor 1 is real time."""

    def __init__(self, factor=1.0):
        self.factor = factor

    def ps(self, us):
        return round(us * 1e6 * self.factor)

    def us(self, ps):
        return ps / 1e6 / self.factor


def now():
    return round(get_sim_time("ps"))


async def until(t):
    dt = t - now()
    if dt > 0:
        await Timer(dt, unit="ps")


# ------------------------------------------------------------------------- the interface
class Tw523:
    """The TW523 as its O.E.M. connector shows it. b: a Bench of test.py. Pins: zc, rx are
    its open collector outputs with a pull-up ([TN p.9] note; the test bench has the pull-up),
    tx its input, high for a carrier [TN p.6 Opto-Coupled Signal Input].

    zc_delay = (rising, falling): delay of the zero crossing detect output per transition.
    zc_first = level of the zero crossing detect output after crossing 0. READING: Figure 4
    starts a code at a positive-going zero crossing and Figure 6 draws the detect output
    high in the negative half cycle, but no sentence ties a start code to one transition, and
    the three bursts exist so that receivers on the other phases, whose crossings go the
    other way, hear the same code [TN p.4]. So a product may start at either transition and
    has to take codes that start at either."""

    SAMPLE_US = 600             # the model looks at the line in the middle of the first burst

    def __init__(self, b, sc, zc=0, tx=1, rx=2, zc_delay=(50, 50), zc_first=1,
                 rx_fall=RX_FALL_US, rx_rise=RX_FALL_US + RX_WIDTH_US):
        assert all(0 <= d <= ZC_DELAY_MAX_US for d in zc_delay)
        assert 0 <= rx_fall <= RX_FALL_MAX_US and rx_rise >= RX_RISE_MIN_US
        self.b, self.sc, self.zc, self.tx, self.rx = b, sc, zc, tx, rx
        self.zc_delay, self.zc_first = zc_delay, zc_first
        self.rx_fall, self.rx_rise = rx_fall, rx_rise
        self.k = -1             # the half cycle that runs now
        self.t0 = None
        self.zc_edges = []      # time of the zero crossing detect transition of half cycle k
        self.pulses = []        # [rise, fall or None] on the transmit input
        self.bits = []          # what the product transmitted in half cycle k, judged
        self.errors = []
        self.out = {}           # half cycle: bit on the receive output
        self.outputs = []       # (code, first half cycle, last half cycle) given to the product
        self.instead = None     # a code that the line carries in place of the first block (_line)
        self._instead_from = None
        self._heard = []        # bits heard since the last block or output
        self._out_end = -10
        self.tasks = []
        b.drive(zc, 0 if zc_first else None)
        b.drive(rx, None)

    def start(self):
        """The mains start; from now on the transmit input is judged. It has to be low while
        nothing is sent: "Low ... turns the 120 KHz. oscillator/output circuit off" [TN p.6]."""
        self.t0 = now() + self.sc.ps(200)
        if self.b.level(self.tx):
            self.errors.append("transmit input high while nothing is sent (carrier on)")
        self.tasks = [cocotb.start_soon(self._run()), cocotb.start_soon(self._edges())]

    def stop(self):
        for t in self.tasks:
            t.cancel()
        for p in (self.zc, self.rx):
            self.b.drive(p, None)

    # ---- the receive output
    def remote(self, c, first):
        """A code from another transmitter on the line. The receive output "is coincident with
        the second X-10 transmission" of a pair [TN p.3; p.6; p.7 Figure 8], and `first` is
        the half cycle where that second transmission starts; the first one was before it."""
        for last in (o[2] for o in self.outputs):
            # 3 cycles of silence and the first transmission of the pair lie between two outputs
            assert first > last + GAP_HC + BLOCK_HC, "remote codes closer than the source allows"
        self._give(c, first)

    def _give(self, c, first):
        for i, bit in enumerate(block_bits(c)):
            self.out[first + i] = bit
        self.outputs.append((c, first, first + BLOCK_HC - 1))

    def _line(self, k):
        """What the first burst of half cycle k is on the line: the product's own envelope, or,
        with `instead` set, that code for the length of the first block transmitted ("If the
        code received differs from the code transmitted" [TN p.3])."""
        own = self.b.level(self.tx)
        if self.instead is None:
            return own
        if own and self._instead_from is None:
            self._instead_from = k
        i = BLOCK_HC if self._instead_from is None else k - self._instead_from
        return block_bits(self.instead)[i] if i < BLOCK_HC else own

    def _receive(self, k, bit):
        """The code detect I.C.: a valid code is stored and given out during the next block
        [TN p.3]. Of dim and bright codes sent without gaps the output is "the first dim or
        bright code received, followed by every third code received" [TN p.5 NOTE 3]; READING:
        blocks 1, 4, 7, ... are received and so given out during blocks 2, 5, 8, ..."""
        if k <= self._out_end:
            return
        self._heard.append(bit)
        c = read_block(self._heard[-BLOCK_HC:])
        if c is None:
            return
        self._heard = []
        if k - BLOCK_HC == self._out_end:   # the block right after an output: not received
            return
        self._out_end = k + BLOCK_HC
        self._give(c, k + 1)

    # ---- the transmit input
    async def _edges(self):
        line = self.b.line(self.tx)
        while True:
            await line.value_change
            if int(line.value):
                self.pulses.append([now(), None])
            elif self.pulses and self.pulses[-1][1] is None:
                self.pulses[-1][1] = now()

    def _judge(self, k):
        """Half cycle k is over: its first envelope has to start 0 to 50 us after the zero
        crossing detect transition, the other two at the times of the other phases after it,
        and each has to be 1 ms -50 +100 us wide; a binary 1 has all three, a binary 0 none
        [TN p.4]. READING: "within 50 us of this zero crossing detect" [TN p.5, which goes on
        "See Figure 6"; p.4] is a delay and not a distance to either side, because Figure 6
        and the table on p.9 give the same 50 us as the "Max. allowable delay" from the
        transition to the envelope, and p.4 adds it to two other delays (100 us and 50 us) to
        stay within 200 us of the zero crossing. So an envelope before the transition is wrong.
        READING: bursts 2 and 3 follow no transition and the source gives them no tolerance;
        they get 50 us to either side of 2.778 ms and 5.556 ms after the transition."""
        z, znext = self.zc_edges[k], self.zc_edges[k + 1]
        near = self.sc.ps(ENV_NEAR_US)
        seen = []
        for rise, fall in self.pulses:
            if not (z - near if k else 0) <= rise < znext - near:
                continue
            at = self.sc.us(rise - z)
            slot = [j for j, u in enumerate(BURST_US)
                    if (-near if j else 0) <= rise - z - self.sc.ps(u) <= near]
            if not slot:
                self.errors.append(f"half cycle {k}: envelope starts {at:.1f} us after the zero crossing "
                                   f"detect, not 0 to {ENV_NEAR_US} us after it or within "
                                   f"{ENV_NEAR_US} us of {BURST_US[1:]}")
                continue
            seen.append(slot[0])
            width = self.sc.us((fall or now()) - rise)
            if fall is None or not ENV_MIN_US <= width <= ENV_MAX_US:
                self.errors.append(f"half cycle {k}: envelope {slot[0] + 1} is {width:.1f} us wide"
                                   f"{' and still high' if fall is None else ''}, not "
                                   f"{ENV_MIN_US} to {ENV_MAX_US}")
        if seen not in ([], [0, 1, 2]):
            self.errors.append(f"half cycle {k}: envelopes {[j + 1 for j in seen]} instead of all three or none")
        self.bits.append(1 if seen else 0)

    # ---- the mains
    async def _run(self):
        k = 0
        while True:
            t = self.t0 + self.sc.ps(k * HALF_US)
            await until(t)
            self.k = k
            level = self.zc_first ^ (k & 1)
            ev = [(self.zc_delay[0 if level else 1], "zc"), (self.SAMPLE_US, "sample")]
            if self.out.get(k):     # "A '1' bit from the TW523 appears as a negative going pulse" [TN p.3]
                ev += [(self.rx_fall, "low"), (self.rx_rise, "high")]
            for us, what in sorted(ev):
                await until(t + self.sc.ps(us))
                if what == "zc":
                    self.b.drive(self.zc, None if level else 0)
                    self.zc_edges.append(now())
                elif what == "low":
                    self.b.drive(self.rx, 0)
                elif what == "high":
                    self.b.drive(self.rx, None)
                else:
                    self._receive(k, self._line(k))
                    if k:
                        self._judge(k - 1)
            k += 1

    # ---- for the tests
    def check(self):
        assert not self.errors, "; ".join(self.errors[:4])

    async def done(self, k):
        """Wait until half cycle k has been judged; a wrong envelope ends the test at once."""
        while len(self.bits) <= k:
            self.check()
            n = len(self.bits)
            await until(self.t0 + self.sc.ps((n + 1) * HALF_US + self.SAMPLE_US) + 1000)
        self.check()

    async def sent(self, want, limit=12, stop=None):
        """Follow the transmission of want (see follow) half cycle by half cycle until it is
        complete and two more half cycles have shown that no further block starts, or until
        `stop` half cycles of it have been seen. Each entry has to start within `limit` half
        cycles of silence. Returns the first half cycle of each entry."""
        while True:
            await self.done(len(self.bits))
            starts, n, quiet = follow(self.bits, want)
            if n == len(want) and quiet >= 2:
                return starts
            if stop and starts and len(self.bits) - starts[0] >= stop:
                return starts
            assert n == len(want) or quiet <= limit, (
                f"nothing transmitted for {quiet} half cycles; {name(want[n][0])} is still to come")


# ------------------------------------------------------- a product that follows the source
class OemModel:
    """Transmitter and receiver of an O.E.M. product on the same three pins, from the source
    alone. Keyword arguments plant faults (test_x10_model_faults); the defaults are right."""

    def __init__(self, b, sc, zc=0, tx=1, rx=2, delay=10, width=1000, bursts=BURST_US, gap=GAP_HC,
                 pair_gap=0, extra=0, no_complement=False, msb_first=False, one_edge=False, invert=False,
                 early=0, sample=600, rx_start_level=None, deaf_in_tx=False, fake_echo=False,
                 rx_msb_first=False):
        self.b, self.sc, self.zc, self.tx, self.rx = b, sc, zc, tx, rx
        self.delay, self.width, self.bursts, self.gap, self.pair_gap = delay, width, bursts, gap, pair_gap
        self.extra, self.no_complement, self.msb_first, self.one_edge = extra, no_complement, msb_first, one_edge
        self.early = early
        self.sample, self.rx_start_level = sample, rx_start_level     # "between 500 and 700 us" [TN p.3]
        self.deaf_in_tx, self.fake_echo, self.rx_msb_first = deaf_in_tx, fake_echo, rx_msb_first
        self.on = 0 if invert else 1
        self.queue, self.quiet, self.sending = [], gap, False
        self.reports = []       # (half cycle of the model, code)
        self.tw = None          # the Tw523, for the half cycle of a report
        b.drive(tx, 1 - self.on)
        self.tasks = []

    async def start(self):
        self.tasks = [cocotb.start_soon(self._sync())]

    async def stop(self):
        for t in self.tasks:
            t.cancel()
        self.b.drive(self.tx, None)

    async def send(self, c, blocks):
        self.queue.append((c, blocks))

    def _bits(self, c):
        if self.msb_first:
            c = (int(f"{c[0]:04b}"[::-1], 2), int(f"{c[1]:05b}"[::-1], 2))
        bits = block_bits(c)
        if self.no_complement:
            bits = bits[:4] + [bits[4 + 2 * (i // 2)] for i in range(18)]
        return bits

    async def _sync(self):
        """One transmit bit and one receive bit per transition of the zero crossing detect."""
        line, todo, got, timed, last, level = self.b.line(self.zc), [], [], False, 0, 0
        while True:
            if timed:                           # faults one_edge, early: this transition from a timer
                await until(last + self.sc.ps(HALF_US))
                level, last = 1 - level, now()
            else:
                await (RisingEdge(line) if self.one_edge else line.value_change)
                level, last = int(line.value), now() - self.sc.ps(self.early)
            timed = self.early > 0 or self.one_edge and not timed   # early: all but the first, ahead of it
            if not todo and self.queue and self.quiet >= self.gap:
                c, n = self.queue.pop(0)
                for i in range(n + self.extra):
                    todo += ([] if i == 0 else [0] * self.pair_gap) + self._bits(c)
                self.sending, self.sent = True, c
            if todo:
                self.quiet = 0
                if todo.pop(0):
                    cocotb.start_soon(self._bursts(last))
                if not todo:
                    self.sending = False
                    if self.fake_echo:
                        self.reports.append((self.tw.k, self.sent))
            else:
                self.quiet += 1
            cocotb.start_soon(self._sample(last, level, got))

    async def _bursts(self, t):
        for u in self.bursts:
            await until(t + self.sc.ps(u + self.delay))
            self.b.drive(self.tx, self.on)
            await until(t + self.sc.ps(u + self.delay + self.width))
            self.b.drive(self.tx, 1 - self.on)

    async def _sample(self, t, level, got):
        await until(t + self.sc.ps(self.sample))
        bit = 1 - self.b.level(self.rx)
        if self.fake_echo or (self.deaf_in_tx and self.sending):
            return
        if not got and (not bit or self.rx_start_level not in (None, level)):
            return
        got.append(bit)
        if got[:4] != list(START[:len(got)]):
            del got[:]
        elif len(got) == BLOCK_HC:
            c = read_block(got)
            if c is not None:
                if self.rx_msb_first:
                    c = (int(f"{c[0]:04b}"[::-1], 2), int(f"{c[1]:05b}"[::-1], 2))
                self.reports.append((self.tw.k, c))
            del got[:]
