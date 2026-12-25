# X-10 기술 문서로 쓴 TW523 모형으로 x10_tw523.pe 의 송신 포락선, 코드 순서, 수신과 시간 한계를 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Fourth blind round, pick x10_tw523: X-10 through a TW523 interface, transmitter and
receiver. COCOTB_TEST_MODULES=test_x10_tw523; X10_FW selects another firmware file (controls).

The source ([TN p.N], printed page numbers) and both models are in x10_tw523_model.py. The
chip is the O.E.M. product; the bench is the TW523.

What the source asks of the chip
  Transmit: a binary 1 is three 1 ms envelopes, high, at 0, 2.778 and 5.556 ms after a zero
  crossing, a binary 0 is none [TN p.4 and Figure 1; p.6]; the first envelope at most 50 us
  after the zero crossing detect and not before it, each 1 ms -50 +100 us wide [TN p.4, p.5,
  Figure 6, p.9]; one bit per half cycle, a block is the start code 1110, then H1 H2 H4 H8 D1
  D2 D4 D8 D16, each bit followed by its complement [TN p.4 Figure 4, p.5]; blocks in pairs
  without a gap, at least 3 cycles of silence between pairs; dim and bright without gaps, at
  least twice, and 3 cycles before a different code [TN p.4, p.5 NOTE 1].
  Receive: a binary 1 is a low pulse on the receive output, from at most 200 us to at least 1 ms
  after the zero crossing, to be sampled 500 to 700 us after it [TN p.3; p.7 Figure 9]; only the
  first of the three bursts shows [TN p.6]; one block per pair, coincident with the second
  transmission, also for the codes that the product transmits itself [TN p.3; p.7 Figure 8].

Not asked, because the source offers it as an option or leaves it open: waiting for a free
line, random delays and priorities [TN p.3 "allows the O.E.M."]; the bytes after Extended Code
and Extended Data (their coding on the line is not given, and the TW523 cannot receive them
[TN p.5 NOTE 2]); mains other than 60 Hz.

Host interface (chosen for this test, not from the source)
  File        firmware/x10_tw523.pe. Hart 0 runs from word 0. If the program has a label
              `hart1`, hart 1 is started there together with hart 0.
  Pins        P0 zero crossing detect, input. P1 transmit envelope, output, high = carrier.
              P2 "X-10 received", input, low = 1. The chip never drives P0 or P2 (uio_oe
              is judged at each of its changes). It drives P1 low within 10 us of its start and
              keeps it low while nothing is sent.
  Numbers     house = H1 + 2 H2 + 4 H4 + 8 H8, key = D1 + 2 D2 + 4 D4 + 8 D8 + 16 D16 (the weights
              in the column names of Figure 5): house A is 6, key 2 is 7, Dim is 18.
  Transmit    the host writes three bytes per request into the input FIFO: house, key, number of
              blocks. The blocks follow each other without a gap. The host asks for 2 blocks,
              or for 2 or more with Dim and Bright. The next request may be in the FIFO before
              the first one is over; the chip keeps the 3 cycles of silence between them. A
              request starts at the first zero crossing, of either direction, that these rules
              allow; the test accepts up to 12 half cycles later.
  Receive     for every block on P2 the chip writes two bytes into the output FIFO, house and
              key, once, no earlier than the half cycle of D16 and no later than two half cycles
              after the block's last one. It does so also while it transmits.
  Time        every time constant is derived from `.equ TICKS_10US, 250`, the ticks of 40 ns in
              10 us. The bench overrides it with 10 for the scaled tests: all times of the source
              are then 1/25, for the model as well (envelope 40 us, half cycle 333 us, the 50 us
              limit 2 us = 50 ticks). test_x10_realtime_* run at 250, the true times.
              X10_TICKS=<n> gives the scaled tests another value.
  Late flag   every test carries @no_late_at_end (test/README.md): a twait that comes after its
              period has ended fails the test.

For a reader of the signals outside this test (judge_rules_blind3.md names no decoder for
x10_tw523: the verdict is that of these tests and of the planted-bug controls)
  tb.p0 = uio_in[0] zero crossing detect, tb.p1 = uio_out[1] transmit envelope, tb.p2 = uio_in[2]
  receive output. One value per transition of P0: P1 is 1 with three high pulses before the next
  transition, 0 with none; P2 is 1 if low 600 us (24 us in the scaled tests) after it. BLOCKS
  below has the 22 values of each code sent. Host bytes: what the output FIFO gives, in hex.
    test                    P1                                          P2             host bytes
    test_x10_tx_pair_dim    A/2 x 2, 6 or more 0, A/Dim x 3             as block 2 of  06 07 06 12
                                                                        each request
    test_x10_tx_zc_limits   F/All Lights On x 2                         as block 2     09 18
    test_x10_echo_differs   B/3 x 2                                     N/12, block 2  01 0d
    test_x10_rx_code        0                                           A/1            06 06
    test_x10_rx_falling_start  0                                        J/Status Req.  0f 1f
    test_x10_rx_earliest    0                                           G/6            0a 09
    test_x10_rx_latest      0                                           K/15           0c 02
    test_x10_realtime_tx    A/2, the first 6 values                     -              -
    test_x10_realtime_rx    0                                           O/10           02 0f

Simulation: a block takes 183 ms, and the simulator needs 15 to 30 s of CPU time per
millisecond of the chip, so the whole exchanges are judged at 1/25 (104 ms of the chip in seven
tests) and the true times in two tests, one per direction (60 ms and 185 ms). Each test can be a
job of its own (COCOTB_TESTCASE). The test_x10_model_* tests need no firmware and run in seconds.
Results are printed as 'X10 ...' lines.
"""
import contextlib
import os
import sys

import cocotb
from cocotb.triggers import Lock, ReadOnly, Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import load  # noqa: E402
from test import Bench  # noqa: E402
from x10_tw523_model import (BLOCK_HC, HALF_US, HOUSE, KEY, RX_FALL_MAX_US, RX_RISE_MIN_US, START,  # noqa: E402
                             ZC_DELAY_MAX_US, OemModel, Scale, Tw523, block_bits, code, name, number,
                             read_block, until)

FW = os.environ.get("X10_FW", os.path.join(HERE, "..", "firmware", "x10_tw523.pe"))
ZC, TX, RX = 0, 1, 2
REAL = 250                                      # TICKS_10US at the true times
TICKS = int(os.environ.get("X10_TICKS", "10"))  # and in the scaled tests


class Chip:
    """The chip as the O.E.M. product, with the same methods as OemModel."""

    def __init__(self, b, ticks):
        self.b, self.ticks = b, ticks
        self.lock, self.todo, self.raw, self.reports, self.tasks = Lock(), [], [], [], []
        self.tw = None

    async def load(self):
        with open(FW, encoding="utf8") as f:
            text = f.read()
        hart1 = any(line.split(";")[0].strip().startswith("hart1:") for line in text.splitlines())
        self.tasks = [cocotb.start_soon(self._drives())]
        words, _ = await load(self.b, text, 3 if hart1 else 1, {"TICKS_10US": self.ticks})
        self.b.dut._log.info(f"X10 firmware: {len(words)} words, TICKS_10US {self.ticks}")
        await Timer(10, unit="us")              # P1 has to be low from here on

    async def start(self):
        self.tasks.append(cocotb.start_soon(self._poll()))

    async def stop(self):
        for t in self.tasks:
            t.cancel()

    async def send(self, c, blocks):
        self.todo += [c[0], c[1], blocks]
        await self._fifo()

    async def _fifo(self):
        """Write what the input FIFO (4 bytes) takes, read what the output FIFO holds."""
        async with self.lock:
            st = (await self.b.status())[3]
            n = min(4 - (st >> 4 & 7), len(self.todo))
            if n > 0:
                await self.b.xfer([0x20] + self.todo[:n])
                del self.todo[:n]
            if st & 7:
                self.raw += (await self.b.xfer([0x21] + [0] * (st & 7)))[1:]
        while len(self.raw) >= 2:
            self.reports.append((self.tw.k, (self.raw.pop(0), self.raw.pop(0))))

    async def _drives(self):
        """P0 and P2 are outputs of the TW523: the chip's output enables, from before the firmware
        is loaded to the end, now and whenever one of them has changed."""
        oe = self.b.dut.uio_oe
        while True:
            await ReadOnly()
            if int(oe.value) & (1 << ZC | 1 << RX):
                self.tw.errors.append(f"half cycle {self.tw.k}: the chip drives an output of the TW523 "
                                      f"(uio_oe {int(oe.value):08b})")
            await oe.value_change

    async def _poll(self):
        """Once per half cycle, 4 ms after the zero crossing."""
        tw, k = self.tw, 0
        while True:
            await until(tw.t0 + tw.sc.ps(k * HALF_US + 4000))
            await self._fifo()
            k += 1


class Rig:
    def __init__(self, dut, tw, product):
        self.dut, self.tw, self.product = dut, tw, product
        product.tw = tw

    async def go(self):
        await self.product.start()
        self.tw.start()

    async def reports(self, want, short=False):
        """The codes reported to the host are the ones the TW523 gave out, `want` in this order,
        each once and in its time. short: do not wait for a report too many."""
        given, last = [c for c, _, _ in self.tw.outputs], self.tw.outputs[-1][2] if self.tw.outputs else 0
        assert given == want, f"the TW523 gave out {[name(c) for c in given]}, not {[name(c) for c in want]}"
        got = self.product.reports
        await self.tw.done(last)
        while len(self.tw.bits) <= last + 2 and not (short and len(got) >= len(want)):
            await self.tw.done(len(self.tw.bits))
        assert [c for _, c in got] == want, (f"reported (house, key) {[c for _, c in got]}, the TW523 gave out "
                                             f"{want}")
        for (k, c), (_, first, last) in zip(got, self.tw.outputs):
            assert last - 1 <= k <= last + 2, (f"{name(c)} reported in half cycle {k}; the block lasted from "
                                               f"{first} to {last}")

    def log(self, what):
        self.dut._log.info(f"X10 {what}: sent {''.join(map(str, self.tw.bits)) or '-'}, reported "
                           f"{[(k, name(c)) for k, c in self.product.reports]}")


def chip(dut, ticks=None):
    """A maker of rigs with the chip as the product."""
    @contextlib.asynccontextmanager
    async def make(**mains):
        t = ticks or TICKS
        b = Bench(dut)
        await b.start()
        tw = Tw523(b, Scale(t / REAL), ZC, TX, RX, **mains)
        r = Rig(dut, tw, Chip(b, t))
        await r.product.load()
        try:
            yield r
        finally:
            tw.stop()
            await r.product.stop()
    return make


def product_model(dut, **faults):
    """The same with OemModel; the chip is held in reset without a clock, so every pin is the
    bench's, and the true times cost nothing."""
    @contextlib.asynccontextmanager
    async def make(**mains):
        b = Bench(dut)
        dut.clk.value, dut.rst_n.value, dut.ena.value, dut.ui_in.value = 0, 0, 1, b.ui
        sc = Scale()
        tw, p = Tw523(b, sc, ZC, TX, RX, **mains), OemModel(b, sc, ZC, TX, RX, **faults)
        await Timer(1, unit="us")
        try:
            yield Rig(dut, tw, p)
        finally:
            tw.stop()
            await p.stop()
            await Timer(20, unit="ms")          # let the model's last pulses end
    return make


# ---------------------------------------------------------------- the exchanges, for either product
async def transmit(make, what, want, echo, instead=None, **mains):
    async with make(**mains) as r:
        r.tw.instead = instead
        for c, blocks in want[:1]:
            await r.product.send(c, blocks)
        await r.go()
        for c, blocks in want[1:]:
            await r.product.send(c, blocks)
        starts = await r.tw.sent(want)
        await r.reports(echo)
        r.log(f"{what}, starts at half cycles {starts}")


async def receive(make, what, c, first=1, rising=True, short=False, **mains):
    """One code on the receive output, its start code at a rising or falling detect transition."""
    async with make(zc_first=int(rising) ^ (first & 1), **mains) as r:
        r.tw.remote(c, first)
        await r.go()
        await r.reports([c], short)
        assert not any(r.tw.bits), "something was transmitted without a request"
        r.log(what)


async def pair_dim(make):
    pair, dim = code("A", "2"), code("A", "Dim")
    await transmit(make, "tx pair, dim", [(pair, 2), (dim, 3)], [pair, dim])


async def zc_limits(make):
    c = code("F", "All Lights On")
    await transmit(make, "tx zero crossing detect 0/100 us late", [(c, 2)], [c], zc_delay=(0, ZC_DELAY_MAX_US))


async def echo_differs(make):
    await transmit(make, "tx B/3, line carries N/12", [(code("B", "3"), 2)], [code("N", "12")],
                   instead=code("N", "12"))


async def rx_code(make):
    await receive(make, "rx A/1", code("A", "1"))


async def rx_falling(make):
    await receive(make, "rx J/Status Request, first zero crossing falling", code("J", "Status Request"),
                  rising=False)


async def rx_early(make):
    await receive(make, "rx G/6, low 200 to 1000 us after the detect", code("G", "6"),
                  zc_delay=(0, 0), rx_fall=RX_FALL_MAX_US, rx_rise=RX_RISE_MIN_US)


async def rx_late(make):
    await receive(make, "rx K/15, low 100 to 900 us after the detect", code("K", "15"),
                  zc_delay=(ZC_DELAY_MAX_US,) * 2, rx_fall=RX_FALL_MAX_US, rx_rise=RX_RISE_MIN_US)


async def tx_start(make):
    c = code("A", "2")
    async with make() as r:
        await r.product.send(c, 2)
        await r.go()
        await r.tw.sent([(c, 2)], stop=6)
        r.log("tx A/2, its first 6 half cycles")


async def rx_block(make):
    await receive(make, "rx O/10, one block", code("O", "10"), first=0, short=True)


# ---------------------------------------------------------------- the models without the chip
FIG4 = "1110011010011010100101"                 # [TN p.4 Figure 4], first row of digits: A, key 2
# What each request looks like on the transmit line, one digit per half cycle, written out by hand
# from Figure 5; for a reader of P1 outside this test too (1: three envelopes, 0: none).
BLOCKS = {("A", "2"): FIG4, ("A", "Dim"): "1110011010010110010110",
          ("F", "All Lights On"): "1110100101100101011010", ("B", "3"): "1110101010010101100101"}
FIG8 = [0, 1, 2, 5, 6, 8, 11, 13, 14, 16, 19, 21]  # [TN p.7 Figure 8] the 12 pulses of the receive output,
#                                                 half cycles from the start of the second transmission


@cocotb.test(timeout_time=1, timeout_unit="sec")
@no_late_at_end
async def test_x10_model_references(dut):
    """The coding against the figures of the source: Figure 4 bit by bit, the order of Figure 5
    (keys 1 to 16 have the house codes A to P and D16 = 0; the 32 keys and 16 houses are all
    different), and the receive output of the model against the 12 pulses of Figure 8, each from
    100 to 1200 us after its zero crossing (p.3).
    No chip: passes when the model draws the figures."""
    assert "".join(map(str, block_bits(code("A", "2")))) == FIG4
    for c, line in BLOCKS.items():
        assert "".join(map(str, block_bits(code(*c)))) == line, c
    assert read_block([int(c) for c in FIG4]) == (6, 7) == code("A", "2")
    assert len({number(p) for p in HOUSE.values()}) == 16 and len({number(p) for p in KEY.values()}) == 32
    for h, n in zip(HOUSE, range(1, 17)):
        assert KEY[str(n)] == HOUSE[h] + "0", n
    assert all(p[4] == "1" for p in list(KEY.values())[16:])
    assert block_bits(code("A", "1"))[:4] == list(START)
    async with product_model(dut)(zc_delay=(0, 0), zc_first=1) as r:
        low = []

        async def watch():
            line = r.tw.b.line(RX)
            while True:
                await line.value_change
                low.append(cocotb.utils.get_sim_time("us"))
        w = cocotb.start_soon(watch())
        r.tw.remote(code("A", "1"), 0)
        await r.go()
        await r.tw.done(BLOCK_HC)
        w.cancel()
        at = [(t - r.tw.t0 / 1e6) for t in low]
        assert [round((t - 100) / HALF_US) for t in at[::2]] == FIG8, at
        for i, k in enumerate(FIG8):
            assert abs(at[2 * i] - k * HALF_US - 100) < 1 and abs(at[2 * i + 1] - k * HALF_US - 1200) < 1, at
    dut._log.info("X10 model: Figures 4, 5 and 8 reproduced")


ALL = {f.__name__: f for f in (pair_dim, zc_limits, echo_differs, rx_code, rx_falling, rx_early, rx_late,
                               tx_start, rx_block)}


@cocotb.test(timeout_time=60, timeout_unit="sec")
@no_late_at_end
async def test_x10_model_talk(dut):
    """The two sides of the model talk to each other at the true times: OemModel, a product
    written from the source, passes every exchange that the chip has to pass, also with its
    envelopes at the limits (45 us late and 955 us wide, 45 us early for the other phases and
    1095 us wide) and its sample points at 500 and 700 us.
    No chip: passes when the tests accept a product that follows the source."""
    for kw in ({}, {"delay": 45, "width": 955}, {"delay": 0, "width": 1095, "bursts": (0, 2733, 5511)},
               {"sample": 500}, {"sample": 700}):
        for f in ALL.values():
            await f(product_model(dut, **kw))
    # ordinary pairs in a row; dim, then bright; five blocks of dim: NOTE 3, the first and every third
    two, dim, bright = [code("A", "1"), code("P", "On")], code("P", "Dim"), code("P", "Bright")
    await transmit(product_model(dut), "two pairs", [(c, 2) for c in two], two)
    await transmit(product_model(dut), "dim, bright", [(dim, 3), (bright, 2)], [dim, bright])
    await transmit(product_model(dut), "five blocks of dim", [(dim, 5)], [dim, dim])


@cocotb.test(timeout_time=200, timeout_unit="sec")
@no_late_at_end
async def test_x10_model_faults(dut):
    """Every exchange can fail: a product with one planted fault fails the exchange named for
    it with the message named, and where a second name is given it passes that one, so the
    boundary test is needed.
    No chip: passes when each fault is caught."""
    for kw, fails, message, passes in (
            ({"delay": 60}, "zc_limits", "envelope starts 60", None),
            ({"early": 40, "delay": 0}, "pair_dim", "envelope starts -40.0", "rx_code"),
            ({"width": 940}, "zc_limits", "us wide", None),
            ({"width": 1110}, "zc_limits", "us wide", None),
            ({"bursts": (0,)}, "zc_limits", "instead of all three", None),
            ({"bursts": (0, 2778, 5400)}, "zc_limits", "envelope starts", None),
            ({"invert": True}, "rx_code", "transmit input high", None),
            ({"gap": 4}, "pair_dim", "of silence are needed", "zc_limits"),
            ({"pair_gap": 1}, "pair_dim", "block 2 of 2", None),
            ({"extra": 1}, "zc_limits", "after the last block", None),
            ({"extra": -1}, "zc_limits", "block 2 of 2", None),
            ({"no_complement": True}, "pair_dim", "position 5", None),
            ({"msb_first": True}, "pair_dim", "is 0, not 1", None),
            ({"one_edge": True}, "zc_limits", "envelope starts 8343", "pair_dim"),
            ({"sample": 150}, "rx_early", "reported", "rx_code"),
            ({"sample": 950}, "rx_late", "reported", "rx_code"),
            ({"rx_start_level": 1}, "rx_falling", "reported", "rx_early"),
            ({"rx_msb_first": True}, "rx_late", "reported", None),
            ({"deaf_in_tx": True}, "pair_dim", "reported", "rx_code"),
            ({"fake_echo": True}, "echo_differs", "reported", "zc_limits")):
        try:
            await ALL[fails](product_model(dut, **kw))
        except AssertionError as e:
            assert message in str(e), f"{kw} failed {fails} for another reason: {e}"
            dut._log.info(f"X10 fault {kw}: {fails} fails: {str(e)[:150]}")
        else:
            raise AssertionError(f"{kw} passed {fails}")
        if passes:
            await ALL[passes](product_model(dut, **kw))


# ---------------------------------------------------------------- the chip, all times 1/25
@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_x10_tx_pair_dim(dut):
    """Two requests: A/2 (Figure 4), two blocks, and A/Dim, three blocks.
    Passes when the chip sends the blocks of a request without gaps, a 1 as three envelopes 1 ms
    wide at 0, 2.778 and 5.556 ms after the zero crossing detect and a 0 as none, keeps at least
    3 cycles of silence between the requests, and reports each code that the receive output
    gives meanwhile once."""
    await pair_dim(chip(dut))


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_x10_tx_zc_limits(dut):
    """Boundary: the zero crossing detect 0 us late at its rising and 100 us late at its falling
    transitions, the most the TW523 is allowed (p.9, "either transition"). F/All Lights On has
    every bit of A/2 the other way round.
    Passes when the chip times the envelopes of every half cycle from that half cycle's own
    transition, the first one 0 to 50 us after it."""
    await zc_limits(chip(dut))


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_x10_echo_differs(dut):
    """B/3 is requested, but the line carries N/12, which the TW523 gives out during the second
    block (p.3, collision).
    Passes when the chip receives while it transmits and reports the code from the receive
    output, not the one it sent."""
    await echo_differs(chip(dut))


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_x10_rx_code(dut):
    """The receive output of Figure 8, house A key 1, low from 100 to 1200 us after each zero
    crossing (p.3), the start code at a rising zero crossing detect.
    Passes when the chip finds the start code, reads one bit per half cycle, a low as 1, and
    reports house and key once, without transmitting anything."""
    await rx_code(chip(dut))


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_x10_rx_falling_start(dut):
    """J/Status Request (all bits 1) with its start code at a falling zero crossing detect, as from
    a transmitter on another phase (p.4).
    Passes when the chip takes a start code from either transition."""
    await rx_falling(chip(dut))


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_x10_rx_earliest(dut):
    """Boundary: the shortest pulse of Figure 9, low from 200 us to 1 ms after the zero crossing,
    with the zero crossing detect not late: valid from 200 to 1000 us after its transitions.
    Passes when the chip does not read the receive output earlier than 200 us after the
    transition (the source asks for 500 to 700 us)."""
    await rx_early(chip(dut))


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_x10_rx_latest(dut):
    """Boundary: the same pulse with the zero crossing detect 100 us late: valid from 100 to 900 us
    after its transitions.
    Passes when the chip does not read the receive output later than 900 us after the
    transition (the source asks for 500 to 700 us)."""
    await rx_late(chip(dut))


# ---------------------------------------------------------------- the chip, true times
@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_x10_realtime_tx(dut):
    """A/2 at the true times (60 Hz, envelopes of 1 ms, limit 50 us): the start code and H1 with its
    complement, 6 half cycles, 50 ms.
    Passes when the chip, with its own constant TICKS_10US = 250, places every envelope of these
    half cycles as the source asks."""
    await tx_start(chip(dut, REAL))


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_x10_realtime_rx(dut):
    """O/10 at the true times, one whole block: 22 half cycles, 183 ms.
    Passes when the chip, with its own constant TICKS_10US = 250, reads all 22 half cycles and
    reports the code."""
    await rx_block(chip(dut, REAL))
