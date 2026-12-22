# Vishay 의 적외선 데이터 형식 자료로 쓴 독립 NEC·RC-5 모델로 nec_rx.pe 와 rc5.pe(송신 반송파, 수신 Manchester)를 clock 단위로 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/ir.md), COCOTB_TEST_MODULES=test_ir.

The models are written from Vishay Semiconductors, "Data Formats for IR Remote Control",
document 80071, Rev. 2.3 (26 June 2024), not from the firmware:
- NEC code: a leader of a 9 ms burst and a 4.5 ms pause, then 32 bits by pulse distance
  (a burst, then 1.125 ms from burst to burst for 0 and 2.25 ms for 1); 8 address bits
  and 8 command bits, each followed at once by its inverse; 38 kHz carrier, 108 ms frame
  slot. A receiver module outputs low during a burst.
- RC-5 code: bi-phase, 36 kHz carrier; two start bits, a toggle bit, 5 address bits and
  6 command bits, most significant first; each bit is half a bit period with no
  transmission and half with a burst of 32 carrier pulses, the burst in the second half
  for a 1 (Fig. 1: a rising edge in the window is a 1); bit length 1.78 ms; the word is
  repeated every 114 ms while a key is held.
Taken from secondary sources because Vishay does not give them: the NEC unit 562.5 us
(burst) and the repeat code (9 ms burst, 2.25 ms pause, one 562.5 us burst), as in the
Linux rc-core NEC decoder (ir-nec-decoder.c, NEC_UNIT, NEC_REPEAT_SPACE) and the SB-Projects
NEC page; the RC-5 start bits both 1 and the RC-5X rule (S2 = NOT command bit 6), as on
the SB-Projects RC-5 page; the RC-5 bit as 64 carrier periods of 36 kHz (1.7778 ms).
Only the host interface (command bytes, answer, data memory addresses, assembler
constants for pins, polarity and times) is taken from docs/ir.md. Several tests run the
same code at 1/10 (NEC) or 1/8 (RC-5) of the real times by assembler constants, with the
models scaled alike; each protocol also runs once at the real times. Results are printed
as 'IR ...' lines.
"""
import os
import random
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from pegen import generate  # noqa: E402
from test import Bench, CLK_PS  # noqa: E402

FW_DIR = os.path.join(HERE, "..", "firmware")
NEC_FW = os.environ.get("NEC_FW", os.path.join(FW_DIR, "nec_rx.pe"))
RC5_FW = os.environ.get("RC5_FW", os.path.join(FW_DIR, "rc5.pe"))
NCNT, NREP, NERR, NST, NDAT = 0x18, 0x19, 0x1A, 0x1B, 0x1C
RCNT, RADR, RCMD, RERR = 0x10, 0x11, 0x12, 0x13
IR, ENV, RXIN = 0, 1, 2
US = 1_000_000  # ps
NEC_UNIT = 562.5  # us
RC5_BIT = 64 / 36e3 * 1e6  # us, 1777.8
TICK_US = 0.04


def now():
    return get_sim_time("ps")


def text_of(path):
    with open(path, encoding="utf8") as f:
        return f.read()


async def start(dut, text, harts, defines=None):
    b = Bench(dut)
    await b.start()
    words, labels = assemble(text, defines)
    await b.xfer([0x01, 0])
    await b.load(words)
    h1 = labels.get("hart1", 0)
    await b.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    await b.xfer([0x01, 4])
    await b.xfer([0x01, harts])
    await ClockCycles(dut.clk, 40)
    return b, len(words)


async def mem(b, addr, n=1):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def late_flags(b):
    st = (await b.status())[3]
    return (st >> 3) & 1, (st >> 7) & 1


async def wait_count(b, addr, before, timeout_ms):
    t0 = get_sim_time("us")
    while (await mem(b, addr))[0] == before:
        assert get_sim_time("us") - t0 < timeout_ms * 1000, f"counter 0x{addr:02x} did not move"
        await Timer(100, unit="us")


# ---------------------------------------------------------------- NEC model
def nec_bits(addr, cmd, naddr=None, ncmd=None):
    """32 bits, each byte LSB first: address, inverse, command, inverse."""
    bytes_ = [addr, (~addr & 0xFF) if naddr is None else naddr, cmd, (~cmd & 0xFF) if ncmd is None else ncmd]
    return [(v >> i) & 1 for v in bytes_ for i in range(8)]


class NecSender:
    """Receiver-module output: mark (a burst) = level `mark`; times scaled by `scale`
    (1/10 for the scaled tests) and stretched by `k` (timing error)."""

    def __init__(self, b, pin=RXIN, mark=0, scale=1.0):
        self.b, self.pin, self.mark, self.scale = b, pin, mark, scale
        b.drive(pin, 1 - mark)

    async def _level(self, lv, us, k):
        self.b.drive(self.pin, lv)
        await Timer(round(us * self.scale * k * US), unit="ps")

    async def frame(self, bits, k=1.0, leader_us=9000, upto=None):
        m, s = self.mark, 1 - self.mark
        await self._level(m, leader_us, k)
        await self._level(s, 4500, k)
        for i, v in enumerate(bits[:upto]):
            await self._level(m, NEC_UNIT, k)
            await self._level(s, 2250 - NEC_UNIT if v else 1125 - NEC_UNIT, k)
        if upto is None:
            await self._level(m, NEC_UNIT, k)
        self.b.drive(self.pin, s)

    async def repeat(self, k=1.0):
        m, s = self.mark, 1 - self.mark
        await self._level(m, 9000, k)
        await self._level(s, 2250, k)
        await self._level(m, NEC_UNIT, k)
        self.b.drive(self.pin, s)

    async def idle(self, us):
        await Timer(round(us * self.scale * US), unit="ps")


async def nec_case(dut, b, tx, name, bits, want_st, k=1.0, gap_us=20000):
    before = (await mem(b, NCNT))[0]
    await tx.frame(bits, k)
    await tx.idle(gap_us)
    await wait_count(b, NCNT, before, 50)
    st = (await mem(b, NST))[0]
    data = await mem(b, NDAT, 4)
    want = [sum(bits[8 * j + i] << i for i in range(8)) for j in range(4)]
    assert data == want and st == want_st, f"{name}: data {data} status {st}, want {want} {want_st}"
    dut._log.info(f"IR nec {name}: {' '.join(f'{x:02x}' for x in data)} status {st}")


@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_ir_model(dut):
    """The NEC model against the Vishay example (each word followed by its inverse) and
    the RC-5 model's frame layout."""
    # Vishay: address 00110111 and command 00011010 are sent as 00110111'11001000'00011010'11100101
    words = "00110111'11001000'00011010'11100101".split("'")
    assert all(int(words[i], 2) ^ int(words[i + 1], 2) == 0xFF for i in (0, 2))
    bits = nec_bits(0xEC, 0x58)  # the example's words read LSB first
    assert "".join(map(str, bits)) == "".join(words)
    assert rc5_bits(1, 5, 0x35) == [1, 1, 1, 0, 0, 1, 0, 1, 1, 1, 0, 1, 0, 1]
    assert rc5_bits(0, 0, 0x40)[1] == 0  # RC-5X: S2 = NOT command bit 6
    dut._log.info("IR model: NEC words with their inverses as in the Vishay example; RC-5 frame layout")


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_nec_rx(dut):
    """nec_rx.pe on hart 1 at 1/10 of the NEC times (SMP = 100): standard frames, an
    extended (16-bit) address, a wrong command inverse, repeat codes, times 10 % short
    and long, a 5 ms leader (ignored), a frame broken after 10 bits."""
    b, words = await start(dut, text_of(NEC_FW), 2, {"SMP": 100})
    tx = NecSender(b, scale=0.1)
    await tx.idle(2000)
    rng = random.Random(3)
    for addr, cmd in [(0x00, 0x45), (0xEC, 0x58), (rng.randrange(256), rng.randrange(256))]:
        await nec_case(dut, b, tx, f"0x{addr:02x}/0x{cmd:02x}", nec_bits(addr, cmd), 0)
    await nec_case(dut, b, tx, "extended address 0x1234", nec_bits(0x34, 0x10, naddr=0x12), 1)
    await nec_case(dut, b, tx, "command inverse wrong", nec_bits(0x01, 0x10, ncmd=0x00), 2)
    await nec_case(dut, b, tx, "times x 0.9", nec_bits(0x5A, 0xA5), 0, k=0.9)
    await nec_case(dut, b, tx, "times x 1.1", nec_bits(0x5A, 0xC3), 0, k=1.1)
    rep0 = (await mem(b, NREP))[0]
    for _ in range(3):
        await tx.repeat()
        await tx.idle(40000)
    rep = (await mem(b, NREP))[0] - rep0
    assert rep == 3, f"repeat codes {rep}"
    cnt0, err0 = await mem(b, NCNT, 1), await mem(b, NERR, 1)
    await tx.frame(nec_bits(0x11, 0x22), leader_us=5000)
    await tx.idle(20000)
    await tx.frame(nec_bits(0x33, 0x44), upto=10)
    await tx.idle(20000)
    await nec_case(dut, b, tx, "after a short leader and a broken frame", nec_bits(0x66, 0x77), 0)
    cnt = (await mem(b, NCNT))[0] - cnt0[0]
    err = (await mem(b, NERR))[0] - err0[0]
    assert (cnt, err) == (1, 1), f"frames {cnt}, broken {err}"
    assert await late_flags(b) == (0, 0)
    dut._log.info(f"IR nec rx: 8 frames right, 3 repeat codes, the 5 ms leader ignored, the broken frame "
                  f"counted, words {words}, late flags 0")


@cocotb.test(timeout_time=250, timeout_unit="ms")
@no_late_at_end
async def test_nec_rx_real(dut):
    """nec_rx.pe on hart 1 at the real NEC times: one frame and one repeat code."""
    b, _ = await start(dut, text_of(NEC_FW), 2)
    tx = NecSender(b)
    await tx.idle(1000)
    await nec_case(dut, b, tx, "real times 0x10/0xEF", nec_bits(0x10, 0xEF), 0, gap_us=5000)
    await tx.repeat()
    await tx.idle(2000)
    assert (await mem(b, NREP))[0] == 1
    assert await late_flags(b) == (0, 0)
    dut._log.info("IR nec rx real: frame and repeat code at the real times, late flags 0")


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_nec_loopback(dut):
    """firmware/gen/nec_ir.pe (pegen, envelope with mark = 1 on P0) on hart 0 and
    nec_rx.pe on hart 1 reading P0 with MARK = 1, both at 1/10 of the NEC times."""
    import json
    with open(os.path.join(FW_DIR, "gen", "nec_ir.json"), encoding="utf8") as f:
        s = json.load(f)
    s["slot_ticks"] //= 10
    s["gap_ticks"] //= 10
    text = generate(s) + "\n" + text_of(NEC_FW)
    b, words = await start(dut, text, 3, {"SMP": 100, "RXIN": 0, "MARK": 1})
    for k, (addr, cmd) in enumerate([(0x04, 0x08), (0xC3, 0x3C)]):
        frame = [addr, addr ^ 0xFF, cmd, cmd ^ 0xFF]
        await b.send([4] + frame)
        assert await b.recv(1, 50) == [4]
        assert (await mem(b, NCNT))[0] == k + 1
        assert await mem(b, NDAT, 4) == frame and (await mem(b, NST))[0] == 0
    assert await late_flags(b) == (0, 0)
    dut._log.info(f"IR nec loopback: the generated transmitter's frames decoded by the receiver, "
                  f"{words} words for both, late flags 0")


# ---------------------------------------------------------------- RC-5 model
def rc5_bits(toggle, addr, cmd):
    """S1 = 1, S2 = NOT command bit 6, toggle, 5 address bits, 6 command bits, MSB first."""
    s2 = 0 if cmd & 0x40 else 1
    return [1, s2, toggle] + [(addr >> i) & 1 for i in range(4, -1, -1)] + [(cmd >> i) & 1 for i in range(5, -1, -1)]


class EdgeLog:
    def __init__(self, b, pin):
        self.line, self.edges = b.line(pin), []
        cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await Edge(self.line)
            self.edges.append((round(now() / CLK_PS), int(self.line.value)))

    def level_at(self, c, init=1):
        lv = init
        for t, v in self.edges:
            if t > c:
                break
            lv = v
        return lv


def rc5_decode_env(env, half_clocks, since=0):
    """Frames from the envelope (low = burst): [(start clock of S1's burst, bits)].
    Each bit's halves are sampled in their middle; Manchester pairs only."""
    frames, t = [], since
    while True:
        falls = [c for c, v in env.edges if v == 0 and c > t]
        if not falls:
            return frames
        t0 = falls[0]  # middle of S1
        bits = []
        for k in range(14):
            first = env.level_at(t0 + 2 * k * half_clocks - half_clocks // 2)
            second = env.level_at(t0 + 2 * k * half_clocks + half_clocks // 2)
            assert first != second, f"bit {k} of the frame at {t0} is not bi-phase"
            bits.append(1 if second == 0 else 0)
        frames.append((t0, bits))
        t = t0 + 2 * 14 * half_clocks


class Rc5Sender:
    """Receiver-module output for RC-5 (low during a burst), bit time RC5_BIT x scale x k."""

    def __init__(self, b, pin=RXIN, scale=1.0):
        self.b, self.pin, self.scale = b, pin, scale
        b.drive(pin, 1)

    async def frame(self, bits, k=1.0, cut_after=None):
        half = round(RC5_BIT / 2 * self.scale * k * US)
        for i, v in enumerate(bits):
            if cut_after is not None and i == cut_after:
                self.b.drive(self.pin, 0)  # a burst that does not end in the middle of the bit
                await Timer(4 * half, unit="ps")
                break
            for lv in ((1, 0) if v else (0, 1)):
                self.b.drive(self.pin, lv)
                await Timer(half, unit="ps")
        self.b.drive(self.pin, 1)

    async def idle(self, bits):
        await Timer(round(bits * RC5_BIT * self.scale * US), unit="ps")


def rc5_rx_consts(scale):
    q3, hb = round(0.75 * RC5_BIT * scale / TICK_US), round(0.5 * RC5_BIT * scale / TICK_US)
    return {"Q3H": q3 >> 8, "Q3L": q3 & 0xFF, "HBH": hb >> 8, "HBL": hb & 0xFF}


async def rc5_rx_case(dut, b, tx, name, toggle, addr, cmd, k=1.0):
    before = (await mem(b, RCNT))[0]
    await tx.frame(rc5_bits(toggle, addr, cmd), k)
    await tx.idle(4)
    await wait_count(b, RCNT, before, 20)
    a, c = await mem(b, RADR, 2)
    assert (a, c) == (toggle << 5 | addr, cmd), f"{name}: got 0x{a:02x} 0x{c:02x}"
    dut._log.info(f"IR rc5 rx {name}: toggle {a >> 5} address {a & 31} command {c}")


@cocotb.test(timeout_time=120, timeout_unit="ms")
@no_late_at_end
async def test_rc5_rx(dut):
    """rc5.pe hart 1 alone at 1/8 of the RC-5 times: frames with toggle 0 and 1, address
    0 and 31, commands 0, 63 and RC-5X 64 and 127, bit times 10 % short and long, 20 %
    long, a frame broken by a burst over a bit middle."""
    scale = 1 / 8
    b, words = await start(dut, text_of(RC5_FW), 2, rc5_rx_consts(scale))
    tx = Rc5Sender(b, scale=scale)
    await tx.idle(2)
    for name, t, a, c, k in [("plain", 0, 5, 0x35, 1.0), ("toggle 1, address 31, command 63", 1, 31, 63, 1.0),
                             ("zeros", 0, 0, 0, 1.0), ("RC-5X command 64", 0, 3, 64, 1.0),
                             ("RC-5X command 127", 1, 20, 127, 1.0), ("bit x 0.9", 0, 9, 17, 0.9),
                             ("bit x 1.1", 1, 9, 18, 1.1), ("bit x 1.2", 0, 9, 19, 1.2)]:
        await rc5_rx_case(dut, b, tx, name, t, a, c, k)
    err0 = (await mem(b, RERR))[0]
    cnt0 = (await mem(b, RCNT))[0]
    await tx.frame(rc5_bits(0, 7, 7), cut_after=6)
    await tx.idle(6)
    assert (await mem(b, RERR))[0] == err0 + 1 and (await mem(b, RCNT))[0] == cnt0
    await rc5_rx_case(dut, b, tx, "after the broken frame", 0, 8, 8)
    assert await late_flags(b) == (0, 0)
    dut._log.info(f"IR rc5 rx: 9 frames right, the broken one counted as an error, words {words}")


async def rc5_tx_frames(dut, b, ir, env, car, cmds, rper):
    """Send frames, decode the envelope, check the carrier and the grid to the clock."""
    half = 64 * car * 2  # clocks
    t_from = round(now() / CLK_PS)
    want = []
    for t, a, c, n in cmds:
        await b.send([t << 5 | a, c, n])
        assert await b.recv(1, 400) == [0]
        want += [rc5_bits(t, a, c)] * n
    await Timer(1, unit="us")
    frames = rc5_decode_env(env, half, t_from)
    assert [f for _, f in frames] == want, f"decoded {[f for _, f in frames]}"
    starts = [s for s, _ in frames]
    # every envelope edge on the half-bit grid of its frame, every carrier edge on its grid
    for s, bits in frames:
        e = [c for c, _ in env.edges if s - half <= c < s + 28 * half]
        assert all((c - s) % half == 0 for c in e), "envelope edge off the half-bit grid"
        ir_e = [(c, v) for c, v in ir.edges if s - half <= c < s + 28 * half]
        assert all((c - s) % (2 * car) == 0 for c, _ in ir_e), "carrier edge off its grid"
        rises = [c for c, v in ir_e if v == 1]
        bursts = sum(1 for k in range(14) for h in (0, 1) if (bits[k] == 1) == (h == 1))
        assert len(rises) == 32 * bursts, f"{len(rises)} carrier pulses for {bursts} bursts"
        for c in rises:  # carrier only inside a burst (envelope low)
            assert env.level_at(c) == 0, "carrier outside a burst"
    gaps, i = set(), 0  # start to start within one command's n frames
    for _, _, _, n in cmds:
        gaps |= {starts[j + 1] - starts[j] for j in range(i, i + n - 1)}
        i += n
    return frames, gaps


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_rc5_tx(dut):
    """rc5.pe hart 0 alone at the real carrier (CAR = 347), RPER = 20: one frame, then
    two frames of one key press (RC-5X command 100), checked on the envelope and the IR
    pin to the clock."""
    car = 347
    b, words = await start(dut, text_of(RC5_FW), 1, {"RPER": 20})
    ir, env = EdgeLog(b, IR), EdgeLog(b, ENV)
    frames, gaps = await rc5_tx_frames(dut, b, ir, env, car, [(1, 5, 0x35, 1), (0, 17, 100, 2)], 20)
    period = 20 * 128 * car * 2
    assert gaps == {period}, f"frame starts {gaps} clocks apart, want {period}"
    f_car = 1 / (2 * car * TICK_US * 1e-6)
    bit_us = 128 * car * TICK_US
    assert abs(f_car / 36e3 - 1) < 0.001 and abs(bit_us / RC5_BIT - 1) < 0.001
    assert await late_flags(b) == (0, 0)
    dut._log.info(f"IR rc5 tx: 3 frames decoded, carrier {f_car:.1f} Hz, bit {bit_us:.2f} us, every envelope "
                  f"edge on the {64 * car}-tick half-bit grid, every carrier edge on the {car}-tick grid, "
                  f"32 pulses per burst, repeat {period / 50000:.3f} ms apart; words {words}, late flag 0")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_rc5_tx_default_period(dut):
    """rc5.pe hart 0 alone, CAR = 43 (1/8 of the real times) and the default RPER = 64:
    the repeat comes 64 bit times after the first frame (114 ms at the real carrier)."""
    car = 43
    b, _ = await start(dut, text_of(RC5_FW), 1, {"CAR": car})
    ir, env = EdgeLog(b, IR), EdgeLog(b, ENV)
    frames, gaps = await rc5_tx_frames(dut, b, ir, env, car, [(0, 1, 2, 2)], 64)
    assert gaps == {64 * 128 * car * 2}, gaps
    real_ms = 64 * 128 * 347 * TICK_US / 1000
    dut._log.info(f"IR rc5 tx period: frame starts 64 bit times apart ({64 * 128 * car} ticks); at CAR = 347 "
                  f"that is {real_ms:.2f} ms")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_rc5_loopback(dut):
    """Both harts, RXIN = ENV, CAR = 43 and the receiver at 1/8 of the RC-5 times: the
    receiver decodes the transmitter's frames."""
    defines = dict(rc5_rx_consts(1 / 8), CAR=43, RPER=20, RXIN=ENV)
    b, words = await start(dut, text_of(RC5_FW), 3, defines)
    rng = random.Random(8)
    for k in range(4):
        t, a, c = k & 1, rng.randrange(32), rng.randrange(128)
        await b.send([t << 5 | a, c, 1])
        assert await b.recv(1, 50) == [0]
        await Timer(100, unit="us")
        cnt, ra, rc = await mem(b, RCNT, 3)
        assert (cnt, ra, rc) == (k + 1, t << 5 | a, c), f"frame {k}: {cnt} 0x{ra:02x} 0x{rc:02x}"
    assert (await mem(b, RERR))[0] == 0
    assert await late_flags(b) == (0, 0)
    dut._log.info(f"IR rc5 loopback: 4 frames decoded as sent, words {words}, late flags 0")
