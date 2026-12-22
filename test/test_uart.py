# 범용 UART 펌웨어(uart_gen.pe)를 UART 프레임 정의로 쓴 독립 선로 모델로 검증하고 최고 속도와 보율 허용 오차를 재는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Run from a private run directory (see docs/uart.md), COCOTB_TEST_MODULES=test_uart.

The line model is written from the usual asynchronous serial frame definition, not from
the firmware: the line idles high; a frame is a start bit (low), the data bits LSB first,
an optional parity bit (even parity: the number of 1s in data plus parity is even; odd
parity: it is odd), then one or more stop bits (high). A receiver finds the falling edge
of the start bit and samples every bit in its middle; a stop bit sampled low is a
framing error. A break is the line held low for longer than a whole frame.

The firmware's report format (docs/uart.md) is the only thing taken from the firmware
side: c, or 0xFF 0xFF for c = 0xFF, or 0xFF E c for an error (E = 1 framing, 2 parity,
3 both, 4 break with c = 0). Results are printed as 'UART ...' lines.
"""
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
from test import Bench  # noqa: E402

FW = os.environ.get("UART_FW", os.path.join(HERE, "..", "firmware", "uart_gen.pe"))
TICK_PS = 40000
TX, RX = 0, 1
NONE, ODD, EVEN = 0, 1, 2  # values of the PAR setting
PNAME = {NONE: "N", ODD: "O", EVEN: "E"}
ESC = 0xFF
E_FRAMING, E_PARITY, E_BREAK = 1, 2, 4


# ---------------------------------------------------------------- line model
def frame_levels(value, nbits, par, stop, bad_parity=False, bad_stop=False):
    """Line levels of one frame, one entry per bit time."""
    data = [(value >> i) & 1 for i in range(nbits)]
    levels = [0] + data
    if par != NONE:
        p = sum(data) & 1  # makes the count of 1s even
        if par == ODD:
            p ^= 1
        levels.append(p ^ int(bad_parity))
    levels.append(0 if bad_stop else 1)
    levels += [1] * (stop - 1)
    return levels


async def drive_levels(b, levels, bit_ps):
    """Drive the chip's RX line, one level per bit time, with exact timing."""
    t = get_sim_time("ps")
    for lv in levels:
        b.drive(RX, lv)
        t += bit_ps
        await Timer(t - get_sim_time("ps"), unit="ps")


class LineMonitor:
    """Records every edge of a line; decode() then acts as a UART receiver."""

    def __init__(self, b, pin):
        self.line = b.line(pin)
        self.edges = []
        self.task = cocotb.start_soon(self._run())

    async def _run(self):
        while True:
            await Edge(self.line)
            self.edges.append((get_sim_time("ps"), int(self.line.value)))

    def stop(self):
        self.task.cancel()

    def level_at(self, t):
        lv = 1  # idle (released lines float high)
        for te, le in self.edges:
            if te > t:
                break
            lv = le
        return lv

    def decode(self, bit_ps, nbits, par, stop, t_from=0):
        """Frames whose stop bits have ended. Each: value, flags, aligned edges."""
        frames, now = [], get_sim_time("ps")
        nb = 1 + nbits + (par != NONE) + stop
        t_min = t_from
        while True:
            fe = next((t for t, lv in self.edges if lv == 0 and t >= t_min), None)
            if fe is None or fe + nb * bit_ps > now:
                return frames
            s = [self.level_at(fe + (2 * k + 1) * bit_ps // 2) for k in range(nb)]
            data = s[1:1 + nbits]
            value = sum(v << i for i, v in enumerate(data))
            ok_par = True
            if par != NONE:
                ok_par = (sum(data) + s[1 + nbits]) % 2 == (1 if par == ODD else 0)
            inner = [t for t, _ in self.edges if fe < t < fe + nb * bit_ps]
            frames.append({
                "t": fe, "value": value, "start": s[0] == 0, "parity": ok_par,
                "stop": all(s[nb - stop:]), "aligned": all((t - fe) % bit_ps == 0 for t in inner),
            })
            t_min = fe + (2 * nb - 1) * bit_ps // 2


def model_receive(levels, nbits, par):
    """What a receiver makes of one frame's levels: (value, error code). The stop bit
    checked is the first one; a frame that is low up to and including it is a break."""
    data = levels[1:1 + nbits]
    value = sum(v << i for i, v in enumerate(data))
    np = int(par != NONE)
    stop = levels[1 + nbits + np]
    if not stop and not any(levels[:2 + nbits + np]):
        return 0, E_BREAK
    code = 0 if stop else E_FRAMING
    if par != NONE and (sum(data) + levels[1 + nbits]) % 2 != (1 if par == ODD else 0):
        code |= E_PARITY
    return value, code


def report(value, code=0):
    """Host byte stream for one received character (firmware report format)."""
    if code:
        return [ESC, code, value]
    return [ESC, ESC] if value == ESC else [value]


# ---------------------------------------------------------------- host side
def fw_words():
    with open(FW, encoding="utf8") as f:
        return assemble(f.read())


async def uart_run(b, bit=0, nbits=0, par=0, stop=0, auto=0, tx=()):
    """Stop the harts, write the settings, soft reset, preload up to 4 TX bytes, run."""
    if not getattr(b, "uart_loaded", False):
        words, labels = fw_words()
        await b.xfer([0x01, 0])
        await b.load(words)
        await b.xfer([0x02, labels["hart1"]])
        b.uart_loaded = True
    await b.xfer([0x01, 0])
    await b.xfer([0x12, 0, bit >> 8, bit & 0xFF, nbits, par, stop, auto])
    await b.xfer([0x01, 4])
    if tx:
        await b.xfer([0x20] + list(tx))
    await b.xfer([0x01, 3])


async def mem(b, addr, n=1):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def wait_ready(b, timeout_us=200):
    deadline = get_sim_time("us") + timeout_us
    while (await mem(b, 6))[0] != 1:
        assert get_sim_time("us") < deadline, "READY never set"
        await ClockCycles(b.dut.clk, 20)


async def read_n(b, n, timeout_us):
    """Read at least n bytes from the core, or what came before the timeout."""
    got = []
    deadline = get_sim_time("us") + timeout_us
    while len(got) < n and get_sim_time("us") < deadline:
        count = (await b.status())[3] & 7
        if count:
            got += (await b.xfer([0x21] + [0] * count))[1:]
        else:
            await ClockCycles(b.dut.clk, 40)
    return got


async def late_flags(b):
    st = (await b.status())[3]
    return (st >> 3) & 1, (st >> 7) & 1


async def new_bench(dut):
    b = Bench(dut)
    await b.start()
    b.drive(RX, 1)
    return b


async def duplex(b, bit, nbits, par, stop, tx_bytes, rx_chars, phase_ps=0, sender_bit_ps=None,
                 auto=0, train=False):
    """One full-duplex run: TX bytes preloaded, RX characters sent back to back.
    Returns (tx_ok, rx_ok, details)."""
    mask = (1 << nbits) - 1
    mon = LineMonitor(b, TX)
    await uart_run(b, bit if not auto else 0, nbits, par, stop, auto, tx_bytes)
    sbit = sender_bit_ps or bit * TICK_PS
    if train:
        await ClockCycles(b.dut.clk, 200)
        await drive_levels(b, frame_levels(0x55, nbits, par, 1) + [1, 1], sbit)
    await wait_ready(b)
    if auto:
        hi, lo = await mem(b, 0, 2)
        bit = (hi << 8) | lo
    t_from = get_sim_time("ps")
    levels, expect = [], []
    for c in rx_chars:
        value, kw = (c, {}) if isinstance(c, int) else c
        lv = frame_levels(value & mask, nbits, par, stop, **kw)
        levels += lv
        expect += report(*model_receive(lv, nbits, par))
    if phase_ps:
        await Timer(phase_ps, unit="ps")
    sender = cocotb.start_soon(drive_levels(b, levels, sbit))
    frame_us = len(levels) * sbit / 1e6
    got = await read_n(b, len(expect), frame_us + 60)
    await sender
    tx_us = len(tx_bytes) * (2 + nbits + 1 + stop) * bit * TICK_PS / 1e6
    deadline = get_sim_time("us") + tx_us + 40
    while True:
        frames = mon.decode(bit * TICK_PS, nbits, par, stop)
        if len(frames) >= len(tx_bytes) or get_sim_time("us") > deadline:
            break
        await Timer(2, unit="us")
    await ClockCycles(b.dut.clk, 200)
    got += await read_n(b, 1, 2)  # nothing more may come
    frames = mon.decode(bit * TICK_PS, nbits, par, stop)
    mon.stop()
    late = await late_flags(b)
    want_tx = [c & mask for c in tx_bytes]
    tx_ok = (len(frames) == len(tx_bytes)
             and [f["value"] for f in frames] == want_tx
             and all(f["start"] and f["parity"] and f["stop"] and f["aligned"] for f in frames))
    rx_ok = got == expect
    return tx_ok, rx_ok and late == (0, 0), {
        "bit": bit, "tx": [f["value"] for f in frames], "want_tx": want_tx,
        "flags": [(f["parity"], f["stop"], f["aligned"]) for f in frames],
        "rx": got, "want_rx": expect, "late": late}


def fmt(nbits, par, stop):
    return f"{nbits}{PNAME[par]}{stop}"


# ---------------------------------------------------------------- tests
FORMATS = [
    # bit time (0 = default 50), data bits (0 = 8), parity, stop bits (0 = 1)
    (0, 0, NONE, 0),
    (20, 8, EVEN, 1),
    (37, 8, ODD, 2),
    (20, 7, EVEN, 1),
    (29, 7, ODD, 2),
    (20, 6, NONE, 2),
    (45, 6, EVEN, 1),
    (20, 5, ODD, 1),
    (300, 5, NONE, 2),
]


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_uart_formats(dut):
    """Every data length, parity and stop setting, full duplex, with the bit time from
    the data memory; the all-zero settings give the defaults (50 ticks, 8N1)."""
    b = await new_bench(dut)
    rng = random.Random(1)
    for bit, nb, par, stop in FORMATS:
        n = nb or 8
        tx = [rng.randrange(256) for _ in range(3)] + [0xFF]
        rx = [0xFF & ((1 << n) - 1), rng.randrange(256), rng.randrange(256)]
        if n == 8:
            rx = [0x00, rng.randrange(255), ESC]  # 0xFF takes two FIFO bytes
        tx_ok, rx_ok, d = await duplex(b, bit or 50, n, par, stop or 1, tx, rx)
        if not bit:
            assert await mem(b, 0, 5) == [0, 50, 8, 0, 1], "defaults written back"
        dut._log.info(f"UART format {fmt(n, par, stop or 1)} bit {bit or 50}: tx {tx_ok} rx {rx_ok} {d}")
        assert tx_ok and rx_ok, d


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_uart_errors(dut):
    """Framing error, parity error, both, break, 0xFF escape and recovery after each."""
    b = await new_bench(dut)
    bit = 25
    bit_ps = bit * TICK_PS
    for nbits, par, stop in ((8, EVEN, 1), (7, ODD, 2), (8, NONE, 1)):
        await uart_run(b, bit, nbits, par, stop)
        await wait_ready(b)
        mask = (1 << nbits) - 1
        idle = [1, 1]
        cases = [
            ("good", frame_levels(0x41 & mask, nbits, par, stop)),
            ("framing", frame_levels(0x43 & mask, nbits, par, stop, bad_stop=True)),
            ("break", [0] * (2 * (nbits + 4))),
            ("zero bad stop", frame_levels(0x00, nbits, par, stop, bad_stop=True)),
            ("good after", frame_levels(0x5A & mask, nbits, par, stop)),
        ]
        if par != NONE:
            cases += [
                ("parity", frame_levels(0x42 & mask, nbits, par, stop, bad_parity=True)),
                ("both", frame_levels(0x44 & mask, nbits, par, stop, bad_parity=True, bad_stop=True)),
                ("zero bad parity and stop",
                 frame_levels(0x00, nbits, par, stop, bad_parity=True, bad_stop=True)),
            ]
        if nbits == 8:
            cases.append(("0xFF", frame_levels(0xFF, nbits, par, stop)))
        cases.append(("good last", frame_levels(0x15, nbits, par, stop)))
        seen = set()
        for name, levels in cases:
            want = report(*model_receive(levels, nbits, par))
            seen.add(want[1] if len(want) == 3 else 0)
            await drive_levels(b, levels + idle, bit_ps)
            got = await read_n(b, len(want), 200)
            dut._log.info(f"UART error {fmt(nbits, par, stop)} {name}: {got}")
            assert got == want, (name, got, want)
        assert await late_flags(b) == (0, 0)
        want_codes = {0, E_FRAMING, E_BREAK} | ({E_PARITY, E_FRAMING | E_PARITY} if par != NONE else set())
        assert seen == want_codes, seen


@cocotb.test(timeout_time=100, timeout_unit="ms")
@no_late_at_end
async def test_uart_overrun(dut):
    """Characters that find the FIFO to the host full are dropped and counted."""
    b = await new_bench(dut)
    bit = 25
    await uart_run(b, bit, 8, NONE, 1)
    await wait_ready(b)
    chars = [0x10, 0x11, 0x12, 0x13, 0x14, 0x15]
    await drive_levels(b, sum((frame_levels(c, 8, NONE, 1) for c in chars), []), bit * TICK_PS)
    await ClockCycles(dut.clk, 100)
    assert await read_n(b, 4, 100) == chars[:4]
    assert (await mem(b, 7))[0] == 2, "OVR"
    await drive_levels(b, frame_levels(0x77, 8, NONE, 1) + [1], bit * TICK_PS)
    assert await read_n(b, 1, 100) == [0x77]
    dut._log.info("UART overrun: 6 sent, 4 delivered, OVR = 2")


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_uart_autobaud(dut):
    """AUTO = 1: the bit time is measured from a 0x55 training character, written to
    BITH/BITL and then used by both directions. The TX bytes preloaded before training
    wait until the bit time is known."""
    b = await new_bench(dut)
    rng = random.Random(2)
    for ticks, nbits, par, stop in ((25, 8, NONE, 1), (12, 8, NONE, 1), (104, 7, EVEN, 1),
                                    (433, 8, ODD, 2), (25.5, 8, NONE, 1), (61.25, 5, EVEN, 2)):
        tx = [rng.randrange(256) for _ in range(4)]
        rx = [rng.randrange(255) for _ in range(3)]
        sbit = int(ticks * TICK_PS)
        tx_ok, rx_ok, d = await duplex(b, 0, nbits, par, stop, tx, rx, auto=1, train=True,
                                       sender_bit_ps=sbit)
        dut._log.info(f"UART autobaud sender {ticks} ticks {fmt(nbits, par, stop)}: measured "
                      f"{d['bit']}, tx {tx_ok} rx {rx_ok} {d}")
        assert abs(d["bit"] - ticks) <= 0.5, d
        assert tx_ok and rx_ok, d


@cocotb.test(timeout_time=300, timeout_unit="ms")
@no_late_at_end
async def test_uart_rate_tolerance(dut):
    """Receiver margin: the sender's bit time differs from the setting by x percent.
    8E1 (the stop bit is sampled 10.5 bit times after the start edge), bit time 50."""
    b = await new_bench(dut)
    bit = 50
    results = {}
    for pct in (-7, -6, -5, -4, -3, 3, 4, 5, 6, 7):
        sbit = round(bit * TICK_PS * (100 + pct) / 100)
        ok = True
        for phase in (0, 10000, 20000, 30000):
            rx = [0x55, 0x00, 0xF0, 0x0F]
            _, rx_ok, d = await duplex(b, bit, 8, EVEN, 1, [], rx, phase_ps=phase, sender_bit_ps=sbit)
            ok &= rx_ok
        results[pct] = ok
        dut._log.info(f"UART tolerance {pct:+d}%: {'pass' if ok else 'FAIL'}")
    assert all(results[p] for p in (-4, -3, 3, 4)), results


async def _sweep(dut, formats, bits, pattern):
    b = await new_bench(dut)
    best = {}
    for nbits, par, stop in formats:
        passed = []
        for bit in bits:
            ok = True
            for phase in (0, 20000):
                tx = [0xA5, 0x3C, 0x00, 0x7E]
                tx_ok, rx_ok, d = await duplex(b, bit, nbits, par, stop, tx, pattern, phase_ps=phase)
                if not (tx_ok and rx_ok):
                    ok = False
                    dut._log.info(f"UART speed {fmt(nbits, par, stop)} bit {bit} phase {phase}: "
                                  f"tx {tx_ok} rx {rx_ok} {d}")
            dut._log.info(f"UART speed {fmt(nbits, par, stop)} bit {bit}: {'pass' if ok else 'FAIL'}")
            if not ok:
                break
            passed.append(bit)
        best[fmt(nbits, par, stop)] = min(passed) if passed else None
    return best


MAX_SPEED_FORMATS = [(8, NONE, 1), (8, EVEN, 1), (8, ODD, 2), (7, EVEN, 1), (5, NONE, 1), (5, ODD, 2)]
MIN_BIT = 8  # documented fastest full-duplex bit time in ticks
MIN_BIT_FF = 8  # documented: 0xFF then a character back to back
MIN_BIT_ERR = 8  # documented: a parity error report then a character back to back


@cocotb.test(timeout_time=600, timeout_unit="ms")
# the sweep goes below the shortest bit time the firmware keeps, where hart 1 is late on purpose
@late_on_purpose
async def test_uart_max_speed(dut):
    """Fastest bit time with 4 frames back to back in both directions at once."""
    best = await _sweep(dut, MAX_SPEED_FORMATS, list(range(14, 4, -1)), [0x3C, 0xA5, 0x00, 0x81])
    dut._log.info(f"UART fastest full-duplex bit time (ticks): {best}")
    assert all(v is not None and v <= MIN_BIT for v in best.values()), best


@cocotb.test(timeout_time=600, timeout_unit="ms")
# the sweep goes below the shortest bit time the firmware keeps, where hart 1 is late on purpose
@late_on_purpose
async def test_uart_report_speed(dut):
    """Reports followed by a character back to back: 0xFF (two bytes), and a parity
    error (three bytes)."""
    best = await _sweep(dut, [(8, NONE, 1), (8, EVEN, 1)], list(range(14, 6, -1)), [0x3C, 0xFF, 0x5A])
    dut._log.info(f"UART fastest bit time, 0xFF then a character back to back: {best}")
    assert all(v is not None and v <= MIN_BIT_FF for v in best.values()), best
    best = await _sweep(dut, [(8, EVEN, 1), (7, ODD, 2)], list(range(20, 7, -1)),
                        [(0x42, {"bad_parity": True}), 0x5A])  # 3 + 1 bytes: fits the FIFO
    dut._log.info(f"UART fastest bit time, parity error then a character back to back: {best}")
    assert all(v is not None and v <= MIN_BIT_ERR for v in best.values()), best


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_uart_slowest(dut):
    """The slowest settings: 43690 ticks set (B + B/2 still fits in 16 bits) and 16383
    ticks measured by autobaud (4 B still fits the 16-bit timer)."""
    b = await new_bench(dut)
    tx_ok, rx_ok, d = await duplex(b, 43690, 8, NONE, 1, [0xC3], [0x5A])
    dut._log.info(f"UART slowest set bit time 43690: tx {tx_ok} rx {rx_ok} {d}")
    assert tx_ok and rx_ok, d
    tx_ok, rx_ok, d = await duplex(b, 0, 8, NONE, 1, [0x96], [0x3C], auto=1, train=True,
                                   sender_bit_ps=16383 * TICK_PS)
    dut._log.info(f"UART slowest autobaud 16383: measured {d['bit']}, tx {tx_ok} rx {rx_ok} {d}")
    assert d["bit"] == 16383 and tx_ok and rx_ok, d
