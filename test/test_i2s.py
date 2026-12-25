# I2S 규격(NXP UM11732 Rev. 3.0)으로 쓴 버스 판독기와 모델 송신기로 i2s.pe 의 송신(controller), 수신(target), 루프백을 clock 단위로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/i2s.md), COCOTB_TEST_MODULES=test_i2s.
I2S_FW selects another firmware file, I2S_MUTANT one of the controls in MUTANTS.

The models are written from NXP UM11732 "I2S bus specification", Rev. 3.0, 17 February
2022 (reconstructed from the Philips specification of February 1986, revised June 5,
1996), not from the firmware:
- 3: three lines, continuous serial clock SCK, word select WS, serial data SD; the
  device that generates SCK and WS is the controller.
- 3.1: two's complement, MSB first. A transmitter word shorter than the system word
  length: the least significant bits are sent as 0. A receiver sent more bits than its
  word length ignores the bits after its LSB; sent fewer, it sets the missing bits to 0.
  The MSB has a fixed position. The transmitter sends the MSB of the next word one clock
  period after WS changes. The transmitter may change SD on either edge of SCK; the
  receiver latches SD on the leading (rising) edge.
- 3.2: WS = 0 channel 1 (left), WS = 1 channel 2 (right). WS changes one clock period
  before the MSB; the target latches WS on the rising edge.
- 4, Figures 2 and 3, Table 3 (relative to the clock period T): a controller makes SCK
  HIGH and LOW each at least 0.35T; transmitter delay tdtr (rising edge of SCK to the SD
  or WS change) at most 0.8T and hold thtr at least 0; receiver set-up tsr at least 0.2T
  and hold thr at least 0. Table 1 (controller transmitter at 2.5 MHz +-10 %): T 360 to
  440 ns, tHC and tLC at least 160 ns, tdtr at most 300 ns, thtr at least 100 ns.
  Table 2 (target receiver at 2.5 MHz +-10 %): T 360 to 440 ns, tHC and tLC at least
  110 ns, tsr at least 60 ns, thr at least 0.
The bus reader records every edge of the chip's SCK, WS and SD and decodes them as such
a receiver: SD and WS at each rising edge of SCK, a word ends at the rising edge where WS
has changed, the next word starts at the following one; it checks Table 3 (and Table 1
at 2.5 MHz) at every rising edge. The model transmitter drives the chip's receiver pins
with any clock period, HIGH time, slot length, word length and SD/WS change point.
Only the host interface of i2s.pe (data memory addresses, buffer layout, the receiver's
ring) is taken from its document. The firmware's own widths are also asserted to the
clock. Results are printed as 'I2S ...' lines.
"""
import bisect
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, Timer
from cocotb.utils import get_sim_time
from late_check import late_on_purpose, no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import CLK_PS, Bench  # noqa: E402

FW = os.environ.get("I2S_FW", os.path.join(HERE, "..", "firmware", "i2s.pe"))
SCK, WS, SD = 0, 1, 2          # transmitter (hart 0)
RSCK, RWS, RSD = 3, 4, 5       # receiver (hart 1)
NS = 1000                      # ps
TICK = 2 * CLK_PS

# UM11732 Rev. 3.0, Table 3, as fractions of the clock period T
HC_MIN = 0.35                  # controller mode: SCK HIGH and LOW
DTR_MAX = 0.8                  # transmitter delay from the rising edge
SR_MIN = 0.2                   # receiver set-up
# Table 1, controller transmitter at 2.5 MHz +-10 % (ns)
TAB1 = {"T": (360, 440), "hc": 160, "lc": 160, "dtr": 300, "htr": 100}
# Table 2, target receiver at 2.5 MHz +-10 % (ns)
TAB2 = {"T": (360, 440), "hc": 110, "lc": 110, "sr": 60}

# Host interface of i2s.pe (docs/i2s.md)
HALF, SLOT, TXW, TXA, TXN, SM3 = 0x00, 0x01, 0x02, 0x03, 0x04, 0x05
RXW, RXA, RXE, RPTR, RCNT = 0x08, 0x09, 0x0A, 0x0B, 0x0C

# Controls: each is a list of (old, new, occurrences) text changes of the firmware,
# picked with I2S_MUTANT=name; firmware/ is not touched.
MUTANTS = {
    "t1_ws_late": [
        ("        shout r6, WS\n        ld r0, [r4]", "        ld r0, [r4]", 1),
        ("; first bit (the MSB)\n        low SCK\n        shout r0, SD\n",
         "; first bit (the MSB)\n        low SCK\n        shout r0, SD\n        shout r6, WS\n", 1)],
    "t2_lsb_first": [("shout r0, SD", "shout.lsb r0, SD", 4)],
    "t3_left_ws_high": [("ldi r6, 0x55", "ldi r6, 0xAA", 1)],
    "t4_low_byte_repeats": [("        high SCK\n        ldi r1, 0\n", "        high SCK\n        nop\n", 1)],
    "r1_no_zero_fill": [("   add r5, r5", "   nop", 2)],
    "r2_extra_bits_kept": [("        shin r7, RWS\n        jnz l_ce", "        shin r5, RSD\n        shin r7, RWS\n        jnz l_ce", 1),
                           ("        shin r7, RWS\n        jz r_ce", "        shin r5, RSD\n        shin r7, RWS\n        jz r_ce", 1)],
    "r3_latch_falling": [("waitp RSCK, 0", "waitp RSCK, @", 17), ("waitp RSCK, 1", "waitp RSCK, 0", 17),
                         ("waitp RSCK, @", "waitp RSCK, 1", 17)],
}


def fw_text():
    with open(FW, encoding="utf8") as f:
        text = f.read()
    m = os.environ.get("I2S_MUTANT")
    if m:
        for old, new, n in MUTANTS[m]:
            assert text.count(old) == n, (m, old, text.count(old))
            text = text.replace(old, new)
    return text


def now():
    return get_sim_time("ps")


def clocks(ps):
    return ps / CLK_PS


# ---------------------------------------------------------------- spec helpers
def tc_bits(v, n):
    """Two's complement of v in n bits, MSB first (3.1)."""
    return [(v >> (n - 1 - k)) & 1 for k in range(n)]


def slot_bits(word, word_len, slot_len):
    """What a transmitter with this word length puts in a slot of slot_len bits (3.1):
    the word MSB first, the bits after its LSB 0; a slot shorter than the word carries
    its first slot_len bits (the MSB has a fixed position)."""
    return (tc_bits(word, word_len) + [0] * slot_len)[:slot_len]


def rx_value(bits, n):
    """A receiver of word length n (3.1): the first n bits, missing ones 0, the rest
    ignored."""
    b = (list(bits) + [0] * n)[:n]
    return sum(x << (n - 1 - k) for k, x in enumerate(b))


def stored16(bits, n):
    """The receiver's 16-bit ring word for word length n (8: high byte, low byte 0)."""
    v = rx_value(bits, n)
    return v if n == 16 else v << 8


def signed(v, n):
    return v - (1 << n) if v >> (n - 1) else v


# ---------------------------------------------------------------- bus reader
class Line:
    """Every edge of one pin."""

    def __init__(self, b, pin):
        self.line = b.line(pin)
        self.times = [now()]
        self.levels = [int(self.line.value)]
        self.task = cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await Edge(self.line)
            self.times.append(now())
            self.levels.append(int(self.line.value))

    def before(self, t):
        """Level just before t."""
        i = bisect.bisect_left(self.times, t) - 1
        return self.levels[max(i, 0)]

    def change_after(self, t):
        i = bisect.bisect_right(self.times, t)
        return self.times[i] if i < len(self.times) else None

    def change_before(self, t):
        i = bisect.bisect_left(self.times, t) - 1
        return self.times[i] if i >= 1 else None

    def edges(self, level=None):
        return [t for t, lv in zip(self.times[1:], self.levels[1:]) if level is None or lv == level]


class BusReader:
    """SCK, WS and SD of a controller transmitter, decoded as a UM11732 receiver."""

    def __init__(self, b, pins=(SCK, WS, SD)):
        self.sck, self.ws, self.sd = (Line(b, p) for p in pins)

    def stop(self):
        for x in (self.sck, self.ws, self.sd):
            x.task.cancel()

    def decode(self):
        """Returns (words, timing). words: dicts with ch (0 left, 1 right), bits, t
        (rising edge of the MSB). Words before the first WS change are dropped."""
        rises = self.sck.edges(1)
        falls = self.sck.edges(0)
        words, cur, prev = [], None, None
        for r in rises:
            d, w = self.sd.before(r), self.ws.before(r)
            if cur is not None:
                cur["bits"].append(d)
            if prev is not None and w != prev:
                if cur is not None:
                    cur["ch"] = prev
                    words.append(cur)
                cur = {"bits": [], "t": None}
            elif cur is not None and cur["t"] is None:
                cur["t"] = r
            prev = w
        tm = {"T": [], "hc": [], "lc": [], "sd": [], "ws": [], "sd_setup": [], "ws_setup": [],
              "err": []}
        for i, r in enumerate(rises[:-1]):
            r2 = rises[i + 1]
            T = r2 - r
            j = bisect.bisect_right(falls, r)
            if j >= len(falls) or falls[j] > r2:
                tm["err"].append((r, "no falling edge"))
                continue
            f = falls[j]
            tm["T"].append(T)
            tm["hc"].append(f - r)
            tm["lc"].append(r2 - f)
            for name, line in (("sd", self.sd), ("ws", self.ws)):
                if r in line.times:
                    tm["err"].append((r, f"{name} changes at the rising edge"))
                c = line.change_after(r)
                if c is not None and c < r2:
                    tm[name].append((c - r, T, c - f))  # delay = hold from r; from the fall
                p = line.change_before(r)
                if p is not None:
                    tm[name + "_setup"].append((r - p, T))
        return words, tm


def check_table3(tm, what):
    """UM11732 Table 3 at every rising edge: controller SCK HIGH/LOW >= 0.35T,
    transmitter delay <= 0.8T and hold >= 0 (> 0 here: no change at the edge itself),
    receiver set-up >= 0.2T."""
    assert not tm["err"], f"{what}: {tm['err'][:3]}"
    for T, h, lo in zip(tm["T"], tm["hc"], tm["lc"]):
        assert h >= HC_MIN * T and lo >= HC_MIN * T, f"{what}: HIGH {h} LOW {lo} T {T}"
    for name in ("sd", "ws"):
        for d, T, _ in tm[name]:
            assert 0 < d <= DTR_MAX * T, f"{what}: {name} delay {d} ps, T {T}"
        for s, T in tm[name + "_setup"]:
            assert s >= SR_MIN * T, f"{what}: {name} set-up {s} ps, T {T}"


def check_table1(tm, what):
    """UM11732 Table 1 (controller transmitter at 2.5 MHz +-10 %), in ns."""
    lo_t, hi_t = TAB1["T"]
    assert all(lo_t * NS <= T <= hi_t * NS for T in tm["T"]), f"{what}: T"
    assert min(tm["hc"]) >= TAB1["hc"] * NS and min(tm["lc"]) >= TAB1["lc"] * NS, what
    for name in ("sd", "ws"):
        assert all(d <= TAB1["dtr"] * NS for d, _, _ in tm[name]), f"{what}: {name} tdtr"
        assert all(d >= TAB1["htr"] * NS for d, _, _ in tm[name]), f"{what}: {name} thtr"


def timing_summary(tm):
    def rng(xs):
        return f"{clocks(min(xs)):g}..{clocks(max(xs)):g}" if xs else "-"
    return (f"T {rng(tm['T'])} clk, HIGH {rng(tm['hc'])}, LOW {rng(tm['lc'])}, "
            f"SD after rise {rng([d for d, _, _ in tm['sd']])} (after fall {rng([x for _, _, x in tm['sd']])}), "
            f"WS after rise {rng([d for d, _, _ in tm['ws']])} (after fall {rng([x for _, _, x in tm['ws']])}), "
            f"SD set-up {rng([s for s, _ in tm['sd_setup']])}, WS set-up {rng([s for s, _ in tm['ws_setup']])}")


# ---------------------------------------------------------------- model transmitter
class ModelTx:
    """I2S controller transmitter on the chip's receiver pins. The bit stream: a lead-in
    right word of `lead` zero bits, then the words left first, each in a slot of
    slot_len bits (3.1), WS changing with the last bit of each slot (3.2)."""

    def __init__(self, b, pins=(RSCK, RWS, RSD)):
        self.b = b
        self.pins = pins
        b.drive(pins[0], 0)
        b.drive(pins[1], 1)
        b.drive(pins[2], 0)

    @staticmethod
    def stream(words, word_len, slot_len, lead=4):
        """(sd, ws) per bit. words: values, left first."""
        seq = [(0, 1)] * (lead - 1) + [(0, 0)] if lead else []
        for k, v in enumerate(words):
            ch, nxt = k % 2, (k + 1) % 2
            sb = slot_bits(v, word_len, slot_len)
            for j, x in enumerate(sb):
                seq.append((x, ch if j < slot_len - 1 else nxt))
        return seq

    async def send(self, seq, T, high=None, off=None, ws_off=None):
        """One bit per period T (ps). SCK rises at R_i = t0 + i*T and falls high later.
        The SD (WS) value of bit i+1 is applied off (ws_off) after R_i: off = high puts
        the change on the falling edge; off < high is a change between the rising and
        the falling edge (hold = off)."""
        b = self.b
        high = T / 2 if high is None else high
        off = high if off is None else off
        ws_off = off if ws_off is None else ws_off
        t0 = now() + 2 * T
        ev = []
        for i, (d, w) in enumerate(seq):
            r = t0 + i * T
            ev.append((round(r), 0, 1))
            ev.append((round(r + high), 0, 0))
            ev.append((round(r - T + off), 2, d))
            ev.append((round(r - T + ws_off), 1, w))
        ev.sort(key=lambda e: e[0])
        for t, k, v in ev:
            dt = t - now()
            if dt > 0:
                await Timer(dt, unit="ps")
            b.drive(self.pins[k], v)
        await Timer(round(T), unit="ps")


# ---------------------------------------------------------------- bench helpers
async def start(dut, harts, data=None, mem=None, defines=None, text=None):
    """Load i2s.pe (or the firmware text given), write the settings (0x00..0x1F) and the
    buffer image, run harts."""
    b = Bench(dut)
    await b.start()
    words, labels = assemble(text or fw_text(), defines)
    b.n_words, b.hart1 = len(words), labels["hart1"]
    await b.xfer([0x01, 0])
    await b.load(words)
    await write_mem(b, data, mem)
    h1 = labels["hart1"]
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await b.xfer([0x01, 4])
    await b.xfer([0x01, harts])
    return b


async def write_mem(b, data=None, mem=None):
    """data: {address: byte} in 0x00..0x1F. mem: {address: byte} in 0x20..0xFF (frame
    buffer with FRAME_W, data memory 0xA0..0xFF with DATA_W)."""
    low = [0] * 0x20
    for a, v in (data or {}).items():
        low[a] = v & 0xFF
    await b.xfer([0x12, 0x00] + low)
    img = [0] * 0x100
    for a, v in (mem or {}).items():
        img[a] = v & 0xFF
    await b.xfer([0x40, 0] + img[0x20:0xA0])
    await b.xfer([0x12, 0xA0] + img[0xA0:0x100])


async def restart(b, harts, data=None, mem=None):
    await b.xfer([0x01, 0])
    await write_mem(b, data, mem)
    await b.xfer([0x01, 4])
    await b.xfer([0x01, harts])


async def data_r(b, addr, n):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def late_flags(b):
    st = (await b.status())[3]
    return (st >> 3) & 1, (st >> 7) & 1


def buffer_image(frames, txa=0x20):
    """frames: [(left, right)] 16-bit signed samples, high byte first, left first."""
    mem = {}
    a = txa
    for lv, rv in frames:
        for v in (lv, rv):
            mem[a] = (v >> 8) & 0xFF
            mem[a + 1] = v & 0xFF
            a += 2
    return mem


def random_frames(rng, n):
    edge = [0x7FFF, -0x8000, -1, 0, 1, 0x5555, -0x5556, 0x0100]
    vals = edge + [rng.randrange(-0x8000, 0x8000) for _ in range(2 * n)]
    return [(vals[2 * k], vals[2 * k + 1]) for k in range(n)]


def expect_tx_words(frames, txw, slot, count):
    """The bits of the first `count` words the transmitter must send: the buffer in a
    loop, the high byte (TXW 8) or both bytes (16) as its word."""
    out = []
    for k in range(count):
        lv, rv = frames[(k // 2) % len(frames)]
        v = (lv if k % 2 == 0 else rv) & 0xFFFF
        w = v >> 8 if txw == 8 else v
        out.append(slot_bits(w, txw, slot))
    return out


def check_tx_words(words, frames, txw, slot, what):
    exp = expect_tx_words(frames, txw, slot, len(words))
    assert words, f"{what}: no whole word"
    for k, w in enumerate(words):
        assert w["ch"] == k % 2, f"{what}: word {k} on channel {w['ch']}, want {k % 2} (first word left)"
        assert w["bits"] == exp[k], f"{what}: word {k} bits {w['bits']} want {exp[k]}"


def check_tx_clocks(rd, half, slot, what):
    """Firmware widths to the clock: SCK HIGH and LOW 2*HALF clocks; SD changes 2 clocks
    and WS 4 clocks after a falling edge of SCK; WS falls 8*SLOT*HALF clocks apart."""
    rises, falls = rd.sck.edges(1), rd.sck.edges(0)
    falls = [t for t in falls if t > rises[0]]
    edges = sorted([(t, 1) for t in rises] + [(t, 0) for t in falls])
    halves = {round(clocks(b[0] - a[0])) for a, b in zip(edges, edges[1:])}
    assert halves == {2 * half}, f"{what}: SCK half periods {sorted(halves)} clocks, want {2 * half}"
    for name, line, want in (("SD", rd.sd, 2), ("WS", rd.ws, 4)):
        offs = set()
        for t in line.edges():
            j = bisect.bisect_left(falls, t) - 1
            if j >= 0 and t > rises[0]:
                offs.add(round(clocks(t - falls[j])))
        assert offs <= {want}, f"{what}: {name} changes {sorted(offs)} clocks after the falling edge"
    wsf = rd.ws.edges(0)
    frames = {round(clocks(b - a)) for a, b in zip(wsf, wsf[1:])}
    assert frames <= {8 * slot * half}, f"{what}: frames of {sorted(frames)} clocks"
    return halves, frames


# ---------------------------------------------------------------- transmitter tests
@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_i2s_tx_timing(dut):
    """Transmitter alone at its defaults (HALF 25: SCK 500 kHz, SLOT 16, 16-bit words,
    32 frames from 0x20; the settings bytes 0): two loops of the buffer decoded by the bus
    reader; channel order, MSB first, two's complement bits, WS one SCK before the MSB,
    Table 3 at every edge, widths to the clock, settings written back, late flag."""
    rng = random.Random(1)
    frames = random_frames(rng, 32)
    b = await start(dut, 1, {}, buffer_image(frames))
    rd = BusReader(b)
    await Timer(66 * 64 * 1000 * NS, unit="ps")  # two loops of 32 frames of 64 us, and two
    words, tm = rd.decode()
    rd.stop()
    check_tx_words(words, frames, 16, 16, "defaults")
    assert len(words) >= 128, len(words)
    check_table3(tm, "defaults")
    halves, fr = check_tx_clocks(rd, 25, 16, "defaults")
    used = await data_r(b, 0, 6)
    assert used == [25, 16, 16, 0x20, 32, 13], f"settings in use {used}"
    assert await late_flags(b) == (0, 0)
    vals = [signed(rx_value(w["bits"], 16), 16) for w in words[:6]]
    dut._log.info(f"I2S tx defaults: {len(words)} words, first {vals} (left, right, ...), "
                  f"frame {sorted(fr)} clocks = fs {50e6 / min(fr):.3f} Hz; {timing_summary(tm)}")


TX_CASES = [
    # name, settings, frames, expected (half, slot, txw, txa, txn)
    ("2.5 MHz (HALF 5), Table 1", {HALF: 5, SLOT: 16, TXW: 16, TXN: 6}, 6, (5, 16, 16, 0x20, 6)),
    ("HALF 6, SLOT 32, 16-bit words", {HALF: 6, SLOT: 32, TXW: 16, TXN: 4}, 4, (6, 32, 16, 0x20, 4)),
    ("HALF 8, SLOT 8 < 16-bit word", {HALF: 8, SLOT: 8, TXW: 16, TXN: 5}, 5, (8, 8, 16, 0x20, 5)),
    ("HALF 13, SLOT 24, 8-bit words", {HALF: 13, SLOT: 24, TXW: 8, TXN: 3}, 3, (13, 24, 8, 0x20, 3)),
    ("HALF 5, SLOT 4 (shortest)", {HALF: 5, SLOT: 4, TXW: 16, TXN: 5}, 5, (5, 4, 16, 0x20, 5)),
    ("HALF 7, SLOT 9, 8-bit words", {HALF: 7, SLOT: 9, TXW: 8, TXN: 4}, 4, (7, 9, 8, 0x20, 4)),
    ("HALF 5, SLOT 255", {HALF: 5, SLOT: 255, TXW: 16, TXN: 2}, 2, (5, 255, 16, 0x20, 2)),
    ("raised: HALF 3, SLOT 2, TXW 12, TXA 0xFE, TXN 200", {HALF: 3, SLOT: 2, TXW: 12, TXA: 0xFE, TXN: 200},
     1, (5, 4, 16, 0xFC, 1)),
    ("buffer 0x98..0xBF across the frame buffer end", {HALF: 9, SLOT: 16, TXW: 16, TXA: 0x98, TXN: 10},
     10, (9, 16, 16, 0x98, 10)),
    ("HALF 255", {HALF: 255, SLOT: 16, TXW: 16, TXN: 2}, 2, (255, 16, 16, 0x20, 2)),
]


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_i2s_tx_settings(dut):
    """HALF 5 (2.5 MHz, also against Table 1), 6, 7, 8, 9, 13, 255; SLOT 4, 8 (shorter
    than the 16-bit word), 9, 16, 24, 32, 255; 8- and 16-bit words (zeros after the
    word); settings out of range raised; a buffer across 0x9F/0xA0. Each: three passes of
    its buffer (at least 6 words), bits, channels, Table 3, widths to the clock."""
    rng = random.Random(2)
    b = None
    for name, data, n, exp in TX_CASES:
        frames = random_frames(rng, n)
        txa = exp[3]
        mem = buffer_image(frames, txa)
        if b is None:
            b = await start(dut, 1, data, mem)
        else:
            await restart(b, 1, data, mem)
        rd = BusReader(b)
        half, slot, txw = exp[0], exp[1], exp[2]
        frame_ps = 8 * slot * half * CLK_PS
        await Timer((max(3 * n, 4) + 2) * frame_ps, unit="ps")
        words, tm = rd.decode()
        rd.stop()
        check_tx_words(words, frames, txw, slot, name)
        assert len(words) >= 6, (name, len(words))
        check_table3(tm, name)
        if half == 5:
            check_table1(tm, name)
        check_tx_clocks(rd, half, slot, name)
        used = await data_r(b, 0, 6)
        assert used == list(exp) + [slot - 3], f"{name}: settings in use {used}, want {exp}"
        assert await late_flags(b) == (0, 0), name
        dut._log.info(f"I2S tx {name}: in use {used[:5]}, {len(words)} words right, "
                      f"fs {50e6 / (8 * slot * half):.3f} Hz; {timing_summary(tm)}")


@cocotb.test(timeout_time=200, timeout_unit="ms")
# the sweep goes on to settings that are late on purpose; the test reads the flag per setting
@late_on_purpose
async def test_i2s_tx_speed(dut):
    """The fastest SCK: HALF 5 keeps the twait grid (late flag 0). Assembled with HMIN 4
    or 3 (the firmware's minimum lowered) HALF 4 and 3 run: the late flag and the half
    periods show where the grid breaks; the data is still checked."""
    rng = random.Random(3)
    frames = random_frames(rng, 4)
    res = {}
    for hmin in (5, 4, 3):
        b = await start(dut, 1, {HALF: hmin, SLOT: 16, TXN: 4}, buffer_image(frames), {"HMIN": hmin})
        rd = BusReader(b)
        await Timer(12 * 8 * 16 * hmin * CLK_PS + 2000 * NS, unit="ps")
        words, tm = rd.decode()
        rd.stop()
        late = (await late_flags(b))[0]
        hc = sorted({round(clocks(x)) for x in tm["hc"]})
        lc = sorted({round(clocks(x)) for x in tm["lc"]})
        try:
            check_tx_words(words, frames, 16, 16, f"HALF {hmin}")
            data_ok = True
        except AssertionError:
            data_ok = False
        res[hmin] = (late, hc, lc, data_ok)
        dut._log.info(f"I2S tx speed HALF {hmin}: late flag {late}, SCK HIGH {hc} clocks, LOW {lc} "
                      f"clocks, {len(words)} words, data {'right' if data_ok else 'WRONG'}")
    assert res[5] == (0, [10], [10], True), res[5]
    assert res[4][0] == 1 and res[3][0] == 1, res


# ---------------------------------------------------------------- receiver tests
async def rx_run(b, words, word_len, slot_len, rxw, T, high=None, off=None, ws_off=None, mt=None):
    """Send the words (left first) and a trailing zero frame with the model transmitter;
    return (expected, stored, rptr, rcnt): the ring words a UM11732 receiver of word
    length rxw keeps, and what the chip stored."""
    mt = mt or ModelTx(b)
    seq = ModelTx.stream(list(words) + [0, 0], word_len, slot_len)
    await mt.send(seq, T, high, off, ws_off)
    await ClockCycles(b.dut.clk, 20)
    st = await data_r(b, 0, 0x0D)
    rxa, rxe, rptr, rcnt = st[RXA], st[RXE], st[RPTR], st[RCNT]
    n = ((rxe or 0x100) - rxa) // 2
    ring = await data_r(b, rxa, 2 * n)
    stored = [(ring[2 * k] << 8) | ring[2 * k + 1] for k in range(n)]
    exp = [stored16(slot_bits(v, word_len, slot_len), rxw) for v in words]
    return exp, stored, rptr, rcnt


RX_FORMATS = [
    # (name, word_len, slot_len, rxw)
    ("16-bit words in 16-bit slots", 16, 16, 16),
    ("24-bit words in 32-bit slots: bits after the LSB ignored", 24, 32, 16),
    ("8-bit words in 8-bit slots: missing bits 0", 8, 8, 16),
    ("12-bit words in 12-bit slots", 12, 12, 16),
    ("13-bit words in 13-bit slots", 13, 13, 16),
    ("5-bit words in 5-bit slots", 5, 5, 16),
    ("20-bit words in 16-bit slots (cut by the transmitter)", 20, 16, 16),
    ("18-bit words in 24-bit slots", 18, 24, 16),
    ("receiver 8 bits: 16-bit words", 16, 16, 8),
    ("receiver 8 bits: 24-bit words in 32-bit slots", 24, 32, 8),
    ("receiver 8 bits: 4-bit words in 4-bit slots", 4, 4, 8),
]


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_i2s_rx_formats(dut):
    """Receiver alone against the model transmitter (SCK 1.25 MHz, SD and WS changed on
    the falling edge): word lengths 4 to 24 bits in slots of 4 to 32, receiver word length
    16 and 8; random values and the extremes. The ring must hold what a UM11732 receiver
    of that word length keeps (3.1), left first."""
    rng = random.Random(4)
    b = None
    for name, wl, sl, rxw in RX_FORMATS:
        if b is None:
            b = await start(dut, 2, {RXW: rxw})
        else:
            await restart(b, 2, {RXW: rxw})
        await ClockCycles(dut.clk, 100)
        top = 1 << (wl - 1)
        vals = [top - 1, -top, -1, 0, 1] + [rng.randrange(-top, top) for _ in range(15)]
        exp, got, rptr, rcnt = await rx_run(b, vals, wl, sl, rxw, 800 * NS)
        assert got[:len(exp)] == exp, f"{name}: stored {[hex(x) for x in got[:8]]} want {[hex(x) for x in exp[:8]]}"
        assert rcnt == len(vals) + 1 and rptr == 0xA0 + 2 * rcnt, (name, rcnt, hex(rptr))
        assert await late_flags(b) == (0, 0)
        dut._log.info(f"I2S rx {name}: {len(vals)} words right (first {[hex(x) for x in got[:4]]}), "
                      f"RCNT {rcnt}, RPTR {rptr:#x}")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_i2s_rx_ring_and_resync(dut):
    """Ring settings: 0/0 (0xA0..0xFF), 0xA0..0xB0 with 13 frames (wraps), lengths that
    are no whole number of frames (rounded down to 4 bytes), a reversed end (capped), a
    start below 0x20 or above 0xFC; words of 1, 2 and 3 bits
    (WS changing again at once): the receiver finds the next left word."""
    rng = random.Random(5)
    b = await start(dut, 2, {RXA: 0xA0, RXE: 0xB0})
    await ClockCycles(dut.clk, 100)
    vals = [rng.randrange(-0x8000, 0x8000) for _ in range(26)]
    exp, got, rptr, rcnt = await rx_run(b, vals, 16, 16, 16, 640 * NS)
    # 27 words stored in a ring of 8: the last 8 end just before RPTR
    assert rcnt == 27 and rptr == 0xA0 + 2 * (27 % 8), (rcnt, hex(rptr))
    k = 27 % 8
    ring_order = got[k:] + got[:k]
    want = (exp + [0])[27 - 8:27]
    assert ring_order == want, f"wrapped ring {ring_order} want {want}"
    dut._log.info(f"I2S rx ring 0xA0..0xB0: 27 words, RPTR {rptr:#x}, last 8 right")
    for rxa, rxe, want_a, want_e in ((0, 0, 0xA0, 0x00), (0xC1, 0xD2, 0xC1, 0xD1), (0xE0, 0x40, 0xE0, 0x00),
                                     (0x10, 0xA8, 0xA0, 0xA8), (0xA0, 0xA6, 0xA0, 0xA4), (0xF5, 0x00, 0xF5, 0xFD),
                                     (0xFC, 0x00, 0xFC, 0x00), (0xFE, 0x00, 0xA0, 0x00)):
        await restart(b, 2, {RXA: rxa, RXE: rxe})
        await ClockCycles(dut.clk, 100)
        st = await data_r(b, 0, 0x0D)
        assert (st[RXA], st[RXE], st[RPTR], st[RCNT]) == (want_a, want_e, want_a, 0), \
            (rxa, rxe, st[RXA:RCNT + 1])
        dut._log.info(f"I2S rx ring RXA {rxa:#x} RXE {rxe:#x}: in use {st[RXA]:#x}..{st[RXE]:#x}")
    # Words of 1 to 3 bits. A: a good frame, a left word of n bits, a right word, good
    # frames. B: a good frame, a left word, a right word of n bits, a left and a right
    # word, good frames. Every sequence ends with a zero frame; the next sequence's
    # lead-in (WS high at once) makes the zero right word a one-bit left word's
    # predecessor, so it is stored too.
    await restart(b, 2, {})
    await ClockCycles(dut.clk, 100)
    mt = ModelTx(b)
    good = [0x1234, -0x1235, 0x0F0F, -2]

    def word(v, ch, n=16):
        bits = tc_bits(v, 16)[:n]
        return [(x, ch) for x in bits[:-1]] + [(bits[-1], 1 - ch)]

    for n in (1, 2, 3):
        for kind in ("A", "B"):
            seq = ModelTx.stream([0x5A5A, -0x5A5B], 16, 16)
            if kind == "A":
                seq += word(-1, 0, n) + word(0x3333, 1)
            else:
                seq += word(0x7777, 0) + word(-1, 1, n) + word(0x1111, 0) + word(0x2222, 1)
            seq += ModelTx.stream(good + [0, 0], 16, 16, lead=0)
            await mt.send(seq, 800 * NS)
    await ClockCycles(dut.clk, 20)
    st = await data_r(b, 0, 0x0D)
    ring = await data_r(b, 0xA0, 2 * st[RCNT])
    got = [(ring[2 * k] << 8) | ring[2 * k + 1] for k in range(st[RCNT])]
    one = [0x5A5A, 0xA5A5] + [x & 0xFFFF for x in good] + [0, 0]
    exp = (one * 6)[:-1]
    dut._log.info(f"I2S rx words of 1, 2, 3 bits: RCNT {st[RCNT]}, stored {[hex(x) for x in got]}")
    assert got == exp, f"want {[hex(x) for x in exp]}"
    assert st[RPTR] == 0xA0 + 2 * len(exp)


RX_EDGES = [
    # name, SD change, WS change (fractions of T after the rising edge; 0.5 = falling edge)
    ("SD on the falling edge, WS 0.75T after the rising edge", 0.5, 0.75),
    ("WS on the falling edge, SD 0.75T after the rising edge", 0.75, 0.5),
    ("SD and WS 0.2T after the rising edge", 0.2, 0.2),
    ("SD 0.2T, WS 0.75T after the rising edge", 0.2, 0.75),
    ("SD 0.75T, WS 0.2T after the rising edge", 0.75, 0.2),
]


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_i2s_rx_edges(dut):
    """The receiver latches SD and WS on the rising edge (3.1, 3.2) whatever edge the
    transmitter uses: at SCK 1.25 MHz the model transmitter changes SD and WS at
    different points between the rising edge and 0.8T after it (Table 3: delay at most
    0.8T, hold at least 0; 0.2T = 160 ns is above the receiver's hold, Timing). A receiver
    that sampled at another point would see SD and WS of different bits."""
    rng = random.Random(10)
    b = await start(dut, 2, {})
    T = 800 * NS
    for name, sd, ws in RX_EDGES:
        await restart(b, 2, {})
        await ClockCycles(dut.clk, 100)
        vals = [0x7FFF, -0x8000] + [rng.randrange(-0x8000, 0x8000) for _ in range(14)]
        exp, got, rptr, rcnt = await rx_run(b, vals, 16, 16, 16, T, None, sd * T, ws * T)
        assert got[:len(exp)] == exp and rcnt == len(vals) + 1, \
            f"{name}: RCNT {rcnt}, {[hex(x) for x in got[:6]]} want {[hex(x) for x in exp[:6]]}"
        dut._log.info(f"I2S rx edges {name}: {len(vals)} words right")


RX_TIMING = [
    # name, T (ns), HIGH (ns), SD/WS change after the rising edge (ns). The periods are
    # 0.2 ns off a multiple of 40 ns so that the edges drift over the hart's clock phase.
    ("400 ns, symmetric, change on the falling edge", 400.2, 200, 200),
    ("360 ns, symmetric, change on the falling edge", 360.2, 180, 180),
    ("440 ns, symmetric, change on the falling edge", 439.8, 220, 220),
    ("360 ns, HIGH 110 ns, change on the falling edge", 360.2, 110, 110),
    ("360 ns, LOW 110 ns, change on the falling edge", 360.2, 250, 250),
    ("440 ns, HIGH 110 ns, change on the falling edge", 439.8, 110, 110),
    ("440 ns, LOW 110 ns, change on the falling edge", 439.8, 330, 330),
    ("400 ns, HIGH 140 ns, change on the falling edge", 400.2, 140, 140),
    ("400 ns, change 300 ns after the rise (Table 1 tdtr max), set-up 100 ns", 400.2, 200, 300),
    ("360 ns, change 300 ns after the rise, set-up 60 ns (Table 2 tsr min)", 360.2, 180, 300),
    ("440 ns, change 352 ns after the rise (0.8T), set-up 88 ns", 439.8, 220, 352),
    ("400 ns, change 100 ns after the rise (Table 1 thtr min)", 400.2, 200, 100),
    ("440 ns, change 130 ns after the rise", 439.8, 220, 130),
]
# The receiver takes a case when SD and WS stay unchanged up to RX_WIN_HOLD ns after the
# rising edge (the WS side of RX_WIN) and the period is not below RX_T_MIN ns.
RX_WIN_HOLD = 120
RX_T_MIN = 400  # test_i2s_rx_speed: 400 ns passes, 360 ns fails


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_i2s_rx_table2(dut):
    """The receiver against UM11732 Table 2 (target receiver at 2.5 MHz +-10 %): clock
    periods about 360, 400, 440 ns, HIGH or LOW down to 110 ns, SD and WS changed on the
    falling edge, 300 ns or 0.8T after the rising edge (Table 1 / Table 3 delay maximum:
    set-up 60 to 100 ns) and 100 or 130 ns after it (Table 1 hold minimum and above);
    16-bit words in 16-bit slots. Each case is reported; a case must pass exactly when
    the change comes more than RX_WIN_HOLD ns after the rising edge."""
    rng = random.Random(6)
    b = await start(dut, 2, {})
    res = {}
    for name, T, high, off in RX_TIMING:
        await restart(b, 2, {})
        await ClockCycles(dut.clk, 100)
        vals = [rng.randrange(-0x8000, 0x8000) for _ in range(16)]
        exp, got, rptr, rcnt = await rx_run(b, vals, 16, 16, 16, T * NS, high * NS, off * NS)
        ok = got[:len(exp)] == exp and rcnt == len(vals) + 1
        res[name] = ok
        dut._log.info(f"I2S rx Table 2 {name}: {'pass' if ok else 'FAIL'} (RCNT {rcnt})")
    for name, T, high, off in RX_TIMING:
        assert res[name] == (off > RX_WIN_HOLD and T >= RX_T_MIN), (name, res[name])


RX_SPEED_SLOTS = [(16, 16), (24, 32), (8, 8), (12, 12), (9, 9), (4, 4)]
RX_SPEED_T = (1200, 960, 800, 720, 651.04, 560, 480, 440, 400, 360, 320)
# Shortest period (ns) that every slot length must take, from the sweep (docs/i2s.md)
RX_SPEED_MIN = {16: 400, 32: 400, 8: 400, 12: 720, 9: 960, 4: 720}


@cocotb.test(timeout_time=900, timeout_unit="ms")
@no_late_at_end
async def test_i2s_rx_speed(dut):
    """Receiver speed sweep: SCK periods from 30 down to 8 ticks (1200 to 320 ns; 651.04 ns
    is 48 kHz x 32 bits x 2), symmetric, SD and WS changed on the falling edge, slots of
    16, 32 (24-bit words) and 8 bits, and slots of 12, 9 and 4 bits whose words end inside
    a byte (zero fill), 16-bit receiver. Reports pass/fail; asserts every case at or above
    RX_SPEED_MIN for its slot."""
    rng = random.Random(7)
    b = await start(dut, 2, {})
    res = {}
    for T in RX_SPEED_T:
        for wl, sl in RX_SPEED_SLOTS:
            await restart(b, 2, {})
            await ClockCycles(dut.clk, 100)
            top = 1 << (wl - 1)
            vals = [top - 1, -top] + [rng.randrange(-top, top) for _ in range(10)]
            exp, got, rptr, rcnt = await rx_run(b, vals, wl, sl, 16, T * NS)
            ok = got[:len(exp)] == exp and rcnt == len(vals) + 1
            res[(T, sl)] = ok
            dut._log.info(f"I2S rx speed T {T} ns ({T / 40:.2f} ticks), slot {sl}: "
                          f"{'pass' if ok else 'FAIL'} (RCNT {rcnt})")
    for wl, sl in RX_SPEED_SLOTS:
        passing = [T for T in RX_SPEED_T if res[(T, sl)]]
        failing = [T for T in RX_SPEED_T if not res[(T, sl)]]
        dut._log.info(f"I2S rx speed slot {sl}: pass {passing}, fail {failing}")
    bad = {k: ok for k, ok in res.items() if k[0] >= RX_SPEED_MIN[k[1]] and not ok}
    assert not bad, bad
    # the failing side of each bound, one step of RX_SPEED_T away from it: the second period below the
    # minimum must fail (measured: every period below the minimum fails)
    for wl, sl in RX_SPEED_SLOTS:
        below = [T for T in RX_SPEED_T if T < RX_SPEED_MIN[sl]]
        if len(below) >= 2:
            assert not res[(below[1], sl)], (sl, below[1])


RX_WIN_T = 2000.3 * NS
# d (ns): the value of bit i+1 is applied d after the rising edge of bit i, so bit i is
# held d; d above T means the value of bit i+1 comes d - T after its own rising edge.
RX_WIN_D = (40, 60, 70, 80, 90, 100, 110, 120, 130, 140, 1900, 2010.3, 2030.3, 2050.3, 2070.3, 2090.3)
# The window the receiver needs (ns after the rising edge), from the sweep (docs/i2s.md):
# the line may change before lo and after hi; lo and hi themselves are not asserted.
RX_WIN = {"sd": (40, 80), "ws": (80, 120)}


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_i2s_rx_window(dut):
    """Where the receiver samples: at SCK 500 kHz (T 2000.3 ns, so the edges drift over
    the clock phase by 0.3 ns a bit), SD (then WS) of every bit is changed d after the
    rising edge, the other line on the falling edge. Small d: the receiver may take the
    new value (hold too short). d above T: the value arrives after the rising edge it
    belongs to. The words are right exactly when the line is stable from lo to hi ns
    after every rising edge (RX_WIN)."""
    rng = random.Random(8)
    b = await start(dut, 2, {})
    T = RX_WIN_T
    res = {}
    for line in ("sd", "ws"):
        for d in RX_WIN_D:
            await restart(b, 2, {})
            await ClockCycles(dut.clk, 100)
            vals = [rng.randrange(-0x8000, 0x8000) for _ in range(10)]
            kw = {"off": d * NS, "ws_off": T / 2} if line == "sd" else {"off": T / 2, "ws_off": d * NS}
            exp, got, rptr, rcnt = await rx_run(b, vals, 16, 16, 16, T, **kw)
            ok = got[:len(exp)] == exp and rcnt == len(vals) + 1
            res[(line, d)] = ok
            rel = f"hold {d} ns" if d < T / NS else f"arrives {d - T / NS:.1f} ns after its rising edge"
            dut._log.info(f"I2S rx window {line.upper()} changed {d} ns after the rise ({rel}): "
                          f"{'pass' if ok else 'FAIL'}")
    for line in ("sd", "ws"):
        lo, hi = RX_WIN[line]
        for d in RX_WIN_D:
            x = d if d < T / NS else d - T / NS
            want = (d < T / NS and x > hi) or (d > T / NS and x < lo)
            if x not in (lo, hi) and not (d > T / NS and abs(x - lo) < 1):
                assert res[(line, d)] == want, (line, d, res[(line, d)])
        dut._log.info(f"I2S rx window {line.upper()}: stable from {lo} to {hi} ns after the rising edge")


# ---------------------------------------------------------------- both harts
LOOP_CASES = [
    # name, settings, frames
    ("defaults (500 kHz, fs 15625 Hz, 32 frames)", {}, 32),
    ("2.5 MHz (HALF 5), 16-bit", {HALF: 5, SLOT: 16, TXN: 6}, 6),
    ("HALF 8, SLOT 32, receiver 8 bits", {HALF: 8, SLOT: 32, TXN: 5, RXW: 8}, 5),
    ("HALF 6, SLOT 8, transmitter 8 bits, receiver 16 bits", {HALF: 6, SLOT: 8, TXW: 8, TXN: 7}, 7),
    ("HALF 10, SLOT 12 (zero fill), ring 0xC0..0xE0", {HALF: 10, SLOT: 12, TXN: 4, RXA: 0xC0, RXE: 0xE0}, 4),
]


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_i2s_loopback(dut):
    """Both harts, P0 to P3, P1 to P4, P2 to P5 wired by the test: the receiver gets the
    transmitter's buffer in order, left first, as a receiver of its word length keeps it;
    the bus reader checks the line meanwhile. Late flags clear."""
    rng = random.Random(9)
    b = None
    for name, data, n in LOOP_CASES:
        frames = random_frames(rng, n)
        if b is None:
            b = await start(dut, 3, data, buffer_image(frames))
        else:
            await restart(b, 3, data, buffer_image(frames))
        t0 = now()  # the harts run from here
        tasks = []
        for src, dst in ((SCK, RSCK), (WS, RWS), (SD, RSD)):
            async def wire(src=src, dst=dst):
                while True:
                    b.drive(dst, b.level(src))
                    await Edge(b.line(src))
            tasks.append(cocotb.start_soon(wire()))
        rd = BusReader(b)
        st = await data_r(b, 0, 0x0D)
        half, slot, txw, rxw = st[HALF], st[SLOT], st[TXW], st[RXW]
        cap = ((st[RXE] or 0x100) - st[RXA]) // 2
        nframes = min(n + 3, (cap - 4) // 2)  # stop before the ring wraps
        await Timer(round(t0 + nframes * 8 * slot * half * CLK_PS - now()), unit="ps")
        await b.xfer([0x01, 0])
        for t in tasks:
            t.cancel()
        words, tm = rd.decode()
        rd.stop()
        check_tx_words(words, frames, txw, slot, name)
        check_table3(tm, name)
        st = await data_r(b, 0, 0x0D)
        rcnt = st[RCNT]
        ring = await data_r(b, st[RXA], 2 * rcnt)
        got = [(ring[2 * k] << 8) | ring[2 * k + 1] for k in range(rcnt)]
        exp = [stored16(w["bits"], rxw) for w in words[:rcnt]]
        assert min(2 * n, 2 * nframes - 4) <= rcnt < cap and got == exp, f"{name}: RCNT {rcnt}, {[hex(x) for x in got[:6]]} want {[hex(x) for x in exp[:6]]}"
        # RPTR is written three ticks before RCNT: the stop may fall between the two
        assert st[RPTR] in (st[RXA] + 2 * rcnt, st[RXA] + 2 * rcnt + 2), (hex(st[RPTR]), rcnt)
        assert await late_flags(b) == (0, 0), name
        dut._log.info(f"I2S loopback {name}: {rcnt} words stored right (first "
                      f"{[hex(x) for x in got[:4]]}), {len(words)} on the wire; {timing_summary(tm)}")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_i2s_loopback_same_pins(dut):
    """Both harts with the receiver assembled on the transmitter's pins (RSCK = SCK,
    RWS = WS, RSD = SD): no wires, the receiver reads P0 to P2 through the pads. HALF 5
    (2.5 MHz), 6 frames: the ring equals the words on the wire."""
    rng = random.Random(11)
    frames = random_frames(rng, 6)
    b = await start(dut, 3, {HALF: 5, TXN: 6}, buffer_image(frames), {"RSCK": SCK, "RWS": WS, "RSD": SD})
    t0 = now()
    rd = BusReader(b)
    await Timer(round(t0 + 9 * 8 * 16 * 5 * CLK_PS - now()), unit="ps")
    await b.xfer([0x01, 0])
    words, tm = rd.decode()
    rd.stop()
    check_tx_words(words, frames, 16, 16, "same pins")
    st = await data_r(b, 0, 0x0D)
    rcnt = st[RCNT]
    ring = await data_r(b, st[RXA], 2 * rcnt)
    got = [(ring[2 * k] << 8) | ring[2 * k + 1] for k in range(rcnt)]
    exp = [stored16(w["bits"], 16) for w in words[:rcnt]]
    assert rcnt >= 12 and got == exp, (rcnt, [hex(x) for x in got[:6]], [hex(x) for x in exp[:6]])
    assert await late_flags(b) == (0, 0)
    dut._log.info(f"I2S loopback on the same pins: {rcnt} words stored right, {len(words)} on the wire")


# ---------------------------------------------------------------- i2s_frac.pe
FRAC_FW = os.path.join(HERE, "..", "firmware", "i2s_frac.pe")
HN = 0x10


def frac_half(fs, slot):
    """i2s_frac.pe settings: the SCK half period for fs with slot-bit slots, N + k/M clocks
    (tools/tickgen_model.best_nkm of 4 x slot x fs). Returns them and the half in clocks."""
    from tickgen_model import best_nkm
    n, k, m, _ = best_nkm(4 * slot * fs)
    return {HN: n >> 8, HN + 1: n & 0xFF, HN + 2: k >> 8, HN + 3: k & 0xFF,
            HN + 4: m >> 8, HN + 5: m & 0xFF}, n + k / m


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_i2s_frac(dut):
    """i2s_frac.pe (docs/i2s.md, Exact rates): the transmitter alone at 48, 44.1 and 32 kHz,
    16-bit words in 16-bit slots (SCK = 32 fs, half periods of 16.28, 17.72 and 24.41
    clocks). Every word decoded by the bus reader in order, UM11732 Table 3 at every
    rising edge, the sample rate from a fit of the WS falls within 5 ppm of fs, every SCK
    edge within 2 clocks peak to peak of the ideal grid, late flag clear. i2s.pe's nearest
    whole-tick half period at 48 kHz (HALF 8) gives 48,828 Hz (+1.7 %)."""
    rng = random.Random(48000)
    frames = random_frames(rng, 8)
    with open(FRAC_FW, encoding="utf8") as f:
        text = f.read()
    b = None
    for fs in (48000, 44100, 32000):
        data, half = frac_half(fs, 16)
        data.update({SLOT: 16, TXW: 16, TXN: len(frames)})
        if b is None:
            b = await start(dut, 1, data, buffer_image(frames), text=text)
        else:
            await restart(b, 1, data, buffer_image(frames))
        rd = BusReader(b)
        await Timer(round(80 * 1e12 / fs), unit="ps")  # 80 frames
        words, tm = rd.decode()
        rd.stop()
        what = f"{fs} Hz"
        check_tx_words(words, frames, 16, 16, what)
        assert len(words) >= 140, f"{what}: {len(words)} words"
        check_table3(tm, what)
        # sample rate: least squares of the WS falls (one per frame) against their number
        wsf = [clocks(t) for t in rd.ws.edges(0)]
        n = len(wsf)
        xm, ym = (n - 1) / 2, sum(wsf) / n
        per = sum((i - xm) * (y - ym) for i, y in enumerate(wsf)) / sum((i - xm) ** 2 for i in range(n))
        fs_fit = 1e12 / (per * CLK_PS)
        ppm = (fs_fit / fs - 1) * 1e6
        # every SCK edge after the first WS fall against the ideal grid of half periods
        sck = [clocks(t) for t in rd.sck.edges() if clocks(t) > wsf[0]]
        dev = [t - sck[0] - i * half for i, t in enumerate(sck)]
        pp = max(dev) - min(dev)
        lf = await late_flags(b)
        dut._log.info(f"I2S frac {fs} Hz: half {half:.4f} clocks, {len(words)} words right, "
                      f"fit {fs_fit:.3f} Hz ({ppm:+.2f} ppm) over {n} frames, SCK edges "
                      f"{min(dev):+.2f}..{max(dev):+.2f} clocks ({pp:.0f} peak to peak), "
                      f"{timing_summary(tm)}, late {lf}")
        assert abs(ppm) < 5, f"{what}: {ppm:+.2f} ppm"
        assert pp <= 2, f"{what}: SCK edges {pp} clocks peak to peak"
        assert lf == (0, 0), f"{what}: late flags {lf}"
