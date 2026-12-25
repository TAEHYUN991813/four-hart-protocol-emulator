# Philips RC-MM 송신(반송파 LED)과 수신(수광 모듈 출력)을 하는 칩 펌웨어(rcmm.pe)를 SB-Projects 해설에서 쓴 모형으로 판정하는 cocotb 시험(블라인드 3 과제 rcmm)
# SPDX-License-Identifier: Apache-2.0
"""Tests for the third blind round's pick `rcmm`: firmware/rcmm.pe sends RC-MM messages on
an IR LED and receives them from an IR receiver module ("sender and receiver" in the
candidate table). Run from a private run directory with COCOTB_TEST_MODULES=test_rcmm;
RCMM_FW selects another firmware file (planted-bug controls). Times are real time
(36 kHz carrier); the module is about 100 ms of simulated time.

The other side is modelled from the source of test/rcmm_model.py (SB-Projects, Philips
RC-MM Protocol), not from any firmware: the sender's LED line is judged by
rcmm_model.bursts and check_sender (carrier, burst sizes, distances, closing mark, signal
free time); the receiver is fed marks built by rcmm_model.runs.

Pins: P0 LED (chip output, 1 = LED on, the carrier inside each burst; the chip drives it
low from its start, 50 us after the load at the latest, since a released line is high), P1 receiver
module output (input, low during a burst; the bench's pull-up keeps it high otherwise).

Host interface of firmware/rcmm.pe, through the host FIFO:
- [0x54, 12, hi, lo] or [0x54, 24, b2, b1, b0] -> the message (value MSB first, 12 or 24
  bits, right aligned in the bytes), then [0xA0] once its closing mark has ended; the
  next message starts no sooner than 3.36 ms after it (signal free time). [0xE1] with no
  LED activity for another bit count or a 12-bit value above 0FFFh.
- Each message received on P1 is reported unasked as [0xB0, nbits, 2 or 3 bytes] (the
  value as above); a burst sequence that is not a message is not reported.
Receiver windows (the model's choice, rcmm_model module text): data marks 100 to 250 us,
header mark 330 to 500 us, spaces within +- 55 us of the source's; the message ends
1.2 ms after the last mark.
"""
import os
import sys

import cocotb
from cocotb.triggers import Edge, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import load  # noqa: E402
from rcmm_model import FREE_US, T_CARRIER, ModelError, bursts, check_sender, decode_marks, runs  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("RCMM_FW", os.path.join(HERE, "..", "firmware", "rcmm.pe"))
LED, RX = 0, 1
OK, E_ARG, MSG = 0xA0, 0xE1, 0xB0
KEYBOARD = 0b10_01_01000001                     # 12-bit keyboard mode, address 1, data 41h
NOKIA = 0b000011_100000_000000000101            # 24-bit OEM mode, customer 100000 [source]


def text(path):
    with open(path, encoding="utf8") as f:
        return f.read()


def now_us():
    return get_sim_time("ns") / 1000


def request(value, nbits):
    return [0x54, nbits] + list(value.to_bytes((nbits + 7) // 8, "big"))


def report(value, nbits):
    return [MSG, nbits] + list(value.to_bytes((nbits + 7) // 8, "big"))


class Led:
    """Every edge of the LED line, (us, level)."""

    def __init__(self, b):
        self.b, self.edges = b, []
        cocotb.start_soon(self._watch())

    async def _watch(self):
        line = self.b.line(LED)
        while True:
            await Edge(line)
            self.edges.append((now_us(), int(line.value)))


async def start(dut):
    b = Bench(dut)
    await b.start()
    b.drive(RX, None)
    await load(b, text(FW), 1)
    await Timer(50, unit="us")
    assert b.level(LED) == 0, "LED line high (LED on) 50 us after the start: the idle LED must be off"
    led = Led(b)
    await Timer(1, unit="us")
    return b, led


async def send_marks(b, rs, mark_add=0.0, header_add=0.0, space_add=None):
    """Drive the receiver line with runs from rcmm_model.runs: a mark pulls it low. The
    marks are made mark_add us longer (header_add for the header) and the spaces
    shorter by the same (or by space_add when given), as a receiver module stretches
    marks; returns the marks driven, [(start us, end us)]."""
    marks, t0 = [], 0.0
    for k, (mark, n) in enumerate(rs):
        d = n * T_CARRIER
        if mark:
            d += header_add if k == 0 else mark_add
            t0 = now_us()
            b.drive(RX, 0)
        else:
            d -= mark_add if space_add is None else space_add
            b.drive(RX, None)
        await Timer(round(d * 1000), unit="ns")
        if mark:
            marks.append((t0, now_us()))
    b.drive(RX, None)
    return marks


async def rx(b, rs, ms=4, **kw):
    """Send one burst sequence and return what the chip reported within `ms` after it,
    and the model's own reading of the marks driven (None when it is not a message)."""
    marks = await send_marks(b, rs, **kw)
    try:
        mine = decode_marks(marks)
    except ModelError:
        mine = None
    got = []
    try:
        while True:
            got += await b.recv(1, timeout_ms=ms if not got else 0.2)
    except AssertionError:
        pass
    await Timer(FREE_US, unit="us")
    return got, mine


@cocotb.test(timeout_time=10, timeout_unit="ms")
async def test_rcmm_model(dut):
    """The model alone against its source (symbol order, message times 3.5 to 6.5 ms,
    each sender and receiver rule broken once); no firmware involved."""
    from rcmm_model import selftest
    dut._log.info(selftest())


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_rcmm_tx(dut):
    """Sender: a 12-bit keyboard message, the 24-bit OEM message of the source (customer
    100000) and the longest 12-bit message (FFFh) requested back to back. The carrier is
    36 kHz +- 1 % with duty 18 to 35 %, the header 15 periods, every data mark 6, the
    distances 25 then 16, 22, 28 or 34 periods +- 0.5, a closing mark, >= 3.36 ms between
    messages; the decoded values are the requested ones, and A0h comes after each
    message's closing mark."""
    b, led = await start(dut)
    done = []
    for v, n in ((KEYBOARD, 12), (NOKIA, 24), (0xFFF, 12)):
        await b.send(request(v, n))
        assert await b.recv(1, timeout_ms=20) == [OK]
        done.append(now_us())
    msgs = check_sender(bursts(led.edges))
    assert [(m[0], m[1]) for m in msgs] == [(12, KEYBOARD), (24, NOKIA), (12, 0xFFF)], msgs
    for m, t in zip(msgs, done):
        assert t >= m[3], (m, t)
    ups = [t for t, v in led.edges if v]
    pers = [b2 - b1 for b1, b2 in zip(ups, ups[1:]) if b2 - b1 < 1.5 * T_CARRIER]
    duty = [(f - r) / T_CARRIER for (r, v1), (f, v2) in zip(led.edges, led.edges[1:]) if v1 and not v2]
    dut._log.info(f"rcmm tx: {[(m[0], hex(m[1]), round(m[3] - m[2], 1)) for m in msgs]} us; "
                  f"{len(ups)} carrier pulses, period {min(pers):.3f}..{max(pers):.3f} us, "
                  f"duty {min(duty) * 100:.1f}..{max(duty) * 100:.1f} %; "
                  f"gaps {[round(b2[2] - a[3]) for a, b2 in zip(msgs, msgs[1:])]} us")


@cocotb.test(timeout_time=10, timeout_unit="ms")
@no_late_at_end
async def test_rcmm_tx_args(dut):
    """Requests outside the source (16 bits, a 12-bit value of 13 bits) are E1h and the
    LED stays off."""
    b, led = await start(dut)
    for bad in ([0x54, 16, 0x12, 0x34], [0x54, 12, 0x10, 0x00]):
        await b.send(bad)
        assert await b.recv(1, timeout_ms=2) == [E_ARG], bad
    await Timer(500, unit="us")
    assert led.edges == [], led.edges[:4]


@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_rcmm_rx(dut):
    """Receiver at the source's times: the keyboard message, the OEM message, 000h (the
    shortest) and FFFFFFh (the longest 24-bit message); each reported once with its bit
    count and value."""
    b, _ = await start(dut)
    for v, n in ((KEYBOARD, 12), (NOKIA, 24), (0x000, 12), (0xFFFFFF, 24)):
        got, mine = await rx(b, runs(v, n))
        assert mine == (n, v) and got == report(v, n), (hex(v), n, got, mine)


@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_rcmm_rx_boundary(dut):
    """Receiver at the edges of its windows, then sequences that are not messages: marks
    50 us longer and spaces 50 us shorter (a slow receiver module); marks 55 us shorter
    and spaces 50 us longer; the header 85 us shorter (332 us); then no header (a 6-period
    first mark), 9 symbols, one space 85 us longer than 01 (between 01 and 10); none of
    these three is reported, and a clean message after them is."""
    b, _ = await start(dut)
    good = [(dict(mark_add=50), KEYBOARD, 12), (dict(mark_add=-55, space_add=-50), 0x5A5, 12),
            (dict(header_add=-85), NOKIA, 24)]
    for kw, v, n in good:
        got, mine = await rx(b, runs(v, n), **kw)
        assert mine == (n, v) and got == report(v, n), (kw, hex(v), got, mine)
    rs = runs(0x000, 12)
    nine = runs(0x000, 24)[:2 + 2 * 9] + [(1, 6)]
    off = rs[:5] + [(0, 16 + 85 / T_CARRIER)] + rs[6:]
    for name, seq in (("no header", rs[2:]), ("9 symbols", nine), ("space between 01 and 10", off)):
        got, mine = await rx(b, seq)
        assert mine is None and got == [], (name, got, mine)
    got, _ = await rx(b, runs(KEYBOARD, 12))
    assert got == report(KEYBOARD, 12), got
