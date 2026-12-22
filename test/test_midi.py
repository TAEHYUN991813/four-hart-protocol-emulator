# MIDI 1.0 규격(31.25 kbaud, running status, real-time 끼어들기)으로 쓴 독립 선로·메시지 모델로 uart_gen.pe 의 MIDI 설정을 검증하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/midi.md), COCOTB_TEST_MODULES=test_midi.

MIDI runs on the existing firmware/uart_gen.pe with its bit time set to 800 ticks
(31,250 baud exactly at 50 MHz), 8 data bits, no parity, one stop bit. The models are
written from the MIDI 1.0 Specification (International MIDI Association, 1983; text as
posted to comp.music, 24 September 1990), not from the firmware:
- Hardware: 31.25 (+/- 1 %) Kbaud, asynchronous, a start bit, 8 data bits (D0 to D7) and a
  stop bit: 10 bits, 320 us per serial byte.
- Table I, channel voice messages and their data bytes: 8n Note Off 2, 9n Note On 2
  (velocity 0: Note Off), An poly pressure 2, Bn control change 2, Cn program change 1,
  Dn channel pressure 1, En pitch bend 2. System common F1 1, F2 2, F3 1, F6 0, F0 ... F7
  system exclusive. Table V: F8 to FF system real time, status bytes only.
- Running status: after a status byte the receiver stays in that status until another
  status byte comes; the status byte of the next message of the same status may be left
  out. Any other status byte stops running status, except that real-time messages only
  interrupt it: they may be sent at any time, even between the bytes of another message,
  and the receiver then resumes under the previous status.
The host side of this firmware is a byte pipe, so running status is handled by the
host: parse() below is that reference parser, and the tests run every stream through it.
Only uart_gen.pe's settings and report format (docs/uart.md) are taken from the firmware
side. Results are printed as 'MIDI ...' lines.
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
from test import Bench, CLK_PS  # noqa: E402

FW = os.environ.get("MIDI_FW", os.path.join(HERE, "..", "firmware", "uart_gen.pe"))
TX, RX = 0, 1
BIT_TICKS = 800  # 25 MHz / 31250
BIT_PS = 32_000_000  # 32 us
CH_DATA = {0x80: 2, 0x90: 2, 0xA0: 2, 0xB0: 2, 0xC0: 1, 0xD0: 1, 0xE0: 2}
SYS_DATA = {0xF1: 1, 0xF2: 2, 0xF3: 1, 0xF4: 0, 0xF5: 0, 0xF6: 0}


# ---------------------------------------------------------------- MIDI 1.0 model
def parse(stream):
    """Messages from a byte stream with running status and real-time bytes anywhere."""
    out, running, cur, need, sysex = [], None, [], 0, None
    for v in stream:
        if v >= 0xF8:  # real time: a message of its own, status kept
            out.append((v,))
            continue
        if v >= 0x80:
            if sysex is not None:  # any status ends system exclusive
                out.append(tuple(sysex + ([v] if v == 0xF7 else [])))
                sysex = None
                if v == 0xF7:
                    continue
            if v == 0xF0:
                running, sysex = None, [v]
            elif v >= 0xF0:  # system common: running status stops
                running = None
                if SYS_DATA.get(v, 0) == 0:
                    out.append((v,))
                else:
                    cur, need = [v], SYS_DATA[v]
                    continue
            else:
                running = v
            cur, need = ([v], CH_DATA[v & 0xF0]) if v < 0xF0 else ([], 0)
            continue
        if sysex is not None:
            sysex.append(v)
            continue
        if not cur:
            if running is None:
                continue  # a data byte without status: ignored
            cur, need = [running], CH_DATA[running & 0xF0]
        cur.append(v)
        need -= 1
        if need == 0:
            out.append(tuple(cur))
            cur = []
    return out


def encode(messages, running=True):
    """Bytes for messages, leaving out repeated channel status bytes when running."""
    out, last = [], None
    for m in messages:
        st = m[0]
        if st >= 0xF8:
            out.append(st)
            continue
        if running and st < 0xF0 and st == last:
            out += list(m[1:])
        else:
            out += list(m)
        last = st if st < 0xF0 else None
    return out


def with_realtime(stream, rng, n):
    """Real-time bytes put between any two bytes, also inside messages."""
    s = list(stream)
    for _ in range(n):
        s.insert(rng.randrange(1, len(s)), rng.choice([0xF8, 0xFA, 0xFC, 0xFE, 0xFF]))
    return s


def song(rng, n=12):
    msgs = []
    for _ in range(n):
        ch = rng.randrange(16)
        kind = rng.choice([0x90, 0x90, 0x90, 0x80, 0xB0, 0xC0, 0xE0, 0xD0])
        k = CH_DATA[kind]
        reps = rng.randrange(1, 4)
        for _ in range(reps):  # the same status several times: running status
            msgs.append((kind | ch,) + tuple(rng.randrange(128) for _ in range(k)))
    msgs.insert(len(msgs) // 2, (0xF2, 0x10, 0x02))  # system common in the middle
    msgs.append((0xF0, 0x7E, 0x7F, 0x09, 0x01, 0xF7))  # system exclusive (GM on)
    msgs.append((0x90, 60, 0))  # Note On velocity 0
    return msgs


# ---------------------------------------------------------------- bench
def now():
    return get_sim_time("ps")


async def run_uart(dut, defines=None, harts=3):
    b = Bench(dut)
    await b.start()
    b.drive(RX, 1)
    with open(FW, encoding="utf8") as f:
        words, labels = assemble(f.read(), defines)
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x02, labels["hart1"]])
    # 800 ticks, 8 data bits, no parity, one stop bit, no autobaud
    await b.xfer([0x12, 0, BIT_TICKS >> 8, BIT_TICKS & 0xFF, 8, 0, 1, 0])
    await b.xfer([0x01, 4])
    await b.xfer([0x01, harts])
    # the receiver sets READY (0x06) once its settings are in; nothing is sent before
    t0 = get_sim_time("us")
    while (await b.xfer([0x13, 6, 0]))[2] != 1:
        assert get_sim_time("us") - t0 < 200, "READY never set"
        await ClockCycles(dut.clk, 20)
    return b, len(words)


async def late_flags(b):
    st = (await b.status())[3]
    return (st >> 3) & 1, (st >> 7) & 1


class Line:
    """Every edge of a pin with its time in ps."""

    def __init__(self, b, pin):
        self.line, self.edges = b.line(pin), []
        cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await Edge(self.line)
            self.edges.append((now(), int(self.line.value)))

    def level_at(self, t):
        lv = 1
        for c, v in self.edges:
            if c > t:
                break
            lv = v
        return lv

    def bytes_(self, bit_ps=BIT_PS):
        """Serial bytes: start edge, 8 data bits sampled in their middle, stop bit high."""
        out, t = [], -1
        while True:
            falls = [c for c, v in self.edges if v == 0 and c > t]
            if not falls:
                return out
            s = falls[0]
            v = sum(self.level_at(s + (i + 1.5) * bit_ps) << i for i in range(8))
            assert self.level_at(s + 9.5 * bit_ps) == 1, "stop bit low"
            out.append((v, s))
            t = s + 9.5 * bit_ps


async def send_line(b, stream, bit_ps):
    for v in stream:
        for lv in [0] + [(v >> i) & 1 for i in range(8)] + [1]:
            b.drive(RX, lv)
            await Timer(round(bit_ps), unit="ps")


def unescape(raw):
    """uart_gen's report: c, or 0xFF 0xFF for 0xFF; an error is 0xFF E c."""
    out, errs, i = [], [], 0
    while i < len(raw):
        if raw[i] == 0xFF:
            if i + 1 == len(raw):
                errs.append("0xFF alone at the end")
                break
            if raw[i + 1] == 0xFF:
                out.append(0xFF)
                i += 2
            else:
                errs.append(raw[i + 1])
                i += 3
        else:
            out.append(raw[i])
            i += 1
    return out, errs


async def read_all(b, quiet_us=1000):
    got, last = [], get_sim_time("us")
    while get_sim_time("us") - last < quiet_us:
        n = (await b.status())[3] & 7
        if n:
            got += (await b.xfer([0x21] + [0] * n))[1:]
            last = get_sim_time("us")
        else:
            await Timer(20, unit="us")
    return got


# ---------------------------------------------------------------- tests
@cocotb.test(timeout_time=1, timeout_unit="ms")
@no_late_at_end
async def test_midi_model(dut):
    """The parser against the rules of the specification."""
    assert parse([0x90, 60, 100, 64, 100, 67, 0]) == [(0x90, 60, 100), (0x90, 64, 100), (0x90, 67, 0)]
    assert parse([0x90, 60, 0xF8, 100, 62]) == [(0xF8,), (0x90, 60, 100)]
    assert parse([0x90, 60, 100, 0xF6, 64, 100]) == [(0x90, 60, 100), (0xF6,)]
    assert parse([0xC3, 5, 6, 0xFE, 7]) == [(0xC3, 5), (0xC3, 6), (0xFE,), (0xC3, 7)]
    assert parse([0xF0, 1, 2, 0xF7, 0x80, 1, 2]) == [(0xF0, 1, 2, 0xF7), (0x80, 1, 2)]
    assert parse([5, 6, 0x80, 1, 2]) == [(0x80, 1, 2)]
    rng = random.Random(1)
    for _ in range(50):
        m = song(rng)
        s = encode(m)
        assert len(s) < len(encode(m, running=False))
        assert parse(s) == m and parse(with_realtime(s, rng, 5)) != []
        assert [x for x in parse(with_realtime(s, rng, 5)) if x[0] < 0xF8] == m
    dut._log.info("MIDI model: running status, real time inside a message, system common and exclusive")


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_midi_tx(dut):
    """uart_gen.pe transmitter with the MIDI settings: a song with running status and
    real-time bytes inside messages, judged on the line to the clock."""
    b, words = await run_uart(dut)
    line = Line(b, TX)
    rng = random.Random(4)
    msgs = song(rng)
    stream = with_realtime(encode(msgs), rng, 6)
    await b.send(stream)
    await Timer(len(stream) * 10 * 32 + 500, unit="us")
    got = line.bytes_()
    assert [v for v, _ in got] == stream, "bytes on the line"
    # clock-exact: every edge of a byte a whole number of 32 us bits after its start edge
    starts = [s for _, s in got]
    for s in starts:
        for c, _ in line.edges:
            if s <= c < s + 9 * BIT_PS:
                assert (c - s) % BIT_PS == 0, f"edge {c - s} ps after a start bit"
    assert [m for m in parse(stream) if m[0] < 0xF8] == msgs
    assert await late_flags(b) == (0, 0)
    dut._log.info(f"MIDI tx: {len(stream)} bytes ({len(encode(msgs, False)) - len(encode(msgs))} status bytes "
                  f"saved by running status, 6 real-time bytes inside), every bit 32.000 us (1600 clocks), "
                  f"{len(msgs)} messages parsed back; uart_gen.pe {words} words")


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_midi_rx(dut):
    """uart_gen.pe receiver with the MIDI settings: songs with running status and real-time
    bytes (System Reset 0xFF among them) from a sender at 31,250 baud and 1 % off either
    way; the host parses the bytes."""
    b, _ = await run_uart(dut)
    rng = random.Random(6)
    for pct in (0.0, -1.0, 1.0):
        msgs = song(rng, 8)
        stream = with_realtime(encode(msgs), rng, 5) + [0xFF]
        rx = cocotb.start_soon(read_all(b, quiet_us=2000))
        await send_line(b, stream, BIT_PS / (1 + pct / 100))
        raw = await rx
        got, errs = unescape(raw)
        assert not errs and got == stream, f"{pct:+.0f} %: {got[:10]} errors {errs}"
        assert [m for m in parse(got) if m[0] < 0xF8] == msgs
        dut._log.info(f"MIDI rx {pct:+.0f} %: {len(stream)} bytes, {len(msgs)} messages parsed, 0xFF reported "
                      f"as 0xFF 0xFF")
    assert await late_flags(b) == (0, 0)


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_midi_loopback(dut):
    """uart_gen.pe assembled with RX = TX: the receiver hart reads what the transmitter
    hart sends; the host gets back the stream it wrote. The host link carries both
    directions, so the bytes go in groups of three (back to back on the line) and each
    group is read back before the next."""
    b, _ = await run_uart(dut, {"RX": TX})
    rng = random.Random(9)
    msgs = song(rng, 6)
    stream = with_realtime(encode(msgs), rng, 3)
    raw = []
    for k in range(0, len(stream), 3):
        group = stream[k:k + 3]
        await b.send(group)
        raw += await b.recv(len(group) + group.count(0xFF), 10)
    got, errs = unescape(raw)
    assert not errs and got == stream, f"{got} {errs}"
    assert [m for m in parse(got) if m[0] < 0xF8] == msgs
    assert await late_flags(b) == (0, 0)
    dut._log.info(f"MIDI loopback: {len(stream)} bytes back as sent, {len(msgs)} messages")
