# SENT(SAE J2716) 펌웨어(sent.pe)의 송신 파형과 수신을 규격 설명서에서 쓴 독립 모델(clock 단위 폭, CRC-4, tick ±20 %, 연속 calibration)로 판정하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Tests for firmware/sent.pe. Run from a private run directory (docs/sent.md),
COCOTB_TEST_MODULES=test_sent; SENT_FW selects another firmware file (controls).

The model is written from descriptions of SAE J2716 (the standard itself was not read):
- Allegro AN296244 (J2716 2016): a message is a calibration pulse of 56 ticks, a status
  and communication nibble, data nibbles 1 to 6 (data 1 is the MSB), a CRC nibble and an
  optional pause pulse. Every pulse starts with a falling edge and is low for a fixed
  time (typically 5 ticks), periods are measured falling edge to falling edge, a nibble
  is 12 + value ticks, the receiver takes tick = calibration pulse / 56. The CRC is
  x^4 + x^3 + x^2 + 1 seeded with 0101 over the data nibbles only. A pause pulse is at
  least 12 ticks and keeps the message length constant.
- Microchip SENT module, "Recommended J2716 CRC Implementation": the table below, seed 5,
  one table step per data nibble and one more with a zero nibble (crc4()).
- TI SPRAB22, Infineon AURIX SENT: transmitter clock +-20 %; a receiver flags successive
  calibration pulses that differ by more than 1/64.
Only the host interface (4 bytes per message to send, 4 bytes per message received) and
the data memory counters are taken from the firmware's header. Results are printed as
'SENT ...' lines.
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
from test import CLK_PS, Bench  # noqa: E402

FW = os.environ.get("SENT_FW", os.path.join(HERE, "..", "firmware", "sent.pe"))
UT = 75                      # chip ticks (40 ns) per SENT tick: 3 us
TICK_CLK = 2 * UT            # 150 clocks
FRAME = 284                  # message length with the pause, in ticks
ROK, RERR = 21, 20           # data memory counters of the receiver

# Microchip "Recommended J2716 CRC Implementation"
CRC_TABLE = [0, 13, 7, 10, 14, 3, 9, 4, 1, 12, 6, 11, 15, 2, 8, 5]


def crc4(data_nibbles):
    c = 5
    for n in data_nibbles:
        c = n ^ CRC_TABLE[c]
    return CRC_TABLE[c]


def nibbles_of(msg):
    """Host bytes (status, d1d2, d3d4, d5d6) -> status nibble, 6 data nibbles."""
    st, a, b, c = msg
    return st & 15, [a >> 4, a & 15, b >> 4, b & 15, c >> 4, c & 15]


async def load(b, defines=None):
    with open(FW, encoding="utf8") as f:
        words, labels = assemble(f.read(), defines)
    await b.xfer([0x01, 0])
    await b.load(words)
    await b.xfer([0x02] + ([labels["hart1"] >> 8, labels["hart1"] & 0xFF]
                           if labels["hart1"] > 255 else [labels["hart1"]]))
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 3])
    return words


async def mem(b, addr, n=1):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def late(b):
    s = (await b.status())[3]
    return (s >> 3) & 1, (s >> 7) & 1


class Host:
    """One coroutine owns the host SPI: sends queued bytes when the input FIFO has room
    and drains the output FIFO, so the receiver never waits on a full FIFO."""

    def __init__(self, b):
        self.b, self.out, self.got, self.on = b, [], [], True
        self.task = cocotb.start_soon(self._run())

    async def _run(self):
        b = self.b
        while self.on:
            st = (await b.status())[3]
            n_out, n_in = st & 7, (st >> 4) & 7
            if n_out:
                self.got += (await b.xfer([0x21] + [0] * n_out))[1:]
            if self.out and n_in < 4:
                await b.xfer([0x20, self.out.pop(0)])
            if not n_out and not self.out:
                await ClockCycles(b.dut.clk, 200)

    def reports(self):
        return [tuple(self.got[i:i + 4]) for i in range(0, len(self.got) - 3, 4)]

    async def stop(self):
        self.on = False
        await self.task


class Edges:
    """(clock, level) of every change of a protocol line (clock = sim time / 20 ns)."""

    def __init__(self, b, pin):
        self.line = b.line(pin)
        self.ev = []
        self.task = cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await Edge(self.line)
            self.ev.append((round(get_sim_time("ps") / CLK_PS), int(self.line.value)))

    def stop(self):
        self.task.cancel()


def decode(ev, pause=True):
    """J2716 receiver on recorded edges: list of messages
    (status, data nibbles, crc nibble, sync clocks, low clocks list, period clocks list).
    A calibration pulse is any period whose next 8 periods are nibbles of 12 to 27 ticks
    of tick = sync / 56."""
    falls = [i for i, (_, lv) in enumerate(ev) if lv == 0]
    tf = [ev[i][0] for i in falls]
    lows = [ev[i + 1][0] - ev[i][0] if i + 1 < len(ev) else None for i in falls]
    per = [b - a for a, b in zip(tf, tf[1:])]
    msgs, k = [], 0
    while k + 9 <= len(per):
        s = per[k]
        tick = s / 56
        vals = [round(p / tick) - 12 for p in per[k + 1:k + 9]]
        if all(0 <= v <= 15 for v in vals):
            msgs.append((vals[0], vals[1:7], vals[7], s, lows[k:k + 9], per[k:k + 10]))
            k += 10 if pause else 9
        else:
            k += 1
    return msgs


class SentTx:
    """SENT transmitter model on a test-driven pin (push-pull, idle high)."""

    def __init__(self, b, pin):
        self.b, self.pin = b, pin
        b.drive(pin, 1)

    async def pulse(self, ticks, tick_ps, low_ticks=5):
        self.b.drive(self.pin, 0)
        await Timer(round(low_ticks * tick_ps), unit="ps")
        self.b.drive(self.pin, 1)
        await Timer(round((ticks - low_ticks) * tick_ps), unit="ps")

    async def message(self, status, data, tick_us=3.0, crc=None, pause=None, sync=56,
                      jitter_ps=0, bad=None):
        """bad = (index, ticks): replace nibble `index` (0 status .. 7 crc) by that length."""
        tp = tick_us * 1e6
        crc = crc4(data) if crc is None else crc
        nibs = [status] + list(data) + [crc]
        lens = [12 + v for v in nibs]
        if bad:
            lens[bad[0]] = bad[1]
        if pause is None:
            pause = max(12, FRAME - 56 - sum(lens))
        for t in [sync] + lens + [pause]:
            j = random.uniform(-jitter_ps, jitter_ps) if jitter_ps else 0
            await self.pulse(t, tp + j / max(t, 1))


# ---------------------------------------------------------------- transmitter + loopback

@cocotb.test(timeout_time=60, timeout_unit="ms")
@no_late_at_end
async def test_sent_tx_loopback(dut):
    """Default build (TX and RX on P0): the host sends three messages. The pin is decoded
    by the J2716 model; every edge must lie on the 150-clock tick grid, every low part is
    exactly 5 ticks (750 clocks), every message exactly 284 ticks with its pause, the CRC
    nibble equals the recommended CRC of the data nibbles, and the messages appear in the
    order sent. The chip's own receiver must report each message with flags 0."""
    b = Bench(dut)
    await b.start()
    rec = Edges(b, 0)
    await load(b)
    host = Host(b)
    sent = [(0x3, 0x12, 0x34, 0x56), (0xA, 0xFF, 0xFF, 0xFF), (0x0, 0x9C, 0x07, 0xE1)]
    for m in sent:
        host.out += list(m)
    await Timer(9, unit="ms")
    await host.stop()
    rec.stop()
    msgs = decode(rec.ev)
    assert len(msgs) >= 8, f"{len(msgs)} messages"
    t0 = next(c for c, lv in rec.ev if lv == 0)
    off_grid = [c - t0 for c, _ in rec.ev if (c - t0) % TICK_CLK]
    assert not off_grid, f"edges off the {TICK_CLK}-clock grid: {off_grid[:5]}"
    expect = [(0, [0] * 6)] + [nibbles_of(m) for m in sent]
    order = []
    for st, data, crc, s, lows, per in msgs:
        assert s == 56 * TICK_CLK, s
        assert all(lw == 5 * TICK_CLK for lw in lows), lows
        assert crc == crc4(data), (st, data, crc)
        if len(per) == 10:
            assert sum(per) == FRAME * TICK_CLK, sum(per)
        if not order or order[-1] != (st, data):
            order.append((st, data))
    assert order == expect, f"message order {order}"
    reps = host.reports()
    dut._log.info(f"SENT tx: {len(msgs)} messages decoded, order {[hex(s) for s, _ in order]}; "
                  f"chip receiver reported {len(reps)}")
    want = [(st, (d[0] << 4 | d[1], d[2] << 4 | d[3], d[4] << 4 | d[5])) for st, d in expect]
    got = []
    for r in reps:
        assert r[0] >> 4 == 0, f"flags in {r}"
        x = (r[0] & 15, r[1:])
        if not got or got[-1] != x:
            got.append(x)
    assert got == want, f"receiver {got}"
    assert (await mem(b, RERR))[0] == 0
    assert await late(b) == (0, 0)


# ---------------------------------------------------------------- receiver against the model

@cocotb.test(timeout_time=80, timeout_unit="ms")
@no_late_at_end
async def test_sent_rx_model(dut):
    """RX on P1 (RXP = 1) fed by the model: tick 3 us, then -20 % and +20 % (2.4 and
    3.6 us), small changes of the tick between messages (1/64 rule), a wrong CRC, a
    nibble of 30 ticks, a pause pulse as long as a calibration pulse, and jitter."""
    b = Bench(dut)
    await b.start()
    await load(b, {"RXP": 1})
    host = Host(b)
    tx = SentTx(b, 1)
    await Timer(20, unit="us")
    rng = random.Random(2716)
    cases = []                     # (kwargs, expected report or None)

    def msg(**kw):
        st = kw.pop("st", rng.randrange(16))
        data = kw.pop("data", [rng.randrange(16) for _ in range(6)])
        return st, data, kw

    plan = []
    for tick in (3.0, 3.0, 2.4, 2.4, 3.6, 3.6):
        plan.append(msg(tick_us=tick))
    plan.append(msg(tick_us=3.0))
    plan.append(msg(tick_us=3.04))              # 1.33 % longer: within 1/64
    plan.append(msg(tick_us=3.10))              # 1.97 % longer: flagged
    plan.append(msg(tick_us=3.0, crc="bad"))
    plan.append(msg(tick_us=3.0, bad=(3, 30)))  # no nibble: dropped
    plan.append(msg(tick_us=3.0))
    plan.append(msg(tick_us=3.0, pause=56))     # pause as long as a calibration pulse
    plan.append(msg(tick_us=3.0))
    plan.append(msg(tick_us=2.7, jitter_ps=150_000))
    plan.append(msg(tick_us=2.7, jitter_ps=150_000))
    prev_tick, after_drop = None, True
    expect = []
    for st, data, kw in plan:
        tick = kw.get("tick_us", 3.0)
        crc = crc4(data)
        if kw.get("crc") == "bad":
            kw["crc"] = crc ^ 0x5
        if "bad" in kw:
            expect.append(None)
            after_drop = True
        else:
            flags = 0x10 if kw.get("crc") is not None else 0
            if prev_tick is not None and not after_drop and abs(tick - prev_tick) > prev_tick / 64:
                flags |= 0x20
            byts = (data[0] << 4 | data[1], data[2] << 4 | data[3], data[4] << 4 | data[5])
            expect.append((flags | st,) + byts)
            after_drop = False
        prev_tick = tick
        await tx.message(st, data, **kw)
    await tx.pulse(56, 3.0e6)                   # closes the last message
    await Timer(300, unit="us")
    await host.stop()
    reps = host.reports()
    want = [e for e in expect if e is not None]
    dut._log.info(f"SENT rx: {len(reps)} reports, {len(want)} expected; "
                  f"ROK {(await mem(b, ROK))[0]} RERR {(await mem(b, RERR))[0]}")
    for i, (r, w) in enumerate(zip(reps, want)):
        assert r == w, f"report {i}: chip {[hex(x) for x in r]}, model {[hex(x) for x in w]}"
    assert len(reps) == len(want), (reps, want)
    assert (await mem(b, RERR))[0] == 1
    assert await late(b) == (0, 0)
